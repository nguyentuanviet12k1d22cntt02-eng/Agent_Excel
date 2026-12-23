"""header_footer_empty — một vị trí ở đầu/cuối trang đã trống (ví dụ đã xóa số trang cũ)."""

from excel_core.checks.base import CheckContext, CheckResult, CheckSpec, Read, sheet_read
from excel_core.snapshot import PropertyGroup

TYPE = "header_footer_empty"
CODES = ("header_footer_not_empty",)


def reads(check: CheckSpec, sheet: str) -> list[Read]:
    return [sheet_read("current", sheet, PropertyGroup.PAGE_SETUP)]


def evaluate(check: CheckSpec, ctx: CheckContext) -> CheckResult:
    sheet = ctx.sheet(check)
    sheet.require_sheet_group(PropertyGroup.PAGE_SETUP)
    parts = sheet.page_setup.header_footer if sheet.page_setup else {}
    text = parts.get(check["position"], "").strip()
    return CheckResult.fail("header_footer_not_empty", detail=f"còn “{text}”") if text else CheckResult.ok()
