"""Ghi thao tác trên Excel thật (T6.13): sự kiện COM ra đúng chuỗi thao tác, bản sao trạng thái sau bước,
bộ nhận diện nhận đúng nút Ribbon và điều khiển hộp thoại trên cây UIA thật. Phiên Excel riêng, cửa sổ ngoài
màn hình; không di chuột (phần tử được tìm theo danh mục rồi đưa vào bộ nhận diện như phần tử dưới chuột).
"""

import os
import shutil
import time
from pathlib import Path
from typing import Any

import pytest

from excel_core.authoring.record import Action, ActionKind, add_action, build_steps
from excel_core.diff.workbook_diff import read_pair
from tutor_desktop.monitor.action_recorder import RecorderThread, _Cached, _same
from tutor_desktop.monitor.click_probe import classify
from tutor_desktop.monitor.excel_link import ExcelLink

pytestmark = [
    pytest.mark.excel,
    pytest.mark.skipif(os.environ.get("EXCEL_TESTS") != "1", reason="cần Excel thật: đặt EXCEL_TESTS=1"),
]
B09 = Path(__file__).resolve().parents[3] / "packages/excel_core/tests/fixtures/b09/de.xlsx"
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


def test_com_events_become_actions_and_the_step_is_built_from_the_saved_copy(isolated_excel, tmp_path: Path):
    working = tmp_path / "dang-ghi.xlsx"
    shutil.copyfile(B09, working)
    recorder = RecorderThread(working, excel_factory=lambda: isolated_excel)
    actions: list[Action] = []
    captured: list[str] = []
    recorder.action.connect(lambda action: actions.append(action))
    recorder.captured.connect(captured.append)
    recorder.capture_failed.connect(captured.append)
    after = tmp_path / "sau.xlsx"

    def act(_sheets: list[str]) -> None:
        book = isolated_excel.Workbooks(working.name)
        sheet = book.Worksheets(SHEET)
        sheet.Activate()
        sheet.Range("B10:H10").Select()
        sheet.Range("B10:H10").Font.Bold = True  # định dạng không phát sự kiện: chỉ thấy qua bản sao
        sheet.Range("J10").Select()
        sheet.Range("J10").Formula = "=H10*2"
        sheet.Range("J10:J14").FillDown()
        recorder.request_capture(after)
        recorder.request_selection()

    recorder.opened.connect(act)
    recorder.captured.connect(lambda _: recorder.stop())
    recorder.capture_failed.connect(lambda _: recorder.stop())
    recorder.run()

    assert captured == [str(after)]
    raw = [(a.kind, a.range) for a in actions if a.kind != ActionKind.SHEET]
    # Sự kiện theo đúng thứ tự Excel làm; vùng chọn cuối do "ghi vùng đang chọn" của bước sau
    assert raw == [
        (ActionKind.SELECT, "B10:H10"),
        (ActionKind.SELECT, "J10"),
        (ActionKind.EDIT, "J10"),
        (ActionKind.EDIT, "J10:J14"),
        (ActionKind.SELECT, "J10"),
    ]
    # In đậm bằng COM không có lần bấm chuột: chèn lần bấm nút Bold như khi giảng viên bấm trên Ribbon
    bold = Action(ActionKind.RIBBON, control="Bold", tab="TabHome")
    steps: list[Action] = []
    for action in [actions[0], bold, *actions[1:-1]]:
        steps = add_action(steps, action)
    assert [(a.kind, a.range or a.control) for a in steps if a.kind != ActionKind.SHEET] == [
        (ActionKind.SELECT, "B10:H10"),
        (ActionKind.RIBBON, "Bold"),
        (ActionKind.SELECT, "J10"),
        (ActionKind.EDIT, "J10:J14"),
    ]
    numbers = iter(range(1, 1000))
    (recorded,) = build_steps(
        steps,
        *read_pair(B09, after),
        new_step_id=lambda: "ghi_1",
        new_id=lambda: f"b{next(numbers):06d}",
        default_sheet=SHEET,
    )
    blocks = [b["kind"] for b in recorded.step["blocks"]]
    assert blocks == ["task", "range", "ribbon", "checkpoint", "formula", "fill", "verify"]
    types = {c["type"] for b in recorded.step["blocks"] for c in b.get("criteria", [])}
    # Đoạn bấm nút: đạt khi làm đủ chuỗi thao tác (không so định dạng); công thức gõ vào kiểm theo nội dung
    assert {"actions_done", "is_formula", "formula_consistent"} <= types and "font" not in types


@pytest.fixture
def link(isolated_excel, tmp_path):
    copy = tmp_path / "b09.xlsx"
    shutil.copyfile(B09, copy)
    opened = ExcelLink(copy, excel_factory=lambda: isolated_excel)
    opened.open()
    opened.workbook.Worksheets(SHEET).Activate()
    _move(isolated_excel)
    yield opened
    opened.workbook.Close(SaveChanges=False)


def _chain(control: Any) -> list[_Cached]:
    out = []
    while control is not None and len(out) < 40:
        out.append(_Cached(control))
        control = control.GetParentControl()
    return out


def test_real_ribbon_button_and_format_cells_controls_are_recognised(link: ExcelLink):
    import threading

    import uiautomation as auto
    import win32con
    import win32gui

    from tutor_desktop.monitor.excel_link import find_dialog

    window = auto.ControlFromHandle(link.hwnd)
    home = window.Control(searchDepth=30, AutomationId="TabHome")
    assert home.Exists(1, 0.05)
    home.GetPattern(auto.PatternId.SelectionItemPattern).Select()
    bold = window.Control(searchDepth=30, AutomationId="Bold")
    assert bold.Exists(2, 0.05)
    assert classify(_chain(bold), same=_same) == Action(ActionKind.RIBBON, control="Bold", tab="TabHome")

    opener = window.Control(searchDepth=30, AutomationId="FormatCellsNumberDialog")
    assert opener.Exists(2, 0.05)
    owner = link.hwnd

    def invoke() -> None:
        with auto.UIAutomationInitializerInThread():
            button = auto.ControlFromHandle(owner).Control(
                searchDepth=30, AutomationId="FormatCellsNumberDialog"
            )
            button.GetPattern(auto.PatternId.InvokePattern).Invoke()

    threading.Thread(target=invoke, daemon=True).start()
    hwnd = 0
    deadline = time.monotonic() + 5
    while not hwnd and time.monotonic() < deadline:
        hwnd = find_dialog(owner, "bosa_sdm_XL9", ["Format Cells"]) or 0
        time.sleep(0.05)
    assert hwnd, "Không thấy hộp thoại Format Cells"
    try:
        time.sleep(0.3)
        dialog = auto.ControlFromHandle(hwnd)
        tab = dialog.Control(searchDepth=16, ControlType=auto.ControlType.TabItemControl, Name="Alignment")
        assert classify(_chain(tab), same=_same) == Action(
            ActionKind.DIALOG, dialog="FormatCells", tab="alignment"
        )
        tab.GetPattern(auto.PatternId.SelectionItemPattern).Select()
        time.sleep(0.4)
        merge = dialog.Control(
            searchDepth=16, ControlType=auto.ControlType.CheckBoxControl, Name="Merge cells"
        )
        assert merge.Exists(1, 0.05)
        assert classify(_chain(merge), same=_same) == Action(
            ActionKind.DIALOG, dialog="FormatCells", control="merge_cells"
        )
        ok = dialog.Control(searchDepth=16, ControlType=auto.ControlType.ButtonControl, Name="OK")
        assert classify(_chain(ok), same=_same) == Action(
            ActionKind.DIALOG, dialog="FormatCells", control="ok"
        )
    finally:
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
        time.sleep(0.5)


def test_real_borders_menu_item_is_found_and_recognised(link: ExcelLink):
    """Mục "All Borders" (menu nút Viền) không có AutomationId: tìm theo tên dưới nút mở menu như Gộp ô."""
    import uiautomation as auto

    window = auto.ControlFromHandle(link.hwnd)
    window.Control(searchDepth=30, AutomationId="TabHome").GetPattern(
        auto.PatternId.SelectionItemPattern
    ).Select()
    dropdown = window.Control(searchDepth=30, AutomationId="BordersGallery_Dropdown")
    assert dropdown.Exists(2, 0.05)
    pattern = dropdown.GetPattern(auto.PatternId.ExpandCollapsePattern)
    pattern.Expand()
    try:
        found = None
        deadline = time.monotonic() + 5
        while found is None and time.monotonic() < deadline:
            found = link._menu_element("BordersAll")
            time.sleep(0.1)
        assert found is not None, "Không thấy mục All Borders dưới nút Viền"
        action = classify(_chain(found), last_ribbon="BordersGallery_Dropdown", same=_same)
        assert action == Action(ActionKind.RIBBON, control="BordersAll", tab="TabHome")
    finally:
        pattern.Collapse()
        time.sleep(0.3)
