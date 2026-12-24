"""Nhận ra thao tác Tìm và thay thế (Ctrl+H) trên một cột khi so file đề với đáp án.

Học viên thay một chuỗi bằng chuỗi khác trong cả một cột tạo ra nhiều thay đổi VALUE rời rạc; gom lại
thành một `Replacement` để dựng một bước duy nhất (chỉ nhận khi chữ đích có trong đề để không lộ đáp án).
"""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from excel_core.address import AddressError, CellRange, cell_address, parse_area
from excel_core.authoring.table_header import header_row
from excel_core.diff import Change, ChangeKind
from excel_core.snapshot import CellSnapshot, SheetSnapshot, WorkbookSnapshot


@dataclass(frozen=True)
class Replacement:
    """Một lượt Tìm và thay thế trên một cột dữ liệu."""

    sheet: str
    area: str  # vùng dữ liệu của cột, ví dụ "E9:E17"
    old: str
    new: str
    match_case: bool  # chỉ khi không phân biệt hoa thường thì thay nhầm ô khác
    everywhere: bool  # Replace All ra đúng đáp án; False: đề chỉ thay một số ô, phải xem từng ô
    changes: tuple[Change, ...]

    def explains(self, change: Change) -> bool:
        """Thay đổi giá trị thuộc lượt tìm và thay thế này."""
        return change in self.changes


def find_replacements(
    sheet: str,
    changes: Sequence[Change],
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
) -> list[Replacement]:
    """Tìm các cột trên `sheet` có các thay đổi VALUE là kết quả của một lượt Tìm và thay thế."""
    if sheet not in starter.sheets or sheet not in solution.sheets:
        return []
    before_sheet, after_sheet = starter.sheets[sheet], solution.sheets[sheet]

    by_col: dict[int, list[tuple[Change, CellRange]]] = {}
    blocked_cols: set[int] = set()
    changed_cells: set[str] = set()
    formula_areas: list[CellRange] = []

    for change in changes:
        area = _parse_change_area(change)
        if area is None:
            continue
        if change.kind == ChangeKind.FORMULA:
            formula_areas.append(area)
            changed_cells.update(area.cells())
            continue
        if change.kind != ChangeKind.VALUE:
            continue
        changed_cells.update(area.cells())
        if area.width != 1:
            # Một vùng VALUE trải nhiều cột không gom riêng vào một cột được
            blocked_cols.update(area.cols())
            continue
        by_col.setdefault(area.min_col, []).append((change, area))

    found: list[Replacement] = []
    for col, col_changes in by_col.items():
        if col in blocked_cols:
            continue
        replacement = _column_replacement(
            sheet, col, col_changes, before_sheet, after_sheet, starter, changed_cells, formula_areas
        )
        if replacement is not None:
            found.append(replacement)
    return found


def _column_replacement(
    sheet: str,
    col: int,
    col_changes: list[tuple[Change, CellRange]],
    before_sheet: SheetSnapshot,
    after_sheet: SheetSnapshot,
    starter: WorkbookSnapshot,
    changed_cells: set[str],
    formula_areas: list[CellRange],
) -> Replacement | None:
    pairs: list[tuple[str, str, bool]] = []
    rows: list[int] = []
    for _, area in col_changes:
        for row in area.rows():
            address = cell_address(col, row)
            before_text = _text_value(before_sheet.cell(address))
            after_text = _text_value(after_sheet.cell(address))
            if before_text is None or after_text is None:
                return None
            diff = _diff_pair(before_text, after_text)
            if diff is None:
                return None
            pairs.append(diff)
            rows.append(row)

    if not pairs:
        return None
    # Quy tắc d: từ 2 ô đổi trở lên, hoặc 1 ô nhưng chỉ đổi một phần chữ
    if len(pairs) == 1 and not pairs[0][2]:
        return None

    # Quy tắc b: mọi ô đổi trong cột cho cùng cặp (old không phân biệt hoa/thường, new giống hệt)
    keys = {(old.casefold(), new) for old, new, _ in pairs}
    if len(keys) != 1:
        return None
    old_counts = Counter(old for old, _, _ in pairs)
    old = old_counts.most_common(1)[0][0]
    new = pairs[0][1]

    # Quy tắc c: chữ đích phải xuất hiện trong câu đề ở file đề để tên bước không làm lộ đáp án
    if not _asked_in_starter(new, sheet, changed_cells, starter):
        return None

    rows.sort()
    area = _column_area(before_sheet, col, rows)
    if any(area.intersects(formula_area) for formula_area in formula_areas):
        return None

    loose = _replaces_all(before_sheet, after_sheet, area, old, new, match_case=False)
    exact = _replaces_all(before_sheet, after_sheet, area, old, new, match_case=True)
    return Replacement(
        sheet=sheet,
        area=str(area),
        old=old,
        new=new,
        match_case=not loose and exact,
        everywhere=loose or exact,
        changes=tuple(change for change, _ in col_changes),
    )


def _parse_change_area(change: Change) -> CellRange | None:
    try:
        return parse_area(change.range or "")
    except AddressError:
        return None


def _text_value(cell: CellSnapshot) -> str | None:
    if cell.is_formula or cell.value_kind != "text" or not isinstance(cell.value, str) or not cell.value:
        return None
    return cell.value


def _is_word_char(char: str) -> bool:
    return char.isalnum() or char == "_"


def _diff_pair(before: str, after: str) -> tuple[str, str, bool] | None:
    """Suy ra `(old, new, is_partial)` bằng cách bỏ đầu/đuôi giống nhau rồi nới ra ranh giới từ."""
    if before == after:
        return None
    limit = min(len(before), len(after))
    prefix = 0
    while prefix < limit and before[prefix] == after[prefix]:
        prefix += 1
    suffix = 0
    max_suffix = limit - prefix
    while suffix < max_suffix and before[len(before) - 1 - suffix] == after[len(after) - 1 - suffix]:
        suffix += 1

    b_end = len(before) - suffix
    a_end = len(after) - suffix

    if (
        prefix > 0
        and _is_word_char(before[prefix - 1])
        and (
            (prefix < b_end and _is_word_char(before[prefix]))
            or (prefix < a_end and _is_word_char(after[prefix]))
        )
    ):
        while prefix > 0 and _is_word_char(before[prefix - 1]):
            prefix -= 1

    if (
        suffix > 0
        and _is_word_char(before[b_end])
        and (
            (b_end > prefix and _is_word_char(before[b_end - 1]))
            or (a_end > prefix and _is_word_char(after[a_end - 1]))
        )
    ):
        while suffix > 0 and _is_word_char(before[len(before) - suffix]):
            suffix -= 1
        b_end = len(before) - suffix
        a_end = len(after) - suffix

    old, new = before[prefix:b_end], after[prefix:a_end]
    if not old.strip() or not new.strip():
        return None
    is_partial = bool(before[:prefix].strip() or before[b_end:].strip())
    return old, new, is_partial


def _normalize(text: str) -> str:
    return " ".join(text.split()).casefold()


def _replaces_all(
    before: SheetSnapshot, after: SheetSnapshot, area: CellRange, old: str, new: str, *, match_case: bool
) -> bool:
    """Bấm Replace All trên cả vùng có ra đúng đáp án không."""
    pattern = re.compile(re.escape(old), 0 if match_case else re.IGNORECASE)
    return all(
        pattern.sub(lambda _: new, str(before.cell(address).value)) == str(after.cell(address).value)
        for address in area.cells()
        if isinstance(before.cell(address).value, str)
    )


def _asked_in_starter(
    new: str, target_sheet: str, changed_cells: set[str], starter: WorkbookSnapshot
) -> bool:
    """`new` nằm trọn từ trong một câu của file đề. Ô chỉ có đúng chữ đó là dữ liệu ("Khá" ở dòng khác của
    cột Xếp loại), không phải lời đề."""
    needle = _normalize(new)
    if not needle:
        return False
    sentence = re.compile(rf"(?<!\w){re.escape(needle)}(?!\w)")
    return any(
        not cell.is_formula
        and isinstance(cell.value, str)
        and (text := _normalize(cell.value)) != needle
        and sentence.search(text) is not None
        for name, sheet in starter.sheets.items()
        for address, cell in sheet.cells.items()
        if not (name == target_sheet and address in changed_cells)
    )


def _filled(sheet: SheetSnapshot, col: int, row: int) -> bool:
    cell = sheet.cell(cell_address(col, row))
    return not cell.is_empty and cell.value != ""


def _column_area(sheet: SheetSnapshot, col: int, changed_rows: list[int]) -> CellRange:
    """Từ ô đổi đầu đi lên (dừng trước dòng tiêu đề và ô trống) và đi xuống hết dữ liệu của cột."""
    first_row, last_row = changed_rows[0], changed_rows[-1]
    head = header_row(sheet, CellRange(col, first_row, col, last_row))
    top = first_row
    while top - 1 > head and _filled(sheet, col, top - 1):
        top -= 1
    bottom = last_row
    while _filled(sheet, col, bottom + 1):
        bottom += 1
    return CellRange(col, top, col, bottom)
