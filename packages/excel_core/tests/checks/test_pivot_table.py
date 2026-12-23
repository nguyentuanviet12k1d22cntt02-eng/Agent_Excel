"""pivot_table: nguồn, trường ở từng khu vực, cách trình bày và tên của PivotTable."""

import dataclasses

import pytest

from excel_core.checks import CheckStatus
from excel_core.procedure import Operation, apply_operation
from excel_core.snapshot import (
    PivotInfo,
    PivotValue,
    PropertyGroup,
    snapshot_from_dict,
    snapshot_to_dict,
)

AT = {"type": "pivot_table", "range": "G4"}
RIGHT = PivotInfo(
    name="Pivot_nhom",
    range="G4:I12",
    source="S!A1:E13",
    rows=("Nhóm", "Tên hàng"),
    columns=("Khu vực",),
    filters=("Năm",),
    values=(PivotValue("Tiền", "sum", "Tổng tiền "),),
    layout="tabular",
    subtotals="bottom",
    total_row=True,
    total_col=False,
    style="PivotStyleMedium9",
    banded_rows=True,
)
FULL = {
    **AT,
    "source": "A1:E13",
    "row_fields": ["nhóm", "Tên hàng"],
    "column_fields": ["Khu vực"],
    "filter_fields": ["Năm"],
    "values": [{"field": "Tiền", "function": "sum", "label": "Tổng tiền"}],
    "layout": "tabular",
    "subtotals": "bottom",
    "total_row": True,
    "total_col": False,
    "style": "pivotstylemedium9",
    "banded_rows": True,
    "name": "pivot_nhom",
}


def book(kit, *pivots: PivotInfo):
    return kit.book(kit.sheet(pivots=pivots))


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({}, None),
        ({"range": "K4:M12"}, "wrong_pivot_place"),
        ({"source": "S!A1:E12"}, "wrong_pivot_source"),
        ({"source": "Khac!A1:E13"}, "wrong_pivot_source"),
        ({"source": None}, None),  # Data Model không ghi vùng nguồn
        ({"rows": ("Tên hàng", "Nhóm")}, "wrong_pivot_rows"),
        ({"rows": ("Nhóm",)}, "wrong_pivot_rows"),
        ({"columns": ()}, "wrong_pivot_columns"),
        ({"filters": ()}, "wrong_pivot_filters"),
        ({"values": ()}, "wrong_pivot_values"),
        ({"values": (PivotValue("Tiền", "count", "Tổng tiền"),)}, "wrong_pivot_function"),
        ({"values": (PivotValue("Tiền", "sum", "Sum of Tiền"),)}, "wrong_pivot_label"),
        ({"layout": "compact"}, "wrong_pivot_layout"),
        ({"subtotals": "top"}, "wrong_pivot_subtotals"),
        ({"total_row": False}, "wrong_pivot_totals"),
        ({"total_col": True}, "wrong_pivot_totals"),
        ({"style": None}, "wrong_pivot_style"),
        ({"banded_rows": False}, "wrong_pivot_style"),
        ({"name": "PivotTable1"}, "wrong_pivot_name"),
    ],
)
def test_each_part_is_checked(kit, change: dict, code: str | None):
    assert kit.run(FULL, book(kit, dataclasses.replace(RIGHT, **change))).code == code


def test_only_what_is_written_is_checked(kit):
    assert kit.run(AT, book(kit, RIGHT)).passed
    assert kit.run({"type": "pivot_table", "row_fields": ["Nhóm", "Tên hàng"]}, book(kit, RIGHT)).passed
    assert kit.run(AT, book(kit)).code == "missing_pivot"


def test_the_closest_pivot_is_reported_when_there_are_many(kit):
    empty = PivotInfo("PivotTable1", "N4:P21", "S!A1:E12")
    anywhere = {key: value for key, value in FULL.items() if key != "range"}
    assert kit.run(anywhere, book(kit, empty, RIGHT)).passed
    renamed = dataclasses.replace(RIGHT, name="PivotTable2")
    assert kit.run(anywhere, book(kit, empty, renamed)).code == "wrong_pivot_name"


def test_date_fields_added_by_excel_are_not_an_error(kit):
    """Excel 365 kéo trường ngày vào thì tự thêm tháng, ngày: bảng chỉ mở cấp đầu."""
    grouped = dataclasses.replace(
        RIGHT, columns=("Months (Ngày bán)", "Days (Ngày bán)", "Ngày bán"), rows=("Nhóm", "Tên hàng")
    )
    months = {**AT, "column_fields": ["Months (Ngày bán)"]}
    assert kit.run(months, book(kit, grouped)).passed
    assert kit.run(months, book(kit, dataclasses.replace(grouped, columns=("Ngày bán",)))).code == (
        "wrong_pivot_columns"
    )
    both = {**AT, "column_fields": ["Months (Ngày bán)", "Ngày bán"]}
    assert kit.run(both, book(kit, dataclasses.replace(grouped, columns=("Months (Ngày bán)",)))).code == (
        "wrong_pivot_columns"
    )


def test_pivot_must_be_gone(kit):
    check = {**AT, "exists": False}
    assert kit.run(check, book(kit)).passed
    assert kit.run(check, book(kit, RIGHT)).code == "pivot_still_exists"


def test_pivots_not_read_is_not_a_failure(kit):
    page = kit.sheet()
    unread = dataclasses.replace(page, sheet_groups=page.sheet_groups - {PropertyGroup.PIVOTS})
    assert kit.run(AT, kit.book(unread)).status == CheckStatus.NOT_EVALUABLE


def test_snapshot_keeps_pivots(kit):
    current = book(kit, RIGHT)
    assert snapshot_from_dict(snapshot_to_dict(current)) == current


def test_pivot_moves_with_inserted_rows(kit):
    moved = apply_operation(
        kit.sheet(pivots=(RIGHT,)),
        Operation.from_json({"action": "insert", "axis": "rows", "lines": ["2"], "count": 2}),
    )
    assert [p.range for p in moved.pivots] == ["G6:I14"]
