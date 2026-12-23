"""number_format — định dạng số so theo ý nghĩa (loại, số chữ số thập phân, dấu nghìn, mẫu ngày).

Không so chuỗi mã: Comma Style mỗi máy một mã, máy vi-VN và en-US khác nhau (T1.2).
`match_solution`: so thêm ký hiệu tiền, chữ đơn vị và màu với đáp án, theo cái người học nhìn thấy (T4.4).
"""

from excel_core.checks.base import (
    CheckContext,
    CheckResult,
    CheckSpec,
    Failures,
    Read,
    cell_read,
    check_range,
)
from excel_core.snapshot import (
    NumberFormatInfo,
    PropertyGroup,
    display_text,
    normalize_date_pattern,
    parse_number_format,
)

TYPE = "number_format"
# Thứ tự kiểm cũng là thứ tự ưu tiên mã lỗi: sai loại (ví dụ còn General) báo trước
CODES = (
    "wrong_category",
    "missing_separator",
    "unexpected_separator",
    "wrong_decimals",
    "wrong_date_pattern",
    "wrong_unit",
    "wrong_format_color",
)
GENERAL = parse_number_format(None)  # ô chưa từng định dạng


def reads(check: CheckSpec, sheet: str) -> list[Read]:
    sides = ("current", "solution") if check.get("match_solution") else ("current",)
    return [cell_read(side, sheet, check["range"], PropertyGroup.NUMBER_FORMAT) for side in sides]


def _cell_code(info: NumberFormatInfo, check: CheckSpec) -> str | None:
    categories = check.get("categories")
    if categories and info.category not in categories:
        return "wrong_category"
    separator = check.get("thousands_separator")
    if separator is True and not info.thousands_separator:
        return "missing_separator"
    if separator is False and info.thousands_separator:
        return "unexpected_separator"
    if "decimals" in check and info.decimals != check["decimals"]:
        return "wrong_decimals"
    pattern = check.get("date_pattern")
    if pattern and info.date_pattern != normalize_date_pattern(pattern):
        return "wrong_date_pattern"
    return None


def _display_code(info: NumberFormatInfo, wanted: NumberFormatInfo) -> str | None:
    found, expected = display_text(info.code), display_text(wanted.code)
    if found.texts != expected.texts:
        return "wrong_unit"
    if any(expected.colors) and found.colors != expected.colors:
        return "wrong_format_color"  # đáp án không có màu thì không bắt lỗi màu
    return None


def evaluate(check: CheckSpec, ctx: CheckContext) -> CheckResult:
    target = check_range(check)
    sheet = ctx.sheet(check)
    sheet.require(target, PropertyGroup.NUMBER_FORMAT)
    solution = ctx.sheet(check, "solution") if check.get("match_solution") else None
    if solution is not None:
        solution.require(target, PropertyGroup.NUMBER_FORMAT)
    failures = Failures(CODES)
    for address, cell in sheet.iter_cells(target):
        info = cell.number_format or GENERAL
        code = _cell_code(info, check)
        # "#,##0" thay cho "#,##0 VNĐ": khác loại chỉ vì thiếu đơn vị, báo thiếu đơn vị cho dễ hiểu
        numeric = code == "wrong_category" and {info.category, *check["categories"]} <= {"number", "currency"}
        if solution is not None and (code is None or numeric):
            code = _display_code(info, solution.cell(address).number_format or GENERAL) or code
        if code:
            failures.add(code, address)
    return failures.result()
