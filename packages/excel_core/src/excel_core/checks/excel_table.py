"""excel_table — dữ liệu đã là Excel Table (Ctrl+T): đúng vùng, tên, dòng tổng, kiểu bảng.

`range` là vùng dữ liệu kể cả dòng tiêu đề, không tính dòng tổng: bật dòng tổng thì Table dài hơn một dòng mà
vẫn đúng. `exists: false`: vùng đó (hoặc bảng tên đó) không còn là Table. Tên không phân biệt hoa thường.
"""

from excel_core.address import CellRange, parse_range
from excel_core.checks.base import CheckContext, CheckResult, CheckSpec, CheckSpecError, Read, sheet_read
from excel_core.snapshot import PropertyGroup, TableInfo

TYPE = "excel_table"
CODES = (
    "missing_table",
    "wrong_table_range",
    "wrong_table_name",
    "wrong_totals_row",
    "wrong_table_style",
    "table_still_exists",
)


def reads(check: CheckSpec, sheet: str) -> list[Read]:
    return [sheet_read("current", sheet, PropertyGroup.TABLES)]


def _areas(table: TableInfo) -> tuple[CellRange, ...]:
    """Các cách ghi vùng đều đúng: cả bảng, và bảng không tính dòng tổng."""
    area = parse_range(table.range)
    if not table.totals_row:
        return (area,)
    return (area, CellRange(area.min_col, area.min_row, area.max_col, area.max_row - 1))


def _same(left: str | None, right: str | None) -> bool:
    return (left or "").casefold() == (right or "").casefold()


def evaluate(check: CheckSpec, ctx: CheckContext) -> CheckResult:
    sheet = ctx.sheet(check)
    sheet.require_sheet_group(PropertyGroup.TABLES)
    name = check.get("name")
    try:
        area = parse_range(check["range"]) if "range" in check else None
    except ValueError as exc:
        raise CheckSpecError(str(exc)) from exc
    near = [t for t in sheet.tables if area is None or parse_range(t.range).intersects(area)]
    if check.get("exists") is False:
        left = [t for t in near if name is None or _same(t.name, name)]
        return CheckResult.fail("table_still_exists", detail=_describe(left[0])) if left else CheckResult.ok()
    if not near:
        return CheckResult.fail("missing_table")
    # Trang có nhiều bảng: xét bảng đúng vùng trước, rồi tới bảng đúng tên
    table = min(near, key=lambda t: (area is not None and area not in _areas(t), not _same(t.name, name)))
    if area is not None and area not in _areas(table):
        return CheckResult.fail("wrong_table_range", detail=_describe(table))
    if name is not None and not _same(table.name, name):
        return CheckResult.fail("wrong_table_name", detail=f"đang tên là {table.name}")
    totals = check.get("totals_row")
    if totals is not None and table.totals_row != totals:
        detail = "đang có dòng tổng" if table.totals_row else "chưa có dòng tổng"
        return CheckResult.fail("wrong_totals_row", detail=detail)
    if "style" in check and not _same(table.style, check["style"]):
        return CheckResult.fail("wrong_table_style", detail=f"đang là {table.style or 'không kiểu'}")
    return CheckResult.ok()


def _describe(table: TableInfo) -> str:
    return f"bảng {table.name} đang ở {table.range}"
