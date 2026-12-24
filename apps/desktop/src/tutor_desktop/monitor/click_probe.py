"""Nhận ra thứ giảng viên vừa bấm trên Excel khi ghi thao tác (T6.13): nút Ribbon, mục menu, tab và điều khiển
trong hộp thoại, theo danh mục `ribbon_catalog.json` và `dialogs.json` (cùng danh mục Desktop dùng để dẫn).

Đầu vào là chuỗi phần tử UIA từ phần tử dưới chuột lên tới cửa sổ ngoài cùng; chỉ đọc `ControlTypeName`,
`Name`, `AutomationId`, `ClassName` (và `GetChildren()` của hộp thoại) nên test được bằng cây giả. Bấm vào ô,
tab trang tính, thanh cuộn… trả None: vùng chọn, sửa ô và trang tính được ghi bằng sự kiện COM.
"""

from collections.abc import Callable, Sequence
from typing import Any, Protocol

from excel_core.authoring.record import Action, ActionKind
from excel_core.dialog_catalog import DialogInfo, dialog_catalog
from excel_core.ribbon_catalog import COMMANDS, LOCATORS, MENU_ITEMS, menu_name, same_control
from tutor_desktop.monitor.dialog_locator import find_control, name_matches

# Loại lệnh không phải thao tác cần dẫn: mở thẻ Ribbon (lệnh trên thẻ đã nêu thẻ), khung nhóm
IGNORED_KINDS = frozenset({"tab", "group"})
MENU_ITEM_TYPES = frozenset({"MenuItemControl", "ListItemControl"})
# Thứ bấm được mà chưa có trong danh mục: ghi lại để giảng viên thấy (không vào luồng dẫn)
CLICKABLE_TYPES = frozenset(
    {
        "ButtonControl",
        "SplitButtonControl",
        "MenuItemControl",
        "ListItemControl",
        "CheckBoxControl",
        "RadioButtonControl",
        "HyperlinkControl",
    }
)
RIBBON_DEPTH = 6  # nút Ribbon: phần tử dưới chuột có thể là chữ, hình của nút
AUTOMATION_IDS = {loc.automation_id: key for key, loc in LOCATORS.items() if loc.automation_id}


class Element(Protocol):
    ControlTypeName: str
    Name: str
    AutomationId: str
    ClassName: str

    def GetChildren(self) -> list[Any]: ...  # noqa: N802 — tên theo uiautomation


def classify(
    chain: Sequence[Element],
    *,
    last_ribbon: str | None = None,
    same: Callable[[Any, Any], bool] = lambda a, b: a is b,
) -> Action | None:
    """Thao tác ứng với lần bấm; `chain[0]` là phần tử dưới chuột, `chain[-1]` là cửa sổ ngoài cùng.
    `last_ribbon`: nút vừa bấm trước đó (mục menu trùng tên ở nhiều menu thì chọn mục của menu đó)."""
    for depth, node in enumerate(chain):
        info = _dialog(node)
        if info is not None:
            return _dialog_action(info, node, chain[:depth], same)
    for node in chain[:RIBBON_DEPTH]:
        key = AUTOMATION_IDS.get(node.AutomationId) or node.AutomationId
        command = COMMANDS.get(key)
        if command is not None:
            if command.kind in IGNORED_KINDS:
                return None
            return Action(ActionKind.RIBBON, control=command.id, tab=command.tab)
        if node.ControlTypeName in MENU_ITEM_TYPES and (item := _menu_item(node.Name, last_ribbon)):
            return Action(
                ActionKind.RIBBON, control=item, tab=COMMANDS[item].tab if item in COMMANDS else None
            )
    clicked = chain[0] if chain else None
    if clicked is not None and clicked.ControlTypeName in CLICKABLE_TYPES and clicked.Name.strip():
        return Action(ActionKind.OTHER, name=" ".join(clicked.Name.split()))
    return None


def _dialog(node: Element) -> DialogInfo | None:
    return next(
        (
            info
            for info in dialog_catalog().values()
            if node.ClassName == info.class_name and (info.embedded or node.Name in info.uia_names)
        ),
        None,
    )


def _menu_item(name: str, last_ribbon: str | None) -> str | None:
    # Excel ghi "Column Width...", "Replace...": so như lúc dẫn (bỏ dấu ba chấm), không thì mục đó ghi thành
    # lần bấm không rõ nút
    text = menu_name(name)
    matches = [key for key, item in MENU_ITEMS.items() if text in {menu_name(known) for known in item.names}]
    if not matches:
        return None
    return next((key for key in matches if same_control(MENU_ITEMS[key].parent, last_ribbon)), matches[0])


def _dialog_action(info: DialogInfo, root: Element, inner: Sequence[Element], same: Callable) -> Action:
    """Tab hoặc điều khiển của danh mục chứa phần tử vừa bấm (đi từ phần tử lên tới cửa sổ hộp thoại)."""
    for node in inner:
        if node.ControlTypeName == "TabItemControl":
            tab = next((t for t in info.tabs if node.Name in t.uia_names), None)
            if tab is not None:
                return Action(ActionKind.DIALOG, dialog=info.id, tab=tab.id)
        candidates = [
            c for c in info.controls if c.type == node.ControlTypeName and name_matches(c, node.Name)
        ]
        for control in candidates:
            # Tên trùng nhiều chỗ (ô Color của tab Font, tab Border): chỉ nhận đúng điều khiển danh mục tìm
            if len(candidates) == 1 and not control.within and control.nth == 1:
                return Action(ActionKind.DIALOG, dialog=info.id, control=control.id)
            found = find_control(root, info, control)
            if found is not None and same(found, node):
                return Action(ActionKind.DIALOG, dialog=info.id, control=control.id)
    clicked = inner[0].Name.strip() if inner else ""
    return Action(ActionKind.OTHER, name=f"{info.uia_names[0]}: {clicked}" if clicked else info.uia_names[0])
