"""Danh mục hộp thoại Excel (GĐ6 bước 6.1, spike S2), dùng chung với Web qua `data/dialogs.json`.

Mỗi hộp thoại có nút mở trên Ribbon (idMso), lớp cửa sổ, các tab và điều khiển. Điều khiển trong hộp
thoại Excel không có AutomationId nên Desktop tìm theo loại UIA và tên hiển thị (đổi theo ngôn ngữ giao diện
Office); trình soạn hiện nhãn tiếng Việt. Quy tắc tìm (`match`, `within`, `nth`, `after`) ghi trong mô tả
của file dữ liệu.
"""

import json
from dataclasses import dataclass
from functools import cache
from importlib.resources import files

CONTROL_TYPES = frozenset(
    {
        "ButtonControl",
        "CheckBoxControl",
        "ComboBoxControl",
        "EditControl",
        "ListControl",
        "ListItemControl",
        "MenuControl",
        "MenuItemControl",
        "RadioButtonControl",
        "SpinnerControl",
    }
)


@dataclass(frozen=True)
class DialogOpener:
    control: str  # idMso của nút mở trên Ribbon
    tab: str  # thẻ Ribbon chứa nút


@dataclass(frozen=True)
class DialogTab:
    id: str
    label: str
    uia_names: tuple[str, ...]


@dataclass(frozen=True)
class DialogControl:
    id: str
    type: str  # loại điều khiển UIA (ControlTypeName của uiautomation)
    label: str
    uia_names: tuple[str, ...]
    tab: str | None = None  # None: hiện ở mọi tab (OK, Cancel) hoặc hộp thoại không có tab
    match: str = "exact"  # "prefix": tên có thêm trạng thái phía sau ("Color Automatic")
    within: str | None = None  # mã điều khiển chứa nó, khi tên trùng nơi khác
    nth: int = 1  # lần xuất hiện thứ mấy khi tên vẫn trùng
    after: str | None = None  # điều khiển phải chọn hoặc bấm trước thì điều khiển này mới hiện


@dataclass(frozen=True)
class DialogInfo:
    id: str
    label: str
    class_name: str
    uia_names: tuple[str, ...]
    openers: tuple[DialogOpener, ...]
    tabs: tuple[DialogTab, ...]
    controls: tuple[DialogControl, ...]
    embedded: bool = False  # nằm trong cửa sổ Excel (trang File → Print), không phải cửa sổ riêng
    open_hint: str = ""  # cách mở khi không có nút Ribbon mở thẳng

    def control(self, control_id: str) -> DialogControl | None:
        return next((c for c in self.controls if c.id == control_id), None)

    def tab(self, tab_id: str) -> DialogTab | None:
        return next((t for t in self.tabs if t.id == tab_id), None)


@cache
def _data() -> dict:
    return json.loads(files("excel_core").joinpath("data", "dialogs.json").read_text(encoding="utf-8"))


@cache
def dialog_catalog() -> dict[str, DialogInfo]:
    """Mã hộp thoại (`FormatCells`, `Sort`…) → thông tin hộp thoại."""
    return {
        item["id"]: DialogInfo(
            item["id"],
            item["label"],
            item["class_name"],
            tuple(item["uia_names"]),
            tuple(DialogOpener(**opener) for opener in item["openers"]),
            tuple(DialogTab(t["id"], t["label"], tuple(t["uia_names"])) for t in item["tabs"]),
            tuple(DialogControl(**{**c, "uia_names": tuple(c["uia_names"])}) for c in item["controls"]),
            item.get("embedded", False),
            item.get("open_hint", ""),
        )
        for item in _data()["dialogs"]
    }


@cache
def verified_dialogs() -> dict[str, tuple[str, ...]]:
    """Ngôn ngữ giao diện Office (`en-US`) → các hộp thoại đã kiểm trên Excel thật."""
    out: dict[str, tuple[str, ...]] = {}
    for item in _data()["verified"]:
        out[item["language"]] = (*out.get(item["language"], ()), *item["dialogs"])
    return out


# Động từ của lời dẫn theo loại điều khiển (giống bộ dựng câu trên Web: dialogCatalog.ts)
VERBS = {
    "ListItemControl": "chọn",
    "RadioButtonControl": "chọn",
    "MenuItemControl": "chọn",
    "CheckBoxControl": "đánh dấu",
    "ButtonControl": "bấm",
    "ListControl": "chọn trong",
    "MenuControl": "chọn trong",
}


def display_name(names: tuple[str, ...]) -> str:
    """Tên Excel hiện trên màn hình, bỏ dấu ":" và khoảng trắng cuối ("Category:" → "Category")."""
    return names[0].strip().rstrip(":").strip()


def dialog_instruction(info: DialogInfo, tab_id: str | None, control_id: str | None) -> str:
    """Lời dẫn mặc định của thao tác trong hộp thoại, theo tên Excel hiện (học viên nhìn thấy):
    "Trong hộp thoại Format Cells, tab Number: chọn Currency."."""
    control = info.control(control_id) if control_id else None
    tab = info.tab(tab_id or (control.tab if control else None) or "")
    where = f"Trong {'trang' if info.embedded else 'hộp thoại'} {display_name(info.uia_names)}"
    if control is None:
        return f"{where}, mở tab {display_name(tab.uia_names)}." if tab else f"{where}."
    verb = VERBS.get(control.type, "đặt")
    what = f"{verb} {display_name(control.uia_names)}"
    return f"{where}, tab {display_name(tab.uia_names)}: {what}." if tab else f"{where}: {what}."
