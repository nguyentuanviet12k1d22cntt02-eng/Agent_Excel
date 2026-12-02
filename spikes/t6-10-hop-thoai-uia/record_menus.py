"""Spike S2 phần 4 (GĐ6 bước 6.4): chạy chế độ ghi nhận của giảng viên trên một phiên Excel riêng để bổ sung
danh mục Ribbon: 5 menu thư viện hàm (thẻ Formulas) và menu chuột phải của ô.

Dùng đúng các hàm của `tutor_desktop.ribbon_probe --record` (giảng viên chạy lệnh đó trên Excel đang mở của
mình); ở đây mở phiên Excel riêng ngoài màn hình, mở menu chuột phải bằng phím Menu gửi vào lưới ô.

    .venv\\Scripts\\python spikes\\t6-10-hop-thoai-uia\\record_menus.py
"""

import json
import time
from importlib.resources import files
from pathlib import Path

import pythoncom
import uiautomation as auto
import win32api
import win32com.client
import win32con
import win32event
import win32gui
import win32process

from tutor_desktop.catalog_record import RecordTarget, catalog_entries, dump_catalog, merge_catalog
from tutor_desktop.monitor.excel_link import context_menu
from tutor_desktop.ribbon_probe import _record

CATALOG = Path(str(files("excel_core").joinpath("data", "ribbon_catalog.json")))
GALLERIES = [
    "FunctionsMathTrigInsertGallery",
    "FunctionsLogicalInsertGallery",
    "FunctionsTextInsertGallery",
    "FunctionsDateTimeInsertGallery",
    "FunctionsLookupReferenceInsertGallery",
]


def main() -> None:
    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("Excel.Application")
    pid = win32process.GetWindowThreadProcessId(int(app.Hwnd))[1]
    version = {"version": str(app.Version), "build": str(int(app.Build)), "language": "en-US"}
    assert app.LanguageSettings.LanguageID(2) == 1033, "script này ghi tên tiếng Anh"
    recorded = []
    try:
        app.DisplayAlerts = False
        ws = app.Workbooks.Add().Worksheets(1)
        app.Visible = True
        main_hwnd = int(app.Hwnd)
        win32gui.SetWindowPos(
            main_hwnd, 0, -32000, -32000, 1600, 900, win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER
        )
        ws.Range("B2").Select()
        with auto.UIAutomationInitializerInThread():
            for gallery in GALLERIES:
                target = RecordTarget(gallery, gallery, "TabFormulas", "GroupFunctionLibrary")
                recorded.append((target, _record(main_hwnd, target)))
                time.sleep(0.4)
            grid = win32gui.FindWindowEx(
                win32gui.FindWindowEx(main_hwnd, 0, "XLDESK", None), 0, "EXCEL7", None
            )
            for _ in range(3):  # phím Menu đôi khi bị bỏ qua khi Excel vừa đóng menu Ribbon: gửi lại
                auto.ControlFromHandle(grid).SetFocus()
                win32api.PostMessage(grid, win32con.WM_KEYDOWN, win32con.VK_APPS, 0)
                win32api.PostMessage(grid, win32con.WM_KEYUP, win32con.VK_APPS, 0xC0000000)
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline and context_menu(main_hwnd, ["Context Menu"]) is None:
                    time.sleep(0.1)
                if context_menu(main_hwnd, ["Context Menu"]) is not None:
                    break
            target = RecordTarget("ContextMenuCell", "CellMenu", None, "ContextMenuCell")
            recorded.append((target, _record(main_hwnd, target)))
            win32api.PostMessage(grid, win32con.WM_KEYDOWN, win32con.VK_ESCAPE, 0)
            time.sleep(0.4)
    finally:
        try:
            for index in range(app.Workbooks.Count, 0, -1):
                app.Workbooks(index).Close(SaveChanges=False)
            app.Quit()
        except Exception as exc:
            print("dọn dẹp:", exc)
        del app
        pythoncom.CoUninitialize()
        handle = win32api.OpenProcess(win32con.PROCESS_TERMINATE | win32con.SYNCHRONIZE, False, pid)
        if win32event.WaitForSingleObject(handle, 10_000) != win32event.WAIT_OBJECT_0:
            win32api.TerminateProcess(handle, 1)
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    for target, items in recorded:
        entries = catalog_entries(items, target, english=True)
        catalog, added = merge_catalog(catalog, entries, version)
        print(f"{target.parent}: {len(entries)} mục, thêm mới {added}")
    CATALOG.write_text(dump_catalog(catalog), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
