"""Client LLM (API tương thích OpenAI) qua httpx, thử bằng transport giả: không gọi mạng."""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from tutor_backend.ai.llm_client import LLMError, LLMOutputError, OpenAICompatibleClient, client_from_settings
from tutor_backend.core.config import Settings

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


def test_feature_is_off_until_url_model_and_key_are_all_set(tmp_path: Path):
    def settings(**values: str) -> Settings:
        return Settings(_env_file=None, storage_dir=tmp_path, jwt_secret="x" * 32, **values)

    assert client_from_settings(settings()) is None
    assert (
        client_from_settings(settings(llm_base_url="http://a.test/v1", llm_model="m", llm_api_key="")) is None
    )
    ready = client_from_settings(settings(llm_base_url="http://a.test/v1", llm_model="m", llm_api_key="k"))
    assert ready is not None and ready.model == "m"
    assert "khoa-bi-mat" not in repr(settings(llm_api_key="khoa-bi-mat"))
