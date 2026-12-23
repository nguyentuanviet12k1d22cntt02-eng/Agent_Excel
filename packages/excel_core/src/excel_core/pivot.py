"""Tên trường, hàm tổng hợp của PivotTable về một cách ghi chung cho cả bộ đọc file và bộ đọc COM."""

import re

from excel_core.address import AddressError, CellRange, parse_range, split_sheet_reference

FUNCTIONS = (
    "sum",
    "count",
    "average",
    "max",
    "min",
    "product",
    "count_numbers",
    "stdev",
    "stdevp",
    "var",
    "varp",
    "distinct_count",
)
# Tên trong file (ST_DataConsolidateFunction) khác tên chung
FILE_FUNCTIONS = {"countNums": "count_numbers", "stdDev": "stdev", "stdDevp": "stdevp"}
# XlConsolidationFunction
COM_FUNCTIONS = {
    -4157: "sum",
    -4112: "count",
    -4106: "average",
    -4136: "max",
    -4139: "min",
    -4149: "product",
    -4113: "count_numbers",
    -4155: "stdev",
    -4156: "stdevp",
    -4164: "var",
    -4165: "varp",
    11: "distinct_count",
}
_MEASURE = re.compile(
    r"(sum|count|average|max|min|product|stdev|stdevp|var|varp|distinct count) of (.+)", re.IGNORECASE
)
_DATE_PART = re.compile(r"(\w+) \((.+)\)")
_DATE_WORDS = {
    "seconds": "seconds",
    "minutes": "minutes",
    "hours": "hours",
    "days": "days",
    "months": "months",
    "quarters": "quarters",
    "years": "years",
    "giây": "seconds",
    "phút": "minutes",
    "giờ": "hours",
    "ngày": "days",
    "tháng": "months",
    "quý": "quarters",
    "năm": "years",
}


def olap_field(name: str) -> str:
    """Trường của Data Model "[Range].[Tên sản phẩm].[Tên sản phẩm]" → "Tên sản phẩm"."""
    parts = re.findall(r"\[((?:[^\]]|\]\])*)\]", name)
    return parts[-1].replace("]]", "]") if parts else name


def olap_measure(name: str) -> tuple[str, str]:
    """Số liệu của Data Model "[Measures].[Sum of Doanh thu]" → ("Doanh thu", "sum"); hàm rỗng: không rõ."""
    text = olap_field(name)
    match = _MEASURE.fullmatch(text)
    return (match[2], match[1].lower().replace(" ", "_")) if match else (text, "")


def field_key(name: str) -> str:
    """Để so tên trường: không phân biệt hoa thường, bỏ khoảng trắng thừa; trường nhóm ngày "Tháng (Ngày bán)"
    của Excel tiếng Việt bằng "Months (Ngày bán)"."""
    text = " ".join(name.split()).casefold()
    match = _DATE_PART.fullmatch(text)
    return f"{_DATE_WORDS[match[1]]} ({match[2]})" if match and match[1] in _DATE_WORDS else text


def date_family(name: str) -> str | None:
    """Trường ngày gốc của trường nhóm: "Months (Ngày bán)" → "ngày bán"."""
    match = _DATE_PART.fullmatch(field_key(name))
    return match[2] if match and match[1] in _DATE_WORDS.values() else None


def range_source(sheet: str, address: str) -> str:
    """ "Bài 02", "B8:D21" → "Bài 02!B8:D21"."""
    return f"{sheet}!{parse_range(address)}"


def r1c1_source(text: str) -> str | None:
    """Nguồn dữ liệu COM trả về "'Bài 02'!R8C2:R21C4" → "Bài 02!B8:D21"; None: không phải địa chỉ (là tên)."""
    match = re.fullmatch(r"(.+)!R(\d+)C(\d+)(?::R(\d+)C(\d+))?", text)
    if match is None:
        return None
    top, left = int(match[2]), int(match[3])
    area = CellRange(left, top, int(match[5] or left), int(match[4] or top))
    try:
        sheet, _ = split_sheet_reference(f"{match[1]}!A1")
    except AddressError:
        return None
    return f"{sheet}!{area}" if sheet else None
