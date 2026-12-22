"""font — phông chữ: chỉ kiểm thuộc tính được ghi trong kịch bản (đậm, nghiêng, gạch chân, cỡ, tên, màu)."""

from excel_core.address import parse_range
from excel_core.checks.base import (
    CheckContext,
    CheckResult,
    CheckSpec,
    Failures,
    Read,
    cell_read,
    check_range,
)
from excel_core.checks.colors import colors_close
from excel_core.snapshot import FontInfo, PropertyGroup, SheetSnapshot

TYPE = "font"
CODES = ("wrong_font",)
SIZE_TOLERANCE = 0.01


def reads(check: CheckSpec, sheet: str) -> list[Read]:
    # Cấu trúc: vùng gộp
    return [cell_read("current", sheet, check["range"], PropertyGroup.STYLE, PropertyGroup.STRUCTURE)]


def _matches(font: FontInfo | None, check: CheckSpec) -> bool:
    if font is None:
        return False
    for attr in ("bold", "italic", "underline"):
        if attr in check and getattr(font, attr) != check[attr]:
            return False
    if "size" in check and abs(font.size - float(check["size"])) > SIZE_TOLERANCE:
        return False
    if "name" in check and font.name.casefold() != str(check["name"]).casefold():
        return False
    return not ("color" in check and not colors_close(font.color, check["color"]))


def _covered(sheet: SheetSnapshot) -> set[str]:
    """Ô bị che trong vùng gộp (mọi ô trừ ô góc trên trái): Excel không hiện chữ ở đó."""
    return {address for merged in sheet.merged for address in list(parse_range(merged).cells())[1:]}


def evaluate(check: CheckSpec, ctx: CheckContext) -> CheckResult:
    target = check_range(check)
    sheet = ctx.sheet(check)
    sheet.require(target, PropertyGroup.STYLE)
    covered = _covered(sheet)
    if all(address in covered for address in target.cells()):
        covered = set()  # vùng chỉ gồm ô bị che: vẫn chấm theo định dạng ghi ở chính các ô đó
    failures = Failures(CODES)
    for address, cell in sheet.iter_cells(target):
        if address not in covered and not _matches(cell.font, check):
            failures.add("wrong_font", address)
    return failures.result()
