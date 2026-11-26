"""Gợi ý từ diff phải phân biệt được đề và đáp án bằng bộ chấm hiện có."""

from pathlib import Path

import openpyxl

from excel_core.diff import Change, ChangeKind, diff_workbooks, pair_request
from excel_core.readers import read_workbook
from excel_core.script.suggestions import suggest_checks


def test_suggests_verified_format_and_leaves_structural_order_to_the_author(tmp_path: Path):
    book = openpyxl.Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Bảng"
    sheet["A1"] = 100
    sheet["B1"] = 200
    starter_path, solution_path = tmp_path / "de.xlsx", tmp_path / "dap-an.xlsx"
    book.save(starter_path)
    sheet["A1"].number_format = "#,##0.00"
    sheet.merge_cells("A2:B2")
    book.save(solution_path)
    book.close()
    request = pair_request(starter_path, solution_path)
    starter, solution = read_workbook(starter_path, request), read_workbook(solution_path, request)
    diff = diff_workbooks(starter, solution)
    (fmt,) = diff.of_kind(ChangeKind.NUMBER_FORMAT)
    (merged,) = diff.of_kind(ChangeKind.MERGED)
    assert suggest_checks(fmt, starter, solution) == [
        {
            "type": "number_format",
            "range": "A1",
            "sheet": "Bảng",
            "categories": ["number"],
            "decimals": 2,
            "thousands_separator": True,
        }
    ]
    assert suggest_checks(merged, starter, solution) == [
        {"type": "merged", "sheet": "Bảng", "range": "A2:B2", "merged": True},
    ]
    unchanged = Change("Bảng", ChangeKind.VALUE, "B1", "", "")
    assert suggest_checks(unchanged, starter, solution) == []
    moved = Change("Bảng", ChangeKind.COL_INSERTED, "A:A", "", "chèn")
    assert suggest_checks(moved, starter, solution) == []
