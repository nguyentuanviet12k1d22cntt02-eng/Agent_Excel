r"""Spike S1 phần 3: dấu phân cách tham số khi gõ công thức vào ô.

Máy thử dùng ";" làm dấu phân cách danh sách của Windows (hộp thoại Function Arguments hiện
"number1;number2"). Gõ cùng một công thức bằng ";" và bằng "," rồi Enter (PostMessage): đọc lại Formula
(tiếng Anh, luôn ",") và FormulaLocal qua COM; nếu Excel bật hộp thoại báo lỗi công thức thì ghi lại tiêu đề,
lớp cửa sổ, đóng nó và thoát khỏi ô.

    .venv\Scripts\python spikes\t6-9-cong-thuc-uia\spike_separator.py
"""

import json
import time
from typing import Any

import pythoncom
import win32api
import win32com.client
import win32con
import win32gui
import win32process


def windows_of(pid: int, skip: set[int]) -> list[tuple[int, str, str]]:
    found: list[tuple[int, str, str]] = []

    def collect(hwnd: int, _: Any) -> None:
        if hwnd in skip or not win32gui.IsWindowVisible(hwnd):
            return
        if win32process.GetWindowThreadProcessId(hwnd)[1] == pid:
            found.append((hwnd, win32gui.GetClassName(hwnd), win32gui.GetWindowText(hwnd)))

    win32gui.EnumWindows(collect, None)
    return found


def main() -> None:
    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("Excel.Application")
    pid = win32process.GetWindowThreadProcessId(int(app.Hwnd))[1]
    out: dict[str, Any] = {}
    try:
        international = app.International  # mảng 1-gốc: xlListSeparator = 5, xlDecimalSeparator = 3
        out.update({"list_separator": international[4], "decimal_separator": international[2]})
        app.DisplayAlerts = False
        ws = app.Workbooks.Add().Worksheets(1)
        ws.Range("A1:B3").Value = ((1, 4), (2, 5), (3, 6))
        app.Visible = True
        hwnd = int(app.Hwnd)
        flags = win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER
        win32gui.SetWindowPos(hwnd, 0, -32000, -32000, 1600, 900, flags)
        grid = win32gui.FindWindowEx(win32gui.FindWindowEx(hwnd, 0, "XLDESK", None), 0, "EXCEL7", None)
        known = {h for h, _, _ in windows_of(pid, set())}
        for cell, typed in (("C1", "=SUM(A1:A3;B1)"), ("C2", "=SUM(A1:A3,B1)")):
            ws.Range(cell).Select()
            for ch in typed:
                win32api.PostMessage(grid, win32con.WM_CHAR, ord(ch), 0)
            win32api.PostMessage(grid, win32con.WM_KEYDOWN, win32con.VK_RETURN, 0)
            time.sleep(1.5)
            popups = windows_of(pid, known)
            if popups:
                out[typed] = {"error_dialog": [(c, t) for _, c, t in popups]}
                for popup, _, _ in popups:
                    win32gui.PostMessage(popup, win32con.WM_CLOSE, 0, 0)
                time.sleep(0.5)
                win32api.PostMessage(grid, win32con.WM_KEYDOWN, win32con.VK_ESCAPE, 0)
                time.sleep(0.5)
                out[typed]["cell_after"] = ws.Range(cell).Formula
                continue
            target = ws.Range(cell)
            out[typed] = {
                "formula": target.Formula,
                "formula_local": target.FormulaLocal,
                "value": target.Value,
            }
    finally:
        try:
            for index in range(app.Workbooks.Count, 0, -1):
                app.Workbooks(index).Close(SaveChanges=False)
            app.Quit()
        except Exception as exc:
            out["cleanup_error"] = str(exc)[:200]
        del app
        pythoncom.CoUninitialize()
        time.sleep(2)
        try:
            handle = win32api.OpenProcess(win32con.PROCESS_TERMINATE, False, pid)
            win32api.TerminateProcess(handle, 1)
            out["terminated_pid"] = pid
        except Exception:
            pass
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
