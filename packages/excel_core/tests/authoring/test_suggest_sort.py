"""Đề "tính thêm cột rồi sắp xếp": nhận ra bước sắp xếp, bước tính đạt cả trước lẫn sau khi sắp xếp."""

from dataclasses import replace
from datetime import datetime

from excel_core.authoring.suggest import Task, suggest_steps
from excel_core.checks import CheckContext, run_check
from excel_core.formula import to_r1c1
from excel_core.snapshot import (
    CELL_GROUPS,
    SHEET_GROUPS,
    CellSnapshot,
    RangeRead,
    SheetSnapshot,
    WorkbookSnapshot,
)

SHEET = "Luong"
HEAD = ("Mã", "Ngày công", "Đơn giá", "Lương")
# Ngày công cũng giảm dần sau khi sắp theo Lương; NV2, NV3 bằng ngày công, NV3 đứng trước nhờ lương cao
PEOPLE = [("NV1", 20, 100), ("NV2", 24, 100), ("NV3", 24, 200), ("NV4", 10, 100)]


def _cell(value: object, **extra) -> CellSnapshot:
    kind = "text" if isinstance(value, str) else "number"
    return CellSnapshot(value=value if kind == "text" else float(value), value_kind=kind, **extra)  # type: ignore[arg-type]


def _book(rows: list[tuple], *, solved: bool, note: bool = True) -> WorkbookSnapshot:
    cells = {f"{col}3": _cell(text) for col, text in zip("ABCD", HEAD, strict=True)}
    for r, (code, days, price) in enumerate(rows, start=4):
        cells |= {f"A{r}": _cell(code), f"B{r}": _cell(days), f"C{r}": _cell(price)}
        if solved:
            a1 = f"=B{r}*C{r}"
            cells[f"D{r}"] = _cell(days * price, formula=a1, formula_r1c1=to_r1c1(a1, r, 4))
    if note:
        cells["A8"] = _cell("Người lập bảng")
    sheet = SheetSnapshot(
        name=SHEET, cells=cells, read_ranges=(RangeRead("A1:H20", CELL_GROUPS),), sheet_groups=SHEET_GROUPS
    )
    return WorkbookSnapshot("openpyxl", datetime(2026, 12, 24), None, (SHEET,), SHEET, {SHEET: sheet})


STARTER = _book(PEOPLE, solved=False)
COMPUTED = _book(PEOPLE, solved=True)
SORTED = _book([PEOPLE[2], PEOPLE[1], PEOPLE[0], PEOPLE[3]], solved=True)


def _codes(step: dict, current: WorkbookSnapshot) -> list[str | None]:
    context = CheckContext(current, SHEET, STARTER, SORTED)
    return [run_check(check, context).code for check in step["blocks"][-1]["criteria"]]


def test_sort_after_computing_column_is_recognised():
    result = suggest_steps(STARTER, SORTED)
    assert [item.task for item in result.steps] == [Task.FORMULA, Task.SORT]
    assert result.skipped == ()
    (check,) = result.steps[1].step["blocks"][-1]["criteria"]
    assert check == {
        "type": "sorted_by",
        "sheet": SHEET,
        "range": "A3:D7",  # dòng ghi chú ngay dưới bảng không thuộc bảng
        "key_column": "Lương",
        "order": "desc",
    }


def test_formula_step_passes_before_and_after_sorting():
    formula, sort = (item.step for item in suggest_steps(STARTER, SORTED).steps)
    assert set(_codes(formula, COMPUTED)) == {None}
    assert _codes(sort, COMPUTED) == ["not_sorted"]
    assert set(_codes(formula, SORTED)) == {None}
    assert _codes(sort, SORTED) == [None]


def test_wrong_value_is_still_caught_before_sorting():
    formula = suggest_steps(STARTER, SORTED).steps[0].step
    sheet = COMPUTED.sheets[SHEET]
    a1 = "=B5+C5"
    wrong = replace(sheet.cells["D5"], value=124.0, formula=a1, formula_r1c1=to_r1c1(a1, 5, 4))
    current = replace(COMPUTED, sheets={SHEET: replace(sheet, cells={**sheet.cells, "D5": wrong})})
    assert "wrong_value" in _codes(formula, current)


def test_empty_key_column_is_not_sorted():
    sort = suggest_steps(STARTER, SORTED).steps[1].step
    assert _codes(sort, STARTER) == ["not_sorted"]


def test_rows_changed_by_hand_are_not_a_sort():
    typed = _book([("NV9", 24, 200), PEOPLE[1], PEOPLE[0], PEOPLE[3]], solved=True)
    assert Task.SORT not in [item.task for item in suggest_steps(STARTER, typed).steps]
