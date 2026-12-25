"""Client gọi Claude qua `/v1/messages`, thử bằng transport giả: không gọi mạng."""

import json
from typing import Any

import httpx
import pytest

from tutor_backend.ai.claude_client import ClaudeClient, is_claude
from tutor_backend.ai.llm_client import LLMError, LLMOutputError, LLMTruncatedError

SCHEMA = {"type": "object", "properties": {"steps": {"type": "array"}}}


def client(handler: Any, **options: Any) -> ClaudeClient:
    settings = {"base_url": "https://api.anthropic.com/v1/", "api_key": "khoa-thu", "model": "mo-hinh-thu"}
    return ClaudeClient(
        **settings, timeout=5, max_tokens=100, transport=httpx.MockTransport(handler), **options
    )


def reply(text: str, stop: str = "end_turn") -> httpx.Response:
    content = [{"type": "thinking", "thinking": "", "signature": "x"}, {"type": "text", "text": text}]
    usage = {"input_tokens": 11, "output_tokens": 7}
    return httpx.Response(200, json={"content": content, "stop_reason": stop, "usage": usage})


def test_posts_message_with_schema_and_skips_thinking_blocks():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply('{"steps": ["gọi SO_LIEN_HE_1"]}')

    ai = client(handler, reasoning_effort="low")
    response = ai.complete_json("hệ thống", "số 0823000111", SCHEMA, "x")
    assert response.data == {"steps": ["gọi 0823000111"]}
    assert (response.prompt_tokens, response.completion_tokens) == (11, 7)
    (request,) = seen
    assert str(request.url) == "https://api.anthropic.com/v1/messages"
    assert request.headers["x-api-key"] == "khoa-thu" and "anthropic-version" in request.headers
    assert "authorization" not in request.headers
    body = json.loads(request.content)
    assert body["system"] == "hệ thống"
    assert body["messages"] == [{"role": "user", "content": "số SO_LIEN_HE_1"}]
    assert body["output_config"] == {"format": {"type": "json_schema", "schema": SCHEMA}, "effort": "low"}


@pytest.mark.parametrize(
    ("response", "error", "message"),
    [
        (reply('{"steps": [', stop="max_tokens"), LLMTruncatedError, "bị cắt"),
        (reply("", stop="schema_enforcement_failed"), LLMOutputError, "dừng giữa chừng"),
        (reply("", stop="refusal"), LLMError, "từ chối"),
        (httpx.Response(401, text="invalid x-api-key"), LLMError, "Khóa API"),
        (httpx.Response(400, text="Your credit balance is too low"), LLMError, "hết tiền"),
    ],
)
def test_errors_are_reported_in_vietnamese(response: httpx.Response, error: type, message: str):
    with pytest.raises(error, match=message) as caught:
        client(lambda _: response).complete_json("s", "u", SCHEMA, "x")
    assert type(caught.value) is error


def test_only_the_anthropic_host_uses_this_client():
    assert is_claude("https://api.anthropic.com") and is_claude(" https://api.anthropic.com/v1/ ")
    assert not is_claude("https://dich-vu.test/v1") and not is_claude(
        "https://api.anthropic.com.gia-mao.test"
    )
