"""Luồng giám sát Excel cho chế độ chạy thử: mở file, bắt sự kiện, đọc snapshot, tính vị trí khung chỉ dẫn.

Chạy trên QThread riêng (COM STA của luồng này), giao tiếp với giao diện chỉ qua signal (quy tắc code 2.3
mục 1, 5). Định dạng ô không phát sự kiện SheetChange, nên ngoài sự kiện còn đọc lại định kỳ (khi Excel không
bận).

Bước làm theo chuỗi thao tác (T6.13): báo vùng chọn (sự kiện SheetSelectionChange) và lần bấm nút Ribbon, mục
menu, điều khiển hộp thoại đã nhận ra (như lúc ghi thao tác) để phiên chạy thử tính chuỗi.
"""

import contextlib
import gc
import logging
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pythoncom
import pywintypes
import uiautomation as auto
import win32com.client
import win32event
import win32process
from PyQt6.QtCore import QThread, pyqtSignal

from excel_core.checks import PrintJob
from excel_core.dialog_catalog import dialog_catalog
from excel_core.formula_steps import FormulaPart, current_part, formula_parts, with_notes
from excel_core.ribbon_catalog import ribbon_locator
from excel_core.snapshot import ReadRequest, same_sheet
from tutor_desktop.agent.formula_typing import typing_problem
from tutor_desktop.agent.guide import (
    ADD_SHEET,
    DIALOG,
    UNSUPPORTED,
    Guide,
    GuideItem,
    fresh_sheet,
    has_sheet,
    line_blocks,
    position,
    selection_matches,
)
from tutor_desktop.agent.preview_session import Highlight
from tutor_desktop.monitor.action_recorder import ClickThread, _address, _wrap
from tutor_desktop.monitor.excel_link import (
    UIA_ERRORS,
    DialogState,
    ExcelBusyError,
    ExcelLink,
    Rect,
    WorkbookClosedError,
    attach_or_start_excel,
    call_with_retry,
    pump_messages,
)

logger = logging.getLogger(__name__)

POLL_SECONDS = 1.5  # đọc lại định kỳ: đổi định dạng không phát sự kiện
PRINT_JOB_SECONDS = 15  # lựa chọn đọc trên trang in còn dùng được chừng này khi sự kiện in tới
RECT_SECONDS = 0.3  # khung chỉ dẫn bám theo cuộn, phóng to, di chuyển cửa sổ (NFR-02 ≤ 300 ms)
LOOP_MS = 20  # đọc nút chuột khi theo dõi chuỗi thao tác; thức dậy ngay khi Excel gửi sự kiện COM
OPEN_CHECK_SECONDS = 0.5  # kiểm file còn mở
FILL_HANDLE = 6  # nửa cạnh khung khoanh nút điền ở góc dưới phải ô nguồn (pixel)
MAX_READ_FAILURES = 5  # lỗi COM lạ liên tiếp chừng này lượt đọc mới dừng giám sát (một lượt hỏng thì đọc lại)


@dataclass(frozen=True)
class MarkRect:
    rect: Rect  # pixel vật lý
    label: str
    role: str  # target | source | location | tab | menu | notice | flag


@dataclass(frozen=True)
class _FormulaPlace:
    """Vị trí đọc lúc Excel rảnh cho thao tác nhập công thức: khóa (trang, ô, mẫu công thức), khung của ô nhận
    công thức ("") và các vùng cần bôi đen, học viên có đang đứng ở ô nhận công thức không."""

    key: tuple[str, str, str]
    rects: dict[str, Rect | None]
    at_cell: bool


def _place_key(item: GuideItem, sheet: str) -> tuple[str, str, str]:
    return sheet, item.range or "", item.formula or ""


class _AppEvents:
    """Sự kiện của Excel.Application; chỉ quan tâm file đang chạy thử."""

    watcher: ExcelWatcher
    full_name: str

    def _ours(self, workbook: Any) -> bool:
        try:
            return str(workbook.FullName) == self.full_name
        except pywintypes.com_error:
            return False

    def OnSheetChange(self, sheet: Any, _target: Any) -> None:  # noqa: N802 — tên do COM quy định
        if self._ours(sheet.Parent):
            self.watcher.mark_changed()

    def OnSheetActivate(self, sheet: Any) -> None:  # noqa: N802
        if self._ours(sheet.Parent):
            self.watcher.request_read()

    def OnSheetSelectionChange(self, sheet: Any, target: Any) -> None:  # noqa: N802
        try:
            sheet = _wrap(sheet)
            if self._ours(sheet.Parent):
                self.watcher.selection_changed.emit(str(sheet.Name), _address(_wrap(target)))
        except pywintypes.com_error, AttributeError:
            logger.debug("Không đọc được vùng chọn mới", exc_info=True)

    def OnWorkbookBeforePrint(self, workbook: Any, _cancel: Any) -> None:  # noqa: N802
        if self._ours(workbook):
            self.watcher.note_print()


class ExcelWatcher(QThread):
    opened = pyqtSignal(str)  # tên file
    snapshot_ready = pyqtSignal(object)  # WorkbookSnapshot
    changed = pyqtSignal()  # người làm vừa sửa ô
    printed = pyqtSignal(object)  # PrintJob, None khi không đọc được số bản, khoảng trang
    dialog_seen = pyqtSignal(int, str)  # lượt vào bước, mã hộp thoại đang mở
    marks_ready = pyqtSignal(int, int, str, list)  # phiên bản, vị trí, trang cần mở, list[MarkRect]
    foreground_changed = pyqtSignal(bool)
    guide_moved = pyqtSignal(int)  # chỗ đang dẫn trong chuỗi thao tác của bước
    selection_changed = pyqtSignal(str, str)  # trang tính, vùng vừa chọn (mọi lần đổi vùng chọn)
    clicked = pyqtSignal(object)  # Action: nút Ribbon, mục menu, điều khiển hộp thoại vừa bấm
    selection_observed = pyqtSignal(int, str, str)  # lượt vào bước, trang tính, địa chỉ đã chọn
    list_separator_ready = pyqtSignal(str)  # dấu phân cách tham số của Excel đang chạy ("," hoặc ";")
    formula_typing = pyqtSignal(str)  # câu nhắc khi công thức đang gõ lệch mẫu; "" là hết lệch
    # Bước nhỏ khi gõ công thức (T7.7): vị trí thao tác enter_formula, bước nhỏ đang làm, lời các bước nhỏ;
    # (-1, -1, []) khi không dẫn bước nhỏ nào
    formula_progress = pyqtSignal(int, int, list)
    excel_info = pyqtSignal(str, int)  # bản Excel (16.0.20326), LanguageID giao diện (0: không đọc được)
    closed = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(
        self,
        path: Path,
        excel_factory: Callable[[], Any] = attach_or_start_excel,
        *,
        show_excel: bool = False,
    ) -> None:
        super().__init__()
        self.path = path
        self._factory = excel_factory
        self._show_excel = show_excel
        self._lock = threading.Lock()
        self._request = ReadRequest()
        self._highlights: list[Highlight] = []
        self._read_now = True
        self._stop = False
        self._events: Any = None
        self._read_failures = 0
        self._foreground: bool | None = None
        self._guide: Guide | None = None
        self._guide_index = -1
        self._last_selection: str | None = None
        # Tên các trang lúc bắt đầu dẫn chuỗi có "thêm trang tính": trang ngoài danh sách là trang vừa thêm
        self._sheet_baseline: tuple[tuple[GuideItem, ...], frozenset[str]] | None = None
        self._visual_revision = 0
        self._focus: Highlight | None = None
        self._origin_focus: Highlight | None = None  # vùng làm bài của bước: cuộn lại khi quay về trang đúng
        self._sheets: tuple[str, ...] = ()  # trang tính được đứng khi làm bước (đầu: trang cần quay về)
        self._waiting_sheet = ""
        self._selection_watch: tuple[int, tuple[str, ...]] = (0, ())
        self._separator = ","
        self._typing_message = ""
        # Vị trí ô/vùng của thao tác nhập công thức đang dẫn, đọc lúc Excel rảnh: khi học viên gõ trong ô,
        # Excel từ chối mọi lệnh COM nên chỉ còn đọc được thanh công thức (UIA)
        self._formula_cache: _FormulaPlace | None = None
        self._formula_progress: tuple[int, int, tuple[str, ...]] = (-1, -1, ())
        # Thao tác trong hộp thoại kiểu ô nhập, ô chọn, nút: xong khi học viên bấm vào (tiêu điểm chuyển tới
        # điều khiển đó). Tiêu điểm sẵn có lúc hộp thoại vừa mở không tính: phải thấy điều khiển chưa có
        # tiêu điểm trước.
        self._dialog_unfocused: set[int] = set()
        self._dialog_visited: set[int] = set()
        self._watch_clicks = False
        self._dialog_watch: tuple[int, tuple[str, ...]] = (0, ())
        self._watch_print = False
        self._print_job: tuple[float, PrintJob] | None = None  # lựa chọn đọc gần nhất khi trang in đang mở

    # ------------------------------------------------------------ gọi từ luồng giao diện
    def set_request(self, request: ReadRequest, *, read_now: bool = True) -> None:
        """Đổi yêu cầu đọc; `read_now=False`: chỉ dùng từ lượt đọc kế tiếp (sự kiện hoặc định kỳ)."""
        with self._lock:
            self._request = request
            if read_now:
                self._read_now = True

    def set_visuals(
        self,
        highlights: list[Highlight],
        guide: Guide | None,
        focus: Highlight | None = None,
        sheets: tuple[str, ...] = (),
    ) -> int:
        """Đổi lời dẫn và vùng khoanh cùng lúc, trả phiên bản để bỏ khung từ bước cũ.

        `sheets`: trang tính được đứng khi làm bước (trang đầu là trang cần quay về). Mở trang khác thì
        mỗi nhịp đều chỉ lại tab trang đó, quay về đúng trang thì cuộn lại tới vùng làm bài và dẫn tiếp."""
        with self._lock:
            self._highlights = list(highlights)
            self._guide = guide
            self._dialog_unfocused.clear()
            self._dialog_visited.clear()
            self._focus = self._origin_focus = focus
            self._sheets = tuple(sheets)
            self._visual_revision += 1
            return self._visual_revision

    def request_read(self) -> None:
        with self._lock:
            self._read_now = True

    def set_selection_watch(self, epoch: int, sheets: tuple[str, ...]) -> None:
        """Theo dõi điều kiện chọn vùng độc lập với việc bật hoặc tắt khoanh vùng."""
        with self._lock:
            self._selection_watch = (epoch, sheets)

    def set_dialog_watch(self, epoch: int, dialogs: tuple[str, ...], printing: bool) -> None:
        """Hộp thoại phải thấy đã mở ở bước hiện tại; `printing`: đọc số bản, khoảng trang trên trang in."""
        with self._lock:
            self._dialog_watch = (epoch, dialogs)
            self._watch_print = printing

    def note_print(self) -> None:
        """Excel sắp in. Lúc này trang in đã đóng nên dùng lựa chọn đọc được ngay trước đó."""
        seen, self._print_job = self._print_job, None
        fresh = seen is not None and time.monotonic() - seen[0] <= PRINT_JOB_SECONDS
        self.printed.emit(seen[1] if seen is not None and fresh else None)

    def mark_changed(self) -> None:
        self.changed.emit()
        self.request_read()

    def stop(self) -> None:
        with self._lock:
            self._stop = True

    def set_click_watch(self, on: bool) -> None:
        """Nhận ra lần bấm trên Excel (bước làm theo chuỗi thao tác); tắt thì không đọc UIA khi bấm."""
        with self._lock:
            self._watch_clicks = on

    # ------------------------------------------------------------ luồng giám sát
    def run(self) -> None:
        pythoncom.CoInitialize()
        try:
            with auto.UIAutomationInitializerInThread():
                link = self._open()
                clicks = ClickThread(
                    win32process.GetWindowThreadProcessId(link.hwnd)[1], self.clicked.emit, self._clicks_on
                )
                clicks.start()
                try:
                    self._loop(link)
                finally:
                    clicks.stop()
        except WorkbookClosedError:
            self.closed.emit()
        except ExcelBusyError:
            logger.warning("Excel bận quá lâu khi mở file")
            self.failed.emit(
                "Excel đang bận (có hộp thoại đang mở?). Đóng hộp thoại rồi mở lại chế độ chạy thử."
            )
        except (pywintypes.com_error, OSError) as exc:
            logger.exception("Luồng giám sát dừng")
            self.failed.emit(f"Không làm việc được với Excel: {exc}")
        except Exception as exc:  # noqa: BLE001 — lỗi thoát khỏi QThread.run làm cả app tắt không báo gì
            logger.exception("Luồng giám sát dừng vì lỗi chưa lường trước")
            self.failed.emit(f"Gia sư gặp lỗi khi đọc Excel, hãy báo giảng viên: {exc}")
        finally:
            # Nhả mọi tham chiếu COM của luồng này trước khi CoUninitialize (giữ lại thì tiến trình Excel do
            # app mở không thoát được khi người dùng đóng Excel)
            if self._events is not None:
                self._events.close()  # ngắt kết nối sự kiện COM
                self._events = None
            gc.collect()
            pythoncom.CoUninitialize()

    def _clicks_on(self) -> bool:
        with self._lock:
            return self._watch_clicks

    def _emit_excel_info(self, link: ExcelLink) -> None:
        """Bản Excel và ngôn ngữ giao diện cho kết quả chạy thử (GĐ8 bước 8.3); không đọc được thì bỏ qua."""
        try:
            excel = link.excel
            build = f"{call_with_retry(lambda: excel.Version)}.{call_with_retry(lambda: excel.Build)}"
            language = int(call_with_retry(lambda: excel.LanguageSettings.LanguageID(2)))  # msoLanguageIDUI
        except Exception:  # noqa: BLE001 — thông tin phụ, không được làm hỏng phiên chạy thử
            logger.debug("Không đọc được bản Excel, ngôn ngữ giao diện", exc_info=True)
            return
        self.excel_info.emit(build, language)

    def _open(self) -> ExcelLink:
        link = ExcelLink(self.path, self._factory)
        link.open(show_window=self._show_excel)
        events = win32com.client.WithEvents(link.excel, _AppEvents)
        events.watcher, events.full_name = self, str(call_with_retry(lambda: link.workbook.FullName))
        self._events = events  # giữ tham chiếu: mất thì không nhận sự kiện nữa
        self.opened.emit(str(call_with_retry(lambda: link.workbook.Name)))
        self._emit_excel_info(link)
        self._separator = link.list_separator()
        self.list_separator_ready.emit(self._separator)
        return link

    def _take(
        self,
    ) -> tuple[
        bool, ReadRequest, list[Highlight], Guide | None, int, Highlight | None, tuple[str, ...], bool
    ]:
        with self._lock:
            read_now, self._read_now = self._read_now, False
            return (
                read_now,
                self._request,
                self._highlights,
                self._guide,
                self._visual_revision,
                self._focus,
                self._sheets,
                self._stop,
            )

    def _loop(self, link: ExcelLink) -> None:
        last_read = last_marks = last_open = 0.0
        previous_frame: tuple[int, int, str, list[MarkRect]] | None = None
        while True:
            pump_messages()
            read_now, request, highlights, guide, revision, focus, sheets, stop = self._take()
            if stop:
                return
            now = time.monotonic()
            if now - last_open >= OPEN_CHECK_SECONDS:
                link.ensure_open()
                last_open = now
            if now - last_marks >= RECT_SECONDS:
                self._observe_selection(link)
                self._observe_dialogs(link)
            if (read_now or now - last_read >= POLL_SECONDS) and not link.is_busy():
                last_read = now
                self._read(link, request)
            if now - last_marks >= RECT_SECONDS:
                if previous_frame is None or revision != previous_frame[0]:
                    self._guide_index, self._last_selection = -1, None
                marks = self._marks(link, highlights, guide, focus, sheets)
                frame = (revision, self._guide_index, self._waiting_sheet, marks)
                if frame != previous_frame:
                    self.marks_ready.emit(*frame)
                    previous_frame = frame
                last_marks = now
            win32event.MsgWaitForMultipleObjects([], False, LOOP_MS, win32event.QS_ALLINPUT)

    def _observe_selection(self, link: ExcelLink) -> None:
        """Chỉ đọc vùng của workbook đang chạy thử; Excel bận thì chờ lượt sau."""
        with self._lock:
            epoch, sheets = self._selection_watch
        if not sheets or link.is_busy():
            return
        for sheet in sheets:
            with contextlib.suppress(pywintypes.com_error, AttributeError, ExcelBusyError):
                address = link.selection(sheet)
                if address is not None:
                    self.selection_observed.emit(epoch, sheet, address)

    def _observe_dialogs(self, link: ExcelLink) -> None:
        """Hộp thoại bước cần thấy mở, lựa chọn trên trang in; đọc bằng Win32, UIA, không cần Excel rảnh."""
        with self._lock:
            (epoch, dialogs), printing = self._dialog_watch, self._watch_print
        for dialog in dialogs:
            if link.dialog_open(dialog):
                self.dialog_seen.emit(epoch, dialog)
        if printing and (job := link.print_job()) is not None:
            self._print_job = (time.monotonic(), job)

    def _read(self, link: ExcelLink, request: ReadRequest) -> bool:
        """Một lượt đọc snapshot.

        Excel bận thì đọc lại ngay vòng sau. Lỗi COM lạ thì bỏ lượt, chờ lượt đọc định kỳ; chỉ dừng giám sát
        khi hỏng MAX_READ_FAILURES lượt liền (Excel lỡ trả lỗi lúc đang tải file thì không sao).
        """
        try:
            snapshot = link.snapshot(request)
        except ExcelBusyError:
            self.request_read()
            return False
        except pywintypes.com_error:
            self._read_failures += 1
            if self._read_failures >= MAX_READ_FAILURES:
                raise
            logger.warning("Đọc Excel lỗi (lần %d), đọc lại sau", self._read_failures, exc_info=True)
            return False
        self._read_failures = 0
        self.snapshot_ready.emit(snapshot)
        return True

    @staticmethod
    def _sheet_tab_marks(link: ExcelLink, sheet: str, label: str) -> list[MarkRect]:
        """Khung quanh tab trang tính cần mở (ở đáy cửa sổ Excel)."""
        rect = link.sheet_tab_rect(sheet)
        return [MarkRect(rect, label, "location")] if rect else []

    def _guide_marks(self, link: ExcelLink, guide: Guide, busy: bool) -> list[MarkRect]:
        """Khung cho đúng chỗ đang dẫn: chưa chọn đúng vùng thì khoanh tiêu đề cột/dòng cần chọn (nhãn nằm
        trên dải tiêu đề), chọn rồi thì khoanh nút, mở menu rồi thì khoanh mục trong menu."""
        items, total = guide.items, len(guide.items)
        # Thao tác đầu "chọn trang tính": chưa mở đúng trang thì khoanh tab trang tính, mở rồi thì dẫn tiếp
        lead = 1 if items[0].action == "select_sheet" else 0
        sheet = (items[0].sheet or guide.sheet) if lead else guide.sheet
        if not busy:
            # Excel bận giữa chừng: dùng vùng chọn đọc lần trước
            with contextlib.suppress(pywintypes.com_error, AttributeError):
                self._last_selection = link.selection(sheet)
            if self._last_selection is None and (lead or items[0].action == "select_cells"):
                self._waiting_sheet = sheet
        if lead and (self._last_selection is None or total == 1):
            if guide.active_index is None and self._guide_index != 0:
                self._guide_index = 0
                self.guide_moved.emit(0)
            if self._last_selection is not None:
                return []
            return self._sheet_tab_marks(link, sheet, f"1/{total}. {items[0].text}")
        rest = items[lead:]
        selected = selection_matches(rest[0], self._last_selection)
        found: dict[int, tuple[Rect, str]] = {}
        states: dict[int, DialogState | None] = {}

        def dialog_state(index: int) -> DialogState | None:
            if index not in states:
                item = items[index]
                states[index] = link.dialog_state(item.dialog or "", item.dialog_tab, item.control)
            return states[index]

        def shown(index: int) -> bool:
            item = items[index]
            if item.action == DIALOG:
                return link.dialog_open(item.dialog or "")
            target = link.ui_target(item.control or "", item.tab)
            if target is not None:
                found[index] = target
            # Dòng khuất trong danh sách đang mở vẫn tính là đã tới bước đó (chỉ cần cuộn)
            return target is not None and target[1] in {"control", "scroll", "open_menu"}

        names: list[str] | None = None

        def sheet_names() -> list[str]:
            nonlocal names
            if names is None:
                names = []
                with contextlib.suppress(pywintypes.com_error, AttributeError):
                    names = link.sheet_names()
            return names

        def done(index: int) -> bool:
            item = items[index]
            if item.action == DIALOG:
                return self._dialog_done(index, dialog_state(index))
            if item.action == ADD_SHEET:
                return has_sheet(sheet_names(), item.sheet or "")
            # Nhập/sao chép công thức xong khi ô (vùng đích) đã có công thức. Excel bận (đang gõ trong ô) thì
            # chưa xong: lệnh COM bị từ chối, không chờ
            if busy:
                return False
            with contextlib.suppress(pywintypes.com_error, AttributeError):
                return link.has_formula(item.range or "", sheet)
            return False

        index = (
            guide.active_index
            if guide.active_index is not None
            else lead + position(rest, selected, lambda i: shown(lead + i), lambda i: done(lead + i))
        )
        if index != self._guide_index:
            self._guide_index = index
            self.guide_moved.emit(index)
        item = items[index]
        label = f"{index + 1}/{total}. {item.text}"
        if item.action != "enter_formula":
            self._report_formula_progress(-1, -1, ())
        self._check_typing(link, item, sheet, busy)
        if item.action == UNSUPPORTED:
            # Mục guide hỏng hoặc chưa hỗ trợ: không khoanh, lời dẫn vẫn hiện ở cửa sổ gia sư
            return []
        if item.action == DIALOG:
            return self._dialog_marks(link, item, f"{index + 1}/{total}", dialog_state(index))
        if item.action == ADD_SHEET:
            return self._add_sheet_marks(link, guide, item, f"{index + 1}/{total}", sheet_names())
        if any(i.action == DIALOG for i in items):
            # Đang không ở thao tác trong hộp thoại (đã đóng hoặc chưa mở): lần mở sau tính lại từ đầu
            self._dialog_unfocused.clear()
            self._dialog_visited.clear()
        if item.action == "enter_formula" and item.range:
            return self._formula_marks(link, item, sheet, index, total, busy)
        if item.action == "fill" and item.range and item.source:
            return self._fill_marks(link, item, sheet, index, total)
        if item.action == "select_cells" and item.range:
            # Ô cần chọn nằm trên trang đang được dẫn (trang của thao tác "mở trang tính" đầu chuỗi nếu có)
            rect = link.cell_rect(item.range, sheet)
            if rect is None and self._waiting_sheet:
                # Đang ở trang tính khác: chỉ vào tab trang tính cần mở trước
                return self._sheet_tab_marks(link, self._waiting_sheet, f"{label} (mở trang tính trước)")
            return [MarkRect(rect, label, "location")] if rect else []
        if item.action == "select":
            # Mỗi nhóm cột liền nhau một khung (D–E và H, không trùm F, G); khung sau ghi "+ giữ Ctrl"
            unit = "cột" if item.axis == "cols" else "dòng"
            marks = []
            for number, block in enumerate(line_blocks(item)):
                rect = link.header_rect(block)
                if rect is None:
                    continue
                name = block[0] if len(block) == 1 else f"{block[0]}–{block[-1]}"
                marks.append(
                    MarkRect(rect, label if number == 0 else f"+ giữ Ctrl: {unit} {name}", "location")
                )
            return marks
        target = found.get(index) or link.ui_target(item.control or "", item.tab)
        if target is None:
            return []
        rect, kind = target
        if kind == "tab":
            return [MarkRect(rect, f"{index + 1}/{total}. Mở thẻ chứa nút trước: {item.text}", "tab")]
        if kind == "missing":
            # Thẻ mở rồi: không bảo mở thẻ nữa (học viên bấm mãi mà lời dẫn không đổi)
            return [MarkRect(rect, f"{index + 1}/{total}. Tìm trong thẻ đang mở này: {item.text}", "tab")]
        if kind == "open_menu":
            return [MarkRect(rect, f"{index + 1}/{total}. Chọn trong menu đang mở: {item.text}", "location")]
        if kind == "scroll":
            return [MarkRect(rect, f"{index + 1}/{total}. Cuộn danh sách để thấy: {item.text}", "location")]
        if kind == "parent":
            return [MarkRect(rect, f"{index + 1}/{total}. Mở mục được khoanh trước: {item.text}", "location")]
        locator = ribbon_locator(item.control or "", item.tab)
        role = "menu" if locator and locator.kind in {"menu_item", "dialog"} else "location"
        return [MarkRect(rect, label, role)]

    def _add_sheet_marks(
        self, link: ExcelLink, guide: Guide, item: GuideItem, number: str, names: list[str]
    ) -> list[MarkRect]:
        """Thêm trang tính: chưa có trang mới thì khoanh nút + cạnh các tab; có trang vừa thêm (chưa đặt tên
        cần có) thì khoanh tab đó, nhắc nhấp đúp rồi gõ tên. Đã có trang đúng tên: chờ điều kiện của bước."""
        sheet = item.sheet or ""
        if has_sheet(names, sheet):
            return []
        if self._sheet_baseline is None or self._sheet_baseline[0] != guide.items:
            self._sheet_baseline = (guide.items, frozenset(names))
        wanted = [i.sheet or "" for i in guide.items if i.action == ADD_SHEET]
        fresh = fresh_sheet(names, self._sheet_baseline[1], wanted)
        if fresh is not None:
            rect = link.sheet_tab_rect(fresh)
            if rect is not None:
                return [MarkRect(rect, f"{number}. Nhấp đúp tab {fresh} rồi gõ tên: {sheet}", "location")]
        rect = link.add_sheet_rect()
        if rect is None:
            return []
        return [MarkRect(rect, f"{number}. Bấm + để thêm trang mới, đặt tên {sheet}", "location")]

    def _dialog_done(self, index: int, state: DialogState | None) -> bool:
        if state is None:
            return False
        if not state.by_focus:
            return state.done  # mục đã chọn, ô đã đánh dấu, tab đã mở
        if not state.focused:
            self._dialog_unfocused.add(index)
        elif index in self._dialog_unfocused:
            self._dialog_visited.add(index)
        return index in self._dialog_visited

    @staticmethod
    def _dialog_marks(
        link: ExcelLink, item: GuideItem, number: str, state: DialogState | None
    ) -> list[MarkRect]:
        """Khoanh điều khiển trong hộp thoại; tab chưa mở thì khoanh tab, điều khiển chưa hiện thì khoanh mục
        phải chọn trước. Hộp thoại chưa mở (hoặc vừa đóng) thì chỉ về nút mở trên Ribbon."""
        if state is not None:
            caption = {
                "tab": f"{number}. Mở tab được khoanh trước: {item.text}",
                "parent": f"{number}. Chọn mục được khoanh trước: {item.text}",
            }.get(state.kind, f"{number}. {item.text}")
            return [MarkRect(state.rect, caption, "menu")]
        info = dialog_catalog().get(item.dialog or "")
        if info is None or info.open_hint or link.dialog_open(info.id):
            # Không có nút mở thẳng (lời dẫn đã chỉ cách mở), hoặc hộp thoại đang mở mà không tìm thấy điều
            # khiển (bản Excel khác danh mục)
            return []
        opener = info.openers[0]
        target = link.ui_target(opener.control, opener.tab)
        if target is None:
            return []
        rect, kind = target
        if kind in {"tab", "missing"}:
            where = "Mở thẻ chứa" if kind == "tab" else "Tìm trong thẻ đang mở này"
            return [MarkRect(rect, f"{number}. {where} nút mở hộp thoại {info.label}: {item.text}", "tab")]
        return [MarkRect(rect, f"{number}. Mở hộp thoại {info.label} trước: {item.text}", "location")]

    def _fill_marks(
        self, link: ExcelLink, item: GuideItem, sheet: str, index: int, total: int
    ) -> list[MarkRect]:
        """Sao chép công thức: kéo nút điền thì khoanh góc dưới phải ô nguồn (nút điền) và vùng đích;
        Copy/Paste thì khoanh ô nguồn (Ctrl+C) rồi vùng đích (dán)."""
        marks = []
        source = link.cell_rect(item.source or "", sheet)
        target = link.cell_rect(item.range or "", sheet)
        if source is not None:
            if item.method == "copy_paste":
                marks.append(MarkRect(source, f"{index + 1}/{total}. Ctrl+C ô này", "location"))
            else:
                right, bottom = source[2], source[3]
                handle = (
                    right - FILL_HANDLE,
                    bottom - FILL_HANDLE,
                    right + FILL_HANDLE,
                    bottom + FILL_HANDLE,
                )
                marks.append(MarkRect(handle, f"{index + 1}/{total}. {item.text}", "location"))
        if target is not None:
            caption = "chọn vùng này rồi Ctrl+V" if item.method == "copy_paste" else "kéo tới hết vùng này"
            marks.append(MarkRect(target, caption, "location"))
        return marks

    def _check_typing(self, link: ExcelLink, item: GuideItem, sheet: str, busy: bool = False) -> None:
        """Đang dẫn nhập công thức và học viên đang gõ ở đúng ô: đọc thanh công thức, nhắc lỗi chắc chắn.
        Excel đang bận (học viên đang gõ trong ô) thì dùng ô đang chọn đọc lần trước."""
        message = ""
        if item.action == "enter_formula" and item.formula and item.range:
            with contextlib.suppress(pywintypes.com_error, AttributeError):
                if self._at_formula_cell(link, item, sheet, busy):
                    typed = link.formula_bar_text()
                    message = (typing_problem(typed, item.formula, self._separator) or "") if typed else ""
        if message != self._typing_message:
            self._typing_message = message
            self.formula_typing.emit(message)

    def _at_formula_cell(self, link: ExcelLink, item: GuideItem, sheet: str, busy: bool) -> bool:
        """Học viên đang đứng ở ô nhận công thức (ô đầu của vùng). Excel bận thì theo lần đọc trước."""
        cache = self._formula_cache
        if busy:
            return cache is not None and cache.key == _place_key(item, sheet) and cache.at_cell
        return link.active_cell(sheet) == (item.range or "").split(":")[0]

    def _formula_marks(
        self, link: ExcelLink, item: GuideItem, sheet: str, index: int, total: int, busy: bool
    ) -> list[MarkRect]:
        """Nhập công thức: khoanh ô nhận công thức. Dẫn từng bước nhỏ (mặc định): đọc thanh công thức để biết
        học viên đang ở bước nào (gõ =SUM(, bôi vùng, dấu phân cách, đóng ngoặc, Enter) rồi khoanh đúng chỗ
        của bước đó (vùng cần bôi đen hay ô nhận công thức), nhãn ghi bước nhỏ."""
        number = f"{index + 1}/{total}"
        parts = (
            with_notes(formula_parts(item.formula, item.range or "", self._separator), dict(item.notes))
            if item.stepwise and item.formula
            else ()
        )
        key = _place_key(item, sheet)
        if not busy:
            rects: dict[str, Rect | None] = {"": link.cell_rect(item.range or "", sheet)}
            for part in parts:
                if part.highlight and part.highlight not in rects:
                    rects[part.highlight] = link.cell_rect(part.highlight, sheet)
            at_cell = link.active_cell(sheet) == (item.range or "").split(":")[0]
            self._formula_cache = _FormulaPlace(key, rects, at_cell)
        cache = self._formula_cache
        if cache is None or cache.key != key:
            return []  # chưa đọc được vị trí lúc Excel rảnh
        target = cache.rects.get("")
        if not parts:
            self._report_formula_progress(-1, -1, ())
            return [MarkRect(target, f"{number}. {item.text}", "location")] if target else []
        current = current_part(parts, link.formula_bar_text(), cache.at_cell)
        self._report_formula_progress(index, current, tuple(part.text for part in parts))
        part: FormulaPart = parts[current]
        rect = cache.rects.get(part.highlight or "") or target
        label = f"{number} · {current + 1}/{len(parts)}. {part.text}"
        return [MarkRect(rect, label, "location")] if rect else []

    def _report_formula_progress(self, index: int, part: int, texts: tuple[str, ...]) -> None:
        progress = (index, part, texts)
        if progress != self._formula_progress:
            self._formula_progress = progress
            self.formula_progress.emit(index, part, list(texts))

    def _wrong_sheet_marks(self, link: ExcelLink, sheets: tuple[str, ...]) -> list[MarkRect] | None:
        """Học viên đang ở trang tính khác trang của bước (của file chạy thử): chỉ vào tab trang cần quay về
        và nhớ cuộn lại tới vùng làm bài khi về đúng trang. None khi đang đúng trang (hoặc đang ở file khác:
        lúc đó không thấy tab của file chạy thử để chỉ)."""
        active = link.active_sheet_name()
        if active is None or any(same_sheet(active, sheet) for sheet in sheets):
            return None
        self._waiting_sheet = sheets[0]
        with self._lock:
            self._focus = self._origin_focus
        if self._guide_index > 0:
            # Lệch khỏi trang đang làm: chuỗi thao tác quay về đầu, về đúng trang thì tính lại chỗ dẫn
            self._guide_index = 0
            self.guide_moved.emit(0)
        return self._sheet_tab_marks(link, sheets[0], f"Bấm vào trang tính {sheets[0]} để làm tiếp")

    def _marks(
        self,
        link: ExcelLink,
        highlights: list[Highlight],
        guide: Guide | None = None,
        focus: Highlight | None = None,
        sheets: tuple[str, ...] = (),
    ) -> list[MarkRect]:
        self._waiting_sheet = ""
        try:
            foreground = link.is_foreground(os.getpid())
            if foreground != self._foreground:
                self._foreground = foreground
                self.foreground_changed.emit(foreground)
            if not foreground or (not highlights and guide is None):
                return []
            busy = link.is_busy()
            if sheets and not busy:
                wrong = self._wrong_sheet_marks(link, sheets)
                if wrong is not None:
                    return wrong
            if not busy and focus and focus.range:
                if not link.reveal_cells(focus.range, focus.sheet):
                    self._waiting_sheet = focus.sheet or ""
                    if focus.sheet:
                        return self._sheet_tab_marks(link, focus.sheet, f"Bấm vào trang tính {focus.sheet}")
                    return []
                # Chỉ cuộn một lần. Nếu người học chưa mở đúng trang, giữ yêu cầu tới lúc họ chuyển sang.
                with self._lock:
                    if self._focus is focus:
                        self._focus = None
            if guide is not None and guide.items:
                return self._guide_marks(link, guide, busy)
            marks = []
            for item in highlights:
                if item.range and not busy:
                    rect = link.cell_rect(item.range, item.sheet)
                    role = {"source": "source", "hint": "location", "notice": "notice", "flag": "flag"}.get(
                        item.role, "target"
                    )
                    if rect:
                        marks.append(MarkRect(rect, item.label, role))
                elif item.control:
                    locator = ribbon_locator(item.control, item.tab)
                    popup = locator is not None and locator.kind in {"menu_item", "dialog"}
                    if busy and not popup:
                        continue
                    found = link.ui_target(item.control, item.tab)
                    if busy and found and found[1] != "control":
                        continue
                    if found:
                        rect, kind = found
                        label = item.label
                        if kind == "tab":
                            label = f"Mở thẻ chứa nút {item.label}"
                        elif kind == "missing":
                            label = f"Tìm trong thẻ đang mở này: {item.label}"
                        elif kind == "open_menu":
                            label = f"Chọn trong menu đang mở: {item.label}"
                        elif kind == "parent":
                            label = f"Mở mục được khoanh để đến {item.label}"
                        role = (
                            "tab"
                            if kind in {"tab", "missing"}
                            else "menu"
                            if popup and kind == "control"
                            else "location"
                        )
                        marks.append(MarkRect(rect, label, role))
            return marks
        except (pywintypes.com_error, AttributeError, ExcelBusyError, *UIA_ERRORS):
            # Khung chỉ dẫn không bao giờ được làm dừng luồng giám sát: lỗi thì bỏ nhịp này
            logger.debug("Bỏ một nhịp tính khung chỉ dẫn", exc_info=True)
            return []
