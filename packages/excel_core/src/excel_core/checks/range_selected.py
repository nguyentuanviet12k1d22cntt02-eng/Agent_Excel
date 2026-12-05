"""Kiểm tra học viên đã chọn đúng vùng ô trong bước hiện tại trên Desktop."""

from excel_core.address import AddressError, parse_range
from excel_core.checks.base import CheckContext, CheckResult, CheckSpec, Read
from excel_core.snapshot.model import same_sheet

TYPE = "range_selected"
CODES = ("range_not_selected",)


def reads(check: CheckSpec, sheet: str) -> list[Read]:
    """Vùng chọn là tín hiệu trực tiếp, không suy ra từ nội dung file Excel."""
    return []


def matches(check: CheckSpec, sheet: str, address: str, default_sheet: str) -> bool:
    """Chỉ nhận đúng trang tính và toàn bộ vùng ô, không nhận vùng con hay vùng lớn hơn."""
    if not same_sheet(sheet, check.get("sheet") or default_sheet):
        return False
    try:
        return parse_range(address) == parse_range(check["range"])
    except AddressError:
        return False


def evaluate(check: CheckSpec, ctx: CheckContext) -> CheckResult:
    """Chấm bằng các vùng được giám sát ghi nhận trong bước hiện tại."""
    if ctx.selected_ranges is None:
        return CheckResult.not_evaluable("cần quan sát vùng chọn trong phiên Desktop")
    if any(matches(check, sheet, address, ctx.default_sheet) for sheet, address in ctx.selected_ranges):
        return CheckResult.ok()
    return CheckResult.fail("range_not_selected", detail="Chưa chọn đúng vùng ô của điều kiện.")
