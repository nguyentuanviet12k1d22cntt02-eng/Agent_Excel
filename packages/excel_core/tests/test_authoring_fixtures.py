"""Bộ dữ liệu thử của trình soạn thủ công (fixtures/authoring/, dựng bằng build_authoring_fixtures.py).

Bảo đảm dữ liệu thử đúng như mô tả trong `authoring_cases.json` trước khi các bước sau dùng nó để kiểm biên
dịch, tự kiểm và chấm thử: diff đề → đáp án ra đúng loại thay đổi; điều kiện đạt trên đáp án và bài làm đúng,
trượt trên đề; mỗi bài làm sai trượt đúng điều kiện với đúng mã lỗi.
"""

import json
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from excel_core.checks import CheckContext, CheckStatus, codes_for, read_requests, run_check
from excel_core.diff import diff_files, pair_request
from excel_core.readers import read_workbook
from excel_core.script import schema_issues
from excel_core.snapshot import WorkbookSnapshot, merge_requests

FIXTURES = Path(__file__).resolve().parent / "fixtures"
FOLDER = FIXTURES / "authoring"
CASES = json.loads((FIXTURES / "authoring_cases.json").read_text(encoding="utf-8"))
GROUPS = {group["id"]: group for group in CASES["groups"]}
ATTEMPTS = [(group["id"], name) for group in CASES["groups"] for name in group["attempts"]]


@cache
def snapshot(group_id: str, variant: str) -> WorkbookSnapshot:
    """Đọc như khi tự kiểm: vùng đang dùng của cặp đề/đáp án cộng phần mà các điều kiện cần."""
    folder, group = FOLDER / group_id, GROUPS[group_id]
    request = merge_requests(
        [
            pair_request(folder / "de.xlsx", folder / "dap-an.xlsx"),
            *read_requests(group["checks"], group["sheet"]).values(),
        ]
    )
    return read_workbook(folder / f"{variant}.xlsx", request)


def results(group_id: str, variant: str) -> list[Any]:
    group = GROUPS[group_id]
    ctx = CheckContext(
        current=snapshot(group_id, variant),
        default_sheet=group["sheet"],
        starter=snapshot(group_id, "de"),
        solution=snapshot(group_id, "dap-an"),
    )
    return [run_check(check, ctx) for check in group["checks"]]


def test_matrix_has_eight_groups_with_a_correct_and_two_wrong_attempts_each():
    assert len(GROUPS) == 8
    for group in GROUPS.values():
        wrong = [name for name in group["attempts"] if name.startswith("sai-")]
        assert "dung" in group["attempts"], group["id"]
        assert len(wrong) >= 2, group["id"]


@pytest.mark.parametrize("group_id", GROUPS)
def test_every_file_of_the_group_exists(group_id: str):
    names = ["de", "dap-an", *GROUPS[group_id]["attempts"]]
    missing = [name for name in names if not (FOLDER / group_id / f"{name}.xlsx").is_file()]
    assert not missing, f"thiếu file, chạy build_authoring_fixtures.py: {missing}"


@pytest.mark.parametrize("group_id", GROUPS)
def test_checks_are_valid_against_the_script_schema(group_id: str):
    group = GROUPS[group_id]
    script = {
        "schema_version": "1",
        "revision": 1,
        "exercise": {"id": f"thu-{group_id}", "title": group["title"], "sheet": group["sheet"]},
        "steps": [
            {
                "id": "s1",
                "title": group["title"],
                "task": "Làm theo yêu cầu.",
                "targets": {"cells": [{"range": "A1", "role": "target"}]},
                "checks": group["checks"],
                "hints": [
                    {"level": 1, "text": "Gợi ý 1."},
                    {"level": 2, "text": "Gợi ý 2."},
                    {
                        "level": 3,
                        "text": "Gợi ý 3.",
                        "highlight": [{"cells": {"range": "A1", "role": "target"}}],
                    },
                    {"level": 4, "text": "Gợi ý 4.", "actions": ["Làm."]},
                ],
            }
        ],
    }
    assert schema_issues(script) == []


@pytest.mark.parametrize("group_id", GROUPS)
def test_starter_to_solution_diff_has_the_expected_kinds(group_id: str):
    diff = diff_files(FOLDER / group_id / "de.xlsx", FOLDER / group_id / "dap-an.xlsx")
    assert {change.kind.value for change in diff} == set(GROUPS[group_id]["diff_kinds"]), diff.to_text()


@pytest.mark.parametrize("group_id", GROUPS)
def test_every_check_passes_on_the_solution(group_id: str):
    failed = [(i, r) for i, r in enumerate(results(group_id, "dap-an")) if r.status != CheckStatus.PASSED]
    assert not failed


@pytest.mark.parametrize("group_id", GROUPS)
def test_checks_fail_on_the_starter_unless_the_exercise_keeps_the_file(group_id: str):
    statuses = [r.status for r in results(group_id, "de")]
    if GROUPS[group_id]["starter_fails"]:
        assert all(status == CheckStatus.FAILED for status in statuses), statuses
    else:
        assert all(status == CheckStatus.PASSED for status in statuses), statuses


@pytest.mark.parametrize(("group_id", "attempt"), ATTEMPTS, ids=[f"{g}/{a}" for g, a in ATTEMPTS])
def test_attempt_fails_exactly_where_the_cases_say(group_id: str, attempt: str):
    expected = GROUPS[group_id]["attempts"][attempt]
    got = results(group_id, attempt)
    if not expected:
        failed = [(i, r.code, r.detail) for i, r in enumerate(got) if r.status != CheckStatus.PASSED]
        assert not failed, f"bài làm đúng bị chấm trượt: {failed}"
    for item in expected:
        result = got[item["check"]]
        assert (result.status, result.code) == (CheckStatus.FAILED, item["code"]), result


@pytest.mark.parametrize("group_id", GROUPS)
def test_failed_results_only_return_codes_the_check_type_publishes(group_id: str):
    # Phản hồi theo mã (bước 3.3) chỉ cho chọn mã trong CODES: evaluate không được trả mã ngoài danh mục
    group = GROUPS[group_id]
    for variant in ["de", "dap-an", *group["attempts"]]:
        for check, result in zip(group["checks"], results(group_id, variant), strict=True):
            if result.status == CheckStatus.FAILED:
                assert result.code in codes_for(check["type"]), (variant, check["type"], result.code)
