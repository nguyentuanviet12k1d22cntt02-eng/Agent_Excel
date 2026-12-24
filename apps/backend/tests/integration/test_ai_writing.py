"""AI viết lời cho bước gợi ý (T5.5) qua API, với dịch vụ AI giả: không gọi mạng."""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tutor_backend.ai import step_writer
from tutor_backend.ai.llm_client import LLMError, LLMOutputError, LLMResponse
from tutor_backend.ai.step_writer import chunks
from tutor_backend.api.deps import get_llm_client

FIXTURES = Path(__file__).resolve().parents[4] / "packages/excel_core/tests/fixtures/authoring/cong-thuc"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class FakeAI:
    """Viết lại lời mọi bước được giao; `failures` lần đầu trả lời hỏng hoặc lỗi theo `error`."""

    model = "mo-hinh-thu"

    def __init__(self, failures: int = 0, error: type[Exception] = LLMOutputError) -> None:
        self.failures, self.error = failures, error
        self.prompts: list[str] = []

    def complete_json(self, system: str, user: str, schema: dict[str, Any], schema_name: str) -> LLMResponse:
        self.prompts.append(user)
        if self.failures:
            self.failures -= 1
            raise self.error("AI trả về nội dung rỗng")
        payload = json.loads(user.split("\n", 1)[1])
        if schema_name == "outline":
            source_ids = [line["ma"] for line in payload["de_bai"][:1]]
            steps = [{"title": "", "items": [item["ma"]], "sources": source_ids} for item in payload["viec"]]
            return LLMResponse(
                {"steps": steps, "not_asked": []}, prompt_tokens=100, completion_tokens=50, duration_ms=12
            )
        steps = payload["buoc_can_viet"]
        written = [
            {
                "id": step["id"],
                "title": f"AI: {step['ten_hien_tai']}"[:80],
                "task": "Bạn làm theo yêu cầu. Từ 10 triệu trở lên ghi Cao, còn lại ghi Thường.",
                "hint1": "Nhớ lại mục đích của bảng tính.",
                "hint2": "Dùng thẻ Home hoặc gõ công thức bắt đầu bằng dấu =.",
                "arguments": [],
            }
            for step in steps
        ]
        return LLMResponse({"steps": written}, prompt_tokens=100, completion_tokens=50, duration_ms=12)


@pytest.fixture
def exercise(client: TestClient, make_user, auth) -> tuple[str, dict[str, str]]:
    teacher = auth(make_user("teacher"))
    files = {
        name: (f"{stem}.xlsx", (FIXTURES / f"{stem}.xlsx").read_bytes(), XLSX)
        for name, stem in (("starter_file", "de"), ("solution_file", "dap-an"))
    }
    data = {"code": "ai-viet-loi", "title": "Bảng lương", "sheet_name": "Bang_luong"}
    response = client.post("/api/v1/exercises", data=data, files=files, headers=teacher)
    assert response.status_code == 201, response.json()
    return f"/api/v1/exercises/{response.json()['id']}", teacher


def use(client: TestClient, ai: object) -> None:
    client.app.dependency_overrides[get_llm_client] = lambda: ai  # type: ignore[attr-defined]


def test_ai_rewrites_text_and_keeps_every_block_and_check(client: TestClient, exercise):
    base, teacher = exercise
    ai = FakeAI()
    use(client, ai)
    plain = client.get(f"{base}/step-suggestions", headers=teacher).json()
    response = client.post(f"{base}/step-suggestions/ai", headers=teacher)
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["ordered"] is True
    assert body["ai"] | {"notes": None} == {
        "model": "mo-hinh-thu",
        "written": 3,
        "notes": None,
        "calls": 2,
        "duration_ms": 24,
        "prompt_tokens": 200,
        "completion_tokens": 100,
    }
    assert body["ai"]["notes"] == []
    assert len(body["steps"]) == len(plain["steps"]) == 3
    for before, after in zip(plain["steps"], body["steps"], strict=True):
        assert after["title"] == after["step"]["title"] == f"AI: {before['title']}"
        assert after["step"]["hints"]["1"]["text"] == "Nhớ lại mục đích của bảng tính."
        # Khung không đổi: mọi khối trừ Yêu cầu bước giữ nguyên, kể cả điều kiện kiểm chứng
        assert after["step"]["blocks"][1:] == before["step"]["blocks"][1:]
        assert (
            after["step"]["blocks"][0]["text"]
            == "Bạn làm theo yêu cầu. Từ 10 triệu trở lên ghi Cao, còn lại ghi Thường."
        )
        assert (after["sheet"], after["task"], after["changes"]) == (
            before["sheet"],
            before["task"],
            before["changes"],
        )
        assert [src["id"] for src in after["sources"]] == ["d1"]
        assert after["doubts"] == []
    assert body["skipped"] == plain["skipped"]


def test_written_steps_still_compile_and_pass_self_check(client: TestClient, exercise):
    base, teacher = exercise
    use(client, FakeAI())
    steps = [
        item["step"] for item in client.post(f"{base}/step-suggestions/ai", headers=teacher).json()["steps"]
    ]
    doc = {
        "format": "authoring/1",
        "exercise": {"title": "Bảng lương", "sheet": "Bang_luong"},
        "groups": [{"id": "g1", "sheet": "Bang_luong", "steps": steps}],
    }
    draft = client.put(f"{base}/script-draft", json={"content": doc, "expected_token": None}, headers=teacher)
    token = draft.json()["edit_token"]
    report = client.post(
        f"{base}/script-draft/self-check", json={"edit_token": token}, headers=teacher
    ).json()
    assert {result["state"] for result in report["results"]} == {"passed"}


def test_later_calls_see_titles_written_earlier(client: TestClient, exercise, monkeypatch):
    base, teacher = exercise
    monkeypatch.setattr(step_writer, "chunks", lambda items: chunks(items, 2))
    ai = FakeAI()
    use(client, ai)
    body = client.post(f"{base}/step-suggestions/ai", headers=teacher).json()
    assert body["ai"]["calls"] == 3 and body["ai"]["written"] == 3
    first, second = (json.loads(prompt.split("\n", 1)[1]) for prompt in ai.prompts[1:])
    titles = [item["title"] for item in body["steps"]]
    assert [line.split(": ", 1)[1] for line in second["dan_y"]][:2] == titles[:2]
    assert not any(line.split(": ", 1)[1].startswith("AI: ") for line in first["dan_y"])
    assert all(step["thay_doi"] for step in first["buoc_can_viet"] + second["buoc_can_viet"])


def test_broken_answer_is_retried_once(client: TestClient, exercise):
    base, teacher = exercise
    ai = FakeAI(failures=1)
    use(client, ai)
    body = client.post(f"{base}/step-suggestions/ai", headers=teacher).json()
    assert body["ai"]["calls"] == 3 and body["ai"]["written"] == 3


@pytest.mark.parametrize(
    ("ai", "status", "code"),
    [
        (None, 503, "ai_unavailable"),
        (FakeAI(failures=4), 502, "ai_failed"),
        (FakeAI(failures=1, error=LLMError), 502, "ai_failed"),
    ],
)
def test_missing_config_and_ai_failures_are_problems(
    client: TestClient, exercise, ai, status: int, code: str
):
    base, teacher = exercise
    use(client, ai)
    response = client.post(f"{base}/step-suggestions/ai", headers=teacher)
    assert response.status_code == status
    assert response.json()["code"] == code


def test_status_tells_the_web_whether_ai_is_configured(client: TestClient, make_user, auth):
    teacher = auth(make_user("teacher"))
    use(client, None)
    assert client.get("/api/v1/ai/status", headers=teacher).json() == {"available": False, "model": None}
    use(client, FakeAI())
    assert client.get("/api/v1/ai/status", headers=teacher).json() == {
        "available": True,
        "model": "mo-hinh-thu",
    }
    student = auth(make_user("student"))
    assert client.get("/api/v1/ai/status", headers=student).status_code == 403
