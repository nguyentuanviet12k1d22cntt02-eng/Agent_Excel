"""Chuyển toàn bộ dữ liệu sang CSDL và kho file khác (T8.2): từ dev.db trên máy lên PostgreSQL của máy chủ.

Đọc từng bảng của CSDL nguồn theo thứ tự khóa ngoại (bảng cha trước) rồi chèn nguyên giá trị (giữ id), sau đó
chép mọi file trong thư mục kho của nguồn. CSDL đích phải đã chạy migration và còn trống (hoặc `replace=True`:
xóa sạch dữ liệu đích trước).
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path

from alembic.script import ScriptDirectory
from sqlalchemy import Integer, func, insert, inspect, select, text
from sqlalchemy.engine import Connection, Engine

import tutor_backend.models  # noqa: F401 — nạp đủ bảng vào Base.metadata
from tutor_backend.core.errors import ConflictError
from tutor_backend.db.base import Base
from tutor_backend.db.migrate import alembic_config
from tutor_backend.services.storage import FileStore

logger = logging.getLogger(__name__)

BATCH_ROWS = 500


@dataclass
class TransferReport:
    rows: dict[str, int] = field(default_factory=dict)
    files: int = 0


def _revision(connection: Connection) -> str | None:
    if not inspect(connection).has_table("alembic_version"):
        return None  # CSDL chưa chạy migration
    return connection.execute(text("SELECT version_num FROM alembic_version")).scalar()


def _head() -> str | None:
    # alembic_config chỉ dùng để tìm thư mục migrations, không kết nối tới URL này
    return ScriptDirectory.from_config(alembic_config("sqlite://", configure_logger=False)).get_current_head()


def _reset_sequences(connection: Connection) -> None:
    """PostgreSQL: khóa chính tự tăng đã chèn sẵn giá trị thì đặt lại bộ đếm, lần chèn sau mới không trùng."""
    for table in Base.metadata.sorted_tables:
        for column in table.primary_key.columns:
            if isinstance(column.type, Integer) and column.autoincrement in (True, "auto"):
                connection.execute(
                    text(
                        f"SELECT setval(pg_get_serial_sequence('{table.name}', '{column.name}'), "
                        f"COALESCE((SELECT MAX({column.name}) FROM {table.name}), 0) + 1, false)"
                    )
                )


def transfer(
    source: Engine,
    target: Engine,
    source_files: Path | None,
    target_store: FileStore,
    *,
    replace: bool = False,
) -> TransferReport:
    head = _head()
    with source.connect() as connection:
        if _revision(connection) != head:
            raise ConflictError(
                "CSDL nguồn chưa ở migration mới nhất: chạy `migrate` trên một bản sao của nó trước",
                code="source_not_migrated",
            )
    tables = Base.metadata.sorted_tables
    report = TransferReport()
    with target.begin() as out:
        if _revision(out) != head:
            raise ConflictError("CSDL đích chưa chạy migration mới nhất", code="target_not_migrated")
        filled = [table.name for table in tables if out.scalar(select(func.count()).select_from(table))]
        if filled and not replace:
            raise ConflictError(
                f"CSDL đích đã có dữ liệu ({', '.join(filled)}); thêm --replace để xóa sạch rồi chép lại",
                code="target_not_empty",
            )
        for table in reversed(tables):
            out.execute(table.delete())
        with source.connect() as connection:
            for table in tables:
                rows = [dict(row) for row in connection.execute(select(table)).mappings()]
                for start in range(0, len(rows), BATCH_ROWS):
                    out.execute(insert(table), rows[start : start + BATCH_ROWS])
                report.rows[table.name] = len(rows)
        if target.dialect.name == "postgresql":
            _reset_sequences(out)
    if source_files is not None and source_files.is_dir():
        local = FileStore(source_files)
        for relative in local.local_files():
            target_store.save(relative, local.path(relative).read_bytes())
            report.files += 1
    logger.info("Đã chuyển %s dòng, %s file", sum(report.rows.values()), report.files)
    return report
