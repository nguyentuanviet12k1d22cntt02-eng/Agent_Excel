"""Bản đang soạn riêng của giảng viên, lưu được trước khi kịch bản hoàn chỉnh.

`format`: `authoring/1` (tài liệu soạn, docs/thiet-ke/soan-thu-cong.md) hoặc `tutor-script/1` (bản soạn
kiểu cũ, được chuyển ngược khi trình soạn mới mở).
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column

from tutor_backend.db.base import Base, utcnow

LEGACY_FORMAT = "tutor-script/1"


class ScriptDraft(Base):
    __tablename__ = "script_drafts"

    exercise_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exercises.id", ondelete="CASCADE"), primary_key=True
    )
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    edit_token: Mapped[uuid.UUID] = mapped_column(default=uuid.uuid4)
    format: Mapped[str] = mapped_column(String(20), server_default=LEGACY_FORMAT, default=LEGACY_FORMAT)
    content: Mapped[dict[str, Any]]
    # Phiên bản đang được sửa (mở từ lịch sử); null là soạn mới
    base_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("script_versions.id", ondelete="SET NULL")
    )
    compiled: Mapped[dict[str, Any] | None]  # kịch bản v1 biên dịch được gần nhất, null khi còn lỗi
    issues: Mapped[list[Any]] = mapped_column(server_default=text("'[]'"), default=list)
    saved_count: Mapped[int] = mapped_column(server_default="0", default=0)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)
