"""Excel bận thì thử lại, một lượt đọc hỏng không làm dừng giám sát (chạy không cần Excel).

Lỗi gặp khi chạy thử bài 06: vừa mở file, Excel trả 0x800AC472 ("bỏ qua lệnh vì đang bận") cho UsedRange; app
coi là lỗi thật và dừng luồng giám sát.
"""

import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest
import pywintypes

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from excel_core.snapshot import ReadRequest  # noqa: E402
from tutor_desktop.monitor import excel_link  # noqa: E402
from tutor_desktop.monitor.action_recorder import RecorderThread  # noqa: E402
from tutor_desktop.monitor.excel_link import (  # noqa: E402
    VBA_E_IGNORE,
    ExcelBusyError,
    ExcelLink,
    WorkbookClosedError,
    call_with_retry,
    is_busy_error,
)
from tutor_desktop.monitor.watcher import MAX_READ_FAILURES, ExcelWatcher  # noqa: E402

IGNORED = pywintypes.com_error(VBA_E_IGNORE, "OLE error 0x800ac472", None, None)
CLOSED = pywintypes.com_error(
    -2147417848, "The object invoked has disconnected from its clients.", None, None
)
ODD = pywintypes.com_error(-2147352567, "Exception occurred.", None, None)  # lỗi COM không phải "bận"


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # type: ignore[return-value]


def test_excel_ignoring_a_call_counts_as_busy():
    assert is_busy_error(IGNORED)
    assert not is_busy_error(CLOSED)


def test_selection_watch_reads_only_requested_sheet_and_skips_busy_excel(app: QApplication):
    watcher = ExcelWatcher(Path("bai.xlsx"))
    watcher.set_selection_watch(3, ("Bài 01",))
    link = Mock(is_busy=Mock(return_value=False), selection=Mock(return_value="$E$7:$E$10"))
    observed = []
    watcher.selection_observed.connect(lambda *args: observed.append(args))

    watcher._observe_selection(link)
    assert observed == [(3, "Bài 01", "$E$7:$E$10")]
    link.selection.assert_called_once_with("Bài 01")
    link.is_busy.return_value = True
    watcher._observe_selection(link)
    assert link.selection.call_count == 1
    link.is_busy.return_value = False
    link.selection.return_value = None
    watcher._observe_selection(link)
    assert len(observed) == 1
    link.selection.side_effect = IGNORED
    watcher._observe_selection(link)
    assert len(observed) == 1


def test_call_with_retry_waits_out_a_busy_excel():
    answers: list[Any] = [IGNORED, IGNORED, "Bài tập"]

    def call() -> Any:
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    assert call_with_retry(call, delay=0) == "Bài tập"
    with pytest.raises(ExcelBusyError):
        call_with_retry(lambda: (_ for _ in ()).throw(IGNORED), attempts=2, delay=0)


class _Workbook:
    def __init__(self, error: Exception) -> None:
        self.error = error

    @property
    def Name(self) -> str:  # noqa: N802 — tên thuộc tính COM
        raise self.error


def test_busy_excel_is_not_mistaken_for_a_closed_workbook():
    link = ExcelLink(Path("bai-06.xlsx"))
    link.workbook = _Workbook(IGNORED)
    link.ensure_open()  # bận: coi như còn mở, lượt sau kiểm lại

    link.workbook = _Workbook(CLOSED)
    with pytest.raises(WorkbookClosedError):
        link.ensure_open()


@pytest.mark.parametrize("state", [-4140, -4143, -4137], ids=["minimized", "normal", "maximized"])
def test_interactive_open_recovers_drawing_and_preserves_non_minimized_layout(state, monkeypatch):
    window = SimpleNamespace(Hwnd=123, Visible=False, WindowState=state, Activate=Mock())
    workbook = SimpleNamespace(Windows=Mock(return_value=window), Activate=Mock())
    excel = SimpleNamespace(Visible=False, ScreenUpdating=False, ActiveWindow=window)
    link = ExcelLink(Path("bai-chay-thu.xlsx"), excel_factory=lambda: excel)
    monkeypatch.setattr(link, "_find_open", lambda: workbook)
    reveal = Mock()
    monkeypatch.setattr(excel_link, "_reveal_window", reveal)

    link.open(show_window=True)

    assert excel.Visible and excel.ScreenUpdating and window.Visible
    assert window.WindowState == (-4143 if state == -4140 else state)
    window.Activate.assert_called_once()
    reveal.assert_called_once_with(123)


def test_background_open_does_not_change_excel_display_settings(monkeypatch):
    window = SimpleNamespace(Hwnd=123, Visible=False, WindowState=-4140)
    workbook = SimpleNamespace(Windows=Mock(return_value=window), Activate=Mock())
    excel = SimpleNamespace(Visible=False, ScreenUpdating=False)
    link = ExcelLink(Path("bai-chay-thu.xlsx"), excel_factory=lambda: excel)
    monkeypatch.setattr(link, "_find_open", lambda: workbook)

    link.open()

    assert not excel.Visible and not excel.ScreenUpdating and not window.Visible
    assert window.WindowState == -4140


def test_interactive_open_rejects_a_window_that_excel_did_not_activate(monkeypatch):
    window = SimpleNamespace(Hwnd=123, Visible=True, WindowState=-4143, Activate=Mock())
    workbook = SimpleNamespace(Windows=Mock(return_value=window))
    excel = SimpleNamespace(Visible=True, ScreenUpdating=True, ActiveWindow=None)
    link = ExcelLink(Path("bai-chay-thu.xlsx"), excel_factory=lambda: excel)
    monkeypatch.setattr(link, "_find_open", lambda: workbook)
    reveal = Mock()
    monkeypatch.setattr(excel_link, "_reveal_window", reveal)

    with pytest.raises(OSError, match="cửa sổ"):
        link.open(show_window=True)

    reveal.assert_not_called()


def test_revealing_a_minimized_window_restores_it_and_moves_it_onto_a_monitor(monkeypatch):
    hwnd = 123
    gui, api, flags = excel_link.win32gui, excel_link.win32api, excel_link.win32con
    show, move, redraw = Mock(), Mock(), Mock()
    monkeypatch.setattr(gui, "IsIconic", lambda _: True)
    monkeypatch.setattr(gui, "ShowWindow", show)
    monkeypatch.setattr(gui, "GetWindowRect", lambda _: (-32000, -32000, -31200, -31400))
    monkeypatch.setattr(gui, "SetWindowPos", move)
    monkeypatch.setattr(gui, "RedrawWindow", redraw)
    monkeypatch.setattr(gui, "SetForegroundWindow", Mock(side_effect=gui.error("Windows giữ focus")))
    monkeypatch.setattr(
        api, "MonitorFromRect", lambda _, flag: None if flag == flags.MONITOR_DEFAULTTONULL else 1
    )
    monkeypatch.setattr(api, "GetMonitorInfo", lambda _: {"Work": (40, 50, 800, 600)})

    excel_link._reveal_window(hwnd)

    show.assert_called_once_with(hwnd, flags.SW_RESTORE)
    position_flags = flags.SWP_NOSIZE | flags.SWP_NOZORDER | flags.SWP_NOACTIVATE
    move.assert_called_once_with(hwnd, 0, 40, 50, 0, 0, position_flags)
    redraw.assert_called_once_with(
        hwnd, None, None, flags.RDW_INVALIDATE | flags.RDW_ALLCHILDREN | flags.RDW_UPDATENOW
    )


class _Link:
    def __init__(self, *errors: Exception) -> None:
        self.errors = list(errors)

    def snapshot(self, _request: ReadRequest) -> str:
        if self.errors:
            raise self.errors.pop(0)
        return "snapshot"


def test_a_failed_read_is_retried_instead_of_stopping_the_watcher(app: QApplication):
    watcher = ExcelWatcher(Path("bai-06.xlsx"))
    got: list[object] = []
    watcher.snapshot_ready.connect(got.append)
    link = _Link(ExcelBusyError("bận"), ODD, ODD)

    watcher._take()  # xóa cờ "đọc ngay" lúc mới mở
    assert watcher._read(link, ReadRequest()) is False  # type: ignore[arg-type]
    assert watcher._take()[0]  # bận: xin đọc lại ngay vòng sau
    for _ in range(2):
        assert watcher._read(link, ReadRequest()) is False  # type: ignore[arg-type]
        assert not watcher._take()[0]  # lỗi lạ: chờ lượt đọc định kỳ, không đọc dồn dập
    assert watcher._read(link, ReadRequest()) is True  # type: ignore[arg-type]
    assert got == ["snapshot"] and watcher._read_failures == 0


def test_the_watcher_stops_after_repeated_failures(app: QApplication):
    watcher = ExcelWatcher(Path("bai-06.xlsx"))
    link = _Link(*[ODD] * MAX_READ_FAILURES)

    for _ in range(MAX_READ_FAILURES - 1):
        assert watcher._read(link, ReadRequest()) is False  # type: ignore[arg-type]
    with pytest.raises(pywintypes.com_error):
        watcher._read(link, ReadRequest())  # type: ignore[arg-type]


def test_request_can_change_without_forcing_an_immediate_read(app: QApplication):
    """Đọc xoay vòng điều kiện bước đã xong: đổi yêu cầu đọc sau mỗi lượt chấm nhưng không ép đọc ngay (không
    thành vòng đọc liên tục); đổi bước thì vẫn đọc ngay."""
    watcher = ExcelWatcher(Path("bai.xlsx"))
    watcher._take()  # bỏ cờ đọc ngay lúc khởi tạo
    watcher.set_request(ReadRequest(), read_now=False)
    assert watcher._take()[0] is False
    watcher.set_request(ReadRequest())
    assert watcher._take()[0] is True


def test_a_hidden_excel_left_by_another_tool_is_not_reused(monkeypatch: pytest.MonkeyPatch):
    """Phiên Excel chạy ngầm (công cụ khác mở qua COM rồi để sót, chỉ còn file mở ẩn) không phải Excel người
    dùng: mở file chạy thử trong đó thì workbook không có cửa sổ, Windows(1) báo "Invalid index"."""
    hidden, fresh = SimpleNamespace(Visible=False), SimpleNamespace(Visible=False)
    monkeypatch.setattr(excel_link.win32com.client, "GetActiveObject", lambda _: hidden)
    monkeypatch.setattr(excel_link.win32com.client, "DispatchEx", lambda _: fresh)
    assert excel_link.attach_or_start_excel() is fresh and fresh.Visible is True
    shown = SimpleNamespace(Visible=True)
    monkeypatch.setattr(excel_link.win32com.client, "GetActiveObject", lambda _: shown)
    assert excel_link.attach_or_start_excel() is shown  # Excel người dùng đang mở: dùng luôn


def test_a_workbook_without_windows_gives_a_clear_message(tmp_path: Path):
    link = ExcelLink(tmp_path / "bai.xlsx", excel_factory=lambda: None)
    link.excel = SimpleNamespace(ScreenUpdating=True, Visible=True)
    link.workbook = SimpleNamespace(Windows=SimpleNamespace(Count=0))
    with pytest.raises(OSError, match="phiên Excel chạy ngầm"):
        link._show_workbook()


@pytest.mark.parametrize("worker", [ExcelWatcher, RecorderThread])
def test_an_unexpected_error_is_reported_instead_of_closing_the_app(app: QApplication, worker: Any):
    """Bản đóng gói thiếu win32timezone: đọc ô ngày tháng ném ModuleNotFoundError. Lỗi thoát khỏi QThread.run
    thì PyQt tắt cả app mà học viên không thấy gì."""

    def broken() -> Any:
        raise ModuleNotFoundError("No module named 'win32timezone'")

    thread, got = worker(Path("bai.xlsx"), broken), []
    thread.failed.connect(got.append)
    thread.run()
    assert len(got) == 1 and "win32timezone" in got[0]


def test_missing_ribbon_button_is_not_searched_on_every_frame(monkeypatch):
    """Nút không có trên Ribbon: tìm một lượt rồi nghỉ, không dò lại mỗi khung hình (Excel khựng theo)."""
    link, searched, now = ExcelLink(Path("ud-nhan-su.xlsx")), [], [100.0]
    monkeypatch.setattr(link, "_ribbon_root", lambda: object())
    monkeypatch.setattr(excel_link, "find_first", lambda _root, **by: searched.append(by["automation_id"]))
    monkeypatch.setattr(excel_link.time, "monotonic", lambda: now[0])

    assert link._ribbon_control("InsertCellstMenu") is None
    first = list(searched)
    assert first[0] == "InsertCellstMenu_Dropdown"  # mã thật trên màn hình được tìm trước
    assert link._ribbon_control("InsertCellstMenu") is None and searched == first
    now[0] += excel_link.MISSING_SECONDS + 0.1
    link._ribbon_control("InsertCellstMenu")
    assert searched == first * 2


@pytest.mark.parametrize(
    ("opened", "kind", "looked"), [(True, "missing", True), (False, "tab", False), (None, "tab", True)]
)
def test_open_tab_and_closed_tab_are_told_apart(opened, kind, looked, monkeypatch):
    box = SimpleNamespace(left=1, top=2, right=30, bottom=20, width=lambda: 29, height=lambda: 18)
    link, searched = ExcelLink(Path("ud-nhan-su.xlsx")), []
    link._ribbon["TabHome"] = SimpleNamespace(BoundingRectangle=box)
    monkeypatch.setattr(link, "_tab_open", lambda _tab: opened)
    monkeypatch.setattr(link, "_ribbon_control", searched.append)
    assert link.ribbon_rect("InsertCellstMenu", "TabHome") == ((1, 2, 30, 20), kind)
    assert bool(searched) is looked  # thẻ chưa mở thì khỏi tìm nút
