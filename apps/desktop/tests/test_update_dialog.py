"""Hộp thoại cập nhật (T7.10): nút theo loại bản cập nhật, cửa sổ tiến trình nhận kết quả từ luồng tải."""

import os
from pathlib import Path
from typing import Any

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QTextBrowser  # noqa: E402

from tutor_desktop.ui.update_dialog import DownloadDialog, UpdateDialog  # noqa: E402
from tutor_desktop.update import DownloadThread, UpdateError, UpdateInfo, installer  # noqa: E402

INFO = UpdateInfo(
    version="0.2.0",
    minimum_version="0.1.0",
    installer_url="https://github.com/nhom/repo/releases/download/v0.2.0/GiaSuExcel-Setup-0.2.0.exe",
    sha256="0" * 64,
    notes="- Thêm tự cập nhật",
)


@pytest.fixture
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # type: ignore[return-value]


def test_optional_update_offers_later_and_shows_notes(app: QApplication) -> None:
    dialog = UpdateDialog(INFO, "0.1.0", required=False)

    assert dialog.update_button.text() == "Cập nhật ngay"
    assert dialog.later_button.text() == "Để sau"
    assert "Thêm tự cập nhật" in dialog.findChild(QTextBrowser).toPlainText()


def test_required_update_offers_quit_instead_of_later(app: QApplication) -> None:
    dialog = UpdateDialog(INFO, "0.0.9", required=True)

    assert dialog.later_button.text() == "Thoát"


def test_download_dialog_keeps_installer_path_on_success(
    app: QApplication, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fake_download(info: UpdateInfo, folder: Path, **kwargs: Any) -> Path:
        kwargs["on_progress"](512, 1024)
        return folder / "GiaSuExcel-Setup-0.2.0.exe"

    monkeypatch.setattr(installer, "download_installer", fake_download)
    dialog = DownloadDialog(DownloadThread(INFO, tmp_path))

    dialog.exec()

    assert dialog.installer_path == str(tmp_path / "GiaSuExcel-Setup-0.2.0.exe")
    assert dialog.error is None


def test_download_dialog_keeps_error_message_on_failure(
    app: QApplication, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def failing_download(info: UpdateInfo, folder: Path, **kwargs: Any) -> Path:
        raise UpdateError("File cập nhật tải về bị hỏng")

    monkeypatch.setattr(installer, "download_installer", failing_download)
    dialog = DownloadDialog(DownloadThread(INFO, tmp_path))

    dialog.exec()

    assert dialog.installer_path is None
    assert dialog.error == "File cập nhật tải về bị hỏng"
