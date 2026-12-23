"""Đọc PivotTable từ file .xlsx: `fixtures/pivot.xlsx` do Excel tạo, dữ liệu tự đặt."""

from pathlib import Path

from excel_core.readers import read_workbook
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
