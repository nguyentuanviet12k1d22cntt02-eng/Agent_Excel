"""Spike S1 (GĐ5 bước 5.1): đọc thanh công thức lúc học viên đang gõ, qua UI Automation.

Mở một phiên Excel riêng (DispatchEx) đặt ngoài màn hình, gửi ký tự vào lưới ô bằng PostMessage (không chiếm
bàn phím của máy), rồi thử các cách đọc nội dung đang gõ: UIA của thanh công thức, cửa sổ sửa ô trong lưới,
COM. Ghi độ trễ mỗi cách đọc. Chạy:

    .venv\\Scripts\\python spikes\\t6-9-cong-thuc-uia\\spike_formula_bar.py

Kết quả in ra màn hình và ghi `ket-qua-thanh-cong-thuc.json` cạnh file này.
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
import win32gui
import win32process

HERE = Path(__file__).resolve().parent
OFFSCREEN = (-32000, -32000, 1600, 900)
TYPED = "=SUM(A1:A3,B"


def move_offscreen(hwnd: int) -> None:
    flags = win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER
    win32gui.SetWindowPos(hwnd, 0, *OFFSCREEN, flags)


def child(parent: int, cls: str) -> int:
    return win32gui.FindWindowEx(parent, 0, cls, None)


def children(hwnd: int) -> list[tuple[int, str, str]]:
    found: list[tuple[int, str, str]] = []
    win32gui.EnumChildWindows(
        hwnd, lambda h, _: found.append((h, win32gui.GetClassName(h), win32gui.GetWindowText(h))), None
    )
    return found


def timed(fn: Any) -> tuple[Any, float]:
    start = time.perf_counter()
    try:
        value = fn()
    except Exception as exc:  # spike: ghi lại mọi lỗi
        value = f"LỖI {type(exc).__name__}: {exc}"
    return value, round((time.perf_counter() - start) * 1000, 1)


def post_text(hwnd: int, text: str) -> None:
    for ch in text:
        win32api.PostMessage(hwnd, win32con.WM_CHAR, ord(ch), 0)


def post_key(hwnd: int, vk: int) -> None:
    win32api.PostMessage(hwnd, win32con.WM_KEYDOWN, vk, 0)
    win32api.PostMessage(hwnd, win32con.WM_KEYUP, vk, 0xC0000000)


def uia_candidates(window: auto.Control) -> list[dict[str, Any]]:
    """Mọi điều khiển có tên/mã/lớp gợi tới thanh công thức, Hộp Tên hay ô đang sửa."""
    keys = ("formula", "name box", "edit", "excel6", "excel<", "insert function", "fx")
    out = []
    for control, depth in auto.WalkControl(window, maxDepth=12):
        text = f"{control.Name} {control.AutomationId} {control.ClassName} {control.ControlTypeName}".lower()
        if any(k in text for k in keys):
            out.append(
                {
                    "depth": depth,
                    "type": control.ControlTypeName,
                    "name": control.Name,
                    "automation_id": control.AutomationId,
                    "class": control.ClassName,
                    "handle": control.NativeWindowHandle,
                }
            )
    return out


def read_value(control: auto.Control) -> str:
    for pattern_id in (
        auto.PatternId.ValuePattern,
        auto.PatternId.TextPattern,
        auto.PatternId.LegacyIAccessiblePattern,
    ):
        pattern = control.GetPattern(pattern_id)
        if pattern is None:
            continue
        if pattern_id == auto.PatternId.ValuePattern:
            return f"Value={pattern.Value!r}"
        if pattern_id == auto.PatternId.TextPattern:
            return f"Text={pattern.DocumentRange.GetText(-1)!r}"
        return f"Legacy={pattern.Value!r}"
    return "không có pattern đọc giá trị"


def main() -> None:
    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("Excel.Application")
    pid = win32process.GetWindowThreadProcessId(int(app.Hwnd))[1]
    report: dict[str, Any] = {
        "excel": {"version": app.Version, "build": app.Build, "ui_lcid": app.LanguageSettings.LanguageID(2)},
        "typed": TYPED,
    }
    try:
        app.DisplayAlerts = False
        wb = app.Workbooks.Add()
        ws = wb.Worksheets(1)
        ws.Range("A1:B3").Value = ((1, 4), (2, 5), (3, 6))
        app.Visible = True
        main_hwnd = int(app.Hwnd)
        move_offscreen(main_hwnd)
        ws.Range("C1").Select()
        desk = child(main_hwnd, "XLDESK")
        grid = child(desk, "EXCEL7")
        report["windows_before"] = [
            (c, t) for _, c, t in children(main_hwnd) if c.startswith(("EXCEL", "XL"))
        ]
        report["ready_before"] = timed(lambda: app.Ready)

        post_text(grid, TYPED)
        time.sleep(1.0)
        report["windows_typing"] = [
            (h, c, t) for h, c, t in children(main_hwnd) if c.startswith(("EXCEL", "XL"))
        ]

        with auto.UIAutomationInitializerInThread():
            window = auto.ControlFromHandle(main_hwnd)
            found, ms = timed(lambda: uia_candidates(window))
            report["uia_walk_ms"] = ms
            report["uia_candidates"] = found
            reads = []
            for item in found if isinstance(found, list) else []:
                control = None
                if item["handle"]:
                    control = auto.ControlFromHandle(item["handle"])
                elif item["automation_id"]:
                    control = window.Control(searchDepth=12, AutomationId=item["automation_id"])
                if control is None or not control.Exists(0, 0):
                    continue
                value, read_ms = timed(lambda c=control: read_value(c))
                reads.append({**item, "value": value, "ms": read_ms})
            report["uia_reads"] = reads

            # Cửa sổ Win32 sửa ô (EXCEL6 là thanh công thức, EXCEL< là ô đang sửa trong lưới)
            win32_reads = []
            for hwnd, cls, _ in children(main_hwnd):
                if cls in ("EXCEL6", "EXCEL<"):
                    value, read_ms = timed(lambda h=hwnd: win32gui.GetWindowText(h))
                    win32_reads.append({"class": cls, "value": value, "ms": read_ms})
            report["win32_reads"] = win32_reads

            # COM trong lúc đang sửa ô: Excel từ chối hay chờ?
            report["com_ready_typing"] = timed(lambda: app.Ready)
            report["com_read_typing"] = timed(lambda: ws.Range("A1").Value)

            # Gõ thêm và đo độ trễ tới khi đọc được ký tự mới
            post_text(grid, "1:B3)")
            start = time.perf_counter()
            seen = None
            for _ in range(100):
                texts = [
                    win32gui.GetWindowText(h) for h, c, _ in children(main_hwnd) if c in ("EXCEL6", "EXCEL<")
                ]
                if any(t.endswith("B1:B3)") for t in texts):
                    seen = round((time.perf_counter() - start) * 1000, 1)
                    break
                time.sleep(0.01)
            report["latency_after_more_typing_ms"] = seen

            post_key(grid, win32con.VK_ESCAPE)
            time.sleep(0.5)
            report["ready_after_escape"] = timed(lambda: app.Ready)
            report["c1_after_escape"] = timed(lambda: ws.Range("C1").Formula)
    finally:
        try:
            for index in range(app.Workbooks.Count, 0, -1):
                app.Workbooks(index).Close(SaveChanges=False)
            app.Quit()
        except Exception as exc:
            report["cleanup_error"] = str(exc)
        app = None  # nhả tham chiếu COM trước CoUninitialize
        pythoncom.CoUninitialize()
        try:
            handle = win32api.OpenProcess(win32con.PROCESS_TERMINATE | win32con.SYNCHRONIZE, False, pid)
            import win32event

            if win32event.WaitForSingleObject(handle, 10_000) != win32event.WAIT_OBJECT_0:
                win32api.TerminateProcess(handle, 1)
        except Exception:
            pass
    out = HERE / "ket-qua-thanh-cong-thuc.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
