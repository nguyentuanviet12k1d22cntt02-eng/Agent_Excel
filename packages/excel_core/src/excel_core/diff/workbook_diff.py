"""So sánh file đề với file kết quả mẫu (T4.3).

Kết quả là danh sách thay đổi có cấu trúc, các ô cùng loại thay đổi được gom thành vùng chữ nhật. Dùng cho:
tác tử sinh kịch bản (T5.5, "xương sống" của kịch bản, kiến trúc A2) và độ phủ diff khi tự kiểm (T4.5).
"""

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.workbook.workbook import Workbook

from excel_core.address import (
    AddressError,
    CellRange,
    cell_address,
    column_index,
    column_letter,
    group_into_ranges,
    parse_range,
    split_sheet_reference,
)
from excel_core.checks.values import values_equal
from excel_core.diff.alignment import IDENTITY, AxisMap, align_sheets
from excel_core.diff.describe import (
    describe_alignment,
    describe_border,
    describe_font,
    describe_number_format,
    describe_value,
    object_changes,
)
from excel_core.formula import FormulaError, parse_formula
from excel_core.names import name_target
from excel_core.readers import content_range, read_workbook
from excel_core.snapshot import (
    CELL_GROUPS,
    EMPTY_CELL,
    SHEET_GROUPS,
    CellSnapshot,
    PivotInfo,
    PropertyGroup,
    RangeRequest,
    ReadRequest,
    SheetRequest,
    SheetSnapshot,
    TableInfo,
    WorkbookSnapshot,
    find_sheet,
)

SIZE_TOLERANCE = 0.5  # pt / ký tự: dưới ngưỡng này coi như không đổi kích thước


class ChangeKind(StrEnum):
    VALUE = "value"
    FORMULA = "formula"
    NUMBER_FORMAT = "number_format"
    FONT = "font"
    FILL = "fill"
    BORDER = "border"
    ALIGNMENT = "alignment"
    MERGED = "merged"
    ROW_HIDDEN = "row_hidden"
    COL_HIDDEN = "col_hidden"
    ROW_HEIGHT = "row_height"
    COL_WIDTH = "col_width"
    AUTOFILTER = "autofilter"
    PAGE_SETUP = "page_setup"
    CHART = "chart"
    FREEZE_PANES = "freeze_panes"
    DEFINED_NAME = (
        "defined_name"  # tên vùng: before/after là "tên = Trang!vùng", rỗng khi chưa có hoặc đã xóa
    )
    TABLE = "excel_table"  # vùng là bảng trong đáp án (bảng bị bỏ: trong đề, tính theo vị trí ở đáp án)
    PIVOT = "pivot_table"  # vùng là PivotTable trong đáp án (bảng bị bỏ: trong đề)
    SHEET_ADDED = "sheet_added"
    SHEET_REMOVED = "sheet_removed"
    # Chèn/xóa cột, dòng: vùng là dải cột "D:E" / dòng "5:7"; xóa tính theo file đề, chèn theo file đáp án.
    # Các thay đổi khác của trang tính đó tính theo vị trí trong file đáp án.
    COL_INSERTED = "col_inserted"
    COL_DELETED = "col_deleted"
    ROW_INSERTED = "row_inserted"
    ROW_DELETED = "row_deleted"


@dataclass(frozen=True)
class Change:
    """Một thay đổi từ file đề sang file đáp án."""

    sheet: str
    kind: ChangeKind
    range: str | None  # vùng ô, dải dòng "5:7", dải cột "C:D"; None nếu thay đổi theo sheet
    before: str
    after: str

    def __str__(self) -> str:
        where = f" {self.range}" if self.range else ""
        return f"[{self.sheet}]{where} {self.kind.value}: {self.before} → {self.after}"


@dataclass(frozen=True)
class WorkbookDiff:
    changes: tuple[Change, ...]

    def __iter__(self) -> Iterator[Change]:
        return iter(self.changes)

    def __len__(self) -> int:
        return len(self.changes)

    def of_kind(self, *kinds: ChangeKind) -> tuple[Change, ...]:
        return tuple(c for c in self.changes if c.kind in kinds)

    def cell_changes(self) -> tuple[Change, ...]:
        """Thay đổi trên vùng ô (có địa chỉ A1), dùng để tính độ phủ của kịch bản."""
        return tuple(c for c in self.changes if c.kind in CELL_KINDS and c.range)

    def to_text(self) -> str:
        """Dạng chữ gọn, mỗi thay đổi một dòng (đưa vào prompt cho LLM)."""
        return "\n".join(str(c) for c in self.changes)


LAYOUT_KINDS = frozenset(
    {ChangeKind.COL_INSERTED, ChangeKind.COL_DELETED, ChangeKind.ROW_INSERTED, ChangeKind.ROW_DELETED}
)

CELL_KINDS = frozenset(
    {
        ChangeKind.VALUE,
        ChangeKind.FORMULA,
        ChangeKind.NUMBER_FORMAT,
        ChangeKind.FONT,
        ChangeKind.FILL,
        ChangeKind.BORDER,
        ChangeKind.ALIGNMENT,
        ChangeKind.MERGED,
    }
)


def _value_change(before: CellSnapshot, after: CellSnapshot) -> tuple[str, str, str] | None:
    """(chữ trước, chữ sau, khóa gom nhóm) cho thay đổi giá trị/công thức; None nếu không đổi."""
    if before.formula or after.formula:
        same_r1c1 = before.formula_r1c1 is not None and before.formula_r1c1 == after.formula_r1c1
        if before.formula == after.formula or same_r1c1:
            # Cùng công thức (cùng R1C1: công thức chỉ dời theo cột/dòng bị chèn, xóa): giá trị khác là hệ quả
            return None
        old = before.formula or describe_value(before)
        new = f"{after.formula} (R1C1 {after.formula_r1c1})" if after.formula else describe_value(after)
        key = f"formula|{after.formula_r1c1 or after.formula}|{before.formula is None}"
        return old, new, key
    if before.value == after.value and before.value_kind == after.value_kind:
        return None
    if {before.value_kind, after.value_kind} == {"number", "date"} and values_equal(
        after.value, before.value
    ):
        # Cùng số seri, chỉ đổi định dạng số (Short Date…): đã có thay đổi định dạng số, giá trị không đổi
        return None
    return describe_value(before), describe_value(after), f"value|{before.value_kind}|{after.value_kind}"


def _cell_field_changes(
    before: CellSnapshot, after: CellSnapshot
) -> Iterator[tuple[ChangeKind, str, str, str]]:
    """Mọi thay đổi của một ô: (loại, chữ trước, chữ sau, khóa gom nhóm). Trường chưa đọc thì bỏ qua."""
    value = _value_change(before, after)
    if value:
        kind = ChangeKind.FORMULA if value[2].startswith("formula") else ChangeKind.VALUE
        yield kind, value[0], value[1], value[2]
    pairs: list[tuple[ChangeKind, Any, Any, Callable[[Any], str]]] = [
        (ChangeKind.NUMBER_FORMAT, before.number_format, after.number_format, describe_number_format),
        (ChangeKind.FONT, before.font, after.font, describe_font),
        (ChangeKind.FILL, before.fill, after.fill, lambda f: f.color or "không tô"),
        (ChangeKind.BORDER, before.border, after.border, describe_border),
        (ChangeKind.ALIGNMENT, before.alignment, after.alignment, describe_alignment),
    ]
    for kind, old, new, describe in pairs:
        if old is None or new is None or old == new:
            continue
        yield kind, describe(old), describe(new), f"{kind}|{old!r}|{new!r}"


def _is_auto_format(
    before: SheetSnapshot,
    after: SheetSnapshot,
    layout: SheetLayout,
    address: str,
    seen: frozenset[str] = frozenset(),
) -> bool:
    """Định dạng số Excel tự áp khi gõ công thức vào ô General: lấy theo ô được tham chiếu đầu tiên.

    Không phải thao tác của người làm đáp án nên không tính là thay đổi (T2.6: b22 thừa bước "định dạng").
    Chỉ tính là tự áp khi ô tham chiếu đã có định dạng đó từ file đề, hoặc cũng được tự áp như vậy. Ô tham
    chiếu do người làm đáp án định dạng thì cả hai cột đều là việc của đề ("định dạng các cột tiền").
    """
    cell = after.cell(address)
    source = _starter_cell_at(before, layout, address)
    if cell.formula is None or source.formula is not None or cell.number_format is None:
        return False
    if source.number_format is not None and source.number_format.category != "general":
        return False
    try:
        references = parse_formula(cell.formula).references
    except FormulaError:
        return False
    if not references:
        return False
    sheet, first = split_sheet_reference(references[0])
    if sheet not in (None, after.name):
        return False
    try:
        referenced = parse_range(first).top_left
    except AddressError:
        return False
    code = cell.number_format.code
    target_format = after.cell(referenced).number_format
    if target_format is None or target_format.code != code or referenced in seen:
        return False
    starter_format = _starter_cell_at(before, layout, referenced).number_format
    if starter_format is not None and starter_format.code == code:
        return True
    return _is_auto_format(before, after, layout, referenced, seen | {address})


def _starter_cell_at(before: SheetSnapshot, layout: SheetLayout, address: str) -> CellSnapshot:
    cell = parse_range(address)
    return layout.starter_cell(before, cell.min_col, cell.min_row)


def _compared_addresses(before: SheetSnapshot, after: SheetSnapshot) -> set[tuple[int, int]]:
    cells: set[tuple[int, int]] = set()
    for read in (*before.read_ranges, *after.read_ranges):
        rng = parse_range(read.range)
        cells.update((col, row) for row in rng.rows() for col in rng.cols())
    return cells


@dataclass(frozen=True)
class SheetLayout:
    """Khớp cột, dòng của một trang tính (IDENTITY: bố cục không đổi, so theo địa chỉ)."""

    cols: AxisMap = IDENTITY
    rows: AxisMap = IDENTITY

    def starter_cell(self, before: SheetSnapshot, col: int, row: int) -> CellSnapshot:
        """Ô của file đề ứng với ô (col, row) của đáp án; cột/dòng chèn mới thì là ô trống."""
        source_col, source_row = self.cols.starter(col), self.rows.starter(row)
        if source_col is None or source_row is None:
            return EMPTY_CELL
        return before.cell(cell_address(source_col, source_row))


def sheet_layout(before: SheetSnapshot, after: SheetSnapshot) -> SheetLayout:
    """Khớp cột, dòng của file đề với file đáp án trên vùng đã đọc ở cả hai bên (xem alignment.py)."""
    cells = _compared_addresses(before, after)
    if not cells:
        return SheetLayout()
    cols = range(min(c for c, _ in cells), max(c for c, _ in cells) + 1)
    rows = range(min(r for _, r in cells), max(r for _, r in cells) + 1)
    col_map, row_map = align_sheets(before, after, cols, rows)
    return SheetLayout(col_map, row_map)


def _cell_diff(
    name: str, before: SheetSnapshot, after: SheetSnapshot, layout: SheetLayout
) -> list[tuple[CellRange, Change]]:
    # Khóa gom nhóm → mô tả của từng ô; vùng gom được thì lấy mô tả của ô góc trên trái
    buckets: dict[tuple[ChangeKind, str], dict[tuple[int, int], tuple[str, str]]] = {}
    hidden = _merged_followers(after)
    inner = _merged_inner_sides(after)
    outline = _table_outline(_created_tables(before, after, layout))
    for col, row in _compared_addresses(before, after):
        address = cell_address(col, row)
        source = layout.starter_cell(before, col, row)
        target = after.cell(address)
        if (col, row) in inner:  # cạnh bên trong vùng gộp: Excel không vẽ, không so
            source, target = _without_sides(source, inner[col, row]), _without_sides(target, inner[col, row])
        if (col, row) in outline and target.border is not None:
            lost = {side for side in outline[col, row] if getattr(target.border, side) is None}
            source = _without_sides(source, frozenset(lost))
        for kind, old, new, key in _cell_field_changes(source, target):
            if kind == ChangeKind.NUMBER_FORMAT and _is_auto_format(before, after, layout, address):
                continue
            if (col, row) in hidden and kind != ChangeKind.BORDER:
                continue
            if kind == ChangeKind.FONT and source.value_kind == target.value_kind == "empty":
                # Phông của ô trống không hiện gì; ô không được lưu thì openpyxl đọc phông mặc định thay vì
                # phông của định dạng cả dòng/cột mà Excel dùng (THVP02 Bài 14): không thành điều kiện
                continue
            buckets.setdefault((kind, key), {})[(col, row)] = (old, new)
    found = []
    for (kind, _), described in buckets.items():
        for rng in group_into_ranges(described):
            old, new = described[(rng.min_col, rng.min_row)]
            found.append((rng, Change(name, kind, str(rng), old, new)))
    order = list(ChangeKind)
    return sorted(found, key=lambda item: (item[0].min_row, item[0].min_col, order.index(item[1].kind)))


def _merged_followers(sheet: SheetSnapshot) -> set[tuple[int, int]]:
    """Ô bị gộp (không phải ô đầu vùng gộp) của đáp án: Excel hiện giá trị, định dạng của ô đầu, nên giá trị,
    phông, nền, căn lề, định dạng số lưu ở các ô này không phải thứ học viên thấy hay làm được (THVP02 Bài 07:
    ô gộp còn phông mặc định). Viền vẫn tính: viền các ô này là khung ngoài của vùng gộp."""
    followers = set()
    for merged in sheet.merged:
        rng = parse_range(merged)
        followers |= {(col, row) for row in rng.rows() for col in rng.cols()} - {(rng.min_col, rng.min_row)}
    return followers


def _merged_inner_sides(sheet: SheetSnapshot) -> dict[tuple[int, int], frozenset[str]]:
    """Ô trong vùng gộp → các cạnh nằm bên trong vùng gộp (không phải khung ngoài)."""
    sides: dict[tuple[int, int], frozenset[str]] = {}
    for merged in sheet.merged:
        rng = parse_range(merged)
        for row in rng.rows():
            for col in rng.cols():
                inside = {
                    side
                    for side, edge in (
                        ("top", row > rng.min_row),
                        ("bottom", row < rng.max_row),
                        ("left", col > rng.min_col),
                        ("right", col < rng.max_col),
                    )
                    if edge
                }
                if inside:
                    sides[col, row] = frozenset(inside)
    return sides


def _table_outline(tables: list[CellRange]) -> dict[tuple[int, int], frozenset[str]]:
    """Ô ở mép Table vừa tạo → các cạnh thuộc khung ngoài. Tạo Table thì Excel tự bỏ viền khung ngoài, mất
    cạnh đó không phải việc của học viên."""
    sides: dict[tuple[int, int], frozenset[str]] = {}
    for area in tables:
        for row in area.rows():
            for col in area.cols():
                edges = (
                    ("top", row == area.min_row),
                    ("bottom", row == area.max_row),
                    ("left", col == area.min_col),
                    ("right", col == area.max_col),
                )
                if outer := frozenset(side for side, edge in edges if edge):
                    sides[col, row] = outer
    return sides


def _without_sides(cell: CellSnapshot, sides: frozenset[str]) -> CellSnapshot:
    if cell.border is None:
        return cell
    return replace(cell, border=replace(cell.border, **dict.fromkeys(sides)))


def _line_ranges(items: set[int]) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for item in sorted(items):
        if spans and spans[-1][1] == item - 1:
            spans[-1] = (spans[-1][0], item)
        else:
            spans.append((item, item))
    return spans


def _col_span(first: int, last: int) -> str:
    return f"{column_letter(first)}:{column_letter(last)}"


def _moved_merges(before: SheetSnapshot, layout: SheetLayout) -> set[str]:
    """Ô gộp của file đề, đổi sang vị trí trong đáp án; ô gộp nằm trên cột/dòng bị xóa thì bỏ."""
    moved = set()
    for merged in before.merged:
        rng = parse_range(merged)
        c1, c2 = layout.cols.solution(rng.min_col), layout.cols.solution(rng.max_col)
        r1, r2 = layout.rows.solution(rng.min_row), layout.rows.solution(rng.max_row)
        if None not in (c1, c2, r1, r2):
            moved.add(str(CellRange(c1, r1, c2, r2)))  # type: ignore[arg-type]
    return moved


def _moved_lines[K](items: Mapping[K, float] | frozenset[K], axis: AxisMap, is_col: bool) -> dict[K, float]:
    """Thuộc tính theo cột/dòng của file đề (độ rộng, ẩn), đổi sang vị trí trong đáp án."""
    moved: dict[K, float] = {}
    values = items if isinstance(items, Mapping) else dict.fromkeys(items, 1.0)
    for key, value in values.items():
        index = column_index(str(key)) if is_col else int(key)  # type: ignore[call-overload]
        target = axis.solution(index)
        if target is not None:
            moved[column_letter(target) if is_col else target] = value  # type: ignore[index]
    return moved


def _layout_changes(name: str, layout: SheetLayout) -> list[Change]:
    changes = []
    for kind, indices, label, is_col in (
        (ChangeKind.COL_DELETED, layout.cols.deleted, "xóa cột", True),
        (ChangeKind.COL_INSERTED, layout.cols.inserted, "chèn cột", True),
        (ChangeKind.ROW_DELETED, layout.rows.deleted, "xóa dòng", False),
        (ChangeKind.ROW_INSERTED, layout.rows.inserted, "chèn dòng", False),
    ):
        for first, last in _line_ranges(set(indices)):
            span = _col_span(first, last) if is_col else f"{first}:{last}"
            changes.append(Change(name, kind, span, "", label))
    return changes


def _structure_diff(
    name: str, before: SheetSnapshot, after: SheetSnapshot, layout: SheetLayout
) -> list[Change]:
    changes = _layout_changes(name, layout)
    before_merged = _moved_merges(before, layout)
    for merged in sorted(set(after.merged) - before_merged):
        changes.append(Change(name, ChangeKind.MERGED, merged, "không gộp", "gộp ô"))
    for merged in sorted(before_merged - set(after.merged)):
        changes.append(Change(name, ChangeKind.MERGED, merged, "gộp ô", "bỏ gộp"))
    hidden_rows = set(_moved_lines(before.hidden_rows, layout.rows, is_col=False))
    for shown, label in ((after.hidden_rows - hidden_rows, "ẩn"), (hidden_rows - after.hidden_rows, "hiện")):
        for first, last in _line_ranges(set(shown)):
            changes.append(Change(name, ChangeKind.ROW_HIDDEN, f"{first}:{last}", "", label))
    hidden_cols = set(_moved_lines(before.hidden_cols, layout.cols, is_col=True))
    cols_hidden = {column_index(c) for c in after.hidden_cols - hidden_cols}
    cols_shown = {column_index(c) for c in hidden_cols - after.hidden_cols}
    for cols, label in ((cols_hidden, "ẩn"), (cols_shown, "hiện")):
        for first, last in _line_ranges(cols):
            changes.append(Change(name, ChangeKind.COL_HIDDEN, _col_span(first, last), "", label))
    row_heights = _moved_lines(before.row_heights, layout.rows, is_col=False)
    col_widths = _moved_lines(before.col_widths, layout.cols, is_col=True)
    changes += _size_diff(name, ChangeKind.ROW_HEIGHT, row_heights, after.row_heights, after.hidden_rows)
    changes += _size_diff(name, ChangeKind.COL_WIDTH, col_widths, after.col_widths, after.hidden_cols)
    return changes


def _size_diff(
    name: str,
    kind: ChangeKind,
    before: Mapping[Any, float],
    after: Mapping[Any, float],
    hidden: frozenset[Any],
) -> list[Change]:
    changes = []
    for key in sorted(set(before) & set(after), key=lambda k: (len(str(k)), str(k))):
        if key in hidden or abs(before[key] - after[key]) < SIZE_TOLERANCE:
            continue
        span = f"{key}:{key}"
        changes.append(Change(name, kind, span, f"{before[key]:g}", f"{after[key]:g}"))
    return changes


def _frozen_text(sheet: SheetSnapshot) -> str | None:
    frozen = sheet.frozen
    if frozen is None:
        return None
    parts = [f"{frozen.rows} dòng đầu"] if frozen.rows else []
    return ", ".join(parts + ([f"{frozen.cols} cột đầu"] if frozen.cols else []))


def table_text(table: TableInfo) -> str:
    parts = [table.name, *(["có dòng tổng"] if table.totals_row else []), table.style or "không kiểu"]
    return ", ".join(parts)


def _table_pairs(
    before: SheetSnapshot, after: SheetSnapshot, layout: SheetLayout
) -> tuple[list[tuple[TableInfo | None, TableInfo]], list[TableInfo]]:
    """(Table của đề hoặc None, Table của đáp án) ghép theo tên, không thì theo vùng; và Table đã bị bỏ."""
    if PropertyGroup.TABLES not in before.sheet_groups or PropertyGroup.TABLES not in after.sheet_groups:
        return [], []
    old = [replace(table, range=_moved_table(table.range, layout)) for table in before.tables]
    pairs: list[tuple[TableInfo | None, TableInfo]] = []
    for table in after.tables:
        area = parse_range(table.range)
        match = next((t for t in old if t.name.casefold() == table.name.casefold()), None) or next(
            (t for t in old if parse_range(t.range).intersects(area)), None
        )
        if match is not None:
            old.remove(match)
        pairs.append((match, table))
    return pairs, old


def _created_tables(before: SheetSnapshot, after: SheetSnapshot, layout: SheetLayout) -> list[CellRange]:
    return [parse_range(table.range) for old, table in _table_pairs(before, after, layout)[0] if old is None]


def _table_diff(name: str, before: SheetSnapshot, after: SheetSnapshot, layout: SheetLayout) -> list[Change]:
    pairs, removed = _table_pairs(before, after, layout)
    gone = [Change(name, ChangeKind.TABLE, table.range, table_text(table), "") for table in removed]
    return gone + [
        Change(name, ChangeKind.TABLE, new.range, table_text(old) if old else "", table_text(new))
        for old, new in pairs
        if old != new
    ]


def pivot_text(pivot: PivotInfo) -> str:
    def group(label: str, names: Iterable[str]) -> list[str]:
        text = ", ".join(names)
        return [f"{label}: {text}"] if text else []

    values = (f"{v.label} ({v.function or 'không rõ hàm'} của {v.field})" for v in pivot.values)
    totals = [name for on, name in ((pivot.total_row, "dòng"), (pivot.total_col, "cột")) if on]
    parts = [
        pivot.name,
        *group("nguồn", [pivot.source] if pivot.source else []),
        *group("hàng", pivot.rows),
        *group("cột", pivot.columns),
        *group("lọc", pivot.filters),
        *group("số liệu", values),
        *group("trình bày", [pivot.layout] if pivot.layout else []),
        *group("tổng nhóm", [pivot.subtotals] if pivot.subtotals else []),
        *group("tổng chung", totals),
        pivot.style or "không kiểu",
        *(["kẻ sọc dòng"] if pivot.banded_rows else []),
    ]
    return "; ".join(parts)


def pivot_pairs(
    before: SheetSnapshot, after: SheetSnapshot
) -> tuple[list[tuple[PivotInfo | None, PivotInfo]], list[PivotInfo]]:
    """(PivotTable của đề hoặc None, của đáp án) ghép theo chỗ đặt, không thì theo tên; và bảng đã bị bỏ."""
    if PropertyGroup.PIVOTS not in before.sheet_groups or PropertyGroup.PIVOTS not in after.sheet_groups:
        return [], []
    old = list(before.pivots)
    pairs: list[tuple[PivotInfo | None, PivotInfo]] = []
    for pivot in after.pivots:
        area = parse_range(pivot.range)
        match = next((p for p in old if parse_range(p.range).intersects(area)), None) or next(
            (p for p in old if p.name.casefold() == pivot.name.casefold()), None
        )
        if match is not None:
            old.remove(match)
        pairs.append((match, pivot))
    return pairs, old


def _pivot_diff(name: str, before: SheetSnapshot, after: SheetSnapshot) -> list[Change]:
    pairs, removed = pivot_pairs(before, after)
    gone = [Change(name, ChangeKind.PIVOT, pivot.range, pivot_text(pivot), "") for pivot in removed]
    return gone + [
        Change(name, ChangeKind.PIVOT, new.range, pivot_text(old) if old else "", pivot_text(new))
        for old, new in pairs
        if old is None or replace(old, range=new.range) != new
    ]


def _pivot_areas(pivot: PivotInfo) -> list[CellRange]:
    """Các ô PivotTable ghi ra: bảng, và ô lọc (tên trường, giá trị) phía trên, cách bảng một dòng trống."""
    body = parse_range(pivot.range)
    first = body.min_row - 1 - len(pivot.filters)
    if not pivot.filters or first < 1:
        return [body]
    return [body, CellRange(body.min_col, first, body.min_col + 1, body.min_row - 2)]


def _without_pivots(before: SheetSnapshot, after: SheetSnapshot) -> tuple[SheetSnapshot, SheetSnapshot]:
    """Bỏ các ô PivotTable tự ghi ra (chữ, số, định dạng) và độ rộng cột Excel tự chỉnh khi làm mới bảng: đó
    là kết quả của thao tác trên PivotTable, không phải việc nhập liệu hay định dạng của học viên."""
    areas = [area for pivot in (*before.pivots, *after.pivots) for area in _pivot_areas(pivot)]
    if not areas:
        return before, after

    def kept(sheet: SheetSnapshot) -> dict[str, CellSnapshot]:
        return {
            address: cell
            for address, cell in sheet.cells.items()
            if not any(area.intersects(parse_range(address)) for area in areas)
        }

    cols = {column_letter(col) for area in areas for col in area.cols()}
    widths = {col: width for col, width in after.col_widths.items() if col not in cols}
    widths |= {col: width for col, width in before.col_widths.items() if col in cols}
    return replace(before, cells=kept(before)), replace(after, cells=kept(after), col_widths=widths)


def _table_filter_only(before: SheetSnapshot, after: SheetSnapshot, layout: SheetLayout) -> bool:
    """Bộ lọc mới của trang chỉ là nút lọc Excel tự bật khi tạo Table, chưa lọc gì."""
    found = after.autofilter
    if before.autofilter is not None or found is None or found.columns:
        return False
    area = parse_range(found.range)
    return any(table.contains(area) for table in _created_tables(before, after, layout))


def _moved_table(text: str, layout: SheetLayout) -> str:
    """Vùng của Table trong đề theo vị trí ở đáp án; góc bị xóa thì lấy dòng, cột còn lại gần nhất."""
    area = parse_range(text)
    rows = [r for row in area.rows() if (r := layout.rows.solution(row)) is not None]
    cols = [c for col in area.cols() if (c := layout.cols.solution(col)) is not None]
    return str(CellRange(min(cols), min(rows), max(cols), max(rows))) if rows and cols else text


def _sheet_object_diff(
    name: str, before: SheetSnapshot, after: SheetSnapshot, layout: SheetLayout
) -> list[Change]:
    changes = _table_diff(name, before, after, layout) + _pivot_diff(name, before, after)
    compared = (
        (ChangeKind.AUTOFILTER, PropertyGroup.FILTER, before.autofilter, after.autofilter),
        (ChangeKind.PAGE_SETUP, PropertyGroup.PAGE_SETUP, before.page_setup, after.page_setup),
        (ChangeKind.CHART, PropertyGroup.CHARTS, before.charts, after.charts),
        (ChangeKind.FREEZE_PANES, PropertyGroup.VIEW, _frozen_text(before), _frozen_text(after)),
    )
    for kind, group, old_object, new_object in compared:
        if group not in before.sheet_groups or group not in after.sheet_groups:
            continue
        if kind == ChangeKind.AUTOFILTER and _table_filter_only(before, after, layout):
            continue
        for old, new in object_changes(old_object, new_object):
            changes.append(Change(name, kind, None, old, new))
    return changes


def _name_diff(starter: WorkbookSnapshot, solution: WorkbookSnapshot) -> list[Change]:
    """Tên vùng thêm, sửa, xóa. Trang tính của thay đổi là trang tên trỏ tới."""
    if starter.names is None or solution.names is None:
        return []
    before = {name.casefold(): (name, ref) for name, ref in starter.names.items()}
    after = {name.casefold(): (name, ref) for name, ref in solution.names.items()}
    changes = []
    for key in (*(k for k in before if k not in after), *after):  # xóa trước, thêm và sửa sau
        old, new = before.get(key), after.get(key)
        if old and new and old[1].casefold() == new[1].casefold():
            continue
        shown = new or old
        assert shown is not None
        target = name_target(shown[1])
        sheet = find_sheet(solution.sheet_names, target[0]) if target else None
        changes.append(
            Change(
                sheet or solution.sheet_names[0],
                ChangeKind.DEFINED_NAME,
                str(target[1]) if target and sheet else None,
                f"{old[0]} = {old[1]}" if old else "",
                f"{new[0]} = {new[1]}" if new else "",
            )
        )
    return changes


def diff_workbooks(starter: WorkbookSnapshot, solution: WorkbookSnapshot) -> WorkbookDiff:
    """So sánh hai snapshot. Chỉ so những gì đã đọc ở cả hai bên. Trang ghép theo tên không phân biệt hoa
    thường như Excel (bài làm đặt tab "Bảng báo giá", trạng thái mong đợi "Bảng Báo Giá")."""
    changes: list[Change] = []
    for name in solution.sheet_names:
        if find_sheet(starter.sheet_names, name) is None:
            changes.append(Change(name, ChangeKind.SHEET_ADDED, None, "", "thêm sheet"))
            continue
        old, new = find_sheet(starter.sheets, name), find_sheet(solution.sheets, name)
        if old is None or new is None:
            continue
        before, after = _without_pivots(starter.sheets[old], solution.sheets[new])
        layout = sheet_layout(before, after)
        changes += [change for _, change in _cell_diff(name, before, after, layout)]
        changes += _structure_diff(name, before, after, layout)
        changes += _sheet_object_diff(name, before, after, layout)
    for name in starter.sheet_names:
        if find_sheet(solution.sheet_names, name) is None:
            changes.append(Change(name, ChangeKind.SHEET_REMOVED, None, "có sheet", "xóa sheet"))
    changes += _name_diff(starter, solution)
    return WorkbookDiff(tuple(changes))


def _opened(workbook: Workbook | Path | str) -> Workbook:
    return workbook if isinstance(workbook, Workbook) else openpyxl.load_workbook(workbook)


def pair_request(starter_path: Workbook | Path | str, solution_path: Workbook | Path | str) -> ReadRequest:
    """Yêu cầu đọc chung cho hai file: vùng có nội dung (`content_range`) gộp của từng sheet có ở cả hai."""
    starter = _opened(starter_path)
    solution = _opened(solution_path)
    ranges, sheets = [], []
    for ws in solution.worksheets:
        rng = parse_range(content_range(ws))
        if ws.title in starter.sheetnames:
            rng = rng.union(parse_range(content_range(starter[ws.title])))
        ranges.append(RangeRequest(ws.title, str(rng), CELL_GROUPS))
        # Ẩn/kích thước dòng, cột được kiểm ở dòng 1 và cột A (`line_range` của điều kiện dòng/cột): đọc thêm
        # nhóm cấu trúc ở đó khi vùng đang dùng không bắt đầu từ A1, để gợi ý điều kiện chấm được
        for edge in (CellRange(rng.min_col, 1, rng.max_col, 1), CellRange(1, rng.min_row, 1, rng.max_row)):
            if not rng.contains(edge):
                ranges.append(RangeRequest(ws.title, str(edge), frozenset({PropertyGroup.STRUCTURE})))
        sheets.append(SheetRequest(ws.title, SHEET_GROUPS))
    return ReadRequest(tuple(ranges), tuple(sheets))


def diff_files(starter_path: Path | str, solution_path: Path | str) -> WorkbookDiff:
    """Đọc file đề và file đáp án với cùng một yêu cầu đọc rồi so sánh."""
    return diff_workbooks(*read_pair(starter_path, solution_path))


def read_pair(
    starter_path: Path | str, solution_path: Path | str
) -> tuple[WorkbookSnapshot, WorkbookSnapshot]:
    """Đọc file đề và file đáp án với cùng yêu cầu đọc (`pair_request`), mỗi file chỉ mở công thức một lần."""
    starter, solution = openpyxl.load_workbook(starter_path), openpyxl.load_workbook(solution_path)
    request = pair_request(starter, solution)
    return (
        read_workbook(starter_path, request, loaded=starter),
        read_workbook(solution_path, request, loaded=solution),
    )
