"""Kịch bản theo quy trình (bước có `operation`): tự kiểm theo trạng thái ngay trước/sau từng thao tác, chấm
thử biết học viên đã làm tới bước nào. Bài nhỏ kiểu bài 06: hiện cột E đang ẩn rồi xóa hai cột trống D, E."""

import copy
from pathlib import Path
from typing import Any

import openpyxl
import pytest
from openpyxl.styles import Font

from excel_core.procedure import Operation
from excel_core.script import self_check_files, validate_script
from excel_core.script.grade import grade_files
from excel_core.script.relocate import relocate_check

SHEET = "S"
HEADERS = ("Mã hàng", "Tên hàng", "Số lượng", "Đơn giá")


def build(path: Path, gap: int, hidden: str | None = None) -> Path:
    """Bảng từ cột B; `gap` cột trống chen giữa cột thứ 2 và thứ 3, tiêu đề gộp cả bảng."""
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = SHEET
    ws["B2"] = "DANH SÁCH HÀNG"
    ws["B2"].font = Font(bold=True)
    ws.merge_cells(start_row=2, start_column=2, end_row=2, end_column=5 + gap)
    rows = (HEADERS, ("A01", "Bút", 10, 5000), ("A02", "Vở", 20, 12000))
    for row, values in enumerate(rows, start=4):
        for index, value in enumerate(values):
            ws.cell(row, 2 + index + (gap if index >= 2 else 0), value)
    if hidden:
        ws.column_dimensions[hidden].hidden = True
    wb.save(path)
    return path


def step(step_id: str, operation: dict[str, Any], checks: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": step_id,
        "title": step_id,
        "task": "Làm theo yêu cầu của đề.",
        "targets": {"cells": [{"range": "D4:E6", "role": "target"}]},
        "operation": operation,
        "checks": checks,
        "hints": [
            {"level": 1, "text": "Nhớ lại yêu cầu."},
            {"level": 2, "text": "Dùng nhóm Cells trên thẻ Home."},
            {
                "level": 3,
                "text": "Chọn vùng được khoanh.",
                "highlight": [{"cells": {"range": "D4:E6", "role": "target"}}],
            },
            {"level": 4, "text": "Làm như sau:", "actions": ["Chọn cột.", "Bấm lệnh."]},
        ],
    }


def literal(address: str, value: str) -> dict[str, Any]:
    return {"type": "value_equals", "range": address, "expected": {"from": "literal", "value": value}}


SCRIPT: dict[str, Any] = {
    "schema_version": "1",
    "exercise": {"id": "quy-trinh-cot", "title": "Thao tác với cột", "sheet": SHEET},
    "revision": 1,
    "meta": {"origin": "teacher"},
    "steps": [
        step(
            "s1_hien_e",
            {"action": "unhide", "axis": "cols", "lines": ["E"]},
            [{"type": "row_col_hidden", "cols": "E", "hidden": False}],
        ),
        step(
            "s2_xoa_d_e",
            {"action": "delete", "axis": "cols", "lines": ["D", "E"]},
            [literal("C4", "Tên hàng"), literal("D4", "Số lượng"), literal("E4", "Đơn giá")],
        ),
    ],
}


@pytest.fixture
def files(tmp_path: Path) -> tuple[Path, Path]:
    return build(tmp_path / "de.xlsx", gap=2, hidden="E"), build(tmp_path / "dap-an.xlsx", gap=0)


def test_procedure_script_is_valid_and_passes_self_check(files: tuple[Path, Path]):
    assert validate_script(SCRIPT).ok
    report = self_check_files(SCRIPT, *files)
    assert report.ok, report.errors
    # Hiện cột E: đạt sau bước, chưa đạt trước bước (trên file đáp án cột E là cột khác, không còn ý nghĩa)
    assert all(c.passes_on_solution and c.fails_on_starter for c in report.checks if c.step_id == "s1_hien_e")
    assert report.warnings == ()  # ô mốc C4 vốn đúng từ trước: không cảnh báo "đạt sẵn" ở bước quy trình


def test_steps_in_the_wrong_order_are_an_error(files: tuple[Path, Path]):
    swapped = copy.deepcopy(SCRIPT)
    swapped["steps"].reverse()
    report = self_check_files(swapped, *files)
    assert not report.ok
    assert any("quy trình không làm được" in e for e in report.errors)  # xóa xong thì không còn E để hiện


def test_procedure_not_reaching_the_solution_is_an_error(files: tuple[Path, Path]):
    partial = copy.deepcopy(SCRIPT)
    partial["steps"][1]["operation"]["lines"] = ["D"]  # quên xóa cột E
    report = self_check_files(partial, *files)
    assert any("còn khác đáp án" in e for e in report.errors)


def test_grading_finds_how_far_the_learner_got(files: tuple[Path, Path], tmp_path: Path):
    starter, solution = files
    middle = build(tmp_path / "giua-chung.xlsx", gap=2)  # đã hiện cột E, chưa xóa

    def statuses(current: Path) -> list[str]:
        return [s.status.value for s in grade_files(SCRIPT, current, starter, solution).steps]

    assert statuses(starter) == ["failed", "not_evaluable"]  # bước 2 "chưa tới"
    assert statuses(middle) == ["passed", "failed"]
    # Làm xong: cột E đã bị xóa (cột E bây giờ là Đơn giá), bước 1 tính là đã qua
    report = grade_files(SCRIPT, solution, starter, solution)
    assert [s.status.value for s in report.steps] == ["passed", "passed"] and report.current_step_id is None


def test_procedure_uses_the_step_sheet_instead_of_the_opening_sheet(files: tuple[Path, Path]):
    for path in files:
        workbook = openpyxl.load_workbook(path)
        workbook.create_sheet("Mở đầu")["A1"] = "Đọc trước khi thực hành"
        workbook.save(path)
        workbook.close()

    script = copy.deepcopy(SCRIPT)
    script["exercise"]["sheet"] = "Mở đầu"
    for item in script["steps"]:
        item["targets"]["cells"][0]["sheet"] = SHEET
        item["hints"][2]["highlight"][0]["cells"]["sheet"] = SHEET
        for check in item["checks"]:
            check["sheet"] = SHEET
    script["sheet_groups"] = [{"sheet": SHEET, "step_ids": [item["id"] for item in script["steps"]]}]

    assert validate_script(script).ok
    report = self_check_files(script, *files)
    assert report.ok, report.errors
    assert report.to_dict()["checks"][0]["status_on_starter"] == "failed"
    assert report.to_dict()["checks"][0]["status_on_solution"] == "passed"
    graded = grade_files(script, files[1], *files)
    assert all(item.status.value == "passed" for item in graded.steps)


def _rows_book(path: Path, *, blank_row: bool, bold: bool) -> Path:
    """Tiêu đề ở dòng 5 khi còn dòng trống 3, ở dòng 4 khi đã xóa dòng đó."""
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = SHEET
    ws["B2"] = "DANH SÁCH HÀNG"
    top = 5 if blank_row else 4
    for row, values in enumerate((HEADERS, ("A01", "Bút", 10, 5000), ("A02", "Vở", 20, 12000)), start=top):
        for column, value in enumerate(values, start=2):
            ws.cell(row, column, value).font = Font(bold=bold and row == top)
    wb.save(path)
    return path


def test_formatting_step_is_checked_where_later_deleted_rows_moved_it(tmp_path: Path):
    """Lỗi L01: in đậm tiêu đề ở dòng 5 rồi bước sau xóa dòng 3; file làm xong có tiêu đề ở dòng 4."""
    bold_step = step("s1_dam", {}, [{"type": "font", "range": "B5:E5", "bold": True}])
    del bold_step["operation"]
    script = {
        **SCRIPT,
        "steps": [
            bold_step,
            step(
                "s2_xoa",
                {"action": "delete", "axis": "rows", "lines": ["3"]},
                [literal("B4", "Mã hàng")],
            ),
        ],
    }
    starter = _rows_book(tmp_path / "de.xlsx", blank_row=True, bold=False)
    solution = _rows_book(tmp_path / "dap-an.xlsx", blank_row=False, bold=True)
    report = self_check_files(script, starter, solution)
    first = next(c for c in report.checks if c.step_id == "s1_dam")
    assert first.passes_on_solution and first.fails_on_starter, report.errors

    def statuses(current: Path) -> list[str]:
        return [s.status.value for s in grade_files(script, current, starter, solution).steps]

    assert statuses(solution) == ["passed", "passed"]
    assert statuses(_rows_book(tmp_path / "moi-dam.xlsx", blank_row=True, bold=True)) == ["passed", "failed"]
    # Xóa dòng nhưng quên in đậm: bước 1 vẫn phải bị báo
    forgot = _rows_book(tmp_path / "quen-dam.xlsx", blank_row=False, bold=False)
    assert statuses(forgot)[0] == "failed"


def test_bold_check_ignores_cells_hidden_inside_a_merge(tmp_path: Path):
    """Tiêu đề hai tầng gộp dọc B4:B5: file chỉ in đậm ô góc, ô bị che không làm trượt điều kiện."""
    script = copy.deepcopy(SCRIPT)
    only = step("s1_dam", {}, [{"type": "font", "range": "B4:C5", "bold": True}])
    del only["operation"]
    script["steps"] = [only]

    def book(name: str, *, all_bold: bool) -> Path:
        path = _rows_book(tmp_path / name, blank_row=False, bold=True)
        wb = openpyxl.load_workbook(path)
        ws = wb[SHEET]
        ws.merge_cells("B4:B5")
        ws["C5"].font = Font(bold=all_bold)
        wb.save(path)
        return path

    solution = book("dap-an.xlsx", all_bold=True)
    starter = _rows_book(tmp_path / "de.xlsx", blank_row=False, bold=False)
    assert grade_files(script, solution, starter, solution).steps[0].status.value == "passed"
    missed = grade_files(script, book("sot.xlsx", all_bold=False), starter, solution).steps[0]
    assert missed.checks[0].result.cells == ("C5",)


def test_frozen_rows_follow_inserted_and_deleted_rows_like_excel():
    check = {"type": "freeze_panes", "frozen_rows": 5, "frozen_cols": 2}

    def rows_after(*operations: dict[str, Any]) -> int:
        moved = relocate_check(check, [Operation.from_json(item) for item in operations])
        assert moved is not None and moved["frozen_cols"] == 2
        return moved["frozen_rows"]

    delete = {"action": "delete", "axis": "rows", "lines": [3]}
    insert = {"action": "insert", "axis": "rows", "lines": [2]}
    assert rows_after(delete) == 4
    assert rows_after(delete, insert) == 5
    assert rows_after({**insert, "lines": [6]}) == 5


def test_print_area_and_titles_follow_inserted_and_deleted_lines():
    check = {"type": "page_setup", "print_area": "B:I", "title_rows": "11:11"}
    delete_row = Operation.from_json({"action": "delete", "axis": "rows", "lines": [3]})
    insert_col = Operation.from_json({"action": "insert", "axis": "cols", "lines": ["A"]})
    assert relocate_check(check, [delete_row]) == {**check, "title_rows": "10:10"}
    assert relocate_check(check, [insert_col]) == {**check, "print_area": "C:J"}
    box = {"type": "page_setup", "print_area": "B7:I20"}
    assert relocate_check(box, [delete_row]) == {**box, "print_area": "B6:I19"}
