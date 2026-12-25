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

# Dịch vụ đang bận hoặc giới hạn lượt gọi: chờ rồi gọi lại, để một lần nghẽn không làm hỏng cả bài đang soạn
_BUSY = frozenset({429, 503, 529})
_RETRY_DELAYS = (3.0, 10.0)
_MAX_RETRY_DELAY = 30.0

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")

# Thông tin liên hệ, định danh che trước khi gửi ra ngoài: số điện thoại Việt Nam (có thể cách bằng dấu
# cách, chấm, gạch), số CCCD 12 chữ số, email. Số tiền không bắt đầu bằng 0 nên không bị che nhầm.
_CONTACT = re.compile(
    r"(?P<so>(?<![\w.,])(?:0[235789]\d{2}(?:[ .-]?\d{3}){2}|0\d{11})(?![\w]|[.,]\d))"
    r"|(?P<email>[\w.+-]+@[\w-]+(?:\.[\w-]+)+)"
)
_PLACEHOLDER = re.compile(r"\b(?:SO_LIEN_HE|EMAIL)_\d+\b")


def mask_contacts(text: str) -> tuple[str, dict[str, str]]:
    """Thay số điện thoại, số CCCD và email bằng mã tạm (SO_LIEN_HE_1, EMAIL_2); trả kèm bảng mã → chữ gốc.

    Dùng mã thay vì xóa để AI vẫn nhắc được đúng số trong lời, rồi `unmask_contacts` trả lại chữ gốc.
    """
    codes: dict[str, str] = {}

    def hide(match: re.Match[str]) -> str:
        prefix = "SO_LIEN_HE" if match.lastgroup == "so" else "EMAIL"
        return codes.setdefault(match.group(), f"{prefix}_{len(codes) + 1}")

    masked = _CONTACT.sub(hide, text)
    return masked, {code: original for original, code in codes.items()}


def unmask_contacts(data: Any, originals: dict[str, str]) -> Any:
    """Trả chữ gốc vào mọi chuỗi của câu trả lời; mã lạ để nguyên."""
    if isinstance(data, str):
        return _PLACEHOLDER.sub(lambda match: originals.get(match.group(), match.group()), data)
    if isinstance(data, list):
        return [unmask_contacts(item, originals) for item in data]
    if isinstance(data, dict):
        return {key: unmask_contacts(value, originals) for key, value in data.items()}
    return data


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


class LLMTruncatedError(LLMOutputError):
    """Câu trả lời dài hơn `max_tokens` nên bị cắt: gửi lại y nguyên dễ bị cắt tiếp, nên chia nhỏ việc."""


@dataclass(frozen=True)
class LLMResponse:
    data: Any
    prompt_tokens: int
    completion_tokens: int
    duration_ms: int


TRUNCATED = "AI viết quá dài nên bị cắt giữa chừng"


class LLMClient(Protocol):
    model: str

    def complete_json(
        self, system: str, user: str, schema: dict[str, Any], schema_name: str
    ) -> LLMResponse: ...


class OpenAICompatibleClient:
    PATH = "/chat/completions"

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
        self._url = base_url.rstrip("/") + self.PATH
        self._api_key = api_key
        self._max_tokens = max_tokens
        self._reasoning_effort = reasoning_effort  # None: theo mặc định của dịch vụ
        self._client = httpx.Client(timeout=timeout, transport=transport, headers=self._headers(api_key))

    def _headers(self, api_key: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {api_key}"}

    def complete_json(self, system: str, user: str, schema: dict[str, Any], schema_name: str) -> LLMResponse:
        user, originals = mask_contacts(user)
        start = time.perf_counter()
        response = self._ask(system, user, schema, schema_name)
        duration_ms = int((time.perf_counter() - start) * 1000)
        self._raise_for_status(response)
        try:
            body = response.json()
            tokens = self._tokens(body.get("usage") or {})
        except (ValueError, AttributeError, TypeError) as exc:
            raise LLMError("Địa chỉ dịch vụ AI trả lời không đúng dạng API, kiểm lại địa chỉ") from exc
        try:
            data = parse_json(self._answer_text(body))
        except LLMOutputError as exc:
            raise type(exc)(
                str(exc), prompt_tokens=tokens[0], completion_tokens=tokens[1], duration_ms=duration_ms
            ) from exc
        if originals:
            data = unmask_contacts(data, originals)
        return LLMResponse(data, *tokens, duration_ms)

    def _ask(self, system: str, user: str, schema: dict[str, Any], schema_name: str) -> httpx.Response:
        structured = {
            "type": "json_schema",
            "json_schema": {"name": schema_name, "strict": True, "schema": schema},
        }
        response = self._chat(system, user, structured)
        if response.status_code == httpx.codes.BAD_REQUEST and "response_format" in response.text:
            # Dịch vụ không nhận lược đồ ở chế độ strict: chuyển sang JSON tự do, đưa lược đồ vào lời nhắc
            logger.warning("LLM không nhận json_schema, chuyển sang json_object")
            schema_text = json.dumps(schema, ensure_ascii=False)
            system = f"{system}\n\nTrả về đúng một đối tượng JSON theo lược đồ:\n{schema_text}"
            response = self._chat(system, user, {"type": "json_object"})
        return response

    def _tokens(self, usage: dict[str, Any]) -> tuple[int, int]:
        return int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)

    def _answer_text(self, body: dict[str, Any]) -> str:
        try:
            choice = body["choices"][0]
            content = choice["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMOutputError("AI trả lời sai cấu trúc API") from exc
        if choice.get("finish_reason") == "length":
            raise LLMTruncatedError(TRUNCATED)
        return content

    def _chat(self, system: str, user: str, response_format: dict[str, Any]) -> httpx.Response:
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self._max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": response_format,
        }
        if self._reasoning_effort:
            body["reasoning_effort"] = self._reasoning_effort
        return self._post(body)

    def _post(self, body: dict[str, Any]) -> httpx.Response:
        for delay in _RETRY_DELAYS:
            response = self._post_once(body)
            if response.status_code not in _BUSY:
                return response
            time.sleep(_retry_after(response, delay))
        return self._post_once(body)

    def _post_once(self, body: dict[str, Any]) -> httpx.Response:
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
        if response.status_code == httpx.codes.PAYMENT_REQUIRED or "credit balance" in response.text:
            raise LLMError("Tài khoản dịch vụ AI đã hết tiền, nạp thêm rồi thử lại")
        # Có dịch vụ chép lại khóa trong câu báo lỗi: che trước khi đưa lên Web, nhật ký
        detail = response.text.replace(self._api_key, "***")[:200]
        raise LLMError(f"Dịch vụ AI báo lỗi {response.status_code}: {detail}")


def _retry_after(response: httpx.Response, default: float) -> float:
    """Số giây dịch vụ dặn chờ (`retry-after`), không quá `_MAX_RETRY_DELAY`; không dặn thì theo `default`."""
    try:
        return min(max(float(response.headers["retry-after"]), 0.0), _MAX_RETRY_DELAY)
    except KeyError, ValueError:
        return default


def parse_json(content: str) -> Any:
    content = content.strip()
    if not content:
        raise LLMOutputError("AI trả về nội dung rỗng")
    try:
        return json.loads(_FENCE.sub("", content))
    except json.JSONDecodeError as exc:
        raise LLMOutputError(f"AI trả về không phải JSON hợp lệ ({exc.msg})") from exc
