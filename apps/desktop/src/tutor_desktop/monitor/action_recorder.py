"""Luồng ghi thao tác của giảng viên trên Excel (T6.13).

- Vùng chọn, nhập/sửa ô, chuyển và thêm trang tính: sự kiện COM của Excel.Application (SheetSelectionChange,
  SheetChange, SheetActivate, WorkbookNewSheet) — đến theo đúng thứ tự Excel làm, kể cả ô tự nhảy sau Enter.
- Nút Ribbon, mục menu, thao tác trong hộp thoại: khi nút chuột trái vừa được nhấn trên cửa sổ của tiến trình
  Excel (trừ lưới ô, thanh công thức: vùng chọn đã có sự kiện COM), đọc phần tử UIA dưới chuột rồi tra danh
  mục (`probe.classify`). Phím tắt (Ctrl+B…) không ghi được; kết quả của nó vẫn có trong điều kiện chấm vì
  điều kiện lấy từ trạng thái file.
- Excel chờ luồng này nhận xong sự kiện COM mới làm tiếp: luồng chờ bằng `MsgWaitForMultipleObjects` (thức dậy
  ngay khi có sự kiện) và không đọc UIA của lưới ô (chậm, và gọi ngược vào Excel đúng lúc Excel đang chờ).
- Ghi nhận bước: lưu một bản sao của file đang mở (`SaveCopyAs`) để so với trạng thái trước bước.

Mọi lệnh COM và UIA chạy trong luồng này; cửa sổ ghi chỉ nhận tín hiệu.
"""

import contextlib
import gc
import logging
import threading
import time
from collections.abc import Callable
from functools import cached_property
from pathlib import Path
from typing import Any

import pythoncom
import pywintypes
import uiautomation as auto
import win32api
import win32com.client
import win32con
import win32event
import win32gui
import win32process
from PyQt6.QtCore import QThread, pyqtSignal

from excel_core.authoring.record import Action, ActionKind
from tutor_desktop.monitor.click_probe import classify
from tutor_desktop.monitor.excel_link import (
    ExcelBusyError,
    ExcelLink,
    WorkbookClosedError,
    attach_or_start_excel,
    call_with_retry,
    pump_messages,
)

logger = logging.getLogger(__name__)

LOOP_MS = 20  # đọc nút chuột: nhấn rồi thả nhanh cỡ 80 ms vẫn bắt được
# Cửa sổ lưới ô, ô đang sửa, thanh công thức: bấm vào đó là chọn vùng / sửa ô, đã có sự kiện COM
GRID_CLASSES = frozenset({"EXCEL7", "EXCEL6", "EXCEL<"})
CHAIN_DEPTH = 40
CHECK_SECONDS = 1.0  # kiểm file còn mở


def _address(target: Any) -> str:
    """Vùng đầu của địa chỉ, không dấu $ ("$B$5:$H$5,$J$5" → "B5:H5")."""
    return str(target.Address).replace("$", "").split(",")[0]


class _Cached:
    """Phần tử UIA, đọc thuộc tính `classify` cần khi được hỏi lần đầu rồi nhớ lại (mỗi lần đọc là một lần gọi
    sang Excel; nhận diện thường chỉ cần tên lớp của cả chuỗi và vài thuộc tính của các phần tử dưới cùng)."""

    def __init__(self, control: auto.Control) -> None:
        self.control = control

    @cached_property
    def ControlTypeName(self) -> str:  # noqa: N802 — tên theo uiautomation
        return self.control.ControlTypeName

    @cached_property
    def Name(self) -> str:  # noqa: N802
        return self.control.Name or ""

    @cached_property
    def AutomationId(self) -> str:  # noqa: N802
        return self.control.AutomationId or ""

    @cached_property
    def ClassName(self) -> str:  # noqa: N802
        return self.control.ClassName or ""

    def GetChildren(self) -> list[Any]:  # noqa: N802
        return self.control.GetChildren()


def _same(found: Any, node: Any) -> bool:
    return bool(auto.ControlsAreSame(found, getattr(node, "control", node)))


def _wrap(item: Any) -> Any:
    """Tham số sự kiện có thể là con trỏ IDispatch trần (chưa có thuộc tính Name, Parent…): bọc lại."""
    return item if hasattr(item, "_oleobj_") else win32com.client.Dispatch(item)


class _RecordEvents:
    recorder: RecorderThread
    full_name: str

    def _sheet(self, sheet: Any) -> Any | None:
        """Trang tính của file đang ghi, None nếu là file khác."""
        try:
            sheet = _wrap(sheet)
            return sheet if str(sheet.Parent.FullName) == self.full_name else None
        except pywintypes.com_error, AttributeError:
            return None

    def _emit(self, kind: ActionKind, sheet: Any, target: Any = None) -> None:
        try:
            if (ours := self._sheet(sheet)) is None:
                return
            address = _address(_wrap(target)) if target is not None else None
            self.recorder.emit_action(Action(kind, sheet=str(ours.Name), range=address))
        except pywintypes.com_error, AttributeError:
            logger.debug("Không đọc được sự kiện %s", kind, exc_info=True)

    def OnSheetSelectionChange(self, sheet: Any, target: Any) -> None:  # noqa: N802 — tên do COM quy định
        self._emit(ActionKind.SELECT, sheet, target)

    def OnSheetChange(self, sheet: Any, target: Any) -> None:  # noqa: N802
        self._emit(ActionKind.EDIT, sheet, target)

    def OnSheetActivate(self, sheet: Any) -> None:  # noqa: N802
        self._emit(ActionKind.SHEET, sheet)

    def OnWorkbookNewSheet(self, _workbook: Any, sheet: Any) -> None:  # noqa: N802
        self._emit(ActionKind.ADD_SHEET, sheet)


class RecorderThread(QThread):
    opened = pyqtSignal(list)  # tên các trang tính, trang đang mở đứng đầu
    action = pyqtSignal(object)  # Action
    captured = pyqtSignal(str)  # đường dẫn bản sao trạng thái sau bước
    capture_failed = pyqtSignal(str)
    closed = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, path: Path, excel_factory: Callable[[], Any] = attach_or_start_excel) -> None:
        super().__init__()
        self.path = path
        self._factory = excel_factory
        self._lock = threading.Lock()
        self._stop = False
        self._capture: Path | None = None
        self._want_selection = False
        self._events: Any = None
        self._last_ribbon: str | None = None

    # ------------------------------------------------------------ gọi từ luồng giao diện
    def stop(self) -> None:
        with self._lock:
            self._stop = True

    def request_capture(self, target: Path) -> None:
        with self._lock:
            self._capture = target

    def request_selection(self) -> None:
        """Ghi vùng đang chọn làm thao tác đầu của bước (giảng viên bấm nút ngay trên vùng đang chọn)."""
        with self._lock:
            self._want_selection = True

    # ------------------------------------------------------------ luồng ghi
    def emit_action(self, action: Action) -> None:
        if action.kind == ActionKind.RIBBON:
            self._last_ribbon = action.control
        self.action.emit(action)

    def run(self) -> None:
        pythoncom.CoInitialize()
        try:
            with auto.UIAutomationInitializerInThread():
                link = ExcelLink(self.path, self._factory)
                link.open(show_window=True)
                events = win32com.client.WithEvents(link.excel, _RecordEvents)
                events.recorder, events.full_name = self, str(call_with_retry(lambda: link.workbook.FullName))
                self._events = events
                self.opened.emit(self._sheet_names(link))
                self._loop(link)
        except WorkbookClosedError:
            self.closed.emit()
        except (pywintypes.com_error, OSError, ExcelBusyError) as exc:
            logger.exception("Luồng ghi thao tác dừng")
            self.failed.emit(f"Không làm việc được với Excel: {exc}")
        except Exception as exc:  # noqa: BLE001 — lỗi thoát khỏi QThread.run làm cả app tắt không báo gì
            logger.exception("Luồng ghi thao tác dừng vì lỗi chưa lường trước")
            self.failed.emit(f"Gặp lỗi khi ghi thao tác trên Excel: {exc}")
        finally:
            if self._events is not None:
                self._events.close()
                self._events = None
            gc.collect()
            pythoncom.CoUninitialize()

    @staticmethod
    def _sheet_names(link: ExcelLink) -> list[str]:
        names = [str(sheet.Name) for sheet in link.workbook.Worksheets]
        active = link.active_sheet_name()
        return sorted(names, key=lambda name: name != active)

    def _loop(self, link: ExcelLink) -> None:
        excel_pid = win32process.GetWindowThreadProcessId(link.hwnd)[1]
        pressed = False
        last_check = 0.0
        while True:
            pump_messages()
            with self._lock:
                stop, capture, want_selection = self._stop, self._capture, self._want_selection
                self._capture, self._want_selection = None, False
            if stop:
                return
            now = time.monotonic()
            # Hộp thoại đang mở thì Excel từ chối lệnh COM và thử lại mất cả giây: không hỏi lúc bận, để không
            # lỡ lần bấm chuột trong hộp thoại
            if now - last_check >= CHECK_SECONDS and not link.is_busy():
                link.ensure_open()
                last_check = now
            if capture is not None:
                self._save_copy(link, capture)
            if want_selection:
                self._emit_selection(link)
            down = bool(win32api.GetAsyncKeyState(win32con.VK_LBUTTON) & 0x8000)
            if down and not pressed:
                self._on_click(excel_pid)
            pressed = down
            # Chờ tới lượt đọc chuột kế tiếp, nhưng thức dậy ngay khi Excel gửi sự kiện COM
            win32event.MsgWaitForMultipleObjects([], False, LOOP_MS, win32event.QS_ALLINPUT)

    def _save_copy(self, link: ExcelLink, target: Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            call_with_retry(lambda: link.workbook.SaveCopyAs(str(target)))
        except pywintypes.com_error, ExcelBusyError:
            logger.warning("Không lưu được bản sao trạng thái", exc_info=True)
            self.capture_failed.emit(
                "Excel đang bận (còn hộp thoại đang mở hoặc đang gõ trong ô): đóng hộp thoại, nhấn Enter rồi"
                " bấm Ghi nhận bước lại."
            )
            return
        self.captured.emit(str(target))

    def _emit_selection(self, link: ExcelLink) -> None:
        with contextlib.suppress(pywintypes.com_error, ExcelBusyError, AttributeError):
            sheet = link.active_sheet_name()
            address = link.selection(sheet) if sheet else None
            if sheet and address:
                self.emit_action(
                    Action(ActionKind.SELECT, sheet=sheet, range=address.replace("$", "").split(",")[0])
                )

    def _on_click(self, excel_pid: int) -> None:
        action = read_click(excel_pid, self._last_ribbon)
        if action is not None:
            self.emit_action(action)


class ClickWatch:
    """Bắt lần nhấn chuột trái trên Excel và nhận ra thứ vừa bấm (dùng chung cho lúc ghi và lúc dẫn theo chuỗi
    thao tác). Gọi `poll` thường xuyên (≤ 20 ms) trong luồng COM/UIA."""

    def __init__(self) -> None:
        self._pressed = False
        self.last_ribbon: str | None = None

    def poll(self, excel_pid: int) -> Action | None:
        down = bool(win32api.GetAsyncKeyState(win32con.VK_LBUTTON) & 0x8000)
        pressed, self._pressed = self._pressed, down
        if not down or pressed:
            return None
        action = read_click(excel_pid, self.last_ribbon)
        if action is not None and action.kind == ActionKind.RIBBON:
            self.last_ribbon = action.control
        return action

    def release(self) -> None:
        """Đang tắt theo dõi: coi như nút đang nhấn từ trước, để lúc bật lại không nhận nhầm lần nhấn dở."""
        self._pressed = True


class ClickThread(threading.Thread):
    """Luồng riêng chỉ để bắt lần bấm (lúc dẫn theo chuỗi thao tác). Luồng giám sát còn đọc snapshot và tìm
    nút Ribbon để vẽ khung, mỗi lượt có thể mất vài trăm ms: đọc nút chuột trong vòng đó thì lần bấm nhanh
    (nhấn rồi thả trong ~100 ms) lọt giữa hai lượt, và bấm mục menu (Tất cả đường viền) thì menu đã đóng khi
    đọc phần tử dưới chuột — học viên phải làm lại vài lần mới được nhận. Luồng này chỉ đọc UIA, không gọi
    COM của Excel."""

    def __init__(
        self, excel_pid: int, on_click: Callable[[Action], None], enabled: Callable[[], bool]
    ) -> None:
        super().__init__(name="click-watch", daemon=True)
        self._pid = excel_pid
        self._on_click = on_click
        self._enabled = enabled
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()
        self.join(timeout=2)

    def run(self) -> None:
        pythoncom.CoInitialize()
        try:
            with auto.UIAutomationInitializerInThread():
                watch = ClickWatch()
                while not self._stop_event.wait(CLICK_POLL_SECONDS):
                    if not self._enabled():
                        watch.release()
                        continue
                    action = watch.poll(self._pid)
                    if action is not None:
                        self._on_click(action)
        except Exception:  # noqa: BLE001 — luồng phụ: lỗi UIA không được làm dừng phiên chạy thử
            logger.exception("Luồng bắt lần bấm dừng")
        finally:
            pythoncom.CoUninitialize()


CLICK_POLL_SECONDS = 0.01


def read_click(excel_pid: int, last_ribbon: str | None) -> Action | None:
    """Nút chuột vừa nhấn: chỉ xét cửa sổ của tiến trình Excel (bỏ qua cửa sổ gia sư và ứng dụng khác), trừ
    lưới ô và thanh công thức. `last_ribbon`: nút vừa bấm trước đó (mục menu trùng tên ở nhiều menu)."""
    x, y = win32api.GetCursorPos()
    try:
        hwnd = win32gui.WindowFromPoint((x, y))
        if not hwnd or win32process.GetWindowThreadProcessId(hwnd)[1] != excel_pid:
            return None
        if win32gui.GetClassName(hwnd) in GRID_CLASSES:
            return None
        chain: list[_Cached] = []
        node = auto.ControlFromPoint(x, y)
        while node is not None and len(chain) < CHAIN_DEPTH:
            chain.append(_Cached(node))
            node = node.GetParentControl()
        return classify(chain, last_ribbon=last_ribbon, same=_same)
    except Exception:  # noqa: BLE001 — UIA ném nhiều loại lỗi (COMError, LookupError…) khi phần tử vừa mất
        logger.debug("Không đọc được phần tử dưới chuột", exc_info=True)
        return None
