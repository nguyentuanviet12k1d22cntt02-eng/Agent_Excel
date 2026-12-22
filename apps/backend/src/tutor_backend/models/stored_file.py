"""Bảng `stored_files`: nội dung file tải lên (đề, đáp án, giáo trình, file đề đã phát hành) trong CSDL.

Dùng khi máy chủ không có ổ đĩa lâu dài (Render gói Free: mỗi lần khởi động là ổ đĩa trống). Kho file
(`services/storage.py`) ghi file vào đây và giữ bản sao trên ổ đĩa làm bộ đệm; thiếu bản sao thì đọc lại từ
bảng. `path` là đường dẫn tương đối như các cột `*_file_path` lưu.
"""

from datetime import datetime

from sqlalchemy import Integer, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from tutor_backend.db.base import Base, utcnow


class StoredFile(Base):
    __tablename__ = "stored_files"

    path: Mapped[str] = mapped_column(String(500), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    size: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
