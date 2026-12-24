"""Cấu hình Backend, đọc từ biến môi trường và `apps/backend/.env` (quy tắc code 2.4 mục 3).

Mẫu: `.env.example` ở gốc repo. Không đọc `os.environ` rải rác ở nơi khác.
"""

import logging
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parents[3]  # apps/backend
ENV_FILE = BACKEND_DIR / ".env"
DEFAULT_STORAGE_DIR = BACKEND_DIR / "storage"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    # ----- CSDL và kho file -----
    # Bỏ trống: SQLite trong apps/backend/storage/ (phát triển). Triển khai: postgresql+psycopg://...
    database_url: str = ""
    storage_dir: Path = DEFAULT_STORAGE_DIR
    database_echo: bool = False
    # Lưu nội dung file tải lên trong CSDL (bảng stored_files), thư mục STORAGE_DIR chỉ làm bộ đệm. Để trống:
    # bật khi dùng PostgreSQL (máy chủ thuê như Render gói Free không có ổ đĩa lâu dài), tắt với SQLite.
    files_in_database: bool | None = None
    max_upload_mb: int = 20  # mỗi file tải lên

    # ----- Xác thực (kien-truc.md mục 2: access 60 phút, refresh 14 ngày) -----
    jwt_secret: SecretStr | None = None
    access_token_minutes: int = 60
    refresh_token_days: int = 14

    # ----- Web quản trị khi phát triển (Vite) -----
    cors_origins: list[str] = ["http://localhost:5173"]

    # ----- Tiến trình nền (lập chỉ mục giáo trình) -----
    job_workers: int = 2

    # ----- AI viết lời cho quy trình (T5.5): API tương thích OpenAI (/chat/completions) -----
    # Chỉ dùng khi chưa lưu cấu hình ở trang Cài đặt AI (bảng ai_settings). Thiếu một trong ba giá trị đầu thì
    # AI tắt; luồng soạn thủ công không bao giờ gọi tới đây.
    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: SecretStr | None = None
    llm_timeout_seconds: float = 120.0
    llm_max_tokens: int = 24000

    @property
    def llm_ready(self) -> bool:
        return bool(self.llm_base_url.strip() and self.llm_model.strip() and self.llm_api_key)

    @field_validator("jwt_secret", "llm_api_key", mode="before")
    @classmethod
    def _blank_secret_is_none(cls, value: object) -> object:
        return None if value in ("", None) else value

    @field_validator("database_url", mode="after")
    @classmethod
    def _postgres_uses_psycopg(cls, value: str) -> str:
        # Supabase, Render đưa chuỗi postgresql://... ; SQLAlchemy cần ghi rõ driver psycopg 3 đã cài
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value.removeprefix(prefix)
        return value

    @field_validator("storage_dir", mode="before")
    @classmethod
    def _blank_storage_dir_is_default(cls, value: object) -> object:
        # STORAGE_DIR= (để trống trong .env) không được hiểu là thư mục hiện tại
        return DEFAULT_STORAGE_DIR if value in ("", None) else value

    @model_validator(mode="after")
    def _fill_defaults(self) -> Settings:
        if not self.database_url:
            self.database_url = f"sqlite:///{(self.storage_dir / 'dev.db').as_posix()}"
        if self.jwt_secret is None:
            # Chỉ để chạy thử: token mất hiệu lực sau mỗi lần khởi động lại
            logger.warning("JWT_SECRET chưa đặt trong .env: dùng khóa ngẫu nhiên tạm thời")
            self.jwt_secret = SecretStr(secrets.token_urlsafe(32))
        return self

    @property
    def files_dir(self) -> Path:
        """Thư mục lưu file tải lên (xlsx, pdf, docx), tên file theo id."""
        return self.storage_dir / "files"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def store_files_in_database(self) -> bool:
        return self.files_in_database if self.files_in_database is not None else not self.is_sqlite


@lru_cache
def get_settings() -> Settings:
    return Settings()
