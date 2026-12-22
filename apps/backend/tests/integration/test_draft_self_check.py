"""Tự kiểm bản đang soạn trên file đề và đáp án (GĐ8 bước 8.1): bộ dữ liệu thử 0.3, bản đúng và bản sai.

Chỉ đọc: không tạo phiên bản, không đổi bản đang soạn, không chặn lưu.
"""

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

EXCEL_FIXTURES = Path(__file__).resolve().parents[4] / "packages" / "excel_core" / "tests" / "fixtures"
CASES = {
    g["id"]: g for g in json.loads((EXCEL_FIXTURES / "authoring_cases.json").read_text("utf-8"))["groups"]
}
GROUP = CASES["cong-thuc"]


def authoring_doc(checks: list[dict[str, Any]]) -> dict[str, Any]:
    """Bài một bước của nhóm Công thức: khối Kiểm chứng chứa các điều kiện của bộ dữ liệu thử."""
    return {
        "format": "authoring/1",
        "exercise": {"title": GROUP["title"], "sheet": GROUP["sheet"]},
        "groups": [
            {
                "id": "g1",
                "sheet": GROUP["sheet"],
                "steps": [
                    {
                        "id": "s1",
                        "title": "Tra cứu và tính tiền",
                        "blocks": [
                            {"id": "btask01", "kind": "task", "text": "Điền công thức theo đề."},
                            {"id": "brange1", "kind": "range", "range": "E4"},
                            {"id": "bverify", "kind": "verify", "criteria": checks},
                        ],
                        "hints": {"1": {"text": "Đọc đề."}, "2": {"text": "Dùng hàm tra cứu."}},
                    }
                ],
            }
        ],
    }


@pytest.fixture
def teacher(make_user, auth) -> dict[str, str]:
    return auth(make_user("teacher"))


@pytest.fixture
def draft_url(client: TestClient, teacher: dict[str, str], exercise_files) -> str:
    created = client.post(
        "/api/v1/exercises",
        data={"code": "cong-thuc", "title": GROUP["title"], "sheet_name": GROUP["sheet"]},
        files=exercise_files("authoring/cong-thuc"),
        headers=teacher,
    )
    assert created.status_code == 201, created.json()
    return f"/api/v1/exercises/{created.json()['id']}/script-draft"


def save(client: TestClient, url: str, headers: dict[str, str], doc: dict, token: str | None = None) -> dict:
    saved = client.put(url, headers=headers, json={"expected_token": token, "content": doc})
    assert saved.status_code == 200, saved.json()
    return saved.json()


def self_check(client: TestClient, url: str, headers: dict[str, str], token: str) -> Any:
    return client.post(f"{url}/self-check", headers=headers, json={"edit_token": token})


def test_correct_draft_passes_every_check_and_nothing_is_saved(client, teacher, draft_url):
    draft = save(client, draft_url, teacher, authoring_doc(GROUP["checks"]))
    response = self_check(client, draft_url, teacher, draft["edit_token"])
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["compiled"] is True and body["issues"] == []
    assert [r["state"] for r in body["results"]] == ["passed"] * len(GROUP["checks"])
    assert [r["path"] for r in body["results"]] == [
        f"/groups/0/steps/0/blocks/2/criteria/{i}" for i in range(len(GROUP["checks"]))
    ]
    assert {r["block_id"] for r in body["results"]} == {"bverify"}
    assert body["counts"] == {"passed": len(GROUP["checks"]), "failed": 0, "needs_excel": 0, "no_data": 0}
    # Chỉ đọc: bản đang soạn giữ nguyên, chưa có phiên bản nào
    assert client.get(draft_url, headers=teacher).json() == draft
    scripts = client.get(draft_url.replace("script-draft", "scripts"), headers=teacher)
    assert scripts.json() == []


def test_wrong_draft_fails_the_wrong_criterion_and_still_saves(client, teacher, draft_url):
    checks = copy.deepcopy(GROUP["checks"])
    lookup = next(i for i, c in enumerate(checks) if c["type"] == "formula_arguments")
    checks[lookup]["function"] = "HLOOKUP"  # giảng viên chọn nhầm hàm: đáp án dùng VLOOKUP
    draft = save(client, draft_url, teacher, authoring_doc(checks))
    body = self_check(client, draft_url, teacher, draft["edit_token"]).json()
    failed = [r for r in body["results"] if r["state"] == "failed"]
    assert [(r["path"], r["block_id"], r["type"]) for r in failed] == [
        (f"/groups/0/steps/0/blocks/2/criteria/{lookup}", "bverify", "formula_arguments")
    ]
    assert "công thức không dùng đúng hàm" in failed[0]["message"]
    # Không chặn lưu: sửa tiếp và lưu bình thường
    again = save(client, draft_url, teacher, authoring_doc(GROUP["checks"]), draft["edit_token"])
    assert again["saved_count"] == draft["saved_count"] + 1


def test_unfinished_draft_returns_compile_issues_without_checking(client, teacher, draft_url):
    doc = authoring_doc(GROUP["checks"])
    doc["groups"][0]["steps"][0]["blocks"][1]["range"] = "E4:"
    draft = save(client, draft_url, teacher, doc)
    body = self_check(client, draft_url, teacher, draft["edit_token"]).json()
    assert body["compiled"] is False and body["results"] == []
    assert ("range_invalid", "/groups/0/steps/0/blocks/1/range") in {
        (i["code"], i["path"]) for i in body["issues"]
    }


def test_stale_token_or_missing_draft_is_a_conflict(client, teacher, draft_url):
    assert self_check(client, draft_url, teacher, "00000000-0000-4000-8000-000000000000").status_code == 409
    draft = save(client, draft_url, teacher, authoring_doc(GROUP["checks"]))
    save(client, draft_url, teacher, authoring_doc(GROUP["checks"][:1]), draft["edit_token"])
    stale = self_check(client, draft_url, teacher, draft["edit_token"])
    assert stale.status_code == 409 and stale.json()["code"] == "script_draft_conflict"


# ----- Chấm thử file bài làm theo bản đang soạn (GĐ8 bước 8.2) -----

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def try_out(client: TestClient, url: str, headers: dict[str, str], token: str, attempt: str) -> Any:
    data = (EXCEL_FIXTURES / "authoring" / "cong-thuc" / f"{attempt}.xlsx").read_bytes()
    return client.post(
        f"{url}/try-out",
        headers=headers,
        data={"edit_token": token},
        files={"file": (f"{attempt}.xlsx", data, XLSX)},
    )


@pytest.mark.parametrize("attempt", [a for a in GROUP["attempts"] if a != "dung"])
def test_wrong_attempt_reports_code_and_cells_on_the_block(client, teacher, draft_url, attempt):
    draft = save(client, draft_url, teacher, authoring_doc(GROUP["checks"]))
    response = try_out(client, draft_url, teacher, draft["edit_token"], attempt)
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["compiled"] is True
    step = body["report"]["steps"][0]
    assert (body["report"]["current_step_id"], step["path"], step["status"]) == (
        "s1",
        "/groups/0/steps/0",
        "failed",
    )
    for failure in GROUP["attempts"][attempt]:
        graded = step["checks"][failure["check"]]
        assert (graded["status"], graded["code"]) == ("failed", failure["code"])
        assert graded["path"] == f"/groups/0/steps/0/blocks/2/criteria/{failure['check']}"
        assert graded["block_id"] == "bverify"
    # Chỉ đọc: bản đang soạn giữ nguyên
    assert client.get(draft_url, headers=teacher).json() == draft


def test_correct_attempt_passes_and_cells_point_at_wrong_cells_otherwise(client, teacher, draft_url):
    draft = save(client, draft_url, teacher, authoring_doc(GROUP["checks"]))
    done = try_out(client, draft_url, teacher, draft["edit_token"], "dung").json()["report"]
    assert done["current_step_id"] is None and done["steps"][0]["status"] == "passed"
    wrong = try_out(client, draft_url, teacher, draft["edit_token"], "sai-go-cung").json()["report"]
    typed = wrong["steps"][0]["checks"][0]  # is_formula E4:G9: bài này gõ tay kết quả cột Thành tiền
    assert typed["code"] == "hardcoded_value"
    assert typed["cells"] == ["F4", "F5", "F6", "F7", "F8", "F9"]


def test_try_out_rejects_stale_token_and_non_xlsx_file(client, teacher, draft_url):
    draft = save(client, draft_url, teacher, authoring_doc(GROUP["checks"]))
    stale = try_out(client, draft_url, teacher, "00000000-0000-4000-8000-000000000000", "dung")
    assert stale.status_code == 409
    text = client.post(
        f"{draft_url}/try-out",
        headers=teacher,
        data={"edit_token": draft["edit_token"]},
        files={"file": ("bai-lam.txt", b"khong phai excel", "text/plain")},
    )
    assert text.status_code == 422 and text.json()["code"] == "file_type_invalid"


def test_try_out_of_unfinished_draft_returns_issues(client, teacher, draft_url):
    doc = authoring_doc(GROUP["checks"])
    doc["groups"][0]["steps"][0]["blocks"][1]["range"] = "E4:"
    draft = save(client, draft_url, teacher, doc)
    body = try_out(client, draft_url, teacher, draft["edit_token"], "dung").json()
    assert body["compiled"] is False and body["report"] is None and body["issues"]
