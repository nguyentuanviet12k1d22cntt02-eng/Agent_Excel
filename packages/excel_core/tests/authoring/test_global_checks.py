"""Điều kiện toàn bài soạn trên trình soạn (GĐ7 bước 7.2): biên dịch, tự kiểm đạt trên đề và đáp án, bài làm
xóa cột dữ liệu gốc thì trượt."""

import copy
from pathlib import Path

import openpyxl
import pytest

from excel_core.authoring import compile_authoring, decompile_script
from excel_core.checks import CheckStatus
from excel_core.script import find_schema_file, load_script, self_check_files
from excel_core.script.grade import grade_files

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "b09"
STARTER, SOLUTION = FIXTURES / "de.xlsx", FIXTURES / "dap-an.xlsx"
B09 = load_script(find_schema_file().parent / "examples" / "b09-du-lieu-dang-so.json")
SHEET = B09["exercise"]["sheet"]

# Như giảng viên nhập trên biểu mẫu: vùng chữ thường, có khoảng trắng, mô tả và trang tính để trống
FORM_CHECKS = [
    {"type": "data_unchanged", "range": " b17:i22 ", "description": "Không sửa bảng số liệu thô."},
    {"type": "is_formula", "range": "H10:H14", "sheet": "", "description": ""},
]


@pytest.fixture(scope="module")
def script() -> dict:
    doc = copy.deepcopy(decompile_script(B09))
    doc["global_checks"] = FORM_CHECKS
    result = compile_authoring(doc, B09["exercise"]["id"])
    assert result.ok, [str(i) for i in result.errors]
    assert result.script is not None
    return result.script


def test_form_checks_compile_to_v1_global_checks(script: dict):
    assert script["global_checks"] == [
        {"type": "data_unchanged", "range": "B17:I22", "description": "Không sửa bảng số liệu thô."},
        {"type": "is_formula", "range": "H10:H14"},
    ]


def test_global_checks_pass_on_starter_and_solution(script: dict):
    report = self_check_files(script, STARTER, SOLUTION)
    assert report.ok, report.errors
    globals_ = [c for c in report.checks if c.step_id is None]
    assert [c.type for c in globals_] == ["data_unchanged", "is_formula"]
    assert all(c.on_starter.passed and c.passes_on_solution for c in globals_)


def test_global_check_failing_on_starter_is_a_self_check_error(script: dict):
    # Công thức F10:F14 chỉ có trên đáp án: "giữ công thức" toàn bài sai ngay từ file đề
    wrong = {**script, "global_checks": [{"type": "is_formula", "range": "F10:F14"}]}
    report = self_check_files(wrong, STARTER, SOLUTION)
    assert any("điều kiện toàn bài" in e and "không đạt" in e for e in report.errors), report.errors


def test_learner_deleting_a_source_column_fails_the_global_checks(script: dict, tmp_path: Path):
    passed = grade_files(script, SOLUTION, STARTER, SOLUTION)
    assert [g.result.status for g in passed.global_checks] == [CheckStatus.PASSED, CheckStatus.PASSED]

    book = openpyxl.load_workbook(SOLUTION)
    book[SHEET].delete_cols(4)  # xóa cột D của bảng số liệu thô, các cột sau dồn sang trái
    current = tmp_path / "bai-lam.xlsx"
    book.save(current)
    failed = grade_files(script, current, STARTER, SOLUTION)
    assert [g.result.status for g in failed.global_checks] == [CheckStatus.FAILED, CheckStatus.FAILED]
    assert failed.global_checks[1].result.code in {"hardcoded_value", "empty"}
