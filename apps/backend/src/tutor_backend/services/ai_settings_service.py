"""Cấu hình dịch vụ AI nhập trên Web, client AI có đếm token và giới hạn tháng (T5.5).

Cấu hình trong bảng `ai_settings` được ưu tiên; chưa lưu lần nào thì dùng `LLM_*` trong `.env` (máy phát
triển). Khóa API lưu dạng mã hóa, không trả về Web và không ghi nhật ký.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from tutor_backend.ai.claude_client import ClaudeClient, is_claude
from tutor_backend.ai.llm_client import (
    LLMClient,
    LLMError,
    LLMOutputError,
    LLMQuotaError,
    LLMResponse,
    OpenAICompatibleClient,
)
from tutor_backend.core.config import Settings
from tutor_backend.core.errors import InvalidError, UnavailableError
from tutor_backend.core.secret_box import SecretUnreadableError, decrypt_secret, encrypt_secret
from tutor_backend.db.base import utcnow
from tutor_backend.models import AiSettings, AiUsage, User
from tutor_backend.models.ai import AI_SETTINGS_ID
from tutor_backend.schemas.ai import (
    AiKeyState,
    AiSettingsOut,
    AiSettingsUpdate,
    AiSource,
    AiTestResult,
    AiUsageMonth,
)

logger = logging.getLogger(__name__)

DEFAULT_TOKEN_LIMIT = 1_000_000  # khoảng 25 bài dài (T5.5: 35 bước tốn chừng 40.000 token)
VIETNAM = timezone(timedelta(hours=7))
TEST_PURPOSE = "connection_test"
TEST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["reply"],
    "properties": {"reply": {"type": "string"}},
}


@dataclass(frozen=True)
class AiConfig:
    """Cấu hình đang có hiệu lực. `api_key` None khi chưa có hoặc không giải mã được."""

    source: AiSource
    enabled: bool
    base_url: str
    model: str
    api_key: str | None
    key_state: AiKeyState
    monthly_token_limit: int

    @property
    def available(self) -> bool:
        return self.enabled and self.api_key is not None


def load_config(db: Session, settings: Settings) -> AiConfig:
    row = db.get(AiSettings, AI_SETTINGS_ID)
    if row is None:
        return _environment_config(settings)
    key, state = None, AiKeyState.MISSING
    if row.api_key_encrypted is not None:
        try:
            key, state = decrypt_secret(row.api_key_encrypted, settings), AiKeyState.SAVED
        except SecretUnreadableError:
            logger.warning("Khóa AI đã lưu không giải mã được: JWT_SECRET đã đổi, cần nhập lại khóa")
            state = AiKeyState.UNREADABLE
    return AiConfig(
        AiSource.DATABASE, row.enabled, row.base_url, row.model, key, state, row.monthly_token_limit
    )


def _environment_config(settings: Settings) -> AiConfig:
    key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else None
    ready = settings.llm_ready
    return AiConfig(
        source=AiSource.ENVIRONMENT if ready else AiSource.NONE,
        enabled=ready,
        base_url=settings.llm_base_url.strip(),
        model=settings.llm_model.strip(),
        api_key=key if ready else None,
        key_state=AiKeyState.SAVED if ready else AiKeyState.MISSING,
        monthly_token_limit=DEFAULT_TOKEN_LIMIT,
    )


def settings_out(db: Session, settings: Settings) -> AiSettingsOut:
    config = load_config(db, settings)
    row = db.get(AiSettings, AI_SETTINGS_ID)
    editor = db.get(User, row.updated_by) if row is not None and row.updated_by is not None else None
    return AiSettingsOut(
        source=config.source,
        enabled=config.enabled,
        available=config.available,
        base_url=config.base_url,
        model=config.model,
        key_state=config.key_state,
        monthly_token_limit=config.monthly_token_limit,
        updated_at=row.updated_at if row is not None else None,
        updated_by_name=editor.full_name if editor is not None else None,
        usage=usage_this_month(db),
    )


def save_settings(db: Session, settings: Settings, body: AiSettingsUpdate, user: User) -> AiSettingsOut:
    current = load_config(db, settings)
    key = body.api_key.get_secret_value() if body.api_key is not None else None
    if key is None:
        # Không gửi khóa cũ tới máy chủ khác: đổi địa chỉ thì phải nhập lại khóa
        if current.key_state != AiKeyState.MISSING and _origin(current.base_url) != _origin(body.base_url):
            raise InvalidError("Đổi địa chỉ dịch vụ AI thì phải nhập lại khóa API", code="ai_key_required")
        key = current.api_key
    if body.enabled and key is None:
        raise InvalidError("Chưa có khóa API: nhập khóa rồi mới bật được AI", code="ai_key_required")
    row = db.get(AiSettings, AI_SETTINGS_ID) or AiSettings(id=AI_SETTINGS_ID)
    row.enabled = body.enabled
    row.base_url = body.base_url
    row.model = body.model
    row.monthly_token_limit = body.monthly_token_limit
    if key is not None:
        row.api_key_encrypted = encrypt_secret(key, settings)
    row.updated_by = user.id
    db.add(row)
    db.commit()
    return settings_out(db, settings)


def delete_key(db: Session, settings: Settings, user: User) -> AiSettingsOut:
    """Xóa khóa và tắt AI. Vẫn giữ một dòng cấu hình để khóa trong `.env` (nếu có) không tự bật lại."""
    current = load_config(db, settings)
    row = db.get(AiSettings, AI_SETTINGS_ID) or AiSettings(
        id=AI_SETTINGS_ID,
        base_url=current.base_url,
        model=current.model,
        monthly_token_limit=current.monthly_token_limit,
    )
    row.enabled = False
    row.api_key_encrypted = None
    row.updated_by = user.id
    db.add(row)
    db.commit()
    return settings_out(db, settings)


def usage_this_month(db: Session) -> AiUsageMonth:
    start = _month_start()
    calls, prompt, completion = db.execute(
        select(
            func.count(),
            func.coalesce(func.sum(AiUsage.prompt_tokens), 0),
            func.coalesce(func.sum(AiUsage.completion_tokens), 0),
        ).where(AiUsage.created_at >= start)
    ).one()
    failed = db.scalar(
        select(func.count()).select_from(AiUsage).where(AiUsage.created_at >= start, AiUsage.ok.is_(False))
    )
    return AiUsageMonth(
        month=start.astimezone(VIETNAM).strftime("%Y-%m"),
        calls=calls,
        failed_calls=failed or 0,
        prompt_tokens=int(prompt),
        completion_tokens=int(completion),
        total_tokens=int(prompt) + int(completion),
    )


def _month_start() -> datetime:
    """Đầu tháng này theo giờ Việt Nam, đổi về UTC."""
    local = utcnow().astimezone(VIETNAM)
    return local.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)


def _origin(url: str) -> tuple[str, str | None, int | None]:
    parts = urlsplit(url)
    return parts.scheme, parts.hostname, parts.port


class MeteredClient:
    """Bọc client AI: ghi số token mỗi lần gọi và chặn khi đã dùng hết giới hạn tháng.

    Giới hạn chỉ kiểm ở lần gọi đầu của một lượt soạn (mỗi request một client), để bài đang soạn dở không
    mất phần đã viết. Ghi bằng phiên CSDL riêng nên lượt soạn lỗi vẫn tính token đã tốn.
    """

    def __init__(
        self,
        inner: LLMClient,
        sessions: sessionmaker[Session],
        user_id: uuid.UUID,
        monthly_token_limit: int | None,
    ) -> None:
        self.model = inner.model
        self._inner = inner
        self._sessions = sessions
        self._user_id = user_id
        self._limit = monthly_token_limit  # None: không chặn (thử kết nối)
        self._checked = False

    def complete_json(self, system: str, user: str, schema: dict[str, Any], schema_name: str) -> LLMResponse:
        self._check_limit()
        try:
            response = self._inner.complete_json(system, user, schema, schema_name)
        except LLMOutputError as exc:  # trả lời hỏng vẫn tốn token
            self._record(schema_name, exc.prompt_tokens, exc.completion_tokens, exc.duration_ms, ok=False)
            raise
        except LLMError:
            self._record(schema_name, 0, 0, 0, ok=False)
            raise
        self._record(
            schema_name, response.prompt_tokens, response.completion_tokens, response.duration_ms, ok=True
        )
        return response

    def _check_limit(self) -> None:
        if self._checked or self._limit is None:
            return
        with self._sessions() as db:
            used = usage_this_month(db).total_tokens
        if used >= self._limit:
            raise LLMQuotaError(
                f"Tháng này đã dùng {_number(used)} token AI, hết giới hạn {_number(self._limit)}."
                " Quản trị viên tăng giới hạn ở trang Cài đặt AI hoặc chờ sang tháng"
            )
        self._checked = True

    def _record(self, purpose: str, prompt: int, completion: int, duration_ms: int, *, ok: bool) -> None:
        with self._sessions() as db:
            db.add(
                AiUsage(
                    user_id=self._user_id,
                    purpose=purpose,
                    model=self.model,
                    prompt_tokens=prompt,
                    completion_tokens=completion,
                    duration_ms=duration_ms,
                    ok=ok,
                )
            )
            db.commit()


def _number(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def build_client(
    config: AiConfig,
    settings: Settings,
    sessions: sessionmaker[Session],
    user_id: uuid.UUID,
    *,
    limited: bool = True,
) -> LLMClient | None:
    """Client theo cấu hình; None khi chưa có khóa. `limited=False` cho lần thử kết nối."""
    if config.api_key is None:
        return None
    connect = ClaudeClient if is_claude(config.base_url) else OpenAICompatibleClient
    inner = connect(
        base_url=config.base_url,
        api_key=config.api_key,
        model=config.model,
        timeout=settings.llm_timeout_seconds,
        max_tokens=settings.llm_max_tokens,
    )
    return MeteredClient(inner, sessions, user_id, config.monthly_token_limit if limited else None)


def try_connection(
    db: Session, settings: Settings, sessions: sessionmaker[Session], user: User
) -> AiTestResult:
    """Gọi thử một câu rất ngắn bằng cấu hình đã lưu, kể cả khi AI đang tắt."""
    config = load_config(db, settings)
    client = build_client(config, settings, sessions, user.id, limited=False)
    if client is None:
        raise UnavailableError("Chưa có khóa API để thử", code="ai_unavailable")
    try:
        response = client.complete_json(
            "Bạn kiểm tra kết nối. Trả lời đúng một đối tượng JSON.",
            'Trả về {"reply": "ok"}.',
            TEST_SCHEMA,
            TEST_PURPOSE,
        )
    except LLMError as exc:
        return AiTestResult(ok=False, model=config.model, message=str(exc), duration_ms=0, total_tokens=0)
    return AiTestResult(
        ok=True,
        model=config.model,
        message="Kết nối được, mô hình trả lời đúng dạng",
        duration_ms=response.duration_ms,
        total_tokens=response.prompt_tokens + response.completion_tokens,
    )
