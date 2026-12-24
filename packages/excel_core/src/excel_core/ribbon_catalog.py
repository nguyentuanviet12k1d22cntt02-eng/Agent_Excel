"""Đọc dữ liệu nhận diện Ribbon dùng chung với Web, không phụ thuộc Excel hay Windows."""

import json
from dataclasses import dataclass
from importlib.resources import files
from typing import Any

type Json = dict[str, Any]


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
    """Một lệnh của danh mục (dòng có vị trí dễ tìm nhất theo mã): loại, thẻ chứa, nút mở menu và nhãn."""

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
    english = {row["id"]: row["name_en"] for row in reversed(catalog["controls"]) if row.get("name_en")}

    def label(key: str) -> str:
        found = names.get(key) or english.get(key)
        if not found and key.endswith(DROPDOWN):
            base = key.removesuffix(DROPDOWN)
            found = f"Mũi tên menu {names[base]}" if base in names else None
        return found or key

    best: dict[str, tuple[int, Json]] = {}
    for row in catalog["controls"]:
        rank = _place_rank(row)
        if row["id"] not in best or rank > best[row["id"]][0]:
            best[row["id"]] = (rank, row)
    return {
        key: RibbonCommand(key, row["kind"], row.get("tab"), row.get("parent"), label(key))
        for key, (_, row) in best.items()
    }


DROPDOWN = "_Dropdown"


def _place_rank(row: Json) -> int:
    """Vị trí Desktop tìm được nút: thẻ Home trước, rồi thẻ thường, thẻ ngữ cảnh (chỉ hiện khi cần, như thẻ
    Accessibility), cuối cùng dòng không ghi thẻ."""
    if not row.get("tab"):
        return 0
    if row.get("context"):
        return 1
    return 3 if row["tab"] == "TabHome" else 2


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


def _load_parents() -> dict[tuple[str, str], str]:
    """(mã, thẻ) → nút mở menu chứa lệnh, kể cả lệnh chưa ghi nhận tên trên màn hình."""
    parents: dict[tuple[str, str], str] = {}
    for row in _catalog()["controls"]:
        if row["kind"] == "menu_item" and row.get("parent"):
            parents.setdefault((row["id"], row.get("tab") or ""), row["parent"])
    return parents


LOCATORS = _load_locators()
MENU_ITEMS = {key: item for key, item in LOCATORS.items() if item.kind == "menu_item"}
COMMANDS = _load_commands()
PARENTS = _load_parents()
# Nút tách (Insert, Delete, Paste, AutoSum…): bảng mã của Microsoft gọi cả menu là `InsertCellstMenu`, còn
# phần tử bấm được trên Ribbon là mũi tên `InsertCellstMenu_Dropdown`. Bảng này khảo sát trên Excel thật.
SCREEN_IDS: dict[str, str] = _catalog()["screen_ids"]


def ribbon_locator(control: str, tab: str | None) -> RibbonLocator | None:
    """Chọn dữ liệu UIA của lệnh theo thẻ, kể cả khi lệnh có vị trí khác trên Ribbon."""
    item = LOCATORS.get(control)
    if item and (not tab or not item.tab or tab == item.tab):
        return item
    return None


def screen_control(control: str) -> str:
    """Mã của phần tử thật trên Ribbon ứng với mã trong danh mục: mọi khâu (ghi, lưu quy trình, dẫn) dùng
    chung hàm này, để nút soạn trên Web, nút ghi được khi bấm và nút Desktop tìm là một."""
    return SCREEN_IDS.get(control, control)


def screen_candidates(control: str) -> tuple[str, ...]:
    """Các mã cần thử khi tìm nút trên màn hình, theo thứ tự: mã thật, mã gốc, mũi tên của nút."""
    names = (screen_control(control), control, control + DROPDOWN)
    return tuple(name for name in dict.fromkeys(names) if name == control or name in COMMANDS)


def same_control(expected: str | None, clicked: str | None) -> bool:
    """Lần bấm vào `clicked` có phải đúng nút `expected` của bước không (mũi tên của nút cũng tính)."""
    if not expected or not clicked:
        return False
    return screen_control(clicked) in screen_candidates(expected)


def menu_parent(control: str, tab: str | None) -> str | None:
    """Nút mở menu chứa lệnh trên thẻ đó; None khi lệnh nằm thẳng trên Ribbon."""
    if tab:
        return PARENTS.get((control, tab))
    return next((parent for (key, _), parent in PARENTS.items() if key == control), None)


def menu_name(text: str) -> str:
    """Tên mục menu để so: bỏ dấu ba chấm (Column Width...), khoảng trắng thừa, không phân biệt hoa thường."""
    return " ".join(text.replace("…", "").strip().rstrip(".").split()).casefold()
