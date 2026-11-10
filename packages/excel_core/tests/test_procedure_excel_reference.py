"""Đối chiếu với đáp án do Excel làm ra và kiểm dung sai kích thước."""

import dataclasses
from pathlib import Path

import pytest

from excel_core.checks import CheckContext, CheckStatus, run_check
from excel_core.procedure import Operation, simulate, structure_changes, with_sheet
from excel_core.readers import read_workbook
from excel_core.snapshot import CELL_GROUPS, RangeRequest, ReadRequest

FIXTURES = Path(__file__).parent / "fixtures/quy-trinh"
SHEET = "Bài tập"


@pytest.mark.xfail(strict=True, reason="PH-01: Excel hiện cột ẩn khi gán độ rộng", raises=AssertionError)
def test_resizing_hidden_column_matches_the_excel_answer():
    starter = read_workbook(FIXTURES / "a47/de.xlsx")
    excel = read_workbook(FIXTURES / "a47/dap-an.xlsx")
    resize = Operation.from_json({"action": "resize", "axis": "cols", "lines": ["E"], "sizes": {"E": 15}})

    (simulated,) = simulate(starter, SHEET, [resize])

    assert simulated.sheet(SHEET).hidden_cols == excel.sheet(SHEET).hidden_cols
    assert structure_changes(simulated, excel, SHEET) == []


@pytest.mark.xfail(strict=True, reason="PH-02: tham chiếu công thức giữ địa chỉ cũ", raises=AssertionError)
def test_insert_updates_formula_references_as_excel_does():
    starter = read_workbook(FIXTURES / "b10/de.xlsx")
    insert = Operation.from_json({"action": "insert", "axis": "cols", "lines": ["F"]})

    (simulated,) = simulate(starter, SHEET, [insert])

    # Giá trị tham chiếu được lấy từ bản lưu Excel ở bước đầu của X01.
    assert simulated.sheet(SHEET).cell("I5").formula == "=G5*H5"
    assert simulated.sheet(SHEET).cell("I11").formula == "=SUM(I5:I10)"


@pytest.mark.parametrize(("difference", "passed"), [(0, True), (0.1, True), (0.5, True), (2, False)])
def test_size_check_uses_half_a_unit_tolerance(difference, passed):
    request = ReadRequest((RangeRequest(SHEET, "A1:K12", CELL_GROUPS),))
    starter = read_workbook(FIXTURES / "a40/de.xlsx", request)
    sheet = starter.sheet(SHEET)
    current = with_sheet(
        starter, dataclasses.replace(sheet, col_widths={**sheet.col_widths, "C": 25 + difference})
    )

    check = run_check({"type": "row_col_size", "cols": "C", "equals": 25}, CheckContext(current, SHEET))

    assert (check.status == CheckStatus.PASSED) is passed
