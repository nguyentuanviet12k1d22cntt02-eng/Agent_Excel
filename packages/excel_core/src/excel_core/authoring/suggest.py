"""Gợi ý bước từ chỗ khác nhau giữa file đề và file đáp án (GĐ9 bước 9.3), không cần LLM.

Mỗi thay đổi của `diff_workbooks` được xếp vào một loại việc (kiểu dữ liệu, nhập dữ liệu, công thức, định
dạng, sắp xếp, dòng/cột, lọc, biểu đồ, trang in, thêm trang tính). Việc theo vùng ô được gom theo từng bảng
(dải dòng liền nhau) của trang tính, theo thứ tự kiểu dữ liệu → nhập → công thức → định dạng; mỗi loại
việc của một bảng thành một bước của tài liệu soạn (công thức: mỗi vùng một bước): khối Yêu cầu bước, vùng
làm bài, khối Nhập công thức và Sao chép công thức khi có, khối Kiểm chứng chứa điều kiện của
`suggest_checks` (đạt trên đáp án, chưa đạt trên đề).
Gợi ý cấp 1–2 có lời soạn sẵn theo loại việc (`suggest_wording`); cấp 3–4 bộ biên dịch tự sinh từ khối.

Chèn, xóa dòng/cột thành các bước đầu của trang tính (`suggest_structure`), thay đổi khác so với trạng thái
sau các bước đó. Thay đổi không suy ra được điều kiện được trả về trong `skipped` kèm lý do.

Kèm điều kiện toàn bài "Dữ liệu gốc không bị sửa" cho các ô đề có sẵn mà đáp án giữ nguyên: thiếu nó thì bài
làm ghi đè tiêu đề, số liệu của đề vẫn được chấm đạt.
"""

import copy
import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from excel_core.address import (
    MAX_COL,
    MAX_ROW,
    AddressError,
    CellRange,
    cell_address,
    column_index,
    column_letter,
    group_into_ranges,
    parse_area,
    parse_cell,
    parse_range,
    split_sheet_reference,
)
from excel_core.authoring.compile import MAX_CHECKPOINTS
from excel_core.authoring.decompile import formula_fields
from excel_core.authoring.suggest_formula import formula_groups
from excel_core.authoring.suggest_pivot import pivot_plan
from excel_core.authoring.suggest_plan import (
    BAND_TASKS,
    GUIDED_ACTIONS,
    KEPT_FORMAT_SKIP,
    MAX_CRITERIA,
    MAX_STEPS,
    MAX_TEXT,
    MAX_TITLE,
    NO_CHECK,
    OUTLINE_SKIP,
    SHEET_TASKS,
    TOO_MANY_SKIP,
    ArrangedSuggestions,
    IdGenerator,
    PlanItem,
    SkippedChange,
    StepBuilders,
    StepSuggestion,
    StepSuggestions,
    SuggestionPlan,
    Task,
    dedupe_checks,
    make_plan,
    merge_steps,
)
from excel_core.authoring.suggest_replace import Replacement, find_replacements
from excel_core.authoring.suggest_sort import Sorting, find_sorts
from excel_core.authoring.suggest_structure import StructureStep, structure_steps
from excel_core.authoring.suggest_wording import (
    FIXED_HINTS,
    entry_words,
    format_words,
    formula_hints,
    replace_hints,
    sort_hints,
    structure_hints,
)
from excel_core.authoring.table_header import header_row
from excel_core.checks import CheckContext, run_check
from excel_core.checks.formula_uses_function import AGGREGATE_FUNCTIONS
from excel_core.checks.table import normalize_header
from excel_core.diff import LAYOUT_KINDS, Change, ChangeKind, WorkbookDiff, diff_workbooks
from excel_core.diff.workbook_diff import SIZE_TOLERANCE, read_pair
from excel_core.formula_steps import formula_arguments
from excel_core.names import names_used, restore_names
from excel_core.script.cross_reference import COMMAND_ONLY_CHECKS
from excel_core.script.suggestions import defined_words, kept_format_check, suggest_checks
from excel_core.snapshot import SheetSnapshot, SnapshotMissingError, WorkbookSnapshot
from excel_core.snapshot.model import AlignmentInfo, BorderInfo, CellSnapshot, FillInfo, NumberFormatInfo
from excel_core.snapshot.number_format import display_text, parse_number_format

type Json = dict[str, Any]
_Ids = IdGenerator
_dedupe = dedupe_checks

# "[@Mã]", "SUM([Số tiền])": cột của chính Table chứa ô
_OWN_COLUMN = re.compile(r"(?:^|[=(,+\-*/^&<>: ])\[")
RANGES_PER_STEP = 10  # mỗi vùng một thao tác "Chọn vùng"; luồng của một bước tối đa 20 thao tác

FORMAT_KINDS = {
    ChangeKind.FONT: "phông chữ",
    ChangeKind.FILL: "màu nền",
    ChangeKind.BORDER: "đường viền",
    ChangeKind.ALIGNMENT: "căn lề",
    ChangeKind.MERGED: "gộp ô",
}
CATEGORY_NAMES = {
    "text": "Text",
    "date": "Date",
    "time": "Time",
    "number": "Number",
    "percent": "Percentage",
    "currency": "Currency",
    "accounting": "Accounting",
    "scientific": "Scientific",
    "fraction": "Fraction",
    "general": "General",
}
MAX_QUESTION = 300
MAX_FILTER_VALUES = 5  # nhiều giá trị hơn thì lời yêu cầu chỉ nêu cột cần lọc
MAX_LABEL = 40
MAX_GLOBAL_CHECKS = 20  # như `global_checks.maxItems` của lược đồ
DIALOG_CATEGORIES = {
    "general": "category_general",
    "number": "category_number",
    "currency": "category_currency",
    "accounting": "category_accounting",
    "date": "category_date",
    "time": "category_time",
    "percent": "category_percentage",
    "fraction": "category_fraction",
    "scientific": "category_scientific",
    "text": "category_text",
}
TYPE_REASONS = {
    "text": " (ô Text giữ nguyên số 0 ở đầu, không đổi thành số)",
    "date": " (Excel hiểu đúng ngày và tự căn phải)",
}
ALIGN_BUTTONS = {
    ("h", "left"): ("AlignLeft", "Căn trái (Align Left)"),
    ("h", "center"): ("AlignCenter", "Căn giữa (Center)"),
    ("h", "right"): ("AlignRight", "Căn phải (Align Right)"),
    ("v", "top"): ("AlignTopExcel", "Căn trên (Top Align)"),
    ("v", "center"): ("AlignMiddleExcel", "Căn giữa theo chiều dọc (Middle Align)"),
    ("v", "bottom"): ("AlignBottomExcel", "Căn dưới (Bottom Align)"),
    "wrap": ("WrapText", "Xuống dòng (Wrap Text)"),
}
LEADING_ZERO = re.compile(r"^0\d+$")
CHART_NAMES = {
    "column": "cột",
    "bar": "thanh",
    "line": "đường",
    "pie": "tròn",
    "doughnut": "vành khuyên",
    "area": "vùng",
    "scatter": "phân tán",
}
LAYOUT_SKIP = "Chèn, xóa dòng/cột chưa tự kiểm được ở đây: thêm bằng khối Thao tác cấu trúc."
MOVED_SKIP = "Trang tính có chèn, xóa dòng/cột nên tọa độ đã dời: soạn tay sau bước thao tác cấu trúc."
REMOVED_SKIP = "Xóa trang tính chưa có điều kiện tự kiểm: soạn tay nếu cần."
INSERTED_SKIP = (
    "Định dạng của dòng, cột vừa chèn do Excel lấy theo dòng, cột bên cạnh, không phải việc của học viên."
)
NOISE_SKIP = (
    "Chiều cao dòng lệch nhỏ (≤ 2 pt), thường do file lưu trên máy khác (phông, độ phân giải), không phải"
    " việc của học viên: soạn tay nếu bài thật sự yêu cầu."
)
# File đề và đáp án lưu trên hai máy khác nhau thì chiều cao dòng tự động lệch 0,5–1,75 pt (13,8 ↔ 15…)
ROW_HEIGHT_NOISE = 2.0


def plan_suggestions_from_files(starter_path: Path, solution_path: Path) -> SuggestionPlan:
    """Đọc cặp file đề/đáp án rồi gom mọi thay đổi thành `SuggestionPlan`."""
    return plan_suggestions(*read_pair(starter_path, solution_path))


def suggest_steps_from_files(starter_path: Path, solution_path: Path) -> StepSuggestions:
    return suggest_steps(*read_pair(starter_path, solution_path))


def plan_suggestions(starter: WorkbookSnapshot, solution: WorkbookSnapshot) -> SuggestionPlan:
    """Gom mọi thay đổi giữa đề và đáp án thành kế hoạch bất biến để dựng mặc định hoặc theo dàn ý."""
    diff = diff_workbooks(starter, solution)
    original = starter
    added = [c.sheet for c in diff if c.kind == ChangeKind.SHEET_ADDED and c.sheet in solution.sheets]
    if added:
        # Trang tính học viên thêm rồi dựng nội dung (bài tạo bảng): so với trang trống để gợi ý cả nội dung
        starter = _with_blank_sheets(starter, solution, added)
        extra = [c for c in diff_workbooks(starter, solution) if c.sheet in added]
        diff = WorkbookDiff((*diff.changes, *extra))
    moved = {change.sheet for change in diff if change.kind in LAYOUT_KINDS}
    structures: dict[str, tuple[StructureStep, ...]] = {}
    for name in sorted(moved & starter.sheets.keys() & solution.sheets.keys()):
        found = structure_steps(name, [c for c in diff if c.sheet == name], starter, solution)
        if found is not None:
            structures[name] = found.steps
            starter = found.staged  # các bước sau làm trên bố cục đã chèn, xóa
    if structures:
        after = [c for c in diff_workbooks(starter, solution) if c.sheet in structures]
        diff = WorkbookDiff((*(c for c in diff if c.sheet not in structures), *after))
    diff = WorkbookDiff(tuple(_join_sizes(diff.changes, solution)))
    shifted = moved - structures.keys()
    skipped: list[SkippedChange] = []
    # (trang tính, loại việc) → thay đổi kèm điều kiện, theo thứ tự xuất hiện
    buckets: dict[tuple[str | None, Task], list[tuple[Change, list[Json]]]] = {}
    sheets: list[str | None] = []
    sorts: dict[str, list[Sorting]] = {}
    replacements: dict[str, list[Replacement]] = {}
    kept_formats: list[tuple[Change, Json]] = []

    def put(sheet: str | None, task: Task, change: Change, checks: list[Json]) -> None:
        if sheet not in sheets:
            sheets.append(sheet)
        buckets.setdefault((sheet, task), []).append((change, checks))

    values: dict[str, list[Change]] = {}
    for change in diff:
        if change.kind in LAYOUT_KINDS:
            skipped.append(SkippedChange(change, LAYOUT_SKIP))
        elif change.sheet in shifted or _shifted_name(change, structures.keys()):
            skipped.append(SkippedChange(change, MOVED_SKIP))
        elif change.kind == ChangeKind.SHEET_REMOVED:
            skipped.append(SkippedChange(change, REMOVED_SKIP))
        elif _height_noise(change):
            skipped.append(SkippedChange(change, NOISE_SKIP))
        elif _inherited_format(change, structures.get(change.sheet, ()), solution):
            skipped.append(SkippedChange(change, INSERTED_SKIP))
        elif change.kind in {ChangeKind.VALUE, ChangeKind.FORMULA}:
            values.setdefault(change.sheet, []).append(change)
    for sheet, changes in values.items():
        if found_sorts := find_sorts(sheet, changes, starter, solution):
            sorts[sheet] = found_sorts
        remaining = [
            change
            for change in changes
            if not any(sort.explains(change, starter, solution) for sort in sorts.get(sheet, []))
        ]
        if found_replacements := find_replacements(sheet, remaining, starter, solution):
            replacements[sheet] = found_replacements

    for change in diff:
        if (
            change.kind in LAYOUT_KINDS
            or change.sheet in shifted
            or _shifted_name(change, structures.keys())
            or change.kind == ChangeKind.SHEET_REMOVED
            or _height_noise(change)
            or _inherited_format(change, structures.get(change.sheet, ()), solution)
        ):
            continue
        if any(sort.explains(change, starter, solution) for sort in sorts.get(change.sheet, [])):
            put(change.sheet, Task.SORT, change, [])
            continue
        if any(rep.explains(change) for rep in replacements.get(change.sheet, [])):
            put(change.sheet, Task.DATA, change, [])
            continue
        base = original if change.kind == ChangeKind.SHEET_ADDED else starter
        checks = [_clean(check) for check in suggest_checks(change, base, solution)]
        for sort in sorts.get(change.sheet, []):
            checks = sort.keyed(change, checks)
        if not checks:
            if (kept := kept_format_check(change, base, solution)) is not None:
                kept_formats.append((change, _clean(kept)))
            else:
                skipped.append(SkippedChange(change, NO_CHECK))
            continue
        if change.kind == ChangeKind.SHEET_ADDED:
            put(None, Task.SHEET, change, checks)
        else:
            put(change.sheet, _task_of(change, solution), change, checks)

    # Thêm trang tính trước mọi việc khác: bước sau có thể làm trên trang mới. Còn lại theo thứ tự trang trong
    # file: trang có chèn, xóa dòng cột được so lại sau cùng nên không tự đứng đúng chỗ
    sheets += [name for name in structures if name not in sheets]
    places = {name: index for index, name in enumerate(solution.sheet_names)}
    sheets.sort(key=lambda sheet: -1 if sheet is None else places.get(sheet, len(places)))
    total = len(diff.changes) + sum(len(items) for items in structures.values())
    return make_plan(
        structures=structures,
        buckets=buckets,
        sorts=sorts,
        replacements=replacements,
        kept_formats=kept_formats,
        skipped=skipped,
        sheets=sheets,
        starter=starter,
        solution=solution,
        original=original,
        moved=moved,
        total_changes=total,
        builders=_BUILDERS,
    )


def suggest_steps(starter: WorkbookSnapshot, solution: WorkbookSnapshot) -> StepSuggestions:
    return plan_suggestions(starter, solution).default()


def _keep_format(steps: list[StepSuggestion], change: Change, check: Json) -> bool:
    """Thêm điều kiện giữ định dạng số vào bước nhập liệu, công thức có vùng chạm vùng của `change`."""
    area = parse_range(change.range or "A1")
    for item in steps:
        # Xét cả loại thay đổi: bước gộp theo dàn ý mang loại việc của phần đầu
        fills = item.task != Task.SORT and any(
            c.kind in {ChangeKind.VALUE, ChangeKind.FORMULA} for c in item.changes
        )
        if item.sheet != change.sheet or not (item.task in {Task.DATA, Task.FORMULA} or fills):
            continue
        if not any(c.range and parse_range(c.range).intersects(area) for c in item.changes):
            continue
        verify = next(b for b in reversed(item.step["blocks"]) if b["kind"] == "verify")
        if len(verify["criteria"]) < MAX_CRITERIA:
            verify["criteria"] = _dedupe([*verify["criteria"], check])
            return True
    return False


def _untouched_data(
    starter: WorkbookSnapshot, solution: WorkbookSnapshot, moved: set[str]
) -> tuple[Json, ...]:
    """Điều kiện giữ dữ liệu gốc, đạt trên cả đề lẫn đáp án. Trang có chèn, xóa dòng/cột thì bỏ qua: điều kiện
    toàn bài so theo địa chỉ, chèn dòng xong là lệch."""
    names = [name for name in starter.sheets if name in solution.sheets and name not in moved]
    found = [(name, areas) for name in names if (areas := _untouched_areas(starter, solution, name))]
    if not found:
        return ()
    budget = max(1, MAX_GLOBAL_CHECKS // len(found))
    checks: list[Json] = []
    for name, (areas, blocked) in found:
        for area in _fewer_areas(areas, blocked, budget):
            check = {"type": "data_unchanged", "sheet": name, "range": str(area)}
            try:
                states = (starter, solution)
                kept = all(run_check(check, CheckContext(s, name, starter, solution)).passed for s in states)
            except SnapshotMissingError:
                continue
            if kept:
                checks.append(check)
    return tuple(checks[:MAX_GLOBAL_CHECKS])


def _untouched_areas(
    starter: WorkbookSnapshot, solution: WorkbookSnapshot, name: str
) -> tuple[list[CellRange], list[CellRange]] | None:
    """(vùng đề có dữ liệu và đáp án giữ nguyên, vùng học viên phải sửa) của một trang tính."""
    before, after = starter.sheets[name], solution.sheets[name]
    kept: set[tuple[int, int]] = set()
    changed: set[tuple[int, int]] = set()
    replaced: list[tuple[int, int]] = []
    for address in before.cells.keys() | after.cells.keys():
        old, new = before.cell(address), after.cell(address)
        has_data = old.formula is not None or old.value not in (None, "")
        same = old.formula == new.formula and (old.formula is not None or old.value == new.value)
        if not same:
            changed.add(parse_cell(address))
            if has_data:
                replaced.append(parse_cell(address))
        elif has_data:
            kept.add(parse_cell(address))
    blocked = group_into_ranges(changed)
    if replaced:
        # Dữ liệu có sẵn bị đổi (sắp xếp, gõ lại): ô giữ nguyên lẫn trong vùng đó có thể chỉ trùng ngẫu nhiên
        cols, rows = [col for col, _ in replaced], [row for _, row in replaced]
        blocked.append(CellRange(min(cols), min(rows), max(cols), max(rows)))
        kept = {cell for cell in kept if not blocked[-1].contains_cell(*cell)}
    return (group_into_ranges(kept), blocked) if kept else None


def _fewer_areas(areas: list[CellRange], blocked: list[CellRange], budget: int) -> list[CellRange]:
    """Gộp vùng cho vừa số điều kiện cho phép, không trùm ô học viên phải sửa; vẫn thừa thì giữ vùng lớn."""
    if len(areas) <= budget:
        return areas
    merged: list[CellRange] = []
    for area in areas:
        unions = [(area.union(other), i) for i, other in enumerate(merged)]
        free = [(u, i) for u, i in unions if not any(u.intersects(b) for b in blocked)]
        if free:
            union, index = min(free, key=lambda item: item[0].size - merged[item[1]].size)
            merged[index] = union
        else:
            merged.append(area)
    largest = sorted(merged, key=lambda area: area.size, reverse=True)[:budget]
    return sorted(largest, key=lambda area: (area.min_row, area.min_col))


def _with_blank_sheets(
    starter: WorkbookSnapshot, solution: WorkbookSnapshot, names: list[str]
) -> WorkbookSnapshot:
    """Đề kèm các trang tính trống (đã đọc như đáp án) mang tên các trang đáp án thêm vào.

    Ô của trang trống mang định dạng của ô mới (General, không tô, không viền, căn mặc định) để diff thấy cả
    định dạng học viên phải làm; phông mặc định là phông hay gặp nhất của trang (như kiểu Normal).
    """
    blank = {}
    for name in names:
        sheet = solution.sheets[name]
        fonts = Counter(cell.font for cell in sheet.cells.values() if cell.font is not None)
        empty = CellSnapshot(
            number_format=parse_number_format("General"),
            font=fonts.most_common(1)[0][0] if fonts else None,
            fill=FillInfo(None),
            border=BorderInfo(),
            alignment=AlignmentInfo("general", "bottom", False),
        )
        # Trang mới của Excel: giấy dọc, không vùng in, không ép số trang, không đầu/chân trang; lề, khổ giấy
        # theo máy in nên lấy như đáp án (không phải việc học viên làm)
        page = sheet.page_setup and replace(
            sheet.page_setup,
            orientation="portrait",
            fit_to_pages=(None, None),
            center_horizontally=False,
            print_area=None,
            header_footer={},
            title_rows=None,
            title_cols=None,
        )
        blank[name] = SheetSnapshot(
            name=name,
            cells=dict.fromkeys(sheet.cells, empty),
            read_ranges=sheet.read_ranges,
            sheet_groups=sheet.sheet_groups,
            page_setup=page,
        )
    return replace(
        starter,
        sheet_names=(*starter.sheet_names, *names),
        sheets={**starter.sheets, **blank},
    )


def _height_noise(change: Change) -> bool:
    """Chiều cao dòng chỉ lệch vài pt: chiều cao tự động của máy lưu file, không phải thao tác của bài."""
    if change.kind != ChangeKind.ROW_HEIGHT:
        return False
    try:
        return abs(float(change.after or 0) - float(change.before or 0)) <= ROW_HEIGHT_NOISE
    except ValueError:
        return False


def _join_sizes(changes: Iterable[Change], solution: WorkbookSnapshot) -> list[Change]:
    """Các dòng (cột) liền nhau đổi về cùng một cỡ thành một thay đổi: học viên chọn cả dải, gõ một lần.

    Dòng xen giữa không đổi vì vốn đã đúng cỡ cũng nằm trong dải ("dòng 9 đến 20 cao 25", dòng 18 có sẵn 25).
    """
    out: list[Change] = []
    for change in changes:
        last = out[-1] if out else None
        if (
            last is None
            or change.kind not in {ChangeKind.ROW_HEIGHT, ChangeKind.COL_WIDTH}
            or (last.kind, last.sheet, last.after) != (change.kind, change.sheet, change.after)
            or _height_noise(change)
            or _height_noise(last)
            or not _same_size_between(last, change, solution)
        ):
            out.append(change)
            continue
        first = (last.range or "").partition(":")[0]
        end = (change.range or "").partition(":")[2]
        before = last.before if last.before == change.before else "nhiều cỡ"
        out[-1] = replace(last, range=f"{first}:{end}", before=before)
    return out


def _same_size_between(first: Change, second: Change, solution: WorkbookSnapshot) -> bool:
    """Mọi dòng (cột) nằm giữa hai thay đổi đều đã đúng cỡ đích trong đáp án và không bị ẩn."""
    sheet = solution.sheets[first.sheet]
    end, start = (first.range or "").partition(":")[2], (second.range or "").partition(":")[0]
    if first.kind == ChangeKind.ROW_HEIGHT:
        between: list[Any] = list(range(int(end) + 1, int(start)))
        sizes: Any = sheet.row_heights
        hidden: Any = sheet.hidden_rows
    else:
        between = [column_letter(col) for col in range(column_index(end) + 1, column_index(start))]
        sizes, hidden = sheet.col_widths, sheet.hidden_cols
    goal = float(second.after or 0)
    return all(
        key not in hidden and key in sizes and abs(sizes[key] - goal) < SIZE_TOLERANCE for key in between
    )


def _inherited_format(change: Change, steps: tuple[StructureStep, ...], solution: WorkbookSnapshot) -> bool:
    """Định dạng ô trống nằm trong dòng, cột vừa chèn: Excel tự lấy theo dòng trên, cột trái."""
    if change.kind not in FORMAT_KINDS and change.kind != ChangeKind.NUMBER_FORMAT:
        return False
    try:
        area = parse_area(change.range or "")
    except AddressError:
        return False
    if any(solution.sheets[change.sheet].cell(address).value not in (None, "") for address in area.cells()):
        return False
    for step in steps:
        if step.inserting:
            box = parse_range(step.target)
            if step.is_col and box.min_col <= area.min_col and area.max_col <= box.max_col:
                return True
            if not step.is_col and box.min_row <= area.min_row and area.max_row <= box.max_row:
                return True
    return False


def _rows(change: Change) -> tuple[int, int]:
    try:
        area = parse_area(change.range or "")
    except AddressError:
        return (1, 1)
    return (area.min_row, area.max_row)


def _bands(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Gộp các dải dòng chồng, kề nhau hoặc cách một dòng trống thành dải của từng bảng."""
    bands: list[tuple[int, int]] = []
    for first, last in sorted(spans):
        if bands and first <= bands[-1][1] + 2:
            bands[-1] = (bands[-1][0], max(bands[-1][1], last))
        else:
            bands.append((first, last))
    return bands


def _uses_tables(solution: WorkbookSnapshot, sheet: str | None) -> bool:
    """Công thức của trang gọi Table theo tên (Bang1[Số tiền]): phải tạo Table trước khi nhập công thức."""
    if sheet not in solution.sheets:
        return False
    page = solution.sheets[sheet]
    tables = [table.name for table in page.tables]
    formulas = [cell.formula for cell in page.cells.values() if cell.formula]
    # Công thức nằm trong chính Table ghi cột không kèm tên Table: [@[Số tiền]]
    return any(names_used(formula, tables) or _OWN_COLUMN.search(formula) for formula in formulas)


def _shifted_name(change: Change, moved: Iterable[str]) -> bool:
    """Tên vùng có sẵn trỏ vào trang vừa chèn, xóa dòng/cột: Excel tự dời địa chỉ, không phải việc của bài."""
    known = bool(change.before and change.after)
    return change.kind == ChangeKind.DEFINED_NAME and known and change.sheet in moved


def _task_of(change: Change, solution: WorkbookSnapshot) -> Task:
    kind = change.kind
    if kind == ChangeKind.FORMULA:
        return Task.FORMULA
    if kind == ChangeKind.NUMBER_FORMAT:
        return Task.TYPE
    if kind in FORMAT_KINDS:
        return Task.FORMAT
    if kind == ChangeKind.AUTOFILTER:
        return Task.FILTER
    if kind == ChangeKind.ROW_HIDDEN:
        sheet = solution.sheets.get(change.sheet)
        return Task.FILTER if sheet is not None and sheet.autofilter else Task.LAYOUT
    if kind in {ChangeKind.COL_HIDDEN, ChangeKind.ROW_HEIGHT, ChangeKind.COL_WIDTH}:
        return Task.LAYOUT
    if kind == ChangeKind.CHART:
        return Task.CHART
    if kind == ChangeKind.PAGE_SETUP:
        return Task.PAGE
    if kind == ChangeKind.FREEZE_PANES:
        return Task.FREEZE
    if kind == ChangeKind.TABLE:
        return Task.TABLE
    if kind == ChangeKind.PIVOT:
        return Task.PIVOT
    if kind == ChangeKind.DEFINED_NAME:
        return Task.NAME
    return Task.DATA


def _clean(check: Json) -> Json:
    """Bỏ mô tả "Mức 1/2" của gợi ý điều kiện công thức: lời đó để giảng viên chọn mức, không cho học viên."""
    return {key: value for key, value in check.items() if key != "description"}


def _chunks[T](items: list[T], size: int) -> Iterator[list[T]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _step(ids: _Ids, task: Task, title: str, text: str, blocks: list[Json], checks: list[Json]) -> Json:
    """Bước gợi ý: Yêu cầu bước, các khối thao tác, Kiểm chứng, gợi ý cấp 1–2 theo loại việc."""
    prepared = {"hints": copy.deepcopy(FIXED_HINTS[task.value])} if task.value in FIXED_HINTS else {}
    return {
        **prepared,
        "id": ids.step(task),
        "title": title[:120],
        "blocks": [
            {"id": ids.block(), "kind": "task", "text": text},
            *blocks,
            {"id": ids.block(), "kind": "verify", "criteria": _dedupe(checks)[:40]},
        ],
    }


def _range_block(
    ids: _Ids, sheet: str | None, address: str, label: str = "", *, in_guide: bool = True
) -> Json:
    """Vùng làm bài. Chỉ vùng đầu của bước vào luồng: chọn vùng tiếp theo cần Red Flag xen giữa, nên các vùng
    sau chỉ vào vùng mục tiêu (gợi ý cấp 3 vẫn khoanh đủ)."""
    return {
        "id": ids.block(),
        "kind": "range",
        **({"sheet": sheet} if sheet else {}),
        "range": address,
        **({"label": label[:60]} if label else {}),
        **({} if in_guide else {"in_guide": False}),
    }


def _column_label(
    solution: WorkbookSnapshot, sheet: str | None, area: CellRange, starter: WorkbookSnapshot | None = None
) -> str:
    """Nhãn theo tiêu đề ngay trên vùng: “cột Thành tiền”, hai cột “cột Số ĐT và Số CCCD”, nhiều cột
    “cột Mã NV đến Số CCCD”. Thiếu tiêu đề chữ ở cột nào thì để trống (lời dùng địa chỉ vùng)."""
    if sheet not in solution.sheets or area.min_row < 2:
        return ""
    row = area.min_row - 1
    # Ô ngay trên cũng là ô học viên làm (khác giữa đề và đáp án) thì chưa phải tiêu đề: tìm tiếp lên trên
    while row > 1 and starter is not None and _changed(starter, solution, sheet, area, row):
        row -= 1
    # Vùng nằm giữa bảng: dòng ngay trên là dữ liệu, phải tìm lên dòng tiêu đề. So nền, chữ đậm ở file đề, vì
    # tô màu, in đậm có thể chính là việc của bài
    looks = starter if starter is not None and sheet in starter.sheets else solution
    row = header_row(looks.sheets[sheet], area, row)
    return _columns_label(
        [_header(solution, sheet, col, row) for col in range(area.min_col, area.max_col + 1)]
    )


def _columns_label(names: list[str]) -> str:
    if not names or not all(names):
        return ""
    if len(names) == 1:
        name = names[0]
        return name[0].lower() + name[1:] if name.casefold().startswith("cột ") else f"cột {name}"
    first, last = (_strip_column(name) for name in (names[0], names[-1]))
    return f"cột {first} và {last}" if len(names) == 2 else f"cột {first} đến {last}"


def _changed(
    starter: WorkbookSnapshot, solution: WorkbookSnapshot, sheet: str, area: CellRange, row: int
) -> bool:
    if sheet not in starter.sheets:
        return False
    return any(
        starter.sheets[sheet].cell(cell_address(col, row)).value
        != solution.sheets[sheet].cell(cell_address(col, row)).value
        for col in range(area.min_col, area.max_col + 1)
    )


def _header(solution: WorkbookSnapshot, sheet: str, col: int, row: int) -> str:
    # Tiêu đề nhiều dòng (dòng sau là lời dặn trong ngoặc): chỉ lấy dòng đầu; quá dài thì bỏ
    header = solution.sheets[sheet].cell(cell_address(col, row)).value
    if not isinstance(header, str) or not header.strip():
        return ""
    name = " ".join(header.strip().splitlines()[0].split()).rstrip(":").strip()
    return name if len(name) <= MAX_LABEL else ""


def _strip_column(name: str) -> str:
    return name[4:] if name.casefold().startswith("cột ") else name


def _list(items: Iterable[str]) -> str:
    return ", ".join(items)


def _build(
    task: Task,
    sheet: str | None,
    items: list[tuple[Change, list[Json]]],
    sorts: dict[str, list[Sorting]],
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
    ids: _Ids,
) -> list[StepSuggestion]:
    def one(changes: Iterable[Change], step: Json) -> StepSuggestion:
        return StepSuggestion(sheet, task, tuple(changes), step)

    if task == Task.FORMULA:
        checks_of = {change: checks for change, checks in items}
        return [
            step
            for group in formula_groups([change for change, _ in items], solution)
            for step in merge_steps(
                [one([c], _formula_step(ids, c, checks_of[c], solution)) for c in group], ids
            )
        ]
    if task == Task.SORT and sheet is not None:
        out = []
        for sort in sorts[sheet]:
            changes = [change for change, _ in items if sort.explains(change, starter, solution)]
            out.append(one(changes, _sort_step(ids, sheet, sort.check)))
        return out
    if task in {Task.TYPE, Task.DATA, Task.FORMAT, Task.LAYOUT}:
        ranged = _ranged_steps(task, sheet, items, starter, solution, ids)
        return [one(changes, step) for changes, step in ranged]
    changes = [change for change, _ in items]
    checks = [check for _, found in items for check in found]
    if task == Task.FILTER:
        return [one(changes, _filter_step(ids, sheet, checks, solution))]
    if task == Task.CHART:
        return [one([change], _chart_step(ids, sheet, found, solution)) for change, found in items]
    if task == Task.PAGE:
        return [one(changes, _page_step(ids, sheet, checks))]
    if task == Task.TABLE:
        return [
            one([change], _table_step(ids, sheet, change, check))
            for change, found in items
            for check in found
        ]
    if task == Task.PIVOT:
        return [
            one([change], _pivot_step(ids, sheet, change, check, solution))
            for change, found in items
            for check in found
        ]
    if task == Task.FREEZE:
        refreeze = sheet in starter.sheets and starter.sheets[sheet].frozen is not None
        return [one(changes, _freeze_step(ids, sheet, checks, refreeze=refreeze))]
    added = [change.sheet for change in changes if change.sheet]
    names = _list(added)
    # Mỗi trang một khối Thêm trang tính mới: Desktop khoanh nút + rồi khoanh tab vừa thêm, nhắc đổi tên.
    # Trang mới chưa có ô nào để chọn: vùng A1 chỉ là vùng mục tiêu bắt buộc, không vào luồng (trước đây
    # gia sư dẫn "Chọn vùng A1" làm học viên tưởng bước kiểm ô A1).
    blocks = [
        _range_block(ids, None, "A1", in_guide=False),
        *({"id": ids.block(), "kind": "sheet", "sheet": name, "add": True} for name in added),
    ]
    text = (
        f"Thêm {len(added)} trang tính mới bằng nút + cạnh các tab ở đáy cửa sổ Excel rồi đặt tên: {names}."
    )
    step = _step(ids, task, f"Thêm trang tính {names}", text, blocks, checks)
    return [one(changes, step)]


@dataclass
class _Unit:
    """Một vùng của bước theo vùng ô: khối Chọn vùng, các thao tác dẫn sau nó, điều kiện và câu báo đạt."""

    address: str
    target: str
    label: str
    changes: list[Change]
    checks: list[Json]
    actions: list[Json]
    done: str

    @property
    def name(self) -> str:
        return self.label or self.address


def _ranged_groups(
    task: Task,
    sheet: str | None,
    items: list[tuple[Change, list[Json]]],
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
) -> list[tuple[str, list[_Unit]]]:
    """Gom thay đổi theo vùng thành các nhóm đơn vị theo đúng thứ tự bước của `_ranged_steps`."""
    by_range: dict[str, list[tuple[Change, list[Json]]]] = {}
    for change, checks in items:
        by_range.setdefault(change.range or "A1", []).append((change, checks))
    if task == Task.LAYOUT:
        groups = list(by_range.items())
    elif task == Task.FORMAT:
        # Chỉ ghép vùng định dạng giống hệt nhau, không ghép vùng gộp ô: một lần chọn rồi làm một thao tác cho
        # cả vùng (B8:H8 gộp, B10:H10 tô nền, B12:H15 kẻ viền ghép thành B8:H15 thì gộp, tô cả vùng là sai)
        groups = _merge_columns(list(by_range.items()), _format_signature)
    else:
        groups = _merge_columns(list(by_range.items()))
    units = _merges_first(
        [_unit(task, sheet, address, members, starter, solution) for address, members in groups]
    )
    kinds: dict[str, list[_Unit]] = {}
    for unit in units:
        kinds.setdefault(_type_kind(unit.checks, solution) if task == Task.TYPE else "", []).append(unit)
    return list(kinds.items())


def _ranged_order(
    task: Task,
    sheet: str | None,
    items: list[tuple[Change, list[Json]]],
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
) -> list[Change]:
    """Thứ tự các `Change` sau khi gom cột, đưa gộp ô lên trước và phân nhóm theo kiểu dữ liệu."""
    return [
        change
        for _, members in _ranged_groups(task, sheet, items, starter, solution)
        for unit in members
        for change in unit.changes
    ]


def _ranged_steps(
    task: Task,
    sheet: str | None,
    items: list[tuple[Change, list[Json]]],
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
    ids: _Ids,
) -> list[tuple[list[Change], Json]]:
    """Kiểu dữ liệu, nhập dữ liệu, định dạng, dòng/cột: mỗi vùng một khối Chọn vùng kèm thao tác dẫn (Format
    Cells, nút căn lề, Format → Row Height); giữa hai vùng có Red Flag kiểm vùng trước. Kiểu dữ liệu tách mỗi
    loại (Text, Date…) một bước. Luồng tối đa GUIDED_ACTIONS thao tác, vùng sau đó
    chỉ vào vùng mục tiêu; quá RANGES_PER_STEP vùng thì chia nhiều bước."""
    out = []
    for kind, members in _ranged_groups(task, sheet, items, starter, solution):
        parts = _guided_parts(members)
        for n, part in enumerate(parts, start=1):
            suffix = f" ({n}/{len(parts)})" if len(parts) > 1 else ""
            title, text = _ranged_text(task, kind, part, starter, solution)
            blocks, verify = _guided_blocks(ids, sheet, part)
            step = _step(ids, task, title + suffix, text, blocks, verify)
            if task == Task.DATA and _all_answers(part):
                step["hints"] = copy.deepcopy(FIXED_HINTS["answer"])
            feedback = _feedback(task, sheet, part, solution)
            if feedback:
                step["feedback"] = feedback
            out.append(([change for unit in part for change in unit.changes], step))
    return out


def _guided_parts(units: list[_Unit]) -> list[list[_Unit]]:
    """Chia vùng thành các bước sao cho mọi vùng đều vào luồng dẫn: mỗi bước tối đa RANGES_PER_STEP vùng, số
    Red Flag cho phép và GUIDED_ACTIONS thao tác (vùng đầu luôn vào, kể cả khi riêng nó nhiều thao tác hơn).
    Trước đây chia theo số vùng: vùng sau vượt ngân sách thao tác chỉ còn khoanh mục tiêu, gia sư không dẫn
    tới nên học viên làm xong các vùng đầu thì thấy gia sư đứng yên (bài 14)."""
    parts: list[list[_Unit]] = []
    used = 0
    for unit in units:
        cost = 1 + len(unit.actions)
        part = parts[-1] if parts else None
        if (
            part is None
            or len(part) >= min(RANGES_PER_STEP, MAX_CHECKPOINTS + 1)
            or used + cost > GUIDED_ACTIONS
            or not _can_gate(part[-1])
        ):
            parts.append([unit])
            used = cost
        else:
            part.append(unit)
            used += cost
    return parts


def _merges_first(units: list[_Unit]) -> list[_Unit]:
    """Vùng gộp ô đứng trước mọi vùng khác chồng lên nó. Excel gộp ô thì xóa viền đã kẻ trên từng ô của vùng
    (cả khi bấm Merge & Center trên Ribbon): bài 14 bảng chấm công kẻ viền B10, C10:I10 ở bước 32 rồi gộp
    B10:J10 ở bước 33 thì học viên làm đúng lời dẫn vẫn mất viền, bị kéo về bước 32. Thứ tự khác giữ."""
    out: list[_Unit] = []
    for unit in units:
        area = _parsed(unit.address)
        if area is None or not any(change.kind == ChangeKind.MERGED for change in unit.changes):
            out.append(unit)
            continue
        at = next(
            (i for i, other in enumerate(out) if (seen := _parsed(other.address)) and seen.intersects(area)),
            len(out),
        )
        out.insert(at, unit)
    return out


def _parsed(address: str) -> CellRange | None:
    try:
        return parse_range(address)
    except AddressError:
        return None


def _format_signature(members: list[tuple[Change, list[Json]]]) -> Any:
    """Vùng định dạng ghép được khi cùng các thay đổi (loại, giá trị sau); vùng gộp ô không ghép."""
    if any(change.kind == ChangeKind.MERGED for change, _ in members):
        return None
    return frozenset((change.kind, change.after) for change, _ in members)


def _merge_columns[T](
    groups: list[tuple[str, list[T]]], signature: Callable[[list[T]], Any] | None = None
) -> list[tuple[str, list[T]]]:
    """Gộp vùng cùng các cột, nằm liền nhau theo chiều dọc (H15 và H16:H17 → H15:H17): một lần chọn vùng.
    `signature`: chỉ ghép hai vùng cùng chữ ký (khác None)."""
    out: list[tuple[str, list[T], CellRange | None]] = []
    for address, members in groups:
        try:
            area: CellRange | None = parse_range(address)
        except AddressError:
            area = None
        mine = signature(members) if signature else True
        for i, (_, others, other) in enumerate(out):
            if (
                area is not None
                and other is not None
                and mine is not None
                and (signature is None or signature(others) == mine)
                and (other.min_col, other.max_col) == (area.min_col, area.max_col)
                and (area.min_row == other.max_row + 1 or other.min_row == area.max_row + 1)
            ):
                merged = CellRange(
                    area.min_col,
                    min(area.min_row, other.min_row),
                    area.max_col,
                    max(area.max_row, other.max_row),
                )
                out[i] = (str(merged), [*others, *members], merged)
                break
        else:
            out.append((address, members, area))
    return [(address, members) for address, members, _ in out]


def _unit(
    task: Task,
    sheet: str | None,
    address: str,
    members: list[tuple[Change, list[Json]]],
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
) -> _Unit:
    changes = [change for change, _ in members]
    checks = [check for _, found in members for check in found]
    target, label = _target(address, changes[0].kind, solution, sheet, starter)
    name = label or address
    if task == Task.TYPE:
        kind = _type_kind(checks, solution)
        actions = _type_actions(checks, solution)
        done = f"Đã định dạng {name} kiểu {CATEGORY_NAMES.get(kind, kind)}"
    elif task == Task.FORMAT:
        actions = _format_actions(changes, starter, solution)
        done = f"Đã định dạng {name}"
    elif task == Task.LAYOUT:
        actions = _layout_actions(changes)
        done = f"Đã đổi {name}"
    else:
        actions = []
        done = f"Đã nhập xong {name}"
    # Nhãn theo tiêu đề có thể đã kết thúc bằng dấu câu ("Quan sát cách nào căn lề bên PHẢI?")
    done += "" if done[-1] in ".?!" else "."
    return _Unit(address, target, label, changes, checks, actions, done)


def _guided_blocks(ids: _Ids, sheet: str | None, units: list[_Unit]) -> tuple[list[Json], list[Json]]:
    """Khối của bước và điều kiện của khối Kiểm chứng. Vùng thứ hai trở đi trong luồng cần Red Flag kiểm vùng
    trước (điều kiện vùng đó nằm ở cờ, không lặp ở Kiểm chứng). Vùng trước chỉ có lệnh Ribbon mới làm được
    (viền, nền…) mà chưa có nút dẫn thì không đặt cờ sau nó được: các vùng sau chỉ vào vùng mục tiêu."""
    blocks: list[Json] = []
    verify: list[Json] = []
    used = 0
    guided = True
    for i, unit in enumerate(units):
        cost = 1 + len(unit.actions)
        gated = i > 0 and _can_gate(units[i - 1]) and i <= MAX_CHECKPOINTS
        guided = i == 0 or (guided and used + cost <= GUIDED_ACTIONS and gated)
        if guided and i > 0:
            previous = units[i - 1]
            blocks.append(
                {
                    "id": ids.block(),
                    "kind": "checkpoint",
                    "criteria": _dedupe(previous.checks),
                    "pass_message": previous.done,
                }
            )
        elif i > 0:
            verify += units[i - 1].checks
        blocks.append(_range_block(ids, sheet, unit.target, unit.label, in_guide=guided))
        if guided:
            blocks += [{"id": ids.block(), **action} for action in unit.actions]
            used += cost
    verify += units[-1].checks
    return blocks, verify


def _can_gate(unit: _Unit) -> bool:
    return bool(unit.actions) or not any(check["type"] in COMMAND_ONLY_CHECKS for check in unit.checks)


def _ranged_text(
    task: Task, kind: str, units: list[_Unit], starter: WorkbookSnapshot, solution: WorkbookSnapshot
) -> tuple[str, str]:
    """Tên bước và yêu cầu. Vùng không có tiêu đề cột thì gọi là "vùng được khoanh" thay vì ghi địa chỉ."""
    labels = list(dict.fromkeys(unit.label for unit in units))
    names = (
        _list(labels) if all(labels) else ("vùng được khoanh" if len(units) == 1 else "các vùng được khoanh")
    )
    where = f" {names}" if all(labels) and len(names) <= MAX_LABEL else ""
    changes = [change for unit in units for change in unit.changes]
    if task == Task.TYPE:
        category = CATEGORY_NAMES.get(kind, kind)
        why = TYPE_REASONS.get(kind, "")
        text = f"Định dạng {names} kiểu {category} trước khi nhập{why}."
        return f"Định dạng{where} kiểu {category}", text
    if task == Task.DATA and _all_answers(units):
        questions = [q for unit in units if (q := _question(unit, starter))]
        asked = " ".join(f"“{q}”" for q in questions)
        many = len(units) > 1
        return "Trả lời câu hỏi", (
            f"Trả lời {'các ' if many else ''}câu hỏi: {asked}"
            if len(questions) == len(units) and len(asked) <= MAX_QUESTION
            else f"Viết câu trả lời của bạn vào {names}."
        )
    if task == Task.DATA:
        entry = entry_words(changes, solution)
        return f"Nhập dữ liệu{where}", (
            f"Nhập vào {names}: {entry}." if entry else f"Nhập dữ liệu vào {names} theo đề bài."
        )
    if task == Task.FORMAT:
        words = _list(format_words(changes, starter, solution, FORMAT_KINDS))
        return f"Định dạng{where}: {words}", f"Định dạng {names}: {words}."
    return _layout_title(changes), _layout_text(changes)


def _all_answers(units: list[_Unit]) -> bool:
    return bool(units) and all(check["type"] == "answered" for unit in units for check in unit.checks)


def _question(unit: _Unit, starter: WorkbookSnapshot) -> str:
    """Câu hỏi của ô trả lời: chữ ngay trên ô, hoặc chữ đầu dòng ngay trên (câu hỏi ở cột trái ô trả lời)."""
    change = unit.changes[0]
    if change.sheet not in starter.sheets:
        return ""
    area = parse_range(change.range or "A1")
    for col in range(area.min_col, 0, -1):
        if area.min_row > 1:
            value = starter.sheets[change.sheet].cell(cell_address(col, area.min_row - 1)).value
            if isinstance(value, str) and "?" in value and len(value.split()) > 2:
                return " ".join(value.split())
    return ""


def _category(checks: list[Json]) -> str:
    return next((c["categories"][0] for c in checks if c.get("categories")), "general")


def _shown_format(checks: list[Json], solution: WorkbookSnapshot) -> NumberFormatInfo | None:
    """Định dạng số của đáp án khi điều kiện so cả ký hiệu tiền, chữ đơn vị."""
    check = next((c for c in checks if c["type"] == "number_format" and c.get("match_solution")), None)
    if check is None or check.get("sheet") not in solution.sheets:
        return None
    return solution.sheets[check["sheet"]].cell(parse_range(check["range"]).top_left).number_format


def _symbol(info: NumberFormatInfo) -> str | None:
    """Ký hiệu tiền chọn được ở ô Symbol của loại Currency, Accounting; None khi phải gõ mã tùy chỉnh."""
    if info.category not in {"currency", "accounting"} or "[$" not in info.code:
        return None
    return display_text(info.code).texts[0].replace("#", "")


def _type_kind(checks: list[Json], solution: WorkbookSnapshot) -> str:
    """Tên kiểu định dạng của vùng: các vùng cùng loại nhưng khác đơn vị phải thành các bước riêng."""
    category = _category(checks)
    info = _shown_format(checks, solution)
    if info is None:
        return category
    if symbol := _symbol(info):
        return f"{CATEGORY_NAMES.get(category, category)}, ký hiệu {symbol}"
    return f"Custom, mã {info.code.replace(chr(92) + ' ', ' ')}"


def _type_actions(checks: list[Json], solution: WorkbookSnapshot) -> list[Json]:
    """Thẻ Home → nút mở rộng nhóm Number → Format Cells: chọn loại, số thập phân hoặc kiểu ngày, OK."""
    check = next((c for c in checks if c.get("categories")), {})
    category = _category(checks)
    info = _shown_format(checks, solution)
    symbol = _symbol(info) if info else None
    if info and not symbol:
        category = "custom"
    actions: list[Json] = [
        {
            "kind": "ribbon",
            "tab": "TabHome",
            "control": "FormatCellsNumberDialog",
            "label": "nút mở rộng ở góc nhóm Number",
            "instruction": "Thẻ Home, bấm nút mở rộng ở góc nhóm Number để mở hộp thoại Format Cells.",
        },
        {
            "kind": "dialog",
            "dialog": "FormatCells",
            "control": DIALOG_CATEGORIES.get(category, "category_custom"),
        },
    ]
    if "decimals" in check and category in {"number", "currency", "accounting", "percent", "scientific"}:
        actions.append(
            {
                "kind": "dialog",
                "dialog": "FormatCells",
                "control": "decimal_places",
                "instruction": f"Trong hộp thoại Format Cells, đặt Decimal places là {check['decimals']}.",
            }
        )
    if info:
        typed = info.code.replace("\\ ", " ")
        control = "currency_symbol" if symbol else "custom_type"
        instruction = f"Ở ô Symbol, chọn {symbol}." if symbol else f"Ở ô Type, xóa mã cũ rồi gõ {typed}"
        if not symbol and re.search(r"[0#][.,][0#]", typed):
            # Excel đọc mã gõ vào theo dấu của Windows: máy đặt vùng Việt Nam phải gõ #.##0,0
            instruction += " (máy ngăn hàng nghìn bằng dấu chấm thì đổi chỗ dấu chấm và dấu phẩy trong mã)"
        actions.append(
            {"kind": "dialog", "dialog": "FormatCells", "control": control, "instruction": instruction}
        )
    if category == "date" and check.get("date_pattern"):
        pattern = check["date_pattern"]
        what = (
            "kiểu ngày ngắn (dòng có dấu * đầu danh sách)" if pattern == "short_date" else f"kiểu {pattern}"
        )
        actions.append(
            {
                "kind": "dialog",
                "dialog": "FormatCells",
                "control": "date_type",
                "instruction": f"Trong danh sách Type, chọn {what}.",
            }
        )
    actions.append({"kind": "dialog", "dialog": "FormatCells", "control": "ok"})
    return actions


def _alignment_actions(
    changes: list[Change], starter: WorkbookSnapshot, solution: WorkbookSnapshot
) -> list[Json]:
    """Nút căn lề ở thẻ Home cho thuộc tính khác đề (bấm lại nút đang bật sẽ tắt nó, nên chỉ dẫn khi khác)."""
    change = next((c for c in changes if c.kind == ChangeKind.ALIGNMENT), None)
    if change is None or change.sheet not in solution.sheets or change.sheet not in starter.sheets:
        return []
    try:
        first = parse_range(change.range or "").top_left
    except AddressError:
        return []
    before = starter.sheets[change.sheet].cell(first).alignment
    after = solution.sheets[change.sheet].cell(first).alignment
    if after is None:
        return []
    wanted = [
        ALIGN_BUTTONS.get(("h", after.horizontal))
        if before is None or before.horizontal != after.horizontal
        else None,
        ALIGN_BUTTONS.get(("v", after.vertical))
        if before is None or before.vertical != after.vertical
        else None,
        ALIGN_BUTTONS["wrap"] if after.wrap_text and (before is None or not before.wrap_text) else None,
    ]
    return [
        {
            "kind": "ribbon",
            "tab": "TabHome",
            "control": control,
            "label": label,
            "instruction": f"Thẻ Home, nhóm Alignment: bấm {label}.",
        }
        for control, label in (item for item in wanted if item is not None)
    ]


FORMAT_DIALOG_KINDS = {ChangeKind.MERGED, ChangeKind.FONT, ChangeKind.FILL, ChangeKind.BORDER}
HORIZONTAL_NAMES = {
    "general": "General",
    "left": "Left (Indent)",
    "center": "Center",
    "right": "Right (Indent)",
    "fill": "Fill",
    "justify": "Justify",
    "centerContinuous": "Center Across Selection",
    "distributed": "Distributed (Indent)",
}
VERTICAL_NAMES = {
    "top": "Top",
    "center": "Center",
    "bottom": "Bottom",
    "justify": "Justify",
    "distributed": "Distributed",
}
# Màu chuẩn (Standard Colors) ở thẻ Fill của Format Cells
FILL_SWATCHES = {
    "#C00000": "fill_dark_red",
    "#FF0000": "fill_red",
    "#FFC000": "fill_orange",
    "#FFFF00": "fill_yellow",
    "#92D050": "fill_light_green",
    "#00B050": "fill_green",
    "#00B0F0": "fill_light_blue",
    "#0070C0": "fill_blue",
    "#002060": "fill_dark_blue",
    "#7030A0": "fill_purple",
}
BORDER_LINES = {"medium": "line_medium", "thick": "line_thick", "double": "line_double"}
BORDER_EDGES = {
    "top": ("border_top", "cạnh trên"),
    "bottom": ("border_bottom", "cạnh dưới"),
    "left": ("border_left", "cạnh trái"),
    "right": ("border_right", "cạnh phải"),
    "inside_h": ("border_inside_horizontal", "đường ngang bên trong"),
    "inside_v": ("border_inside_vertical", "đường dọc bên trong"),
}


def _format_actions(
    changes: list[Change], starter: WorkbookSnapshot, solution: WorkbookSnapshot
) -> list[Json]:
    """Vùng chỉ đổi căn lề: nút căn lề ở thẻ Home. Có gộp ô, phông chữ, màu nền hay đường viền: một lượt hộp
    thoại Format Cells (thẻ Alignment, Font, Border, Fill rồi OK). Gia sư dẫn từng điều khiển trong hộp thoại
    và biết điều khiển nào đã làm; trước đây chỉ có nút căn lề nên vùng chỉ gộp ô, kẻ viền, tô nền thì luồng
    chỉ còn "Chọn vùng", chọn xong gia sư đứng yên (bài 14) và các vùng sau không có Red Flag để dẫn tiếp."""
    if not FORMAT_DIALOG_KINDS & {change.kind for change in changes}:
        return _alignment_actions(changes, starter, solution)
    sheet = changes[0].sheet
    if sheet not in solution.sheets:
        return []
    after_sheet = solution.sheets[sheet]
    before_sheet = starter.sheets.get(sheet)
    items: list[Json] = []

    def dialog(control: str | None, instruction: str, tab: str | None = None) -> None:
        item = {"kind": "dialog", "dialog": "FormatCells"}
        items.append(
            item
            | ({"tab": tab} if tab else {})
            | ({"control": control} if control else {})
            | {"instruction": instruction}
        )

    def cell_of(kind: ChangeKind) -> tuple[Change, str] | None:
        change = next((c for c in changes if c.kind == kind and c.range), None)
        area = _parsed(change.range or "") if change else None
        return (change, area.top_left) if change and area else None

    found = cell_of(ChangeKind.ALIGNMENT)
    if found is not None:
        _, cell = found
        before = before_sheet.cell(cell).alignment if before_sheet else None
        after = after_sheet.cell(cell).alignment
        if after is not None:
            if (
                before is None or before.horizontal != after.horizontal
            ) and after.horizontal in HORIZONTAL_NAMES:
                name = HORIZONTAL_NAMES[after.horizontal]
                dialog("horizontal", f"Thẻ Alignment, ô Horizontal: chọn {name}.")
            if (before is None or before.vertical != after.vertical) and after.vertical in VERTICAL_NAMES:
                dialog("vertical", f"Thẻ Alignment, ô Vertical: chọn {VERTICAL_NAMES[after.vertical]}.")
            if after.wrap_text != (before.wrap_text if before else False):
                state = "Đánh dấu" if after.wrap_text else "Bỏ dấu"
                dialog("wrap_text", f"Thẻ Alignment: {state} Wrap text.")
    merge = next((c for c in changes if c.kind == ChangeKind.MERGED), None)
    if merge is not None:
        state = "Bỏ dấu" if merge.after == "bỏ gộp" else "Đánh dấu"
        dialog("merge_cells", f"Thẻ Alignment: {state} Merge cells.")
    found = cell_of(ChangeKind.FONT)
    if found is not None:
        _, cell = found
        before_font = before_sheet.cell(cell).font if before_sheet else None
        font = after_sheet.cell(cell).font
        if font is not None:
            if before_font is None or before_font.name != font.name:
                dialog("font_name", f"Thẻ Font, ô Font: chọn {font.name}.")
            style = {(False, False): "Regular", (True, False): "Bold", (False, True): "Italic"}.get(
                (font.bold, font.italic), "Bold Italic"
            )
            if before_font is None or (before_font.bold, before_font.italic) != (font.bold, font.italic):
                dialog("font_style", f"Thẻ Font, ô Font style: chọn {style}.")
            if before_font is None or before_font.size != font.size:
                dialog("font_size", f"Thẻ Font, ô Size: chọn {font.size:g}.")
            if font.underline != (before_font.underline if before_font else False):
                dialog("underline", f"Thẻ Font, ô Underline: chọn {'Single' if font.underline else 'None'}.")
            if before_font is not None and before_font.color != font.color:
                dialog("font_color", f"Thẻ Font, ô Color: chọn màu {font.color}.")
    border = next((c for c in changes if c.kind == ChangeKind.BORDER and c.range), None)
    if border is not None:
        _border_items(after_sheet, border.range or "", dialog)
    found = cell_of(ChangeKind.FILL)
    if found is not None:
        _, cell = found
        color = (after_sheet.cell(cell).fill or FillInfo(None)).color
        if color is None:
            dialog("fill_no_color", "Thẻ Fill: chọn No Color.")
        elif color.upper() in FILL_SWATCHES:
            dialog(FILL_SWATCHES[color.upper()], f"Thẻ Fill: chọn ô màu {color}.")
        else:
            red, green, blue = (int(color[i : i + 2], 16) for i in (1, 3, 5))
            dialog(
                "fill_more_colors",
                f"Thẻ Fill: bấm More Colors…, thẻ Custom gõ Red {red}, Green {green}, Blue {blue}"
                f" (màu {color}), OK.",
            )
    if not items:
        return _alignment_actions(changes, starter, solution)
    single = _single_button(items, merge, after_sheet, changes)
    if single is not None:
        return [single]
    opener = {
        "kind": "ribbon",
        "tab": "TabHome",
        "control": "FormatCellsNumberDialog",
        "label": "nút mở rộng ở góc nhóm Number",
        "instruction": "Thẻ Home, bấm nút mở rộng ở góc nhóm Number (hoặc Ctrl+1) để mở hộp thoại"
        " Format Cells.",
    }
    ok = {"kind": "dialog", "dialog": "FormatCells", "control": "ok"}
    return [opener, *items, ok]


def _home(control: str, label: str, instruction: str) -> Json:
    return {
        "kind": "ribbon",
        "tab": "TabHome",
        "control": control,
        "label": label,
        "instruction": instruction,
    }


def _single_button(
    items: list[Json], merge: Change | None, sheet: SheetSnapshot, changes: list[Change]
) -> Json | None:
    """Vùng chỉ cần một việc làm được bằng một nút thẻ Home (gộp ô, tô nền, in đậm, một kiểu viền có sẵn trong
    menu Borders…): dẫn nút đó thay cho cả lượt hộp thoại Format Cells (luồng ngắn, bài nhiều vùng như bài 14
    không vượt số bước tối đa). Nhiều việc thì vẫn dùng hộp thoại: Desktop dẫn lần lượt từng điều khiển."""
    controls = [item.get("control") for item in items]
    if controls == ["merge_cells"] and merge is not None:
        return _merge_button(merge)
    if len(items) == 1 and str(controls[0]).startswith("fill_"):
        cell = _first_cell(changes, ChangeKind.FILL)
        color = (sheet.cell(cell).fill or FillInfo(None)).color if cell else None
        what = f"chọn màu {color}" if color else "chọn No Fill"
        return _home("CellFillColorPicker", "Fill Color", f"Thẻ Home, bấm mũi tên cạnh Fill Color, {what}.")
    if controls == ["font_style"] and items[0]["instruction"].endswith(("chọn Bold.", "chọn Regular.")):
        state = "bật" if items[0]["instruction"].endswith("chọn Bold.") else "tắt"
        return _home("Bold", "In đậm (B)", f"Thẻ Home, nhóm Font: bấm In đậm (B) để {state}.")
    border = {
        ("preset_outline",): ("BorderOutside", "Outside Borders"),
        ("preset_outline", "preset_inside"): ("BordersAll", "All Borders"),
        ("border_top",): ("BorderTopNoToggle", "Top Border"),
        ("border_bottom",): ("BorderBottomNoToggle", "Bottom Border"),
        ("border_left",): ("BorderLeftNoToggle", "Left Border"),
        ("border_right",): ("BorderRightNoToggle", "Right Border"),
        ("border_top", "border_bottom"): ("BorderTopAndBottom", "Top and Bottom Border"),
    }.get(tuple(controls))
    if border is not None:
        control, name = border
        return _home(control, name, f"Thẻ Home, nhóm Font: bấm mũi tên cạnh Borders, chọn {name}.")
    return None


def _first_cell(changes: list[Change], kind: ChangeKind) -> str | None:
    change = next((c for c in changes if c.kind == kind and c.range), None)
    area = _parsed(change.range or "") if change else None
    return area.top_left if area else None


def _merge_button(merge: Change) -> Json:
    """Vùng chỉ cần gộp (hoặc bỏ gộp): một nút trong menu Merge & Center, không cần cả lượt hộp thoại. Merge
    Cells giữ căn lề như đáp án (Merge & Center sẽ căn giữa)."""
    control, name = (
        ("UnmergeCells", "Unmerge Cells") if merge.after == "bỏ gộp" else ("MergeCells", "Merge Cells")
    )
    return {
        "kind": "ribbon",
        "tab": "TabHome",
        "control": control,
        "label": name,
        "instruction": f"Thẻ Home, nhóm Alignment: bấm mũi tên cạnh Merge & Center, chọn {name}.",
    }


def _border_items(sheet: SheetSnapshot, address: str, dialog: Any) -> None:
    """Thẻ Border: kiểu nét (nét mảnh là mặc định), nút Outline/Inside khi đủ cả khung/đủ bên trong, không thì
    từng cạnh. Cạnh kẻ một phần (chỗ có chỗ không) không bấm được một nút: lời dẫn chung cho thẻ Border."""
    area = _parsed(address)
    if area is None:
        return
    sides = _border_sides(sheet, area)
    styles = {style for style in sides.values() if style}
    if "mixed" in styles or len(styles) > 1:
        dialog(None, "Thẻ Border: kẻ đúng các cạnh như đáp án (chọn kiểu nét rồi bấm từng cạnh).", "border")
        return
    if not styles:
        return
    (style,) = styles
    if style in BORDER_LINES:
        dialog(BORDER_LINES[style], f"Thẻ Border, khung Style: chọn nét {style}.")
    outline = all(sides[side] for side in ("top", "bottom", "left", "right"))
    if outline:
        dialog("preset_outline", "Thẻ Border: bấm Outline (khung ngoài).")
    inside = [side for side in ("inside_h", "inside_v") if side in sides]
    if inside and all(sides[side] for side in inside):
        dialog("preset_inside", "Thẻ Border: bấm Inside (đường bên trong).")
        inside = []
    for side in [*([] if outline else ["top", "bottom", "left", "right"]), *inside]:
        if sides.get(side):
            control, name = BORDER_EDGES[side]
            dialog(control, f"Thẻ Border: bấm {name}.")


def _border_sides(sheet: SheetSnapshot, area: CellRange) -> dict[str, str | None]:
    """Kiểu nét chung của từng cạnh ngoài và các đường bên trong vùng (None: không có, "mixed": chỗ có chỗ
    không hoặc khác nét); cạnh giữa hai ô có thể lưu ở ô bên này hay bên kia. Đường bên trong ô gộp không
    tính (Excel không vẽ)."""
    merged = [rng for text in sheet.merged if (rng := _parsed(text)) is not None]

    def style(col: int, row: int, side: str) -> str | None:
        own = getattr(sheet.cell(cell_address(col, row)).border or BorderInfo(), side)
        dc, dr = {"top": (0, -1), "bottom": (0, 1), "left": (-1, 0), "right": (1, 0)}[side]
        if col + dc < 1 or row + dr < 1:
            return own
        other = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}[side]
        return own or getattr(sheet.cell(cell_address(col + dc, row + dr)).border or BorderInfo(), other)

    def same_merge(a: tuple[int, int], b: tuple[int, int]) -> bool:
        return any(rng.contains_cell(*a) and rng.contains_cell(*b) for rng in merged)

    def common(values: list[str | None]) -> str | None:
        return values[0] if len(set(values)) == 1 else "mixed"

    cols, rows = list(area.cols()), list(area.rows())
    out = {
        "top": common([style(col, area.min_row, "top") for col in cols]),
        "bottom": common([style(col, area.max_row, "bottom") for col in cols]),
        "left": common([style(area.min_col, row, "left") for row in rows]),
        "right": common([style(area.max_col, row, "right") for row in rows]),
    }
    inside_v = [
        style(col, row, "right")
        for row in rows
        for col in cols[:-1]
        if not same_merge((col, row), (col + 1, row))
    ]
    inside_h = [
        style(col, row, "bottom")
        for row in rows[:-1]
        for col in cols
        if not same_merge((col, row), (col, row + 1))
    ]
    if inside_v:
        out["inside_v"] = common(inside_v)
    if inside_h:
        out["inside_h"] = common(inside_h)
    return out


def _layout_actions(changes: list[Change]) -> list[Json]:
    """Đổi chiều cao dòng / độ rộng cột: thẻ Home → Format → Row Height / Column Width, gõ số đo."""
    change = changes[0]
    if change.kind not in {ChangeKind.ROW_HEIGHT, ChangeKind.COL_WIDTH}:
        return []
    row = change.kind == ChangeKind.ROW_HEIGHT
    control, name = ("RowHeight", "Row Height") if row else ("ColumnWidth", "Column Width")
    return [
        {
            "kind": "ribbon",
            "tab": "TabHome",
            "control": "FormatCellsMenu",
            "label": "nút Format ở nhóm Cells",
            "instruction": "Thẻ Home, nhóm Cells: bấm Format.",
        },
        {
            "kind": "ribbon",
            "tab": "TabHome",
            "control": control,
            "label": name,
            "instruction": f"Chọn {name}, gõ {change.after} rồi bấm OK.",
        },
    ]


def _feedback(task: Task, sheet: str | None, units: list[_Unit], solution: WorkbookSnapshot) -> list[Json]:
    """Phản hồi theo mã lỗi cho lỗi hay gặp: lỡ gõ trước khi định dạng, mất số 0 đầu, ngày gõ sai thứ tự
    ngày/tháng của máy, thiếu hay sai nét đường viền."""
    if task == Task.FORMAT and any(check["type"] == "border" for unit in units for check in unit.checks):
        # Không có phản hồi thì học viên chỉ thấy "chưa đạt" mà không biết còn thiếu đường viền
        return [
            {
                "code": "missing_border",
                "message": "Còn thiếu đường viền như đáp án ở các ô được báo: chọn lại vùng rồi kẻ viền (thẻ"
                " Home, nút Borders).",
            },
            {
                "code": "wrong_border_style",
                "message": "Đường viền chưa đúng kiểu nét như đáp án: chọn lại vùng, mở Format Cells, thẻ"
                " Border, chọn đúng kiểu nét rồi kẻ lại.",
            },
        ]
    if task == Task.TYPE:
        found = [
            {
                "code": "wrong_category",
                "message": "Chưa đúng loại định dạng: mở lại Format Cells và chọn đúng loại. "
                "Nếu đã lỡ gõ dữ liệu "
                "trước khi định dạng, xóa các ô đó (phím Delete), định dạng xong rồi mới gõ.",
            }
        ]
        if any(check.get("match_solution") for unit in units for check in unit.checks):
            found.append(
                {
                    "code": "wrong_unit",
                    "message": "Số đã hiện nhưng ký hiệu tiền hoặc chữ đơn vị chưa giống mẫu: mở lại Format"
                    " Cells rồi xem lại ký hiệu, chữ và vị trí của nó so với số.",
                }
            )
        return found
    if task != Task.DATA or sheet not in solution.sheets:
        return []
    if _all_answers(units):
        message = "Còn ô chưa có câu trả lời: xóa chữ có sẵn ở ô được báo rồi viết câu trả lời của bạn."
        return [{"code": "not_answered", "message": message}]
    values = []
    for unit in units:
        try:
            values += [solution.sheets[sheet].cell(a).value for a in parse_range(unit.address).cells()]
        except AddressError:
            continue
    tips = []
    if any(isinstance(v, str) and LEADING_ZERO.match(v) for v in values):
        tips.append(
            "Nếu số 0 ở đầu bị mất, ô chưa được định dạng Text trước khi gõ: "
            "xóa ô, định dạng Text rồi gõ lại."
        )
    if any(isinstance(v, datetime) for v in values):
        tips.append(
            "Ngày gõ đúng thứ tự ngày/tháng của máy sẽ tự căn phải; nằm bên trái là Excel hiểu thành chữ."
        )
    message = " ".join(["Giá trị chưa khớp ở các ô được báo.", *tips])
    out = [{"code": "wrong_value", "message": message}]
    if tips:
        out.append(
            {"code": "stored_as_text", "message": " ".join(["Số hoặc ngày đang lưu dạng chữ.", *tips])}
        )
    return out


def _target(
    address: str,
    kind: ChangeKind,
    solution: WorkbookSnapshot,
    sheet: str | None,
    starter: WorkbookSnapshot | None = None,
) -> tuple[str, str]:
    """Ô làm bài và nhãn của một thay đổi: dải dòng "4:7" → "A4:A7" (“dòng 4:7”), dải cột "D:E" → "D1:E1"
    (“cột D:E”), vùng một cột có tiêu đề → nhãn “cột Thành tiền”."""
    if kind in {ChangeKind.ROW_HIDDEN, ChangeKind.ROW_HEIGHT}:
        first, _, last = address.partition(":")
        return f"A{first}:A{last or first}", f"dòng {_span(address)}"
    if kind in {ChangeKind.COL_HIDDEN, ChangeKind.COL_WIDTH}:
        first, _, last = address.partition(":")
        return f"{first}1:{last or first}1", f"cột {_span(address)}"
    try:
        return address, _column_label(solution, sheet, parse_range(address), starter)
    except AddressError:
        return address, ""


def _span(address: str) -> str:
    """Dải dòng/cột để ghi vào lời: "6:6" → "6", "B:AE" giữ nguyên."""
    first, _, last = address.partition(":")
    return first if last in ("", first) else address


def _layout_title(changes: list[Change]) -> str:
    kinds = {change.kind for change in changes}
    if kinds == {ChangeKind.ROW_HEIGHT}:
        return "Đổi chiều cao dòng"
    if kinds == {ChangeKind.COL_WIDTH}:
        return "Đổi độ rộng cột"
    if kinds <= {ChangeKind.ROW_HIDDEN, ChangeKind.COL_HIDDEN}:
        return "Ẩn, hiện dòng/cột"
    return "Ẩn, đổi kích thước dòng/cột"


def _layout_text(changes: list[Change]) -> str:
    """Các dòng (cột) đổi giống nhau gom vào một ý: "Đổi chiều cao dòng 17, 18, 19 thành 15."."""
    groups: dict[str, list[str]] = {}
    for change in changes:
        axis = "dòng" if change.kind in {ChangeKind.ROW_HIDDEN, ChangeKind.ROW_HEIGHT} else "cột"
        if change.kind in {ChangeKind.ROW_HIDDEN, ChangeKind.COL_HIDDEN}:
            pattern = f"{'ẩn' if change.after == 'ẩn' else 'hiện'} {axis} {{}}"
        else:
            size = "chiều cao" if axis == "dòng" else "độ rộng"
            pattern = f"đổi {size} {axis} {{}} thành {change.after}"
        groups.setdefault(pattern, []).append(_span(change.range or ""))
    text = "; ".join(pattern.format(_list(spans)) for pattern, spans in groups.items())
    return text[:1].upper() + text[1:] + "."


def _row_label(sheet: SheetSnapshot, area: CellRange) -> str:
    """Chữ gần nhất bên trái ô kết quả đứng riêng ("Thuế GTGT", "Tổng cộng")."""
    if area.size > 1:
        return ""
    for col in range(area.min_col - 1, 0, -1):
        value = sheet.cell(cell_address(col, area.min_row)).value
        if isinstance(value, str) and value.strip():
            text = " ".join(value.split()).rstrip(":").strip()
            return f"“{text}”" if text and len(text) <= MAX_LABEL else ""
    return ""


def _formula_step(ids: _Ids, change: Change, checks: list[Json], solution: WorkbookSnapshot) -> Json:
    """Một vùng công thức: nhập ở ô đầu rồi sao chép (vùng có cùng công thức R1C1), không thì nhập từng ô."""
    address = change.range or "A1"
    area = parse_range(address)
    first = area.top_left
    sheet = solution.sheets[change.sheet]
    formula = restore_names(sheet.cell(first).formula or "", defined_words(solution))
    # Cùng công thức R1C1 là sao chép từ ô đầu, kể cả công thức không hàm (=B12+1 xuống B13:B15): trước đây
    # chỉ dựa vào điều kiện formula_consistent (chỉ suy ra khi có hàm) nên bài 14 chỉ dẫn "Chọn vùng" rồi đứng
    copied = area.size > 1 and _copied(sheet, area)
    # Mặc định kiểm mức 1–2 (đúng hàm, sao chép đồng nhất) và giá trị; mức 3 (đúng từng tham số) chặt hơn,
    # giảng viên thêm bằng "Lấy từ đáp án" khi muốn. Không so được giá trị (SUBTOTAL trên bảng có lọc) thì
    # tham số là bằng chứng duy nhất cho biết công thức tính đúng vùng, nên giữ mức 3
    strict = not any(check["type"] == "value_equals" for check in checks) or bool(
        names_used(formula, solution.names or {})  # bài dùng tên vùng: chọn thẳng vùng cũng ra đúng giá trị
    )
    criteria = [check for check in checks if strict or check["type"] != "formula_arguments"]
    base = next((check for check in criteria if check["type"] == "is_formula"), None)
    if copied and base and not any(check["type"] == "formula_consistent" for check in criteria):
        criteria.append(
            {**base, "type": "formula_consistent", "description": "Sao chép công thức đồng nhất."}
        )
    name = next((c["functions"][0] for c in checks if c["type"] == "formula_uses_function"), None)
    label = _column_label(solution, change.sheet, area)
    if area.size == 1 and header_row(sheet, area) != area.min_row - 1:
        # Ô tổng nằm giữa bảng: tên nhóm bên trái ("Thiết bị văn phòng") rõ hơn tên cột
        label = _row_label(sheet, area) or label
    where = label or _row_label(sheet, area) or ("ô được khoanh" if area.size == 1 else "vùng được khoanh")
    using = f" bằng hàm {name}" if name else ""
    title = f"Tính {where}{using}"
    blocks: list[Json] = []
    if formula and (area.size == 1 or copied):
        first_label = {"label": f"ô đầu {label}"} if label and copied else {}
        fields = formula_fields(formula)
        notes = _argument_notes(solution, change.sheet, area, formula) if label else {}
        blocks.append(
            {"id": ids.block(), "kind": "formula", "sheet": change.sheet, "range": first, **first_label}
            | fields
            | ({"argument_notes": notes} if notes else {})
        )
    else:
        blocks.append(_range_block(ids, change.sheet, address, label))
    if copied:
        fill: Json = {"id": ids.block(), "kind": "fill", "sheet": change.sheet, "from": first}
        blocks.append(fill | {"range": _rest(area), **({"label": label} if label else {})})
        text = f"Tính {where}{using}: nhập công thức ở ô đầu rồi sao chép cho các ô còn lại."
    elif area.size > 1:
        text = f"Tính {where}{using}: nhập công thức cho từng ô."
    else:
        text = f"Tính {where}{using}."
    step = _step(ids, Task.FORMULA, title, text, blocks, criteria)
    step["hints"] = formula_hints(name is not None)
    feedback = _formula_feedback(criteria, name, formula)
    if feedback:
        step["feedback"] = feedback
    return step


def _copied(sheet: SheetSnapshot, area: CellRange) -> bool:
    """Mọi ô của vùng có công thức và cùng công thức R1C1 (sao chép từ ô đầu)."""
    shapes = {cell.formula_r1c1 if cell.formula else None for _, cell in sheet.iter_cells(area)}
    return len(shapes) == 1 and None not in shapes


def _argument_notes(solution: WorkbookSnapshot, sheet: str, area: CellRange, formula: str) -> Json:
    """Ý nghĩa tham số theo tiêu đề cột (T7.7): ô, vùng cùng dòng với vùng nhận công thức lấy tiêu đề ở dòng
    tiêu đề của vùng đó ("C4" → "cột Đơn giá", "C9:E9" → "cột Số lượng đến Phí"). Tham số cố định bằng $ (bảng
    tra, ô hằng số) hay ở dòng khác thì không đoán: AI soạn hay giảng viên viết thêm."""
    notes: Json = {}
    for argument in formula_arguments(formula):
        if "!" in argument or "$" in argument:
            continue
        try:
            ref = parse_range(argument.replace("$", ""))
        except AddressError:
            continue  # giá trị gõ thẳng (2, ">=5"...)
        if not area.min_row <= ref.min_row <= ref.max_row <= area.max_row:
            continue
        names = [
            _header(solution, sheet, col, area.min_row - 1) for col in range(ref.min_col, ref.max_col + 1)
        ]
        label = _columns_label(names)
        if label:
            notes[argument] = label
    return notes


def _formula_feedback(criteria: list[Json], name: str | None, formula: str) -> list[Json]:
    """Phản hồi theo mã lỗi cho lỗi cách làm hay gặp ở bước công thức: gõ cứng kết quả, cộng từng ô thay vì
    dùng hàm, không dùng hàm yêu cầu, sao chép lệch (thiếu $). Desktop chỉ nêu các lỗi này qua phản hồi."""
    types = {check["type"] for check in criteria}
    # Cộng từng ô bằng dấu + chỉ là cách làm thay cho hàm tổng hợp (SUM, AVERAGE...), như điều kiện chấm
    operator_banned = name in AGGREGATE_FUNCTIONS and any(
        check.get("forbid_operator_only", True)
        for check in criteria
        if check["type"] == "formula_uses_function"
    )
    out: list[Json] = []
    if "is_formula" in types:
        using = f" dùng hàm {name}" if name else ""
        out.append(
            {
                "code": "hardcoded_value",
                "message": f"Ô đang chứa số gõ tay: xóa đi rồi nhập công thức (bắt đầu bằng dấu =){using}.",
            }
        )
    if name and "formula_uses_function" in types:
        out.append(
            {
                "code": "missing_function",
                "message": f"Công thức chưa dùng hàm {name}: nhập lại bằng hàm {name}.",
            }
        )
        if operator_banned:
            out.append(
                {
                    "code": "used_operator_instead",
                    "message": f"Đề yêu cầu dùng hàm {name}, không cộng từng ô bằng dấu +.",
                }
            )
    if "formula_consistent" in types:
        out.append(
            {
                "code": "inconsistent_formula",
                "message": "Các ô chưa cùng một công thức: sửa ô đầu cho đúng rồi sao chép xuống cả vùng.",
            }
        )
        if "$" in formula:
            out.append(
                {
                    "code": "absolute_reference",
                    "message": "Vùng cố định cần dấu $ (bấm F4 khi chọn vùng) để sao chép không bị lệch.",
                }
            )
    return out


def _rest(area: CellRange) -> str:
    """Vùng sao chép tới: phần còn lại của một cột hoặc một dòng; vùng nhiều cột nhiều dòng thì cả vùng."""
    if area.width == 1:
        return str(CellRange(area.min_col, area.min_row + 1, area.max_col, area.max_row))
    if area.height == 1:
        return str(CellRange(area.min_col + 1, area.min_row, area.max_col, area.max_row))
    return str(area)


def _replace_step(ids: _Ids, rep: Replacement, starter: WorkbookSnapshot, solution: WorkbookSnapshot) -> Json:
    """Bước Tìm và thay thế (Ctrl+H) trên một cột dữ liệu."""
    label = _column_label(solution, rep.sheet, parse_range(rep.area), starter)
    base_title = f"Thay “{rep.old}” thành “{rep.new}”"
    full_title = f"{base_title} ở {label}"
    title = full_title if label and len(full_title) <= MAX_TITLE else base_title
    where = label or "vùng được khoanh"
    text = f"Tìm và thay thế “{rep.old}” thành “{rep.new}” trong {where} bằng Replace (Ctrl+H)."
    case_note = "Đánh dấu Match case." if rep.match_case else "Không đánh dấu Match case."
    press = (
        "Bấm Replace All."
        if rep.everywhere
        else "Bấm Find Next để xem từng ô, chỉ bấm Replace ở ô đúng yêu cầu."
    )
    replace_note = (
        f"Chọn Replace (hoặc Ctrl+H). Find what gõ {rep.old}, Replace with gõ {rep.new}. {case_note} {press}"
    )
    blocks = [
        _range_block(ids, rep.sheet, rep.area, label),
        {
            "id": ids.block(),
            "kind": "ribbon",
            "tab": "TabHome",
            "control": "SelectMenuExcel",
            "label": "Find & Select",
            "instruction": "Thẻ Home, nhóm Editing: bấm Find & Select.",
        },
        {
            "id": ids.block(),
            "kind": "ribbon",
            "tab": "TabHome",
            "control": "ReplaceDialog",
            "label": "Replace",
            "instruction": replace_note[:MAX_TEXT],
        },
    ]
    check: Json = {
        "type": "value_equals",
        "sheet": rep.sheet,
        "range": rep.area,
        "expected": {"from": "solution"},
    }
    step = _step(ids, Task.DATA, title, text[:MAX_TEXT], blocks, [check])
    step["hints"] = replace_hints(rep.old, rep.new)
    step["feedback"] = [
        {
            "code": "wrong_value",
            "message": (
                "Có ô chưa được thay, hoặc thay nhầm ô khác: hoàn tác (Ctrl+Z) rồi làm lại"
                " bằng Find Next và Replace từng ô."
            ),
        }
    ]
    return step


def _sort_step(ids: _Ids, sheet: str, check: Json) -> Json:
    key, descending = check["key_column"], check["order"] == "desc"
    order = "giảm dần" if descending else "tăng dần"
    text = f"Sắp xếp cả bảng theo cột {key} {order}, mỗi dòng dữ liệu vẫn giữ nguyên nội dung."
    ribbon = {
        "id": ids.block(),
        "kind": "ribbon",
        "tab": "TabData",
        "control": "SortDialog",
        "label": "nút Sort",
        "instruction": "Thẻ Data, nhóm Sort & Filter: bấm Sort để mở hộp thoại.",
    }
    choices = [
        ("sort_by", f"Ở ô Sort by, chọn cột {key}."),
        ("order", f"Ở ô Order, chọn thứ tự {order}."),
        ("ok", "Bấm OK để sắp xếp."),
    ]
    dialog = [
        {
            "id": ids.block(),
            "kind": "dialog",
            "dialog": "Sort",
            "control": control,
            "instruction": instruction,
        }
        for control, instruction in choices
    ]
    blocks = [_range_block(ids, sheet, check["range"], "cả bảng, gồm dòng tiêu đề"), ribbon, *dialog]
    step = _step(ids, Task.SORT, f"Sắp xếp theo {key} {order}", text, blocks, [check])
    step["hints"] = sort_hints(key, descending)
    step["feedback"] = [
        {
            "code": "not_sorted",
            "message": f"Bảng chưa được sắp xếp theo cột {key}. Mở lại Sort và chọn cột này.",
        },
        {"code": "wrong_order", "message": f"Đúng cột rồi nhưng ngược chiều: đề yêu cầu {order}."},
        {
            "code": "rows_broken",
            "message": "Dữ liệu các dòng đã bị lẫn vì chỉ sắp xếp một phần bảng. Nhấn Ctrl+Z để quay lại,"
            " chọn cả bảng rồi sắp xếp.",
        },
    ]
    return step


def _structure_step(ids: _Ids, sheet: str | None, item: StructureStep) -> Json:
    """Chèn, xóa dòng/cột: chọn đúng số dòng/cột, thẻ Home → Insert hoặc Delete → mục Sheet Rows/Columns."""
    axis = "cột" if item.is_col else "dòng"
    lines = "Columns" if item.is_col else "Rows"
    how_many = f"{item.count} " if item.count > 1 else ""
    # Các nút bấm lần lượt trên thẻ Home, nhóm Cells: (mã nút, tên nút trên Excel)
    if item.action == "insert":
        first = item.operation["lines"][0]
        side = "bên trái" if item.is_col else "phía trên"
        title = f"Chèn {how_many}{axis} vào trước {axis} {first}"
        text = f"Chèn {item.count} {axis} trống vào {side} {axis} {first}."
        buttons = [("InsertCellstMenu", "Insert"), (f"Sheet{lines}Insert", f"Insert Sheet {lines}")]
    elif item.action == "delete":
        title = f"Xóa {item.label}"
        text = f"Xóa hẳn {item.label} khỏi bảng (không chỉ xóa nội dung)."
        buttons = [
            ("TableDeleteRowsAndColumnsMenu", "Delete"),
            (f"Sheet{lines}Delete", f"Delete Sheet {lines}"),
        ]
    else:
        hide = item.action == "hide"
        title = f"{'Ẩn' if hide else 'Hiện lại'} {item.label}"
        text = f"{title}{' (không xóa dữ liệu)' if hide else ''}."
        word = "Hide" if hide else "Unhide"
        buttons = [
            ("FormatCellsMenu", "Format"),
            ("HideAndUnhideMenu", "Hide & Unhide"),
            (f"{lines}{word}", f"{word} {lines}"),
        ]
    blocks = [_range_block(ids, sheet, item.target, item.label)]
    for number, (control, name) in enumerate(buttons):
        instruction = f"Thẻ Home, nhóm Cells: bấm nút {name}." if number == 0 else f"Trong menu, chọn {name}."
        blocks.append(
            {
                "id": ids.block(),
                "kind": "ribbon",
                "tab": "TabHome",
                "control": control,
                "label": f"nút {name} ở nhóm Cells" if number == 0 else name,
                "instruction": instruction,
            }
        )
    blocks.append({"id": ids.block(), "kind": "operation", **item.operation})
    step = _step(ids, Task.STRUCTURE, title, text, blocks, list(item.checks))
    step["hints"] = structure_hints(item.action, item.is_col)
    return step


def _visible_values(check: Json, sheet: SheetSnapshot | None) -> list[str]:
    """Các giá trị còn hiện ở cột đang lọc, dùng khi không đọc được tiêu chí lọc (lọc theo nhóm ngày)."""
    if sheet is None:
        return []
    table = parse_range(check["range"])
    header = normalize_header(check["column"])
    for col in range(table.min_col, table.max_col + 1):
        if normalize_header(sheet.cell(cell_address(col, table.min_row)).value) != header:
            continue
        rows = (r for r in range(table.min_row + 1, table.max_row + 1) if not sheet.is_row_hidden(r))
        values = [sheet.cell(cell_address(col, row)).value for row in rows]
        shown = [
            v.strftime("%d/%m/%Y") if isinstance(v, datetime) else str(v) for v in values if v is not None
        ]
        return list(dict.fromkeys(shown))
    return []


def _name_step(ids: _Ids, change: Change, checks: list[Json]) -> Json:
    """Đặt tên mới ở Hộp Tên (cách ngắn nhất); sửa vùng, xóa tên phải qua Name Manager."""
    name = checks[0]["name"]
    area = change.range or "A1"
    label = f"vùng của tên {name}"
    if not change.before:
        box: Json = {
            "id": ids.block(),
            "kind": "ribbon",
            "control": "NameBox",
            "label": "Hộp Tên",
            "observe": True,
            "instruction": f"Bấm vào Hộp Tên ở bên trái thanh công thức, gõ {name} rồi nhấn Enter.",
        }
        text = f"Đặt tên {name} cho vùng được khoanh."
        blocks = [_range_block(ids, change.sheet, area, label), box]
        return _step(ids, Task.NAME, f"Đặt tên vùng {name}", text, blocks, checks)
    if change.after:
        todo = f"bấm vào tên {name}, sửa ô Refers to cho đúng vùng được khoanh, bấm dấu tích rồi bấm Close"
        title, text = f"Sửa vùng của tên {name}", f"Sửa tên {name} để trỏ đúng vùng được khoanh."
    else:
        todo = f"bấm vào tên {name}, bấm Delete rồi bấm Close"
        title, text = f"Xóa tên vùng {name}", f"Xóa tên {name} bằng Name Manager."
    manager: Json = {
        "id": ids.block(),
        "kind": "ribbon",
        "tab": "TabFormulas",
        "control": "NameManager",
        "label": "Name Manager",
        "instruction": f"Thẻ Formulas, bấm Name Manager. Trong hộp thoại, {todo}.",
    }
    return _step(
        ids,
        Task.NAME,
        title,
        text,
        [_range_block(ids, change.sheet, area, label, in_guide=False), manager],
        checks,
    )


def _filter_step(ids: _Ids, sheet: str | None, checks: list[Json], solution: WorkbookSnapshot) -> Json:
    filters = [check for check in checks if check["type"] == "autofilter"]
    area = filters[0]["range"] if filters else "A1"
    conditions = []
    for check in filters:
        if "column" not in check:
            continue
        values = check.get("criteria") or _visible_values(check, solution.sheets.get(sheet or ""))
        few = 0 < len(values) <= MAX_FILTER_VALUES
        conditions.append(_filter_condition(check["column"], values) if few else check["column"])
    text = "Bật lọc cho bảng" + (f" rồi chỉ hiện {'; '.join(conditions)}." if conditions else ".")
    columns = ", ".join(dict.fromkeys(check["column"] for check in filters if "column" in check))
    then = f" Sau đó bấm mũi tên ở cột {columns} và chọn đúng phần cần hiện." if columns else ""
    # Chỉ có "Chọn vùng" thì chọn xong gia sư đứng yên (THVP02 Bài 15)
    button: Json = {
        "id": ids.block(),
        "kind": "ribbon",
        "tab": "TabData",
        "control": "Filter",
        "label": "Filter",
        "instruction": f"Thẻ Data, bấm Filter để hiện mũi tên ở dòng tiêu đề.{then}",
    }
    return _step(ids, Task.FILTER, "Lọc dữ liệu", text, [_range_block(ids, sheet, area), button], checks)


def _filter_condition(column: str, values: list[Any]) -> str:
    """Lời cho một điều kiện lọc: ký tự thay thế của Excel (*Đường*) viết thành chữ."""
    texts = [str(value) for value in values]
    if len(texts) == 1 and "*" in texts[0]:
        word = texts[0].strip("*")
        starts, ends = texts[0].startswith("*"), texts[0].endswith("*")
        if word and "*" not in word:
            how = "có chứa" if starts and ends else ("kết thúc bằng" if starts else "bắt đầu bằng")
            return f"{column} {how} “{word}”"
    return f"{column} = {', '.join(texts)}"


def _chart_step(ids: _Ids, sheet: str | None, checks: list[Json], solution: WorkbookSnapshot) -> Json:
    """Vùng làm bài là vùng dữ liệu (nhãn, giá trị) của các biểu đồ trên chính trang tính đó."""
    chart = next(iter(checks), {})
    charts = solution.sheets[sheet].charts if sheet in solution.sheets else ()
    refs = []
    for info in charts:
        for series in info.series:
            for reference in (series.categories_ref, series.values_ref):
                if reference:
                    where, address = split_sheet_reference(reference)
                    if where in {None, sheet}:
                        refs.append(address)
    area = _union(refs) or "A1"
    kinds = [CHART_NAMES.get(kind, kind) for kind in chart.get("chart_types", [])]
    title = f"Vẽ biểu đồ {kinds[0]}" if kinds else "Vẽ biểu đồ"
    text = f"{title} từ vùng dữ liệu được khoanh"
    if chart.get("title_contains"):
        text += f", tiêu đề “{chart['title_contains']}”"
    return _step(ids, Task.CHART, title, text + ".", [_range_block(ids, sheet, area)], checks)


def _union(addresses: list[str]) -> str | None:
    try:
        areas = [parse_area(address) for address in addresses]
    except AddressError:
        return None
    if not areas:
        return None
    box = areas[0]
    for area in areas[1:]:
        box = box.union(area)
    return str(box)


def _table_step(ids: _Ids, sheet: str | None, change: Change, check: Json) -> Json:
    """Một việc trên Excel Table: tạo (Insert → Table), chuyển về vùng thường, hoặc đặt tên, dòng tổng, kiểu ở
    thẻ Table Design (thẻ chỉ hiện khi đang chọn một ô trong bảng)."""
    area = check["range"]
    design = {"kind": "ribbon", "tab": "TabTableToolsDesignExcel"}

    def dialog(control: str, note: str) -> Json:
        return {
            "id": ids.block(),
            "kind": "dialog",
            "dialog": "CreateTable",
            "control": control,
            "instruction": note,
        }

    if check.get("exists") is False:
        text = f"Chuyển bảng ở {area} từ Table về vùng dữ liệu thường, giữ nguyên dữ liệu."
        blocks = [
            _range_block(ids, sheet, area, "bảng cần chuyển về vùng thường"),
            {
                "id": ids.block(),
                **design,
                "control": "TableConvertToRange",
                "label": "Convert to Range",
                "instruction": "Thẻ Table Design, nhóm Tools: bấm Convert to Range rồi bấm Yes.",
            },
        ]
        return _step(ids, Task.TABLE, "Chuyển Table về vùng thường", text, blocks, [check])
    fields = check.keys() & {"name", "totals_row", "style"}
    if not fields:
        text = "Chuyển vùng dữ liệu được khoanh thành Excel Table, dòng đầu của vùng là dòng tiêu đề."
        blocks = [
            _range_block(ids, sheet, area, "vùng dữ liệu, kể cả dòng tiêu đề"),
            {
                "id": ids.block(),
                "kind": "ribbon",
                "tab": "TabInsert",
                "control": "TableInsertExcel",
                "label": "Table",
                "instruction": "Thẻ Insert, nhóm Tables: bấm Table (hoặc nhấn Ctrl+T).",
            },
            dialog("has_headers", "Đánh dấu My table has headers vì dòng đầu là tiêu đề."),
            dialog("ok", "Bấm OK."),
        ]
        return _step(ids, Task.TABLE, "Chuyển dữ liệu thành Table", text, blocks, [check])
    todo: list[str] = []
    buttons: list[Json] = []
    if "name" in fields:
        todo.append(f"đặt tên bảng là {check['name']}")
        buttons.append(
            {
                "control": "TableName",
                "label": "ô Table Name",
                "instruction": f"Thẻ Table Design, ô Table Name bên trái: gõ {check['name']} rồi nhấn Enter.",
            }
        )
    if "totals_row" in fields:
        turn_on = check["totals_row"]
        todo.append("bật dòng tổng ở cuối bảng" if turn_on else "tắt dòng tổng của bảng")
        mark = "đánh dấu" if turn_on else "bỏ dấu"
        buttons.append(
            {
                "control": "TableStyleTotalsRow",
                "label": "Total Row",
                "instruction": f"Thẻ Table Design, nhóm Table Style Options: {mark} Total Row.",
            }
        )
    if "style" in fields:
        style = _table_style_name(check["style"])
        todo.append(f"đổi kiểu bảng sang {style}")
        buttons.append(
            {
                "control": "TableStylesGalleryExcel",
                "label": "Table Styles",
                "instruction": f"Thẻ Table Design, nhóm Table Styles: mở danh sách kiểu, chọn {style}.",
            }
        )
    text = _list(todo)
    text = f"{text[0].upper()}{text[1:]}."
    title = f"Đặt tên Table {check['name']}" if fields == {"name"} else "Chỉnh Table vừa tạo"
    if change.before:
        title = title.replace(" vừa tạo", "")
    first = cell_address(parse_range(area).min_col, parse_range(area).min_row)
    blocks = [
        _range_block(ids, sheet, first, "một ô trong bảng"),
        *({"id": ids.block(), **design, **button} for button in buttons),
    ]
    return _step(ids, Task.TABLE, title, text, blocks, [check])


def _pivot_step(
    ids: _Ids, sheet: str | None, change: Change, check: Json, solution: WorkbookSnapshot
) -> Json:
    pivots = solution.sheets[sheet].pivots if sheet in solution.sheets else ()
    pivot = next((p for p in pivots if p.range == change.range), None)
    plan = pivot_plan(check, columns=bool(pivot and pivot.columns), total_col=bool(pivot and pivot.total_col))
    blocks = [
        _range_block(ids, sheet, plan.target, plan.target_label),
        *({"id": ids.block(), **block} for block in plan.blocks),
    ]
    return _step(ids, Task.PIVOT, plan.title, plan.text, blocks, [check])


def _table_style_name(style: str) -> str:
    """ "TableStyleMedium9" → "Medium 9", như tên Excel hiện khi rê chuột (kiểu tự tạo giữ nguyên tên)."""
    match = re.fullmatch(r"TableStyle(Light|Medium|Dark)(\d+)", style)
    return f"{match[1]} {match[2]}" if match else style


def _freeze_step(ids: _Ids, sheet: str | None, checks: list[Json], *, refreeze: bool) -> Json:
    """Thẻ View → Freeze Panes. Excel khóa các dòng phía trên và các cột bên trái ô đang chọn; đề đang cố định
    chỗ khác thì phải bỏ trước (menu khi đó chỉ có Unfreeze Panes)."""
    check = next(iter(checks), {})
    rows, cols = check.get("frozen_rows", 0), check.get("frozen_cols", 0)

    def choose(control: str, name: str) -> list[Json]:
        view = {"kind": "ribbon", "tab": "TabView"}
        menu = {"control": "ViewFreezePanesGallery", "label": "Freeze Panes"}
        return [
            {"id": ids.block(), **view, **menu, "instruction": "Thẻ View, nhóm Window: bấm Freeze Panes."},
            {
                "id": ids.block(),
                **view,
                "control": control,
                "label": name,
                "instruction": f"Trong menu, chọn {name}.",
            },
        ]

    area = cell_address(cols + 1, rows + 1)
    if not rows and not cols:
        text = "Bỏ cố định khung: thẻ View, bấm Freeze Panes rồi chọn Unfreeze Panes."
        blocks = [_range_block(ids, sheet, area, in_guide=False), *choose("FreezePanes", "Unfreeze Panes")]
        return _step(ids, Task.FREEZE, "Bỏ cố định khung", text, blocks, checks)
    parts = [
        *([f"{rows} dòng đầu"] if rows else []),
        *([f"{cols} cột đầu (đến cột {column_letter(cols)})"] if cols else []),
    ]
    what = " và ".join(parts)
    text = f"Cố định {what} để luôn nhìn thấy khi cuộn trang."
    undo = choose("FreezePanes", "Unfreeze Panes") if refreeze else []
    blocks = [*undo, _range_block(ids, sheet, area), *choose("FreezePanes", "Freeze Panes")]
    return _step(ids, Task.FREEZE, f"Cố định {what}", text, blocks, checks)


def _line_names(lines: str) -> str:
    """ "11:11" → "11"; "10:11" → "10 đến 11"."""
    first, _, last = lines.partition(":")
    return first if last in ("", first) else f"{first} đến {last}"


def _page_target(setup: Json) -> str:
    """Vùng khoanh trên trang. Khối vùng chỉ nhận địa chỉ ô: cả cột thì lấy ô tiêu đề cột ở dòng 1."""
    if setup.get("print_area"):
        area = parse_area(setup["print_area"])
        if area.max_row == MAX_ROW:
            area = replace(area, max_row=1)
        if area.max_col == MAX_COL:
            area = replace(area, max_col=1)
        return str(area)
    if setup.get("title_rows"):
        first, _, last = setup["title_rows"].partition(":")
        return f"A{first}" if last in ("", first) else f"A{first}:A{last}"
    return "A1"


def _page_step(ids: _Ids, sheet: str | None, checks: list[Json]) -> Json:
    setup = next((check for check in checks if check["type"] == "page_setup"), {})
    parts = []
    if setup.get("paper_size"):
        parts.append(f"khổ {setup['paper_size']}")
    if setup.get("orientation"):
        parts.append("giấy ngang" if setup["orientation"] == "landscape" else "giấy dọc")
    wide, tall = setup.get("fit_to_pages_wide"), setup.get("fit_to_pages_tall")
    if wide and tall:
        parts.append(f"vừa {wide} trang chiều ngang, {tall} trang chiều dọc")
    elif wide or tall:
        parts.append(f"vừa {wide} trang theo chiều ngang" if wide else f"vừa {tall} trang theo chiều dọc")
    if setup.get("print_area"):
        whole = ":" in setup["print_area"] and not any(char.isdigit() for char in setup["print_area"])
        first, last = setup["print_area"].partition(":")[::2]
        parts.append(f"chỉ in từ cột {first} đến cột {last}" if whole else "chỉ in vùng được khoanh")
    if setup.get("print_area_cleared"):
        parts.append("bỏ vùng in đã đặt")
    if setup.get("title_rows"):
        parts.append(f"lặp lại dòng tiêu đề {_line_names(setup['title_rows'])} ở đầu mỗi trang")
    if setup.get("title_cols"):
        parts.append(f"lặp lại cột {_line_names(setup['title_cols'])} ở bên trái mỗi trang")
    # Mỗi thay đổi trang in kèm lại cùng điều kiện đầu/cuối trang: mỗi vị trí chỉ hướng dẫn một lần
    texts = list({check["position"]: check for check in checks if check["type"] == "header_footer"}.values())
    # Xóa chữ cũ trước rồi mới đặt chữ mới
    removed = {c["position"]: c for c in checks if c["type"] == "header_footer_empty"}
    texts = [*removed.values(), *texts]
    parts.extend(_header_footer_goal(check) for check in texts)
    text = "Thiết lập trang in" + (f": {_list(parts)}." if parts else " theo đề bài.")
    # Vùng in chỉ là vùng mục tiêu (khoanh ở gợi ý cấp 3); luồng làm trong hộp thoại Page Setup. Trước đây
    # luồng chỉ có "Chọn vùng B1:H24": chọn xong gia sư đứng yên, học viên không biết làm gì tiếp (bài 14)
    area = _page_target(setup)
    actions = _page_actions(ids, setup, texts)
    blocks = [_range_block(ids, sheet, area, in_guide=not actions), *actions]
    return _step(ids, Task.PAGE, "Thiết lập trang in", text, blocks, checks)


# Vị trí chữ ở đầu/cuối trang: tên tiếng Việt, tên ô trong hộp thoại Custom Header/Footer
HEADER_SECTIONS = {
    "left": ("bên trái", "Left section"),
    "center": ("ở giữa", "Center section"),
    "right": ("bên phải", "Right section"),
}
# Mã trong file → mã học viên thấy trong hộp thoại Custom Header/Footer
HEADER_FIELDS = {"P": "Page", "N": "Pages", "D": "Date", "T": "Time", "F": "File", "A": "Tab"}


def _header_footer_goal(check: Json) -> str:
    part, side = check["position"].split("_")
    where = f"{HEADER_SECTIONS[side][0]} {'đầu trang' if part == 'header' else 'chân trang'}"
    if check["type"] == "header_footer_empty":
        return f"xóa nội dung cũ {where}"
    if "&P" in check["contains"].upper():
        return f"đánh số trang {where}"
    return f"ghi nội dung {where}"


def _header_footer_action(check: Json) -> tuple[str, str]:
    """(điều khiển trong hộp thoại, lời hướng dẫn). Số trang ở giữa có sẵn mẫu "Page 1"."""
    part, side = check["position"].split("_")
    name = part.capitalize()
    if check["type"] == "header_footer_empty":
        return (
            f"custom_{part}",
            f"Thẻ Header/Footer, bấm Custom {name}, xóa hết chữ ở ô {HEADER_SECTIONS[side][1]} rồi bấm OK.",
        )
    content = check["contains"].strip()
    if side == "center" and content.upper() == "&P":
        return part, f"Thẻ Header/Footer, ô {name}: chọn mẫu “Page 1” (số trang nằm ở giữa)."
    shown = re.sub(
        r"&([A-Za-z])",
        lambda m: f"&[{HEADER_FIELDS[m[1].upper()]}]" if m[1].upper() in HEADER_FIELDS else m[0],
        content,
    )
    return (
        f"custom_{part}",
        f"Thẻ Header/Footer, bấm Custom {name}, ở ô {HEADER_SECTIONS[side][1]} nhập “{shown}” rồi bấm OK.",
    )


def _page_actions(ids: _Ids, setup: Json, texts: list[Json]) -> list[Json]:
    """Thẻ Page Layout → nút mở rộng nhóm Page Setup → hộp thoại: thẻ Page (hướng giấy, khổ giấy, Fit to),
    thẻ Margins (căn giữa trang), thẻ Header/Footer (số trang), thẻ Sheet (Print area), OK. Chỉ phần đáp án
    khác đề (có trong điều kiện)."""

    def dialog(control: str, instruction: str) -> Json:
        return {"id": ids.block(), "kind": "dialog", "dialog": "PageSetup", "control": control} | (
            {"instruction": instruction} if instruction else {}
        )

    actions: list[Json] = []
    if setup.get("orientation") in {"portrait", "landscape"}:
        portrait = setup["orientation"] == "portrait"
        actions.append(
            dialog(setup["orientation"], f"Thẻ Page, chọn {'Portrait' if portrait else 'Landscape'}.")
        )
    if setup.get("paper_size"):
        actions.append(dialog("paper_size", f"Thẻ Page, ô Paper size: chọn {setup['paper_size']}."))
    wide, tall = setup.get("fit_to_pages_wide"), setup.get("fit_to_pages_tall")
    if wide or tall:
        actions.append(dialog("fit_to", "Thẻ Page, chọn Fit to."))
        actions.append(
            dialog("fit_pages_wide", f"Ô page(s) wide by: gõ {wide}." if wide else "Xóa trống ô wide.")
        )
        actions.append(dialog("fit_pages_tall", f"Ô tall: gõ {tall}." if tall else "Xóa trống ô tall."))
    if "center_horizontally" in setup:
        state = "đánh dấu" if setup["center_horizontally"] else "bỏ dấu"
        actions.append(dialog("center_horizontally", f"Thẻ Margins: {state} Horizontally."))
    actions.extend(dialog(*_header_footer_action(check)) for check in texts)
    if setup.get("print_area"):
        actions.append(dialog("print_area", f"Thẻ Sheet, ô Print area: gõ {setup['print_area']}."))
    if setup.get("print_area_cleared"):
        actions.append(dialog("print_area", "Thẻ Sheet, ô Print area: xóa trống."))
    for key, control, name in (
        ("title_rows", "rows_to_repeat", "Rows to repeat at top"),
        ("title_cols", "columns_to_repeat", "Columns to repeat at left"),
    ):
        if setup.get(key):
            first, _, last = setup[key].partition(":")
            text = f"${first}:${last or first}"
            actions.append(dialog(control, f"Thẻ Sheet, ô {name}: gõ {text}."))
    if not actions:
        return []
    opener: Json = {
        "id": ids.block(),
        "kind": "ribbon",
        "tab": "TabPageLayoutExcel",
        "control": "PageSetupPageDialog",
        "label": "nút mở rộng ở góc nhóm Page Setup",
        "instruction": "Thẻ Page Layout, bấm nút mở rộng ở góc nhóm Page Setup để mở hộp thoại Page Setup.",
    }
    return [opener, *actions, dialog("ok", "")]


_BUILDERS = StepBuilders(
    build=_build,
    structure_step=_structure_step,
    name_step=_name_step,
    replacement_step=_replace_step,
    keep_format=_keep_format,
    untouched_data=_untouched_data,
    ranged_order=_ranged_order,
    uses_tables=_uses_tables,
    bands=_bands,
    rows=_rows,
)

__all__ = [
    "BAND_TASKS",
    "GUIDED_ACTIONS",
    "INSERTED_SKIP",
    "KEPT_FORMAT_SKIP",
    "LAYOUT_SKIP",
    "MAX_CRITERIA",
    "MAX_STEPS",
    "MOVED_SKIP",
    "NOISE_SKIP",
    "NO_CHECK",
    "OUTLINE_SKIP",
    "RANGES_PER_STEP",
    "REMOVED_SKIP",
    "SHEET_TASKS",
    "TOO_MANY_SKIP",
    "ArrangedSuggestions",
    "PlanItem",
    "SkippedChange",
    "StepSuggestion",
    "StepSuggestions",
    "SuggestionPlan",
    "Task",
    "merge_steps",
    "plan_suggestions",
    "plan_suggestions_from_files",
    "suggest_steps",
    "suggest_steps_from_files",
]
