"""Soạn kịch bản hai trang tính, lưu dở và phát hành qua API thủ công (T6.8)."""

import io

import openpyxl
from fastapi.testclient import TestClient


def _workbook(value: int | None, sheet: str = "Bài 01", address: str = "B2") -> bytes:
    workbook = openpyxl.Workbook()
    first = workbook.active
    assert first is not None
    first.title = sheet
    first["B1"] = "Số lượng"
    first[address] = value
    workbook.create_sheet("Bài 02")["B2"] = "Quan sát địa chỉ ô."
    with io.BytesIO() as buffer:
        workbook.save(buffer)
        return buffer.getvalue()


def _step(step_id: str, sheet: str, checks: list[dict]) -> dict:
    target = {"sheet": sheet, "range": "B2", "role": "target"}
    return {
        "id": step_id,
        "title": "Thực hành",
        "task": "Thực hiện yêu cầu trên trang tính.",
        "targets": {"cells": [target]},
        "checks": checks,
        "hints": [
            {"level": 1, "text": "Xem yêu cầu."},
            {"level": 2, "text": "Xem cột cần điền."},
            {"level": 3, "text": "Quan sát vùng được khoanh.", "highlight": [{"cells": target}]},
            {"level": 4, "text": "Thực hiện trên trang tính.", "actions": ["Chọn vùng rồi thực hiện."]},
        ],
    }


def test_author_can_resume_and_publish_two_sheet_script(client: TestClient, make_user, auth):
    headers = auth(make_user("teacher"))
    code = "soan-thu-cong"
    exercise = client.post(
        "/api/v1/exercises",
        data={"code": code, "title": "Soạn thủ công", "sheet_name": "Bài 01"},
        files={"starter_file": ("de.xlsx", _workbook(None)), "solution_file": ("dap-an.xlsx", _workbook(7))},
        headers=headers,
    )
    assert exercise.status_code == 201, exercise.json()
    exercise_url = f"/api/v1/exercises/{exercise.json()['id']}"
    draft_url = f"{exercise_url}/script-draft"
    assert client.get(draft_url, headers=headers).json() is None
    content = {
        "schema_version": "1",
        "revision": 1,
        "exercise": {"id": code, "title": "Soạn thủ công", "sheet": "Bài 01"},
        "steps": [_step("nhap", "Bài 01", [])],
    }
    content["steps"][0]["hints"][0]["text"] = ""
    incomplete = client.put(draft_url, headers=headers, json={"expected_token": None, "content": content})
    assert incomplete.status_code == 200, incomplete.json()
    previous = incomplete.json()["edit_token"]
    assert client.get(draft_url, headers=auth(make_user("teacher"))).json() is None
    assert client.get(draft_url, headers=auth(make_user("student"))).status_code == 403
    assert client.get(draft_url, headers=headers).json()["content"] == content
    rejected = client.post(f"{draft_url}/finalize", headers=headers, json={"edit_token": previous})
    assert rejected.status_code == 422, rejected.json()
    assert client.get(draft_url, headers=headers).json()["edit_token"] == previous
    assert client.get(f"{exercise_url}/scripts", headers=headers).json() == []

    content["steps"][0]["hints"][0]["text"] = "Đọc yêu cầu."
    content["steps"][0]["checks"] = [
        {"type": "value_equals", "range": "B2", "expected": {"from": "solution"}}
    ]
    content["steps"].append(
        _step(
            "tra_loi",
            "Bài 02",
            [
                {
                    "type": "learner_answer",
                    "prompt": "Địa chỉ ô là gì?",
                    "answer": "B2",
                    "correct_message": "Đúng rồi.",
                    "wrong_message": "Xem lại cột và dòng.",
                }
            ],
        )
    )
    content["sheet_groups"] = [
        {"sheet": "Bài 01", "step_ids": ["nhap"]},
        {"sheet": "Bài 02", "step_ids": ["tra_loi"]},
    ]
    body = {"expected_token": previous, "content": content}
    complete = client.put(draft_url, headers=headers, json=body)
    assert complete.status_code == 200, complete.json()
    token = complete.json()["edit_token"]
    assert client.put(draft_url, headers=headers, json=body).json()["edit_token"] == token
    stale = client.put(draft_url, headers=headers, json={**body, "content": {**content, "steps": []}})
    assert stale.status_code == 409, stale.json()
    assert (
        client.post(f"{draft_url}/finalize", headers=headers, json={"edit_token": previous}).status_code
        == 409
    )

    saved = client.post(f"{draft_url}/finalize", headers=headers, json={"edit_token": token})
    assert saved.status_code == 201, saved.json()
    version = saved.json()
    assert (version["origin"], version["revision"], version["content"]) == ("teacher", 1, content)
    assert client.get(draft_url, headers=headers).json() is None
    assert client.post(f"{draft_url}/finalize", headers=headers, json={"edit_token": token}).json() == version
    assert len(client.get(f"{exercise_url}/scripts", headers=headers).json()) == 1
    version_url = f"/api/v1/scripts/{version['id']}"
    preview = client.get(f"{version_url}/preview-bundle", headers=headers)
    assert preview.status_code == 200, preview.json()
    assert preview.json()["content"]["sheet_groups"] == content["sheet_groups"]
    for action, status in (("submit", "pending_review"), ("approve", "approved"), ("publish", "published")):
        response = client.post(f"{version_url}/{action}", headers=headers)
        assert response.status_code == 200, response.json()
        assert response.json()["status"] == status


def test_authoring_suggests_checks_and_remaps_a_source_without_writing_it(
    client: TestClient, make_user, auth
):
    headers = auth(make_user("teacher"))

    def exercise(code, sheet, address):
        response = client.post(
            "/api/v1/exercises",
            data={"code": code, "title": code, "sheet_name": sheet},
            files={
                "starter_file": ("de.xlsx", _workbook(None, sheet, address)),
                "solution_file": ("dap-an.xlsx", _workbook(7, sheet, address)),
            },
            headers=headers,
        )
        assert response.status_code == 201, response.json()
        return f"/api/v1/exercises/{response.json()['id']}"

    source_url = exercise("bai-nguon", "Bài 01", "B2")
    destination = exercise("bai-dich", "Nhập liệu", "D5")
    check = {"type": "value_equals", "range": "B2", "expected": {"from": "solution"}}
    step = _step("nhap", "Bài 01", [check])
    step["hints"][3]["guide"] = [{"action": "select_cells", "range": "B2", "text": "Chọn vùng được khoanh."}]
    source = {
        "schema_version": "1",
        "revision": 1,
        "exercise": {"id": "bai-nguon", "title": "Bài nguồn", "sheet": "Bài 01"},
        "steps": [step],
        "sheet_groups": [{"sheet": "Bài 01", "step_ids": ["nhap"]}],
    }
    saved = client.post(f"{source_url}/scripts", headers=headers, json={"content": source})
    assert saved.status_code == 201, saved.json()
    version_url = f"/api/v1/scripts/{saved.json()['id']}"
    suggest_url = f"{destination}/script-suggestions"
    diff = client.get(suggest_url, headers=headers, params={"sheet": "Nhập liệu"})
    assert diff.status_code == 200, diff.json()
    suggestions = diff.json()
    assert suggestions["sheets"] == ["Nhập liệu"]
    suggested_check = {**check, "sheet": "Nhập liệu", "range": "D5"}
    assert any(item["checks"] == [suggested_check] for item in suggestions["changes"])
    in_range = client.get(suggest_url, headers=headers, params={"sheet": "Nhập liệu", "range": "C4:E6"})
    assert any(item["checks"] == [suggested_check] for item in in_range.json()["changes"])
    elsewhere = client.get(suggest_url, headers=headers, params={"sheet": "Nhập liệu", "range": "H20"})
    assert all(item["range"] != "D5" for item in elsewhere.json()["changes"])
    assert client.get(suggest_url, headers=headers, params={"range": "Sai!A1"}).status_code == 422
    assert client.get(suggest_url, headers=auth(make_user("student"))).status_code == 403

    preview_url = f"{destination}/script-transfer-preview"
    invalid = client.post(preview_url, headers=headers, json={"content": {**source, "steps": ["sai"]}})
    assert invalid.status_code == 422
    assert any(item["path"].startswith("/steps/0") for item in invalid.json()["errors"])
    unmapped = client.post(preview_url, headers=headers, json={"content": source})
    assert unmapped.status_code == 200, unmapped.json()
    assert any(
        item["path"] == "/exercise/sheet" and item["level"] == "error"
        for item in unmapped.json()["locations"]
    )
    assert client.get(f"{destination}/script-draft", headers=headers).json() is None

    only_sheet = {"content": source, "sheet_map": {"Bài 01": "Nhập liệu"}}
    pending = client.post(preview_url, headers=headers, json=only_sheet).json()
    assert any(item["path"] == "/steps/0/checks/0/range" for item in pending["locations"])
    corrected = client.post(
        preview_url,
        headers=headers,
        json={
            **only_sheet,
            "range_map": {item["path"]: "D5" for item in pending["locations"] if item["range"]},
        },
    )
    assert corrected.status_code == 200, corrected.json()
    mapped = corrected.json()
    assert not any(item["level"] for item in mapped["locations"]), mapped
    assert mapped["reference_errors"] == []
    content = mapped["content"]
    assert content["exercise"]["id"] == "bai-dich"
    assert content["sheet_groups"] == [{"sheet": "Nhập liệu", "step_ids": ["nhap"]}]
    assert content["steps"][0]["hints"][3]["guide"][0]["range"] == "D5"
    assert client.get(version_url, headers=headers).json()["content"] == source

    draft_url = f"{destination}/script-draft"
    draft = client.put(draft_url, headers=headers, json={"expected_token": None, "content": content})
    assert draft.status_code == 200, draft.json()
    finalized = client.post(
        f"{draft_url}/finalize", headers=headers, json={"edit_token": draft.json()["edit_token"]}
    )
    assert finalized.status_code == 201, finalized.json()
    # Lưu chỉ kiểm tầng 1–2, không chấm trên file đề/đáp án
    assert finalized.json()["self_check_report"] == {"schema_ok": True, "cross_reference_errors": []}
