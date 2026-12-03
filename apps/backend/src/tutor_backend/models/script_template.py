"""Bảng `script_templates`: mẫu kịch bản dùng lại giữa các bài (GĐ9 bước 9.1).

Mẫu lưu dưới dạng tài liệu soạn `authoring/1` đầy đủ:

- `steps`: vài bước (thường một) cùng các nguồn trích dẫn mà bước dùng; áp dụng thì chèn bản sao vào bản đang
  soạn với mã bước, mã khối, mã điều kiện mới;
- `script`: cả bài; áp dụng thì bản đang soạn thành bản sao của mẫu.

Áp dụng mẫu không bao giờ sửa mẫu gốc. Mẫu không xóa hẳn mà lưu trữ (`archived_at`).
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tutor_backend.db.base import Base, CreatedAtMixin, uuid_pk
from tutor_backend.models.enums import TemplateKind, enum_check
from tutor_backend.models.user import User


class ScriptTemplate(CreatedAtMixin, Base):
    __tablename__ = "script_templates"
    __table_args__ = (
        enum_check("kind", TemplateKind),
        Index("ix_script_templates_kind", "kind", "archived_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    skills: Mapped[list[Any]]  # kỹ năng theo ma trận T1.3, để lọc khi tìm mẫu
    authoring: Mapped[dict[str, Any]]  # tài liệu soạn authoring/1
    step_count: Mapped[int]
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    archived_at: Mapped[datetime | None]

    creator: Mapped[User | None] = relationship(foreign_keys=[created_by], lazy="selectin", viewonly=True)

    @property
    def created_by_name(self) -> str | None:
        return self.creator.full_name if self.creator else None
