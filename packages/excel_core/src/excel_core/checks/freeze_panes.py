"""freeze_panes — cố định khung (Freeze Panes) đúng đến dòng, cột yêu cầu."""

from excel_core.checks.base import CheckContext, CheckResult, CheckSpec, Read, sheet_read
from excel_core.snapshot import PropertyGroup

TYPE = "freeze_panes"
CODES = ("not_frozen", "wrong_frozen_rows", "wrong_frozen_cols")


def reads(check: CheckSpec, sheet: str) -> list[Read]:
    return [sheet_read("current", sheet, PropertyGroup.VIEW)]


def evaluate(check: CheckSpec, ctx: CheckContext) -> CheckResult:
    sheet = ctx.sheet(check)
    sheet.require_sheet_group(PropertyGroup.VIEW)
    frozen = sheet.frozen
    rows, cols = (frozen.rows, frozen.cols) if frozen else (0, 0)
    wanted_rows, wanted_cols = check.get("frozen_rows"), check.get("frozen_cols")
    if frozen is None and (wanted_rows or wanted_cols):
        return CheckResult.fail("not_frozen")
    if wanted_rows is not None and rows != wanted_rows:
        return CheckResult.fail("wrong_frozen_rows", detail=f"đang cố định {rows} dòng đầu")
    if wanted_cols is not None and cols != wanted_cols:
        return CheckResult.fail("wrong_frozen_cols", detail=f"đang cố định {cols} cột đầu")
    return CheckResult.ok()
