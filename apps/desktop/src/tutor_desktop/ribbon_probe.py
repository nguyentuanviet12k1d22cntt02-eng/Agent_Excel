"""Ghi nhận tên, mã và lớp UI Automation của lệnh trên phiên Excel đang mở.

Chế độ ghi nhận của giảng viên (`--record`, GĐ6 bước 6.4): mở menu trên Excel (công cụ tự mở menu của nút
Ribbon có ExpandCollapse; menu chuột phải thì giảng viên tự mở, dùng `--delay`), đọc các mục đang hiện
và gộp vào danh mục Ribbon. Ví dụ:

    .venv\\Scripts\\python -m tutor_desktop.ribbon_probe --record FunctionsMathTrigInsertGallery
        --tab TabFormulas --group GroupFunctionLibrary
    .venv\\Scripts\\python -m tutor_desktop.ribbon_probe --record ContextMenuCell --prefix CellMenu
        --group ContextMenuCell --delay 5
"""

import argparse
import json
import sys
import time
from importlib.resources import files
from pathlib import Path

import pythoncom
import uiautomation as auto
import win32com.client

from excel_core.ribbon_catalog import ribbon_locator
from tutor_desktop.catalog_record import (
    RecordedItem,
    RecordTarget,
    catalog_entries,
    dump_catalog,
    merge_catalog,
)
from tutor_desktop.monitor.excel_link import (
    EXPANDED,
    MENU_ITEM_TYPES,
    MENU_SEARCH_DEPTH,
    UIA_SEARCH_DEPTH,
    context_menu,
    dialog_hwnd,
)

LCID_EN_US = 1033
LANGUAGES = {1033: "en-US", 1066: "vi-VN"}


def _describe(control: auto.Control) -> dict[str, str]:
    return {
        "automation_id": control.AutomationId,
        "name": control.Name,
        "class_name": control.ClassName,
        "control_type": control.ControlTypeName,
    }


def _capture(hwnd: int, control: str, menu: bool) -> dict[str, object]:
    locator = ribbon_locator(control, None)
    if locator and locator.kind == "dialog":
        dialog = dialog_hwnd(hwnd, locator)
        return {"id": control, "element": _describe(auto.ControlFromHandle(dialog)) if dialog else None}

    window = auto.ControlFromHandle(hwnd)
    automation_id = (locator.automation_id if locator else None) or control
    anchor = window.Control(searchDepth=UIA_SEARCH_DEPTH, AutomationId=automation_id)
    if not anchor.Exists(0.2, 0.05):
        return {"id": control, "element": None}
    result: dict[str, object] = {"id": control, "element": _describe(anchor)}
    if menu:
        items = {}
        for root in (anchor, anchor.GetParentControl()):
            if root is None:
                continue
            for item, _ in auto.WalkControl(root, maxDepth=MENU_SEARCH_DEPTH):
                if item.ControlTypeName in MENU_ITEM_TYPES:
                    rect = item.BoundingRectangle
                    if rect.width() > 0 and rect.height() > 0 and item.Name:
                        entry = _describe(item)
                        items[tuple(entry.values())] = entry
        result["menu_items"] = list(items.values())
    return result


def _record(hwnd: int, target: RecordTarget) -> list[RecordedItem]:
    """Các mục đang hiện của menu cần ghi nhận: dưới nút Ribbon (tự mở menu nếu nút có ExpandCollapse) hoặc
    trong menu chuột phải đang mở của tiến trình Excel."""
    locator = ribbon_locator(target.parent, None)
    if locator is not None and locator.kind == "context_menu":
        root = context_menu(hwnd, locator.names)
        if root is None:
            raise SystemExit("Chưa thấy menu chuột phải: mở menu trên Excel rồi chạy lại (dùng --delay).")
    else:
        window = auto.ControlFromHandle(hwnd)
        if target.tab:
            tab = window.Control(searchDepth=UIA_SEARCH_DEPTH, AutomationId=target.tab)
            if tab.Exists(1, 0.05):
                tab.GetPattern(auto.PatternId.SelectionItemPattern).Select()
                time.sleep(0.5)
        root = window.Control(searchDepth=UIA_SEARCH_DEPTH, AutomationId=target.parent)
        if not root.Exists(2, 0.05):
            raise SystemExit(f"Không thấy nút {target.parent} trên Ribbon.")
        pattern = root.GetPattern(auto.PatternId.ExpandCollapsePattern)
        if pattern is not None and pattern.ExpandCollapseState != EXPANDED:
            pattern.Expand()
            time.sleep(0.8)
    items = [
        RecordedItem(control.Name, control.ControlTypeName)
        for control, _ in auto.WalkControl(root, maxDepth=MENU_SEARCH_DEPTH)
        if control.ControlTypeName in MENU_ITEM_TYPES and control.Name
    ]
    pattern = root.GetPattern(auto.PatternId.ExpandCollapsePattern)
    if pattern is not None:
        pattern.Collapse()
    return items


def main() -> int:
    """Ghi JSON chẩn đoán cho lệnh chỉ định, có thể chờ người dùng mở menu hoặc hộp thoại."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", nargs="*", help="Mã lệnh hoặc mã nút mở menu")
    parser.add_argument("--record", metavar="PARENT", help="Ghi nhận các mục của menu PARENT vào danh mục")
    parser.add_argument("--prefix", help="Tiền tố mã mục (mặc định: PARENT)")
    parser.add_argument("--tab", help="Thẻ Ribbon chứa nút mở menu")
    parser.add_argument("--group", help="Nhóm trong bộ chọn của Web (GroupFunctionLibrary, ContextMenuCell)")
    parser.add_argument(
        "--catalog",
        type=Path,
        default=Path(str(files("excel_core").joinpath("data", "ribbon_catalog.json"))),
        help="File danh mục để gộp (mặc định: danh mục của excel_core)",
    )
    parser.add_argument("--menu", action="store_true", help="Ghi thêm các mục menu đang hiện cạnh nút")
    parser.add_argument("--delay", type=int, choices=range(31), default=0, metavar="0..30")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    pythoncom.CoInitialize()
    excel = None
    try:
        excel = win32com.client.GetActiveObject("Excel.Application")
        hwnd = int(excel.Hwnd)
        version = {
            "version": str(excel.Version),
            "build": str(excel.Build),
            "language_id": int(excel.LanguageSettings.LanguageID(2)),
        }
        excel = None
        time.sleep(args.delay)
        with auto.UIAutomationInitializerInThread():
            if args.record:
                target = RecordTarget(args.record, args.prefix or args.record, args.tab, args.group)
                items = _record(hwnd, target)
            else:
                controls = [_capture(hwnd, control, args.menu) for control in args.control]
    finally:
        excel = None
        pythoncom.CoUninitialize()
    if args.record:
        language = LANGUAGES.get(version["language_id"], str(version["language_id"]))
        entries = catalog_entries(items, target, english=version["language_id"] == LCID_EN_US)
        catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
        merged, added = merge_catalog(catalog, entries, {**version, "language": language})
        args.catalog.write_text(dump_catalog(merged), encoding="utf-8", newline="\n")
        sys.stdout.write(f"Ghi nhận {len(entries)} mục của {args.record} ({language}), thêm mới {added}.\n")
        return 0
    output = json.dumps({**version, "controls": controls}, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
