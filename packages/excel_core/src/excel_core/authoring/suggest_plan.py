"""Kế hoạch gợi ý bước (`SuggestionPlan`), sắp xếp theo dàn ý (`arrange`) và gộp bước (`merge_steps`).

Tách khỏi `suggest.py` để giữ file gọn và tránh import vòng: `suggest.py` gom thay đổi rồi truyền các hàm dựng
bước vào `SuggestionPlan`; module này giữ trạng thái bất biến, cấp mã mục (`c1`, `c2`…), đảm bảo ràng buộc
thứ tự khi sắp lại theo dàn ý và gộp các bước con cùng trang trong giới hạn lược đồ soạn.
"""

import copy
import heapq
import json
import re
from collections import deque
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from itertools import pairwise
from typing import Any

from excel_core.address import AddressError, parse_range
from excel_core.authoring.compile import MAX_CHECKPOINTS, MAX_GUIDE_ITEMS, MAX_NOTICES
from excel_core.authoring.schema import FORMAT
from excel_core.authoring.suggest_formula import (
    formula_groups,
    formula_order,
    repeat_spans,
    same_formula_work,
)
from excel_core.authoring.suggest_replace import Replacement
from excel_core.authoring.suggest_sort import Sorting
from excel_core.authoring.suggest_structure import StructureStep
from excel_core.diff import Change, ChangeKind
from excel_core.names import names_used
from excel_core.script.cross_reference import COMMAND_ONLY_CHECKS
from excel_core.snapshot import WorkbookSnapshot

type Json = dict[str, Any]

MAX_STEPS = 60  # như `steps.maxItems` của lược đồ v1: bài dài nhất của THVP02 (Bài 14, 4 bảng) cần 38 bước
MAX_GROUPS = 30  # như `groups.maxItems` của lược đồ soạn authoring/1
MAX_BLOCKS = 60  # như `step.blocks.maxItems` của lược đồ soạn authoring/1
MAX_CRITERIA = 40  # như `criteria.maxItems` của khối Kiểm chứng
MAX_FEEDBACK = 40  # như `step.feedback.maxItems` của lược đồ soạn authoring/1
MAX_TITLE = 120  # như `step.title.maxLength` của lược đồ soạn authoring/1
MAX_TEXT = 600  # như `text.maxLength` của lược đồ soạn authoring/1
# Luồng dẫn của bước gợi ý tối đa chừng này thao tác (chừa chỗ cho thao tác mở trang tính bộ biên dịch thêm);
# gợi ý cấp 4 chỉ liệt kê 10 thao tác đầu, Desktop vẫn dẫn đủ luồng
GUIDED_ACTIONS = MAX_GUIDE_ITEMS - 2

NO_CHECK = "Chưa suy ra được điều kiện đạt trên đáp án và chưa đạt trên đề: soạn tay nếu cần."
KEPT_FORMAT_SKIP = (
    "Điều kiện định dạng số không phân biệt được chỗ khác này (ký hiệu tiền tệ…): đã thêm điều kiện giữ định"
    " dạng vào bước nhập liệu của vùng."
)
TOO_MANY_SKIP = f"Một bài tối đa {MAX_STEPS} bước: thêm phần còn lại sau khi gộp bớt bước."
OUTLINE_SKIP = "Đề không yêu cầu việc này: thêm lại nếu cần."

_SELECTION_ACTIONS = frozenset({"select", "select_cells", "select_sheet"})
_SENTENCE_END_RE = re.compile(r"[.!?][”\"')]*(?=\s|$)")


class Task(StrEnum):
    """Loại việc của bước gợi ý."""

    SHEET = "sheet"
    STRUCTURE = "structure"  # chèn, xóa dòng/cột, làm trước mọi việc khác của trang tính
    TYPE = "type"  # định dạng kiểu dữ liệu (Text, Date, Number…), làm trước khi nhập
    DATA = "data"
    FORMULA = "formula"
    FORMAT = "format"
    SORT = "sort"
    LAYOUT = "layout"
    FILTER = "filter"
    CHART = "chart"
    PAGE = "page"
    FREEZE = "freeze"  # cố định khung
    TABLE = "table"  # chuyển thành Excel Table, đặt tên bảng; làm khi dữ liệu đã nhập, sửa xong
    PIVOT = "pivot"  # PivotTable, làm sau khi dữ liệu nguồn đã xong
    NAME = "name"  # đặt, sửa, xóa tên vùng, làm trước công thức dùng tên đó


# Trên một trang tính: các việc theo vùng ô được gom theo từng dải dòng liền nhau (mỗi bảng một cụm bước, theo
# thứ tự kiểu dữ liệu → nhập → công thức → định dạng), sau đó tới các việc của cả trang tính
BAND_TASKS = (Task.TYPE, Task.DATA, Task.FORMULA, Task.FORMAT)
SHEET_TASKS = (
    Task.TABLE,
    Task.SORT,
    Task.LAYOUT,
    Task.FREEZE,
    Task.FILTER,
    Task.PIVOT,
    Task.CHART,
    Task.PAGE,
)
_GROUPED_TASKS = frozenset({Task.FILTER, Task.PAGE, Task.FREEZE, Task.SHEET})
_RANGED_TASKS = frozenset({Task.TYPE, Task.DATA, Task.FORMAT, Task.LAYOUT})


@dataclass(frozen=True)
class StepSuggestion:
    """Một bước gợi ý: trang tính (None = trang tính mặc định của bài), loại việc, các thay đổi tạo ra nó."""

    sheet: str | None
    task: Task
    changes: tuple[Change, ...]
    step: Json


@dataclass(frozen=True)
class SkippedChange:
    """Thay đổi không tạo thành bước gợi ý kèm lý do cho giảng viên xem lại."""

    change: Change
    reason: str


@dataclass(frozen=True)
class StepSuggestions:
    """Kết quả gợi ý bước cho một bài: danh sách bước, thay đổi bị bỏ qua và điều kiện bảo vệ dữ liệu."""

    steps: tuple[StepSuggestion, ...]
    skipped: tuple[SkippedChange, ...]
    total_changes: int
    global_checks: tuple[Json, ...] = ()  # điều kiện toàn bài: dữ liệu gốc không bị sửa

    def doc(self, title: str, sheet: str, keep_order: bool = False) -> Json:
        """Tài liệu soạn chỉ gồm các bước gợi ý.

        `keep_order=False` (mặc định): mỗi trang tính một nhóm (như Web: bước vào cuối nhóm trang tính của
        nó). `keep_order=True`: mở nhóm mới mỗi khi đổi trang để giữ nguyên thứ tự bước khi dàn ý quay lại
        trang cũ. Bước không gắn trang tính (thêm trang tính) thuộc trang mặc định.
        """
        groups: list[Json] = []
        for suggestion in self.steps:
            where = suggestion.sheet or sheet
            if keep_order:
                group = groups[-1] if groups and groups[-1]["sheet"] == where else None
            else:
                group = next((g for g in groups if g["sheet"] == where), None)
            if group is None:
                group = {"id": f"g{len(groups) + 1}", "sheet": where, "steps": []}
                groups.append(group)
            group["steps"].append(suggestion.step)
        if len(groups) > MAX_GROUPS:  # đổi qua lại quá nhiều trang: dồn theo trang còn hơn không lưu được
            return self.doc(title, sheet)
        guard = {"global_checks": list(self.global_checks)} if self.global_checks else {}
        return {"format": FORMAT, "exercise": {"title": title, "sheet": sheet}, **guard, "groups": groups}


@dataclass(frozen=True)
class PlanItem:
    """Một mục có mã (`c1`, `c2`…) trong kế hoạch gợi ý để AI xếp dàn ý."""

    id: str
    sheet: str | None
    task: Task
    changes: tuple[Change, ...]
    replacement: Replacement | None = None


@dataclass(frozen=True)
class ArrangedSuggestions:
    """Kết quả dựng bước theo dàn ý kèm ánh xạ bước thứ `i` thuộc nhóm nào của dàn ý."""

    suggestions: StepSuggestions
    group_of: tuple[int, ...]


class IdGenerator:
    """Bộ đếm mã khối và mã bước duy nhất trong một lần dựng tài liệu."""

    def __init__(self) -> None:
        self.blocks = 0
        self.steps = 0

    def block(self) -> str:
        self.blocks += 1
        return f"b{self.blocks:06d}"

    def step(self, task: Task) -> str:
        self.steps += 1
        return f"s{self.steps}_{task.value}"


def dedupe_checks(checks: Iterable[Json]) -> list[Json]:
    """Bỏ điều kiện trùng nội dung, giữ nguyên thứ tự xuất hiện đầu tiên."""
    seen: dict[str, Json] = {}
    for check in checks:
        seen.setdefault(json.dumps(check, sort_keys=True, ensure_ascii=False), check)
    return list(seen.values())


@dataclass(frozen=True)
class _PlanEntry:
    """Liên kết nội bộ giữa `PlanItem` với dữ liệu gốc cần để dựng bước mà không sửa `SuggestionPlan`."""

    item: PlanItem
    bucket_items: tuple[tuple[Change, tuple[Json, ...]], ...] = ()
    structure: StructureStep | None = None
    sort: Sorting | None = None


@dataclass(frozen=True)
class StepBuilders:
    """Các hàm dựng từ `suggest.py`, truyền vào `SuggestionPlan` để không tạo import vòng."""

    build: Callable[
        [
            Task,
            str | None,
            list[tuple[Change, list[Json]]],
            dict[str, list[Sorting]],
            WorkbookSnapshot,
            WorkbookSnapshot,
            IdGenerator,
        ],
        list[StepSuggestion],
    ]
    structure_step: Callable[[IdGenerator, str | None, StructureStep], Json]
    name_step: Callable[[IdGenerator, Change, list[Json]], Json]
    replacement_step: Callable[[IdGenerator, Replacement, WorkbookSnapshot, WorkbookSnapshot], Json]
    keep_format: Callable[[list[StepSuggestion], Change, Json], bool]
    untouched_data: Callable[[WorkbookSnapshot, WorkbookSnapshot, set[str]], tuple[Json, ...]]
    ranged_order: Callable[
        [Task, str | None, list[tuple[Change, list[Json]]], WorkbookSnapshot, WorkbookSnapshot],
        list[Change],
    ]
    uses_tables: Callable[[WorkbookSnapshot, str | None], bool]
    bands: Callable[[list[tuple[int, int]]], list[tuple[int, int]]]
    rows: Callable[[Change], tuple[int, int]]


@dataclass(frozen=True)
class SuggestionPlan:
    """Trạng thái đã gom giữa file đề và file đáp án; dựng được theo mặc định hoặc theo dàn ý."""

    structures: Mapping[str, tuple[StructureStep, ...]]
    buckets: Mapping[tuple[str | None, Task], tuple[tuple[Change, tuple[Json, ...]], ...]]
    sorts: Mapping[str, tuple[Sorting, ...]]
    replacements: Mapping[str, tuple[Replacement, ...]]
    kept_formats: tuple[tuple[Change, Json], ...]
    skipped: tuple[SkippedChange, ...]
    sheets: tuple[str | None, ...]
    starter: WorkbookSnapshot
    solution: WorkbookSnapshot
    original: WorkbookSnapshot
    moved: frozenset[str]
    total_changes: int
    _builders: StepBuilders = field(repr=False)
    _entries: tuple[_PlanEntry, ...] = field(default=(), repr=False)

    @property
    def items(self) -> tuple[PlanItem, ...]:
        """Danh sách các mục có mã (`c1`, `c2`…) theo đúng thứ tự của `default()`."""
        return tuple(entry.item for entry in self._entries)

    def default_groups(self) -> tuple[tuple[str, ...], ...]:
        """Nhóm mã mục ứng với từng bước của `default()` theo đúng thứ tự (mỗi mã xuất hiện một lần)."""
        by_change: dict[Change, list[str]] = {}
        for entry in self._entries:
            for change in entry.item.changes:
                by_change.setdefault(change, []).append(entry.item.id)
        used: set[str] = set()
        groups: list[tuple[str, ...]] = []
        for step in self.default().steps:
            group: list[str] = []
            for change in step.changes:
                for item_id in by_change.get(change, ()):
                    if item_id not in used:
                        used.add(item_id)
                        group.append(item_id)
            if group:
                groups.append(tuple(group))
        return tuple(groups)

    def default(self) -> StepSuggestions:
        """Dựng bộ bước gợi ý mặc định (giữ nguyên hành vi `suggest_steps`, không sửa trạng thái plan)."""
        builders = self._builders
        pending_names: dict[str | None, list[tuple[Change, tuple[Json, ...]]]] = {
            name: list(items) for (name, task), items in self.buckets.items() if task == Task.NAME
        }
        sorts_map = {sheet: list(found) for sheet, found in self.sorts.items()}
        steps: list[StepSuggestion] = []
        ids = IdGenerator()

        def clone_items(
            items: Sequence[tuple[Change, tuple[Json, ...]]],
        ) -> list[tuple[Change, list[Json]]]:
            return [(change, copy.deepcopy(list(checks))) for change, checks in items]

        def name_steps(sheet: str | None) -> list[StepSuggestion]:
            formulas = (
                [c.formula for c in self.solution.sheets[sheet].cells.values() if c.formula]
                if sheet in self.solution.sheets
                else []
            )
            out: list[StepSuggestion] = []
            for target in list(pending_names):
                pending = pending_names[target]
                ready = [
                    item
                    for item in pending
                    if target == sheet
                    or any(names_used(f, [check["name"] for check in item[1]]) for f in formulas)
                ]
                pending_names[target] = [item for item in pending if item not in ready]
                for change, checks in ready:
                    step = builders.name_step(ids, change, copy.deepcopy(list(checks)))
                    out.append(StepSuggestion(target, Task.NAME, (change,), step))
            return out

        for sheet in self.sheets:
            for item in self.structures.get(sheet or "", ()):
                step = builders.structure_step(ids, sheet, item)
                steps.append(StepSuggestion(sheet, Task.STRUCTURE, (item.change,), step))
            if items := self.buckets.get((sheet, Task.SHEET)):
                steps += builders.build(
                    Task.SHEET, sheet, clone_items(items), sorts_map, self.starter, self.solution, ids
                )
            steps += name_steps(sheet)
            sheet_tasks = SHEET_TASKS
            if (tables := self.buckets.get((sheet, Task.TABLE))) and builders.uses_tables(
                self.solution, sheet
            ):
                steps += builders.build(
                    Task.TABLE, sheet, clone_items(tables), sorts_map, self.starter, self.solution, ids
                )
                sheet_tasks = tuple(task for task in SHEET_TASKS if task != Task.TABLE)
            banded = {task: self.buckets.get((sheet, task), ()) for task in BAND_TASKS}
            sheet_reps = self.replacements.get(sheet or "", ())
            bands = _table_bands(banded, sheet_reps, self.solution, builders)
            for first, last in bands:
                for task in BAND_TASKS:
                    reps = sheet_reps if task == Task.DATA else ()
                    members = [
                        item
                        for item in banded[task]
                        if first <= _item_rows(item[0], reps, builders)[0] <= last
                    ]
                    if not members:
                        continue
                    for part in _split_data_members(members, reps):
                        if isinstance(part, Replacement):
                            step = builders.replacement_step(ids, part, self.starter, self.solution)
                            built = [StepSuggestion(sheet, Task.DATA, part.changes, step)]
                        else:
                            built = builders.build(
                                task,
                                sheet,
                                clone_items(part),
                                sorts_map,
                                self.starter,
                                self.solution,
                                ids,
                            )
                        if len(bands) > 1:  # nhiều bảng trên một trang tính: ghi dải dòng vào tên bước
                            where = f" (dòng {first}–{last})" if first != last else f" (dòng {first})"
                            for built_step in built:
                                built_step.step["title"] = (built_step.step["title"] + where)[:MAX_TITLE]
                        steps += built
            for task in sheet_tasks:
                if items := self.buckets.get((sheet, task)):
                    steps += builders.build(
                        task, sheet, clone_items(items), sorts_map, self.starter, self.solution, ids
                    )
        return self._finalize(steps, list(self.skipped))

    def arrange(
        self,
        groups: Sequence[Sequence[str]],
        *,
        skip_reasons: Mapping[str, str] | None = None,
    ) -> ArrangedSuggestions:
        """Dựng bước theo dàn ý `groups`: tự sửa vi phạm ràng buộc thứ tự và gộp bước con cùng trang."""
        by_id = {entry.item.id: entry for entry in self._entries}
        seen = _validate_outline(groups, by_id)
        skipped = list(self.skipped)
        for entry in self._entries:
            if entry.item.id not in seen:
                reason = (skip_reasons or {}).get(entry.item.id) or OUTLINE_SKIP
                skipped.extend(SkippedChange(change, reason) for change in entry.item.changes)

        ordered = _order_outline(groups, by_id, self._entries, self.solution)
        ids = IdGenerator()
        steps: list[StepSuggestion] = []
        group_of: list[int] = []
        for group_index, item_ids in ordered:
            built = self._build_group([by_id[item_id] for item_id in item_ids], ids)
            merged = merge_steps(built, ids, apart=separate_work)
            steps.extend(merged)
            group_of.extend([group_index] * len(merged))

        suggestions = self._finalize(steps, skipped)
        return ArrangedSuggestions(suggestions, tuple(group_of[: len(suggestions.steps)]))

    def _build_group(self, entries: list[_PlanEntry], ids: IdGenerator) -> list[StepSuggestion]:
        """Chia các mục trong một nhóm dàn ý theo `(trang, loại việc)` giữ thứ tự xuất hiện rồi dựng bước."""
        builders = self._builders
        grouped: dict[tuple[str | None, Task], list[_PlanEntry]] = {}
        for entry in entries:
            grouped.setdefault((entry.item.sheet, entry.item.task), []).append(entry)

        out: list[StepSuggestion] = []
        for (sheet, task), members in grouped.items():
            if task == Task.STRUCTURE:
                for entry in members:
                    if entry.structure is None:
                        continue
                    step = builders.structure_step(ids, sheet, entry.structure)
                    out.append(StepSuggestion(sheet, Task.STRUCTURE, (entry.structure.change,), step))
            elif task == Task.NAME:
                for entry in members:
                    for change, checks in entry.bucket_items:
                        step = builders.name_step(ids, change, copy.deepcopy(list(checks)))
                        out.append(StepSuggestion(sheet, Task.NAME, (change,), step))
            elif task == Task.SORT and sheet is not None:
                selected_sorts = {sheet: [entry.sort for entry in members if entry.sort is not None]}
                bucket_items = [
                    (change, copy.deepcopy(list(checks)))
                    for entry in members
                    for change, checks in entry.bucket_items
                ]
                out += builders.build(
                    task, sheet, bucket_items, selected_sorts, self.starter, self.solution, ids
                )
            elif task == Task.DATA:
                plain: list[tuple[Change, list[Json]]] = []
                for entry in members:
                    if entry.item.replacement is not None:
                        if plain:
                            out += builders.build(task, sheet, plain, {}, self.starter, self.solution, ids)
                            plain = []
                        step = builders.replacement_step(
                            ids, entry.item.replacement, self.starter, self.solution
                        )
                        out.append(StepSuggestion(sheet, Task.DATA, entry.item.changes, step))
                    else:
                        plain.extend(
                            (change, copy.deepcopy(list(checks))) for change, checks in entry.bucket_items
                        )
                if plain:
                    out += builders.build(task, sheet, plain, {}, self.starter, self.solution, ids)
            else:
                bucket_items = [
                    (change, copy.deepcopy(list(checks)))
                    for entry in members
                    for change, checks in entry.bucket_items
                ]
                out += builders.build(task, sheet, bucket_items, {}, self.starter, self.solution, ids)
        return out

    def _finalize(self, steps: list[StepSuggestion], skipped: list[SkippedChange]) -> StepSuggestions:
        """Cắt về `MAX_STEPS`, gắn `kept_formats` và sinh điều kiện toàn bài bảo vệ dữ liệu gốc."""
        for extra in steps[MAX_STEPS:]:
            skipped += [SkippedChange(change, TOO_MANY_SKIP) for change in extra.changes]
        steps = steps[:MAX_STEPS]
        for change, check in self.kept_formats:
            added_to_step = self._builders.keep_format(steps, change, copy.deepcopy(check))
            skipped.append(SkippedChange(change, KEPT_FORMAT_SKIP if added_to_step else NO_CHECK))
        guards = self._builders.untouched_data(self.original, self.solution, set(self.moved)) if steps else ()
        return StepSuggestions(tuple(steps), tuple(skipped), self.total_changes, guards)


def make_plan(
    *,
    structures: Mapping[str, tuple[StructureStep, ...]],
    buckets: Mapping[tuple[str | None, Task], list[tuple[Change, list[Json]]]],
    sorts: Mapping[str, list[Sorting]],
    replacements: Mapping[str, Sequence[Replacement]] | None = None,
    kept_formats: Sequence[tuple[Change, Json]],
    skipped: Sequence[SkippedChange],
    sheets: Sequence[str | None],
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
    original: WorkbookSnapshot,
    moved: Iterable[str],
    total_changes: int,
    builders: StepBuilders,
) -> SuggestionPlan:
    """Đóng băng trạng thái đã gom và đánh mã các mục `PlanItem` theo đúng thứ tự `default()`."""
    frozen_buckets: dict[tuple[str | None, Task], tuple[tuple[Change, tuple[Json, ...]], ...]] = {
        key: tuple((change, tuple(copy.deepcopy(checks))) for change, checks in items)
        for key, items in buckets.items()
    }
    frozen_sorts = {sheet: tuple(found) for sheet, found in sorts.items()}
    frozen_replacements = {sheet: tuple(found) for sheet, found in (replacements or {}).items()}
    frozen_sheets = tuple(sheets)
    entries = _build_entries(
        structures,
        frozen_buckets,
        frozen_sorts,
        frozen_replacements,
        frozen_sheets,
        starter,
        solution,
        builders,
    )
    return SuggestionPlan(
        structures=dict(structures),
        buckets=frozen_buckets,
        sorts=frozen_sorts,
        replacements=frozen_replacements,
        kept_formats=tuple((change, copy.deepcopy(check)) for change, check in kept_formats),
        skipped=tuple(skipped),
        sheets=frozen_sheets,
        starter=starter,
        solution=solution,
        original=original,
        moved=frozenset(moved),
        total_changes=total_changes,
        _builders=builders,
        _entries=entries,
    )


def _item_rows(
    change: Change, replacements: Sequence[Replacement], builders: StepBuilders
) -> tuple[int, int]:
    """Dải dòng của một thay đổi; thay đổi thuộc lượt thay thế dùng cả vùng cột để không bị xẻ band."""
    for rep in replacements:
        if rep.explains(change):
            area = parse_range(rep.area)
            return (area.min_row, area.max_row)
    return builders.rows(change)


def _split_data_members(
    members: Sequence[tuple[Change, tuple[Json, ...]]],
    replacements: Sequence[Replacement],
) -> list[Replacement | list[tuple[Change, tuple[Json, ...]]]]:
    """Tách các lượt Tìm và thay thế với các thay đổi nhập liệu thường theo đúng thứ tự xuất hiện."""
    if not replacements:
        return [list(members)] if members else []
    rep_of = {change: rep for rep in replacements for change in rep.changes}
    out: list[Replacement | list[tuple[Change, tuple[Json, ...]]]] = []
    plain: list[tuple[Change, tuple[Json, ...]]] = []
    seen_reps: set[Replacement] = set()
    for item in members:
        rep = rep_of.get(item[0])
        if rep is None:
            plain.append(item)
            continue
        if rep in seen_reps:
            continue
        seen_reps.add(rep)
        if plain:
            out.append(plain)
            plain = []
        out.append(rep)
    if plain:
        out.append(plain)
    return out


def _build_entries(
    structures: Mapping[str, tuple[StructureStep, ...]],
    buckets: Mapping[tuple[str | None, Task], tuple[tuple[Change, tuple[Json, ...]], ...]],
    sorts: Mapping[str, tuple[Sorting, ...]],
    replacements: Mapping[str, tuple[Replacement, ...]],
    sheets: tuple[str | None, ...],
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
    builders: StepBuilders,
) -> tuple[_PlanEntry, ...]:
    """Sinh danh sách `_PlanEntry` đánh mã `c1`, `c2`… theo đúng trình tự `default()`."""
    pending_names: dict[str | None, list[tuple[Change, tuple[Json, ...]]]] = {
        name: list(items) for (name, task), items in buckets.items() if task == Task.NAME
    }
    entries: list[_PlanEntry] = []

    def add(
        sheet: str | None,
        task: Task,
        changes: tuple[Change, ...],
        *,
        bucket_items: tuple[tuple[Change, tuple[Json, ...]], ...] = (),
        structure: StructureStep | None = None,
        sort: Sorting | None = None,
        replacement: Replacement | None = None,
    ) -> None:
        item = PlanItem(f"c{len(entries) + 1}", sheet, task, changes, replacement=replacement)
        entries.append(_PlanEntry(item, bucket_items, structure, sort))

    def add_bucket(task: Task, sheet: str | None, items: Sequence[tuple[Change, tuple[Json, ...]]]) -> None:
        if task in _GROUPED_TASKS:
            add(sheet, task, tuple(c for c, _ in items), bucket_items=tuple(items))
            return
        if task == Task.SORT and sheet is not None:
            for sort in sorts.get(sheet, ()):
                matched = tuple(
                    (change, checks) for change, checks in items if sort.explains(change, starter, solution)
                )
                add(sheet, Task.SORT, tuple(c for c, _ in matched), bucket_items=matched, sort=sort)
            return
        if task == Task.FORMULA:
            checks_of = dict(items)
            for group in formula_groups([change for change, _ in items], solution):
                add(sheet, task, tuple(group), bucket_items=tuple((c, checks_of[c]) for c in group))
            return
        ordered_items = _ordered_items(task, sheet, items, starter, solution, builders)
        for change, checks in ordered_items:
            add(sheet, task, (change,), bucket_items=((change, checks),))

    for sheet in sheets:
        for step in structures.get(sheet or "", ()):
            add(sheet, Task.STRUCTURE, (step.change,), structure=step)
        if items := buckets.get((sheet, Task.SHEET)):
            add_bucket(Task.SHEET, sheet, items)
        formulas = (
            [c.formula for c in solution.sheets[sheet].cells.values() if c.formula]
            if sheet in solution.sheets
            else []
        )
        for target in list(pending_names):
            pending = pending_names[target]
            ready = [
                item
                for item in pending
                if target == sheet
                or any(names_used(f, [check["name"] for check in item[1]]) for f in formulas)
            ]
            pending_names[target] = [item for item in pending if item not in ready]
            for change, checks in ready:
                add(target, Task.NAME, (change,), bucket_items=((change, checks),))
        sheet_tasks = SHEET_TASKS
        if (tables := buckets.get((sheet, Task.TABLE))) and builders.uses_tables(solution, sheet):
            add_bucket(Task.TABLE, sheet, tables)
            sheet_tasks = tuple(task for task in SHEET_TASKS if task != Task.TABLE)
        banded = {task: buckets.get((sheet, task), ()) for task in BAND_TASKS}
        sheet_reps = replacements.get(sheet or "", ())
        bands = _table_bands(banded, sheet_reps, solution, builders)
        for first, last in bands:
            for task in BAND_TASKS:
                reps = sheet_reps if task == Task.DATA else ()
                members = [
                    item for item in banded[task] if first <= _item_rows(item[0], reps, builders)[0] <= last
                ]
                if not members:
                    continue
                for part in _split_data_members(members, reps):
                    if isinstance(part, Replacement):
                        add(sheet, Task.DATA, part.changes, replacement=part)
                    else:
                        add_bucket(task, sheet, part)
        for task in sheet_tasks:
            if items := buckets.get((sheet, task)):
                add_bucket(task, sheet, items)
    return tuple(entries)


def _table_bands(
    banded: Mapping[Task, Sequence[tuple[Change, tuple[Json, ...]]]],
    replacements: Sequence[Replacement],
    solution: WorkbookSnapshot,
    builders: StepBuilders,
) -> list[tuple[int, int]]:
    """Các dải dòng của từng bảng trên trang; bảng chia nhóm chỉ đổi ở dòng tổng vẫn là một dải."""
    spans = [
        _item_rows(change, replacements if task == Task.DATA else (), builders)
        for task, items in banded.items()
        for change, _ in items
    ]
    spans += repeat_spans([change for change, _ in banded[Task.FORMULA]], solution)
    return builders.bands(spans)


def _ordered_items(
    task: Task,
    sheet: str | None,
    items: Sequence[tuple[Change, tuple[Json, ...]]],
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
    builders: StepBuilders,
) -> list[tuple[Change, tuple[Json, ...]]]:
    """Khớp thứ tự thay đổi của các loại việc theo vùng với đúng thứ tự `default()` dựng ra."""
    if task not in _RANGED_TASKS or len(items) <= 1:
        return list(items)
    cloned = [(change, copy.deepcopy(list(checks))) for change, checks in items]
    ordered_changes = builders.ranged_order(task, sheet, cloned, starter, solution)
    queues: dict[Change, deque[tuple[Change, tuple[Json, ...]]]] = {}
    for pair in items:
        queues.setdefault(pair[0], deque()).append(pair)
    out = [queues[change].popleft() for change in ordered_changes if queues.get(change)]
    for remaining in queues.values():
        out.extend(remaining)
    return out


# ------------------------------------------------------------------ kiểm tra và sắp xếp dàn ý


def _validate_outline(groups: Sequence[Sequence[str]], by_id: Mapping[str, _PlanEntry]) -> set[str]:
    """Kiểm tra dàn ý không có nhóm rỗng, mã lạ hay mã lặp; trả về tập mã đã dùng."""
    seen: set[str] = set()
    for index, group in enumerate(groups, start=1):
        if not group:
            raise ValueError(f"Nhóm thứ {index} trong dàn ý không có mục nào.")
        for item_id in group:
            if item_id not in by_id:
                raise ValueError(f"Không có mã mục {item_id!r} trong kế hoạch gợi ý.")
            if item_id in seen:
                raise ValueError(f"Mã mục {item_id!r} xuất hiện hơn một lần trong dàn ý.")
            seen.add(item_id)
    return seen


def _item_formulas(item: PlanItem, solution: WorkbookSnapshot) -> list[str]:
    """Các công thức trong file đáp án thuộc các thay đổi của mục `FORMULA`."""
    formulas: list[str] = []
    for change in item.changes:
        if change.sheet not in solution.sheets or not change.range:
            continue
        try:
            area = parse_range(change.range)
        except AddressError:
            continue
        sheet = solution.sheets[change.sheet]
        for _, cell in sheet.iter_cells(area):
            if cell.formula:
                formulas.append(cell.formula)
    return formulas


def _item_dependencies(
    selected: set[str],
    entries: tuple[_PlanEntry, ...],
    solution: WorkbookSnapshot,
) -> dict[str, set[str]]:
    """Đồ thị phụ thuộc giữa các mục (`u in deps[v]` nghĩa là `u` phải đứng trước `v`)."""
    active = [entry for entry in entries if entry.item.id in selected]
    deps: dict[str, set[str]] = {entry.item.id: set() for entry in active}

    # 1. Thao tác cấu trúc của một trang giữ thứ tự tương đối ban đầu và đứng trước mọi mục khác của trang đó
    structs_by_sheet: dict[str | None, list[str]] = {}
    for entry in active:
        if entry.item.task == Task.STRUCTURE:
            structs_by_sheet.setdefault(entry.item.sheet, []).append(entry.item.id)
    for sheet, struct_ids in structs_by_sheet.items():
        for prev_id, curr_id in pairwise(struct_ids):
            deps[curr_id].add(prev_id)
        for entry in active:
            if entry.item.sheet == sheet and entry.item.task != Task.STRUCTURE:
                deps[entry.item.id].update(struct_ids)

    # 2. Mục SHEET thêm trang X đứng trước mọi mục của trang X
    for entry in active:
        if entry.item.task != Task.SHEET:
            continue
        added = {c.sheet for c in entry.item.changes if c.kind == ChangeKind.SHEET_ADDED and c.sheet}
        for other in active:
            if other.item.id != entry.item.id and other.item.sheet in added:
                deps[other.item.id].add(entry.item.id)

    # 3. Mục NAME đứng trước mục FORMULA có công thức dùng tên đó
    formula_entries = [
        (entry.item.id, _item_formulas(entry.item, solution))
        for entry in active
        if entry.item.task == Task.FORMULA
    ]
    for entry in active:
        if entry.item.task != Task.NAME:
            continue
        defined = [check["name"] for _, checks in entry.bucket_items for check in checks if "name" in check]
        if not defined:
            continue
        for formula_id, formulas in formula_entries:
            if any(names_used(formula, defined) for formula in formulas):
                deps[formula_id].add(entry.item.id)

    return deps


def _level_split(chunk: list[str], deps: Mapping[str, set[str]]) -> list[list[str]]:
    """Tách một cụm mục thành các tầng theo ràng buộc nội bộ, giữ thứ tự ban đầu trong mỗi tầng."""
    member_set = set(chunk)
    depth: dict[str, int] = {}

    def level_of(node: str) -> int:
        if node not in depth:
            preds = [p for p in deps[node] if p in member_set]
            depth[node] = 0 if not preds else 1 + max(level_of(p) for p in preds)
        return depth[node]

    by_level: dict[int, list[str]] = {}
    for item_id in chunk:
        by_level.setdefault(level_of(item_id), []).append(item_id)
    return [by_level[level] for level in sorted(by_level)]


def _split_internal_constraints(
    group_index: int,
    item_ids: Sequence[str],
    by_id: Mapping[str, _PlanEntry],
    deps: Mapping[str, set[str]],
) -> list[tuple[int, list[str]]]:
    """Tách nhóm vướng ràng buộc với chính nó hoặc chứa thao tác cấu trúc thành các bước liền nhau."""
    # Thao tác cấu trúc không gộp với gì và có thể cần dời độc lập khỏi các mục khác cùng nhóm
    chunks: list[list[str]] = []
    regular: list[str] = []
    for item_id in item_ids:
        if by_id[item_id].item.task == Task.STRUCTURE:
            if regular:
                chunks.append(regular)
                regular = []
            chunks.append([item_id])
        else:
            regular.append(item_id)
    if regular:
        chunks.append(regular)

    out: list[tuple[int, list[str]]] = []
    for chunk in chunks:
        if len(chunk) <= 1:
            out.append((group_index, chunk))
        else:
            out.extend((group_index, part) for part in _level_split(chunk, deps))
    return out


def _group_edges(
    nodes: list[tuple[int, list[str]]], deps: Mapping[str, set[str]]
) -> tuple[dict[int, set[int]], dict[int, set[int]]]:
    """Đồ thị phụ thuộc giữa các nhóm: `(parents, children)` theo chỉ số nút trong `nodes`."""
    owner = {item_id: idx for idx, (_, items) in enumerate(nodes) for item_id in items}
    parents: dict[int, set[int]] = {idx: set() for idx in range(len(nodes))}
    children: dict[int, set[int]] = {idx: set() for idx in range(len(nodes))}
    for v_id, reqs in deps.items():
        v_node = owner[v_id]
        for u_id in reqs:
            u_node = owner[u_id]
            if u_node != v_node:
                parents[v_node].add(u_node)
                children[u_node].add(v_node)
    return parents, children


def _break_group_cycles(
    nodes: list[tuple[int, list[str]]], deps: Mapping[str, set[str]]
) -> list[tuple[int, list[str]]]:
    """Nếu hai nhóm phụ thuộc vòng chéo nhau (mục A trong nhóm 1 → B trong nhóm 2 và C trong nhóm 2 → D
    trong nhóm 1), tách nhóm có nhiều mục để đồ thị nhóm trở thành DAG (đồ thị mục vốn luôn là DAG)."""
    while True:
        parents, children = _group_edges(nodes, deps)
        in_degree = {idx: len(reqs) for idx, reqs in parents.items()}
        ready = [idx for idx, deg in in_degree.items() if deg == 0]
        visited = 0
        while ready:
            node = ready.pop()
            visited += 1
            for child in children[node]:
                in_degree[child] -= 1
                if in_degree[child] == 0:
                    ready.append(child)
        if visited == len(nodes):
            return nodes
        stuck = [idx for idx, deg in in_degree.items() if deg > 0 and len(nodes[idx][1]) > 1]
        target = stuck[-1]
        group_index, items = nodes[target]
        replacement = [(group_index, [item_id]) for item_id in items]
        nodes = [*nodes[:target], *replacement, *nodes[target + 1 :]]


def _order_outline(
    groups: Sequence[Sequence[str]],
    by_id: Mapping[str, _PlanEntry],
    entries: tuple[_PlanEntry, ...],
    solution: WorkbookSnapshot,
) -> list[tuple[int, list[str]]]:
    """Sắp các nhóm dàn ý thỏa mọi ràng buộc thứ tự, dời ít nhất có thể và giữ thứ tự phần còn lại."""
    selected = {item_id for group in groups for item_id in group}
    if not selected:
        return []
    deps = _item_dependencies(selected, entries, solution)
    # Công thức dùng kết quả của nhau: chỉ xếp thứ tự giữa các bước; nằm chung một bước thì `_build` tự xếp
    formulas = {
        entry.item.id: entry.item.changes
        for entry in entries
        if entry.item.id in selected and entry.item.task == Task.FORMULA
    }
    flow = formula_order(formulas, solution)
    nodes: list[tuple[int, list[str]]] = []
    for group_index, group in enumerate(groups):
        nodes.extend(_split_internal_constraints(group_index, group, by_id, deps))
    deps = {item_id: needed | flow.get(item_id, set()) for item_id, needed in deps.items()}
    nodes = _break_group_cycles(nodes, deps)
    parents, children = _group_edges(nodes, deps)

    # Ưu tiên theo vị trí sớm nhất của chính nút hoặc hậu duệ cần nó: kéo nút bị đặt muộn lên ngay trước nút
    # sớm nhất phụ thuộc vào nó, giữ nguyên vị trí các nút không liên quan
    earliest: dict[int, int] = {}

    def min_descendant(node: int) -> int:
        if node not in earliest:
            earliest[node] = min([node, *(min_descendant(child) for child in children[node])])
        return earliest[node]

    in_degree = {idx: len(reqs) for idx, reqs in parents.items()}
    heap: list[tuple[int, int]] = [(min_descendant(idx), idx) for idx, deg in in_degree.items() if deg == 0]
    heapq.heapify(heap)
    ordered: list[tuple[int, list[str]]] = []
    while heap:
        _, node = heapq.heappop(heap)
        ordered.append(nodes[node])
        for child in children[node]:
            in_degree[child] -= 1
            if in_degree[child] == 0:
                heapq.heappush(heap, (min_descendant(child), child))
    return ordered


# ------------------------------------------------------------------ gộp các bước con cùng trang


# Hai việc cùng loại này gộp chung một bước được (in đậm + kẻ viền, nhập hai ô…). Các loại còn lại, bộ dựng đã
# cố ý tách mỗi thao tác một bước: PivotTable (tạo, đưa trường, đổi kiểu…), Table (tạo, đặt tên), lọc…
_SAME_TASK_MERGE = frozenset({Task.DATA, Task.FORMAT, Task.LAYOUT, Task.PAGE})


def separate_work(first: StepSuggestion, second: StepSuggestion) -> bool:
    """Hai bước con là hai việc phải học riêng, dù dàn ý của AI xếp chung một bước."""
    if first.task != second.task or first.task in _SAME_TASK_MERGE:
        return False
    return first.task != Task.FORMULA or not same_formula_work(first.changes, second.changes)


def merge_steps(
    steps: Sequence[StepSuggestion],
    ids: IdGenerator | None = None,
    *,
    apart: Callable[[StepSuggestion, StepSuggestion], bool] = lambda _first, _second: False,
) -> list[StepSuggestion]:
    """Gộp các bước con liền kề cùng trang thành một bước nếu vẫn trong giới hạn lược đồ soạn.

    Bước thao tác cấu trúc (`Task.STRUCTURE` hoặc có khối `operation`) không bao giờ gộp. Vượt giới hạn số
    khối, số điều kiện, số thao tác luồng hoặc số điểm kiểm tra thì giữ thành các bước liền nhau. `apart` trả
    True cho hai bước con không được nằm chung một bước.
    """
    if not steps:
        return []
    out: list[StepSuggestion] = []
    current: StepSuggestion | None = None
    parts: list[StepSuggestion] = []  # các bước con đã nằm trong `current`
    for step in steps:
        copied = StepSuggestion(step.sheet, step.task, step.changes, copy.deepcopy(step.step))
        if _is_unmergeable(copied):
            if current is not None:
                out.append(current)
                current = None
            out.append(copied)
            continue
        if current is None:
            current, parts = copied, [step]
            continue
        merged = (
            _try_merge_pair(current, copied, ids)
            if current.sheet == copied.sheet
            and not _is_unmergeable(current)
            and not any(apart(part, step) for part in parts)
            else None
        )
        if merged is not None:
            current = merged
            parts.append(step)
        else:
            out.append(current)
            current, parts = copied, [step]
    if current is not None:
        out.append(current)
    return out


def _is_unmergeable(suggestion: StepSuggestion) -> bool:
    return suggestion.task == Task.STRUCTURE or any(
        block.get("kind") == "operation" for block in suggestion.step.get("blocks", ())
    )


def _split_blocks(step: Json) -> tuple[Json | None, list[Json], Json | None]:
    """Tách khối `task` đầu, các khối thao tác ở giữa và khối `verify` cuối."""
    blocks = step.get("blocks", [])
    task_block = next((b for b in blocks if b.get("kind") == "task"), None)
    verify_block = next((b for b in reversed(blocks) if b.get("kind") == "verify"), None)
    ops = [b for b in blocks if b is not task_block and b is not verify_block]
    return task_block, ops, verify_block


def _block_guide_actions(block: Json) -> list[str]:
    """Các loại hành động luồng mà một khối sinh ra khi biên dịch (`compile.py`)."""
    kind = block.get("kind")
    if kind == "range":
        role = block.get("role", "target")
        return ["select_cells"] if block.get("in_guide", role == "target") else []
    if kind == "lines":
        return ["select"]
    if kind == "sheet":
        return ["add_sheet"] if block.get("add") else ["select_sheet"]
    if kind == "formula":
        return ["enter_formula"]
    if kind == "fill":
        return ["fill"]
    if kind == "dialog":
        return ["dialog"]
    if kind == "ribbon":
        if not block.get("in_guide", True):
            return []
        return ["observe"] if block.get("observe", False) else ["click"]
    if kind == "raw":
        return [str(item.get("action", "")) for item in block.get("guide_items", ())]
    return []


def _guide_profile(ops: list[Json]) -> tuple[list[str], list[str], str | None]:
    """(tất cả hành động luồng, các hành động sau checkpoint cuối, hành động đầu trước checkpoint đầu)."""
    all_actions: list[str] = []
    tail_actions: list[str] = []
    first_before_cp: str | None = None
    seen_cp = False
    for block in ops:
        if block.get("kind") == "checkpoint":
            tail_actions = []
            seen_cp = True
            continue
        actions = _block_guide_actions(block)
        if actions and first_before_cp is None and not seen_cp:
            first_before_cp = actions[0]
        all_actions.extend(actions)
        tail_actions.extend(actions)
    return all_actions, tail_actions, first_before_cp


def _fresh_block_id(ids: IdGenerator | None, used: set[str]) -> str:
    """Sinh mã khối `bXXXXXX` chưa nằm trong `used` (chỉ gọi khi bước gộp chắc chắn được chọn)."""
    if ids is not None:
        candidate = ids.block()
        while candidate in used:
            candidate = ids.block()
        used.add(candidate)
        return candidate
    counter = 1
    while (candidate := f"b{counter:06d}") in used:
        counter += 1
    used.add(candidate)
    return candidate


def _check_key(check: Json) -> str:
    body = {k: v for k, v in check.items() if k != "id"}
    return json.dumps(body, sort_keys=True, ensure_ascii=False)


def _dedupe_criteria(first: list[Json], second: list[Json], ops_second: list[Json]) -> list[Json]:
    """Khử trùng điều kiện theo nội dung (bỏ qua `id`), giữ bản đã có `id` để không gãy `uses` của cờ."""
    by_key: dict[str, Json] = {}
    remapped: dict[str, str] = {}
    for check in (*first, *second):
        key = _check_key(check)
        existing = by_key.get(key)
        if existing is None or "id" not in existing and "id" in check:
            by_key[key] = check
        elif "id" in existing and "id" in check and existing["id"] != check["id"]:
            remapped[check["id"]] = existing["id"]
    if remapped:
        for block in ops_second:
            if block.get("kind") == "checkpoint" and "uses" in block:
                block["uses"] = list(dict.fromkeys(remapped.get(cid, cid) for cid in block["uses"]))
    return list(by_key.values())


def _truncate_sentences(text: str, limit: int = MAX_TEXT) -> str:
    """Cắt chuỗi dài quá `limit` ký tự ở ranh giới câu cuối cùng vừa khung."""
    if len(text) <= limit:
        return text
    head = text[:limit]
    matches = list(_SENTENCE_END_RE.finditer(head))
    if matches:
        return head[: matches[-1].end()].rstrip()
    cut = head.rfind(" ")
    return head[:cut].rstrip() if cut > 0 else head.rstrip()


def _merge_feedback(first: Sequence[Json], second: Sequence[Json]) -> list[Json]:
    """Nối phản hồi lỗi của hai bước, bỏ các mã lỗi trùng (giữ lời đầu tiên)."""
    seen: set[str] = set()
    out: list[Json] = []
    for item in (*first, *second):
        code = item.get("code", "")
        if code in seen:
            continue
        seen.add(code)
        out.append(copy.deepcopy(item))
    return out


def _checkpoint_message(step: Json) -> str:
    title = str(step.get("title") or "").strip().rstrip(".")
    return f"Đã hoàn thành: {title}."[:MAX_TEXT] if title else "Đã hoàn thành phần trước."


def _gate_checks_between(ops1: list[Json], tail1: list[str], criteria1: list[Json]) -> list[Json] | None:
    """Điều kiện dùng cho Red Flag giữa hai bước con; trả `None` nếu không đặt cờ hợp lệ được."""
    used_in_ops1 = {
        cid for block in ops1 if block.get("kind") == "checkpoint" for cid in block.get("uses", ())
    }
    gate_checks = [c for c in criteria1 if c.get("id") not in used_in_ops1] or criteria1
    if not gate_checks or any(c.get("type") == "observation_only" for c in gate_checks):
        return None
    if tail1 and tail1[-1] in {"select", "select_cells"}:
        types = {c.get("type") for c in gate_checks}
        if types & COMMAND_ONLY_CHECKS and "range_selected" not in types:
            return None
    return gate_checks


def _within_merge_limits(
    ops1: list[Json],
    ops2: list[Json],
    criteria1: list[Json],
    criteria2: list[Json],
    guide_count: int,
    feedback_count: int,
    needs_cp: bool,
) -> bool:
    """Kiểm bước sau khi gộp còn trong mọi giới hạn của lược đồ soạn và kịch bản v1."""
    cp_count = (
        sum(1 for b in ops1 if b.get("kind") == "checkpoint")
        + sum(1 for b in ops2 if b.get("kind") == "checkpoint")
        + (1 if needs_cp else 0)
    )
    notice_count = sum(1 for b in (*ops1, *ops2) if b.get("kind") == "notice")
    block_count = 1 + len(ops1) + (1 if needs_cp else 0) + len(ops2) + 1
    preview = _dedupe_criteria(copy.deepcopy(criteria1), copy.deepcopy(criteria2), copy.deepcopy(ops2))
    cp_types = [
        c.get("type")
        for block in (*ops1, *ops2)
        if block.get("kind") == "checkpoint"
        for c in block.get("criteria", ())
    ]
    all_types = [*cp_types, *(c.get("type") for c in preview)]
    return not (
        block_count > MAX_BLOCKS
        or len(preview) > MAX_CRITERIA
        or guide_count > MAX_GUIDE_ITEMS
        or cp_count > MAX_CHECKPOINTS
        or notice_count > MAX_NOTICES
        or feedback_count > MAX_FEEDBACK
        or all_types.count("learner_answer") > 1
        or ("learner_answer" in all_types and "observation_only" in all_types)
    )


def _try_merge_pair(
    first: StepSuggestion, second: StepSuggestion, ids: IdGenerator | None
) -> StepSuggestion | None:
    """Thử gộp hai bước con cùng trang; trả `None` nếu vượt giới hạn lược đồ hoặc không nối luồng được."""
    task1, ops1, verify1 = _split_blocks(copy.deepcopy(first.step))
    task2, ops2, verify2 = _split_blocks(copy.deepcopy(second.step))
    criteria1 = list(verify1.get("criteria", ())) if verify1 else []
    criteria2 = list(verify2.get("criteria", ())) if verify2 else []

    actions1, tail1, _ = _guide_profile(ops1)
    actions2, _, first_action2 = _guide_profile(ops2)
    needs_cp = (
        bool(actions1)
        and any(action != "select_sheet" for action in tail1)
        and first_action2 in _SELECTION_ACTIONS
    )
    gate_checks = _gate_checks_between(ops1, tail1, criteria1) if needs_cp else []
    if gate_checks is None:
        return None
    feedback = _merge_feedback(first.step.get("feedback", ()), second.step.get("feedback", ()))
    if not _within_merge_limits(
        ops1, ops2, criteria1, criteria2, len(actions1) + len(actions2), len(feedback), needs_cp
    ):
        return None

    # Khử trùng mã khối giữa hai bước (trường hợp gọi `merge_steps` độc lập từ bên ngoài)
    used_block_ids = {b["id"] for b in (task1, *ops1, verify1) if b and "id" in b}
    for block in ops2:
        if block.get("id") in used_block_ids or not block.get("id"):
            block["id"] = _fresh_block_id(ids, used_block_ids)
        else:
            used_block_ids.add(block["id"])

    middle_cp: list[Json] = []
    if needs_cp:
        cp_id = _fresh_block_id(ids, used_block_ids)
        gate_ids: list[str] = []
        for idx, check in enumerate(gate_checks, start=1):
            if not check.get("id"):
                check["id"] = f"{cp_id}_{idx}"
            gate_ids.append(check["id"])
        middle_cp.append(
            {
                "id": cp_id,
                "kind": "checkpoint",
                "uses": list(dict.fromkeys(gate_ids)),
                "pass_message": _checkpoint_message(first.step),
            }
        )

    merged_criteria = _dedupe_criteria(criteria1, criteria2, ops2)
    task_texts = [text for block in (task1, task2) if block and (text := str(block.get("text", "")).strip())]
    if len(task_texts) == 2 and task_texts[1] in task_texts[0]:
        task_texts.pop()  # cùng một công thức ở nhiều vùng: không lặp lại câu y hệt
    task_id = task1["id"] if task1 and task1.get("id") else _fresh_block_id(ids, used_block_ids)
    verify_id = (
        verify1["id"]
        if verify1 and verify1.get("id")
        else (
            verify2["id"]
            if verify2 and verify2.get("id") and verify2["id"] not in used_block_ids
            else _fresh_block_id(ids, used_block_ids)
        )
    )
    merged_blocks: list[Json] = [
        {"id": task_id, "kind": "task", "text": _truncate_sentences(" ".join(task_texts))},
        *ops1,
        *middle_cp,
        *ops2,
        {"id": verify_id, "kind": "verify", "criteria": merged_criteria},
    ]

    titles = list(
        dict.fromkeys(t for step in (first.step, second.step) if (t := str(step.get("title", "")).strip()))
    )
    merged_step: Json = {
        "id": first.step["id"],
        "title": ", ".join(titles)[:MAX_TITLE].rstrip(),
        "blocks": merged_blocks,
    }
    hints = first.step.get("hints") or second.step.get("hints")
    if hints:
        merged_step["hints"] = copy.deepcopy(hints)
    if feedback:
        merged_step["feedback"] = feedback
    return StepSuggestion(first.sheet, first.task, (*first.changes, *second.changes), merged_step)
