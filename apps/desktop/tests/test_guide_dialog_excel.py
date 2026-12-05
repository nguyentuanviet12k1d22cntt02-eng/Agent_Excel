"""Dẫn thao tác trong hộp thoại trên Excel thật (GĐ6 bước 6.2): Format Cells → Number → Currency theo ví dụ
`b09-dinh-dang-hop-thoai.json`; Page Setup (thuộc cửa sổ XLMAIN khác) vẫn tìm thấy. Phiên Excel riêng, cửa
sổ ngoài màn hình, mở hộp thoại bằng UIA Invoke như người dùng bấm.
"""

import json
import os
import shutil
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from excel_core.dialog_catalog import dialog_catalog
from excel_core.script import find_schema_file
from tutor_desktop.agent.guide import Guide, parse_guide
from tutor_desktop.monitor.excel_link import ExcelLink, find_dialog
from tutor_desktop.monitor.watcher import ExcelWatcher, MarkRect

pytestmark = [
    pytest.mark.excel,
    pytest.mark.skipif(os.environ.get("EXCEL_TESTS") != "1", reason="cần Excel thật: đặt EXCEL_TESTS=1"),
]
B09 = Path(__file__).resolve().parents[3] / "packages/excel_core/tests/fixtures/b09/de.xlsx"
EXAMPLE = find_schema_file().parent / "examples/b09-dinh-dang-hop-thoai.json"
SHEET = "2. Bang_Ke_Ban_Hang"


def _move(excel: Any) -> None:
    import win32con
    import win32gui

    flags = win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER
    win32gui.SetWindowPos(int(excel.Hwnd), 0, -32000, -32000, 1600, 900, flags)


@pytest.fixture(scope="module")
def isolated_excel(isolated_excel_session):
    import uiautomation as auto

    with isolated_excel_session() as excel:
        excel.Visible = True
        _move(excel)
        with auto.UIAutomationInitializerInThread():
            yield excel


@pytest.fixture
def link(isolated_excel, tmp_path):
    copy = tmp_path / "b09.xlsx"
    shutil.copyfile(B09, copy)
    opened = ExcelLink(copy, excel_factory=lambda: isolated_excel)
    opened.open()
    opened.workbook.Worksheets(SHEET).Activate()
    _move(isolated_excel)
    yield opened
    _close_dialogs(opened)
    opened.ensure_open()
    opened.workbook.Close(SaveChanges=False)


def _close_dialogs(link: ExcelLink) -> None:
    import win32con
    import win32gui

    for info in dialog_catalog().values():
        hwnd = find_dialog(link.hwnd, info.class_name, info.uia_names)
        if hwnd:
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
    time.sleep(0.5)


def _select_ribbon_tab(link: ExcelLink, tab: str) -> None:
    import uiautomation as auto

    control = link._uia_window().Control(searchDepth=30, AutomationId=tab)
    assert control.Exists(1, 0.05), tab
    control.GetPattern(auto.PatternId.SelectionItemPattern).Select()
    link._ribbon.clear()


def _in_thread(action: Callable[[], None]) -> threading.Thread:
    """Invoke chặn tới khi hộp thoại modal đóng: gọi trong luồng phụ có khởi tạo UIA riêng (spike S1)."""
    import uiautomation as auto

    def run() -> None:
        with auto.UIAutomationInitializerInThread():
            action()

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    return worker


def _open_dialog(link: ExcelLink, dialog: str) -> int:
    import uiautomation as auto

    info = dialog_catalog()[dialog]
    opener = info.openers[0]
    _select_ribbon_tab(link, opener.tab)
    owner = link.hwnd

    def invoke() -> None:
        button = auto.ControlFromHandle(owner).Control(searchDepth=30, AutomationId=opener.control)
        button.GetPattern(auto.PatternId.InvokePattern).Invoke()

    _in_thread(invoke)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        hwnd = find_dialog(owner, info.class_name, info.uia_names)
        if hwnd:
            time.sleep(0.3)
            return hwnd
        time.sleep(0.05)
    pytest.fail(f"Không thấy hộp thoại {dialog}")


def _mark_at(watcher: ExcelWatcher, link: ExcelLink, guide: Guide, index: int, busy: bool) -> MarkRect:
    deadline = time.monotonic() + 3
    marks: list[MarkRect] = []
    while time.monotonic() < deadline:
        marks = watcher._guide_marks(link, guide, busy=busy)
        if watcher._guide_index == index and marks:
            return marks[0]
        time.sleep(0.1)
    pytest.fail(f"Chờ vị trí {index + 1}/{len(guide.items)}, nhận {watcher._guide_index + 1}, {marks!r}")


def _inside(rect: tuple[int, int, int, int], box: tuple[int, int, int, int]) -> bool:
    return box[0] <= rect[0] < rect[2] <= box[2] and box[1] <= rect[1] < rect[3] <= box[3]


def test_format_cells_number_currency_is_guided_inside_the_dialog(link: ExcelLink):
    import uiautomation as auto
    import win32gui

    step = json.loads(EXAMPLE.read_text(encoding="utf-8"))["steps"][0]
    guide = Guide(parse_guide(step), SHEET)
    watcher = ExcelWatcher(link.path)
    link.workbook.Worksheets(SHEET).Range("H10:H14").Select()
    _select_ribbon_tab(link, "TabHome")
    opener = _mark_at(watcher, link, guide, 1, busy=False)
    assert opener.label.startswith("2/5.")

    hwnd = _open_dialog(link, "FormatCells")
    dialog = auto.ControlFromHandle(hwnd)
    box = win32gui.GetWindowRect(hwnd)
    # Mở từ nút của nhóm Number nên đang ở tab Number: khoanh Currency trong danh sách Category
    currency = _mark_at(watcher, link, guide, 2, busy=True)
    assert currency.role == "menu" and _inside(currency.rect, box)
    item = dialog.Control(searchDepth=16, ControlType=auto.ControlType.ListItemControl, Name="Currency")
    item.GetPattern(auto.PatternId.SelectionItemPattern).Select()
    decimals = _mark_at(watcher, link, guide, 3, busy=True)
    assert _inside(decimals.rect, box) and decimals.rect != currency.rect

    # Bấm vào ô số chữ số thập phân → chỉ tiếp nút OK
    spinner = dialog.Control(
        searchDepth=16, ControlType=auto.ControlType.SpinnerControl, Name="Decimal places:"
    )
    # Ô số của Spinner là cửa sổ con riêng (lớp EDTBX) nằm trong khung Spinner: học viên bấm vào thì tiêu
    # điểm chuyển tới ô đó
    box_rect = spinner.BoundingRectangle
    edit = next(
        c
        for c, _ in auto.WalkControl(dialog, maxDepth=4)
        if c.ClassName == "EDTBX"
        and box_rect.left <= c.BoundingRectangle.left < box_rect.right
        and box_rect.top <= c.BoundingRectangle.top < box_rect.bottom
    )
    edit.SetFocus()
    ok = _mark_at(watcher, link, guide, 4, busy=True)
    assert _inside(ok.rect, box)

    # Đổi sang tab Border: điều khiển của tab Number không còn → khoanh tab Number
    border = dialog.Control(searchDepth=16, ControlType=auto.ControlType.TabItemControl, Name="Border")
    border.GetPattern(auto.PatternId.SelectionItemPattern).Select()
    time.sleep(0.3)
    state = link.dialog_state("FormatCells", "number", "decimal_places")
    assert state is not None and state.kind == "tab"

    # Bấm Cancel: hộp thoại đóng → quay về nút mở hộp thoại
    cancel = dialog.Control(searchDepth=16, ControlType=auto.ControlType.ButtonControl, Name="Cancel")
    _in_thread(lambda: cancel.GetPattern(auto.PatternId.InvokePattern).Invoke())
    deadline = time.monotonic() + 5
    while win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd) and time.monotonic() < deadline:
        time.sleep(0.05)
    back = _mark_at(watcher, link, guide, 1, busy=False)
    assert back.rect == opener.rect


@pytest.mark.parametrize("dialog", ["PageSetup", "Sort", "InsertChart"])
def test_other_dialogs_are_found_even_when_owned_by_another_excel_window(link: ExcelLink, dialog: str):
    link.workbook.Worksheets(SHEET).Range("B9:H14").Select()
    _open_dialog(link, dialog)
    assert link.dialog_open(dialog)
    state = link.dialog_state(dialog, None, "cancel")
    assert state is not None and state.kind == "control"


# Điều khiển phần gợi ý quy trình dùng để dẫn định dạng ô (gộp ô, phông, viền, nền) và trang in (bài 14)
SUGGESTED_CONTROLS = {
    "FormatCells": {
        "alignment": ["horizontal", "vertical", "wrap_text", "merge_cells"],
        "font": ["font_name", "font_style", "font_size", "underline", "font_color"],
        "border": [
            "line_medium",
            "preset_outline",
            "preset_inside",
            "border_top",
            "border_bottom",
            "border_left",
            "border_right",
            "border_inside_horizontal",
            "border_inside_vertical",
        ],
        "fill": ["fill_no_color", "fill_yellow", "fill_more_colors"],
    },
    "PageSetup": {
        "page": ["portrait", "landscape", "fit_to", "fit_pages_wide", "fit_pages_tall", "paper_size"],
        "margins": ["center_horizontally"],
        "sheet": ["print_area"],
    },
}


@pytest.mark.parametrize("dialog", sorted(SUGGESTED_CONTROLS))
def test_controls_used_by_suggested_steps_are_found_on_each_tab(link: ExcelLink, dialog: str):
    import uiautomation as auto

    link.workbook.Worksheets(SHEET).Range("B9:H14").Select()
    hwnd = _open_dialog(link, dialog)
    window = auto.ControlFromHandle(hwnd)
    info = dialog_catalog()[dialog]
    missing = []
    for tab, controls in SUGGESTED_CONTROLS[dialog].items():
        names = next(t for t in info.tabs if t.id == tab).uia_names
        item = next(
            c
            for name in names
            if (
                c := window.Control(searchDepth=16, ControlType=auto.ControlType.TabItemControl, Name=name)
            ).Exists(1, 0.05)
        )
        item.GetPattern(auto.PatternId.SelectionItemPattern).Select()
        time.sleep(0.4)
        for control in controls:
            state = link.dialog_state(dialog, tab, control)
            if state is None or state.kind != "control":
                missing.append((tab, control, state.kind if state else None))
    assert missing == []
