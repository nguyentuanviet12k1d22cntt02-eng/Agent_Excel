"""Mục con trong menu thư viện hàm và menu chuột phải trên Excel thật (GĐ6 bước 6.4).

Khoanh đúng mục SUM trong menu Math & Trig (khuất thì khoanh danh sách để cuộn), mục Format Cells...
trong menu chuột phải của ô. Phiên Excel riêng, cửa sổ ngoài màn hình; mở menu bằng UIA ExpandCollapse
và phím Menu gửi vào lưới ô.
"""

import os
import time
from pathlib import Path
from typing import Any

import openpyxl
import pytest

from tutor_desktop.agent.guide import Guide, parse_guide
from tutor_desktop.monitor.excel_link import ExcelLink, context_menu
from tutor_desktop.monitor.watcher import ExcelWatcher, MarkRect

pytestmark = [
    pytest.mark.excel,
    pytest.mark.skipif(os.environ.get("EXCEL_TESTS") != "1", reason="cần Excel thật: đặt EXCEL_TESTS=1"),
]
SHEET = "Bai"
SUM_GUIDE = [
    {"action": "select_cells", "range": "B5", "text": "Chọn ô B5."},
    {
        "action": "click",
        "control": "FunctionsMathTrigInsertGallery",
        "tab": "TabFormulas",
        "text": "Thẻ Formulas, mở menu Math & Trig.",
    },
    {"action": "click", "control": "FunctionsMathTrigInsertGallery_SUM", "text": "Chọn SUM."},
]
CONTEXT_GUIDE = [
    {"action": "select_cells", "range": "B2:B4", "text": "Chọn vùng B2:B4."},
    {"action": "click", "control": "CellMenu_FormatCells", "text": "Bấm chuột phải, chọn Format Cells..."},
]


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
def link(isolated_excel, tmp_path: Path):
    path = tmp_path / "menu.xlsx"
    book = openpyxl.Workbook()
    book.active.title = SHEET
    for row in range(2, 5):
        book.active.cell(row, 2, row * 10)
    book.save(path)
    opened = ExcelLink(path, excel_factory=lambda: isolated_excel)
    opened.open()
    _move(isolated_excel)
    yield opened
    opened.ensure_open()
    opened.workbook.Close(SaveChanges=False)


def _mark_at(watcher: ExcelWatcher, link: ExcelLink, guide: Guide, index: int, label: str = "") -> MarkRect:
    deadline = time.monotonic() + 3
    marks: list[MarkRect] = []
    while time.monotonic() < deadline:
        marks = watcher._guide_marks(link, guide, busy=False)
        if watcher._guide_index == index and marks and label in marks[0].label:
            return marks[0]
        time.sleep(0.1)
    pytest.fail(f"Chờ vị trí {index + 1} ({label!r}), nhận {watcher._guide_index + 1}, {marks!r}")


def _rect(control: Any) -> tuple[int, int, int, int]:
    r = control.BoundingRectangle
    return r.left, r.top, r.right, r.bottom


def test_sum_in_the_math_and_trig_menu_is_boxed(link: ExcelLink):
    import uiautomation as auto

    guide = Guide(parse_guide({"guide": SUM_GUIDE}), SHEET)
    watcher = ExcelWatcher(link.path)
    link.workbook.Worksheets(SHEET).Range("B5").Select()
    tab = link._uia_window().Control(searchDepth=30, AutomationId="TabFormulas")
    tab.GetPattern(auto.PatternId.SelectionItemPattern).Select()
    link._ribbon.clear()
    button = _mark_at(watcher, link, guide, 1)
    gallery = link._ribbon_control("FunctionsMathTrigInsertGallery")
    assert gallery is not None and button.rect == _rect(gallery)

    expand = gallery.GetPattern(auto.PatternId.ExpandCollapsePattern)
    expand.Expand()
    try:
        item = gallery.Control(searchDepth=8, ControlType=auto.ControlType.ListItemControl, Name="SUM")
        assert item.Exists(2, 0.05)
        if item.IsOffscreen:
            # SUM ở cuối danh sách dài: khoanh danh sách để học viên cuộn tới
            scroll = _mark_at(watcher, link, guide, 2, "Cuộn danh sách")
            assert scroll.rect != button.rect
            item.GetPattern(auto.PatternId.ScrollItemPattern).ScrollIntoView()
            time.sleep(0.3)
        mark = _mark_at(watcher, link, guide, 2, "Chọn SUM")
        assert (mark.label, mark.role) == ("3/3. Chọn SUM.", "menu")
        assert mark.rect == _rect(item)
    finally:
        expand.Collapse()
    # Đóng menu: quay về nút mở menu
    assert _mark_at(watcher, link, guide, 1).rect == button.rect


def test_format_cells_in_the_cell_context_menu_is_boxed(link: ExcelLink):
    import uiautomation as auto
    import win32api
    import win32con
    import win32gui

    guide = Guide(parse_guide({"guide": CONTEXT_GUIDE}), SHEET)
    watcher = ExcelWatcher(link.path)
    link.workbook.Worksheets(SHEET).Range("B2:B4").Select()
    # Menu chưa mở: không có gì để khoanh ở bước bấm chuột phải, chỗ dẫn vẫn ở bước đó
    assert watcher._guide_marks(link, guide, busy=False) == []
    assert watcher._guide_index == 1

    grid = win32gui.FindWindowEx(win32gui.FindWindowEx(link.hwnd, 0, "XLDESK", None), 0, "EXCEL7", None)
    menu = None
    for _ in range(3):
        auto.ControlFromHandle(grid).SetFocus()
        win32api.PostMessage(grid, win32con.WM_KEYDOWN, win32con.VK_APPS, 0)
        win32api.PostMessage(grid, win32con.WM_KEYUP, win32con.VK_APPS, 0xC0000000)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and (menu := context_menu(link.hwnd, ["Context Menu"])) is None:
            time.sleep(0.1)
        if menu is not None:
            break
    assert menu is not None, "không mở được menu chuột phải"
    try:
        item = menu.Control(
            searchDepth=8, ControlType=auto.ControlType.MenuItemControl, Name="Format Cells..."
        )
        assert item.Exists(1, 0.05)
        mark = _mark_at(watcher, link, guide, 1, "Format Cells")
        assert mark.role == "menu" and mark.rect == _rect(item)
    finally:
        win32api.PostMessage(grid, win32con.WM_KEYDOWN, win32con.VK_ESCAPE, 0)
        time.sleep(0.3)
