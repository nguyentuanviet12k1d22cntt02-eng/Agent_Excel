"""Gợi ý bước từ chỗ khác nhau giữa đề và đáp án (GĐ9 bước 9.3) qua API, rồi tạo được bài từ gợi ý, không LLM.

Dùng bộ dữ liệu thử 0.3 (`packages/excel_core/tests/fixtures/authoring/`): bài công thức có 3 vùng công thức,
bài quan sát không có chỗ khác nhau.
"""

from io import BytesIO
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook


@pytest.fixture
def teacher(make_user, auth) -> dict[str, str]:
    return auth(make_user("teacher"))


def create(client: TestClient, headers: dict[str, str], exercise_files, folder: str, sheet: str) -> str:
    data = {"code": folder.replace("_", "-"), "title": "Bảng lương", "sheet_name": sheet}
    files = exercise_files(f"authoring/{folder}")
    created = client.post("/api/v1/exercises", data=data, files=files, headers=headers)
    assert created.status_code == 201, created.json()
    return created.json()["id"]


def doc_from(suggestions: dict[str, Any], title: str, sheet: str) -> dict[str, Any]:
    """Như Web: bước liền nhau cùng trang tính chung nhóm; bước không ghi trang tính dùng trang mặc định."""
    groups: list[dict[str, Any]] = []
    for item in suggestions["steps"]:
        where = item["sheet"] or sheet
        if not groups or groups[-1]["sheet"] != where:
            groups.append({"id": f"g{len(groups) + 1}", "sheet": where, "steps": []})
        groups[-1]["steps"].append(item["step"])
    return {"format": "authoring/1", "exercise": {"title": title, "sheet": sheet}, "groups": groups}


def test_formula_exercise_is_created_from_suggestions(client: TestClient, teacher, exercise_files):
    exercise_id = create(client, teacher, exercise_files, "cong-thuc", "Bang_luong")
    base = f"/api/v1/exercises/{exercise_id}"
    response = client.get(f"{base}/step-suggestions", headers=teacher)
    assert response.status_code == 200, response.json()
    suggestions = response.json()
    assert suggestions["total_changes"] == 3 and suggestions["skipped"] == []
    assert [(item["task"], item["title"]) for item in suggestions["steps"]] == [
        ("formula", "Tính cột Phụ cấp bằng hàm VLOOKUP"),
        ("formula", "Tính cột Tổng bằng hàm SUM"),
        ("formula", "Tính cột Xếp loại bằng hàm IF"),
    ]
    assert suggestions["steps"][0]["changes"][0]["range"] == "E4:E9"

    saved = client.put(
        f"{base}/script-draft",
        headers=teacher,
        json={"content": doc_from(suggestions, "Bảng lương", "Bang_luong"), "expected_token": None},
    )
    assert saved.status_code == 200, saved.json()
    assert saved.json()["compiled_ok"] is True
    token = saved.json()["edit_token"]

    report = client.post(f"{base}/script-draft/self-check", headers=teacher, json={"edit_token": token})
    assert report.status_code == 200, report.json()
    assert {result["state"] for result in report.json()["results"]} == {"passed"}

    version = client.post(f"{base}/script-draft/finalize", headers=teacher, json={"edit_token": token})
    assert version.status_code == 201, version.json()
    assert [step["title"] for step in version.json()["content"]["steps"]] == [
        item["title"] for item in suggestions["steps"]
    ]


def test_identical_starter_and_solution_suggest_nothing(client: TestClient, teacher, exercise_files):
    exercise_id = create(client, teacher, exercise_files, "quan-sat-tuong-tac", "Quan_sat")
    response = client.get(f"/api/v1/exercises/{exercise_id}/step-suggestions", headers=teacher)
    assert response.json() == {"total_changes": 0, "steps": [], "skipped": [], "global_checks": []}


def test_students_cannot_get_suggestions(client: TestClient, make_user, auth, teacher, exercise_files):
    exercise_id = create(client, teacher, exercise_files, "trang-in", "Bao_cao")
    student = auth(make_user("student"))
    response = client.get(f"/api/v1/exercises/{exercise_id}/step-suggestions", headers=student)
    assert response.status_code == 403


def test_inserted_rows_and_frozen_panes_are_suggested(client: TestClient, teacher):
    """Mọi loại việc của excel_core phải đi qua được API (từng thiếu "structure", "freeze" nên lỗi 500)."""
    rows = [["Mã", "Tên hàng", "Số lượng"], *[[f"H{i:02d}", f"Hàng {i}", i * 3] for i in range(1, 9)]]

    def workbook(values: list[list[object]], freeze: str | None) -> bytes:
        book = Workbook()
        sheet = book.active
        sheet.title = "Kho"
        for row in values:
            sheet.append(row)
        sheet.freeze_panes = freeze
        out = BytesIO()
        book.save(out)
        return out.getvalue()

    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    def tasks(code: str, solution: bytes) -> list[str]:
        created = client.post(
            "/api/v1/exercises",
            data={"code": code, "title": "Kho hàng", "sheet_name": "Kho"},
            files={
                "starter_file": ("de.xlsx", workbook(rows, None), mime),
                "solution_file": ("dap-an.xlsx", solution, mime),
            },
            headers=teacher,
        )
        assert created.status_code == 201, created.json()
        url = f"/api/v1/exercises/{created.json()['id']}/step-suggestions"
        response = client.get(url, headers=teacher)
        assert response.status_code == 200, response.json()
        return [item["task"] for item in response.json()["steps"]]

    assert "structure" in tasks("kho-chen-dong", workbook([*rows[:4], [], *rows[4:]], None))
    assert tasks("kho-co-dinh", workbook(rows, "A2")) == ["freeze"]
