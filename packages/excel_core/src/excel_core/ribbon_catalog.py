"""Đọc dữ liệu nhận diện Ribbon dùng chung với Web, không phụ thuộc Excel hay Windows."""

import json
from dataclasses import dataclass
from importlib.resources import files


@dataclass(frozen=True)
class RibbonLocator:
    """Vị trí đã ghi nhận cho nút, mục menu hoặc cửa sổ hộp thoại Excel."""

    kind: str
    tab: str | None
    parent: str | None
    names: tuple[str, ...]
    automation_id: str | None
    class_name: str | None


@dataclass(frozen=True)
class RibbonCommand:
    """Một lệnh của danh mục (dòng đầu có thẻ theo mã): loại, thẻ chứa, nút mở menu và nhãn hiển thị."""

    id: str
    kind: str
    tab: str | None
    parent: str | None
    label: str  # tên tiếng Việt của trình soạn, không có thì tên tiếng Anh, không có nữa thì mã


def _catalog() -> dict:
    path = files("excel_core").joinpath("data", "ribbon_catalog.json")
    return json.loads(path.read_text(encoding="utf-8"))


def _load_commands() -> dict[str, RibbonCommand]:
    catalog = _catalog()
    names = catalog.get("names_vi", {})
    commands: dict[str, RibbonCommand] = {}
    for row in catalog["controls"]:
        label = names.get(row["id"]) or row.get("name_en") or row["id"]
        command = RibbonCommand(row["id"], row["kind"], row.get("tab"), row.get("parent"), label)
        known = commands.get(row["id"])
        if known is None or (known.tab is None and command.tab is not None):
            commands[row["id"]] = command  # ưu tiên dòng có thẻ (vị trí trên Ribbon mà Desktop tìm được)
    return commands


def _load_locators() -> dict[str, RibbonLocator]:
    commands = _catalog()["controls"]
    return {
        row["id"]: RibbonLocator(
            row["kind"],
            row.get("tab"),
            row.get("parent"),
            tuple(row.get("uia_names", ())),
            row.get("automation_id"),
            row.get("class_name"),
        )
        for row in commands
        if row.get("uia_names") or row.get("automation_id")
    }


LOCATORS = _load_locators()
MENU_ITEMS = {key: item for key, item in LOCATORS.items() if item.kind == "menu_item"}
COMMANDS = _load_commands()


def ribbon_locator(control: str, tab: str | None) -> RibbonLocator | None:
    """Chọn dữ liệu UIA của lệnh theo thẻ, kể cả khi lệnh có vị trí khác trên Ribbon."""
    item = LOCATORS.get(control)
    if item and (not tab or not item.tab or tab == item.tab):
        return item
    return None
