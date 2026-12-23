"""Xếp hàng các việc mở trọn file Excel để máy chủ ít bộ nhớ không bị quá tải.

Một lượt tự kiểm bài có trang định dạng phủ A1:Z1000 tốn gần 200 MB vì openpyxl giữ mọi ô trong bộ nhớ. Vài
yêu cầu cùng lúc là vượt 512 MB của máy chủ và cả tiến trình bị khởi động lại. Vì vậy mỗi lúc chỉ một việc
được mở file, và bộ nhớ được trả lại ngay khi xong.
"""

import ctypes
import functools
import gc
import sys
import threading
from collections.abc import Callable

_lock = threading.RLock()  # việc này gọi lồng việc kia trong cùng luồng
_depth = 0  # chỉ đọc/ghi khi đang giữ _lock


def _release_memory() -> None:
    """Workbook openpyxl có tham chiếu vòng nên cần gc; glibc giữ vùng đã giải phóng nên cần trim."""
    gc.collect()
    if sys.platform == "linux":
        trim = getattr(ctypes.CDLL(None), "malloc_trim", None)  # musl không có hàm này
        if trim is not None:
            trim(0)


def workbook_job[**P, R](fn: Callable[P, R]) -> Callable[P, R]:
    """Decorator cho hàm mở trọn file .xlsx: chạy lần lượt, xong thì trả bộ nhớ."""

    @functools.wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        global _depth
        with _lock:
            _depth += 1
            try:
                return fn(*args, **kwargs)
            finally:
                _depth -= 1
                if _depth == 0:
                    _release_memory()

    return wrapper
