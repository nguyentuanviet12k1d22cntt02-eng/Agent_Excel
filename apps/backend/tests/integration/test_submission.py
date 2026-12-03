"""Điều kiện gửi duyệt (GĐ8 bước 8.4): mỗi điều kiện chặn một test, kèm bằng chứng cho người duyệt."""

import copy
import json
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tutor_backend.models import ScriptVersion

EXAMPLE = Path(__file__).resolve().parents[4] / "schemas" / "tutor-script" / "v1" / "examples"
STARTED, FINISHED = "2026-12-03T08:00:00Z", "2026-12-03T08:10:00Z"
SELECTION = {"type": "range_selected", "sheet": "Bài 01", "range": "F9"}  # chỉ chấm được trên Desktop


@pytest.fixture
def b22() -> dict[str, Any]:
    return json.loads((EXAMPLE / "b22-ham-tinh-tong.json").read_text(encoding="utf-8"))


@pytest.fixture
def teacher(make_user, auth) -> dict[str, str]:
    return auth(make_user("teacher"))


@pytest.fixture
def exercise(client: TestClient, teacher: dict[str, str], exercise_files) -> dict[str, Any]:
    data = {"code": "b22-ham-tinh-tong", "title": "Hàm SUM", "sheet_name": "Bài 01"}
    created = client.post("/api/v1/exercises", data=data, files=exercise_files("b22"), headers=teacher)
    assert created.status_code == 201, created.json()
    return created.json()


@pytest.fixture
def save(client: TestClient, teacher: dict[str, str], exercise: dict[str, Any]):
    def _save(content: dict[str, Any]) -> str:
        response = client.post(
            f"/api/v1/exercises/{exercise['id']}/scripts", json={"content": content}, headers=teacher
        )
        assert response.status_code == 201, response.json()
        return response.json()["id"]

    return _save


def check(client: TestClient, teacher: dict[str, str], version_id: str) -> dict[str, Any]:
    response = client.get(f"/api/v1/scripts/{version_id}/submission-check", headers=teacher)
    assert response.status_code == 200, response.json()
    return response.json()


def submit(
    client: TestClient, teacher: dict[str, str], version_id: str, waivers: dict[str, str] | None = None
):
    body = None if waivers is None else {"waivers": [{"key": k, "note": n} for k, n in waivers.items()]}
    return client.post(f"/api/v1/scripts/{version_id}/submit", json=body, headers=teacher)


def record_run(client: TestClient, teacher: dict[str, str], version_id: str, status: str) -> None:
    """Một lần chạy thử trên Excel: bước 1 với điều kiện chọn vùng (thứ tự 3) có kết quả `status`."""
    checks = [{"index": i, "type": t, "status": "passed"} for i, t in enumerate(["is_formula", "x", "y"])]
    checks.append({"index": 3, "type": "range_selected", "status": status})
    body = {
        "started_at": STARTED,
        "finished_at": FINISHED,
        "excel_build": "16.0.17928",
        "ui_language": "vi-VN",
        "results": {
            "finished": False,
            "steps": [{"step_id": "s1_first_total", "status": "passed", "checks": checks}],
        },
    }
    response = client.post(f"/api/v1/scripts/{version_id}/preview-runs", json=body, headers=teacher)
    assert response.status_code == 201, response.json()


def blocked(response) -> list[tuple[str, str]]:
    assert (response.status_code, response.json()["code"]) == (409, "submission_blocked"), response.json()
    return [(e["path"], e["message"]) for e in response.json()["errors"]]


def by_key(result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["key"]: item for item in result["items"]}


def test_passing_script_is_ready_and_submits(client, teacher, save, b22):
    version_id = save(b22)
    result = check(client, teacher, version_id)
    assert (result["ready"], result["schema_ok"], result["blocking"]) == (True, True, [])
    assert len(result["items"]) == 12 and {i["requirement"] for i in result["items"]} == {"ok"}
    # Mỗi điều kiện gắn vào khối của tài liệu soạn (bản lưu kiểu cũ chuyển ngược khi đọc)
    first = by_key(result)["/steps/0/checks/0"]
    assert first["path"].startswith("/groups/0/steps/0/") and first["block_id"]
    response = submit(client, teacher, version_id)
    assert (response.status_code, response.json()["status"]) == (200, "pending_review")
    stored = client.get(f"/api/v1/scripts/{version_id}", headers=teacher).json()["self_check_report"]
    assert stored["submission"]["waivers"] == {} and stored["submission"]["submitted_at"]
    assert stored["checks"] and stored["errors"] == []  # bằng chứng tầng 3 lưu cùng lần gửi duyệt


def test_check_failing_on_solution_needs_waiver(client, teacher, save, b22):
    wrong = copy.deepcopy(b22)
    wrong["steps"][0]["checks"][1]["functions"] = ["AVERAGE"]  # đáp án dùng SUM
    version_id = save(wrong)
    item = by_key(check(client, teacher, version_id))["/steps/0/checks/1"]
    assert (item["self_check"], item["requirement"]) == ("failed", "needs_waiver")
    assert "đáp án" in item["message"]

    errors = blocked(submit(client, teacher, version_id))
    assert [path for path, _ in errors] == ["/steps/0/checks/1"]
    assert "ghi chú miễn trừ" in errors[0][1]
    # Ghi chú rỗng không tính là miễn trừ
    blocked(submit(client, teacher, version_id, {"/steps/0/checks/1": "   "}))

    note = "Đề cho phép dùng AVERAGE nhân số ngày; người duyệt xem lại."
    response = submit(client, teacher, version_id, {"/steps/0/checks/1": note, "/steps/9/checks/9": "thừa"})
    assert response.status_code == 200, response.json()
    result = check(client, teacher, version_id)
    item = by_key(result)["/steps/0/checks/1"]
    assert (item["requirement"], item["waiver"]) == ("waived", note)
    # Chỉ lưu ghi chú của chỗ cần miễn trừ
    assert result["submission"]["waivers"] == {"/steps/0/checks/1": note}


def test_desktop_only_check_needs_passing_preview_run_on_this_version(client, teacher, save, b22):
    with_selection = copy.deepcopy(b22)
    with_selection["steps"][0]["checks"].append(SELECTION)
    version_id = save(with_selection)
    key = "/steps/0/checks/3"
    item = by_key(check(client, teacher, version_id))[key]
    assert (item["self_check"], item["excel"], item["requirement"]) == (
        "needs_excel",
        "not_run",
        "needs_preview",
    )

    # Không miễn trừ được bằng ghi chú
    errors = blocked(submit(client, teacher, version_id, {key: "Đã thử tay"}))
    assert errors[0][0] == key and "chạy thử" in errors[0][1]

    # Chạy thử trên phiên bản khác không tính
    other_id = save(with_selection)
    record_run(client, teacher, other_id, "passed")
    assert by_key(check(client, teacher, version_id))[key]["requirement"] == "needs_preview"

    # Chạy thử đúng phiên bản nhưng chưa đạt điều kiện đó
    record_run(client, teacher, version_id, "failed")
    item = by_key(check(client, teacher, version_id))[key]
    assert (item["excel"], item["requirement"]) == ("failed", "needs_preview")

    record_run(client, teacher, version_id, "passed")
    result = check(client, teacher, version_id)
    assert (by_key(result)[key]["excel"], result["ready"], result["preview_runs"]) == ("passed", True, 2)
    assert submit(client, teacher, version_id).status_code == 200


def test_general_self_check_error_needs_waiver(client, teacher, save, b22):
    already_done = copy.deepcopy(b22)
    # Bước 1 chỉ kiểm ô chữ có sẵn trên đề: đạt sẵn, không chứng minh học viên đã làm gì
    already_done["steps"][0]["checks"] = [
        {"type": "value_equals", "range": "J9", "expected": {"from": "solution"}}
    ]
    already_done["steps"][0].pop("feedback", None)  # mã lỗi của phản hồi không còn điều kiện nào trả
    version_id = save(already_done)
    findings = [i for i in check(client, teacher, version_id)["items"] if i["kind"] == "finding"]
    assert len(findings) == 1
    finding = findings[0]
    assert "đạt sẵn trên file đề" in finding["message"] and finding["requirement"] == "needs_waiver"
    assert finding["key"].startswith("finding:") and finding["step_id"] == "s1_first_total"
    assert finding["path"] == "/groups/0/steps/0"

    assert [path for path, _ in blocked(submit(client, teacher, version_id))] == [finding["key"]]
    assert submit(client, teacher, version_id, {finding["key"]: "Bước mở đầu, chỉ đọc đề"}).status_code == 200


def test_schema_errors_block_without_waiver(client, teacher, exercise, save, b22, db: Session):
    version_id = save(b22)
    version = db.get(ScriptVersion, uuid.UUID(version_id))
    broken = copy.deepcopy(version.content)
    broken["steps"][0]["hints"] = []  # bản cũ (AI) sai lược đồ: không lưu qua API được nữa
    version.content = broken
    db.commit()
    result = check(client, teacher, version_id)
    assert (result["ready"], result["schema_ok"], result["items"]) == (False, False, [])
    assert result["blocking"]
    response = submit(client, teacher, version_id)
    assert (response.status_code, response.json()["code"]) == (409, "self_check_failed")


def test_rejected_version_keeps_waivers_for_next_submit(client, teacher, save, b22):
    wrong = copy.deepcopy(b22)
    wrong["steps"][0]["checks"][1]["functions"] = ["AVERAGE"]
    version_id = save(wrong)
    assert submit(client, teacher, version_id, {"/steps/0/checks/1": "Lý do"}).status_code == 200
    rejected = client.post(f"/api/v1/scripts/{version_id}/reject", json={"note": "Sửa lại"}, headers=teacher)
    assert rejected.json()["status"] == "draft"
    # Chạy lại tự kiểm bằng tay không làm mất ghi chú
    client.post(f"/api/v1/scripts/{version_id}/self-check", headers=teacher)
    assert by_key(check(client, teacher, version_id))["/steps/0/checks/1"]["waiver"] == "Lý do"
    assert submit(client, teacher, version_id).status_code == 200


def test_students_cannot_read_submission_check(client, make_user, auth, save, b22):
    version_id = save(b22)
    student = auth(make_user("student"))
    assert client.get(f"/api/v1/scripts/{version_id}/submission-check", headers=student).status_code == 403
