"""Ghi nhận tên, mã và lớp UI Automation của lệnh trên phiên Excel đang mở."""

import argparse
import json
import sys
import time
from pathlib import Path

import pythoncom
import uiautomation as auto
import win32com.client

from excel_core.ribbon_catalog import ribbon_locator
from tutor_desktop.monitor.excel_link import MENU_ITEM_TYPES, MENU_SEARCH_DEPTH, UIA_SEARCH_DEPTH, dialog_hwnd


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


def main() -> int:
    """Ghi JSON chẩn đoán cho lệnh chỉ định, có thể chờ người dùng mở menu hoặc hộp thoại."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", nargs="+", help="Mã lệnh hoặc mã nút mở menu")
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
            controls = [_capture(hwnd, control, args.menu) for control in args.control]
    finally:
        excel = None
        pythoncom.CoUninitialize()
    output = json.dumps({**version, "controls": controls}, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
