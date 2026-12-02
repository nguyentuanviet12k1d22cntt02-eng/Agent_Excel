"""Chấm thử file bài làm theo bản đang soạn (GĐ8 bước 8.2) với bộ dữ liệu thử 0.3: đúng mã lỗi và đúng ô."""

import json
from pathlib import Path

import pytest

from excel_core.address import parse_range
from excel_core.authoring import draft_try_out

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CASES = json.loads((FIXTURES / "authoring_cases.json").read_text(encoding="utf-8"))["groups"]
GROUPS = {group["id"]: group for group in CASES}


def doc_of(group: dict, feedback: list[dict] | None = None) -> dict:
    """Bài một bước: yêu cầu, vùng làm bài, khối Kiểm chứng chứa các điều kiện của nhóm."""
    ranged = next((c["range"] for c in group["checks"] if "range" in c and "sheet" not in c), "A1")
    return {
        "format": "authoring/1",
        "exercise": {"title": group["title"], "sheet": group["sheet"]},
        "groups": [
            {
                "id": "g1",
                "sheet": group["sheet"],
                "steps": [
                    {
                        "id": "s1",
                        "title": group["title"],
                        "blocks": [
                            {"id": "btask01", "kind": "task", "text": "Làm theo đề."},
                            {"id": "brange1", "kind": "range", "range": ranged.split(":")[0]},
                            {"id": "bverify", "kind": "verify", "criteria": group["checks"]},
                        ],
                        "hints": {"1": {"text": "Đọc đề."}, "2": {"text": "Dùng công cụ phù hợp."}},
                        "feedback": feedback or [],
                    }
                ],
            }
        ],
    }


def try_out(group_id: str, attempt: str, feedback: list[dict] | None = None):
    folder = FIXTURES / "authoring" / group_id
    return draft_try_out(
        doc_of(GROUPS[group_id], feedback),
        "bai-thu",
        folder / f"{attempt}.xlsx",
        folder / "de.xlsx",
        folder / "dap-an.xlsx",
    )


@pytest.mark.parametrize("group_id", sorted(GROUPS))
def test_correct_attempt_passes_every_block(group_id: str):
    result = try_out(group_id, "dung")
    assert result.compiled and result.report is not None
    step = result.report["steps"][0]
    assert step["path"] == "/groups/0/steps/0"
    assert {c["status"] for c in step["checks"]} <= {"passed", "not_evaluable"}
    assert [c["path"] for c in step["checks"]] == [
        f"/groups/0/steps/0/blocks/2/criteria/{i}" for i in range(len(GROUPS[group_id]["checks"]))
    ]
    assert result.report["current_step_id"] in (None, "s1")


WRONG = [
    (group["id"], attempt, failure)
    for group in CASES
    for attempt, failures in group["attempts"].items()
    for failure in failures
]


@pytest.mark.parametrize(("group_id", "attempt", "failure"), WRONG, ids=[f"{g}/{a}" for g, a, _ in WRONG])
def test_wrong_attempt_reports_the_right_code_and_cells_on_the_right_block(
    group_id: str, attempt: str, failure: dict
):
    result = try_out(group_id, attempt)
    assert result.report is not None
    check = GROUPS[group_id]["checks"][failure["check"]]
    graded = result.report["steps"][0]["checks"][failure["check"]]
    assert (graded["status"], graded["code"], graded["block_id"]) == ("failed", failure["code"], "bverify")
    assert result.report["current_step_id"] == "s1"
    # Ô báo sai nằm trong vùng của điều kiện (để Desktop khoanh đúng chỗ)
    if "range" in check and graded["cells"]:
        area = parse_range(check["range"])
        for cell in graded["cells"]:
            address = parse_range(cell.split("!")[-1])
            assert area.min_col <= address.min_col and address.max_col <= area.max_col, cell
            assert area.min_row <= address.min_row and address.max_row <= area.max_row, cell


def test_feedback_of_the_failed_code_is_what_the_tutor_will_say():
    feedback = [{"code": "hardcoded_value", "message": "Đừng gõ tay kết quả."}]
    result = try_out("cong-thuc", "sai-go-cung", feedback)
    assert result.report is not None
    assert result.report["steps"][0]["feedback"] == feedback


def test_draft_with_compile_errors_is_not_graded():
    doc = doc_of(GROUPS["trang-in"])
    doc["groups"][0]["steps"][0]["blocks"][2]["criteria"] = []
    doc["groups"][0]["steps"][0]["blocks"][1]["range"] = ""
    folder = FIXTURES / "authoring" / "trang-in"
    result = draft_try_out(doc, "bai-thu", folder / "dung.xlsx", folder / "de.xlsx", folder / "dap-an.xlsx")
    assert not result.compiled and result.report is None and result.issues
