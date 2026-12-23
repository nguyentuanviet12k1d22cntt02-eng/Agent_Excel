"""Chuỗi thao tác dẫn từng bước trên Excel (`step.guide`): chọn đúng cột/dòng → bấm nút → chọn mục trong menu,
nhập công thức vào ô, sao chép công thức (GĐ5 bước 5.7), chọn tab và điều khiển trong hộp thoại (GĐ6
bước 6.2).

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
from excel_core.dialog_catalog import dialog_catalog

logger = logging.getLogger(__name__)

_AREA = re.compile(r"^([A-Z]{1,3})?([1-9][0-9]*)?(?::([A-Z]{1,3})?([1-9][0-9]*)?)?$")
_COLUMN = re.compile(r"^[A-Z]{1,3}$")
_CONTROL = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
_SELECT_ACTIONS = {"select", "select_cells", "select_sheet"}
WORK_ACTIONS = {"enter_formula", "fill"}  # thao tác trên trang tính: tiến độ theo ô đã có công thức chưa
# Thêm trang tính mới (bấm + rồi đổi tên tab): tiến độ theo đã có trang tên đó chưa
ADD_SHEET = "add_sheet"
_PROGRESS_ACTIONS = WORK_ACTIONS | {ADD_SHEET}
# Tên Excel tự đặt cho trang vừa thêm (bản tiếng Anh: Sheet2, bản tiếng Việt: Trang tính2)
_DEFAULT_SHEET_NAME = re.compile(r"^(sheet|trang[ _]?tính)\s*[0-9]+$", re.IGNORECASE)
DIALOG = "dialog"  # thao tác trong hộp thoại: chỉ khoanh được khi hộp thoại đang mở
_MAX_COLUMN = 16384  # XFD
_MAX_ROW = 1048576
WHOLE = "*"  # vùng chọn cả dòng khi đang xét cột (hoặc cả cột khi xét dòng): phủ mọi cột/dòng
# Mục guide hỏng hoặc loại thao tác bản Desktop này chưa biết: giữ chỗ (để `checkpoints[].after` vẫn đếm
# đúng vị trí) nhưng không khoanh gì, chỉ hiện lời dẫn kèm ghi chú.
UNSUPPORTED = "unsupported"
UNSUPPORTED_NOTE = "(gia sư chưa dẫn được thao tác này trên Excel)"


@dataclass(frozen=True)
class GuideItem:
    # select_sheet | add_sheet | select | select_cells | click | observe | enter_formula | fill | dialog |
    # unsupported
    action: str
    text: str
    axis: str | None = None  # select: cols | rows
    lines: tuple[str, ...] = ()
    control: str | None = None  # click: idMso nút Ribbon hoặc mã mục menu
    tab: str | None = None
    range: str | None = None
    sheet: str | None = None  # select_sheet: trang tính cần mở; add_sheet: tên trang cần thêm
    formula: str | None = None  # enter_formula: mẫu công thức, đã đổi sang dấu phân cách của máy
    source: str | None = None  # fill: ô nguồn
    method: str | None = None  # fill: fill_handle | copy_paste
    dialog: str | None = None  # dialog: mã hộp thoại trong danh mục (FormatCells…)
    dialog_tab: str | None = None  # dialog: mã tab trong hộp thoại (lấy theo danh mục khi kịch bản bỏ trống)
    stepwise: bool = True  # enter_formula: dẫn từng bước nhỏ lúc gõ (gõ =SUM(, bôi vùng, dấu phân cách…)
    # enter_formula: ý nghĩa tham số (tham số theo dấu phân cách của máy → lời), ghép vào bước nhỏ gõ tham số
    notes: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Guide:
    items: tuple[GuideItem, ...]
    sheet: str
    active_index: int | None = None  # Khi định dạng đã đạt, chỉ tiếp vào vùng nhập.


def local_formula(formula: str, separator: str) -> str:
    """Công thức cú pháp tiếng Anh ("," giữa tham số) hiện theo dấu phân cách của máy học viên: máy dùng dấu
    thập phân "," thì gõ ";" (spike S1). Không đổi dấu phẩy trong chuỗi "..." và tên trang tính '...'."""
    if separator == ",":
        return formula
    out, quote = [], ""
    depth, previous, escaped = 0, "", False  # ngoặc vuông của Excel Table: tbX[[#All],[Giá, VND]]
    for ch in formula:
        if depth:
            # Chỉ đổi dấu phẩy giữa hai cột "],["; dấu phẩy trong tên cột giữ nguyên
            out.append(separator if ch == "," and depth == 1 and previous == "]" else ch)
            if escaped or ch == "'":
                escaped = not escaped
            else:
                depth += (ch == "[") - (ch == "]")
        elif quote:
            quote = "" if ch == quote else quote
            out.append(ch)
        elif ch in "\"'":
            quote = ch
            out.append(ch)
        else:
            depth += ch == "["
            out.append(separator if ch == "," else ch)
        previous = ch
    return "".join(out)


def localize_text(text: str, formulas: Sequence[str], separator: str) -> str:
    """Thay các mẫu công thức xuất hiện trong lời dẫn (gợi ý cấp 4…) bằng dạng theo dấu phân cách của máy."""
    for formula in formulas:
        text = text.replace(formula, local_formula(formula, separator))
    return text


def parse_guide(step: Mapping[str, Any] | None, separator: str = ",") -> tuple[GuideItem, ...]:
    """Đọc `step.guide`. Mục hỏng (thiếu trục, tên dòng/cột sai, vùng sai...) hay loại thao tác lạ không làm
    luồng giám sát sập: đổi thành mục `unsupported` ở đúng vị trí và ghi log. `separator`: dấu phân cách tham
    số của Excel đang chạy, để mẫu công thức trong lời dẫn gõ theo được."""
    if step is None:
        return ()
    return tuple(_parse_item(index, item, separator) for index, item in enumerate(step.get("guide", ())))


def _notes(value: Any, separator: str) -> tuple[tuple[str, str], ...]:
    if not isinstance(value, Mapping):
        return ()
    return tuple(
        (local_formula(key, separator), text.strip())
        for key, text in value.items()
        if isinstance(key, str) and isinstance(text, str) and text.strip()
    )


def _parse_item(index: int, item: Any, separator: str = ",") -> GuideItem:
    problem = _item_problem(item)
    if problem is None:
        formula = item.get("formula")
        text = item["text"]
        if formula:
            text = localize_text(text, [formula], separator)
            formula = local_formula(formula, separator)
        return GuideItem(
            action=item["action"],
            text=text,
            axis=item.get("axis"),
            lines=tuple(item.get("lines", ())),
            control=item.get("control"),
            tab=item.get("tab") if item["action"] != DIALOG else None,
            range=item.get("range"),
            sheet=item.get("sheet"),
            formula=formula,
            source=item.get("from"),
            method=item.get("method", "fill_handle") if item["action"] == "fill" else None,
            stepwise=item.get("stepwise", True) is not False,
            notes=_notes(item.get("notes"), separator),
            **_dialog_fields(item),
        )
    logger.warning("Bỏ qua thao tác guide[%d]: %s", index, problem)
    text = item.get("text") if isinstance(item, Mapping) else None
    text = text.strip() if isinstance(text, str) and text.strip() else "Thao tác"
    return GuideItem(action=UNSUPPORTED, text=f"{text} {UNSUPPORTED_NOTE}")


def _dialog_fields(item: Mapping[str, Any]) -> dict[str, Any]:
    """Mục `dialog`: mã hộp thoại, tab (lấy theo danh mục khi bỏ trống), mã điều khiển; `tab` của GuideItem
    là thẻ Ribbon nên không dùng cho tab trong hộp thoại."""
    if item["action"] != DIALOG:
        return {}
    info = dialog_catalog()[item["dialog"]]
    control = info.control(item["control"]) if item.get("control") else None
    return {
        "dialog": item["dialog"],
        "dialog_tab": item.get("tab") or (control.tab if control else None),
    }


def _dialog_problem(item: Mapping[str, Any]) -> str | None:
    info = dialog_catalog().get(item.get("dialog"))
    if info is None:
        return f"hộp thoại chưa có trong danh mục: {item.get('dialog')!r}"
    tab_id, control_id = item.get("tab"), item.get("control")
    if not tab_id and not control_id:
        return "thiếu tab hoặc điều khiển trong hộp thoại"
    if tab_id and info.tab(tab_id) is None:
        return f"tab {tab_id!r} không có trong hộp thoại {info.id}"
    if control_id:
        control = info.control(control_id)
        if control is None:
            return f"điều khiển {control_id!r} không có trong hộp thoại {info.id}"
        if tab_id and control.tab not in (None, tab_id):
            return f"điều khiển {control_id!r} nằm ở tab {control.tab!r}, không phải {tab_id!r}"
    return None


def _item_problem(item: Any) -> str | None:
    """Lý do mục guide không dùng được (theo lược đồ v1), None nếu dùng được."""
    if not isinstance(item, Mapping):
        return "không phải đối tượng"
    action, text = item.get("action"), item.get("text")
    if not isinstance(text, str) or not text.strip():
        return "thiếu lời dẫn"
    if action in {"select_sheet", ADD_SHEET}:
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
    if action in WORK_ACTIONS:
        for key in ("range", "from") if action == "fill" else ("range",):
            try:
                parse_range(item.get(key) or "")
            except AddressError, TypeError:
                return f"vùng ô sai: {item.get(key)!r}"
        formula = item.get("formula")
        if action == "enter_formula" and not (isinstance(formula, str) and formula.startswith("=")):
            return f"mẫu công thức sai: {formula!r}"
        return None
    if action == DIALOG:
        return _dialog_problem(item)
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


def position(
    items: Sequence[GuideItem],
    selection_ok: bool,
    shown: Callable[[int], bool],
    done: Callable[[int], bool] = lambda _: False,
) -> int:
    """Chỗ đang dẫn. Chưa chọn đúng vùng: bước chọn. Đã chọn: nút/mục menu sâu nhất đang hiện trên màn hình
    (mục trong menu chỉ hiện khi menu cha đang mở). `shown(i)` hỏi mục i có đang hiện không. Nhập, sao chép
    công thức, thêm trang tính: tới thao tác đầu chưa xong (`done(i)`: ô đã có công thức, đã có trang tên
    đó); xong hết thì đứng ở thao tác cuối chờ Red Flag hoặc điều kiện của bước xác nhận. Trong hộp thoại
    (`dialog`, hiện khi hộp thoại đang mở): tới thao tác đầu chưa xong của nhóm thao tác liền nhau trên cùng
    hộp thoại (`done(i)`: đã chọn mục, đã đánh dấu, đã bấm vào ô nhập…); đóng hộp thoại thì quay về nút mở
    nó."""
    if items and items[0].action in {"select", "select_cells"} and not selection_ok:
        return 0
    # Chỉ xét cặp "chọn → bấm" đầu: các cặp sau (chọn vùng khác rồi bấm nút khác) do cờ kiểm tra đưa tới,
    # nếu không thì nút của cặp cuối cũng đang hiện trên Ribbon sẽ kéo chỗ dẫn nhảy thẳng tới cuối.
    end = next((i for i, item in enumerate(items) if i > 0 and item.action in _SELECT_ACTIONS), len(items))
    controls = [i for i, item in enumerate(items[:end]) if item.action in {"click", "observe", DIALOG}]
    for index in reversed(controls):
        if shown(index):
            if items[index].action == DIALOG:
                group = dialog_group(items, index)
                return next((i for i in group if not done(i)), group[-1])
            return index
    work = [i for i, item in enumerate(items[:end]) if item.action in _PROGRESS_ACTIONS]
    undone = next((i for i in work if not done(i)), None)
    candidates = [i for i in (controls[0] if controls else None, undone) if i is not None]
    if candidates:
        return min(candidates)
    return work[-1] if work else 0


def has_sheet(names: Sequence[str], sheet: str) -> bool:
    """Đã có trang tính tên `sheet` (Excel không phân biệt hoa thường tên trang)."""
    wanted = sheet.strip().casefold()
    return any(name.strip().casefold() == wanted for name in names)


def fresh_sheet(names: Sequence[str], baseline: frozenset[str], wanted: Sequence[str]) -> str | None:
    """Trang vừa thêm nhưng chưa đặt tên cần có: trang không có lúc bắt đầu dẫn (`baseline`), hoặc mang tên
    mặc định của Excel (Sheet1, Trang tính1: thêm trước khi gia sư bắt đầu dẫn), không phải trang cần thêm."""
    targets = {name.strip().casefold() for name in wanted}
    candidates = [name for name in names if name.strip().casefold() not in targets]
    return next((name for name in candidates if name not in baseline), None) or next(
        (name for name in candidates if _DEFAULT_SHEET_NAME.match(name.strip())), None
    )


def dialog_group(items: Sequence[GuideItem], index: int) -> list[int]:
    """Các thao tác liền nhau trên cùng hộp thoại chứa thao tác `index` (đang mở thì cùng hiện một lúc)."""
    dialog = items[index].dialog
    first = index
    while first > 0 and items[first - 1].action == DIALOG and items[first - 1].dialog == dialog:
        first -= 1
    last = index
    while last + 1 < len(items) and items[last + 1].action == DIALOG and items[last + 1].dialog == dialog:
        last += 1
    return list(range(first, last + 1))
