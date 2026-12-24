"""Kiểm thử API màn hình duyệt AI (GĐ5 lượt 1): lưu review, bước optional và viết lại một bước."""

import copy
import io
import json
import uuid
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy.orm import Session

from tutor_backend.ai.llm_client import LLMResponse, OpenAICompatibleClient
from tutor_backend.api.deps import get_llm_client
from tutor_backend.models import AiComposeJob, AiUsage
from tutor_backend.models.enums import AiComposeStatus
from tutor_backend.services import ai_settings_service

FIXTURES = Path(__file__).resolve().parents[4] / "packages/excel_core/tests/fixtures/authoring/cong-thuc"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class ScriptedAI:
    """Client giả ghi lại mọi payload `step_writing` và trả lần lượt theo kịch bản."""

    model = "mo-hinh-thu"

    def __init__(self, replies: list[Any], *, outline: dict[str, Any] | None = None) -> None:
        self._replies = list(replies)
        self._outline = outline
        self.write_payloads: list[dict[str, Any]] = []

    def complete_json(self, system: str, user: str, schema: dict[str, Any], schema_name: str) -> LLMResponse:
        payload = json.loads(user.split("\n", 1)[1])
        if schema_name == "outline":
            if self._outline is not None:
                return LLMResponse(self._outline, 100, 40, 10)
            steps = [
                {"title": f"Bước {i}", "items": [item["ma"]], "sources": []}
                for i, item in enumerate(payload["viec"], start=1)
            ]
            return LLMResponse({"steps": steps, "not_asked": [], "no_trace": []}, 100, 40, 10)
        self.write_payloads.append(payload)
        reply = self._replies.pop(0)
        steps = reply(payload["buoc_can_viet"]) if callable(reply) else reply
        return LLMResponse({"steps": steps}, 120, 50, 15)


def _clean_written(items: list[dict[str, Any]], **overrides: Any) -> list[dict[str, Any]]:
    return [
        {
            "id": item["id"],
            "title": f"AI: {item['ten_hien_tai']}"[:80],
            "task": "Bạn thực hiện yêu cầu. Từ 10 triệu trở lên ghi Cao, còn lại ghi Thường.",
            "hint1": "Đọc kỹ yêu cầu của bảng tính.",
            "hint2": "Dùng hàm hoặc công cụ tương ứng trên Excel.",
            "arguments": [],
            **overrides,
        }
        for item in items
    ]


def _create_exercise(client: TestClient, headers: dict[str, str], code: str = "duyet-ai") -> str:
    files = {
        name: (f"{stem}.xlsx", (FIXTURES / f"{stem}.xlsx").read_bytes(), XLSX)
        for name, stem in (("starter_file", "de"), ("solution_file", "dap-an"))
    }
    data = {"code": code, "title": "Bảng lương", "sheet_name": "Bang_luong"}
    response = client.post("/api/v1/exercises", data=data, files=files, headers=headers)
    assert response.status_code == 201, response.json()
    return str(response.json()["id"])


def _use_ai(app: FastAPI, ai: object) -> None:
    app.dependency_overrides[get_llm_client] = lambda: ai


def test_review_saves_and_reads_via_latest_and_get_and_validates_errors(
    app: FastAPI, client: TestClient, db: Session, make_user, auth
):
    teacher_user = make_user("teacher")
    teacher = auth(teacher_user)
    student = auth(make_user("student"))
    exercise_id = _create_exercise(client, teacher)
    _use_ai(app, ScriptedAI([_clean_written]))

    job = client.post(f"/api/v1/exercises/{exercise_id}/ai-compose-jobs", headers=teacher).json()
    assert job["review"] is None

    payload = {
        "steps": {
            "draft_s1": {"suggestion": 0, "seen": True},
            "draft_s2": {"suggestion": 2, "seen": False},
        }
    }
    saved = client.put(f"/api/v1/ai-compose-jobs/{job['id']}/review", json=payload, headers=teacher)
    assert saved.status_code == 200, saved.json()
    assert saved.json()["review"] == payload

    latest = client.get(f"/api/v1/exercises/{exercise_id}/ai-compose-jobs/latest", headers=teacher).json()
    fetched = client.get(f"/api/v1/ai-compose-jobs/{job['id']}", headers=teacher).json()
    assert latest["review"] == payload
    assert fetched["review"] == payload

    # Chỉ số ngoài phạm vi result.steps (chỉ có 3 bước: 0..2) -> 422
    out_of_range = client.put(
        f"/api/v1/ai-compose-jobs/{job['id']}/review",
        json={"steps": {"s1": {"suggestion": 3, "seen": False}}},
        headers=teacher,
    )
    assert (out_of_range.status_code, out_of_range.json()["code"]) == (422, "invalid_review_step")

    # Mã bước rỗng -> 422
    bad_key = client.put(
        f"/api/v1/ai-compose-jobs/{job['id']}/review",
        json={"steps": {"": {"suggestion": 0, "seen": False}}},
        headers=teacher,
    )
    assert bad_key.status_code == 422

    # Học viên không có quyền -> 403
    forbidden = client.put(f"/api/v1/ai-compose-jobs/{job['id']}/review", json=payload, headers=student)
    assert forbidden.status_code == 403

    # Công việc chưa done -> 409
    pending = AiComposeJob(
        exercise_id=uuid.UUID(exercise_id),
        user_id=teacher_user.id,
        status=AiComposeStatus.RUNNING,
        phase="write",
    )
    db.add(pending)
    db.commit()
    not_done = client.put(f"/api/v1/ai-compose-jobs/{pending.id}/review", json=payload, headers=teacher)
    assert (not_done.status_code, not_done.json()["code"]) == (409, "ai_compose_job_not_done")


def test_optional_steps_built_from_not_asked_and_legacy_result_without_optional_reads(
    app: FastAPI, client: TestClient, db: Session, make_user, auth
):
    teacher_user = make_user("teacher")
    teacher = auth(teacher_user)

    # Tạo bài có 1 mục DATA (c1) và 1 mục FORMAT (c2) để AI loại c2 vào not_asked
    def book_bytes(*, solved: bool) -> bytes:
        book = Workbook()
        ws = book.active
        assert ws is not None
        ws.title = "S"
        ws["A1"] = "Tên"
        if solved:
            ws["A2"] = "An"
            ws["A1"].font = Font(bold=True)
        buf = io.BytesIO()
        book.save(buf)
        return buf.getvalue()

    files = {
        "starter_file": ("de.xlsx", book_bytes(solved=False), XLSX),
        "solution_file": ("dap-an.xlsx", book_bytes(solved=True), XLSX),
    }
    created_ex = client.post(
        "/api/v1/exercises",
        data={"code": "opt-ai", "title": "Nhập tên", "sheet_name": "S", "prompt_text": "Câu 1: Nhập tên."},
        files=files,
        headers=teacher,
    )
    assert created_ex.status_code == 201
    exercise_id = created_ex.json()["id"]

    ai = ScriptedAI(
        [_clean_written],
        outline={
            "steps": [{"title": "Nhập tên", "items": ["c1"], "sources": ["d1"]}],
            "not_asked": [{"item": "c2", "reason": "đề không yêu cầu in đậm"}],
            "no_trace": [],
        },
    )
    _use_ai(app, ai)
    job = client.post(f"/api/v1/exercises/{exercise_id}/ai-compose-jobs", headers=teacher).json()
    result = job["result"]
    assert len(result["steps"]) == 1
    assert len(result["optional"]) == 1
    opt = result["optional"][0]
    assert opt["status"] == "review"
    assert opt["doubts"] == []
    assert opt["reason"] == "đề không yêu cầu in đậm"
    assert opt["step"]["blocks"]
    assert any(skip["reason"] == "Đề không yêu cầu: đề không yêu cầu in đậm" for skip in result["skipped"])

    # Kết quả cũ không có trường optional vẫn đọc được (mặc định rỗng)
    legacy = copy.deepcopy(result)
    legacy.pop("optional")
    old_job = AiComposeJob(
        exercise_id=uuid.UUID(exercise_id),
        user_id=teacher_user.id,
        status=AiComposeStatus.DONE,
        result=legacy,
    )
    db.add(old_job)
    db.commit()
    fetched = client.get(f"/api/v1/ai-compose-jobs/{old_job.id}", headers=teacher)
    assert fetched.status_code == 200 and fetched.json()["result"]["optional"] == []


def test_rewrite_step_keeps_blocks_passes_request_and_repairs_once(
    app: FastAPI, client: TestClient, make_user, auth
):
    teacher = auth(make_user("teacher"))
    student = auth(make_user("student"))
    exercise_id = _create_exercise(client, teacher, code="viet-lai-1")
    plain = client.get(f"/api/v1/exercises/{exercise_id}/step-suggestions", headers=teacher).json()
    first_item = plain["steps"][0]
    original_step = copy.deepcopy(first_item["step"])

    # Lần 1 đặt trùng tên với bước khác trong outline -> vòng sửa 1 đổi tên sạch
    def first_reply(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return _clean_written(items, title="Tính Tổng lương")

    def repair_reply(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return _clean_written(
            items,
            title="Tra cứu phụ cấp ngắn gọn",
            task="Tính phụ cấp theo bảng chức vụ, trình bày thật ngắn gọn.",
            hint1="Nghĩ xem phụ cấp phụ thuộc vào cột nào.",
            hint2="Dùng hàm tra cứu theo chức vụ ở cột Chức vụ.",
            arguments=[{"argument": "C4", "meaning": "chức vụ của nhân viên"}],
        )

    ai = ScriptedAI([first_reply, repair_reply])
    _use_ai(app, ai)

    body = {
        "step": original_step,
        "sheet": first_item["sheet"],
        "request": "Viết thật ngắn gọn, dễ hiểu cho người mới.",
        "task": first_item["task"],
        "changes": first_item["changes"],
        "sources": ["Câu 1: Tính cột Phụ cấp."],
        "outline": [{"id": "other_step", "title": "Tính Tổng lương"}],
    }
    assert (
        client.post(
            f"/api/v1/exercises/{exercise_id}/ai-rewrite-step", json=body, headers=student
        ).status_code
        == 403
    )

    response = client.post(f"/api/v1/exercises/{exercise_id}/ai-rewrite-step", json=body, headers=teacher)
    assert response.status_code == 200, response.json()
    out = response.json()
    assert out["issues"] == []
    assert out["model"] == "mo-hinh-thu"
    assert out["duration_ms"] == 30
    assert len(ai.write_payloads) == 2
    assert ai.write_payloads[0]["buoc_can_viet"][0]["yeu_cau_giang_vien"] == body["request"]
    assert "loi_can_sua" in ai.write_payloads[1]["buoc_can_viet"][0]

    rewritten = out["step"]
    assert rewritten["title"] == "Tra cứu phụ cấp ngắn gọn"
    assert rewritten["blocks"][0]["text"] == "Tính phụ cấp theo bảng chức vụ, trình bày thật ngắn gọn."
    assert rewritten["hints"]["1"]["text"] == "Nghĩ xem phụ cấp phụ thuộc vào cột nào."
    assert rewritten["hints"]["2"]["text"] == "Dùng hàm tra cứu theo chức vụ ở cột Chức vụ."
    # Mọi khối, điều kiện, mã và phản hồi ngoài 4 chỗ được phép đổi phải giữ nguyên từng trường
    assert rewritten["id"] == original_step["id"]
    assert rewritten["feedback"] == original_step["feedback"]
    assert len(rewritten["blocks"]) == len(original_step["blocks"])
    for before, after in zip(original_step["blocks"], rewritten["blocks"], strict=True):
        if before["kind"] == "task":
            assert {k: v for k, v in after.items() if k != "text"} == {
                k: v for k, v in before.items() if k != "text"
            }
        elif before["kind"] == "formula":
            assert {k: v for k, v in after.items() if k != "argument_notes"} == {
                k: v for k, v in before.items() if k != "argument_notes"
            }
            assert after["argument_notes"]["C4"] == "chức vụ của nhân viên"
        else:
            assert after == before


def test_rewrite_step_kept_returns_502_and_counts_tokens_and_handles_quota_unavailable_invalid(
    app: FastAPI, client: TestClient, db: Session, make_user, auth, monkeypatch: pytest.MonkeyPatch
):
    admin = auth(make_user("admin"))
    exercise_id = _create_exercise(client, admin, code="viet-lai-loi")
    plain = client.get(f"/api/v1/exercises/{exercise_id}/step-suggestions", headers=admin).json()
    valid_step = plain["steps"][0]["step"]

    # 1. Chưa bật AI -> 503 ai_unavailable
    _use_ai(app, None)
    unavail = client.post(
        f"/api/v1/exercises/{exercise_id}/ai-rewrite-step", json={"step": valid_step}, headers=admin
    )
    assert (unavail.status_code, unavail.json()["code"]) == (503, "ai_unavailable")

    # 2. Bước sai lược đồ authoring/1 -> 422, không gọi AI
    ai_unused = ScriptedAI([])
    _use_ai(app, ai_unused)
    bad_step = client.post(
        f"/api/v1/exercises/{exercise_id}/ai-rewrite-step",
        json={"step": {"id": "s1", "title": "Thiếu blocks"}},
        headers=admin,
    )
    assert (bad_step.status_code, bad_step.json()["code"]) == (422, "invalid_authoring_step")
    assert ai_unused.write_payloads == []

    # 3. AI trả thiếu trường (kept) -> 502 ai_failed và vẫn cộng token vào ai_usage
    app.dependency_overrides.clear()  # dùng MeteredClient thật với MockTransport
    form = {
        "enabled": True,
        "base_url": "https://ai.test/v1",
        "model": "mo-hinh-thu",
        "api_key": "khoa-bi-mat-123456",
        "monthly_token_limit": 10_000,
    }
    assert client.put("/api/v1/ai/settings", json=form, headers=admin).status_code == 200

    def kept_handler(request: httpx.Request) -> httpx.Response:
        user = json.loads(request.content)["messages"][1]["content"]
        payload = json.loads(user.split("\n", 1)[1])
        step_id = payload["buoc_can_viet"][0]["id"]
        content = {
            "steps": [
                {"id": step_id, "title": "", "task": "ok", "hint1": "ok", "hint2": "ok", "arguments": []}
            ]
        }
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(content)}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 300, "completion_tokens": 100},
            },
        )

    monkeypatch.setattr(
        ai_settings_service,
        "OpenAICompatibleClient",
        lambda **options: OpenAICompatibleClient(**options, transport=httpx.MockTransport(kept_handler)),
    )
    kept_resp = client.post(
        f"/api/v1/exercises/{exercise_id}/ai-rewrite-step", json={"step": valid_step}, headers=admin
    )
    assert (kept_resp.status_code, kept_resp.json()["code"]) == (502, "ai_failed")
    assert client.get("/api/v1/ai/settings", headers=admin).json()["usage"]["total_tokens"] == 400

    # 4. Vượt hạn mức tháng -> 429 ai_quota_exceeded
    db.add(
        AiUsage(
            purpose="step_writing",
            model="mo-hinh-thu",
            prompt_tokens=9_600,
            completion_tokens=0,
            duration_ms=10,
            ok=True,
        )
    )
    db.commit()
    quota_resp = client.post(
        f"/api/v1/exercises/{exercise_id}/ai-rewrite-step", json={"step": valid_step}, headers=admin
    )
    assert (quota_resp.status_code, quota_resp.json()["code"]) == (429, "ai_quota_exceeded")
