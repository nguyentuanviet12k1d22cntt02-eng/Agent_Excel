"""Tìm tab và điều khiển trong hộp thoại Excel theo danh mục `dialogs.json` (GĐ6 bước 6.2, spike S2).

Điều khiển trong hộp thoại không có AutomationId: tìm theo loại UIA + tên hiển thị, với các quy tắc của danh
mục (`match`, `within`, `nth`, `after`). Chỉ là logic trên cây điều khiển (đối tượng có `ControlTypeName`,
`Name`, `GetChildren()` như `uiautomation.Control`) nên test được bằng cây giả, không cần Excel.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any, Protocol

from excel_core.dialog_catalog import DialogControl, DialogInfo

WALK_DEPTH = 16
# Không đi vào danh sách khi tìm điều khiển khác mục danh sách: tab Font có ~1.500 tên phông, duyệt cả cây
# mất ~7 s (spike S2). Ô chọn của hộp thoại Sort nằm trong DataGrid nên không bỏ qua DataGrid.
LIST_TYPES = frozenset({"ListControl", "MenuControl"})
LIST_ITEM_TYPES = frozenset({"ListItemControl", "MenuItemControl"})
# Điều khiển "xong" khi được chọn (SelectionItem) hoặc được đánh dấu (Toggle); còn lại xong khi học viên đã
# bấm vào (có tiêu điểm bàn phím): ô nhập, ô chọn, nút
SELECTABLE = frozenset({"ListItemControl", "RadioButtonControl", "TabItemControl"})
TOGGLE = frozenset({"CheckBoxControl"})


class Node(Protocol):
    ControlTypeName: str
    Name: str

    def GetChildren(self) -> list[Any]: ...  # noqa: N802 — tên theo uiautomation


@dataclass(frozen=True)
class DialogHit:
    node: Any
    kind: str  # "control": đúng chỗ cần thao tác | "tab": mở tab trước | "parent": chọn mục `after` trước
    control: DialogControl | None  # điều khiển của danh mục ứng với node (None khi node là tab)


def name_matches(control: DialogControl, name: str) -> bool:
    if control.match == "prefix":
        return any(name.startswith(n) for n in control.uia_names)
    return name in control.uia_names


def walk(root: Node, prune: bool, depth: int = 0) -> Iterator[Any]:
    """Duyệt cây theo thứ tự trước (đúng thứ tự `nth` của danh mục)."""
    for child in root.GetChildren():
        yield child
        if depth < WALK_DEPTH and not (prune and child.ControlTypeName in LIST_TYPES):
            yield from walk(child, prune, depth + 1)


def find_control(root: Node, info: DialogInfo, control: DialogControl) -> Any | None:
    """Điều khiển đúng loại và tên, trong vùng chứa `within` (nếu có), lần xuất hiện thứ `nth`."""
    if control.within:
        container_spec = info.control(control.within)
        container = find_control(root, info, container_spec) if container_spec else None
        if container is None:
            return None
        root = container
    seen = 0
    for node in walk(root, prune=control.type not in LIST_ITEM_TYPES):
        if node.ControlTypeName == control.type and name_matches(control, node.Name):
            seen += 1
            if seen == control.nth:
                return node
    return None


def find_tab(root: Node, names: tuple[str, ...]) -> Any | None:
    return next(
        (n for n in walk(root, prune=True) if n.ControlTypeName == "TabItemControl" and n.Name in names), None
    )


def locate(
    root: Node,
    info: DialogInfo,
    tab_id: str | None,
    control_id: str | None,
    is_selected: Callable[[Any], bool],
) -> DialogHit | None:
    """Chỗ cần khoanh: tab chưa mở thì tab; điều khiển chưa hiện (cần chọn mục khác trước) thì mục đó;
    None khi không tìm được (danh mục sai so với bản Excel này, ngôn ngữ giao diện khác)."""
    control = info.control(control_id) if control_id else None
    tab_id = tab_id or (control.tab if control else None)
    tab = info.tab(tab_id) if tab_id else None
    if tab is not None:
        tab_node = find_tab(root, tab.uia_names)
        if tab_node is None:
            return None
        if control is None or not is_selected(tab_node):
            return DialogHit(tab_node, "control" if control is None else "tab", None)
    if control is None:
        return None
    node = find_control(root, info, control)
    if node is not None:
        return DialogHit(node, "control", control)
    trigger = info.control(control.after) if control.after else None
    if trigger is not None:
        node = find_control(root, info, trigger)
        if node is not None:
            return DialogHit(node, "parent", trigger)
    return None


def is_done(hit: DialogHit, selected: bool, toggled: bool, focused: bool) -> bool:
    """Thao tác trong hộp thoại đã làm: tab đã mở, mục đã chọn, ô đã đánh dấu; ô nhập, ô chọn, nút: đã bấm
    vào (có tiêu điểm). Đang chỉ vào tab hay mục phải chọn trước thì chưa xong."""
    if hit.kind != "control":
        return False
    kind = hit.node.ControlTypeName
    if kind in SELECTABLE:
        return selected
    if kind in TOGGLE:
        return toggled
    return focused
