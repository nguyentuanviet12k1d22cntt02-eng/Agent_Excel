"""Tự kiểm bản đóng gói (T7.10): `GiaSuExcel.exe --self-test` mở được mọi dữ liệu đi kèm.

PyInstaller chỉ gom module được import; file dữ liệu (lược đồ, danh mục JSON, ảnh, DLL) thiếu thì chỉ lộ ra
khi học viên tới đúng chức năng đó. build.ps1 và CI chạy lệnh này ngay sau khi đóng gói.
"""

import importlib
import logging
from collections.abc import Callable
from importlib import resources

from PyQt6.QtGui import QPixmap

from excel_core.authoring.schema import find_authoring_schema_file
from excel_core.checks import code_descriptions
from excel_core.dialog_catalog import dialog_catalog
from excel_core.function_catalog import function_catalog
from excel_core.ribbon_catalog import ribbon_locator
from excel_core.script.schema import find_schema_file
from tutor_desktop.ui.mascot import CHARACTERS

logger = logging.getLogger(__name__)

# Thư viện có phần native (DLL, COM) chỉ hỏng khi đã đóng gói, không lộ ra khi chạy từ mã nguồn.
# win32timezone: pywin32 cần khi đọc ô ngày tháng từ Excel; thiếu thì app đổ ngay lần đọc đầu.
NATIVE_MODULES = ("win32com.client", "pywintypes", "win32timezone", "uiautomation")


def _mascot_images() -> None:
    base = resources.files("tutor_desktop.ui").joinpath("resources")
    for character in CHARACTERS:
        for kind in ("directions", "reactions"):
            name = f"{character}-{kind}.webp"
            # QPixmap đọc webp nhờ plugin imageformats của Qt: thiếu plugin thì trả False
            if not QPixmap().loadFromData(base.joinpath(name).read_bytes()):
                raise ValueError(f"Qt không đọc được {name}")


def _native_modules() -> None:
    for name in NATIVE_MODULES:
        importlib.import_module(name)


CHECKS: dict[str, Callable[[], object]] = {
    "lược đồ kịch bản": find_schema_file,
    "lược đồ tài liệu soạn": find_authoring_schema_file,
    "danh mục Ribbon": lambda: ribbon_locator("AutoSum", None),
    "danh mục hộp thoại": dialog_catalog,
    "danh mục hàm": function_catalog,
    "mã lỗi": code_descriptions,
    "ảnh mascot": _mascot_images,
    "thư viện native": _native_modules,
}


def run_self_test() -> int:
    """Chạy mọi mục kiểm, ghi kết quả vào log. Trả về mã thoát: 0 là đạt. Cần QApplication đã tạo."""
    failures = 0
    for name, check in CHECKS.items():
        try:
            check()
        except (OSError, ValueError, ImportError, KeyError) as exc:
            failures += 1
            logger.error("Tự kiểm: %s LỖI: %s", name, exc)
        else:
            logger.info("Tự kiểm: %s đạt", name)
    return 1 if failures else 0
