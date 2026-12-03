"""Kết quả chạy thử trên Excel của từng phiên bản (GĐ8 bước 8.3): Desktop ghi, Web đọc gắn vào khối."""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

AUTHORING = Path(__file__).resolve().parents[4] / "schemas" / "authoring" / "v1" / "examples"
STARTED, FINISHED = "2026-12-02T08:00:00Z", "2026-12-02T08:12:00Z"


def results() -> dict[str, Any]:
    """Bước 1 đạt trên Excel, bước 2 còn sai một điều kiện, bước 3 chưa tới."""
    return {
        "finished": False,
        "steps": [
            {
                "step_id": "s1_first_total",
                "status": "passed",
                "checks": [
                    {"index": i, "type": t, "status": "passed"}
                    for i, t in enumerate(["is_formula", "formula_uses_function", "value_equals"])
                ],
            },
            {
                "step_id": "s2_copy_down",
                "status": "failed",
                "checks": [
                    {"index": 0, "type": "is_formula", "status": "passed"},
                    {"index": 2, "type": "formula_consistent", "status": "failed"},
                ],
            },
            {"step_id": "s3_grand_total", "status": "not_reached", "checks": []},
        ],
        "global_checks": [{"index": 0, "type": "data_unchanged", "status": "passed"}],
    }


@pytest.fixture
def teacher(make_user, auth) -> dict[str, str]:
    return auth(make_user("teacher"))


@pytest.fixture
def version_url(client: TestClient, teacher: dict[str, str], exercise_files) -> str:
    created = client.post(
        "/api/v1/exercises",
        data={"code": "b22-ham-tinh-tong", "title": "Hàm SUM", "sheet_name": "Bài 01"},
        files=exercise_files("b22"),
        headers=teacher,
    )
    assert created.status_code == 201, created.json()
    draft_url = f"/api/v1/exercises/{created.json()['id']}/script-draft"
    doc = json.loads((AUTHORING / "b22-chuyen-nguoc.json").read_text("utf-8"))
    saved = client.put(draft_url, headers=teacher, json={"expected_token": None, "content": doc})
    assert saved.status_code == 200 and saved.json()["compiled_ok"], saved.json()
    final = client.post(
        f"{draft_url}/finalize", headers=teacher, json={"edit_token": saved.json()["edit_token"]}
    )
    assert final.status_code == 201, final.json()
    return f"/api/v1/scripts/{final.json()['id']}"


def post_run(client: TestClient, url: str, headers: dict[str, str], body: dict[str, Any]) -> Any:
    return client.post(f"{url}/preview-runs", headers=headers, json=body)


def test_desktop_records_a_run_and_web_reads_it_attached_to_blocks(client, teacher, version_url):
    body = {
        "started_at": STARTED,
        "finished_at": FINISHED,
        "excel_build": "16.0.20326",
        "ui_language": "en-US",
        "results": results(),
    }
    created = post_run(client, version_url, teacher, body)
    assert created.status_code == 201, created.json()
    assert (created.json()["excel_build"], created.json()["ui_language"]) == ("16.0.20326", "en-US")

    runs = client.get(f"{version_url}/preview-runs", headers=teacher)
    assert runs.status_code == 200, runs.json()
    (run,) = runs.json()
    steps = run["results"]["steps"]
    assert steps[0]["path"] == "/groups/0/steps/0"
    assert [(c["path"], c["block_id"]) for c in steps[0]["checks"]] == [
        (f"/groups/0/steps/0/blocks/4/criteria/{i}", "b000005") for i in range(3)
    ]
    assert steps[1]["checks"][1] == {
        "index": 2,
        "type": "formula_consistent",
        "status": "failed",
        "path": "/groups/0/steps/1/blocks/2/criteria/2",
        "block_id": "b000008",
    }
    assert run["results"]["global_checks"][0]["path"] == "/global_checks/0"
    assert run["results"]["global_checks"][0]["block_id"] is None


def test_runs_are_listed_newest_first(client, teacher, version_url):
    for finished in ("2026-12-02T08:10:00Z", "2026-12-02T09:10:00Z"):
        body = {"started_at": STARTED, "finished_at": finished, "results": results()}
        assert post_run(client, version_url, teacher, body).status_code == 201
    runs = client.get(f"{version_url}/preview-runs", headers=teacher).json()
    assert [r["finished_at"][:16] for r in runs] == ["2026-12-02T09:10", "2026-12-02T08:10"]


@pytest.mark.parametrize(
    ("change", "path"),
    [
        (lambda r: r["steps"][0].update(step_id="s9_khong_co"), "/results/steps/0/step_id"),
        (
            lambda r: r["steps"][1]["checks"].append({"index": 9, "type": "x", "status": "passed"}),
            "/results/steps/1/checks",
        ),
    ],
)
def test_results_that_do_not_match_the_version_are_rejected(client, teacher, version_url, change, path):
    body = {"started_at": STARTED, "finished_at": FINISHED, "results": results()}
    change(body["results"])
    response = post_run(client, version_url, teacher, body)
    assert response.status_code == 422 and response.json()["code"] == "preview_run_mismatch"
    assert response.json()["errors"][0]["path"] == path
    assert client.get(f"{version_url}/preview-runs", headers=teacher).json() == []


def test_students_cannot_record_or_read_runs(client, version_url, make_user, auth):
    student = auth(make_user("student"))
    body = {"started_at": STARTED, "finished_at": FINISHED, "results": results()}
    assert post_run(client, version_url, student, body).status_code == 403
    assert client.get(f"{version_url}/preview-runs", headers=student).status_code == 403
