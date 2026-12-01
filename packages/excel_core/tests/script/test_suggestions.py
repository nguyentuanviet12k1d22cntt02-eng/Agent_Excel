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


# ---------------------------------------------------------------- ô công thức: ba mức chặt (GĐ5 bước 5.5)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def formula_suggestions(folder: Path) -> dict[str, list[dict]]:
    request = pair_request(folder / "de.xlsx", folder / "dap-an.xlsx")
    starter = read_workbook(folder / "de.xlsx", request)
    solution = read_workbook(folder / "dap-an.xlsx", request)
    return {
        change.range or "": suggest_checks(change, starter, solution)
        for change in diff_workbooks(starter, solution).changes
        if change.kind == ChangeKind.FORMULA
    }


def test_b22_formula_suggestions_match_the_hand_written_script():
    import json

    from excel_core.script import find_schema_file

    script = json.loads(
        (find_schema_file().parent / "examples" / "b22-ham-tinh-tong.json").read_text(encoding="utf-8")
    )
    found = formula_suggestions(FIXTURES / "b22")
    assert set(found) == {"F9:F19", "C20:F20"}

    def shapes(checks):
        return {(c["type"], tuple(c.get("functions", ()))) for c in checks}

    suggested = set().union(*(shapes(checks) for checks in found.values()))
    for step in script["steps"]:
        wanted = shapes(c for c in step["checks"] if c["type"].startswith(("formula_", "is_formula")))
        assert wanted <= suggested, step["id"]
    levels = [c["description"] for c in found["F9:F19"] if "description" in c]
    assert levels == [
        "Mức 1: dùng hàm SUM.",
        "Mức 2: sao chép công thức đồng nhất.",
        "Mức 3: đúng từng tham số như =SUM(C9:E9).",
    ]


def test_lookup_suggestion_keeps_absolute_table_and_literal_arguments():
    found = formula_suggestions(FIXTURES / "authoring" / "cong-thuc")
    (arguments,) = [c for c in found["E4:E9"] if c["type"] == "formula_arguments"]
    assert arguments["arguments"] == [
        {"position": 1, "range": "C4"},
        {"position": 2, "range": "$H$4:$I$6", "absolute": True},
        {"position": 3, "value": 2},
        {"position": 4, "value": False},
    ]
    # IF: điều kiện là biểu thức, so theo R1C1 (GĐ5 bước 5.8)
    (condition,) = [c for c in found["G4:G9"] if c["type"] == "formula_arguments"]
    assert condition["arguments"] == [
        {"position": 1, "expression": "F4>=10000000"},
        {"position": 2, "value": "Cao"},
        {"position": 3, "value": "Thường"},
    ]


def test_operator_only_formula_gets_no_function_level_and_single_cell_no_copy_level(tmp_path: Path):
    paths = {}
    for name, cells in (("de", {}), ("dap-an", {"C1": "=SUM(A1:B1)", "D1": "=A1+B1", "D2": "=A2+B2"})):
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        for row in (1, 2):
            sheet[f"A{row}"], sheet[f"B{row}"] = row, row * 2
        for address, value in cells.items():
            sheet[address] = value
        paths[name] = tmp_path / f"{name}.xlsx"
        workbook.save(paths[name])
    request = pair_request(paths["de"], paths["dap-an"])
    starter, solution = (read_workbook(paths[n], request) for n in ("de", "dap-an"))
    found = {
        change.range: {c["type"] for c in suggest_checks(change, starter, solution)}
        for change in diff_workbooks(starter, solution).changes
        if change.kind == ChangeKind.FORMULA
    }
    # file do openpyxl ghi chưa có giá trị đã tính nên không có value_equals: chỉ so các mức về hàm
    levels = {"formula_uses_function", "formula_consistent", "formula_arguments"}
    assert found["D1:D2"] & levels == set()
    assert found["C1"] & levels == {"formula_uses_function", "formula_arguments"}
