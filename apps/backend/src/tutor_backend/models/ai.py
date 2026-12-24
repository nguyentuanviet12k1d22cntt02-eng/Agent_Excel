"""Bảng `ai_settings` (cấu hình AI), `ai_usage` (lượt gọi) và `ai_compose_jobs` (việc soạn AI nền)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from tutor_backend.db.base import Base, CreatedAtMixin, TimestampMixin, utcnow, uuid_pk
from tutor_backend.models.enums import AiComposeStatus, enum_check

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


class AiComposeJob(TimestampMixin, Base):
    """Một lượt soạn quy trình bằng AI chạy nền cho bài tập: lưu tiến độ và kết quả để đóng trang không mất.

    Hàng cũ tự dọn để mỗi bài chỉ giữ vài lượt gần nhất.
    """

    __tablename__ = "ai_compose_jobs"
    __table_args__ = (
        enum_check("status", AiComposeStatus),
        CheckConstraint("phase IS NULL OR phase IN ('read', 'outline', 'write', 'check')", name="phase"),
        Index("ix_ai_compose_jobs_exercise_created", "exercise_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    exercise_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exercises.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), default=AiComposeStatus.QUEUED)
    phase: Mapped[str | None] = mapped_column(String(20), default=None)
    done_calls: Mapped[int] = mapped_column(default=0)
    total_calls: Mapped[int] = mapped_column(default=0)
    result: Mapped[dict[str, Any] | None] = mapped_column(default=None)
    error_code: Mapped[str | None] = mapped_column(String(60), default=None)
    error_message: Mapped[str | None] = mapped_column(Text, default=None)
    finished_at: Mapped[datetime | None] = mapped_column(default=None)
    # Giảng viên đã thêm kết quả vào bản soạn hoặc đã đóng: mở lại trang không hiện, không thêm lần nữa
    handled_at: Mapped[datetime | None] = mapped_column(default=None)
    # Ánh xạ mã bước trong bản soạn → vị trí trong result.steps và trạng thái đã xem của giảng viên (GĐ5)
    review: Mapped[dict[str, Any] | None] = mapped_column(default=None)
