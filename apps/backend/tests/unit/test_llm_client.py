"""Client LLM (API tương thích OpenAI) qua httpx, thử bằng transport giả: không gọi mạng."""

import json
from typing import Any

import httpx
import pytest

from tutor_backend.ai import llm_client
from tutor_backend.ai.llm_client import (
    LLMError,
    LLMOutputError,
    OpenAICompatibleClient,
    mask_contacts,
    unmask_contacts,
)

SCHEMA = {"type": "object", "properties": {"steps": {"type": "array"}}}


@pytest.fixture(autouse=True)
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Không chờ thật khi dịch vụ báo bận; trả danh sách số giây đáng lẽ phải chờ."""
    seconds: list[float] = []
    monkeypatch.setattr(llm_client.time, "sleep", seconds.append)
    return seconds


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
        (httpx.Response(402, text="billing"), LLMError, "hết tiền"),
        (reply('{"steps": ['), LLMOutputError, "không phải JSON"),
        (reply('{"steps": []}', finish="length"), LLMOutputError, "bị cắt"),
        (reply("  "), LLMOutputError, "rỗng"),
    ],
)
def test_errors_are_reported_in_vietnamese(response: httpx.Response, error: type, message: str):
    with pytest.raises(error, match=message):
        client(lambda _: response).complete_json("s", "u", SCHEMA, "x")


def test_busy_service_is_called_again_after_the_requested_wait(waits: list[float]):
    replies = [
        httpx.Response(429, headers={"retry-after": "7"}),
        httpx.Response(529),
        reply('{"steps": []}'),
    ]
    assert client(lambda _: replies.pop(0)).complete_json("s", "u", SCHEMA, "x").data == {"steps": []}
    assert waits == [7.0, 10.0]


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


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("gọi 0823000111.", "gọi SO_LIEN_HE_1."),
        ("0901 000 222 hoặc 0901.000.222", "SO_LIEN_HE_1 hoặc SO_LIEN_HE_2"),
        ("0823000111, 0823000112, 0823000111", "SO_LIEN_HE_1, SO_LIEN_HE_2, SO_LIEN_HE_1"),
        ('"CCCD": "001200000345"', '"CCCD": "SO_LIEN_HE_1"'),
        ("gửi hoc.vien@vi-du.com.vn nhé", "gửi EMAIL_1 nhé"),
    ],
)
def test_contacts_are_masked_and_restored(text: str, masked: str):
    result, originals = mask_contacts(text)
    assert result == masked
    assert unmask_contacts({"steps": [{"task": result}, 3]}, originals) == {"steps": [{"task": text}, 3]}


@pytest.mark.parametrize(
    "text",
    ["=ROUND(A1*0.0823000111,2)", "12000000000 đồng", "0,0823000111", "$B$4:$D$10", "25/12/2026", "#,##0.00"],
)
def test_amounts_formulas_and_formats_are_not_masked(text: str):
    assert mask_contacts(text) == (text, {})


def test_service_sees_codes_and_the_answer_gets_the_numbers_back():
    sent: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content)["messages"][1]["content"])
        return reply('{"steps": [{"task": "Nhập SO_LIEN_HE_1 vào cột SĐT, bỏ qua SO_LIEN_HE_9"}]}')

    response = client(handler).complete_json("hệ thống", "Số ĐT: 0823000111", SCHEMA, "step_writing")
    assert sent == ["Số ĐT: SO_LIEN_HE_1"]
    assert response.data == {"steps": [{"task": "Nhập 0823000111 vào cột SĐT, bỏ qua SO_LIEN_HE_9"}]}
