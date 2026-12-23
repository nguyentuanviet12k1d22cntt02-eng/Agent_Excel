"""Đọc PivotTable từ file .xlsx: `fixtures/pivot.xlsx` do Excel tạo, dữ liệu tự đặt."""

from pathlib import Path
from types import SimpleNamespace as Fake

from excel_core.readers import read_workbook
from excel_core.readers.com_reader import _read_pivot
from excel_core.snapshot import PivotValue

FILE = Path(__file__).resolve().parents[1] / "fixtures" / "pivot.xlsx"


def test_pivots_are_read_from_the_file():
    grouped, crossed, blank = read_workbook(FILE).sheets["Bao cao"].pivots
    assert (grouped.name, grouped.range) == ("Pivot_nhom", "B4:E12")
    # Nguồn là Table có dòng tổng: đổi ra địa chỉ, bỏ dòng tổng
    assert grouped.source == "Du lieu!A1:E13"
    assert (grouped.rows, grouped.columns, grouped.filters) == (("Nhóm", "Tên hàng"), (), ("Khu vực",))
    assert grouped.values == (
        PivotValue("Tiền", "sum", "Tổng tiền"),
        PivotValue("Số lượng", "average", "Trung bình SL"),
    )
    assert (grouped.layout, grouped.subtotals, grouped.total_row) == ("tabular", "bottom", False)
    assert (grouped.style, grouped.banded_rows) == ("PivotStyleMedium9", True)

    assert (crossed.rows, crossed.columns) == (("Tên hàng",), ("Khu vực",))
    assert (crossed.layout, crossed.total_row, crossed.total_col) == ("compact", True, False)
    assert (blank.name, blank.rows, blank.values, blank.style) == ("PivotTable3", (), (), None)


def _fields(*items: tuple[str, int]) -> Fake:
    found = [
        Fake(
            Name=name, Position=place, Caption=name, Subtotals=(False,), LayoutForm=0, LayoutCompactRow=False
        )
        for name, place in items
    ]
    return Fake(Count=len(found), Item=lambda index: found[index - 1])


def test_com_fields_are_ordered_by_position():
    """Excel trả trường theo thứ tự cột nguồn; "Months" tự gom đứng sau "Days" dù ở vị trí 1 (L33)."""
    table = Fake(
        Name="P",
        TableRange1=Fake(Address="$B$2:$F$9"),
        TableStyle2="",
        ShowTableStyleRowStripes=False,
        ColumnGrand=True,
        RowGrand=True,
        PivotCache=lambda: Fake(OLAP=True),
        RowFields=_fields(("[T].[Loại].[Loại]", 2), ("[T].[Tên].[Tên]", 1)),
        ColumnFields=_fields(("[T].[Ngày].[Days (Ngày)]", 2), ("[T].[Ngày].[Months (Ngày)]", 1)),
        PageFields=_fields(),
        DataFields=_fields(("[Measures].[Sum of Tiền]", 2), ("[Measures].[Sum of SL]", 1)),
    )
    pivot = _read_pivot(None, table)
    assert pivot.rows == ("Tên", "Loại")
    assert pivot.columns == ("Months (Ngày)", "Days (Ngày)")
    assert [value.field for value in pivot.values] == ["SL", "Tiền"]
