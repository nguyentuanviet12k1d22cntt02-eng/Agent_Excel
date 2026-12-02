"""Spike S2 (GĐ6 bước 6.1): mã UI Automation của các hộp thoại Excel dùng trong môn học.

Với mỗi hộp thoại: mở bằng nút trên Ribbon (UIA Invoke, như người dùng bấm), đo thời gian hiện, ghi lớp cửa sổ,
tiêu đề; liệt kê các tab, chọn lần lượt từng tab và liệt kê điều khiển (loại, tên, AutomationId, lớp, khung so
với hộp thoại); thử tìm vài điều khiển đích theo tên (ví dụ Number → Category → Currency) và đo thời gian tìm;
đóng bằng nút Cancel và kiểm hộp thoại đã đóng.

Mở một phiên Excel riêng bằng `DispatchEx`, đặt **ngoài màn hình**, không giả lập bàn phím hay chuột; xong thì
đóng và dừng đúng tiến trình đó.

    .venv\\Scripts\\python spikes\\t6-10-hop-thoai-uia\\spike_dialogs.py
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
TAB_SEARCH_DEPTH = 12
BUTTON_SEARCH_DEPTH = 16
WALK_DEPTH = 16
LIST_KEEP = 40

# Hộp thoại cần thử: thẻ Ribbon, nút mở (AutomationId = idMso), ô chọn trước khi mở, điều khiển đích theo tab.
DIALOGS: list[dict[str, Any]] = [
    {
        "id": "FormatCells",
        "tab": "TabHome",
        "opener": "FormatCellsNumberDialog",
        "select": "B2:B5",
        "targets": {
            "Number": [("ListControl", "Category:"), ("ListItemControl", "Currency")],
            "Alignment": [("ComboBoxControl", "Horizontal:"), ("CheckBoxControl", "Wrap text")],
            "Border": [("ButtonControl", "Outline"), ("ButtonControl", "Inside")],
            "Fill": [("ListItemControl", "No Color"), ("ButtonControl", "More Colors...")],
        },
        "then": [
            ("Number", "ListItemControl", "Currency"),
            ("Number", "ListItemControl", "Date"),
            ("Number", "ListItemControl", "Custom"),
            ("Font", None, None),
            ("Protection", None, None),
        ],
    },
    {
        "id": "Sort",
        "tab": "TabData",
        "opener": "SortDialog",
        "select": "A1:B5",
        "targets": {"": [("ComboBoxControl", "Sort by"), ("ButtonControl", "Add Level")]},
        "then": [("", "ButtonControl", "Add Level")],
    },
    {
        "id": "PageSetup",
        "tab": "TabPageLayoutExcel",
        "opener": "PageSetupPageDialog",
        "select": "A1",
        "targets": {
            "Page": [("RadioButtonControl", "Landscape"), ("RadioButtonControl", "Fit to:")],
            "Margins": [("CheckBoxControl", "Horizontally")],
            "Sheet": [("EditControl", "Rows to repeat at top:")],
        },
        "then": [("Header/Footer", None, None)],
    },
    {
        "id": "InsertChart",
        "tab": "TabInsert",
        "opener": "ChartInsertGalleryNew",
        "select": "A1:B5",
        "targets": {"All Charts": [("ListItemControl", "Column"), ("ButtonControl", "OK")]},
        "then": [("All Charts", "ListItemControl", "Line"), ("All Charts", "ListItemControl", "Pie")],
    },
]


def ms_since(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 1)


def invoke_async(control: auto.Control) -> None:
    """Invoke chặn tới khi hộp thoại modal đóng: gọi trong luồng phụ (có khởi tạo UIA riêng)."""

    def run() -> None:
        with auto.UIAutomationInitializerInThread():
            control.GetPattern(auto.PatternId.InvokePattern).Invoke()

    threading.Thread(target=run, daemon=True).start()


def visible_windows(pid: int) -> set[int]:
    found: set[int] = set()

    def collect(hwnd: int, _: Any) -> None:
        if win32gui.IsWindowVisible(hwnd) and win32process.GetWindowThreadProcessId(hwnd)[1] == pid:
            found.add(hwnd)

    win32gui.EnumWindows(collect, None)
    return found


def wait_new_window(pid: int, before: set[int], timeout: float = 8.0) -> int:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        new = [h for h in visible_windows(pid) - before if win32gui.GetWindowText(h)]
        if new:
            return new[0]
        time.sleep(0.05)
    return 0


def is_selected(control: auto.Control) -> bool | None:
    pattern = control.GetPattern(auto.PatternId.SelectionItemPattern)
    return bool(pattern.IsSelected) if pattern is not None else None


def rect_of(control: auto.Control, origin: tuple[int, int]) -> list[int] | None:
    try:
        r = control.BoundingRectangle
    except Exception:
        return None
    if r.width() <= 0 or r.height() <= 0:
        return None
    return [r.left - origin[0], r.top - origin[1], r.width(), r.height()]


def describe(root: auto.Control) -> list[dict[str, Any]]:
    origin_rect = root.BoundingRectangle
    origin = (origin_rect.left, origin_rect.top)
    out = []
    for control, level in auto.WalkControl(root, maxDepth=WALK_DEPTH):
        if control.ControlTypeName in ("PaneControl", "GroupControl", "CustomControl") and not control.Name:
            continue
        item: dict[str, Any] = {
            "depth": level,
            "type": control.ControlTypeName,
            "name": control.Name,
            "automation_id": control.AutomationId,
            "class": control.ClassName,
            "rect": rect_of(control, origin),
        }
        try:
            item["offscreen"] = bool(control.IsOffscreen)
        except Exception:
            item["offscreen"] = None
        if control.ControlTypeName == "TabItemControl":
            try:
                item["selected"] = is_selected(control)
            except Exception:
                item["selected"] = None
        out.append(item)
    return shorten_lists(out)


def shorten_lists(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Giữ tối đa `LIST_KEEP` mục liền nhau của một danh sách (tab Font có ~1.500 tên phông), ghi số mục bỏ."""
    out: list[dict[str, Any]] = []
    run = 0
    for item in items:
        previous = out[-1] if out else None
        same_run = (
            previous is not None
            and item["type"] == "ListItemControl"
            and previous["type"] == "ListItemControl"
            and previous["depth"] == item["depth"]
        )
        run = run + 1 if same_run else 1
        if run <= LIST_KEEP:
            out.append(item)
        elif "omitted" in out[-1]:
            out[-1]["omitted"] += 1
        else:
            out.append({"depth": item["depth"], "type": "ListItemControl", "omitted": 1})
    return out


def find_target(root: auto.Control, control_type: str, name: str) -> dict[str, Any]:
    start = time.perf_counter()
    control = root.Control(
        searchDepth=WALK_DEPTH, ControlType=getattr(auto.ControlType, control_type), Name=name
    )
    exists = control.Exists(0.5, 0.05)
    result: dict[str, Any] = {"type": control_type, "name": name, "found": exists, "ms": ms_since(start)}
    if exists:
        origin_rect = root.BoundingRectangle
        result["automation_id"] = control.AutomationId
        result["rect"] = rect_of(control, (origin_rect.left, origin_rect.top))
    return result


def probe_dialog(window: auto.Control, pid: int, spec: dict[str, Any]) -> dict[str, Any]:
    report: dict[str, Any] = {"id": spec["id"], "opener": spec["opener"], "tab": spec["tab"]}
    tab = window.Control(searchDepth=TAB_SEARCH_DEPTH, AutomationId=spec["tab"])
    if not tab.Exists(2, 0.05):
        report["error"] = f"không thấy thẻ {spec['tab']}"
        return report
    tab.GetPattern(auto.PatternId.SelectionItemPattern).Select()
    start = time.perf_counter()
    opener = window.Control(searchDepth=BUTTON_SEARCH_DEPTH, AutomationId=spec["opener"])
    if not opener.Exists(3, 0.05):
        report["error"] = f"không thấy nút {spec['opener']}"
        return report
    report["opener_found_ms"] = ms_since(start)
    report["opener_name"] = opener.Name
    report["opener_type"] = opener.ControlTypeName
    before = visible_windows(pid)
    start = time.perf_counter()
    invoke_async(opener)
    hwnd = wait_new_window(pid, before)
    report["open_ms"] = ms_since(start)
    if not hwnd:
        report["error"] = "hộp thoại không hiện"
        return report
    report["class"] = win32gui.GetClassName(hwnd)
    report["title"] = win32gui.GetWindowText(hwnd)
    excel = int(window.NativeWindowHandle)
    root_owner = win32gui.GetAncestor(hwnd, win32con.GA_ROOTOWNER)
    owner = win32gui.GetWindow(hwnd, win32con.GW_OWNER)
    report["root_owner_is_excel"] = root_owner == excel
    report["owner"] = {
        "class": win32gui.GetClassName(owner) if owner else None,
        "is_excel": owner == excel,
        "root_owner_class": win32gui.GetClassName(root_owner) if root_owner else None,
        "same_pid": win32process.GetWindowThreadProcessId(owner)[1] == pid if owner else None,
    }
    dialog = auto.ControlFromHandle(hwnd)
    time.sleep(0.5)  # hộp thoại kiểu mới (Insert Chart) vẽ nội dung sau khi cửa sổ hiện
    start = time.perf_counter()
    controls = describe(dialog)
    report["describe_ms"] = ms_since(start)
    tabs = [c for c in controls if c["type"] == "TabItemControl"]
    report["tabs"] = [
        {"name": t["name"], "automation_id": t["automation_id"], "selected": t["selected"]} for t in tabs
    ]
    report["controls"] = {"": controls}
    report["targets"] = {}
    for tab_name, targets in spec["targets"].items():
        if tab_name:
            item = dialog.Control(
                searchDepth=WALK_DEPTH, ControlType=auto.ControlType.TabItemControl, Name=tab_name
            )
            if not item.Exists(1, 0.05):
                report["targets"][tab_name] = "không thấy tab"
                continue
            start = time.perf_counter()
            item.GetPattern(auto.PatternId.SelectionItemPattern).Select()
            time.sleep(0.3)
            selected = [
                c.Name
                for c, _ in auto.WalkControl(dialog, maxDepth=WALK_DEPTH)
                if c.ControlTypeName == "TabItemControl" and is_selected(c)
            ]
            report.setdefault("tab_switch", {})[tab_name] = {
                "ms": ms_since(start),
                "selected_after": selected,
            }
            report["controls"][tab_name] = describe(dialog)
        report["targets"][tab_name or "(gốc)"] = [find_target(dialog, t, n) for t, n in targets]
    # Thao tác thêm rồi liệt kê lại: chọn mục (Currency) làm hiện điều khiển mới, chọn tab chưa thử, bấm nút
    for tab_name, control_type, name in spec.get("then", []):
        if tab_name:
            dialog.Control(
                searchDepth=WALK_DEPTH, ControlType=auto.ControlType.TabItemControl, Name=tab_name
            ).GetPattern(auto.PatternId.SelectionItemPattern).Select()
            time.sleep(0.3)
        if name:
            control = dialog.Control(
                searchDepth=WALK_DEPTH, ControlType=getattr(auto.ControlType, control_type), Name=name
            )
            if not control.Exists(1, 0.05):
                report.setdefault("then_errors", []).append(f"không thấy {tab_name}/{name}")
                continue
            if control.GetPattern(auto.PatternId.SelectionItemPattern) is not None:
                control.GetPattern(auto.PatternId.SelectionItemPattern).Select()
            else:
                invoke_async(control)
            time.sleep(0.5)
        report["controls"][f"{tab_name} → {name}" if name else tab_name] = describe(dialog)
    cancel = dialog.Control(searchDepth=WALK_DEPTH, ControlType=auto.ControlType.ButtonControl, Name="Cancel")
    start = time.perf_counter()
    if cancel.Exists(1, 0.05):
        invoke_async(cancel)
        report["closed_by"] = "Cancel"
    else:
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
        report["closed_by"] = "WM_CLOSE"
    while win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd) and ms_since(start) < 5000:
        time.sleep(0.05)
    report["closed"] = not (win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd))
    report["close_ms"] = ms_since(start)
    time.sleep(0.5)
    return report


def main() -> None:
    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("Excel.Application")
    pid = win32process.GetWindowThreadProcessId(int(app.Hwnd))[1]
    report: dict[str, Any] = {
        "excel_version": app.Version,
        "excel_build": app.Build,
        "excel_ui_lcid": app.LanguageSettings.LanguageID(2),
        "dialogs": [],
    }
    try:
        app.DisplayAlerts = False
        wb = app.Workbooks.Add()
        ws = wb.Worksheets(1)
        ws.Range("A1:B5").Value = (("Tên", "Doanh số"), ("An", 120), ("Bình", 80), ("Chi", 150), ("Dũng", 95))
        app.Visible = True
        main_hwnd = int(app.Hwnd)
        win32gui.SetWindowPos(
            main_hwnd, 0, -32000, -32000, 1600, 900, win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER
        )
        with auto.UIAutomationInitializerInThread():
            window = auto.ControlFromHandle(main_hwnd)
            for spec in DIALOGS:
                ws.Range(spec["select"]).Select()
                try:
                    report["dialogs"].append(probe_dialog(window, pid, spec))
                except Exception as exc:
                    report["dialogs"].append({"id": spec["id"], "error": repr(exc)})
                for hwnd in visible_windows(pid) - {main_hwnd}:
                    if win32gui.GetClassName(hwnd) not in ("XLMAIN",) and win32gui.GetWindowText(hwnd):
                        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
                time.sleep(0.5)
    finally:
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
    out = HERE / "ket-qua-hop-thoai.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    summary = [{k: v for k, v in d.items() if k not in ("controls",)} for d in report["dialogs"]]
    print(
        json.dumps(
            {**{k: v for k, v in report.items() if k != "dialogs"}, "dialogs": summary},
            ensure_ascii=False,
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
