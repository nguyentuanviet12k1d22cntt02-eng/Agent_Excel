"""API bản đang soạn với tài liệu soạn authoring/1 (bước 1.5, docs/thiet-ke/soan-thu-cong.md mục 6).

Backend không còn gọi LLM (đã gỡ sinh kịch bản AI, T5.5): mọi ca ở đây là luồng thủ công thuần.
"""

import copy
import io
from typing import Any

import openpyxl
import pytest
from fastapi.testclient import TestClient

CODE = "soan-khoi"
SHEET = "Bài 01"


def _workbook(value: int | None) -> bytes:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = SHEET
    sheet["B1"] = "Số lượng"
    sheet["B2"] = value
    workbook.create_sheet("Bài 02")["B2"] = "Quan sát địa chỉ ô."
    with io.BytesIO() as buffer:
        workbook.save(buffer)
        return buffer.getvalue()


def authoring_doc() -> dict[str, Any]:
    """Tài liệu soạn hai trang tính: nhập số ở Bài 01 (Red Flag), trả lời câu hỏi ở Bài 02."""
    return {
        "format": "authoring/1",
        "exercise": {"title": "Soạn theo khối", "sheet": SHEET},
        "groups": [
            {
                "id": "g1",
                "sheet": SHEET,
                "steps": [
                    {
                        "id": "nhap",
                        "title": "Nhập số lượng",
                        "blocks": [
                            {"id": "b000001", "kind": "task", "text": "Nhập số lượng vào B2."},
                            {
                                "id": "b000002",
                                "kind": "range",
                                "sheet": SHEET,
                                "range": "B2",
                                "role": "target",
                            },
                            {
                                "id": "b000003",
                                "kind": "checkpoint",
                                "criteria": [
                                    {"type": "value_equals", "range": "B2", "expected": {"from": "solution"}}
                                ],
                                "pass_message": "Đúng số lượng.",
                            },
                        ],
                        "hints": {"1": {"text": "Xem đề."}, "2": {"text": "Gõ số vào ô."}},
                    }
                ],
            },
            {
                "id": "g2",
                "sheet": "Bài 02",
                "steps": [
                    {
                        "id": "tra_loi",
                        "title": "Địa chỉ ô",
                        "blocks": [
                            {"id": "b000004", "kind": "task", "text": "Trả lời câu hỏi về địa chỉ ô."},
                            {
                                "id": "b000005",
                                "kind": "range",
                                "sheet": "Bài 02",
                                "range": "B2",
                                "role": "target",
                            },
                            {
                                "id": "b000006",
                                "kind": "question",
                                "prompt": "Địa chỉ ô là gì?",
                                "answer": "B2",
                                "correct_message": "Đúng rồi.",
                                "wrong_message": "Xem lại cột và dòng.",
                            },
                        ],
                        "hints": {"1": {"text": "Nhìn Hộp Tên."}, "2": {"text": "Chọn ô rồi đọc Hộp Tên."}},
                    }
                ],
            },
        ],
    }


@pytest.fixture
def teacher(make_user, auth) -> dict[str, str]:
    return auth(make_user("teacher"))


@pytest.fixture
def urls(client: TestClient, teacher: dict[str, str]) -> dict[str, str]:
    created = client.post(
        "/api/v1/exercises",
        data={"code": CODE, "title": "Soạn theo khối", "sheet_name": SHEET},
        files={"starter_file": ("de.xlsx", _workbook(None)), "solution_file": ("dap-an.xlsx", _workbook(7))},
        headers=teacher,
    )
    assert created.status_code == 201, created.json()
    exercise = f"/api/v1/exercises/{created.json()['id']}"
    return {"exercise": exercise, "draft": f"{exercise}/script-draft", "scripts": f"{exercise}/scripts"}


def put(client: TestClient, url: str, headers: dict[str, str], content: dict, token: str | None) -> Any:
    return client.put(url, headers=headers, json={"expected_token": token, "content": content})


def codes(issues: list[dict]) -> set[tuple[str, str]]:
    return {(issue["level"], issue["code"]) for issue in issues}


def test_complete_document_compiles_on_save_and_finalizes_with_its_authoring(client, teacher, urls):
    doc = authoring_doc()
    saved = put(client, urls["draft"], teacher, doc, None)
    assert saved.status_code == 200, saved.json()
    body = saved.json()
    assert (body["format"], body["compiled_ok"], body["saved_count"], body["base_version_id"]) == (
        "authoring/1",
        True,
        1,
        None,
    )
    assert all(issue["level"] == "warning" for issue in body["issues"])
    assert client.get(urls["draft"], headers=teacher).json() == body

    final = client.post(f"{urls['draft']}/finalize", headers=teacher, json={"edit_token": body["edit_token"]})
    assert final.status_code == 201, final.json()
    version = final.json()
    assert version["authoring"] == doc
    assert version["content"]["exercise"]["id"] == CODE
    assert version["content"]["steps"][0]["checkpoints"] == [
        {"after": 1, "checks": ["b000003_1"], "pass_message": "Đúng số lượng."}
    ]
    assert client.get(urls["draft"], headers=teacher).json() is None
    report = client.post(f"/api/v1/scripts/{version['id']}/self-check", headers=teacher)
    assert report.status_code == 200 and report.json()["errors"] == [], report.json()


def test_unfinished_document_is_kept_and_cannot_be_finalized(client, teacher, urls):
    doc = authoring_doc()
    doc["groups"][0]["steps"][0]["blocks"][1].pop("range")
    saved = put(client, urls["draft"], teacher, doc, None).json()
    assert saved["compiled_ok"] is False
    missing = [i for i in saved["issues"] if i["code"] == "field_missing"]
    assert missing[0]["block_id"] == "b000002" and missing[0]["path"].endswith("/blocks/1/range")

    rejected = client.post(
        f"{urls['draft']}/finalize", headers=teacher, json={"edit_token": saved["edit_token"]}
    )
    assert rejected.status_code == 422
    assert rejected.json()["code"] == "script_draft_invalid"
    assert {"block_id": "b000002", "code": "field_missing"}.items() <= rejected.json()["errors"][0].items()
    # Bản đang soạn vẫn còn nguyên sau lần chốt thất bại
    assert client.get(urls["draft"], headers=teacher).json()["edit_token"] == saved["edit_token"]
    assert client.get(urls["scripts"], headers=teacher).json() == []


def test_structurally_broken_document_is_rejected_with_its_place(client, teacher, urls):
    doc = authoring_doc()
    doc["groups"][0]["steps"][0]["blocks"].append({"id": "b000009", "kind": "teleport"})
    response = put(client, urls["draft"], teacher, doc, None)
    assert response.status_code == 422
    assert response.json()["code"] == "script_draft_invalid"
    assert response.json()["errors"][0]["path"] == "/groups/0/steps/0/blocks/3/kind"


def test_two_tabs_conflict_and_resend_is_idempotent(client, teacher, urls):
    doc = authoring_doc()
    first = put(client, urls["draft"], teacher, doc, None).json()
    assert put(client, urls["draft"], teacher, doc, None).json()["edit_token"] == first["edit_token"]
    changed = copy.deepcopy(doc)
    changed["exercise"]["title"] = "Đổi tên"
    second = put(client, urls["draft"], teacher, changed, first["edit_token"]).json()
    assert second["saved_count"] == 2
    stale = put(
        client,
        urls["draft"],
        teacher,
        {**changed, "exercise": {"title": "Tab cũ", "sheet": SHEET}},
        first["edit_token"],
    )
    assert stale.status_code == 409 and stale.json()["code"] == "script_draft_conflict"


def test_only_the_author_sees_and_finalizes_their_draft(client, teacher, urls, make_user, auth):
    saved = put(client, urls["draft"], teacher, authoring_doc(), None).json()
    other = auth(make_user("teacher"))
    assert client.get(urls["draft"], headers=other).json() is None
    assert (
        client.post(
            f"{urls['draft']}/finalize", headers=other, json={"edit_token": saved["edit_token"]}
        ).status_code
        == 409
    )
    student = auth(make_user("student"))
    assert client.get(urls["draft"], headers=student).status_code == 403
    assert put(client, urls["draft"], student, authoring_doc(), None).status_code == 403
    assert client.delete(urls["draft"], headers=student).status_code == 403


def test_open_an_old_version_edit_and_save_as_its_child(client, teacher, urls):
    # Phiên bản cũ lưu bằng kịch bản v1 (không có tài liệu soạn)
    compiled = put(client, urls["draft"], teacher, authoring_doc(), None).json()
    first = client.post(
        f"{urls['draft']}/finalize", headers=teacher, json={"edit_token": compiled["edit_token"]}
    ).json()
    legacy = client.post(urls["scripts"], headers=teacher, json={"content": first["content"]})
    assert legacy.status_code == 201
    # Bản lưu bằng kịch bản v1 không có tài liệu soạn trong CSDL; API trả bản chuyển ngược để Web vẽ sơ đồ
    assert legacy.json()["authoring"]["format"] == "authoring/1"

    opened = client.post(f"{urls['draft']}/from-version/{legacy.json()['id']}", headers=teacher, json={})
    assert opened.status_code == 200, opened.json()
    draft = opened.json()
    assert (draft["format"], draft["base_version_id"], draft["compiled_ok"]) == (
        "authoring/1",
        legacy.json()["id"],
        True,
    )
    again = client.post(f"{urls['draft']}/from-version/{first['id']}", headers=teacher, json={})
    assert again.status_code == 409 and again.json()["code"] == "script_draft_exists"
    replaced = client.post(
        f"{urls['draft']}/from-version/{first['id']}", headers=teacher, json={"replace": True}
    )
    assert replaced.status_code == 200 and replaced.json()["content"] == first["authoring"]

    final = client.post(
        f"{urls['draft']}/finalize", headers=teacher, json={"edit_token": replaced.json()["edit_token"]}
    )
    assert final.status_code == 201, final.json()
    child = final.json()
    assert (child["parent_version_id"], child["revision"]) == (first["id"], 3)
    assert {**child["content"], "revision": 1} == {**first["content"], "revision": 1}


def test_from_version_of_another_exercise_is_not_found(client, teacher, urls):
    other = client.post(
        "/api/v1/exercises",
        data={"code": "bai-khac", "title": "Bài khác", "sheet_name": SHEET},
        files={"starter_file": ("de.xlsx", _workbook(None)), "solution_file": ("dap-an.xlsx", _workbook(7))},
        headers=teacher,
    ).json()
    doc = authoring_doc()
    token = put(client, f"/api/v1/exercises/{other['id']}/script-draft", teacher, doc, None).json()[
        "edit_token"
    ]
    version = client.post(
        f"/api/v1/exercises/{other['id']}/script-draft/finalize", headers=teacher, json={"edit_token": token}
    ).json()
    response = client.post(f"{urls['draft']}/from-version/{version['id']}", headers=teacher, json={})
    assert response.status_code == 404


def test_legacy_draft_converted_on_read_is_rewritten_as_authoring(client, teacher, urls, app):
    import uuid

    from tutor_backend.models import ScriptDraft, User
    from tutor_backend.models.script_draft import LEGACY_FORMAT

    doc = authoring_doc()
    token = put(client, urls["draft"], teacher, doc, None).json()["edit_token"]
    version = client.post(f"{urls['draft']}/finalize", headers=teacher, json={"edit_token": token}).json()
    with app.state.session_factory() as session:
        author = session.get(User, uuid.UUID(version["created_by"]))
        assert author is not None
        session.add(
            ScriptDraft(
                exercise_id=uuid.UUID(version["exercise_id"]),
                author_id=author.id,
                edit_token=uuid.uuid4(),
                format=LEGACY_FORMAT,
                content=version["content"],
            )
        )
        session.commit()

    converted = client.get(urls["draft"], headers=teacher, params={"as_authoring": True}).json()
    assert (converted["format"], converted["compiled_ok"]) == ("authoring/1", True)
    assert client.get(urls["draft"], headers=teacher).json()["format"] == LEGACY_FORMAT  # chưa ghi lại
    rewritten = put(client, urls["draft"], teacher, converted["content"], converted["edit_token"]).json()
    assert rewritten["format"] == "authoring/1"
    assert put(client, urls["draft"], teacher, version["content"], rewritten["edit_token"]).status_code == 422


def test_discard_draft_is_idempotent(client, teacher, urls):
    put(client, urls["draft"], teacher, authoring_doc(), None)
    assert client.delete(urls["draft"], headers=teacher).status_code == 204
    assert client.get(urls["draft"], headers=teacher).json() is None
    assert client.delete(urls["draft"], headers=teacher).status_code == 204


def test_oversized_document_is_rejected(client, teacher, urls):
    doc = authoring_doc()
    doc["exercise"]["summary"] = "x" * 1000
    doc["groups"][0]["steps"][0]["blocks"] += [
        {"id": f"b{n:06d}", "kind": "notice", "text": "y" * 600} for n in range(100, 2100)
    ]
    response = put(client, urls["draft"], teacher, doc, None)
    assert response.status_code == 422 and response.json()["code"] == "script_draft_too_large"
