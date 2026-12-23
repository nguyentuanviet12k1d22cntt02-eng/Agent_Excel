"""excel_table: tạo Excel Table, đặt tên, dòng tổng, kiểu bảng."""

import dataclasses

import pytest

from excel_core.checks import CheckStatus
from excel_core.procedure import Operation, apply_operation
from excel_core.snapshot import PropertyGroup, TableInfo, snapshot_from_dict, snapshot_to_dict

RANGE = {"type": "excel_table", "range": "B10:E17"}
NAMED = {**RANGE, "name": "Bang_ban_hang"}
RIGHT = TableInfo("Bang_ban_hang", "B10:E17", style="TableStyleMedium2")


def book(kit, *tables: TableInfo):
    return kit.book(kit.sheet(tables=tables))


@pytest.mark.parametrize(
    ("table", "code"),
    [
        (RIGHT, None),
        (dataclasses.replace(RIGHT, name="BANG_BAN_HANG"), None),
        (dataclasses.replace(RIGHT, range="B10:E18", totals_row=True), None),
        (None, "missing_table"),
        (dataclasses.replace(RIGHT, range="H1:J5"), "missing_table"),
        (dataclasses.replace(RIGHT, range="B10:E18"), "wrong_table_range"),
        (dataclasses.replace(RIGHT, range="B11:E17"), "wrong_table_range"),
        (dataclasses.replace(RIGHT, name="Table1"), "wrong_table_name"),
    ],
)
def test_table_covers_the_data_and_has_the_name(kit, table: TableInfo | None, code: str | None):
    assert kit.run(NAMED, book(kit, *([table] if table else []))).code == code


def test_the_right_table_is_found_among_many(kit):
    other = TableInfo("Khac", "B20:E25")
    assert kit.run(NAMED, book(kit, other, RIGHT)).passed
    assert kit.run({"type": "excel_table", "name": "bang_ban_hang"}, book(kit, other, RIGHT)).passed
    assert kit.run({"type": "excel_table", "name": "Bang2"}, book(kit, other)).code == "wrong_table_name"
    assert kit.run({"type": "excel_table"}, book(kit)).code == "missing_table"


def test_totals_row_and_style(kit):
    totals = dataclasses.replace(RIGHT, range="B10:E18", totals_row=True)
    assert kit.run({**RANGE, "totals_row": True}, book(kit, totals)).passed
    assert kit.run({**RANGE, "totals_row": True}, book(kit, RIGHT)).code == "wrong_totals_row"
    assert kit.run({**RANGE, "totals_row": False}, book(kit, totals)).code == "wrong_totals_row"
    assert kit.run({**RANGE, "style": "tablestylemedium2"}, book(kit, RIGHT)).passed
    plain = dataclasses.replace(RIGHT, style=None)
    assert kit.run({**RANGE, "style": "TableStyleMedium2"}, book(kit, plain)).code == "wrong_table_style"


def test_table_must_be_gone(kit):
    check = {**RANGE, "exists": False}
    assert kit.run(check, book(kit)).passed
    assert kit.run(check, book(kit, RIGHT)).code == "table_still_exists"
    assert kit.run({**check, "name": "Khac"}, book(kit, RIGHT)).passed


def test_tables_not_read_is_not_a_failure(kit):
    page = kit.sheet()
    unread = dataclasses.replace(page, sheet_groups=page.sheet_groups - {PropertyGroup.TABLES})
    assert kit.run(RANGE, kit.book(unread)).status == CheckStatus.NOT_EVALUABLE


def test_snapshot_keeps_tables_and_stays_readable_when_there_are_none(kit):
    current = book(kit, RIGHT)
    assert snapshot_from_dict(snapshot_to_dict(current)) == current
    assert "tables" not in snapshot_to_dict(book(kit))["snapshot"]["sheets"][kit.SHEET]


def test_deleting_a_row_shrinks_the_table(kit):
    after = apply_operation(
        kit.sheet(tables=(RIGHT,)), Operation.from_json({"action": "delete", "axis": "rows", "lines": ["13"]})
    )
    assert [t.range for t in after.tables] == ["B10:E16"]
