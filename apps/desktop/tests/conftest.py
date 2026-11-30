"""Dùng chung cho test Desktop: phiên Excel riêng cho test chạy trên Excel thật (EXCEL_TESTS=1).

Quit() chỉ làm Excel thoát khi mọi tham chiếu COM đã nhả. Lúc teardown pytest vẫn giữ giá trị fixture, và
`sys.last_traceback` (pytest gán cả cho test xfail) giữ biến cục bộ của test như workbook, cửa sổ: trước đây
Excel chỉ thoát khi tiến trình pytest kết thúc, còn teardown lỗi (Excel bận vì menu, hộp thoại) thì sót lại cả
cửa sổ mở bản sao file mẫu. Ở đây nhả hẳn tham chiếu của phiên, rồi hết mỗi file test thì chờ chính các tiến
trình đã mở thoát; quá hạn thì dừng đúng PID đó, không động tới Excel của người dùng.
"""

import gc
import logging
import sys
import time
import traceback
import warnings
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from typing import Any

import pytest

logger = logging.getLogger(__name__)

EXIT_SECONDS = 15  # hết file test, chờ Excel của test thoát sau Quit() chừng này rồi mới buộc dừng (~2 s)

_pending: list[tuple[int, Any]] = []  # (PID, handle tiến trình) của Excel đã Quit, chưa chắc đã thoát


def _close_all(app: Any) -> None:
    """Đóng mọi workbook không lưu rồi Quit; lỗi ở đây (Excel bận) không chặn việc dọn."""
    try:
        for index in range(app.Workbooks.Count, 0, -1):
            app.Workbooks(index).Close(SaveChanges=False)
    except Exception:
        logger.warning("Không đóng được workbook của phiên Excel thử", exc_info=True)
    try:
        app.Quit()
    except Exception:
        logger.warning("Quit() phiên Excel thử bị lỗi", exc_info=True)


@contextmanager
def _isolated_excel() -> Iterator[Any]:
    """Mở Excel riêng (DispatchEx, ẩn); ra khỏi khối thì đóng file, Quit và nhả tham chiếu COM của phiên."""
    import pythoncom  # noqa: PLC0415
    import win32api  # noqa: PLC0415
    import win32com.client  # noqa: PLC0415
    import win32con  # noqa: PLC0415
    import win32process  # noqa: PLC0415

    pythoncom.CoInitialize()
    try:
        app = win32com.client.DispatchEx("Excel.Application")
        pid = win32process.GetWindowThreadProcessId(int(app.Hwnd))[1]
        _pending.append(
            (pid, win32api.OpenProcess(win32con.SYNCHRONIZE | win32con.PROCESS_TERMINATE, False, pid))
        )
        app.Visible = False
        app.DisplayAlerts = False
        try:
            yield app
        finally:
            _close_all(app)
            # Bỏ con trỏ COM khỏi đối tượng pytest còn giữ (DispatchEx trả lớp gen_py hoặc CDispatch)
            vars(app)["_oleobj_"] = None
            del app
            last = getattr(sys, "last_traceback", None)
            if last is not None:
                traceback.clear_frames(last)
            gc.collect()
    finally:
        pythoncom.CoUninitialize()


@pytest.fixture(scope="session")
def isolated_excel_session() -> Callable[[], AbstractContextManager[Any]]:
    """Trả hàm mở phiên Excel riêng; fixture của từng file test dùng trong `with` để chọn phạm vi riêng."""
    return _isolated_excel


@pytest.fixture(scope="module", autouse=True)
def _excel_processes_exit() -> Iterator[None]:
    """Hết mỗi file test, mọi Excel do test mở phải đã thoát (gỡ sau fixture phiên Excel của file)."""
    yield
    if not _pending:
        return
    import win32api  # noqa: PLC0415
    import win32event  # noqa: PLC0415

    gc.collect()
    deadline = time.monotonic() + EXIT_SECONDS
    while _pending:
        pid, process = _pending.pop()
        try:
            left = max(0, int((deadline - time.monotonic()) * 1000))
            if win32event.WaitForSingleObject(process, left) == win32event.WAIT_TIMEOUT:
                warnings.warn(
                    f"Excel thử (PID {pid}) không tự thoát sau Quit(): buộc dừng",
                    RuntimeWarning,
                    stacklevel=1,
                )
                win32api.TerminateProcess(process, 1)
                win32event.WaitForSingleObject(process, EXIT_SECONDS * 1000)
        finally:
            win32api.CloseHandle(process)
