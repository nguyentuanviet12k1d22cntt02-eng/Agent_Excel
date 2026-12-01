"""Spike S2 phần 2: kiểm `excel_core/data/dialogs.json` trên Excel thật.

Mở từng hộp thoại bằng nút đầu tiên trong `openers`, chọn lần lượt từng tab, làm thao tác `after` (chọn mục, bấm
nút) rồi tìm **mọi** điều khiển đúng theo quy tắc của danh mục (loại UIA + tên, `match`, `within`, `nth`); ghi
điều khiển nào tìm thấy, khung so với hộp thoại và thời gian tìm. Đây là bản thử bộ định vị cho bước 6.2.

    .venv\\Scripts\\python spikes\\t6-10-hop-thoai-uia\\check_catalog.py
"""

import json
import sys
import time
from collections.abc import Iterator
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
from spike_dialogs import (
    BUTTON_SEARCH_DEPTH,
    TAB_SEARCH_DEPTH,
    WALK_DEPTH,
    invoke_async,
    ms_since,
    rect_of,
    visible_windows,
    wait_new_window,
)

HERE = Path(__file__).resolve().parent
CATALOG = HERE.parents[1] / "packages" / "excel_core" / "src" / "excel_core" / "data" / "dialogs.json"
LIST_TYPES = frozenset({"ListControl", "MenuControl"})
LIST_ITEM_TYPES = frozenset({"ListItemControl", "DataItemControl", "HeaderItemControl"})
SELECTION = {"FormatCells": "B2:B5", "Sort": "A1:B5", "PageSetup": "A1", "InsertChart": "A1:B5"}


def name_matches(spec: dict[str, Any], name: str) -> bool:
    if spec.get("match") == "prefix":
        return any(name.startswith(n) for n in spec["uia_names"])
    return name in spec["uia_names"]


def locate(
    root: auto.Control, spec: dict[str, Any], controls: dict[str, dict[str, Any]]
) -> auto.Control | None:
    """Tìm theo quy tắc của danh mục: trong `within` (nếu có), đúng loại và tên, lấy lần xuất hiện thứ `nth`."""
    if "within" in spec:
        container = locate(root, controls[spec["within"]], controls)
        if container is None:
            return None
        root = container
    seen = 0
    for control in walk(root, prune=spec["type"] not in LIST_ITEM_TYPES):
        if control.ControlTypeName == spec["type"] and name_matches(spec, control.Name):
            seen += 1
            if seen == spec.get("nth", 1):
                return control
    return None


def walk(root: auto.Control, prune: bool, depth: int = 0) -> Iterator[auto.Control]:
    """Duyệt cây theo thứ tự trước; `prune` thì không đi vào danh sách (tab Font có ~1.500 tên phông)."""
    for child in root.GetChildren():
        yield child
        if depth < WALK_DEPTH and not (prune and child.ControlTypeName in LIST_TYPES):
            yield from walk(child, prune, depth + 1)


def act(control: auto.Control) -> None:
    """Thao tác `after`: chọn mục (SelectionItem) hoặc bấm nút (Invoke, luồng phụ)."""
    pattern = control.GetPattern(auto.PatternId.SelectionItemPattern)
    if pattern is not None:
        pattern.Select()
    else:
        invoke_async(control)
    time.sleep(0.5)


def check_dialog(window: auto.Control, pid: int, dialog_spec: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {"id": dialog_spec["id"], "controls": {}}
    opener_id = dialog_spec["openers"][0]
    ribbon_tab = {"FormatCellsNumberDialog": "TabHome", "SortDialog": "TabData"}.get(
        opener_id,
        {"PageSetupPageDialog": "TabPageLayoutExcel", "ChartInsertGalleryNew": "TabInsert"}.get(opener_id),
    )
    window.Control(searchDepth=TAB_SEARCH_DEPTH, AutomationId=ribbon_tab).GetPattern(
        auto.PatternId.SelectionItemPattern
    ).Select()
    opener = window.Control(searchDepth=BUTTON_SEARCH_DEPTH, AutomationId=opener_id)
    if not opener.Exists(3, 0.05):
        result["error"] = f"không thấy nút {opener_id}"
        return result
    before = visible_windows(pid)
    invoke_async(opener)
    hwnd = wait_new_window(pid, before)
    if not hwnd:
        result["error"] = "hộp thoại không hiện"
        return result
    result["class_ok"] = win32gui.GetClassName(hwnd) == dialog_spec["class_name"]
    result["title_ok"] = win32gui.GetWindowText(hwnd) in dialog_spec["uia_names"]
    time.sleep(0.5)
    dialog = auto.ControlFromHandle(hwnd)
    origin = (dialog.BoundingRectangle.left, dialog.BoundingRectangle.top)
    controls = {c["id"]: c for c in dialog_spec["controls"]}
    tabs = [None, *dialog_spec["tabs"]]
    for tab in tabs:
        tab_id = tab["id"] if tab else None
        if tab:
            item = next(
                (
                    c
                    for c, _ in auto.WalkControl(dialog, maxDepth=WALK_DEPTH)
                    if c.ControlTypeName == "TabItemControl" and c.Name in tab["uia_names"]
                ),
                None,
            )
            result.setdefault("tabs", {})[tab_id] = item is not None
            if item is None:
                continue
            item.GetPattern(auto.PatternId.SelectionItemPattern).Select()
            time.sleep(0.4)
        # Điều khiển không có `after` trước, rồi tới nhóm có `after` (thao tác làm thay đổi hộp thoại)
        own = [c for c in dialog_spec["controls"] if c.get("tab") == tab_id]
        for spec in sorted(own, key=lambda c: ("after" in c, c.get("after", ""))):
            if "after" in spec:
                trigger = locate(dialog, controls[spec["after"]], controls)
                if trigger is None:
                    result["controls"][spec["id"]] = {"found": False, "why": f"không thấy {spec['after']}"}
                    continue
                act(trigger)
            start = time.perf_counter()
            control = locate(dialog, spec, controls)
            result["controls"][spec["id"]] = {
                "found": control is not None,
                "ms": ms_since(start),
                "rect": rect_of(control, origin) if control is not None else None,
            }
    cancel = locate(dialog, controls["cancel"], controls)
    if cancel is not None:
        invoke_async(cancel)
    else:
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
    deadline = time.monotonic() + 5
    while win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd) and time.monotonic() < deadline:
        time.sleep(0.05)
    result["closed"] = not (win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd))
    time.sleep(0.5)
    return result


def main() -> None:
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("Excel.Application")
    pid = win32process.GetWindowThreadProcessId(int(app.Hwnd))[1]
    report: dict[str, Any] = {"excel_build": app.Build, "excel_ui_lcid": app.LanguageSettings.LanguageID(2)}
    results = []
    try:
        app.DisplayAlerts = False
        ws = app.Workbooks.Add().Worksheets(1)
        ws.Range("A1:B5").Value = (("Tên", "Doanh số"), ("An", 120), ("Bình", 80), ("Chi", 150), ("Dũng", 95))
        app.Visible = True
        main_hwnd = int(app.Hwnd)
        win32gui.SetWindowPos(
            main_hwnd, 0, -32000, -32000, 1600, 900, win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER
        )
        with auto.UIAutomationInitializerInThread():
            window = auto.ControlFromHandle(main_hwnd)
            for dialog_spec in catalog["dialogs"]:
                ws.Range(SELECTION[dialog_spec["id"]]).Select()
                try:
                    results.append(check_dialog(window, pid, dialog_spec))
                except Exception as exc:
                    results.append({"id": dialog_spec["id"], "error": repr(exc)})
                for hwnd in visible_windows(pid) - {main_hwnd}:
                    if win32gui.GetWindowText(hwnd):
                        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
                time.sleep(0.5)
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
    report["dialogs"] = results
    (HERE / "ket-qua-kiem-danh-muc.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    missing = 0
    for item in results:
        found = [k for k, v in item.get("controls", {}).items() if v["found"]]
        lost = [k for k, v in item.get("controls", {}).items() if not v["found"]]
        missing += len(lost) + (1 if "error" in item else 0)
        print(
            f"{item['id']}: {len(found)}/{len(found) + len(lost)} điều khiển; tab {item.get('tabs')}; "
            f"lớp {item.get('class_ok')}, tiêu đề {item.get('title_ok')}, đóng {item.get('closed')}"
            + (f"; LỖI {item['error']}" if "error" in item else "")
            + (f"; KHÔNG THẤY {lost}" if lost else "")
        )
    sys.exit(1 if missing else 0)


if __name__ == "__main__":
    main()
