"""Gợi ý bước từ chỗ khác nhau giữa file đề và file đáp án (GĐ9 bước 9.3), không cần LLM.

Mỗi thay đổi của `diff_workbooks` được xếp vào một loại việc (kiểu dữ liệu, nhập dữ liệu, công thức, định
dạng, sắp xếp, dòng/cột, lọc, biểu đồ, trang in, thêm trang tính). Việc theo vùng ô được gom theo từng bảng
(dải dòng liền nhau) của trang tính, theo thứ tự kiểu dữ liệu → nhập → công thức → định dạng; mỗi loại
việc của một bảng thành một bước của tài liệu soạn (công thức: mỗi vùng một bước): khối Yêu cầu bước, vùng
làm bài, khối Nhập công thức và Sao chép công thức khi có, khối Kiểm chứng chứa điều kiện của
`suggest_checks` (đạt trên đáp án, chưa đạt trên đề).
Gợi ý cấp 1–2 để trống cho giảng viên viết; cấp 3–4 bộ biên dịch tự sinh từ khối.

Thay đổi không suy ra được điều kiện, chèn/xóa dòng/cột (cần khối Thao tác cấu trúc) và mọi thay đổi khác
trên trang tính đó (tọa độ đã dời) được trả về trong `skipped` kèm lý do.
"""

import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from excel_core.address import (
    AddressError,
    CellRange,
    cell_address,
    parse_area,
    parse_range,
    split_sheet_reference,
)
from excel_core.authoring.decompile import formula_fields
from excel_core.authoring.schema import FORMAT
from excel_core.checks import CheckContext, CheckStatus, run_check
from excel_core.diff import LAYOUT_KINDS, Change, ChangeKind, diff_workbooks, pair_request
from excel_core.readers import read_workbook
from excel_core.script.suggestions import suggest_checks
from excel_core.snapshot import SnapshotMissingError, WorkbookSnapshot

type Json = dict[str, Any]

MAX_STEPS = 30
RANGES_PER_STEP = 10  # mỗi vùng một thao tác "Chọn vùng"; luồng của một bước tối đa 20 thao tác


class Task(StrEnum):
    """Loại việc của bước gợi ý."""

    SHEET = "sheet"
    TYPE = "type"  # định dạng kiểu dữ liệu (Text, Date, Number…), làm trước khi nhập
    DATA = "data"
    FORMULA = "formula"
    FORMAT = "format"
    SORT = "sort"
    LAYOUT = "layout"
    FILTER = "filter"
    CHART = "chart"
    PAGE = "page"


# Trên một trang tính: các việc theo vùng ô được gom theo từng dải dòng liền nhau (mỗi bảng một cụm bước, theo
# thứ tự kiểu dữ liệu → nhập → công thức → định dạng), sau đó tới các việc của cả trang tính
BAND_TASKS = (Task.TYPE, Task.DATA, Task.FORMULA, Task.FORMAT)
SHEET_TASKS = (Task.SORT, Task.LAYOUT, Task.FILTER, Task.CHART, Task.PAGE)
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
MAX_LABEL = 40
CHART_NAMES = {
    "column": "cột",
    "bar": "thanh",
    "line": "đường",
    "pie": "tròn",
    "doughnut": "vành khuyên",
    "area": "vùng",
    "scatter": "phân tán",
}
NO_CHECK = "Chưa suy ra được điều kiện đạt trên đáp án và chưa đạt trên đề: soạn tay nếu cần."
LAYOUT_SKIP = "Chèn, xóa dòng/cột: thêm bằng khối Thao tác cấu trúc (có xem trước trạng thái sau thao tác)."
MOVED_SKIP = "Trang tính có chèn, xóa dòng/cột nên tọa độ đã dời: soạn tay sau bước thao tác cấu trúc."
REMOVED_SKIP = "Xóa trang tính chưa có điều kiện tự kiểm: soạn tay nếu cần."
TOO_MANY_SKIP = f"Một bài tối đa {MAX_STEPS} bước: thêm phần còn lại sau khi gộp bớt bước."


@dataclass(frozen=True)
class StepSuggestion:
    """Một bước gợi ý: trang tính (None = trang tính mặc định của bài), loại việc, các thay đổi tạo ra nó."""

    sheet: str | None
    task: Task
    changes: tuple[Change, ...]
    step: Json


@dataclass(frozen=True)
class SkippedChange:
    change: Change
    reason: str


@dataclass(frozen=True)
class StepSuggestions:
    steps: tuple[StepSuggestion, ...]
    skipped: tuple[SkippedChange, ...]
    total_changes: int

    def doc(self, title: str, sheet: str) -> Json:
        """Tài liệu soạn chỉ gồm các bước gợi ý; bước liền nhau cùng trang tính chung một nhóm."""
        groups: list[Json] = []
        for suggestion in self.steps:
            where = suggestion.sheet or sheet
            if not groups or groups[-1]["sheet"] != where:
                groups.append({"id": f"g{len(groups) + 1}", "sheet": where, "steps": []})
            groups[-1]["steps"].append(suggestion.step)
        return {"format": FORMAT, "exercise": {"title": title, "sheet": sheet}, "groups": groups}


def suggest_steps_from_files(starter_path: Path, solution_path: Path) -> StepSuggestions:
    request = pair_request(starter_path, solution_path)
    return suggest_steps(read_workbook(starter_path, request), read_workbook(solution_path, request))


def suggest_steps(starter: WorkbookSnapshot, solution: WorkbookSnapshot) -> StepSuggestions:
    diff = diff_workbooks(starter, solution)
    moved = {change.sheet for change in diff if change.kind in LAYOUT_KINDS}
    skipped: list[SkippedChange] = []
    # (trang tính, loại việc) → thay đổi kèm điều kiện, theo thứ tự xuất hiện
    buckets: dict[tuple[str | None, Task], list[tuple[Change, list[Json]]]] = {}
    sheets: list[str | None] = []
    sorts: dict[str, Json] = {}

    def put(sheet: str | None, task: Task, change: Change, checks: list[Json]) -> None:
        if sheet not in sheets:
            sheets.append(sheet)
        buckets.setdefault((sheet, task), []).append((change, checks))

    values: dict[str, list[Change]] = {}
    for change in diff:
        if change.kind in LAYOUT_KINDS:
            skipped.append(SkippedChange(change, LAYOUT_SKIP))
        elif change.sheet in moved:
            skipped.append(SkippedChange(change, MOVED_SKIP))
        elif change.kind == ChangeKind.SHEET_REMOVED:
            skipped.append(SkippedChange(change, REMOVED_SKIP))
        elif change.kind == ChangeKind.VALUE:
            values.setdefault(change.sheet, []).append(change)
    for sheet, changes in values.items():
        if (check := _sort_check(sheet, changes, starter, solution)) is not None:
            sorts[sheet] = check

    for change in diff:
        if change.kind in LAYOUT_KINDS or change.sheet in moved or change.kind == ChangeKind.SHEET_REMOVED:
            continue
        if change.kind == ChangeKind.VALUE and change.sheet in sorts:
            put(change.sheet, Task.SORT, change, [])
            continue
        checks = [_clean(check) for check in suggest_checks(change, starter, solution)]
        if not checks:
            skipped.append(SkippedChange(change, NO_CHECK))
            continue
        if change.kind == ChangeKind.SHEET_ADDED:
            put(None, Task.SHEET, change, checks)
        else:
            put(change.sheet, _task_of(change, solution), change, checks)

    steps: list[StepSuggestion] = []
    ids = _Ids()
    for sheet in sheets:
        if items := buckets.get((sheet, Task.SHEET)):
            steps += _build(Task.SHEET, sheet, items, sorts, solution, ids)
        banded = {task: buckets.get((sheet, task), []) for task in BAND_TASKS}
        bands = _bands([_rows(change) for items in banded.values() for change, _ in items])
        for first, last in bands:
            for task in BAND_TASKS:
                members = [item for item in banded[task] if first <= _rows(item[0])[0] <= last]
                if not members:
                    continue
                built = _build(task, sheet, members, sorts, solution, ids)
                if len(bands) > 1:  # nhiều bảng trên một trang tính: ghi dải dòng vào tên bước
                    where = f" (dòng {first}–{last})" if first != last else f" (dòng {first})"
                    for item in built:
                        item.step["title"] = (item.step["title"] + where)[:120]
                steps += built
        for task in SHEET_TASKS:
            if items := buckets.get((sheet, task)):
                steps += _build(task, sheet, items, sorts, solution, ids)
    for extra in steps[MAX_STEPS:]:
        skipped += [SkippedChange(change, TOO_MANY_SKIP) for change in extra.changes]
    return StepSuggestions(tuple(steps[:MAX_STEPS]), tuple(skipped), len(diff.changes))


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
    return Task.DATA


def _clean(check: Json) -> Json:
    """Bỏ mô tả "Mức 1/2" của gợi ý điều kiện công thức: lời đó để giảng viên chọn mức, không cho học viên."""
    return {key: value for key, value in check.items() if key != "description"}


class _Ids:
    def __init__(self) -> None:
        self.blocks = 0
        self.steps = 0

    def block(self) -> str:
        self.blocks += 1
        return f"b{self.blocks:06d}"

    def step(self, task: Task) -> str:
        self.steps += 1
        return f"s{self.steps}_{task.value}"


def _chunks[T](items: list[T], size: int) -> Iterator[list[T]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _dedupe(checks: Iterable[Json]) -> list[Json]:
    seen: dict[str, Json] = {}
    for check in checks:
        seen.setdefault(json.dumps(check, sort_keys=True, ensure_ascii=False), check)
    return list(seen.values())


def _step(ids: _Ids, task: Task, title: str, text: str, blocks: list[Json], checks: list[Json]) -> Json:
    """Bước gợi ý: Yêu cầu bước, các khối thao tác, Kiểm chứng. Gợi ý cấp 1–2 để trống cho giảng viên viết."""
    return {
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


def _column_label(solution: WorkbookSnapshot, sheet: str | None, area: CellRange) -> str:
    """Nhãn “cột Thành tiền” theo tiêu đề ngay trên vùng một cột; không có tiêu đề chữ thì để trống."""
    if sheet not in solution.sheets or area.width != 1 or area.min_row < 2:
        return ""
    header = solution.sheets[sheet].cell(cell_address(area.min_col, area.min_row - 1)).value
    if not isinstance(header, str):
        return ""
    # Tiêu đề nhiều dòng (dòng sau là lời dặn trong ngoặc): chỉ lấy dòng đầu; quá dài thì dùng địa chỉ
    name = " ".join(header.strip().splitlines()[0].split()).rstrip(":").strip() if header.strip() else ""
    if not name or len(name) > MAX_LABEL:
        return ""
    return name[0].lower() + name[1:] if name.casefold().startswith("cột ") else f"cột {name}"


def _list(items: Iterable[str]) -> str:
    return ", ".join(items)


def _build(
    task: Task,
    sheet: str | None,
    items: list[tuple[Change, list[Json]]],
    sorts: dict[str, Json],
    solution: WorkbookSnapshot,
    ids: _Ids,
) -> list[StepSuggestion]:
    def one(changes: Iterable[Change], step: Json) -> StepSuggestion:
        return StepSuggestion(sheet, task, tuple(changes), step)

    if task == Task.FORMULA:
        return [one([change], _formula_step(ids, change, checks, solution)) for change, checks in items]
    if task == Task.SORT and sheet is not None:
        return [one([change for change, _ in items], _sort_step(ids, sheet, sorts[sheet]))]
    if task in {Task.TYPE, Task.DATA, Task.FORMAT, Task.LAYOUT}:
        ranged = _ranged_steps(task, sheet, items, solution, ids)
        return [one(changes, step) for changes, step in ranged]
    changes = [change for change, _ in items]
    checks = [check for _, found in items for check in found]
    if task == Task.FILTER:
        return [one(changes, _filter_step(ids, sheet, checks))]
    if task == Task.CHART:
        return [one([change], _chart_step(ids, sheet, found, solution)) for change, found in items]
    if task == Task.PAGE:
        return [one(changes, _page_step(ids, sheet, checks))]
    names = _list(change.sheet for change in changes)
    blocks = [_range_block(ids, None, "A1")]
    step = _step(
        ids, task, f"Thêm trang tính {names}", f"Thêm trang tính {names} như đáp án.", blocks, checks
    )
    return [one(changes, step)]


def _ranged_steps(
    task: Task,
    sheet: str | None,
    items: list[tuple[Change, list[Json]]],
    solution: WorkbookSnapshot,
    ids: _Ids,
) -> list[tuple[list[Change], Json]]:
    """Nhập dữ liệu, định dạng, dòng/cột: mỗi vùng một khối Chọn vùng; nhiều vùng thì chia nhiều bước."""
    by_range: dict[str, list[tuple[Change, list[Json]]]] = {}
    for change, checks in items:
        by_range.setdefault(change.range or "A1", []).append((change, checks))
    parts = list(_chunks(list(by_range.items()), RANGES_PER_STEP))
    out = []
    for n, part in enumerate(parts, start=1):
        suffix = f" ({n}/{len(parts)})" if len(parts) > 1 else ""
        blocks: list[Json] = []
        checks: list[Json] = []
        changes: list[Change] = []
        labels: list[str] = []
        types: list[str] = []
        for address, members in part:
            target, label = _target(address, members[0][0].kind, solution, sheet)
            blocks.append(_range_block(ids, sheet, target, label, in_guide=not blocks))
            labels.append(label or address)
            changes += [change for change, _ in members]
            found = [check for _, more in members for check in more]
            checks += found
            categories = [c for check in found for c in check.get("categories", [])]
            if categories:
                types.append(f"{label or address} → {CATEGORY_NAMES.get(categories[0], categories[0])}")
        if task == Task.TYPE:
            title = "Định dạng kiểu dữ liệu"
            text = f"Định dạng kiểu dữ liệu trước khi nhập: {'; '.join(types or labels)}."
        elif task == Task.DATA:
            title, text = "Nhập dữ liệu", f"Nhập dữ liệu vào {_list(labels)} như đáp án."
        elif task == Task.FORMAT:
            aspects = list(dict.fromkeys(FORMAT_KINDS[change.kind] for change in changes))
            title = "Định dạng ô: " + _list(aspects)
            text = f"Định dạng {_list(labels)} như đáp án: {_list(aspects)}."
        else:
            title, text = "Ẩn, đổi kích thước dòng/cột", _layout_text(changes)
        out.append((changes, _step(ids, task, title + suffix, text, blocks, checks)))
    return out


def _target(address: str, kind: ChangeKind, solution: WorkbookSnapshot, sheet: str | None) -> tuple[str, str]:
    """Ô làm bài và nhãn của một thay đổi: dải dòng "4:7" → "A4:A7" (“dòng 4:7”), dải cột "D:E" → "D1:E1"
    (“cột D:E”), vùng một cột có tiêu đề → nhãn “cột Thành tiền”."""
    if kind in {ChangeKind.ROW_HIDDEN, ChangeKind.ROW_HEIGHT}:
        first, _, last = address.partition(":")
        return f"A{first}:A{last or first}", f"dòng {_span(address)}"
    if kind in {ChangeKind.COL_HIDDEN, ChangeKind.COL_WIDTH}:
        first, _, last = address.partition(":")
        return f"{first}1:{last or first}1", f"cột {_span(address)}"
    try:
        return address, _column_label(solution, sheet, parse_range(address))
    except AddressError:
        return address, ""


def _span(address: str) -> str:
    """Dải dòng/cột để ghi vào lời: "6:6" → "6", "B:AE" giữ nguyên."""
    first, _, last = address.partition(":")
    return first if last in ("", first) else address


def _layout_text(changes: list[Change]) -> str:
    parts = []
    for change in changes:
        axis = "dòng" if change.kind in {ChangeKind.ROW_HIDDEN, ChangeKind.ROW_HEIGHT} else "cột"
        if change.kind in {ChangeKind.ROW_HIDDEN, ChangeKind.COL_HIDDEN}:
            parts.append(f"{'ẩn' if change.after == 'ẩn' else 'hiện'} {axis} {_span(change.range or '')}")
        else:
            size = "chiều cao" if axis == "dòng" else "độ rộng"
            parts.append(f"đổi {size} {axis} {_span(change.range or '')} thành {change.after}")
    text = "; ".join(parts)
    return text[:1].upper() + text[1:] + "."


def _formula_step(ids: _Ids, change: Change, checks: list[Json], solution: WorkbookSnapshot) -> Json:
    """Một vùng công thức: nhập ở ô đầu rồi sao chép (vùng có cùng công thức R1C1), không thì nhập từng ô."""
    address = change.range or "A1"
    area = parse_range(address)
    first = area.top_left
    formula = solution.sheets[change.sheet].cell(first).formula or ""
    copied = area.size > 1 and any(check["type"] == "formula_consistent" for check in checks)
    # Mặc định kiểm mức 1–2 (đúng hàm, sao chép đồng nhất) và giá trị; mức 3 (đúng từng tham số) chặt hơn,
    # giảng viên thêm bằng "Lấy từ đáp án" khi muốn
    criteria = [check for check in checks if check["type"] != "formula_arguments"]
    name = next((c["functions"][0] for c in checks if c["type"] == "formula_uses_function"), None)
    label = _column_label(solution, change.sheet, area)
    where = label or address
    using = f" bằng hàm {name}" if name else ""
    title = f"Tính {where}{using}"
    blocks: list[Json] = []
    if formula and (area.size == 1 or copied):
        first_label = {"label": f"ô đầu {label}"} if label and copied else {}
        fields = formula_fields(formula)
        blocks.append(
            {"id": ids.block(), "kind": "formula", "sheet": change.sheet, "range": first, **first_label}
            | fields
        )
    else:
        blocks.append(_range_block(ids, change.sheet, address, label))
    if copied:
        fill: Json = {"id": ids.block(), "kind": "fill", "sheet": change.sheet, "from": first}
        blocks.append(fill | {"range": _rest(area), **({"label": label} if label else {})})
        text = f"Tính {where}{using}: nhập công thức ở ô đầu rồi sao chép cho các ô còn lại."
    elif area.size > 1:
        text = f"Tính {where}{using}: nhập công thức cho từng ô như đáp án."
    else:
        text = f"Tính {where}{using}."
    return _step(ids, Task.FORMULA, title, text, blocks, criteria)


def _rest(area: CellRange) -> str:
    """Vùng sao chép tới: phần còn lại của một cột hoặc một dòng; vùng nhiều cột nhiều dòng thì cả vùng."""
    if area.width == 1:
        return str(CellRange(area.min_col, area.min_row + 1, area.max_col, area.max_row))
    if area.height == 1:
        return str(CellRange(area.min_col + 1, area.min_row, area.max_col, area.max_row))
    return str(area)


def _sort_check(
    sheet: str, changes: list[Change], starter: WorkbookSnapshot, solution: WorkbookSnapshot
) -> Json | None:
    """Thay đổi giá trị là sắp xếp khi các dòng của vùng chỉ đổi chỗ; tìm cột khóa và chiều sắp xếp sao cho
    `sorted_by` đạt trên đáp án, trượt trên đề. Vùng gồm dòng tiêu đề ngay trên dữ liệu."""
    if any(change.before in {"", "trống"} for change in changes):
        return None
    try:
        box = parse_area(changes[0].range or "")
        for change in changes[1:]:
            box = box.union(parse_area(change.range or ""))
    except AddressError:
        return None
    if box.min_row < 2 or sheet not in starter.sheets or sheet not in solution.sheets:
        return None
    rows = list(box.row_cells())

    def table(snapshot: WorkbookSnapshot) -> list[tuple[Any, ...]]:
        cells = snapshot.sheets[sheet]
        return [tuple(cells.cell(address).value for address in row) for row in rows]

    before, after = table(starter), table(solution)
    if before == after or sorted(map(repr, before)) != sorted(map(repr, after)):
        return None
    header = solution.sheets[sheet]
    table_range = str(CellRange(box.min_col, box.min_row - 1, box.max_col, box.max_row))
    for col in box.cols():
        name = header.cell(cell_address(col, box.min_row - 1)).value
        if not isinstance(name, str) or not name.strip():
            continue
        for order in ("asc", "desc"):
            check = {"type": "sorted_by", "sheet": sheet, "range": table_range, "key_column": name.strip()}
            check["order"] = order
            try:
                passed = run_check(check, CheckContext(solution, sheet, starter, solution)).passed
                status = run_check(check, CheckContext(starter, sheet, starter, solution)).status
            except SnapshotMissingError:
                return None
            if passed and status == CheckStatus.FAILED:
                return check
    return None


def _sort_step(ids: _Ids, sheet: str, check: Json) -> Json:
    order = "giảm dần" if check["order"] == "desc" else "tăng dần"
    text = f"Sắp xếp vùng {check['range']} theo cột {check['key_column']} {order}."
    blocks = [_range_block(ids, sheet, check["range"])]
    return _step(ids, Task.SORT, f"Sắp xếp theo {check['key_column']}", text, blocks, [check])


def _filter_step(ids: _Ids, sheet: str | None, checks: list[Json]) -> Json:
    filters = [check for check in checks if check["type"] == "autofilter"]
    area = filters[0]["range"] if filters else "A1"
    conditions = [
        f"{check['column']} = {', '.join(map(str, check['criteria']))}"
        for check in filters
        if "column" in check
    ]
    text = f"Lọc vùng {area}" + (f": {'; '.join(conditions)}." if conditions else ".")
    return _step(ids, Task.FILTER, "Lọc dữ liệu", text, [_range_block(ids, sheet, area)], checks)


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
    text = f"{title} từ vùng {area}"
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


def _page_step(ids: _Ids, sheet: str | None, checks: list[Json]) -> Json:
    setup = next((check for check in checks if check["type"] == "page_setup"), {})
    parts = []
    if setup.get("paper_size"):
        parts.append(f"khổ {setup['paper_size']}")
    if setup.get("orientation"):
        parts.append("giấy ngang" if setup["orientation"] == "landscape" else "giấy dọc")
    if setup.get("fit_to_pages_wide"):
        parts.append(f"vừa {setup['fit_to_pages_wide']} trang theo chiều ngang")
    if setup.get("print_area"):
        parts.append(f"vùng in {setup['print_area']}")
    text = "Thiết lập trang in như đáp án" + (f": {_list(parts)}." if parts else ".")
    area = setup.get("print_area") or "A1"
    return _step(ids, Task.PAGE, "Thiết lập trang in", text, [_range_block(ids, sheet, area)], checks)
