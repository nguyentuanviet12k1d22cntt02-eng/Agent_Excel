"""Gọi LLM qua API tương thích OpenAI (`POST {base_url}/chat/completions`) và nhận về một đối tượng JSON.

Dùng httpx (đã có sẵn), không cần SDK của nhà cung cấp. Địa chỉ, mô hình và khóa chỉ đọc từ cấu hình (`.env`).
Chỉ Backend gọi LLM; Desktop và luồng soạn thủ công không gọi tới đây.
"""

import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from tutor_backend.core.config import Settings

logger = logging.getLogger(__name__)

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


class LLMError(RuntimeError):
    """Không lấy được kết quả từ LLM (mạng, khóa, giới hạn lượt gọi, trả về không dùng được)."""


class LLMOutputError(LLMError):
    """LLM có trả lời nhưng nội dung không dùng được (rỗng, không phải JSON, bị cắt): gọi lại có thể được."""


@dataclass(frozen=True)
class LLMResponse:
    data: Any
    prompt_tokens: int
    completion_tokens: int
    duration_ms: int


class LLMClient(Protocol):
    model: str

    def complete_json(
        self, system: str, user: str, schema: dict[str, Any], schema_name: str
    ) -> LLMResponse: ...


class OpenAICompatibleClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float,
        max_tokens: int,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.model = model
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._max_tokens = max_tokens
        self._client = httpx.Client(
            timeout=timeout, transport=transport, headers={"Authorization": f"Bearer {api_key}"}
        )

    def complete_json(self, system: str, user: str, schema: dict[str, Any], schema_name: str) -> LLMResponse:
        structured = {
            "type": "json_schema",
            "json_schema": {"name": schema_name, "strict": True, "schema": schema},
        }
        start = time.perf_counter()
        response = self._post(system, user, structured)
        if response.status_code == httpx.codes.BAD_REQUEST and "response_format" in response.text:
            # Dịch vụ không nhận lược đồ ở chế độ strict: chuyển sang JSON tự do, đưa lược đồ vào lời nhắc
            logger.warning("LLM không nhận json_schema, chuyển sang json_object")
            schema_text = json.dumps(schema, ensure_ascii=False)
            system = f"{system}\n\nTrả về đúng một đối tượng JSON theo lược đồ:\n{schema_text}"
            response = self._post(system, user, {"type": "json_object"})
        duration_ms = int((time.perf_counter() - start) * 1000)
        self._raise_for_status(response)
        body = response.json()
        usage = body.get("usage") or {}
        tokens = (int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0))
        try:
            choice = body["choices"][0]
            content = (choice["message"]["content"] or "").strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMOutputError("AI trả lời sai cấu trúc API") from exc
        if choice.get("finish_reason") == "length":
            raise LLMOutputError("AI viết quá dài nên bị cắt giữa chừng")
        if not content:
            raise LLMOutputError("AI trả về nội dung rỗng")
        try:
            data = json.loads(_FENCE.sub("", content))
        except json.JSONDecodeError as exc:
            raise LLMOutputError(f"AI trả về không phải JSON hợp lệ ({exc.msg})") from exc
        return LLMResponse(data, *tokens, duration_ms)

    def _post(self, system: str, user: str, response_format: dict[str, Any]) -> httpx.Response:
        body = {
            "model": self.model,
            "max_tokens": self._max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": response_format,
        }
        try:
            return self._client.post(self._url, json=body)
        except httpx.TimeoutException as exc:
            raise LLMError("Dịch vụ AI không trả lời kịp (quá thời gian chờ)") from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"Không gọi được dịch vụ AI: {type(exc).__name__}") from exc

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        if response.status_code < httpx.codes.BAD_REQUEST:
            return
        if response.status_code in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
            raise LLMError("Khóa API của dịch vụ AI không hợp lệ hoặc hết hạn")
        if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
            raise LLMError("Dịch vụ AI đang giới hạn số lượt gọi, thử lại sau")
        raise LLMError(f"Dịch vụ AI báo lỗi {response.status_code}: {response.text[:200]}")


def client_from_settings(settings: Settings) -> LLMClient | None:
    """Client theo cấu hình; None khi thiếu địa chỉ, mô hình hoặc khóa (tính năng AI tắt)."""
    if not settings.llm_ready or settings.llm_api_key is None:
        return None
    return OpenAICompatibleClient(
        base_url=settings.llm_base_url.strip(),
        api_key=settings.llm_api_key.get_secret_value(),
        model=settings.llm_model.strip(),
        timeout=settings.llm_timeout_seconds,
        max_tokens=settings.llm_max_tokens,
    )
