"""Tự kiểm bản đang soạn trên đề và đáp án (GĐ8 bước 8.1) với bộ dữ liệu thử 0.3: kết quả gắn đúng khối."""

import json
from pathlib import Path

import pytest

from excel_core.authoring import CheckState, draft_self_check
from excel_core.checks import code_descriptions

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CASES = json.loads((FIXTURES / "authoring_cases.json").read_text(encoding="utf-8"))["groups"]
GROUPS = {group["id"]: group for group in CASES}
LIVE_ONLY = {"range_selected", "observation_only", "learner_answer", "printed_to_pdf"}


def doc_of(group: dict) -> dict:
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
                    }
                ],
            }
        ],
    }


def files(group_id: str, solution: str = "dap-an") -> tuple[Path, Path]:
    folder = FIXTURES / "authoring" / group_id
    return folder / "de.xlsx", folder / f"{solution}.xlsx"


@pytest.mark.parametrize("group_id", sorted(GROUPS))
def test_correct_draft_passes_on_starter_and_solution(group_id: str):
    group = GROUPS[group_id]
    report = draft_self_check(doc_of(group), "bai-thu", *files(group_id))
    assert report.compiled, report.issues
    assert len(report.results) == len(group["checks"])
    for j, (result, check) in enumerate(zip(report.results, group["checks"], strict=True)):
        # Kết quả gắn đúng tiêu chí trong khối Kiểm chứng
        assert result.path == f"/groups/0/steps/0/blocks/2/criteria/{j}"
        assert result.block_id == "bverify" and result.step_id == "s1" and result.type == check["type"]
        expected = CheckState.NEEDS_EXCEL if check["type"] in LIVE_ONLY else CheckState.PASSED
        assert result.state == expected, result.message
    errors = [f for f in report.findings if f.level == "error"]
    assert errors == [] if group["starter_fails"] else errors


WRONG = [
    (group["id"], attempt, failure)
    for group in CASES
    for attempt, failures in group["attempts"].items()
    for failure in failures
    # Điều kiện so với đáp án luôn đạt khi chính bài làm được dùng làm đáp án: không thử được theo cách này
    if attempt != "dung" and "solution" not in json.dumps(group["checks"][failure["check"]])
]


@pytest.mark.parametrize(("group_id", "attempt", "failure"), WRONG, ids=[f"{g}/{a}" for g, a, _ in WRONG])
def test_wrong_solution_file_fails_the_right_block_with_the_right_code(
    group_id: str, attempt: str, failure: dict
):
    # Giảng viên tải nhầm bài làm sai làm đáp án: tự kiểm chỉ ra điều kiện không đạt, đúng mã lỗi
    report = draft_self_check(doc_of(GROUPS[group_id]), "bai-thu", *files(group_id, attempt))
    result = report.results[failure["check"]]
    assert result.state == CheckState.FAILED
    assert result.block_id == "bverify"
    reason = code_descriptions()[failure["code"]]
    assert reason[1:] in result.message  # nói bằng tiếng Việt, không lộ mã lỗi
    assert failure["code"] not in result.message


def test_global_checks_are_attached_to_the_global_checks_panel():
    group = GROUPS["dia-chi-nhieu-trang"]
    doc = {
        **doc_of(group),
        # Dữ liệu ở trang Danh_muc chỉ có trên đáp án: "giữ dữ liệu" toàn bài sai; tên bài ở A1 thì giữ được
        "global_checks": [
            {"type": "data_unchanged", "range": "C4:C6", "sheet": "Danh_muc"},
            {"type": "data_unchanged", "range": "A1"},
        ],
    }
    report = draft_self_check(doc, "bai-thu", *files("dia-chi-nhieu-trang"))
    wrong, kept = report.results[0], report.results[1]
    assert (wrong.path, wrong.block_id, wrong.step_id) == ("/global_checks/0", None, None)
    assert wrong.state == CheckState.FAILED and "đáp án" in wrong.message
    assert (kept.path, kept.state, kept.message) == (
        "/global_checks/1",
        CheckState.PASSED,
        "Đạt trên cả file đề và file đáp án.",
    )


def test_draft_with_compile_errors_reports_the_issues_without_running():
    doc = doc_of(GROUPS["trang-in"])
    doc["groups"][0]["steps"][0]["blocks"][1]["range"] = "A1:"
    report = draft_self_check(doc, "bai-thu", *files("trang-in"))
    assert not report.compiled and report.results == ()
    assert "range_invalid" in [i.code.value for i in report.issues]


def test_step_already_done_on_starter_is_a_finding_on_the_step():
    # Nhóm quan sát: mọi điều kiện giữ nguyên dữ liệu nên đạt sẵn trên đề, bước vô nghĩa nếu chỉ có chúng
    report = draft_self_check(doc_of(GROUPS["quan-sat-tuong-tac"]), "bai-thu", *files("quan-sat-tuong-tac"))
    assert all(r.state == CheckState.PASSED and "đạt sẵn" in r.message for r in report.results)
    assert [(f.level, f.path) for f in report.findings if "đạt sẵn trên file đề" in f.message] == [
        ("error", "/groups/0/steps/0")
    ]
    # Câu cho người soạn không kèm mã bước: đường dẫn đã chỉ đúng bước
    assert any(f.message.startswith("Mọi điều kiện đã đạt sẵn") for f in report.findings)


def test_unreadable_file_is_a_whole_exercise_finding(tmp_path: Path):
    broken = tmp_path / "hong.xlsx"
    broken.write_bytes(b"khong phai xlsx")
    starter, _ = files("trang-in")
    report = draft_self_check(doc_of(GROUPS["trang-in"]), "bai-thu", starter, broken)
    assert report.compiled and report.results == ()
    assert [(f.level, f.path) for f in report.findings] == [("error", "")]
    assert report.to_dict()["counts"] == {"passed": 0, "failed": 0, "needs_excel": 0, "no_data": 0}
