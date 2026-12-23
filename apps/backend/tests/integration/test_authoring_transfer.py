"""Đưa tài liệu soạn của bài khác vào bài này (GĐ9 bước 9.2): sao chép phiên bản, nhập file JSON.

Ca của kế hoạch: kịch bản bài A (b22, trang "Bài 01") nhập vào bài B (b09, hai trang tính khác tên) phải
báo đúng từng chỗ lệch; đổi trang tính và sửa từng địa chỉ rồi rà lại thì hết lệch.
"""

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

AUTHORING = Path(__file__).resolve().parents[4] / "schemas" / "authoring" / "v1" / "examples"
SHEET_B = "2. Bang_Ke_Ban_Hang"


@pytest.fixture
def b22() -> dict[str, Any]:
    return json.loads((AUTHORING / "b22-cong-thuc.json").read_text("utf-8"))


@pytest.fixture
def teacher(make_user, auth) -> dict[str, str]:
    return auth(make_user("teacher"))


@pytest.fixture
def url(client: TestClient, teacher: dict[str, str], exercise_files) -> str:
    data = {"code": "b09-du-lieu-dang-so", "title": "Định dạng dữ liệu số", "sheet_name": SHEET_B}
    created = client.post("/api/v1/exercises", data=data, files=exercise_files("b09"), headers=teacher)
    assert created.status_code == 201, created.json()
    return f"/api/v1/exercises/{created.json()['id']}/authoring-transfer-preview"


def preview(client: TestClient, url: str, headers: dict[str, str], **body: Any) -> dict[str, Any]:
    response = client.post(url, json=body, headers=headers)
    assert response.status_code == 200, response.json()
    return response.json()


def test_sheet_mismatch_reports_each_place(client, teacher, url, b22):
    result = preview(client, url, teacher, content=b22)
    assert result["source_sheets"] == ["Bài 01"]
    assert result["starter_sheets"] == ["1. Thuc_Hanh_Tung_Buoc", SHEET_B]
    places = {(loc["path"], loc["level"]) for loc in result["locations"]}
    # Trang mở đầu, trang của nhóm, từng vùng của khối và từng điều kiện, ô nguồn của khối Sao chép công thức
    assert {
        ("/exercise/sheet", "error"),
        ("/groups/0/sheet", "error"),
        ("/groups/0/steps/0/blocks/1/range", "error"),
        ("/groups/0/steps/0/blocks/2/criteria/0/range", "error"),
        ("/groups/0/steps/1/blocks/1/from", "error"),
    } <= places
    first = next(loc for loc in result["locations"] if loc["path"] == "/groups/0/steps/0/blocks/1/range")
    assert (first["sheet"], first["range"], first["block_id"]) == (
        "Bài 01",
        "F9",
        b22["groups"][0]["steps"][0]["blocks"][1]["id"],
    )
    # Tên bài theo bài này; nguồn không đổi
    assert result["content"]["exercise"]["title"] == "Định dạng dữ liệu số"
    assert b22["exercise"]["title"] != "Định dạng dữ liệu số"


def test_sheet_map_then_range_map_clears_mismatches(client, teacher, url, b22):
    moved = copy.deepcopy(b22)
    moved["groups"][0]["steps"][0]["blocks"][1]["range"] = "F90"  # ngoài vùng dữ liệu của bài B
    mapped = preview(client, url, teacher, content=moved, sheet_map={"Bài 01": SHEET_B})
    assert mapped["content"]["exercise"]["sheet"] == SHEET_B
    assert mapped["content"]["groups"][0]["sheet"] == SHEET_B
    assert [(loc["path"], loc["level"]) for loc in mapped["locations"]] == [
        ("/groups/0/steps/0/blocks/1/range", "warning")
    ]
    assert "ngoài vùng dữ liệu" in mapped["locations"][0]["message"]

    fixed = preview(
        client,
        url,
        teacher,
        content=moved,
        sheet_map={"Bài 01": SHEET_B},
        range_map={"/groups/0/steps/0/blocks/1/range": "F9"},
    )
    assert fixed["locations"] == []
    assert fixed["content"]["groups"][0]["steps"][0]["blocks"][1]["range"] == "F9"
    assert fixed["compiled_ok"] is True


def test_compile_issues_for_this_exercise_are_returned(client, teacher, url, b22):
    broken = copy.deepcopy(b22)
    broken["groups"][0]["steps"][0]["blocks"][1]["range"] = "F9:"
    result = preview(client, url, teacher, content=broken, sheet_map={"Bài 01": SHEET_B})
    assert result["compiled_ok"] is False
    assert any(issue["path"].startswith("/groups/0/steps/0/blocks/1") for issue in result["issues"])


def test_invalid_input_is_rejected(client, teacher, url, b22):
    legacy = client.post(url, json={"content": {"schema_version": "1"}}, headers=teacher)
    assert (legacy.status_code, legacy.json()["code"]) == (422, "transfer_invalid")
    assert legacy.json()["errors"] == [{"path": "/content/format", "message": "phải là authoring/1"}]

    broken = copy.deepcopy(b22)
    broken["groups"][0]["steps"][0]["blocks"][0]["kind"] = "khong_co"
    response = client.post(url, json={"content": broken}, headers=teacher)
    assert (response.status_code, response.json()["code"]) == (422, "transfer_invalid")

    bad_path = client.post(
        url, json={"content": b22, "range_map": {"/groups/0/title": "A1"}}, headers=teacher
    )
    assert (bad_path.status_code, bad_path.json()["code"]) == (422, "transfer_path_invalid")
    assert bad_path.json()["errors"][0]["path"] == "/range_map/groups/0/title"


def test_students_cannot_preview(client, make_user, auth, url, b22):
    student = auth(make_user("student"))
    assert client.post(url, json={"content": b22}, headers=student).status_code == 403


def test_whole_column_print_area_and_print_titles_are_accepted(client, teacher, url, b22):
    """Vùng in "B:I" từng bị báo sai định dạng nên không nhập được bài in ấn (Mở Rộng 05, 06)."""
    doc = copy.deepcopy(b22)
    checks = doc["groups"][0]["steps"][0]["blocks"][2]["criteria"]
    checks.append({"type": "page_setup", "print_area": "A:B", "title_rows": "1"})
    checks.append({"type": "page_setup", "print_area": "A:XFD", "title_cols": "XFD"})
    result = preview(client, url, teacher, content=doc, sheet_map={"Bài 01": SHEET_B})
    last = len(checks) - 1
    base = "/groups/0/steps/0/blocks/2/criteria"
    levels = {loc["path"]: loc["level"] for loc in result["locations"]}  # chỉ gồm chỗ cần xem lại
    assert not [path for path in levels if path.startswith(f"{base}/{last - 1}/")]
    # Ngoài vùng dữ liệu thì chỉ cảnh báo, không chặn
    assert [levels[f"{base}/{last}/{key}"] for key in ("print_area", "title_cols")] == ["warning", "warning"]
