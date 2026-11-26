"""Chạy thử trên Excel thật: đọc file đang mở qua COM, làm bài như học viên, phiên tự chuyển bước (T7.6).

Cần Excel: chạy khi EXCEL_TESTS=1. Mở phiên Excel riêng (DispatchEx, ẩn) với BẢN SAO file đề tự soạn, ghi vào
bản sao đó để mô phỏng học viên; đóng phiên trong `finally`, không động vào Excel của người dùng.
"""

import json
import os
import shutil
from collections.abc import Iterator
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from excel_core.checks import CheckStatus, reference_requests
from excel_core.readers import read_workbook
from excel_core.snapshot import snapshot_to_dict

pytestmark = [
    pytest.mark.excel,
    pytest.mark.skipif(os.environ.get("EXCEL_TESTS") != "1", reason="cần Excel thật: đặt EXCEL_TESTS=1"),
]

REPO = Path(__file__).resolve().parents[3]
B22 = REPO / "packages" / "excel_core" / "tests" / "fixtures" / "b22"
SCRIPT = json.loads(
    (REPO / "schemas/tutor-script/v1/examples/b22-ham-tinh-tong.json").read_text(encoding="utf-8")
)


@pytest.fixture
def excel() -> Iterator[Any]:
    import pythoncom  # noqa: PLC0415
    import win32com.client  # noqa: PLC0415

    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("Excel.Application")
    app.Visible = False
    app.DisplayAlerts = False
    try:
        yield app
    finally:
        for index in range(app.Workbooks.Count, 0, -1):
            app.Workbooks(index).Close(SaveChanges=False)
        app.Quit()
        del app
        pythoncom.CoUninitialize()


def test_interactive_preview_reveals_an_already_open_workbook_in_hidden_excel(excel, tmp_path, monkeypatch):
    import win32con
    import win32gui

    from tutor_desktop.monitor import excel_link

    copy = tmp_path / "b22-chay-thu.xlsx"
    shutil.copy(B22 / "de.xlsx", copy)
    link = excel_link.ExcelLink(copy, excel_factory=lambda: excel)
    link.open()
    hwnd = int(link.workbook.Windows(1).Hwnd)
    flags = win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER
    win32gui.SetWindowPos(hwnd, 0, -32000, -32000, 800, 600, flags)
    # Giữ phiên riêng ngoài màn hình và tránh giành focus trong lúc chạy kiểm thử.
    monkeypatch.setattr(excel_link.win32api, "MonitorFromRect", lambda *_: 1)
    monkeypatch.setattr(win32gui, "SetForegroundWindow", lambda _: None)

    assert not excel.Visible
    assert not win32gui.IsWindowVisible(hwnd)
    link.open(show_window=True)

    assert excel.Workbooks.Count == 1
    assert excel.ActiveWorkbook.FullName == str(copy)
    assert excel.Visible
    assert win32gui.IsWindowVisible(hwnd)


def test_selection_step_uses_actual_selection_in_the_correct_workbook(excel, tmp_path):
    from tutor_desktop.agent.preview_session import PreviewSession
    from tutor_desktop.monitor.excel_link import ExcelLink

    copy = tmp_path / "b22-chon-vung.xlsx"
    shutil.copy(B22 / "de.xlsx", copy)
    link = ExcelLink(copy, excel_factory=lambda: excel)
    link.open()
    script = deepcopy(SCRIPT)
    script["global_checks"] = []
    script["steps"] = [{**script["steps"][0], "checks": [{"type": "range_selected", "range": "F9:F10"}]}]
    preview = PreviewSession(script, {})
    sheet = link.workbook.Worksheets("Bài 01")
    sheet.Activate()
    sheet.Range("A1").Select()
    assert not preview.evaluate(link.snapshot(preview.read_request())).advanced

    sheet.Range("F9").Select()
    assert not preview.note_selection(preview.selection_epoch, "Bài 01", link.selection("Bài 01"))
    other = excel.Workbooks.Add()
    other.ActiveSheet.Range("F9:F10").Select()
    assert link.selection("Bài 01") is None
    other.Close(SaveChanges=False)
    link.workbook.Activate()
    sheet.Activate()
    sheet.Range("F9:F10").Select()
    assert preview.note_selection(preview.selection_epoch, "Bài 01", link.selection("Bài 01"))
    sheet.Range("A1").Select()
    assert preview.evaluate(link.snapshot(preview.read_request())).advanced


@pytest.mark.parametrize("sample", ["b09", "b22", "quy-trinh/b06"])
@pytest.mark.parametrize("saved_state", ["hidden", "minimized", "drawing_disabled"])
@pytest.mark.parametrize("reopen", [False, True], ids=["already_open", "open_from_disk"])
def test_interactive_preview_recovers_display_for_different_workbooks(
    excel, tmp_path, monkeypatch, sample, saved_state, reopen
):
    import win32con
    import win32gui

    from tutor_desktop.monitor import excel_link

    source = REPO / "packages/excel_core/tests/fixtures" / sample / "de.xlsx"
    copy = tmp_path / "chay-thu.xlsx"
    shutil.copy(source, copy)
    original_bytes = copy.read_bytes()
    link = excel_link.ExcelLink(copy, excel_factory=lambda: excel)
    link.open()
    window = link.workbook.Windows(1)
    hwnd = int(window.Hwnd)
    flags = win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER
    win32gui.SetWindowPos(hwnd, 0, -32000, -32000, 1000, 700, flags)
    monkeypatch.setattr(excel_link.win32api, "MonitorFromRect", lambda *_: 1)
    monkeypatch.setattr(win32gui, "SetForegroundWindow", lambda _: None)
    selection = str(window.RangeSelection.Address)
    sheet = str(link.workbook.ActiveSheet.Name)
    if saved_state == "hidden":
        window.Visible = False
    elif saved_state == "minimized":
        window.WindowState = -4140
    else:
        excel.ScreenUpdating = False
    if reopen:
        # Cửa sổ ẩn/thu nhỏ có thể đã được lưu ngay trong file đề của những bài sau.
        link.workbook.Close(SaveChanges=True)
        original_bytes = copy.read_bytes()

    link.open(show_window=True)
    window = link.workbook.Windows(1)
    hwnd = link.hwnd

    assert excel.Visible and excel.ScreenUpdating
    assert window.Visible and window.WindowState != -4140
    assert win32gui.IsWindowVisible(hwnd) and not win32gui.IsIconic(hwnd)
    assert excel.ActiveWindow.Hwnd == hwnd and excel.Workbooks.Count == 1
    assert str(window.RangeSelection.Address) == selection
    assert str(link.workbook.ActiveSheet.Name) == sheet
    assert window.VisibleRange.Cells.Count > 0
    assert copy.read_bytes() == original_bytes


def test_reveal_cells_scrolls_the_preview_without_selecting_cells(excel, tmp_path):
    from tutor_desktop.monitor.excel_link import ExcelLink  # noqa: PLC0415

    copy = tmp_path / "b22-focus.xlsx"
    shutil.copy(B22 / "de.xlsx", copy)
    link = ExcelLink(copy, excel_factory=lambda: excel)
    link.open()
    window = excel.ActiveWindow
    original_selection = link.selection("Bài 01")
    original_position = (window.ScrollRow, window.ScrollColumn)

    assert not link.reveal_cells("Z120:AA121", "Trang tính khác")
    assert (window.ScrollRow, window.ScrollColumn) == original_position
    assert link.reveal_cells("Z120:AA121", "Bài 01")
    assert window.VisibleRange.Row == 120 and window.VisibleRange.Column == 26
    assert link.selection("Bài 01") == original_selection


def test_selection_moves_the_guide_from_a_cell_to_the_real_name_box(excel, tmp_path):
    import uiautomation as auto  # noqa: PLC0415
    import win32con  # noqa: PLC0415
    import win32gui  # noqa: PLC0415

    from tutor_desktop.agent.guide import Guide, GuideItem  # noqa: PLC0415
    from tutor_desktop.monitor.excel_link import ExcelLink  # noqa: PLC0415
    from tutor_desktop.monitor.watcher import ExcelWatcher  # noqa: PLC0415

    copy = tmp_path / "name-box.xlsx"
    shutil.copy(B22 / "de.xlsx", copy)
    link = ExcelLink(copy, excel_factory=lambda: excel)
    link.open()
    flags = win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER
    win32gui.SetWindowPos(link.hwnd, 0, -1600, 0, 1100, 760, flags)
    excel.Visible = True
    sheet = link.workbook.Worksheets("Bài 01")
    watcher = ExcelWatcher(copy)
    guide = Guide(
        (
            GuideItem("select_cells", "Chọn ô cần quan sát.", range="F9"),
            GuideItem("observe", "Đọc Hộp Tên.", control="NameBox"),
        ),
        "Bài 01",
    )
    with auto.UIAutomationInitializerInThread():
        sheet.Range("E9").Select()
        (mark,) = watcher._guide_marks(link, guide, busy=False)
        assert mark.rect == link.cell_rect("F9", "Bài 01") and watcher._guide_index == 0
        sheet.Range("F9").Select()
        (mark,) = watcher._guide_marks(link, guide, busy=False)
        name_box = link.ui_target("NameBox", None)
        assert name_box is not None and mark.rect == name_box[0] and watcher._guide_index == 1
        assert link.selection("Bài 01") == "$F$9"


def test_learner_actions_in_excel_move_the_preview_forward(excel: Any, tmp_path: Path):
    from tutor_desktop.agent.preview_session import PreviewSession  # noqa: PLC0415
    from tutor_desktop.monitor.excel_link import ExcelLink  # noqa: PLC0415

    copy = tmp_path / "b22-ban-1.xlsx"
    shutil.copy(B22 / "de.xlsx", copy)
    checks = [*SCRIPT["global_checks"], *(c for s in SCRIPT["steps"] for c in s["checks"])]
    files = {"starter": B22 / "de.xlsx", "solution": B22 / "dap-an.xlsx"}
    references = {
        source: snapshot_to_dict(read_workbook(files[source], request))
        for source, request in reference_requests(checks, SCRIPT["exercise"]["sheet"]).items()
    }
    session = PreviewSession(SCRIPT, references)
    link = ExcelLink(copy, excel_factory=lambda: excel)
    link.open()
    sheet = link.workbook.Worksheets("Bài 01")

    assert session.evaluate(link.snapshot(session.read_request())).status == CheckStatus.FAILED

    # Học viên gõ =C9+D9+E9: sai cách (không dùng SUM), gia sư phản hồi theo mã lỗi
    sheet.Range("F9").Formula = "=C9+D9+E9"
    session.note_change()
    wrong = session.evaluate(link.snapshot(session.read_request()))
    assert wrong.feedback is not None and wrong.feedback["code"] == "used_operator_instead"

    # Sửa lại bằng SUM: đạt bước 1; sao chép xuống: đạt bước 2; dòng tổng: xong bài
    sheet.Range("F9").Formula = "=SUM(C9:E9)"
    assert session.evaluate(link.snapshot(session.read_request())).advanced
    sheet.Range("F9").Copy(sheet.Range("F10:F19"))
    assert session.evaluate(link.snapshot(session.read_request())).advanced
    sheet.Range("C20").Formula = "=SUM(C9:C19)"
    sheet.Range("C20").Copy(sheet.Range("D20:F20"))
    last = session.evaluate(link.snapshot(session.read_request()))
    assert last.advanced and last.finished
    assert session.done == {s["id"] for s in SCRIPT["steps"]}

    # Gõ đè số liệu gốc: điều kiện toàn bài báo ngay
    sheet.Range("C9").Value = 1
    assert [
        v.check["type"] for v in session.evaluate(link.snapshot(session.read_request())).global_violations
    ] == ["data_unchanged"]
