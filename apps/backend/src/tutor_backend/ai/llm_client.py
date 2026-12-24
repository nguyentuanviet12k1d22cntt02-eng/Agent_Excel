"""Gọi LLM qua API tương thích OpenAI (`POST {base_url}/chat/completions`) và nhận về một đối tượng JSON.

Dùng httpx (đã có sẵn), không cần SDK của nhà cung cấp. Địa chỉ, mô hình và khóa do
`services/ai_settings_service.py` đưa vào.
Chỉ Backend gọi LLM; Desktop và luồng soạn thủ công không gọi tới đây.
"""

import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

logger = logging.getLogger(__name__)

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


class LLMError(RuntimeError):
    """Không lấy được kết quả từ LLM (mạng, khóa, giới hạn lượt gọi, trả về không dùng được)."""


class LLMQuotaError(LLMError):
    """Đã dùng hết giới hạn token của tháng (đặt ở trang Cài đặt AI)."""


class LLMOutputError(LLMError):
    """LLM có trả lời nhưng nội dung không dùng được (rỗng, không phải JSON, bị cắt): gọi lại có thể được.

    Lần gọi này vẫn tốn token nên mang theo số token để tính vào giới hạn tháng.
    """

    def __init__(
        self, message: str, *, prompt_tokens: int = 0, completion_tokens: int = 0, duration_ms: int = 0
    ) -> None:
        super().__init__(message)
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens
        self.duration_ms = duration_ms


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
        reasoning_effort: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.model = model
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._api_key = api_key
        self._max_tokens = max_tokens
        self._reasoning_effort = reasoning_effort  # None: theo mặc định của dịch vụ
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
        try:
            body = response.json()
            usage = body.get("usage") or {}
            tokens = (int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0))
        except (ValueError, AttributeError, TypeError) as exc:
            raise LLMError("Địa chỉ dịch vụ AI trả lời không đúng dạng API, kiểm lại địa chỉ") from exc
        try:
            data = _read_answer(body)
        except LLMOutputError as exc:
            raise LLMOutputError(
                str(exc), prompt_tokens=tokens[0], completion_tokens=tokens[1], duration_ms=duration_ms
            ) from exc
        return LLMResponse(data, *tokens, duration_ms)

    def _post(self, system: str, user: str, response_format: dict[str, Any]) -> httpx.Response:
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self._max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": response_format,
        }
        if self._reasoning_effort:
            body["reasoning_effort"] = self._reasoning_effort
        try:
            return self._client.post(self._url, json=body)
        except httpx.TimeoutException as exc:
            raise LLMError("Dịch vụ AI không trả lời kịp (quá thời gian chờ)") from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"Không gọi được dịch vụ AI: {type(exc).__name__}") from exc

    def _raise_for_status(self, response: httpx.Response) -> None:
        if response.status_code < httpx.codes.BAD_REQUEST:
            return
        if response.status_code in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
            raise LLMError("Khóa API của dịch vụ AI không hợp lệ hoặc hết hạn")
        if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
            raise LLMError("Dịch vụ AI đang giới hạn số lượt gọi, thử lại sau")
        # Có dịch vụ chép lại khóa trong câu báo lỗi: che trước khi đưa lên Web, nhật ký
        detail = response.text.replace(self._api_key, "***")[:200]
        raise LLMError(f"Dịch vụ AI báo lỗi {response.status_code}: {detail}")


def _read_answer(body: dict[str, Any]) -> Any:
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
        return json.loads(_FENCE.sub("", content))
    except json.JSONDecodeError as exc:
        raise LLMOutputError(f"AI trả về không phải JSON hợp lệ ({exc.msg})") from exc
