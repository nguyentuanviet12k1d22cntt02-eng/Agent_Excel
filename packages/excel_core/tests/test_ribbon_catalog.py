"""Kiểm dữ liệu định vị dùng chung và tính nhất quán của đường dẫn menu."""

import json
import re
from importlib.resources import files

import pytest

from excel_core.ribbon_catalog import (
    COMMANDS,
    LOCATORS,
    MENU_ITEMS,
    SCREEN_IDS,
    menu_parent,
    ribbon_locator,
    same_control,
    screen_candidates,
    screen_control,
)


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


def test_split_buttons_map_to_the_arrow_that_excel_really_shows():
    """Bài Nhân sự kẹt ở "bấm mũi tên ở nút Insert": kịch bản ghi InsertCellstMenu, trên màn hình chỉ có
    InsertCellstMenu_Dropdown, Desktop tìm không ra nên bảo mở thẻ Home mãi."""
    assert screen_control("InsertCellstMenu") == "InsertCellstMenu_Dropdown"
    assert screen_control("HideAndUnhideMenu") == "HideUnhideMenu"
    assert screen_control("Bold") == "Bold"
    assert set(SCREEN_IDS.values()) <= set(COMMANDS)  # bấm vào mũi tên thì bộ ghi nhận ra
    assert not set(SCREEN_IDS.values()) & set(SCREEN_IDS)
    assert screen_candidates("InsertCellstMenu") == ("InsertCellstMenu_Dropdown", "InsertCellstMenu")
    # Nút có cả thân lẫn mũi tên trên màn hình: tìm thân trước, không có thì mũi tên
    assert screen_candidates("CellFillColorPicker") == ("CellFillColorPicker", "CellFillColorPicker_Dropdown")
    assert screen_candidates("Bold") == ("Bold",)


@pytest.mark.parametrize(
    ("expected", "clicked", "same"),
    [
        ("InsertCellstMenu", "InsertCellstMenu_Dropdown", True),
        ("InsertCellstMenu_Dropdown", "InsertCellstMenu_Dropdown", True),
        ("CellFillColorPicker", "CellFillColorPicker_Dropdown", True),
        ("CellFillColorPicker_Dropdown", "CellFillColorPicker", False),
        ("InsertCellstMenu", "TableDeleteRowsAndColumnsMenu_Dropdown", False),
        ("Bold", None, False),
    ],
)
def test_a_click_matches_the_button_of_the_step(expected: str, clicked: str | None, same: bool):
    assert same_control(expected, clicked) is same


def test_menu_commands_know_their_menu_even_without_a_recorded_name():
    assert menu_parent("FillDown", "TabHome") == "FillMenu"
    assert menu_parent("FreezePanes", "TabView") == "ViewFreezePanesGallery"
    assert menu_parent("Filter", "TabData") is None  # nằm thẳng trên thẻ Data
    assert menu_parent("Bold", "TabHome") is None
