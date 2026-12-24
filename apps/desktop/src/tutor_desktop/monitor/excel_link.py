"""Kết nối Excel qua COM cho luồng giám sát: mở file, đọc snapshot, tọa độ vùng ô và nút Ribbon trên màn hình.

Mọi hàm ở đây chạy trên luồng giám sát (đã CoInitialize), không chạy trên luồng giao diện (quy tắc code 2.3
mục 1). Chỉ đọc: không ghi gì vào workbook (NFR-06), không bao giờ đóng Excel của người dùng (mục 4).

Kết quả spike GĐ2 dùng ở đây:
- Excel bận (đang sửa ô, mở hộp thoại) có hai dạng lỗi: com_error 0x80010001/0x8001010A (và 0x800AC472 khi
  Excel bỏ qua lệnh) và AttributeError khi gọi trễ; biết Excel bận bằng GetIDsOfNames thô lên CommandBars,
  không dùng Excel.Ready (T2.2).
- Tọa độ ô: COM PointsToScreenPixels chỉ đúng khi DPI cửa sổ Excel bằng DPI hệ thống; khác thì dùng UIA ô
  đầu, ô cuối của phần vùng đang hiện (T2.5). Nút Ribbon tìm theo AutomationId = idMso (T2.4).
- Tiêu đề cột/dòng là DataItem con trực tiếp của lưới "Grid", tên là chữ cột/số dòng ("D", "19").
- Mục trong menu thả xuống (Format, mũi tên Insert/Delete) KHÔNG có AutomationId, chỉ có tên hiển thị; chỉ
  hiện trong cây UIA khi menu cha đang mở (ExpandCollapseState = Expanded), nằm dưới nút mở menu hoặc dưới
  nút cha của nó (nút tách Insert/Delete). Popup menu là cửa sổ riêng của tiến trình Excel.
- Ô chọn Number Format (`NumberFormatGallery`, ComboBox) khi mở có các dòng General…Text là ListItem (không có
  AutomationId) nằm dưới ô; dòng bị khuất trong danh sách có IsOffscreen = True, phải cuộn mới thấy.
- Đọc vùng chọn (ActiveWindow.RangeSelection.Address) không làm đổi vùng chọn, đọc được cả khi menu đang mở.
- Hộp thoại (Format Cells, Sort, Page Setup, Insert Chart) là cửa sổ riêng của tiến trình Excel, lớp
  `bosa_sdm_XL9` hoặc `NUIDialog`; Page Setup thuộc một cửa sổ `XLMAIN` khác của cùng tiến trình nên tìm theo
  tiến trình, không theo cửa sổ chủ (spike S2). Điều khiển bên trong tìm theo danh mục `dialogs.json`.
"""

import _ctypes
import contextlib
import ctypes
import logging
import time
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pythoncom
import pywintypes
import uiautomation as auto
import win32api
import win32com.client
import win32con
import win32gui
import win32process

from excel_core.checks import PrintJob
from excel_core.dialog_catalog import DialogInfo, dialog_catalog
from excel_core.readers.com_reader import read_workbook_com
from excel_core.ribbon_catalog import (
    MENU_ITEMS,
    RibbonLocator,
    menu_name,
    menu_parent,
    ribbon_locator,
    screen_candidates,
)
from excel_core.snapshot import ReadRequest, WorkbookSnapshot, find_sheet, same_sheet
from tutor_desktop.monitor.dialog_locator import SELECTABLE, TOGGLE, find_control, is_done, locate, walk
from tutor_desktop.monitor.uia_search import find_first

logger = logging.getLogger(__name__)

RPC_E_CALL_REJECTED = -2147418111  # 0x80010001
RPC_E_SERVERCALL_RETRYLATER = -2147417846  # 0x8001010A
# Excel bỏ qua lệnh vì đang bận việc khác: vừa mở file, đang kéo chuột chọn vùng… (gặp khi chạy thử bài 06)
VBA_E_IGNORE = -2146777998  # 0x800AC472
BUSY_CODES = {RPC_E_CALL_REJECTED, RPC_E_SERVERCALL_RETRYLATER, VBA_E_IGNORE}
BUSY_ATTEMPTS = 5
BUSY_DELAY_SECONDS = 0.1
OPEN_ATTEMPTS = 50  # mở file: Excel có thể bận vài giây (đang tải, đang vẽ)
XL_MINIMIZED = -4140
XL_NORMAL = -4143
UIA_SEARCH_DEPTH = 30
RIBBON_CLASS = "MsoCommandBar"
RIBBON_PARENTS = 12  # thẻ Home nằm dưới thanh Ribbon vài cấp
MISSING_SECONDS = 1.0
MENU_SEARCH_DEPTH = 8
MENU_ITEM_TYPES = frozenset({"MenuItemControl", "ListItemControl"})  # mục menu và dòng trong ô chọn (gallery)
EXPANDED = 1  # ExpandCollapseState.Expanded
# Lỗi khi đọc cây UIA: phần tử biến mất giữa chừng (menu vừa đóng, Ribbon vẽ lại) báo COMError
# 0x80040201 UIA_E_ELEMENTNOTAVAILABLE; không tìm thấy thì uiautomation báo LookupError
UIA_ERRORS = (LookupError, OSError, _ctypes.COMError)

type Com = Any
type Rect = tuple[int, int, int, int]  # pixel vật lý: trái, trên, phải, dưới


def dialog_hwnd(owner: int, locator: RibbonLocator) -> int | None:
    """Tìm hộp thoại đang hiện có tên và lớp khớp, thuộc tiến trình Excel của cửa sổ workbook."""
    return find_dialog(owner, locator.class_name or "", locator.names)


def find_dialog(owner: int, class_name: str, names: Sequence[str]) -> int | None:
    """Cửa sổ hộp thoại đang hiện, đúng lớp và tiêu đề, cùng tiến trình với cửa sổ `owner`. Không lọc theo
    cửa sổ chủ: Page Setup thuộc một cửa sổ XLMAIN khác của cùng tiến trình (spike S2)."""
    wanted = {menu_name(name) for name in names}
    pid = win32process.GetWindowThreadProcessId(owner)[1]
    matches: list[int] = []

    def visit(hwnd: int, _: object) -> bool:
        if (
            win32gui.IsWindowVisible(hwnd)
            and win32gui.GetClassName(hwnd) == class_name
            and menu_name(win32gui.GetWindowText(hwnd)) in wanted
            and win32process.GetWindowThreadProcessId(hwnd)[1] == pid
        ):
            matches.append(hwnd)
        return True

    win32gui.EnumWindows(visit, None)
    return matches[0] if matches else None


def dialog_element(owner: int, info: DialogInfo) -> auto.Control | None:
    """Gốc của hộp thoại đang mở; None khi chưa mở. Trang in (File → Print) nằm trong cửa sổ Excel: tìm cửa sổ
    con đúng lớp, có điều khiển đầu danh mục (thẻ File đang ở mục khác thì không có)."""
    if not info.embedded:
        hwnd = find_dialog(owner, info.class_name, info.uia_names)
        return auto.ControlFromHandle(hwnd) if hwnd else None
    hosts: list[int] = []

    def visit(hwnd: int, _: object) -> bool:
        if win32gui.IsWindowVisible(hwnd) and win32gui.GetClassName(hwnd) == info.class_name:
            hosts.append(hwnd)
        return True

    with contextlib.suppress(pywintypes.error):
        win32gui.EnumChildWindows(owner, visit, None)
    root = auto.ControlFromHandle(hosts[0]) if hosts else None
    return root if root is not None and find_control(root, info, info.controls[0]) is not None else None


def context_menu(owner: int, names: Sequence[str]) -> auto.Control | None:
    """Menu chuột phải đang mở của tiến trình Excel: cửa sổ popup riêng ("Net UI Tool Window"), trong cây UIA
    là MenuControl tên "Context Menu" nằm dưới cửa sổ XLMAIN của Excel (spike S2 phần 3)."""
    wanted = {menu_name(name) for name in names}
    pid = win32process.GetWindowThreadProcessId(owner)[1]

    def matches(control: auto.Control) -> bool:
        return control.ControlTypeName == "MenuControl" and menu_name(control.Name) in wanted

    for window in auto.GetRootControl().GetChildren():
        if window.ProcessId != pid:
            continue
        if matches(window):
            return window
        for child in window.GetChildren() if window.ClassName == "XLMAIN" else ():
            if matches(child):
                return child
    return None


@dataclass(frozen=True)
class DialogState:
    """Chỗ dẫn trong hộp thoại đang mở: khung cần khoanh, loại ("control" | "tab": mở tab trước | "parent":
    chọn mục khác trước) và thao tác đã làm xong chưa. `by_focus`: điều khiển (ô nhập, ô chọn, nút) chỉ biết
    đã làm khi học viên bấm vào, luồng giám sát tự nhớ qua `focused`."""

    rect: Rect
    kind: str
    done: bool
    focused: bool = False
    by_focus: bool = False


def _selected(node: auto.Control) -> bool:
    """Mục (tab, nút chọn, dòng danh sách) đang được chọn. Dòng danh sách của hộp thoại kiểu cũ
    (`bosa_sdm_XL9`) luôn báo IsSelected = False: đọc mục đang chọn từ danh sách cha (T2.4)."""
    pattern = node.GetPattern(auto.PatternId.SelectionItemPattern)
    if pattern is not None and pattern.IsSelected:
        return True
    if node.ControlTypeName != "ListItemControl":
        return False
    parent = node.GetParentControl()
    selection = parent.GetPattern(auto.PatternId.SelectionPattern) if parent is not None else None
    if selection is None:
        return False
    return any(item.Name == node.Name for item in selection.GetSelection())


def _toggled(node: auto.Control) -> bool:
    pattern = node.GetPattern(auto.PatternId.TogglePattern)
    return pattern is not None and pattern.ToggleState == auto.ToggleState.On


def _contains_focus(node: auto.Control) -> bool:
    """Tiêu điểm bàn phím nằm trong điều khiển (ô số của Spinner là ô con nhận tiêu điểm)."""
    focused = auto.GetFocusedControl()
    if focused is None:
        return False
    box, inner = node.BoundingRectangle, focused.BoundingRectangle
    x, y = (inner.left + inner.right) // 2, (inner.top + inner.bottom) // 2
    return box.left <= x < box.right and box.top <= y < box.bottom and inner.width() > 0


class ExcelBusyError(RuntimeError):
    """Excel từ chối lệnh nhiều lần liền (học viên đang gõ trong ô hoặc đang mở hộp thoại)."""


class WorkbookClosedError(RuntimeError):
    """File chạy thử đã bị đóng trong Excel."""


def is_busy_error(exc: BaseException) -> bool:
    if isinstance(exc, pywintypes.com_error):
        return exc.hresult in BUSY_CODES
    return isinstance(exc, AttributeError)


def call_with_retry[T](
    fn: Callable[[], T], attempts: int = BUSY_ATTEMPTS, delay: float = BUSY_DELAY_SECONDS
) -> T:
    """Gọi COM; Excel bận thì thử lại có giới hạn rồi bỏ lượt này (không vòng lặp vô hạn)."""
    for _ in range(attempts):
        try:
            return fn()
        except (pywintypes.com_error, AttributeError) as exc:
            if not is_busy_error(exc):
                raise
            time.sleep(delay)
    raise ExcelBusyError("Excel đang bận")


def is_excel_busy(excel: Com) -> bool:
    """Excel đang sửa ô hoặc mở hộp thoại: lúc đó không chen đọc định dạng, không hiện gợi ý (T2.2)."""
    try:
        excel.CommandBars._oleobj_.GetIDsOfNames("GetPressedMso")
    except pywintypes.com_error as exc:
        return exc.hresult in BUSY_CODES
    except AttributeError:
        return True
    return False


def attach_or_start_excel() -> Com:
    """Excel đang chạy của người dùng; chưa chạy thì mở Excel (hiện ra như người dùng tự mở).

    Phiên đang ẩn không phải Excel người dùng mở mà là phiên công cụ khác gọi qua COM để sót lại (chỉ còn
    file mở ẩn): file chạy thử mở trong phiên đó có thể không có cửa sổ nào, nên mở một phiên Excel mới."""
    with suppress(pywintypes.com_error):
        excel = win32com.client.GetActiveObject("Excel.Application")
        if excel.Visible:
            return excel
    excel = win32com.client.DispatchEx("Excel.Application")
    excel.Visible = True
    return excel


def _reveal_window(hwnd: int) -> None:
    """Đưa cửa sổ file chạy thử về vùng nhìn thấy, giữ nguyên cỡ cửa sổ."""
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    elif not win32gui.IsWindowVisible(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
    rect = win32gui.GetWindowRect(hwnd)
    if not win32api.MonitorFromRect(rect, win32con.MONITOR_DEFAULTTONULL):
        monitor = win32api.MonitorFromRect(rect, win32con.MONITOR_DEFAULTTONEAREST)
        left, top, _, _ = win32api.GetMonitorInfo(monitor)["Work"]
        flags = win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE
        win32gui.SetWindowPos(hwnd, 0, left, top, 0, 0, flags)
    # Windows có thể giữ focus cho app người dùng đang nhập dù Excel đã hiện.
    with suppress(win32gui.error):
        win32gui.SetForegroundWindow(hwnd)
    # Excel có thể giữ nền trống từ phiên COM ẩn dù cửa sổ đã được hiện lại.
    win32gui.RedrawWindow(
        hwnd, None, None, win32con.RDW_INVALIDATE | win32con.RDW_ALLCHILDREN | win32con.RDW_UPDATENOW
    )


class ExcelLink:
    """Một file đang mở trong Excel để chạy thử. `excel_factory` cho test đưa phiên Excel riêng vào."""

    def __init__(self, path: Path, excel_factory: Callable[[], Com] = attach_or_start_excel) -> None:
        self.path = path.resolve()
        self._factory = excel_factory
        self.excel: Com = None
        self.workbook: Com = None
        self._window: auto.Control | None = None
        self._hwnd = 0
        self._grid: auto.Control | None = None
        self._ribbon: dict[str, auto.Control] = {}  # nút Ribbon đã tìm thấy
        self._missing: dict[str, float] = {}  # nút không thấy: chưa tìm lại trước thời điểm này
        self._ribbon_bar: auto.Control | None = None
        self._tab_bar: auto.Control | None = None
        self._formula_bar: auto.Control | None = None

    # ------------------------------------------------------------ mở, kiểm còn mở
    def open(self, *, show_window: bool = False) -> None:
        """Mở workbook và hiện cửa sổ nếu đây là phiên chạy thử tương tác."""
        self.excel = self._factory()
        self.workbook = call_with_retry(self._find_open, OPEN_ATTEMPTS) or call_with_retry(
            lambda: self.excel.Workbooks.Open(str(self.path)), OPEN_ATTEMPTS
        )
        if show_window:
            self._hwnd = call_with_retry(self._show_workbook, OPEN_ATTEMPTS)
            try:
                _reveal_window(self._hwnd)
            except win32gui.error as exc:
                raise OSError("Không thể hiện cửa sổ Excel của file chạy thử.") from exc
        else:
            call_with_retry(self.workbook.Activate, OPEN_ATTEMPTS)
            self._hwnd = call_with_retry(lambda: int(self.workbook.Windows(1).Hwnd), OPEN_ATTEMPTS)

    def _show_workbook(self) -> int:
        # Activate đổi workbook đang làm việc nhưng không tự hiện phiên COM bị ẩn.
        # ScreenUpdating thuộc phiên Excel nên có thể còn tắt từ công cụ khác, kể cả với file đề mới.
        if not self.excel.ScreenUpdating:
            self.excel.ScreenUpdating = True
        if not self.excel.Visible:
            self.excel.Visible = True
        if not self.workbook.Windows.Count:
            raise OSError(
                "File chạy thử mở trong một phiên Excel chạy ngầm không có cửa sổ. Hãy tắt hết Excel (kể cả"
                " tiến trình EXCEL.EXE còn chạy ngầm trong Task Manager) rồi mở lại chế độ chạy thử."
            )
        window = self.workbook.Windows(1)
        if not window.Visible:
            window.Visible = True
        if window.WindowState == XL_MINIMIZED:
            window.WindowState = XL_NORMAL
        window.Activate()
        hwnd = int(window.Hwnd)
        active = self.excel.ActiveWindow
        if active is None or int(active.Hwnd) != hwnd:
            raise OSError("Excel chưa kích hoạt được cửa sổ file chạy thử. Hãy đóng hộp thoại rồi mở lại.")
        return hwnd

    def _find_open(self) -> Com:
        for index in range(1, self.excel.Workbooks.Count + 1):
            workbook = self.excel.Workbooks(index)
            if Path(str(workbook.FullName)).resolve() == self.path:
                return workbook
        return None

    def ensure_open(self) -> None:
        """Ném WorkbookClosedError nếu file đã bị đóng (hoặc Excel đã tắt). Excel bận thì coi như còn mở."""
        try:
            call_with_retry(lambda: self.workbook.Name)
        except ExcelBusyError:
            return
        except pywintypes.com_error as exc:
            raise WorkbookClosedError(str(self.path)) from exc

    def is_busy(self) -> bool:
        return is_excel_busy(self.excel)

    # ------------------------------------------------------------ đọc
    def snapshot(self, request: ReadRequest) -> WorkbookSnapshot:
        return call_with_retry(lambda: read_workbook_com(self.workbook, request))

    # ------------------------------------------------------------ tọa độ trên màn hình
    @property
    def hwnd(self) -> int:
        return self._hwnd or int(self.excel.Hwnd)

    def is_foreground(self, own_pid: int) -> bool:
        """Excel (kể cả popup menu) hoặc ứng dụng gia sư đang ở trước: lúc đó mới vẽ khung chỉ dẫn."""
        foreground = win32gui.GetForegroundWindow()
        if not foreground:
            return False
        pid = win32process.GetWindowThreadProcessId(foreground)[1]
        excel_pid = win32process.GetWindowThreadProcessId(self.hwnd)[1]
        return pid in (excel_pid, own_pid)

    def selection(self, sheet: str | None) -> str | None:
        """Địa chỉ vùng đang chọn ("$D:$F", "$D:$E,$H:$H"); None nếu không ở file/sheet chạy thử."""
        if self._active_sheet(sheet) is None:
            return None
        return str(self.excel.ActiveWindow.RangeSelection.Address)

    def has_formula(self, address: str, sheet: str | None) -> bool:
        """Mọi ô trong vùng đã có công thức (Range.HasFormula trả True; lẫn ô không công thức là None)."""
        book_sheet = self.workbook.Worksheets(sheet) if sheet else self.workbook.ActiveSheet
        return book_sheet.Range(address).HasFormula is True

    def active_cell(self, sheet: str | None) -> str | None:
        """Ô đang chọn ("F9") của trang tính chạy thử; None nếu đang ở file/trang khác."""
        if self._active_sheet(sheet) is None:
            return None
        return str(self.excel.ActiveCell.Address).replace("$", "")

    def list_separator(self) -> str:
        """Dấu phân cách tham số khi gõ công thức (International(xlListSeparator)): ";" trên máy dùng dấu
        thập phân "," (spike S1). Đọc lỗi thì coi là ","."""
        try:
            international = self.excel.International
            value = (
                international[4] if isinstance(international, tuple | list) else self.excel.International(5)
            )
        except pywintypes.com_error, TypeError, IndexError, AttributeError:
            return ","
        return value if value in {",", ";"} else ","

    def formula_bar_text(self) -> str | None:
        """Nội dung thanh công thức kể cả khi học viên đang gõ dở (UIA TextPattern, spike S1); None khi chưa
        tìm được thanh công thức (tìm theo AutomationId ~180 ms, giữ lại để lần sau đọc ~15–60 ms)."""
        try:
            if self._formula_bar is None or not self._formula_bar.Exists(0, 0):
                bar = find_first(self._uia_window(), automation_id="FormulaBar")
                if bar is None:
                    return None
                self._formula_bar = bar
            pattern = self._formula_bar.GetPattern(auto.PatternId.TextPattern)
            return None if pattern is None else str(pattern.DocumentRange.GetText(-1))
        except UIA_ERRORS:
            self._formula_bar = None
            return None

    def active_sheet_name(self) -> str | None:
        """Tên trang tính đang mở của file chạy thử; None nếu đang ở file khác (hoặc chưa có cửa sổ)."""
        sheet = self._active_sheet(None)
        return None if sheet is None else str(sheet.Name)

    def _active_sheet(self, name: str | None) -> Com | None:
        book = self.excel.ActiveWorkbook
        if book is None or str(book.FullName) != str(self.workbook.FullName):
            return None
        sheet = self.excel.ActiveSheet
        # Tab học viên đặt khác hoa thường với kịch bản vẫn là trang đó (Excel không phân biệt)
        return sheet if sheet is not None and (not name or same_sheet(str(sheet.Name), name)) else None

    def reveal_cells(self, address: str, sheet: str | None) -> bool:
        """Cuộn cửa sổ tới vùng hướng dẫn khi đúng trang tính, giữ nguyên ô đang chọn và nội dung file."""
        active_sheet = self._active_sheet(sheet)
        if active_sheet is None:
            return False
        window = self.excel.ActiveWindow
        target = active_sheet.Range(address)
        visible = window.VisibleRange
        row, col = int(target.Row), int(target.Column)
        first_row, first_col = int(visible.Row), int(visible.Column)
        if row < first_row or row + target.Rows.Count > first_row + visible.Rows.Count:
            window.ScrollRow = row
        if col < first_col or col + target.Columns.Count > first_col + visible.Columns.Count:
            window.ScrollColumn = col
        return True

    def _uia_grid(self) -> auto.Control | None:
        if self._grid is None:
            grid = find_first(
                self._uia_window(), automation_id="Grid", control_type=auto.ControlType.DataGridControl
            )
            if grid is None:
                return None
            self._grid = grid
        return self._grid

    def header_rect(self, names: Sequence[str]) -> Rect | None:
        """Khung bao các ô tiêu đề cột ("D", "F") hoặc dòng ("5") đang hiện; cột ẩn, cột khuất thì bỏ qua."""
        grid = self._uia_grid()
        if grid is None:
            return None
        rects = []
        try:
            for name in names:
                item = find_first(
                    grid, name=name, control_type=auto.ControlType.DataItemControl, children_only=True
                )
                if item is not None and (rect := _rect(item)) is not None:
                    rects.append(rect)
        except UIA_ERRORS:
            self._grid = None  # lưới vẽ lại (đổi sheet, cuộn): tìm lại lần sau
            return None
        if not rects:
            return None
        return (
            min(r[0] for r in rects),
            min(r[1] for r in rects),
            max(r[2] for r in rects),
            max(r[3] for r in rects),
        )

    def _ribbon_root(self) -> auto.Control:
        """Thanh Ribbon: chỉ tìm nút trong đó, không dò cả lưới ô."""
        if self._ribbon_bar is None:
            node = find_first(self._uia_window(), automation_id="TabHome")
            for _ in range(RIBBON_PARENTS):
                if node is None or node.ClassName == RIBBON_CLASS:
                    break
                node = node.GetParentControl()
            if node is None or node.ClassName != RIBBON_CLASS:
                return self._uia_window()  # Ribbon đang ẩn (trang File) hoặc thẻ Home bị gỡ
            self._ribbon_bar = node
        return self._ribbon_bar

    def _ribbon_control(self, control: str) -> auto.Control | None:
        """Nút, thẻ trên Ribbon theo mã danh mục; None khi chưa hiện (nhớ một lúc rồi mới tìm lại)."""
        found = self._ribbon.get(control)
        if found is not None:
            return found
        now = time.monotonic()
        if now < self._missing.get(control, 0.0):
            return None
        locator = ribbon_locator(control, None)
        if locator is not None and locator.automation_id:
            # Ô ngoài Ribbon (Name Box) có mã UIA riêng
            found = find_first(
                self._uia_window(), automation_id=locator.automation_id, class_name=locator.class_name
            )
        elif locator is not None and locator.kind == "tab":
            found = self._contextual_tab(locator)
        else:
            for name in screen_candidates(control):
                found = find_first(self._ribbon_root(), automation_id=name)
                if found is not None:
                    break
        if found is None:
            self._missing[control] = now + MISSING_SECONDS
        else:
            self._ribbon[control] = found
        return found

    def _contextual_tab(self, locator: RibbonLocator) -> auto.Control | None:
        """Thẻ chỉ hiện theo ngữ cảnh (Table Design) không có AutomationId: tìm theo tên thẻ."""
        for name in locator.names:
            found = find_first(self._ribbon_root(), name=name, control_type=auto.ControlType.TabItemControl)
            if found is not None:
                return found
        return None

    def _forget_ribbon(self) -> None:
        """Ribbon vẽ lại (đổi thẻ, đổi cỡ cửa sổ, mở trang File): tìm lại mọi nút."""
        self._ribbon.clear()
        self._missing.clear()
        self._ribbon_bar = None

    def _tab_open(self, tab: str | None) -> bool | None:
        """Thẻ đang mở hay không; None khi không thấy thẻ (hoặc lệnh không ghi thẻ)."""
        element = self._ribbon_control(tab) if tab else None
        if element is None:
            return None
        pattern = element.GetPattern(auto.PatternId.SelectionItemPattern)
        return None if pattern is None else bool(pattern.IsSelected)

    def _expanded(self, control: auto.Control) -> bool:
        pattern = control.GetPattern(auto.PatternId.ExpandCollapsePattern)
        return pattern is not None and pattern.ExpandCollapseState == EXPANDED

    def _menu_element(self, key: str) -> auto.Control | None:
        """Mục menu đang hiện (menu cha đang mở); chưa mở thì None."""
        item = MENU_ITEMS[key]
        if not item.parent:
            return None
        popup = ribbon_locator(item.parent, None)
        if popup is not None and popup.kind == "context_menu":
            # Menu chuột phải: cửa sổ popup riêng, không có nút mở trên Ribbon (GĐ6 bước 6.4)
            parent = context_menu(self.hwnd, popup.names)
        else:
            parent = (
                self._menu_element(item.parent)
                if item.parent in MENU_ITEMS
                else self._ribbon_control(item.parent)
            )
            if parent is not None and not self._expanded(parent):
                return None
        if parent is None:
            return None
        wanted = {menu_name(n) for n in item.names}

        def compare(control: auto.Control, _depth: int) -> bool:
            return control.ControlTypeName in MENU_ITEM_TYPES and menu_name(control.Name) in wanted

        # Menu của nút Format nằm ngay dưới nút; menu Insert/Delete và Gộp ô có thể nằm dưới nút tách cha.
        for root in (parent, parent.GetParentControl()):
            if root is None:
                continue
            found = root.Control(searchDepth=MENU_SEARCH_DEPTH, Compare=compare)
            if found.Exists(0, 0):
                return found
        return None

    def _scroll_box(self, element: auto.Control) -> Rect | None:
        """Khung danh sách (MenuControl gần nhất) chứa dòng đang bị khuất."""
        node = element.GetParentControl()
        for _ in range(MENU_SEARCH_DEPTH):
            if node is None:
                return None
            if node.ControlTypeName == "MenuControl":
                r = node.BoundingRectangle
                return (r.left, r.top, r.right, r.bottom) if r.width() > 0 and r.height() > 0 else None
            node = node.GetParentControl()
        return None

    def ui_target(self, control: str, tab: str | None) -> tuple[Rect, str] | None:
        """Tìm vùng lệnh đang hiện; có thể chỉ vào menu cha hoặc thẻ để mở đường tới lệnh."""
        try:
            locator = ribbon_locator(control, tab)
            if locator and locator.kind in {"dialog", "menu_item"}:
                if locator.kind == "dialog":
                    hwnd = dialog_hwnd(self.hwnd, locator)
                    element = auto.ControlFromHandle(hwnd) if hwnd else None
                else:
                    element = self._menu_element(control)
                if element is not None:
                    if locator.kind == "menu_item" and element.IsOffscreen:
                        # Dòng bị khuất trong danh sách đang mở: chỉ vào danh sách để học viên cuộn tới
                        box = self._scroll_box(element)
                        if box is not None:
                            return box, "scroll"
                    r = element.BoundingRectangle
                    if r.width() > 0 and r.height() > 0:
                        return (r.left, r.top, r.right, r.bottom), "control"
                if not locator.parent:
                    return None
                return self._way_to(locator.parent, tab or locator.tab)
            found = self.ribbon_rect(control, tab)
            holder = menu_parent(control, tab)
            if holder is None or (found is not None and found[1] == "control"):
                return found
            # Mục menu chưa ghi nhận tên: dẫn tới nút mở menu; menu mở rồi thì khoanh nút, chọn theo lời dẫn
            button = self._ribbon_control(holder)
            if button is not None and self._expanded(button) and (rect := _rect(button)) is not None:
                return rect, "open_menu"
            return self._way_to(holder, tab)
        except UIA_ERRORS:
            self._forget_ribbon()
            return None

    def _way_to(self, holder: str, tab: str | None) -> tuple[Rect, str] | None:
        """Chỗ bấm để mở menu `holder`; thẻ chưa mở thì là thẻ."""
        target = self.ui_target(holder, tab)
        if target is None:
            return None
        return target[0], target[1] if target[1] in {"tab", "missing"} else "parent"

    def dialog_state(self, dialog: str, tab: str | None, control: str | None) -> DialogState | None:
        """Chỗ dẫn trong hộp thoại `dialog` (mã danh mục); None khi hộp thoại không mở hoặc không tìm thấy
        điều khiển (bản Excel, ngôn ngữ giao diện khác danh mục)."""
        info = dialog_catalog().get(dialog)
        if info is None:
            return None
        try:
            root = dialog_element(self.hwnd, info)
            hit = locate(root, info, tab, control, _selected) if root is not None else None
            if hit is None:
                return None
            r = hit.node.BoundingRectangle
            if r.width() <= 0 or r.height() <= 0:
                return None
            focused = hit.kind == "control" and _contains_focus(hit.node)
            done = is_done(hit, _selected(hit.node), _toggled(hit.node), focused)
        except UIA_ERRORS:
            return None  # hộp thoại vừa đóng hoặc vừa đổi tab giữa chừng: tính lại nhịp sau
        by_focus = hit.kind == "control" and hit.node.ControlTypeName not in SELECTABLE | TOGGLE
        return DialogState((r.left, r.top, r.right, r.bottom), hit.kind, done, focused, by_focus)

    def dialog_open(self, dialog: str) -> bool:
        info = dialog_catalog().get(dialog)
        if info is None:
            return False
        if not info.embedded:
            return find_dialog(self.hwnd, info.class_name, info.uia_names) is not None
        with contextlib.suppress(*UIA_ERRORS):
            return dialog_element(self.hwnd, info) is not None
        return False

    def print_job(self) -> PrintJob | None:
        """Số bản, khoảng trang đang nhập trên trang in; None khi trang in không mở hoặc không đọc được."""
        info = dialog_catalog()["Print"]
        try:
            root = dialog_element(self.hwnd, info)
            if root is None:
                return None
            texts = []
            for name in ("copies", "from_page", "to_page"):
                spinner = find_control(root, info, info.control(name))
                box = next(c for c in walk(spinner or root, prune=True) if c.ControlTypeName == "EditControl")
                texts.append(box.GetPattern(auto.PatternId.ValuePattern).Value.strip())
        except (*UIA_ERRORS, StopIteration, AttributeError):
            return None
        numbers = [int(text) if text.isdecimal() else None for text in texts]
        return PrintJob(*numbers)

    def _uia_window(self) -> auto.Control:
        if self._window is None:
            self._window = auto.ControlFromHandle(self.hwnd)
        return self._window

    def cell_rect(self, address: str, sheet: str | None) -> Rect | None:
        """Vùng ô trên màn hình; None nếu không ở sheet đang mở hoặc không hiện trong cửa sổ."""
        excel = self.excel
        active_sheet = self._active_sheet(sheet)
        if active_sheet is None:
            return None
        visible = excel.Intersect(active_sheet.Range(address), excel.ActiveWindow.VisibleRange)
        if visible is None:
            return None
        if ctypes.windll.user32.GetDpiForWindow(self.hwnd) == ctypes.windll.user32.GetDpiForSystem():
            pane = excel.ActiveWindow.ActivePane
            return (
                int(pane.PointsToScreenPixelsX(visible.Left)),
                int(pane.PointsToScreenPixelsY(visible.Top)),
                int(pane.PointsToScreenPixelsX(visible.Left + visible.Width)),
                int(pane.PointsToScreenPixelsY(visible.Top + visible.Height)),
            )
        # Màn hình khác DPI hệ thống: COM lệch không theo tỉ lệ (T2.5) → UIA ô đầu và ô cuối đang hiện
        first = str(visible.Cells(1, 1).Address).replace("$", "")
        last = str(visible.Cells(visible.Rows.Count, visible.Columns.Count).Address).replace("$", "")
        r1, r2 = self._uia_cell(first), self._uia_cell(last)
        return (r1[0], r1[1], r2[2], r2[3]) if r1 and r2 else None

    def sheet_tab_rect(self, name: str) -> Rect | None:
        """Tab trang tính ở đáy cửa sổ Excel (UIA TabItem, AutomationId "SheetTab"); None nếu tab khuất. Tên
        tab có thể khác hoa thường với kịch bản: tìm theo tên thật trong workbook."""
        with contextlib.suppress(pywintypes.com_error, AttributeError):
            name = find_sheet(self.sheet_names(), name) or name
        try:
            bar = self._sheet_tabs()
            tab = (
                find_first(
                    bar, automation_id="SheetTab", name=name, control_type=auto.ControlType.TabItemControl
                )
                if bar is not None
                else None
            )
            return _rect(tab) if tab is not None else None
        except UIA_ERRORS:
            self._tab_bar = None
            return None

    def _sheet_tabs(self) -> auto.Control | None:
        """Thanh tab trang tính ở đáy cửa sổ."""
        if self._tab_bar is None:
            self._tab_bar = find_first(self._uia_window(), class_name="ExcelBookTabControl")
        return self._tab_bar

    def sheet_names(self) -> list[str]:
        """Tên các trang của file chạy thử theo thứ tự tab (kể cả trang biểu đồ)."""
        return [str(sheet.Name) for sheet in self.workbook.Sheets]

    def add_sheet_rect(self) -> Rect | None:
        """Nút + (Add Sheet / New sheet) cạnh các tab trang tính; None nếu không thấy.

        Thanh tab (UIA ExcelBookTabControl) có các nút cuộn trái/phải và nút +, cùng AutomationId "SheetTab";
        tên nút đổi theo ngôn ngữ Office nên lấy theo vị trí: nút + nằm sau mọi tab, là nút bên phải nhất."""
        try:
            bar = self._sheet_tabs()
            if bar is None:
                return None
            buttons = [
                child.BoundingRectangle
                for child in bar.GetChildren()
                if child.ControlTypeName == "ButtonControl" and child.AutomationId == "SheetTab"
            ]
        except UIA_ERRORS:
            self._tab_bar = None
            return None
        shown = [r for r in buttons if r.width() > 0 and r.height() > 0]
        if not shown:
            return None
        r = max(shown, key=lambda rect: rect.left)
        return r.left, r.top, r.right, r.bottom

    def _uia_cell(self, address: str) -> Rect | None:
        grid = self._uia_grid()
        if grid is None:
            return None
        item = find_first(grid, name=address, control_type=auto.ControlType.DataItemControl)
        return _rect(item) if item is not None else None

    def ribbon_rect(self, control: str, tab: str | None) -> tuple[Rect, str] | None:
        """(vùng, loại). "control": nút đang hiện. "tab": nút ở thẻ khác, vùng là thẻ cần mở (T2.7, QĐ 5).
        "missing": thẻ đang mở rồi mà không nhận ra nút (nhóm bị thu gọn, bản Excel khác danh mục)."""
        opened = self._tab_open(tab)
        if opened is not False:  # thẻ chưa mở thì nút chắc chắn chưa hiện, khỏi tìm
            found = self._ribbon_control(control)
            rect = _rect(found) if found is not None else None
            if rect is not None:
                return rect, "control"
            self._ribbon.pop(control, None)  # nút đã lưu thuộc lần vẽ trước của Ribbon: tìm lại lần sau
        header = self._ribbon.get(tab) if tab else None
        rect = _rect(header) if header is not None else None
        return None if rect is None else (rect, "missing" if opened else "tab")


def _rect(element: auto.Control) -> Rect | None:
    """Khung của phần tử trên màn hình; None khi phần tử không hiện."""
    r = element.BoundingRectangle
    return (r.left, r.top, r.right, r.bottom) if r.width() > 0 and r.height() > 0 else None


def pump_messages() -> None:
    """Cho sự kiện COM (SheetChange…) được giao tới luồng này."""
    pythoncom.PumpWaitingMessages()
