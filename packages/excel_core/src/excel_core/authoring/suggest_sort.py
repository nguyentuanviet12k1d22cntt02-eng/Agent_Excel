"""Nhận ra sắp xếp khi so file đề với đáp án: các dòng của bảng chỉ đổi chỗ.

Dòng trống bị đẩy xuống cuối bảng, công thức và định dạng đi theo dòng.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from excel_core.address import AddressError, CellRange, cell_address, parse_area
from excel_core.checks import CheckContext, CheckStatus, run_check
from excel_core.diff import Change, ChangeKind
from excel_core.snapshot import SheetSnapshot, SnapshotMissingError, WorkbookSnapshot

type Json = dict[str, Any]

# Thay đổi theo ô có thể chỉ do dòng đổi chỗ, và thuộc tính ô tương ứng
_CELL_ATTRIBUTES = {
    ChangeKind.VALUE: "value",
    ChangeKind.FORMULA: "value",
    ChangeKind.NUMBER_FORMAT: "number_format",
    ChangeKind.FONT: "font",
    ChangeKind.FILL: "fill",
    ChangeKind.BORDER: "border",
    ChangeKind.ALIGNMENT: "alignment",
}


@dataclass(frozen=True)
class Sorting:
    check: Json
    data: CellRange  # các dòng dữ liệu, không gồm dòng tiêu đề
    sources: dict[int, tuple[int, ...]]  # dòng trong đáp án → các dòng cùng nội dung trong đề

    def explains(self, change: Change, starter: WorkbookSnapshot, solution: WorkbookSnapshot) -> bool:
        """Thay đổi chỉ do dòng đổi chỗ: thuộc tính của ô đi theo dòng cũ của nó."""
        name = _CELL_ATTRIBUTES.get(change.kind)
        area = _area(change)
        if name is None or area is None or not self.data.contains(area):
            return False
        before, after = starter.sheets[change.sheet], solution.sheets[change.sheet]
        return all(
            any(
                getattr(before.cell(cell_address(col, row)), name)
                == getattr(after.cell(cell_address(col, target)), name)
                for row in self.sources.get(target, ())
            )
            for target in range(area.min_row, area.max_row + 1)
            for col in range(area.min_col, area.max_col + 1)
        )


def _area(change: Change) -> CellRange | None:
    try:
        return parse_area(change.range or "")
    except AddressError:
        return None


def find_sorts(
    sheet: str, changes: list[Change], starter: WorkbookSnapshot, solution: WorkbookSnapshot
) -> list[Sorting]:
    """Cả vùng thay đổi là một bảng; không phải thì thử từng cụm dòng (mỗi bảng một lần sắp xếp)."""
    if sheet not in starter.sheets or sheet not in solution.sheets:
        return []
    areas = [area for change in changes if (area := _area(change)) is not None]
    if not areas:
        return []
    whole = _find(sheet, _box(areas), starter, solution)
    if whole is not None:
        return [whole]
    return [found for box in _clusters(areas) if (found := _find(sheet, box, starter, solution)) is not None]


def _box(areas: list[CellRange]) -> CellRange:
    box = areas[0]
    for area in areas[1:]:
        box = box.union(area)
    return box


def _clusters(areas: list[CellRange]) -> list[CellRange]:
    out: list[CellRange] = []
    for area in sorted(areas, key=lambda a: (a.min_row, a.min_col)):
        if out and area.min_row <= out[-1].max_row + 1:
            out[-1] = out[-1].union(area)
        else:
            out.append(area)
    return out


def _filled(sheet: SheetSnapshot, col: int, row: int) -> bool:
    return sheet.cell(cell_address(col, row)).value not in (None, "")


def _tables(box: CellRange, sheet: SheetSnapshot) -> Iterator[CellRange]:
    """Bảng (gồm dòng tiêu đề) có thể đã được sắp xếp: dòng tiêu đề là dòng toàn chữ ở trên vùng thay đổi,
    dòng dữ liệu đầu, cuối đứng yên sau khi sắp xếp vẫn thuộc bảng."""
    heads = []
    row = box.min_row - 1
    while row >= 1 and any(_filled(sheet, col, row) for col in range(box.min_col, box.max_col + 1)):
        values = [sheet.cell(cell_address(col, row)).value for col in range(box.min_col, box.max_col + 1)]
        if all(isinstance(value, str) and value.strip() for value in values):
            heads.append(row)
        row -= 1
    heads.reverse()  # bảng toàn chữ thì dòng nào cũng giống tiêu đề: dòng trên cùng mới là tiêu đề
    if box.min_row > 1 and box.min_row - 1 not in heads:
        heads.append(box.min_row - 1)
    for head in heads:
        left, right, last = box.min_col, box.max_col, box.max_row
        while left > 1 and _filled(sheet, left - 1, head):
            left -= 1
        while _filled(sheet, right + 1, head):
            right += 1
        while any(_filled(sheet, col, last + 1) for col in range(left, right + 1)):
            last += 1
        yield CellRange(left, head, right, last)
        yield CellRange(box.min_col, head, box.max_col, box.max_row)


def _rows(sheet: SheetSnapshot, table: CellRange) -> dict[int, str]:
    def text(value: Any) -> str:
        # Số tính bằng công thức lệch ở chữ số cuối giữa hai lần tính
        return (
            f"{value:.9g}" if isinstance(value, int | float) and not isinstance(value, bool) else repr(value)
        )

    return {
        row: "|".join(
            text(sheet.cell(cell_address(col, row)).value) for col in range(table.min_col, table.max_col + 1)
        )
        for row in range(table.min_row + 1, table.max_row + 1)
    }


def _find(name: str, box: CellRange, starter: WorkbookSnapshot, solution: WorkbookSnapshot) -> Sorting | None:
    before_sheet, after_sheet = starter.sheets[name], solution.sheets[name]
    for table in _tables(box, after_sheet):
        before, after = _rows(before_sheet, table), _rows(after_sheet, table)
        if before == after or sorted(before.values()) != sorted(after.values()):
            continue
        check = _key_check(name, table, starter, solution)
        if check is None:
            continue
        rows_of: dict[str, list[int]] = {}
        for row, content in before.items():
            rows_of.setdefault(content, []).append(row)
        sources = {row: tuple(rows_of[content]) for row, content in after.items()}
        return Sorting(
            check, CellRange(table.min_col, table.min_row + 1, table.max_col, table.max_row), sources
        )
    return None


def _key_check(
    name: str, table: CellRange, starter: WorkbookSnapshot, solution: WorkbookSnapshot
) -> Json | None:
    """Cột khóa và chiều sắp xếp sao cho `sorted_by` đạt trên đáp án, trượt trên đề."""
    for col in table.cols():
        header = solution.sheets[name].cell(cell_address(col, table.min_row)).value
        if not isinstance(header, str) or not header.strip():
            continue
        for order in ("asc", "desc"):
            check = {
                "type": "sorted_by",
                "sheet": name,
                "range": str(table),
                "key_column": header.strip()[:100],
                "order": order,
            }
            try:
                passed = run_check(check, CheckContext(solution, name, starter, solution)).passed
                status = run_check(check, CheckContext(starter, name, starter, solution)).status
            except SnapshotMissingError:
                return None
            if passed and status == CheckStatus.FAILED:
                return check
    return None
