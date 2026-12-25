"""Gom và xếp thứ tự các vùng công thức trước khi dựng bước.

- Bảng chia nhóm (mỗi bộ phận một cụm dòng) lặp lại cùng một công thức ở nhiều vùng rời của một cột: học viên
  hiểu một lần rồi chép, nên là một bước, không phải mỗi nhóm một bước.
- Công thức dùng ô của công thức khác phải đứng sau: dòng tổng đặt trên các dòng chi tiết (nhóm có tổng ở đầu)
  mà làm trước thì ra 0, học viên làm đúng vẫn bị chấm sai.
"""

import heapq
from collections.abc import Hashable, Iterable, Mapping, Sequence

from excel_core.address import AddressError, CellRange, cell_address, parse_range, split_sheet_reference
from excel_core.diff import Change
from excel_core.formula import FormulaError, parse_formula
from excel_core.names import name_target, names_used
from excel_core.snapshot import WorkbookSnapshot

type Areas = tuple[tuple[str, CellRange], ...]


def formula_order[T: Hashable](
    members: Mapping[T, Sequence[Change]], solution: WorkbookSnapshot
) -> dict[T, set[T]]:
    """`{mục: các mục phải làm trước}` theo ô mà công thức dùng.

    Hai cột dùng lẫn nhau theo từng dòng (số dư đầu, số dư cuối) tạo vòng: bỏ cạnh khép vòng, giữ thứ tự cũ.
    """
    written = {key: _written(changes) for key, changes in members.items()}
    used = {key: _used(changes, solution) for key, changes in members.items()}
    before: dict[T, set[T]] = {key: set() for key in members}
    for key in members:
        for other in members:
            if other != key and _touch(used[key], written[other]) and not _reaches(before, other, key):
                before[key].add(other)
    return before


def ordered[T: Hashable](keys: Sequence[T], before: Mapping[T, set[T]]) -> list[T]:
    """Xếp `keys` sao cho mục phải làm trước đứng trước, còn lại giữ thứ tự cũ."""
    place = {key: index for index, key in enumerate(keys)}
    waiting = {key: sum(other in place for other in before.get(key, ())) for key in keys}
    followers: dict[T, list[T]] = {key: [] for key in keys}
    for key in keys:
        for other in before.get(key, ()):
            if other in place:
                followers[other].append(key)
    ready = [place[key] for key in keys if waiting[key] == 0]
    heapq.heapify(ready)
    out: list[T] = []
    while ready:
        key = keys[heapq.heappop(ready)]
        out.append(key)
        for follower in followers[key]:
            waiting[follower] -= 1
            if waiting[follower] == 0:
                heapq.heappush(ready, place[follower])
    return out


def formula_groups(changes: Sequence[Change], solution: WorkbookSnapshot) -> list[list[Change]]:
    """Các nhóm vùng làm chung một bước, theo thứ tự làm được.

    Chung nhóm khi cùng trang, cùng các cột và cùng công thức tương đối (R1C1). Vùng sau dùng kết quả của một
    việc khác vốn lại cần vùng trước thì không gom được: gom vào là không có thứ tự nào làm xong nhóm.
    """
    groups: dict[int, list[int]] = {}
    homes: dict[Hashable, int] = {}
    alone = formula_order({index: [change] for index, change in enumerate(changes)}, solution)
    for index, change in enumerate(changes):
        key = _repeat_key(change)
        home = homes.get(key) if key is not None else None
        if home is not None and not _through_another(alone, index, groups[home]):
            groups[home].append(index)
            continue
        groups[index] = [index]
        if key is not None:
            homes[key] = index
    grouped = {home: [changes[index] for index in members] for home, members in groups.items()}
    return [grouped[home] for home in ordered(list(grouped), formula_order(grouped, solution))]


def repeat_spans(changes: Iterable[Change], solution: WorkbookSnapshot) -> list[tuple[int, int]]:
    """Dải dòng nối các vùng cùng công thức nằm trong một bảng, để không bị tách thành nhiều cụm bước.

    Cùng bảng là giữa hai vùng không có ô trống nào ở cột đó: hai bảng làm lại cùng một bài vẫn để riêng.
    """
    found = [
        (key, area, change.sheet)
        for change in changes
        if (key := _repeat_key(change)) is not None
        and (area := _parse(change.range)) is not None
        and change.sheet in solution.sheets
    ]
    spans: list[tuple[int, int]] = []
    last: dict[Hashable, CellRange] = {}
    for key, area, sheet in sorted(found, key=lambda item: item[1].min_row):
        previous = last.get(key)
        cells = solution.sheets[sheet]
        if previous is not None and not any(
            cells.cell(cell_address(area.min_col, row)).is_empty
            for row in range(previous.max_row + 1, area.min_row)
        ):
            spans.append((previous.min_row, area.max_row))
        last[key] = area
    return spans


def same_formula_work(first: Iterable[Change], second: Iterable[Change]) -> bool:
    """Hai nhóm vùng công thức có là một việc làm lại ở dòng khác không: cùng các cột và cùng hàm.

    Dòng tổng của từng bộ phận (số dòng khác nhau nên công thức tương đối khác nhau) là một việc; hai cột cùng
    tra bằng VLOOKUP là hai việc.
    """
    return _columns_and_functions(first) == _columns_and_functions(second)


def _columns_and_functions(changes: Iterable[Change]) -> tuple[set[int], set[str]]:
    columns: set[int] = set()
    functions: set[str] = set()
    for change in changes:
        if (area := _parse(change.range)) is not None:
            columns.update(area.cols())
        try:
            tree = parse_formula(change.after.partition(" (R1C1 ")[0])
        except FormulaError:
            continue
        functions.update(tree.functions)
    return columns, functions


def _repeat_key(change: Change) -> Hashable | None:
    area = _parse(change.range)
    _, marker, relative = change.after.partition(" (R1C1 ")
    return (change.sheet, area.min_col, area.max_col, relative) if area is not None and marker else None


def _through_another[T: Hashable](before: Mapping[T, set[T]], start: T, group: Iterable[T]) -> bool:
    """`start` có cần một mục của `group` qua ít nhất một mục khác nằm ngoài nhóm không."""
    inside = set(group)
    queue = [key for key in before[start] if key not in inside]
    return any(_reaches(before, key, goal) for key in queue for goal in inside)


def _reaches[T: Hashable](before: Mapping[T, set[T]], start: T, goal: T) -> bool:
    """`start` có cần `goal` làm trước không (kể cả bắc cầu)."""
    queue, seen = [start], {start}
    while queue:
        key = queue.pop()
        if key == goal:
            return True
        fresh = before[key] - seen
        seen |= fresh
        queue.extend(fresh)
    return False


def _written(changes: Iterable[Change]) -> Areas:
    return tuple(
        (change.sheet.casefold(), area)
        for change in changes
        if change.sheet and (area := _parse(change.range)) is not None
    )


def _used(changes: Iterable[Change], solution: WorkbookSnapshot) -> Areas:
    """Mọi vùng ô mà công thức của các thay đổi dùng tới, kể cả qua tên vùng (cột Table không tính).

    Công thức chép xuống nhiều dòng: tham chiếu cùng vị trí của các dòng gộp thành một vùng bao cho gọn.
    """
    names = {
        name.rsplit("!", 1)[-1].casefold(): (target[0].casefold(), target[1])
        for name, refers_to in (solution.names or {}).items()
        if (target := name_target(refers_to)) is not None
    }
    out: dict[Hashable, tuple[str, CellRange]] = {}
    for change in changes:
        area = _parse(change.range)
        if area is None or change.sheet not in solution.sheets:
            continue
        for _, cell in solution.sheets[change.sheet].iter_cells(area):
            if not cell.formula:
                continue
            try:
                references = parse_formula(cell.formula).references
            except FormulaError:
                continue
            for index, reference in enumerate(references):
                written_sheet, address = split_sheet_reference(reference)
                if (target := _parse(address)) is None:
                    continue
                sheet = (written_sheet or change.sheet).casefold()
                key = (change, index, sheet)
                out[key] = (sheet, out[key][1].union(target) if key in out else target)
            out.update({name: names[name] for name in names_used(cell.formula, names)})
    return tuple(out.values())


def _touch(used: Areas, written: Areas) -> bool:
    return any(a == b and first.intersects(second) for a, first in used for b, second in written)


def _parse(address: str | None) -> CellRange | None:
    try:
        return parse_range(address) if address else None
    except AddressError:
        return None
