"""Chế độ ghi nhận UIA của giảng viên (GĐ6 bước 6.4): đặt mã mục, gộp vào danh mục Ribbon, ghi file giữ định
dạng; danh mục đã có các mục ghi nhận trên Excel thật (không cần Excel)."""

import json
from importlib.resources import files

import pytest

from excel_core.ribbon_catalog import MENU_ITEMS, ribbon_locator
from tutor_desktop.catalog_record import (
    RecordedItem,
    RecordTarget,
    catalog_entries,
    dump_catalog,
    item_id,
    merge_catalog,
)

CATALOG_TEXT = files("excel_core").joinpath("data", "ribbon_catalog.json").read_text(encoding="utf-8")
MATH = RecordTarget(
    "FunctionsMathTrigInsertGallery", "FunctionsMathTrigInsertGallery", "TabFormulas", "GroupFunctionLibrary"
)
CELL = RecordTarget("ContextMenuCell", "CellMenu", None, "ContextMenuCell")
VERSION = {"version": "16.0", "build": "20326", "language": "en-US"}


@pytest.mark.parametrize(
    ("prefix", "name", "expected"),
    [
        ("CellMenu", "Format Cells...", "CellMenu_FormatCells"),
        ("CellMenu", "Get Data from Table/Range...", "CellMenu_GetDataFromTableRange"),
        ("CellMenu", "Pick From Drop-down List...", "CellMenu_PickFromDropDownList"),
        ("Fn", "SUM", "Fn_SUM"),
        ("Fn", "STDEV.S", "Fn_STDEV_S"),
        ("Fn", "LOG10", "Fn_LOG10"),
    ],
)
def test_item_id_is_a_valid_guide_control(prefix: str, name: str, expected: str):
    assert item_id(prefix, name) == expected


def test_item_without_letters_is_rejected():
    with pytest.raises(ValueError, match="không có chữ"):
        item_id("Fn", "...")


def test_entries_skip_duplicates_and_blank_names():
    items = [
        RecordedItem("SUM", "ListItemControl"),
        RecordedItem("SUM", "ListItemControl"),
        RecordedItem(" ", "x"),
    ]
    assert catalog_entries(items, MATH, english=True) == [
        {
            "id": "FunctionsMathTrigInsertGallery_SUM",
            "kind": "menu_item",
            "tab": "TabFormulas",
            "group": "GroupFunctionLibrary",
            "parent": "FunctionsMathTrigInsertGallery",
            "name_en": "SUM",
            "uia_names": ["SUM"],
        }
    ]
    (cell,) = catalog_entries([RecordedItem("Định dạng Ô...", "MenuItemControl")], CELL, english=False)
    assert "name_en" not in cell and "tab" not in cell and cell["uia_names"] == ["Định dạng Ô..."]


def test_merge_adds_new_items_in_order_and_adds_names_from_another_language():
    catalog = {
        "verified": [],
        "controls": [{"id": "A", "kind": "button"}, {"id": "Z", "kind": "button"}],
    }
    english = catalog_entries([RecordedItem("Format Cells...", "MenuItemControl")], CELL, english=True)
    merged, added = merge_catalog(catalog, english, VERSION)
    assert added == 1
    assert [row["id"] for row in merged["controls"]] == ["A", "CellMenu_FormatCells", "Z"]
    assert merged["verified"] == [{**VERSION, "controls": [{"id": "CellMenu_FormatCells"}]}]
    # Excel tiếng Việt ghi nhận cùng mục (mã đặt theo tên tiếng Anh trước đó): chỉ thêm tên
    vietnamese = [{**english[0], "uia_names": ["Định dạng Ô..."]}]
    del vietnamese[0]["name_en"]
    merged, added = merge_catalog(merged, vietnamese, {**VERSION, "language": "vi-VN"})
    assert added == 0
    row = next(r for r in merged["controls"] if r["id"] == "CellMenu_FormatCells")
    assert row["uia_names"] == ["Format Cells...", "Định dạng Ô..."] and row["name_en"] == "Format Cells..."
    assert [b["language"] for b in merged["verified"]] == ["en-US", "vi-VN"]
    assert catalog["controls"] == [
        {"id": "A", "kind": "button"},
        {"id": "Z", "kind": "button"},
    ]  # không sửa bản gốc


def test_dump_keeps_the_catalog_file_format():
    assert dump_catalog(json.loads(CATALOG_TEXT)) == CATALOG_TEXT


@pytest.mark.parametrize(
    ("control", "parent", "name"),
    [
        ("FunctionsMathTrigInsertGallery_SUM", "FunctionsMathTrigInsertGallery", "SUM"),
        ("FunctionsMathTrigInsertGallery_ROUND", "FunctionsMathTrigInsertGallery", "ROUND"),
        ("FunctionsLogicalInsertGallery_IF", "FunctionsLogicalInsertGallery", "IF"),
        ("FunctionsLogicalInsertGallery_AND", "FunctionsLogicalInsertGallery", "AND"),
        ("FunctionsTextInsertGallery_LEFT", "FunctionsTextInsertGallery", "LEFT"),
        ("FunctionsDateTimeInsertGallery_TODAY", "FunctionsDateTimeInsertGallery", "TODAY"),
        ("FunctionsLookupReferenceInsertGallery_VLOOKUP", "FunctionsLookupReferenceInsertGallery", "VLOOKUP"),
        ("CellMenu_FormatCells", "ContextMenuCell", "Format Cells..."),
        ("CellMenu_Insert", "ContextMenuCell", "Insert..."),
    ],
)
def test_recorded_items_are_menu_items_the_desktop_can_find(control: str, parent: str, name: str):
    locator = ribbon_locator(control, None)
    assert locator is not None and locator.kind == "menu_item" and locator.parent == parent
    assert name in locator.names and control in MENU_ITEMS


def test_cell_context_menu_is_found_by_its_uia_name():
    locator = ribbon_locator("ContextMenuCell", None)
    assert locator is not None and locator.kind == "context_menu" and locator.names == ("Context Menu",)


def test_recorded_items_are_listed_as_checked_on_real_excel():
    verified = json.loads(CATALOG_TEXT)["verified"]
    checked = {(c["id"], c.get("tab")) for batch in verified for c in batch["controls"]}
    assert ("FunctionsMathTrigInsertGallery_SUM", "TabFormulas") in checked
    assert ("CellMenu_FormatCells", None) in checked
