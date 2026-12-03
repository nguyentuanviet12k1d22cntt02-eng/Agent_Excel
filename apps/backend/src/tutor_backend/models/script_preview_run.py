"""Bảng `script_preview_runs`: một lần giảng viên chạy thử một phiên bản trên Excel thật (GĐ8 bước 8.3).

Desktop gửi sau mỗi lần chạy thử (đóng cửa sổ gia sư): điều kiện nào đã đạt trên Excel, bước nào đã qua, Excel
bản nào, giao diện ngôn ngữ nào. Web dựa vào đây để biết khối nào đã được kiểm trên Excel (bước 8.4 dùng làm
điều kiện gửi duyệt).
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from tutor_backend.db.base import Base, uuid_pk


class ScriptPreviewRun(Base):
    __tablename__ = "script_preview_runs"
    __table_args__ = (Index("ix_script_preview_runs_version_id", "version_id", "finished_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("script_versions.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    started_at: Mapped[datetime]
    finished_at: Mapped[datetime]
    excel_build: Mapped[str | None] = mapped_column(String(40))  # ví dụ 16.0.20326
    ui_language: Mapped[str | None] = mapped_column(String(20))  # ví dụ en-US, vi-VN
    # {finished, steps: [{step_id, status, checks: [{index, type, status}]}], global_checks: [...]}
    results: Mapped[dict[str, Any]]
