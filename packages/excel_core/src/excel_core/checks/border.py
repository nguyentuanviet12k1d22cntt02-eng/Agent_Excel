"""border — viền theo cạnh (outline, inside, top...) và kiểu nét.

Một đường viền giữa hai ô có thể được Excel lưu ở ô bên này hoặc ô bên kia (cạnh dưới của ô trên, hay cạnh
trên của ô dưới), nên đọc rộng ra 1 ô quanh vùng và chấp nhận cả hai phía.

Cạnh nằm giữa hai ô của cùng một vùng gộp (ở bài làm hoặc ở đáp án) không chấm: Excel không vẽ cạnh đó, bỏ nó
khi học viên gộp ô, trong khi file đáp án vẫn có thể còn lưu (THVP02 Bài 07, 14).
"""

from collections.abc import Iterator

from excel_core.address import MAX_COL, MAX_ROW, CellRange, cell_address, parse_range
from excel_core.checks.base import (
    CheckContext,
    CheckResult,
    CheckSpec,
    Failures,
    Read,
    cell_read,
    check_range,
)
from excel_core.snapshot import PropertyGroup, SheetSnapshot

TYPE = "border"
CODES = ("missing_border", "wrong_border_style", "unexpected_border")
# Kiểu trong kịch bản → các kiểu Excel tương ứng
STYLE_FAMILIES = {
    "thin": {"thin"},
    "medium": {"medium"},
    "thick": {"thick"},
    "double": {"double"},
    "dashed": {"dashed", "mediumDashed", "dashDot", "mediumDashDot", "dashDotDot", "mediumDashDotDot"},
    "dotted": {"dotted", "hair"},
}
_OPPOSITE = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}
_STEP = {"top": (0, -1), "bottom": (0, 1), "left": (-1, 0), "right": (1, 0)}

type Edge = tuple[int, int, str]  # (cột, dòng, cạnh của ô đó)


def _expanded(rng: CellRange) -> CellRange:
    return CellRange(
        max(1, rng.min_col - 1),
        max(1, rng.min_row - 1),
        min(MAX_COL, rng.max_col + 1),
        min(MAX_ROW, rng.max_row + 1),
    )


def reads(check: CheckSpec, sheet: str) -> list[Read]:
    area = _expanded(check_range(check))
    groups = (PropertyGroup.STYLE, PropertyGroup.STRUCTURE)  # cấu trúc: vùng gộp
    requests = [cell_read("current", sheet, area, *groups)]
    if check.get("match_solution"):
        requests.append(cell_read("solution", sheet, area, *groups))
    return requests


def _merge_owner(*sheets: SheetSnapshot) -> dict[tuple[int, int], tuple[int, str]]:
    """Ô thuộc vùng gộp → (sheet thứ mấy, vùng gộp): hai ô cùng chủ là cùng một vùng gộp."""
    owner = {}
    for index, sheet in enumerate(sheets):
        for merged in sheet.merged:
            rng = parse_range(merged)
            for row in rng.rows():
                for col in rng.cols():
                    owner.setdefault((col, row), (index, merged))
    return owner


def _inside_merge(edge: Edge, owner: dict[tuple[int, int], tuple[int, str]]) -> bool:
    col, row, side = edge
    dc, dr = _STEP[side]
    here = owner.get((col, row))
    return here is not None and here == owner.get((col + dc, row + dr))


def _edges(rng: CellRange, side: str) -> Iterator[Edge]:
    if side in ("outline", "top"):
        yield from ((c, rng.min_row, "top") for c in rng.cols())
    if side in ("outline", "bottom"):
        yield from ((c, rng.max_row, "bottom") for c in rng.cols())
    if side in ("outline", "left"):
        yield from ((rng.min_col, r, "left") for r in rng.rows())
    if side in ("outline", "right"):
        yield from ((rng.max_col, r, "right") for r in rng.rows())
    if side in ("inside", "inside_horizontal"):
        yield from ((c, r, "bottom") for r in range(rng.min_row, rng.max_row) for c in rng.cols())
    if side in ("inside", "inside_vertical"):
        yield from ((c, r, "right") for c in range(rng.min_col, rng.max_col) for r in rng.rows())


def _edge_style(sheet: SheetSnapshot, col: int, row: int, side: str) -> str | None:
    """Kiểu nét của một đường viền, xét cả ô kề bên."""
    own = sheet.cell(cell_address(col, row)).border
    if own is not None and getattr(own, side):
        return getattr(own, side)
    dc, dr = _STEP[side]
    if 1 <= col + dc <= MAX_COL and 1 <= row + dr <= MAX_ROW:
        neighbour = sheet.cell(cell_address(col + dc, row + dr)).border
        if neighbour is not None:
            return getattr(neighbour, _OPPOSITE[side])
    return None


def border_edges(sheet: SheetSnapshot, rng: CellRange, sides: list[str]) -> dict[Edge, str | None]:
    """Viền nhìn thấy trên từng cạnh, xét cả cách Excel lưu ở ô kề."""
    found = {}
    for side in sides:
        for edge in _edges(rng, side):
            style = _edge_style(sheet, *edge)
            found[edge] = None if style == "none" else style
    return found


def evaluate(check: CheckSpec, ctx: CheckContext) -> CheckResult:
    target = check_range(check)
    sheet = ctx.sheet(check)
    sheet.require(target, PropertyGroup.STYLE)
    style = check.get("style", "any")
    expected = None
    merged_in = [sheet]
    if check.get("match_solution"):
        solution = ctx.sheet(check, "solution")
        solution.require(target, PropertyGroup.STYLE)
        expected = border_edges(solution, target, check["sides"])
        merged_in.append(solution)
    owner = _merge_owner(*merged_in)
    failures = Failures(CODES)
    for edge, found in border_edges(sheet, target, check["sides"]).items():
        if _inside_merge(edge, owner):
            continue
        address = cell_address(edge[0], edge[1])
        if expected is not None:
            wanted = expected[edge]
            if found == wanted:
                continue
            if wanted is None:
                failures.add("unexpected_border", address)
            elif found is None:
                failures.add("missing_border", address)
            else:
                failures.add("wrong_border_style", address)
        elif found is None:
            failures.add("missing_border", address)
        elif style != "any" and found not in STYLE_FAMILIES.get(style, {style}):
            failures.add("wrong_border_style", address)
    return failures.result()
