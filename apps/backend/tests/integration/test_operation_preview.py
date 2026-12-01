"""API xem trước thao tác cấu trúc khi soạn thủ công (GĐ4 bước 4.2), trên bộ mẫu b01 (kiểu bài 06)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

FOLDER = Path(__file__).resolve().parents[4] / "packages/excel_core/tests/fixtures/quy-trinh/b01"
SHEET = "Bài tập"
OPERATIONS = [
    {"action": "unhide", "axis": "cols", "lines": ["E"]},
    {"action": "insert", "axis": "cols", "lines": ["H"]},
    {"action": "hide", "axis": "cols", "lines": ["H"]},
    {"action": "resize", "axis": "cols", "lines": ["I", "J"]},  # số đo suy từ đáp án qua các thao tác sau
    {"action": "unhide", "axis": "cols", "lines": ["H"]},
    {"action": "delete", "axis": "cols", "lines": ["D", "E", "H"]},
]


@pytest.fixture
def teacher(make_user, auth) -> dict[str, str]:
    return auth(make_user("teacher"))


@pytest.fixture
def url(client: TestClient, teacher: dict[str, str]) -> str:
    created = client.post(
        "/api/v1/exercises",
        data={"code": "quy-trinh-b01", "title": "Bảng kê hàng hóa", "sheet_name": SHEET},
        files={
            "starter_file": ("de.xlsx", (FOLDER / "de.xlsx").read_bytes()),
            "solution_file": ("dap-an.xlsx", (FOLDER / "dap-an.xlsx").read_bytes()),
        },
        headers=teacher,
    )
    assert created.status_code == 201, created.json()
    return f"/api/v1/exercises/{created.json()['id']}/operation-preview"


def body(index: int, operations: list[dict] = OPERATIONS) -> dict:
    return {"operations": [{"sheet": SHEET, "operation": op} for op in operations], "index": index}


def test_insert_shows_the_new_column_and_suggests_moved_headers(client, teacher, url):
    response = client.post(url, json=body(1), headers=teacher)
    assert response.status_code == 200, response.json()
    data = response.json()
    assert data["sheet"] == SHEET
    assert [(c["kind"], c["range"]) for c in data["changes"]] == [("col_inserted", "H:H")]
    assert [check["range"] for check in data["checks"]] == ["I4", "J4", "K4"]


def test_resize_gets_sizes_from_the_solution_and_a_size_check(client, teacher, url):
    data = client.post(url, json=body(3), headers=teacher).json()
    assert data["operation"]["sizes"] == {"I": 14.92, "J": 14.92}
    assert [(c["type"], c["cols"], c["equals"]) for c in data["checks"]] == [
        ("row_col_size", "I", 14.92),
        ("row_col_size", "J", 14.92),
    ]


def test_operation_that_cannot_be_done_is_422(client, teacher, url):
    wrong = [{"action": "unhide", "axis": "cols", "lines": ["F"]}]
    response = client.post(url, json=body(0, wrong), headers=teacher)
    assert response.status_code == 422
    assert response.json()["code"] == "operation_invalid"
    assert "Thao tác 1" in response.json()["message"]
    garbage = client.post(
        url, json=body(0, [{"action": "fly", "axis": "cols", "lines": ["F"]}]), headers=teacher
    )
    assert garbage.json()["code"] == "operation_invalid"


def test_students_cannot_preview(client, make_user, auth, url):
    assert client.post(url, json=body(0), headers=auth(make_user("student"))).status_code == 403
