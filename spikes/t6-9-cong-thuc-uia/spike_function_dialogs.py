"""Spike S1 phần 2: độ trễ đọc công thức đang gõ (tìm thẳng theo AutomationId) và hộp thoại hàm.

1. Tìm `FormulaBar` và `CellEdit` theo AutomationId (không quét cả cây), đo thời gian tìm và đọc.
2. Gõ thêm từng ký tự (PostMessage), đo bao lâu sau thì UIA đọc được ký tự mới.
3. Mở hộp thoại Insert Function bằng nút fx (UIA Invoke), liệt kê điều khiển; chọn SUM, OK → Function
   Arguments, liệt kê các ô tham số và đọc giá trị; Hủy.

    .venv\\Scripts\\python spikes\\t6-9-cong-thuc-uia\\spike_function_dialogs.py
"""

import json
import threading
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


def ms_since(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 1)


def post_text(hwnd: int, text: str) -> None:
    for ch in text:
        win32api.PostMessage(hwnd, win32con.WM_CHAR, ord(ch), 0)


def post_key(hwnd: int, vk: int) -> None:
    win32api.PostMessage(hwnd, win32con.WM_KEYDOWN, vk, 0)
    win32api.PostMessage(hwnd, win32con.WM_KEYUP, vk, 0xC0000000)


def text_of(control: auto.Control) -> str:
    pattern = control.GetPattern(auto.PatternId.TextPattern)
    if pattern is not None:
        return pattern.DocumentRange.GetText(-1)
    value = control.GetPattern(auto.PatternId.ValuePattern)
    return value.Value if value is not None else ""


def describe(root: auto.Control, depth: int = 14) -> list[dict[str, Any]]:
    out = []
    for control, level in auto.WalkControl(root, maxDepth=depth):
        if control.ControlTypeName in ("PaneControl", "GroupControl") and not control.Name:
            continue
        item = {
            "depth": level,
            "type": control.ControlTypeName,
            "name": control.Name,
            "automation_id": control.AutomationId,
            "class": control.ClassName,
        }
        if control.ControlTypeName == "EditControl":
            try:
                item["value"] = text_of(control)
            except Exception as exc:
                item["value"] = f"LỖI {exc}"
        out.append(item)
    return out


def invoke_async(control: auto.Control) -> None:
    """Invoke chặn tới khi hộp thoại modal đóng: gọi trong luồng phụ (có khởi tạo UIA riêng)."""

    def run() -> None:
        with auto.UIAutomationInitializerInThread():
            control.GetPattern(auto.PatternId.InvokePattern).Invoke()

    threading.Thread(target=run, daemon=True).start()


def find_dialog(title_part: str, pid: int, timeout: float = 5.0) -> int:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        found = []

        def collect(hwnd: int, _: Any, found: list[int] = found) -> None:
            if win32process.GetWindowThreadProcessId(hwnd)[1] == pid and title_part in win32gui.GetWindowText(
                hwnd
            ):
                found.append(hwnd)

        win32gui.EnumWindows(collect, None)
        if found:
            return found[0]
        time.sleep(0.1)
    return 0


def main() -> None:
    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("Excel.Application")
    pid = win32process.GetWindowThreadProcessId(int(app.Hwnd))[1]
    report: dict[str, Any] = {"excel_ui_lcid": app.LanguageSettings.LanguageID(2)}
    try:
        app.DisplayAlerts = False
        wb = app.Workbooks.Add()
        ws = wb.Worksheets(1)
        ws.Range("A1:B3").Value = ((1, 4), (2, 5), (3, 6))
        app.Visible = True
        main_hwnd = int(app.Hwnd)
        win32gui.SetWindowPos(
            main_hwnd, 0, -32000, -32000, 1600, 900, win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER
        )
        ws.Range("C1").Select()
        grid = win32gui.FindWindowEx(win32gui.FindWindowEx(main_hwnd, 0, "XLDESK", None), 0, "EXCEL7", None)

        with auto.UIAutomationInitializerInThread():
            window = auto.ControlFromHandle(main_hwnd)
            start = time.perf_counter()
            bar = window.Control(searchDepth=4, AutomationId="FormulaBar")
            bar_exists = bar.Exists(2, 0.05)
            report["find_formula_bar"] = {"exists": bar_exists, "ms": ms_since(start)}
            # Độ trễ: gõ từng ký tự, đo tới khi thanh công thức đọc được
            typed = "=VLOOKUP(A1,$A$1:$B$3,2,FALSE)"
            latencies = []
            reads = []
            text = ""
            for i, ch in enumerate(typed):
                post_text(grid, ch)
                start = time.perf_counter()
                want = typed[: i + 1]
                for _ in range(200):
                    read_start = time.perf_counter()
                    text = text_of(bar)
                    reads.append(ms_since(read_start))
                    if text == want:
                        break
                    time.sleep(0.005)
                latencies.append(ms_since(start) if text == want else None)
            report["typing"] = {
                "typed": typed,
                "final_read": text,
                "latency_ms_max": max((x for x in latencies if x is not None), default=None),
                "latency_ms_median": (sorted(x for x in latencies if x is not None) or [None])[
                    len([x for x in latencies if x is not None]) // 2
                ],
                "missed": latencies.count(None),
                "single_read_ms_median": sorted(reads)[len(reads) // 2],
            }
            cell_edit = window.Control(searchDepth=10, AutomationId="CellEdit")
            report["cell_edit_while_typing"] = text_of(cell_edit) if cell_edit.Exists(1, 0.05) else None
            # Con trỏ đang ở tham số nào: vị trí chọn trong TextPattern
            try:
                selection = bar.GetPattern(auto.PatternId.TextPattern).GetSelection()
                report["caret"] = [r.GetText(-1) for r in selection]
            except Exception as exc:
                report["caret"] = f"LỖI {exc}"
            post_key(grid, win32con.VK_ESCAPE)
            time.sleep(0.5)

            # Nút fx cạnh thanh công thức không có tên trong cây UIA: dùng nút Insert Function của thẻ Formulas
            tab = window.Control(searchDepth=12, AutomationId="TabFormulas")
            if tab.Exists(2, 0.05):
                tab.GetPattern(auto.PatternId.SelectionItemPattern).Select()
            start = time.perf_counter()
            fx = window.Control(searchDepth=16, AutomationId="FunctionWizard")
            report["insert_function_button"] = {
                "exists": fx.Exists(3, 0.05),
                "name": fx.Name if fx.Exists(0, 0) else None,
                "ms": ms_since(start),
            }

            # Hộp thoại Insert Function qua nút fx (UIA Invoke, không cần bàn phím)
            if fx.Exists(0, 0):
                invoke_async(fx)
                dialog_hwnd = find_dialog("Insert Function", pid)
                report["insert_function_dialog"] = {
                    "hwnd": dialog_hwnd,
                    "class": win32gui.GetClassName(dialog_hwnd) if dialog_hwnd else None,
                }
                if dialog_hwnd:
                    dialog = auto.ControlFromHandle(dialog_hwnd)
                    report["insert_function_controls"] = describe(dialog)
                    search = dialog.Control(searchDepth=8, ControlType=auto.ControlType.EditControl)
                    items = dialog.Control(searchDepth=8, ControlType=auto.ControlType.ListControl)
                    chosen = None
                    if items.Exists(1, 0.05):
                        for item in items.GetChildren():
                            if item.Name == "SUM":
                                item.GetPattern(auto.PatternId.SelectionItemPattern).Select()
                                chosen = item.Name
                                break
                    report["selected_function"] = chosen
                    ok = dialog.Control(searchDepth=8, ControlType=auto.ControlType.ButtonControl, Name="OK")
                    if ok.Exists(1, 0.05):
                        invoke_async(ok)
                    args_hwnd = find_dialog("Function Arguments", pid)
                    report["function_arguments_dialog"] = {
                        "hwnd": args_hwnd,
                        "class": win32gui.GetClassName(args_hwnd) if args_hwnd else None,
                    }
                    if args_hwnd:
                        args = auto.ControlFromHandle(args_hwnd)
                        report["function_arguments_controls"] = describe(args)
                        report["formula_bar_with_dialog"] = text_of(bar)
                        cancel = args.Control(
                            searchDepth=8, ControlType=auto.ControlType.ButtonControl, Name="Cancel"
                        )
                        if cancel.Exists(1, 0.05):
                            invoke_async(cancel)
                            time.sleep(0.5)
                    elif search.Exists(0, 0):
                        post_key(dialog_hwnd, win32con.VK_ESCAPE)
    finally:
        for hwnd in (find_dialog("Function Arguments", pid, 0.1), find_dialog("Insert Function", pid, 0.1)):
            if hwnd:
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
        time.sleep(0.5)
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
            report["terminated"] = True
    out = HERE / "ket-qua-hop-thoai-ham.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(
        json.dumps(
            {k: v for k, v in report.items() if not k.endswith("_controls")}, ensure_ascii=False, indent=2
        )
    )


if __name__ == "__main__":
    main()
