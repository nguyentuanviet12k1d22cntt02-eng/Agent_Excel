from pathlib import Path

import tutor_desktop


def test_package_imports() -> None:
    assert tutor_desktop.__version__


def test_desktop_can_use_excel_core_snapshot() -> None:
    # T4.1: Desktop dùng chung kiểu snapshot của excel_core (không kéo theo win32com)
    import sys

    from excel_core.snapshot import CellSnapshot

    assert CellSnapshot().is_empty
    assert "win32com" not in sys.modules or "excel_core.readers.com_reader" in sys.modules


def test_the_packaged_app_carries_the_module_pywin32_needs_for_dates() -> None:
    """pywin32 import win32timezone từ mã C khi Excel trả ô ngày tháng, PyInstaller không tự thấy: phải khai
    trong spec, và lệnh tự kiểm của bản đóng gói phải thử import."""
    from tutor_desktop.self_test import NATIVE_MODULES

    spec = Path(__file__).parents[1] / "packaging" / "gia-su-excel.spec"
    assert 'hiddenimports=["win32timezone"]' in spec.read_text(encoding="utf-8")
    assert "win32timezone" in NATIVE_MODULES
