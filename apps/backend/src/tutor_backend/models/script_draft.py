"""Bản đang soạn riêng của giảng viên, lưu được trước khi kịch bản hoàn chỉnh."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from tutor_backend.db.base import Base, utcnow


class ScriptDraft(Base):
    __tablename__ = "script_drafts"

    exercise_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exercises.id", ondelete="CASCADE"), primary_key=True
    )
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    edit_token: Mapped[uuid.UUID] = mapped_column(default=uuid.uuid4)
    content: Mapped[dict[str, Any]]
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)
