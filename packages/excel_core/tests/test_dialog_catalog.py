"""Danh mục hộp thoại (GĐ6 bước 6.1): dữ liệu nhất quán, nút mở có trong danh mục Ribbon."""

import json
from importlib.resources import files

import pytest

from excel_core.dialog_catalog import CONTROL_TYPES, dialog_catalog, verified_dialogs

DIALOGS = sorted(dialog_catalog())


def ribbon_ids() -> set[str]:
    data = json.loads(files("excel_core").joinpath("data", "ribbon_catalog.json").read_text(encoding="utf-8"))
    return {row["id"] for row in data["controls"]}


def test_catalog_has_the_four_dialogs_checked_on_real_excel():
    assert set(verified_dialogs()["en-US"]) >= {"FormatCells", "Sort", "PageSetup", "InsertChart"}
    assert set(verified_dialogs()["en-US"]) <= set(dialog_catalog())


@pytest.mark.parametrize("dialog_id", DIALOGS)
def test_dialog_is_consistent(dialog_id):
    info = dialog_catalog()[dialog_id]
    assert info.label and info.class_name and info.uia_names
    assert info.openers and {o.control for o in info.openers} <= ribbon_ids()
    assert all(o.tab.startswith("Tab") for o in info.openers)
    tab_ids = [t.id for t in info.tabs]
    control_ids = [c.id for c in info.controls]
    assert len(tab_ids) == len(set(tab_ids))
    assert len(control_ids) == len(set(control_ids))
    assert {"ok", "cancel"} <= set(control_ids)
    for tab in info.tabs:
        assert tab.label and tab.uia_names
    for control in info.controls:
        assert control.label and all(control.uia_names), control.id
        assert control.type in CONTROL_TYPES, control.id
        assert control.match in {"exact", "prefix"}, control.id
        assert control.nth >= 1, control.id
        assert control.tab is None or control.tab in tab_ids, control.id
        for ref in (control.within, control.after):
            if ref is not None:
                other = info.control(ref)
                assert other is not None, (control.id, ref)
                # Điều khiển tham chiếu phải hiện cùng lúc: cùng tab hoặc hiện ở mọi tab
                assert other.tab in (None, control.tab), (control.id, ref)


def test_names_that_repeat_in_a_tab_are_told_apart():
    """Hai điều khiển cùng loại, cùng tên trong một tab phải phân biệt bằng `within`, `nth` hoặc `after`."""
    for info in dialog_catalog().values():
        seen: dict[tuple, str] = {}
        for control in info.controls:
            for name in control.uia_names:
                key = (control.tab, control.type, name, control.within, control.nth, control.after)
                assert key not in seen, (info.id, control.id, seen.get(key))
                seen[key] = control.id


def test_lookup_helpers():
    info = dialog_catalog()["FormatCells"]
    assert info.tab("number").uia_names == ("Number",)
    currency = info.control("category_currency")
    assert currency.within == "category" and currency.tab == "number"
    assert info.control("decimal_places").after == "category_currency"
    assert info.control("font_color").match == "prefix"
    assert info.control("nope") is None
