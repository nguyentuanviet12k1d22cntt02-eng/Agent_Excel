"""Kiểm dữ liệu định vị dùng chung và tính nhất quán của đường dẫn menu."""

import json
import re
from importlib.resources import files

from excel_core.ribbon_catalog import LOCATORS, MENU_ITEMS, ribbon_locator


def test_catalog_keeps_supported_placements_and_valid_menu_paths():
    path = files("excel_core").joinpath("data", "ribbon_catalog.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    ids = {command["id"] for command in data["controls"]}
    assert len(ids) > 1000
    assert all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{1,63}", command) for command in ids)
    assert len({command.get("tab") for command in data["controls"] if command["id"] == "Filter"}) > 1
    assert LOCATORS["NameBox"].automation_id == "13"
    assert MENU_ITEMS["UnmergeCells"].parent == "MergeCenterMenu_Dropdown"
    assert ribbon_locator("UnmergeCells", "TabReview") is None
    # Dòng trong ô Number Format: không có idMso, Desktop tìm theo tên khi ô đang mở
    text = MENU_ITEMS["NumberFormatText"]
    assert (text.parent, text.tab) == ("NumberFormatGallery", "TabHome")
    assert {"Text", "Văn bản"} <= set(text.names)
    assert MENU_ITEMS["NumberFormatsDialog"].parent == "NumberFormatGallery"
    for run in data["verified"]:
        for control in run["controls"]:
            assert any(
                all(row.get(key) == value for key, value in control.items()) for row in data["controls"]
            ), control
    for code, item in LOCATORS.items():
        seen = {code}
        while item.parent:
            assert item.parent in ids and item.parent not in seen
            seen.add(item.parent)
            parent = LOCATORS.get(item.parent)
            if parent is None:
                break
            item = parent
