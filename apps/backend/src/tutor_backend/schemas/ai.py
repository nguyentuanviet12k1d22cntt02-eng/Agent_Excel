"""Schema cấu hình dịch vụ AI (openapi.yaml: AiStatus, AiSettings, AiSettingsUpdate, AiTestResult)."""

import re
from datetime import datetime
from enum import StrEnum
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, Field, SecretStr

MIN_TOKEN_LIMIT = 10_000
MAX_TOKEN_LIMIT = 1_000_000_000
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
_KEY = re.compile(
    r"[\x21-\x7e]{8,500}"
)  # gửi trong header Authorization: chỉ ký tự ASCII, không khoảng trắng


def _service_url(value: str) -> str:
    """Địa chỉ API dạng https://máy-chủ/v1; http chỉ cho dịch vụ chạy ngay trên máy (Ollama)."""
    url = value.strip().rstrip("/")
    try:
        parts = urlsplit(url)
        host, _ = parts.hostname, parts.port  # .port báo lỗi khi số cổng sai
    except ValueError:
        raise ValueError("Địa chỉ dịch vụ AI không hợp lệ") from None
    if not host or parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("Địa chỉ dịch vụ AI không hợp lệ, cần dạng https://…/v1")
    if parts.scheme != "https" and not (parts.scheme == "http" and host in _LOCAL_HOSTS):
        raise ValueError("Địa chỉ dịch vụ AI phải bắt đầu bằng https://")
    return url


def _api_key(value: SecretStr) -> SecretStr:
    key = value.get_secret_value().strip()
    if not _KEY.fullmatch(key):
        raise ValueError("Khóa API không đúng dạng: cần 8–500 ký tự, không dấu, không khoảng trắng")
    return SecretStr(key)


def _model_name(value: str) -> str:
    name = value.strip()
    if not name:
        raise ValueError("Chưa nhập tên mô hình")
    return name


class AiStatus(BaseModel):
    available: bool
    model: str | None


class AiSource(StrEnum):
    DATABASE = "database"  # nhập ở trang Cài đặt AI
    ENVIRONMENT = "environment"  # LLM_* trong .env của máy chủ
    NONE = "none"


class AiKeyState(StrEnum):
    MISSING = "missing"
    SAVED = "saved"
    UNREADABLE = "unreadable"  # JWT_SECRET đã đổi: phải nhập lại khóa


class AiUsageMonth(BaseModel):
    month: str  # 2026-12, theo giờ Việt Nam
    calls: int
    failed_calls: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class AiSettingsOut(BaseModel):
    """Không bao giờ có khóa API, chỉ có trạng thái của khóa."""

    source: AiSource
    enabled: bool
    available: bool
    base_url: str
    model: str
    key_state: AiKeyState
    monthly_token_limit: int
    updated_at: datetime | None
    updated_by_name: str | None
    usage: AiUsageMonth


class AiSettingsUpdate(BaseModel):
    enabled: bool
    base_url: Annotated[str, Field(max_length=300), AfterValidator(_service_url)]
    model: Annotated[str, Field(max_length=100), AfterValidator(_model_name)]
    # null hoặc không gửi: giữ khóa đã lưu
    api_key: Annotated[SecretStr, AfterValidator(_api_key)] | None = None
    monthly_token_limit: int = Field(ge=MIN_TOKEN_LIMIT, le=MAX_TOKEN_LIMIT)


class AiTestResult(BaseModel):
    ok: bool
    model: str
    message: str
    duration_ms: int
    total_tokens: int
