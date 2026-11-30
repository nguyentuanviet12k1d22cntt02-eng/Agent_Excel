"""Chuỗi thao tác dẫn từng bước trên Excel (`step.guide`): chọn đúng cột/dòng → bấm nút → chọn mục trong menu.

Chỉ là logic: luồng giám sát đưa vào vùng đang chọn và mục nào đang hiện trên màn hình, ra chỗ đang dẫn. Chỗ
đang dẫn được tính lại mỗi lần nên tự quay lui khi học viên làm lệch: bỏ chọn vùng (hay chọn sai cột) thì về
bước chọn, đóng menu hay bấm ra ngoài thì về nút mở menu.
"""

import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from excel_core.address import AddressError, column_index, column_letter, parse_range

logger = logging.getLogger(__name__)

_AREA = re.compile(r"^([A-Z]{1,3})?([1-9][0-9]*)?(?::([A-Z]{1,3})?([1-9][0-9]*)?)?$")
_COLUMN = re.compile(r"^[A-Z]{1,3}$")
_CONTROL = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
_SELECT_ACTIONS = {"select", "select_cells", "select_sheet"}
_MAX_COLUMN = 16384  # XFD
_MAX_ROW = 1048576
WHOLE = "*"  # vùng chọn cả dòng khi đang xét cột (hoặc cả cột khi xét dòng): phủ mọi cột/dòng
# Mục guide hỏng hoặc loại thao tác bản Desktop này chưa biết: giữ chỗ (để `checkpoints[].after` vẫn đếm
# đúng vị trí) nhưng không khoanh gì, chỉ hiện lời dẫn kèm ghi chú.
UNSUPPORTED = "unsupported"
UNSUPPORTED_NOTE = "(gia sư chưa dẫn được thao tác này trên Excel)"


@dataclass(frozen=True)
class GuideItem:
    action: str  # select_sheet | select | select_cells | click | observe | unsupported
    text: str
    axis: str | None = None  # select: cols | rows
    lines: tuple[str, ...] = ()
    control: str | None = None  # click: idMso nút Ribbon hoặc mã mục menu
    tab: str | None = None
    range: str | None = None
    sheet: str | None = None  # select_sheet: trang tính cần mở


@dataclass(frozen=True)
class Guide:
    items: tuple[GuideItem, ...]
    sheet: str
    active_index: int | None = None  # Khi định dạng đã đạt, chỉ tiếp vào vùng nhập.


def parse_guide(step: Mapping[str, Any] | None) -> tuple[GuideItem, ...]:
    """Đọc `step.guide`. Mục hỏng (thiếu trục, tên dòng/cột sai, vùng sai...) hay loại thao tác lạ không làm
    luồng giám sát sập: đổi thành mục `unsupported` ở đúng vị trí và ghi log."""
    if step is None:
        return ()
    return tuple(_parse_item(index, item) for index, item in enumerate(step.get("guide", ())))


def _parse_item(index: int, item: Any) -> GuideItem:
    problem = _item_problem(item)
    if problem is None:
        return GuideItem(
            action=item["action"],
            text=item["text"],
            axis=item.get("axis"),
            lines=tuple(item.get("lines", ())),
            control=item.get("control"),
            tab=item.get("tab"),
            range=item.get("range"),
            sheet=item.get("sheet"),
        )
    logger.warning("Bỏ qua thao tác guide[%d]: %s", index, problem)
    text = item.get("text") if isinstance(item, Mapping) else None
    text = text.strip() if isinstance(text, str) and text.strip() else "Thao tác"
    return GuideItem(action=UNSUPPORTED, text=f"{text} {UNSUPPORTED_NOTE}")


def _item_problem(item: Any) -> str | None:
    """Lý do mục guide không dùng được (theo lược đồ v1), None nếu dùng được."""
    if not isinstance(item, Mapping):
        return "không phải đối tượng"
    action, text = item.get("action"), item.get("text")
    if not isinstance(text, str) or not text.strip():
        return "thiếu lời dẫn"
    if action == "select_sheet":
        sheet = item.get("sheet")
        return None if isinstance(sheet, str) and sheet.strip() else "thiếu trang tính"
    if action == "select_cells":
        try:
            parse_range(item.get("range") or "")
        except AddressError, TypeError:
            return f"vùng ô sai: {item.get('range')!r}"
        return None
    if action == "select":
        return _lines_problem(item.get("axis"), item.get("lines"))
    if action in {"click", "observe"}:
        control = item.get("control")
        return None if isinstance(control, str) and _CONTROL.match(control) else f"mã nút sai: {control!r}"
    return f"loại thao tác chưa hỗ trợ: {action!r}"


def _lines_problem(axis: Any, lines: Any) -> str | None:
    if axis not in {"cols", "rows"}:
        return f"trục sai: {axis!r}"
    if not isinstance(lines, list | tuple) or not lines:
        return "thiếu cột/dòng cần chọn"
    for name in lines:
        if not _line_ok(axis, name):
            return f"{'cột' if axis == 'cols' else 'dòng'} sai: {name!r}"
    return None


def _line_ok(axis: str, name: Any) -> bool:
    if not isinstance(name, str):
        return False
    if axis == "rows":
        return name.isdigit() and 1 <= int(name) <= _MAX_ROW
    if not _COLUMN.match(name):
        return False
    try:
        return column_index(name) <= _MAX_COLUMN
    except AddressError:  # vượt cột cuối XFD
        return False


def selected_lines(address: str, axis: str) -> frozenset[str]:
    """Cột (chữ) hoặc dòng (số dạng chữ) mà vùng chọn phủ: "$D:$F", "$D:$E,$H:$H", "$D$5:$F$9", "$5:$7"."""
    lines: set[str] = set()
    for area in re.split(r"[,;]", address.replace("$", "")):
        match = _AREA.match(area.strip())
        if not area.strip() or not match:
            continue
        col1, row1, col2, row2 = match.groups()
        try:
            if axis == "cols":
                if col1 is None:
                    lines.add(WHOLE)
                    continue
                first, last = sorted((column_index(col1), column_index(col2 or col1)))
                lines |= {column_letter(i) for i in range(first, last + 1)}
            else:
                if row1 is None:
                    lines.add(WHOLE)
                    continue
                first, last = sorted((int(row1), int(row2 or row1)))
                lines |= {str(i) for i in range(first, last + 1)}
        except AddressError:
            continue
    return frozenset(lines)


def line_blocks(item: GuideItem) -> list[tuple[str, ...]]:
    """Các nhóm cột (dòng) liền nhau của bước chọn: D, E, H → (D, E), (H). Mỗi nhóm một khung, để không khoanh
    nhầm cả cột F, G nằm giữa (chọn D–E rồi giữ Ctrl chọn thêm H)."""

    def index(name: str) -> int:
        return column_index(name) if item.axis == "cols" else int(name)

    blocks: list[list[str]] = []
    for name in sorted(item.lines, key=index):
        if blocks and index(name) == index(blocks[-1][-1]) + 1:
            blocks[-1].append(name)
        else:
            blocks.append([name])
    return [tuple(block) for block in blocks]


def selection_matches(item: GuideItem, address: str | None) -> bool:
    """Vùng chọn phải khớp đúng vùng ô, cột hoặc dòng của bước đang dẫn."""
    if address is None:
        return False
    if item.range:
        try:
            return parse_range(address) == parse_range(item.range)
        except AddressError:
            return False
    return item.axis is not None and selected_lines(address, item.axis) == set(item.lines)


def position(items: Sequence[GuideItem], selection_ok: bool, shown: Callable[[int], bool]) -> int:
    """Chỗ đang dẫn. Chưa chọn đúng vùng: bước chọn. Đã chọn: nút/mục menu sâu nhất đang hiện trên màn hình
    (mục trong menu chỉ hiện khi menu cha đang mở). `shown(i)` hỏi mục i có đang hiện không."""
    if items and items[0].action in {"select", "select_cells"} and not selection_ok:
        return 0
    # Chỉ xét cặp "chọn → bấm" đầu: các cặp sau (chọn vùng khác rồi bấm nút khác) do cờ kiểm tra đưa tới,
    # nếu không thì nút của cặp cuối cũng đang hiện trên Ribbon sẽ kéo chỗ dẫn nhảy thẳng tới cuối.
    end = next((i for i, item in enumerate(items) if i > 0 and item.action in _SELECT_ACTIONS), len(items))
    controls = [i for i, item in enumerate(items[:end]) if item.action in {"click", "observe"}]
    for index in reversed(controls):
        if shown(index):
            return index
    return controls[0] if controls else 0
