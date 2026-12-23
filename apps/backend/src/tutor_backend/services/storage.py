"""Kho file trên máy chủ (kien-truc.md mục 2: thư mục STORAGE_DIR, tên file theo id).

CSDL chỉ lưu đường dẫn **tương đối** so với gốc kho, nên chuyển máy chủ hay đổi STORAGE_DIR
không phải sửa dữ liệu.

Máy chủ không có ổ đĩa lâu dài (Render gói Free) thì truyền `engine`: nội dung file được ghi vào bảng
`stored_files`, thư mục chỉ còn là bộ đệm. Đọc một file chưa có trên ổ đĩa thì kho tải lại từ bảng.
"""

import logging
import shutil
import uuid
from collections.abc import Collection, Iterator
from pathlib import Path, PurePosixPath

from sqlalchemy import delete, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.engine import Engine

from tutor_backend.db.base import utcnow
from tutor_backend.models import StoredFile

logger = logging.getLogger(__name__)


class StorageError(ValueError):
    """Đường dẫn ra ngoài kho file."""


class FileStore:
    def __init__(self, root: Path, engine: Engine | None = None) -> None:
        self.root = root.resolve()
        self.engine = engine

    def _local(self, relative: str) -> Path:
        candidate = (self.root / PurePosixPath(relative)).resolve()
        if not candidate.is_relative_to(self.root):
            raise StorageError(f"Đường dẫn ra ngoài kho file: {relative!r}")
        return candidate

    @staticmethod
    def _key(relative: str) -> str:
        return PurePosixPath(relative).as_posix()

    def path(self, relative: str) -> Path:
        """Đường dẫn thật của một file trong kho; chặn `..` để không đọc/ghi ra ngoài kho.

        Kho lưu trong CSDL thì bảo đảm file có trên ổ đĩa trước khi trả về (đường dẫn của file sắp ghi mới
        thì chưa có ở đâu cả, vẫn trả về để ghi rồi gọi `persist`).
        """
        target = self._local(relative)
        if self.engine is not None and not target.is_file():
            with self.engine.connect() as connection:
                data = connection.scalar(
                    select(StoredFile.data).where(StoredFile.path == self._key(relative))
                )
            if data is not None:
                self._write_local(target, data)
        return target

    def read_many(self, relatives: Collection[str]) -> dict[str, bytes]:
        """Nội dung các file đang có trong kho; file thiếu thì không có trong kết quả.

        File chưa có trên ổ đĩa được lấy bằng **một** câu truy vấn: hỏi CSDL từng file một thì vài chục bài
        đã mất cả phút trên máy chủ gói Free vừa khởi động.
        """
        found: dict[str, bytes] = {}
        missing: dict[str, str] = {}
        for relative in relatives:
            target = self._local(relative)
            if target.is_file():
                found[relative] = target.read_bytes()
            else:
                missing[self._key(relative)] = relative
        if self.engine is not None and missing:
            with self.engine.connect() as connection:
                rows = connection.execute(
                    select(StoredFile.path, StoredFile.data).where(StoredFile.path.in_(missing))
                ).all()
            for key, data in rows:
                self._write_local(self._local(key), data)
                found[missing[key]] = data
        return found

    @staticmethod
    def _write_local(target: Path, data: bytes) -> None:
        # Ghi ra file tạm rồi đổi tên: hai request cùng tải một file không đọc phải file ghi dở
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(f"{target.name}.{uuid.uuid4().hex}.part")
        partial.write_bytes(data)
        partial.replace(target)

    def _put(self, relative: str, data: bytes) -> None:
        if self.engine is None:
            return
        key = self._key(relative)
        with self.engine.begin() as connection:
            # Một câu ghi đè: xóa rồi thêm thì hai yêu cầu cùng lưu một file mới sẽ báo trùng khóa
            insert = postgresql.insert if connection.dialect.name == "postgresql" else sqlite.insert
            values = {"data": data, "size": len(data), "updated_at": utcnow()}
            connection.execute(
                insert(StoredFile)
                .values(path=key, **values)
                .on_conflict_do_update(index_elements=[StoredFile.path], set_=values)
            )

    def save(self, relative: str, data: bytes) -> str:
        target = self._local(relative)
        self._write_local(target, data)
        self._put(relative, data)
        return self._key(relative)

    def persist(self, relative: str) -> None:
        """Lưu vào CSDL một file vừa ghi thẳng ra `path(relative)` (ví dụ file đề đã phát hành)."""
        self._put(relative, self._local(relative).read_bytes())

    def delete(self, relative: str | None) -> None:
        if relative:
            self._local(relative).unlink(missing_ok=True)
            if self.engine is not None:
                with self.engine.begin() as connection:
                    connection.execute(delete(StoredFile).where(StoredFile.path == self._key(relative)))

    def delete_dir(self, relative: str) -> None:
        target = self._local(relative)
        if target.is_dir():
            shutil.rmtree(target)
        if self.engine is not None:
            prefix = self._key(relative).rstrip("/") + "/"
            with self.engine.begin() as connection:
                connection.execute(
                    delete(StoredFile).where(StoredFile.path.startswith(prefix, autoescape=True))
                )

    def discard_dir(self, relative: str) -> None:
        """Dọn thư mục khi thao tác hỏng; lỗi khi dọn chỉ ghi log, không che lỗi gốc."""
        try:
            self.delete_dir(relative)
        except OSError as exc:
            logger.warning("Không dọn được %s: %s", relative, exc)

    def local_files(self) -> Iterator[str]:
        """Đường dẫn tương đối của mọi file đang có trong thư mục kho (dùng khi chuyển dữ liệu)."""
        for path in sorted(self.root.rglob("*")):
            if path.is_file() and not path.name.endswith(".part"):
                yield path.relative_to(self.root).as_posix()
