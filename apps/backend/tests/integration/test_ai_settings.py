"""Trang Cài đặt AI (T5.5): lưu khóa mã hóa, không trả khóa, thử kết nối, đếm token và giới hạn tháng.

Dịch vụ AI giả bằng `httpx.MockTransport`: không gọi mạng.
"""

import json
import logging
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from tutor_backend.ai.llm_client import OpenAICompatibleClient
from tutor_backend.db.base import utcnow
from tutor_backend.models import AiSettings, AiUsage
from tutor_backend.services import ai_settings_service

URL = "/api/v1/ai/settings"
KEY = "khoa-bi-mat-123456"
FORM = {
    "enabled": True,
    "base_url": "https://ai.test/v1",
    "model": "mo-hinh-thu",
    "api_key": KEY,
    "monthly_token_limit": 50_000,
}
FIXTURES = Path(__file__).resolve().parents[4] / "packages/excel_core/tests/fixtures/authoring/cong-thuc"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def admin(make_user, auth) -> dict[str, str]:
    return auth(make_user("admin", full_name="Quản Trị A"))


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> Callable[..., list[httpx.Request]]:
    """Thay dịch vụ AI bằng `handler`; trả danh sách yêu cầu đã gửi."""

    def install(handler: Callable[[httpx.Request], httpx.Response]) -> list[httpx.Request]:
        sent: list[httpx.Request] = []

        def record(request: httpx.Request) -> httpx.Response:
            sent.append(request)
            return handler(request)

        def fake(**options: Any) -> OpenAICompatibleClient:
            return OpenAICompatibleClient(**options, transport=httpx.MockTransport(record))

        monkeypatch.setattr(ai_settings_service, "OpenAICompatibleClient", fake)
        return sent

    return install


def answer(content: object, prompt: int = 900, completion: int = 100) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": json.dumps(content)}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": prompt, "completion_tokens": completion},
        },
    )


def write_steps(request: httpx.Request) -> httpx.Response:
    user = json.loads(request.content)["messages"][1]["content"]
    payload = json.loads(user.split("\n", 1)[1])
    if "viec" in payload:  # khâu lập dàn ý: mỗi việc một bước
        steps = [{"title": "", "items": [item["ma"]], "sources": []} for item in payload["viec"]]
        return answer({"steps": steps, "not_asked": []})
    steps = payload["buoc_can_viet"]
    text = {
        "task": "Làm bài. Từ 10 triệu trở lên ghi Cao, còn lại ghi Thường.",
        "hint1": "Nhớ mục đích.",
        "hint2": "Dùng thẻ Home.",
    }
    return answer(
        {"steps": [{"id": s["id"], "title": f"AI {i}", "arguments": [], **text} for i, s in enumerate(steps)]}
    )


def make_exercise(client: TestClient, headers: dict[str, str]) -> str:
    files = {
        name: (f"{stem}.xlsx", (FIXTURES / f"{stem}.xlsx").read_bytes(), XLSX)
        for name, stem in (("starter_file", "de"), ("solution_file", "dap-an"))
    }
    data = {"code": "ai-cai-dat", "title": "Bảng lương", "sheet_name": "Bang_luong"}
    response = client.post("/api/v1/exercises", data=data, files=files, headers=headers)
    assert response.status_code == 201, response.json()
    return f"/api/v1/exercises/{response.json()['id']}/step-suggestions/ai"


def test_starts_empty_then_saves_encrypted_key_and_never_returns_it(
    client: TestClient, db: Session, admin, caplog
):
    empty = client.get(URL, headers=admin).json()
    assert (empty["source"], empty["key_state"], empty["available"]) == ("none", "missing", False)
    assert empty["usage"]["total_tokens"] == 0

    with caplog.at_level(logging.DEBUG):
        saved = client.put(URL, json=FORM, headers=admin)
    assert saved.status_code == 200, saved.json()
    body = saved.json()
    assert (body["source"], body["key_state"], body["available"]) == ("database", "saved", True)
    assert (body["model"], body["updated_by_name"]) == ("mo-hinh-thu", "Quản Trị A")
    assert KEY not in saved.text + client.get(URL, headers=admin).text + caplog.text
    stored = db.scalars(select(AiSettings)).one().api_key_encrypted
    assert stored is not None and KEY not in stored
    assert client.get("/api/v1/ai/status", headers=admin).json() == {
        "available": True,
        "model": "mo-hinh-thu",
    }


def test_saving_without_key_keeps_it_but_moving_to_another_server_needs_it_again(client: TestClient, admin):
    client.put(URL, json=FORM, headers=admin)
    without_key = {k: v for k, v in FORM.items() if k != "api_key"}
    renamed = client.put(URL, json=without_key | {"model": "khac"}, headers=admin).json()
    assert (renamed["model"], renamed["key_state"]) == ("khac", "saved")
    moved = client.put(URL, json=without_key | {"base_url": "https://noi-khac.test/v1"}, headers=admin)
    assert (moved.status_code, moved.json()["code"]) == (422, "ai_key_required")
    assert client.get(URL, headers=admin).json()["base_url"] == "https://ai.test/v1"


def test_cannot_enable_without_key_and_delete_turns_ai_off(client: TestClient, admin):
    without_key = {k: v for k, v in FORM.items() if k != "api_key"}
    refused = client.put(URL, json=without_key, headers=admin)
    assert (refused.status_code, refused.json()["code"]) == (422, "ai_key_required")
    client.put(URL, json=FORM, headers=admin)
    deleted = client.delete(f"{URL}/key", headers=admin).json()
    assert (deleted["key_state"], deleted["enabled"], deleted["available"]) == ("missing", False, False)
    assert client.get("/api/v1/ai/status", headers=admin).json()["available"] is False


@pytest.mark.parametrize(
    "change",
    [
        {"base_url": "http://ai.test/v1"},
        {"base_url": "https://"},
        {"base_url": "https://ai.test:abc/v1"},
        {"base_url": "https://nguoi:matkhau@ai.test/v1"},
        {"api_key": "khóa có dấu"},
        {"api_key": "co khoang trang"},
        {"model": "  "},
        {"monthly_token_limit": 5},
    ],
)
def test_bad_values_are_rejected_without_echoing_the_key(client: TestClient, admin, change: dict[str, Any]):
    response = client.put(URL, json=FORM | change, headers=admin)
    assert response.status_code == 422
    assert FORM["api_key"] not in response.text
    assert client.get(URL, headers=admin).json()["source"] == "none"


def test_only_admin_reads_or_changes_settings(client: TestClient, make_user, auth):
    teacher = auth(make_user("teacher"))
    for method, path in (("GET", ""), ("PUT", ""), ("DELETE", "/key"), ("POST", "/test")):
        assert client.request(method, URL + path, headers=teacher).status_code == 403
    assert client.get("/api/v1/ai/status", headers=teacher).status_code == 200


def test_connection_test_works_while_ai_is_off_and_reports_service_errors(client: TestClient, admin, service):
    missing = client.post(f"{URL}/test", headers=admin)
    assert (missing.status_code, missing.json()["code"]) == (503, "ai_unavailable")
    client.put(URL, json=FORM | {"enabled": False}, headers=admin)
    sent = service(lambda _: answer({"reply": "ok"}, 20, 5))
    good = client.post(f"{URL}/test", headers=admin).json()
    assert (good["ok"], good["total_tokens"]) == (True, 25)
    assert sent[0].headers["Authorization"] == f"Bearer {KEY}"
    service(lambda _: httpx.Response(401, text=KEY))
    bad = client.post(f"{URL}/test", headers=admin)
    assert bad.json()["ok"] is False
    assert "Khóa API" in bad.json()["message"] and KEY not in bad.text
    usage = client.get(URL, headers=admin).json()["usage"]
    assert (usage["calls"], usage["failed_calls"], usage["total_tokens"]) == (2, 1, 25)


def test_composing_counts_tokens_and_stops_at_the_monthly_limit(client: TestClient, admin, service):
    client.put(URL, json=FORM | {"monthly_token_limit": 10_000}, headers=admin)
    sent = service(lambda request: write_steps(request))
    path = make_exercise(client, admin)
    first = client.post(path, headers=admin)
    assert first.status_code == 200, first.json()
    assert first.json()["steps"][0]["title"] == "AI 0"
    assert client.get(URL, headers=admin).json()["usage"]["total_tokens"] == 2000  # dàn ý, viết lời

    service(lambda _: answer({"reply": "ok"}, 9_000, 0))
    client.post(f"{URL}/test", headers=admin)
    blocked = client.post(path, headers=admin)
    assert (blocked.status_code, blocked.json()["code"]) == (429, "ai_quota_exceeded")
    assert "10.000" in blocked.json()["message"]
    assert len(sent) == 2  # hết giới hạn thì không gọi dịch vụ AI nữa


def test_unusable_answers_count_toward_the_limit(client: TestClient, admin, service):
    client.put(URL, json=FORM, headers=admin)
    broken = {
        "choices": [{"message": {"content": "hỏng"}}],
        "usage": {"prompt_tokens": 40, "completion_tokens": 2},
    }
    service(lambda _: httpx.Response(200, json=broken))
    assert client.post(make_exercise(client, admin), headers=admin).json()["code"] == "ai_failed"
    usage = client.get(URL, headers=admin).json()["usage"]
    assert (usage["calls"], usage["failed_calls"], usage["total_tokens"]) == (
        4,
        4,
        168,
    )  # mỗi khâu thử hai lần


def test_usage_of_previous_months_is_not_counted(client: TestClient, db: Session, admin):
    row = AiUsage(purpose="x", model="m", prompt_tokens=7, completion_tokens=0, duration_ms=1, ok=True)
    row.created_at = utcnow() - timedelta(days=32)
    db.add(row)
    db.commit()
    assert client.get(URL, headers=admin).json()["usage"]["total_tokens"] == 0


def test_changed_server_secret_asks_for_the_key_again(app: FastAPI, client: TestClient, make_user, auth):
    user = make_user("admin")
    client.put(URL, json=FORM, headers=auth(user))
    app.state.settings.jwt_secret = SecretStr("khoa-may-chu-da-doi-sang-gia-tri-khac")
    headers = auth(user)
    body = client.get(URL, headers=headers).json()
    assert (body["key_state"], body["available"]) == ("unreadable", False)
    assert client.put(URL, json=FORM, headers=headers).json()["key_state"] == "saved"


def test_environment_is_used_until_settings_are_saved(app: FastAPI, client: TestClient, admin):
    settings = app.state.settings
    settings.llm_base_url, settings.llm_model = "https://env.test/v1", "tu-env"
    settings.llm_api_key = SecretStr("khoa-trong-env-1")
    body = client.get(URL, headers=admin).json()
    assert (body["source"], body["model"], body["available"]) == ("environment", "tu-env", True)
    assert client.delete(f"{URL}/key", headers=admin).json()["available"] is False
