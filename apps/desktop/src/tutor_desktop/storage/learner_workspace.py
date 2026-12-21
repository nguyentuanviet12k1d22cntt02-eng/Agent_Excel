r"""File của học viên trên máy (T7.4): bài làm, file đề gốc, kịch bản đã tải để dùng khi mất mạng (FR-D03).

- Bài làm: `<Documents>\Gia sư Excel\<mã bài>.xlsx`, chỗ học viên tự tìm thấy được; làm dở thì lần sau
  mở tiếp.
- File đề gốc của từng bản phát hành: `<dữ liệu app>\hoc-vien\de-goc\<mã bài>-ban-<bản>.xlsx`. Gia sư
  cần trạng thái trước bước 1 (kịch bản theo quy trình), nên không đọc từ bài làm đã sửa.
- Kịch bản và ETag: `<dữ liệu app>\hoc-vien\kich-ban\<mã bài>.json`.
- Bản phát hành của bài làm: `<dữ liệu app>\hoc-vien\bai-lam\<mã bài>.json`. Giảng viên phát hành bản
  mới thì bài làm cũ được cất sang tên khác, học viên làm trên đề mới.
"""

import json
import logging
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class WorkspaceError(RuntimeError):
    """Không chuẩn bị được file bài làm; thông báo tiếng Việt để hiện cho học viên."""


@dataclass(frozen=True)
class CachedScript:
    """Kết quả `GET /desktop/exercises/{mã}/script` (version_id, mode, content, references) và ETag."""

    payload: dict[str, Any]
    etag: str


@dataclass(frozen=True)
class LearnerWorkspace:
    work_dir: Path
    data_dir: Path

    def work_file(self, code: str) -> Path:
        return self.work_dir / f"{code}.xlsx"

    def original_file(self, code: str, revision: int) -> Path:
        return self.data_dir / "de-goc" / f"{code}-ban-{revision}.xlsx"

    def in_progress(self, code: str) -> bool:
        return self.work_file(code).is_file()

    # ------------------------------------------------------------ kịch bản đã tải
    def cached_script(self, code: str) -> CachedScript | None:
        data = _read_json(self.data_dir / "kich-ban" / f"{code}.json")
        if not isinstance(data, dict) or not isinstance(data.get("payload"), dict):
            return None
        return CachedScript(data["payload"], str(data.get("etag", "")))

    def save_script(self, code: str, script: CachedScript) -> None:
        _write_json(
            self.data_dir / "kich-ban" / f"{code}.json", {"etag": script.etag, "payload": script.payload}
        )

    # ------------------------------------------------------------ bài làm
    def work_revision(self, code: str) -> int | None:
        data = _read_json(self.data_dir / "bai-lam" / f"{code}.json")
        revision = data.get("revision") if isinstance(data, dict) else None
        return revision if isinstance(revision, int) else None

    def start_work(self, code: str, revision: int, *, fresh: bool) -> tuple[Path, Path | None]:
        """Bài làm cho bản `revision` (file đề gốc đã có). Trả về (bài làm, bản cũ đã cất hoặc None).

        Đang có bài làm của đúng bản này và không yêu cầu làm lại thì giữ nguyên để làm tiếp.
        """
        work = self.work_file(code)
        if work.is_file() and not fresh and self.work_revision(code) == revision:
            return work, None
        backup = self._set_aside(work) if work.is_file() else None
        work.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.original_file(code, revision), work)
        _write_json(self.data_dir / "bai-lam" / f"{code}.json", {"revision": revision})
        logger.info("Bài làm mới %s (bản %s), bản cũ: %s", work, revision, backup)
        return work, backup

    def _set_aside(self, work: Path) -> Path:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = work.with_name(f"{work.stem}-cu-{stamp}{work.suffix}")
        try:
            work.rename(backup)
        except PermissionError as exc:
            # Excel đang mở file thì Windows không cho đổi tên
            raise WorkspaceError(f"Đóng file {work.name} trong Excel rồi thử lại.") from exc
        return backup


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except OSError, ValueError:
        logger.warning("Bỏ qua file hỏng %s", path, exc_info=True)
        return None


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
