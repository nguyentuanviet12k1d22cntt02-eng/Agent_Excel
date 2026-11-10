"""Dựng file đề tự soạn, làm đáp án bằng Excel và đối chiếu sau từng thao tác."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from build_fixtures import FIXTURE_AUTHOR, scrub_author
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from excel_core.procedure import Operation, simulate, structure_changes
from excel_core.readers import read_workbook
from excel_core.snapshot import WorkbookSnapshot

HERE = Path(__file__).resolve().parent
SHEET = "Bài tập"
OTHER_SHEET = "Đối chiếu"
HEADERS = ("Mã hàng", "Tên hàng", "Nhóm", "Đơn vị", "Số lượng", "Đơn giá", "Thành tiền", "Ghi chú")
POSITIONS = {"edge": (1, 1), "far_cols": (4, 25), "far_rows": (120, 2)}


def _table_columns(first_col: int, headers: tuple[str, ...], blanks: list[str]) -> list[tuple[int, str]]:
    result = []
    column = first_col
    for header in headers:
        while get_column_letter(column) in blanks:
            column += 1
        result.append((column, header))
        column += 1
    return result


def _starter(path: Path, case: dict[str, Any]) -> None:
    book = Workbook()
    book.properties.creator = FIXTURE_AUTHOR
    sheet = book.active
    assert sheet is not None
    sheet.title = SHEET
    layout = case.get("layout", "standard")
    header_row, first_col = POSITIONS.get(layout, (4, 2))
    headers = HEADERS if layout != "wide" else tuple(f"Tiêu đề {n:02d}" for n in range(1, 36))
    columns = _table_columns(first_col, headers, case.get("blank_cols", []))
    if layout != "edge":
        title_row = header_row - 2
        sheet.cell(title_row, first_col, "BẢNG KÊ HÀNG HÓA")
        sheet.merge_cells(
            start_row=title_row, start_column=first_col, end_row=title_row, end_column=columns[-1][0]
        )
    for offset, (column, header) in enumerate(columns):
        sheet.cell(header_row, column, header)
        for n in range(1, 7):
            row = header_row + n
            values = (
                f"H{n:02d}",
                f"Mặt hàng {n}",
                f"N{n}",
                f"ĐV{n}",
                10 + n,
                1000 + n,
                (10 + n) * (1000 + n),
                f"Ghi chú {n}",
            )
            value = f"Mốc {offset + 1}-{n}" if layout == "wide" else values[offset]
            if layout == "formulas" and offset == 6:
                value = f"=F{row}*G{row}"
            sheet.cell(row, column, value)
    if layout == "formulas":
        sheet["B11"], sheet["H11"] = "Tổng", "=SUM(H5:H10)"
    for column in case.get("hidden_cols", []):
        sheet.column_dimensions[column].hidden = True
    for row in case.get("hidden_rows", []):
        sheet.row_dimensions[row].hidden = True
    if case.get("finish") == "other_sheet":
        book.create_sheet(OTHER_SHEET)["A1"] = "Mốc ban đầu"
    book.save(path)


def _line(sheet: Any, op: Operation, start: int, count: int = 1) -> Any:
    if op.is_col:
        return sheet.Range(sheet.Cells(1, start), sheet.Cells(1, start + count - 1)).EntireColumn
    return sheet.Range(sheet.Cells(start, 1), sheet.Cells(start + count - 1, 1)).EntireRow


def _apply(excel: Any, sheet: Any, op: Operation, autofit: bool) -> None:
    if op.action == "insert":
        _line(sheet, op, op.lines[0], op.count).Insert()
    elif op.action == "delete":
        selection = _line(sheet, op, op.lines[0])
        for index in op.lines[1:]:
            selection = excel.Union(selection, _line(sheet, op, index))
        selection.Delete()
    elif op.action == "resize":
        for index in op.lines:
            line = _line(sheet, op, index)
            if autofit:
                line.AutoFit()
            elif op.is_col:
                line.ColumnWidth = op.sizes[index]
            else:
                line.RowHeight = op.sizes[index]
    else:
        for index in op.lines:
            _line(sheet, op, index).Hidden = op.action == "hide"


def _finish(book: Any, sheet: Any, finish: str | None) -> None:
    if finish == "format_formula":
        sheet.Range("B4:J4").Font.Bold = True
        number_range = sheet.Range("F5:F10")
        dispid = number_range._oleobj_.GetIDsOfNames("NumberFormat")
        number_range._oleobj_.Invoke(dispid, 1033, 4, 0, "#,##0.00")
        sheet.Range("F11").Formula = "=SUM(F5:F10)"
    elif finish == "other_sheet":
        book.Worksheets(OTHER_SHEET).Range("A1").Value = "Mốc mới ở sheet khác"


def _compare(expected: WorkbookSnapshot, actual: WorkbookSnapshot) -> dict[str, Any]:
    left, right = expected.sheet(SHEET), actual.sheet(SHEET)
    addresses = sorted(left.cells.keys() | right.cells.keys())
    return {
        "values": {
            a: [left.cell(a).value, right.cell(a).value]
            for a in addresses
            if left.cell(a).value != right.cell(a).value
        },
        "formulas": {
            a: [left.cell(a).formula, right.cell(a).formula]
            for a in addresses
            if left.cell(a).formula != right.cell(a).formula
        },
        "merges": sorted(set(left.merged) ^ set(right.merged)),
        "hidden_cols": sorted(left.hidden_cols ^ right.hidden_cols),
        "hidden_rows": sorted(left.hidden_rows ^ right.hidden_rows),
        "structure": [c.kind.value for c in structure_changes(expected, actual, SHEET)],
    }


def _write_case(excel: Any, name: str, case: dict[str, Any], scratch: Path) -> list[dict[str, Any]]:
    folder = HERE / "quy-trinh" / name.lower()
    folder.mkdir(parents=True, exist_ok=True)
    starter, answer = folder / "de.xlsx", folder / "dap-an.xlsx"
    _starter(starter, case)
    book = excel.Workbooks.Open(str(starter))
    try:
        sheet = book.Worksheets(SHEET)
        anchor = sheet.Range("K4")
        shape = sheet.Shapes.AddTextbox(1, anchor.Left, anchor.Top, 350, 18 * len(case["steps"]) + 10)
        shape.TextFrame.Characters().Text = "\n".join(
            f"{n}. {step['instruction']}" for n, step in enumerate(case["steps"], 1)
        )
        book.Save()
        state = read_workbook(starter)
        results = []
        for n, step in enumerate(case["steps"], 1):
            op = Operation.from_json(step)
            _apply(excel, sheet, op, step.get("autofit", False))
            saved = scratch / f"{name.lower()}-{n}.xlsx"
            book.SaveCopyAs(str(saved))
            actual = read_workbook(saved)
            if step.get("autofit"):
                op = Operation(
                    op.action,
                    op.axis,
                    op.lines,
                    sizes={index: actual.sheet(SHEET).col_widths[op.name(index)] for index in op.lines},
                )
            (state,) = simulate(state, SHEET, [op])
            results.append({"step": n, **_compare(state, actual)})
        _finish(book, sheet, case.get("finish"))
        book.SaveAs(str(answer), FileFormat=51)
    finally:
        book.Close(SaveChanges=False)
    scrub_author(starter)
    scrub_author(answer)
    return results


def _build(names: list[str], cases: dict[str, Any], report: Path) -> None:
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    excel = None
    try:
        excel = win32com.client.DispatchEx("Excel.Application")
        excel.DisplayAlerts = False
        report.parent.mkdir(parents=True, exist_ok=True)
        findings = {}
        with TemporaryDirectory(dir=report.parent) as temp:
            for name in names:
                findings[name] = _write_case(excel, name, cases[name], Path(temp))
                report.write_text(
                    json.dumps(findings, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
                )
                print(name, len(findings[name]), flush=True)  # noqa: T201
    finally:
        try:
            if excel is not None:
                try:
                    for index in range(excel.Workbooks.Count, 0, -1):
                        excel.Workbooks(index).Close(SaveChanges=False)
                finally:
                    excel.Quit()
        finally:
            pythoncom.CoUninitialize()


def main() -> None:
    """Dựng toàn bộ hoặc một số trường hợp và lưu kết quả đối chiếu X01."""
    sys.stdout.reconfigure(encoding="utf-8")
    cases = json.loads((HERE / "procedure_cases.json").read_text(encoding="utf-8-sig"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", nargs="+", choices=cases)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    _build(args.only or list(cases), cases, args.report.resolve())


if __name__ == "__main__":
    main()
