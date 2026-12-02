"""Spike S2 phần 3 (GĐ6 bước 6.4): mục con trong menu thư viện hàm (Math & Trig → SUM…) và menu chuột phải.

1. Thẻ Formulas: mở menu Math & Trig (`FunctionsMathTrigInsertGallery`, ExpandCollapse), ghi các mục đang hiện
   (loại, tên, nằm dưới nút hay ở cửa sổ popup riêng), mục SUM có khung không, có khuất không.
2. Menu chuột phải của ô: mở bằng phím Menu (VK_APPS gửi vào lưới ô của chính phiên Excel), ghi cửa sổ popup và
   các mục.

    .venv\\Scripts\\python spikes\\t6-10-hop-thoai-uia\\spike_menus.py
"""

import json
import time
from pathlib import Path
from typing import Any

import pythoncom
import uiautomation as auto
import win32api
import win32com.client
import win32con
import win32event
import win32gui
import win32process

HERE = Path(__file__).resolve().parent
GALLERIES = [
    "FunctionsMathTrigInsertGallery",
    "FunctionsLogicalInsertGallery",
    "FunctionsTextInsertGallery",
    "FunctionsDateTimeInsertGallery",
    "FunctionsLookupReferenceInsertGallery",
    "FunctionsRecentlyUsedInsertGallery",
    "AutoSumMenu",
]


def item(control: auto.Control, origin: tuple[int, int] = (0, 0)) -> dict[str, Any]:
    r = control.BoundingRectangle
    return {
        "type": control.ControlTypeName,
        "name": control.Name,
        "automation_id": control.AutomationId,
        "class": control.ClassName,
        "rect": [r.left - origin[0], r.top - origin[1], r.width(), r.height()] if r.width() > 0 else None,
        "offscreen": bool(control.IsOffscreen),
    }


def popups(pid: int, main: int) -> list[int]:
    found: list[int] = []

    def visit(hwnd: int, _: Any) -> None:
        if (
            hwnd != main
            and win32gui.IsWindowVisible(hwnd)
            and win32process.GetWindowThreadProcessId(hwnd)[1] == pid
        ):
            found.append(hwnd)

    win32gui.EnumWindows(visit, None)
    return found


def menu_items(root: auto.Control, limit: int = 400) -> list[dict[str, Any]]:
    out = []
    for control, depth in auto.WalkControl(root, maxDepth=12):
        if control.ControlTypeName in ("MenuItemControl", "ListItemControl", "ButtonControl", "MenuControl"):
            out.append({"depth": depth, **item(control)})
            if len(out) >= limit:
                break
    return out


def main() -> None:
    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("Excel.Application")
    pid = win32process.GetWindowThreadProcessId(int(app.Hwnd))[1]
    report: dict[str, Any] = {"excel_build": app.Build, "excel_ui_lcid": app.LanguageSettings.LanguageID(2)}
    try:
        app.DisplayAlerts = False
        ws = app.Workbooks.Add().Worksheets(1)
        ws.Range("A1:A3").Value = ((1,), (2,), (3,))
        app.Visible = True
        main = int(app.Hwnd)
        win32gui.SetWindowPos(
            main, 0, -32000, -32000, 1600, 900, win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER
        )
        ws.Range("A4").Select()
        with auto.UIAutomationInitializerInThread():
            window = auto.ControlFromHandle(main)
            tab = window.Control(searchDepth=12, AutomationId="TabFormulas")
            tab.GetPattern(auto.PatternId.SelectionItemPattern).Select()
            time.sleep(0.5)
            report["galleries"] = {}
            for gallery_id in GALLERIES:
                entry: dict[str, Any] = {}
                button = window.Control(searchDepth=16, AutomationId=gallery_id)
                if not button.Exists(2, 0.05):
                    report["galleries"][gallery_id] = {"error": "không thấy nút"}
                    continue
                entry["button"] = item(button)
                before = set(popups(pid, main))
                pattern = button.GetPattern(auto.PatternId.ExpandCollapsePattern)
                entry["patterns"] = {
                    "expand": pattern is not None,
                    "invoke": button.GetPattern(auto.PatternId.InvokePattern) is not None,
                }
                start = time.perf_counter()
                if pattern is not None:
                    pattern.Expand()
                time.sleep(0.8)
                entry["expand_ms"] = round((time.perf_counter() - start) * 1000)
                entry["state_after"] = pattern.ExpandCollapseState if pattern is not None else None
                entry["under_button"] = menu_items(button)
                entry["under_parent"] = (
                    menu_items(button.GetParentControl()) if button.GetParentControl() else []
                )
                new = [h for h in popups(pid, main) if h not in before]
                entry["popups"] = [
                    {
                        "class": win32gui.GetClassName(h),
                        "title": win32gui.GetWindowText(h),
                        "items": menu_items(auto.ControlFromHandle(h)),
                    }
                    for h in new
                ]
                # Mục SUM: tìm theo tên dưới nút (như Desktop tìm mục menu Ribbon)
                for name in ("SUM", "SUMIF", "ROUND", "IF", "VLOOKUP", "TODAY", "LEFT"):
                    found = button.Control(searchDepth=8, Name=name)
                    if found.Exists(0, 0):
                        entry.setdefault("found", {})[name] = item(found)
                if pattern is not None:
                    pattern.Collapse()
                time.sleep(0.4)
                report["galleries"][gallery_id] = entry

            # Menu chuột phải của ô: phím Menu vào lưới ô
            grid = win32gui.FindWindowEx(win32gui.FindWindowEx(main, 0, "XLDESK", None), 0, "EXCEL7", None)
            auto.ControlFromHandle(grid).SetFocus()
            before = set(popups(pid, main))
            win32api.PostMessage(grid, win32con.WM_KEYDOWN, win32con.VK_APPS, 0)
            win32api.PostMessage(grid, win32con.WM_KEYUP, win32con.VK_APPS, 0xC0000000)
            time.sleep(1.0)
            new = [h for h in popups(pid, main) if h not in before]
            report["context_menu"] = [
                {
                    "class": win32gui.GetClassName(h),
                    "title": win32gui.GetWindowText(h),
                    "items": menu_items(auto.ControlFromHandle(h)),
                }
                for h in new
            ]
            # Cũng thử tìm từ gốc cửa sổ chính và từ desktop UIA
            context = auto.GetRootControl().MenuControl(searchDepth=2, Name="Context Menu")
            report["context_menu_from_root"] = item(context) if context.Exists(0.5, 0.05) else None
            if context.Exists(0, 0):
                report["context_menu_items"] = menu_items(context)
            win32api.PostMessage(grid, win32con.WM_KEYDOWN, win32con.VK_ESCAPE, 0)
            time.sleep(0.4)
    finally:
        try:
            for index in range(app.Workbooks.Count, 0, -1):
                app.Workbooks(index).Close(SaveChanges=False)
            app.Quit()
        except Exception as exc:
            report["cleanup_error"] = str(exc)
        del app
        pythoncom.CoUninitialize()
        handle = win32api.OpenProcess(win32con.PROCESS_TERMINATE | win32con.SYNCHRONIZE, False, pid)
        if win32event.WaitForSingleObject(handle, 10_000) != win32event.WAIT_OBJECT_0:
            win32api.TerminateProcess(handle, 1)
    (HERE / "ket-qua-menu.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
