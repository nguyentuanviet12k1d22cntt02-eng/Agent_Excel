"""Mẫu kịch bản (GĐ9 bước 9.1): lưu bước hoặc cả bài thành mẫu, tìm, đọc, sửa, lưu trữ.

Áp dụng mẫu vào bản đang soạn không làm đổi mẫu gốc.
"""

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

AUTHORING = Path(__file__).resolve().parents[4] / "schemas" / "authoring" / "v1" / "examples"
URL = "/api/v1/script-templates"


@pytest.fixture
def b22() -> dict[str, Any]:
    return json.loads((AUTHORING / "b22-cong-thuc.json").read_text("utf-8"))


@pytest.fixture
def teacher(make_user, auth) -> dict[str, str]:
    return auth(make_user("teacher"))


def step_template(doc: dict[str, Any]) -> dict[str, Any]:
    """Mẫu một bước như Web tạo: bước đầu tiên trong nhóm trang tính của nó, kèm nguồn bước dùng."""
    group = doc["groups"][0]
    step = group["steps"][0]
    used = set(step.get("reference_ids", []))
    return {
        "format": "authoring/1",
        "exercise": {"sheet": group.get("sheet", doc["exercise"]["sheet"])},
        "references": [r for r in doc.get("references", []) if r["id"] in used],
        "groups": [{"id": "g1", "sheet": group.get("sheet", doc["exercise"]["sheet"]), "steps": [step]}],
    }


def create(client: TestClient, headers: dict[str, str], **body: Any):
    return client.post(URL, json=body, headers=headers)


def test_create_list_get_step_and_script_templates(client, teacher, b22):
    steps = create(
        client,
        teacher,
        kind="steps",
        title="  Tính tổng một dòng bằng SUM ",
        description="Chọn ô, gõ =SUM(...), Enter",
        skills=["function_math_stat", "function_math_stat"],
        authoring=step_template(b22),
    )
    assert steps.status_code == 201, steps.json()
    created = steps.json()
    assert (created["kind"], created["title"], created["step_count"]) == (
        "steps",
        "Tính tổng một dòng bằng SUM",
        1,
    )
    assert created["skills"] == ["function_math_stat"] and created["created_by_name"]
    script = create(client, teacher, kind="script", title="Bài SUM đầy đủ", authoring=b22)
    assert script.status_code == 201, script.json()
    assert script.json()["step_count"] == sum(len(g["steps"]) for g in b22["groups"])

    listed = client.get(URL, headers=teacher).json()
    assert [t["title"] for t in listed] == ["Bài SUM đầy đủ", "Tính tổng một dòng bằng SUM"]
    assert "authoring" not in listed[0]
    assert [t["kind"] for t in client.get(URL, params={"kind": "steps"}, headers=teacher).json()] == ["steps"]
    assert [t["title"] for t in client.get(URL, params={"q": "enter"}, headers=teacher).json()] == [
        "Tính tổng một dòng bằng SUM"
    ]
    detail = client.get(f"{URL}/{created['id']}", headers=teacher).json()
    assert detail["authoring"] == step_template(b22)


def test_invalid_templates_are_rejected_with_paths(client, teacher, b22):
    broken = copy.deepcopy(b22)
    broken["groups"][0]["steps"][0]["blocks"][0]["kind"] = "khong_co"
    response = create(client, teacher, kind="script", title="Hỏng", authoring=broken)
    assert (response.status_code, response.json()["code"]) == (422, "template_invalid")
    assert all(
        e["path"].startswith("/authoring/groups/0/steps/0/blocks/0") for e in response.json()["errors"]
    )

    legacy = create(client, teacher, kind="script", title="Kịch bản v1", authoring={"schema_version": "1"})
    assert legacy.json()["errors"] == [{"path": "/authoring/format", "message": "phải là authoring/1"}]

    empty = {"format": "authoring/1", "exercise": {}, "groups": []}
    no_steps = create(client, teacher, kind="steps", title="Trống", authoring=empty)
    assert (no_steps.status_code, no_steps.json()["errors"][0]["path"]) == (422, "/authoring/groups")
    # Mẫu cả bài được phép chưa có bước (khung bài: tổng quan, nguồn, điều kiện toàn bài)
    assert create(client, teacher, kind="script", title="Khung", authoring=empty).status_code == 201


def test_only_creator_or_admin_edits_and_archive_hides(client, teacher, make_user, auth, b22):
    template = create(client, teacher, kind="steps", title="Mẫu", authoring=step_template(b22)).json()
    url = f"{URL}/{template['id']}"
    other = auth(make_user("teacher"))
    forbidden = client.patch(url, json={"title": "Đổi"}, headers=other)
    assert (forbidden.status_code, forbidden.json()["code"]) == (403, "template_forbidden")
    # Giảng viên khác vẫn xem và dùng được
    assert client.get(url, headers=other).status_code == 200

    renamed = client.patch(url, json={"title": "Mẫu SUM", "description": None}, headers=teacher).json()
    assert (renamed["title"], renamed["description"]) == ("Mẫu SUM", None)
    archived = client.patch(url, json={"archived": True}, headers=auth(make_user("admin"))).json()
    assert archived["archived_at"]
    assert client.get(URL, headers=teacher).json() == []
    assert len(client.get(URL, params={"include_archived": True}, headers=teacher).json()) == 1
    assert client.patch(url, json={"archived": False}, headers=teacher).json()["archived_at"] is None


def test_applying_template_to_draft_leaves_template_unchanged(client, teacher, exercise_files, b22):
    data = {"code": "b22-ham-tinh-tong", "title": "Hàm SUM", "sheet_name": "Bài 01"}
    exercise = client.post(
        "/api/v1/exercises", data=data, files=exercise_files("b22"), headers=teacher
    ).json()
    template = create(client, teacher, kind="script", title="Bài SUM", authoring=b22).json()
    original = client.get(f"{URL}/{template['id']}", headers=teacher).json()["authoring"]

    # Web áp dụng: bản sao vào bản đang soạn, rồi giảng viên sửa tiếp bản đang soạn
    applied = copy.deepcopy(original)
    applied["exercise"]["title"] = "Hàm SUM"
    applied["groups"][0]["steps"][0]["title"] = "Đã sửa sau khi áp dụng"
    draft_url = f"/api/v1/exercises/{exercise['id']}/script-draft"
    saved = client.put(draft_url, json={"expected_token": None, "content": applied}, headers=teacher)
    assert saved.status_code == 200 and saved.json()["compiled_ok"], saved.json()

    assert client.get(f"{URL}/{template['id']}", headers=teacher).json()["authoring"] == original


def test_students_cannot_use_templates(client, make_user, auth, b22):
    student = auth(make_user("student"))
    assert client.get(URL, headers=student).status_code == 403
    assert create(client, student, kind="script", title="X", authoring=b22).status_code == 403
