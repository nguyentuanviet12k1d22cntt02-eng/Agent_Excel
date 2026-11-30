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


def _load_locators() -> dict[str, RibbonLocator]:
    path = files("excel_core").joinpath("data", "ribbon_catalog.json")
    commands = json.loads(path.read_text(encoding="utf-8"))["controls"]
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


def ribbon_locator(control: str, tab: str | None) -> RibbonLocator | None:
    """Chọn dữ liệu UIA của lệnh theo thẻ, kể cả khi lệnh có vị trí khác trên Ribbon."""
    item = LOCATORS.get(control)
    if item and (not tab or not item.tab or tab == item.tab):
        return item
    return None
