"""Client LLM (API tương thích OpenAI) qua httpx, thử bằng transport giả: không gọi mạng."""

import json
from typing import Any

import httpx
import pytest

from tutor_backend.ai.llm_client import LLMError, LLMOutputError, OpenAICompatibleClient

SCHEMA = {"type": "object", "properties": {"steps": {"type": "array"}}}


def client(handler: Any) -> OpenAICompatibleClient:
    return OpenAICompatibleClient(
        base_url="http://may-chu-ai.test/v1/",
        api_key="khoa-thu",
        model="mo-hinh-thu",
        timeout=5,
        max_tokens=100,
        transport=httpx.MockTransport(handler),
    )


def reply(content: str, finish: str = "stop") -> httpx.Response:
    body = {
        "choices": [{"message": {"content": content}, "finish_reason": finish}],
        "usage": {"prompt_tokens": 11, "completion_tokens": 7},
    }
    return httpx.Response(200, json=body)


def test_posts_chat_completion_with_json_schema_and_parses_fenced_json():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply('```json\n{"steps": []}\n```')

    response = client(handler).complete_json("hệ thống", "người dùng", SCHEMA, "step_writing")
    assert (response.data, response.prompt_tokens, response.completion_tokens) == ({"steps": []}, 11, 7)
    (request,) = seen
    assert str(request.url) == "http://may-chu-ai.test/v1/chat/completions"
    assert request.headers["Authorization"] == "Bearer khoa-thu"
    body = json.loads(request.content)
    assert body["model"] == "mo-hinh-thu"
    assert body["response_format"]["json_schema"]["name"] == "step_writing"


def test_falls_back_to_json_object_when_schema_mode_is_refused():
    formats: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        kind = json.loads(request.content)["response_format"]["type"]
        formats.append(kind)
        if kind == "json_schema":
            return httpx.Response(400, text="response_format json_schema not supported")
        return reply('{"steps": [1]}')

    assert client(handler).complete_json("s", "u", SCHEMA, "x").data == {"steps": [1]}
    assert formats == ["json_schema", "json_object"]


@pytest.mark.parametrize(
    ("response", "error", "message"),
    [
        (httpx.Response(401, text="bad key"), LLMError, "Khóa API"),
        (httpx.Response(429, text="slow down"), LLMError, "giới hạn số lượt"),
        (reply('{"steps": ['), LLMOutputError, "không phải JSON"),
        (reply('{"steps": []}', finish="length"), LLMOutputError, "bị cắt"),
        (reply("  "), LLMOutputError, "rỗng"),
    ],
)
def test_errors_are_reported_in_vietnamese(response: httpx.Response, error: type, message: str):
    with pytest.raises(error, match=message):
        client(lambda _: response).complete_json("s", "u", SCHEMA, "x")


def test_unusable_answer_still_reports_tokens_spent():
    with pytest.raises(LLMOutputError) as caught:
        client(lambda _: reply('{"steps": [')).complete_json("s", "u", SCHEMA, "x")
    assert (caught.value.prompt_tokens, caught.value.completion_tokens) == (11, 7)


def test_wrong_address_is_reported_instead_of_crashing():
    page = httpx.Response(200, text="<html>Trang chủ</html>")
    with pytest.raises(LLMError, match="kiểm lại địa chỉ"):
        client(lambda _: page).complete_json("s", "u", SCHEMA, "x")


def test_key_echoed_by_the_service_is_masked():
    with pytest.raises(LLMError) as caught:
        client(lambda _: httpx.Response(400, text="bad key khoa-thu")).complete_json("s", "u", SCHEMA, "x")
    assert "khoa-thu" not in str(caught.value) and "***" in str(caught.value)


def test_reasoning_effort_is_sent_only_when_set():
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return reply('{"steps": []}')

    for effort in (None, "high"):
        OpenAICompatibleClient(
            base_url="http://may-chu-ai.test/v1",
            api_key="khoa-thu",
            model="mo-hinh-thu",
            timeout=5,
            max_tokens=100,
            reasoning_effort=effort,
            transport=httpx.MockTransport(handler),
        ).complete_json("hệ thống", "người dùng", SCHEMA, "step_writing")
    assert "reasoning_effort" not in bodies[0]
    assert bodies[1]["reasoning_effort"] == "high"
