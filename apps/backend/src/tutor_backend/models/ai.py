"""Bảng `ai_settings` (cấu hình dịch vụ AI, một dòng) và `ai_usage` (mỗi lần gọi AI một dòng)."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from tutor_backend.db.base import Base, CreatedAtMixin, utcnow, uuid_pk

AI_SETTINGS_ID = 1  # cả hệ thống dùng chung một cấu hình


class AiSettings(Base):
    __tablename__ = "ai_settings"
    __table_args__ = (CheckConstraint(f"id = {AI_SETTINGS_ID}", name="single_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False, default=AI_SETTINGS_ID)
    enabled: Mapped[bool]
    base_url: Mapped[str] = mapped_column(String(300))
    model: Mapped[str] = mapped_column(String(100))
    api_key_encrypted: Mapped[str | None] = mapped_column(Text)  # core/secret_box.py; null là chưa có khóa
    monthly_token_limit: Mapped[int]
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class AiUsage(CreatedAtMixin, Base):
    __tablename__ = "ai_usage"
    __table_args__ = (Index("ix_ai_usage_created_at", "created_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    purpose: Mapped[str] = mapped_column(String(40))  # tên lược đồ trả lời: step_writing, connection_test
    model: Mapped[str] = mapped_column(String(100))
    prompt_tokens: Mapped[int]
    completion_tokens: Mapped[int]
    duration_ms: Mapped[int]
    ok: Mapped[bool]
