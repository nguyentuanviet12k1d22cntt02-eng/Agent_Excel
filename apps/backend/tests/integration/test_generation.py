"""Sinh kịch bản chạy nền qua API, dùng LLM giả (T5.5; FR-W06)."""

import copy
import uuid
from collections.abc import Callable
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy.orm import Session

from tutor_backend.ai.llm_client import LLMError, LLMOutputError
from tutor_backend.models import GenerationJob, ScriptVersion, User
from tutor_backend.models.enums import JobStatus


def create_b22(client: TestClient, headers, exercise_files) -> dict:
    data = {"code": "b22-ham-tinh-tong", "title": "Hàm tính tổng SUM", "sheet_name": "Bài 01"}
    response = client.post("/api/v1/exercises", data=data, files=exercise_files("b22"), headers=headers)
    assert response.status_code == 201, response.json()
    return response.json()


def generate(client: TestClient, exercise_id: str, headers, body: dict | None = None) -> dict:
    response = client.post(
        f"/api/v1/exercises/{exercise_id}/generation-jobs", json=body or {}, headers=headers
    )
    assert response.status_code == 202, response.json()
    return response.json()


def test_generation_saves_a_valid_draft(
    client: TestClient, make_user: Callable[..., User], auth, exercise_files, fake_llm, b22_plan_factory
):
    headers = auth(make_user("teacher"))
    exercise = create_b22(client, headers, exercise_files)
    llm = fake_llm([b22_plan_factory()])
    job = generate(client, exercise["id"], headers, {"instructions": "Nhấn mạnh sao chép công thức."})
    assert (job["status"], job["attempts"], job["model"]) == ("succeeded", 1, "mercury-3")
    assert (job["prompt_tokens"], job["completion_tokens"]) == (1000, 2000)
    assert "Nhấn mạnh sao chép công thức." in llm.requests[0]
    assert "C9" not in llm.requests[0]  # prompt không chứa địa chỉ ô

    detail = client.get(f"/api/v1/exercises/{exercise['id']}", headers=headers).json()
    latest = detail["latest_version"]
    assert (latest["id"], latest["status"], latest["origin"], latest["revision"]) == (
        job["result_version_id"],
        "draft",
        "ai",
        1,
    )
    polled = client.get(f"/api/v1/generation-jobs/{job['id']}", headers=headers).json()
    assert polled == job


def test_generation_repairs_plan_with_issues(
    client: TestClient, make_user: Callable[..., User], auth, exercise_files, fake_llm, b22_plan_factory
):
    headers = auth(make_user("teacher"))
    exercise = create_b22(client, headers, exercise_files)
    broken = b22_plan_factory()
    broken["steps"][0]["hint_tool"] = "Gõ =SUM(C9:E9) vào ô F9."  # địa chỉ ô trong chữ gợi ý
    broken["steps"].pop()  # bỏ sót thay đổi c2
    llm = fake_llm([broken, b22_plan_factory()])
    job = generate(client, exercise["id"], headers)
    assert (job["status"], job["attempts"]) == ("succeeded", 2)
    repair_request = llm.requests[1]
    assert "Thay đổi c2 chưa thuộc bước nào" in repair_request
    assert '"F9"' in repair_request or "F9" in repair_request


def test_generation_keeps_draft_when_issues_remain(
    client: TestClient, make_user: Callable[..., User], auth, exercise_files, fake_llm, b22_plan_factory
):
    headers = auth(make_user("teacher"))
    exercise = create_b22(client, headers, exercise_files)
    broken = b22_plan_factory()
    broken["steps"].pop()
    fake_llm([copy.deepcopy(broken) for _ in range(3)])
    job = generate(client, exercise["id"], headers)
    assert (job["status"], job["attempts"]) == ("succeeded", 3)
    version = client.get(f"/api/v1/exercises/{exercise['id']}", headers=headers).json()["latest_version"]
    assert version is not None  # vẫn lưu nháp để giảng viên sửa, kèm lỗi trong báo cáo


def test_llm_failure_marks_job_failed(
    client: TestClient, make_user: Callable[..., User], auth, exercise_files, fake_llm
):
    headers = auth(make_user("teacher"))
    exercise = create_b22(client, headers, exercise_files)
    fake_llm([LLMError("Dịch vụ AI không trả lời kịp (quá thời gian chờ)")])
    job = generate(client, exercise["id"], headers)
    assert (job["status"], job["error"]) == ("failed", "Dịch vụ AI không trả lời kịp (quá thời gian chờ)")
    assert job["result_version_id"] is None


def test_missing_api_key_is_reported(
    client: TestClient, make_user: Callable[..., User], auth, exercise_files
):
    headers = auth(make_user("teacher"))
    exercise = create_b22(client, headers, exercise_files)
    job = generate(client, exercise["id"], headers)  # LLM thật, settings test không có key
    assert (job["status"], job["error"]) == ("failed", "Chưa cấu hình LLM_API_KEY trong apps/backend/.env")


def test_cannot_start_second_generation_while_running(
    client: TestClient, db: Session, make_user: Callable[..., User], auth, exercise_files
):
    teacher = make_user("teacher")
    headers = auth(teacher)
    exercise = create_b22(client, headers, exercise_files)
    db.add(
        GenerationJob(
            exercise_id=uuid.UUID(exercise["id"]),
            requested_by=teacher.id,
            status=JobStatus.RUNNING,
            model="m",
        )
    )
    db.commit()
    response = client.post(f"/api/v1/exercises/{exercise['id']}/generation-jobs", json={}, headers=headers)
    assert (response.status_code, response.json()["code"]) == (409, "generation_in_progress")


def test_job_history_lists_newest_first_with_result_version(
    client: TestClient, make_user: Callable[..., User], auth, exercise_files, fake_llm, b22_plan_factory
):
    headers = auth(make_user("teacher"))
    exercise = create_b22(client, headers, exercise_files)
    url = f"/api/v1/exercises/{exercise['id']}/generation-jobs"
    assert client.get(url, headers=headers).json() == []
    fake_llm([b22_plan_factory()])
    first = generate(client, exercise["id"], headers, {"instructions": "Ngắn gọn."})
    fake_llm([LLMError("mất kết nối")])  # lần sinh thứ hai thất bại

    second = generate(client, exercise["id"], headers)

    history = client.get(url, headers=headers).json()
    assert [j["id"] for j in history] == [second["id"], first["id"]]
    assert history[1]["result_version_id"] == first["result_version_id"] is not None
    assert (history[1]["instructions"], history[0]["status"]) == ("Ngắn gọn.", "failed")
    assert history[1]["created_at"] <= history[1]["started_at"] <= history[1]["finished_at"]
    student = auth(make_user("student", email="hv@tdmu.edu.vn"))
    assert client.get(url, headers=student).status_code == 403


def test_unusable_answer_is_retried_and_counted(
    client: TestClient, make_user: Callable[..., User], auth, exercise_files, fake_llm, b22_plan_factory
):
    headers = auth(make_user("teacher"))
    exercise = create_b22(client, headers, exercise_files)
    fake_llm([LLMOutputError("AI trả về nội dung rỗng", 700, 0, 10), b22_plan_factory()])

    job = generate(client, exercise["id"], headers)

    assert (job["status"], job["attempts"]) == ("succeeded", 2)
    assert job["prompt_tokens"] == 700 + 1000  # lần hỏng vẫn tính token


def test_garbage_plan_fails_with_short_error_and_keeps_stats(
    client: TestClient, make_user: Callable[..., User], auth, exercise_files, fake_llm
):
    headers = auth(make_user("teacher"))
    exercise = create_b22(client, headers, exercise_files)
    # AI "lạc": mảng lồng nhau kèm câu tự nói chuyện thay vì đối tượng kế hoạch (đã gặp với bài 06)
    garbage = [[["NumberFormatGallery", "c6"], "Hmm, actually let me reconsider. " * 400]]
    llm = fake_llm([garbage, garbage, garbage])

    job = generate(client, exercise["id"], headers)

    assert (job["status"], job["attempts"], job["prompt_tokens"]) == ("failed", 3, 3000)
    assert "phải là kiểu object, nhận được list" in job["error"]
    assert len(job["error"]) < 1000 and "reconsider" not in job["error"]
    assert "viết lại từ đầu" in llm.requests[1]  # không gửi lại đầu ra hỏng cho AI


@pytest.mark.parametrize("case", ["J01", "J02", "J03", "J04"])
def test_procedure_generation_job_reports_each_stage(
    case, client: TestClient, db: Session, make_user, auth, fake_llm, b22_plan_factory, monkeypatch
):
    from tutor_backend.services import generation_service

    root = Path(__file__).resolve().parents[4] / "packages/excel_core/tests/fixtures/quy-trinh"
    folder = root / ("b03" if case == "J04" else "a01")
    file_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    starter = (folder / "de.xlsx").read_bytes()
    solution = starter if case == "J03" else (folder / "dap-an.xlsx").read_bytes()
    headers = auth(make_user("teacher"))
    exercise = client.post(
        "/api/v1/exercises",
        data={"code": "quy-trinh", "title": "Thao tác cột", "sheet_name": "Bài tập"},
        files={
            "starter_file": ("de.xlsx", starter, file_type),
            "solution_file": ("dap-an.xlsx", solution, file_type),
        },
        headers=headers,
    )
    assert exercise.status_code == 201, exercise.json()
    stages = []
    original = generation_service._set_stage

    def record(session, job, stage):
        stages.append(stage)
        original(session, job, stage)

    monkeypatch.setattr(generation_service, "_set_stage", record)
    operation = {
        "instruction": "Ẩn cột F",
        "action": "hide",
        "axis": "cols",
        "lines": ["F" if case == "J01" else "G"],
        "side": "none",
        "count": None,
        "size": None,
    }
    plan = b22_plan_factory()
    plan["steps"] = [dict(plan["steps"][0], change_ids=["p1" if case == "J01" else "c1"], feedback=[])]
    llm = fake_llm([{"operations": [operation]}] * (3 if case == "J02" else 1) + [plan])
    job = generate(client, exercise.json()["id"], headers)
    if case in {"J03", "J04"}:
        assert job["status"] == "failed"
        assert job["error"] == "File đáp án không khác file đề: không có gì để hướng dẫn"
        assert stages == ["diff"] and not llm.requests
        return

    assert job["status"] == "succeeded", job
    assert stages == ["diff", "rag", "procedure", "llm", "self_check"]
    version = db.get(ScriptVersion, uuid.UUID(job["result_version_id"]))
    assert version is not None and version.self_check_report
    report = version.self_check_report
    procedure = report["generation"]["procedure"]
    assert procedure["operations"] == (1 if case == "J01" else 0)
    assert procedure["attempts"] == (1 if case == "J01" else 3)
    assert any("chưa dựng được" in warning for warning in report["warnings"]) == (case == "J02")


def test_workbook_job_retries_only_the_truncated_sheet(
    client: TestClient, db: Session, make_user, auth, fake_llm, b22_plan_factory
):
    book = Workbook()
    first = book.active
    assert first is not None
    first.title = "Nhập liệu"
    second = book.create_sheet("Kiểm tra")
    first["B1"] = "Yêu cầu riêng của trang nhập liệu"
    second["B1"] = "Yêu cầu riêng của trang kiểm tra"
    starter = BytesIO()
    book.save(starter)
    first["B2"], second["B2"] = 10, 20
    solution = BytesIO()
    book.save(solution)

    headers = auth(make_user("teacher"))
    file_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    response = client.post(
        "/api/v1/exercises",
        data={"code": "hai-trang-tinh", "title": "Hai trang tính", "sheet_name": first.title},
        files={
            "starter_file": ("de.xlsx", starter.getvalue(), file_type),
            "solution_file": ("dap-an.xlsx", solution.getvalue(), file_type),
        },
        headers=headers,
    )
    assert response.status_code == 201, response.json()

    def one_step(key):
        plan = b22_plan_factory()
        plan["steps"] = [dict(plan["steps"][0], change_ids=[key], feedback=[])]
        return plan

    llm = fake_llm([LLMOutputError("AI viết quá dài nên bị cắt giữa chừng"), one_step("c2"), one_step("c1")])
    job = generate(client, response.json()["id"], headers)
    assert (job["status"], job["attempts"]) == ("succeeded", 3), job
    assert "Yêu cầu riêng của trang kiểm tra" not in llm.requests[0]
    assert "Yêu cầu riêng của trang nhập liệu" not in llm.requests[1]
    assert "c1 |" not in llm.requests[1] and "c2 |" not in llm.requests[2]

    version = db.get(ScriptVersion, uuid.UUID(job["result_version_id"]))
    assert version is not None and version.self_check_report
    assert version.self_check_report["errors"] == []
    assert [step["checks"][0].get("sheet", first.title) for step in version.content["steps"]] == [
        first.title,
        second.title,
    ]
