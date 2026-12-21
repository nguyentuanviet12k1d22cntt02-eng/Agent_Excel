"""Tải file cài đặt bản mới, kiểm SHA-256 rồi chạy trình cài đặt Inno Setup ở chế độ im lặng."""

import hashlib
import logging
import subprocess
from collections.abc import Callable
from pathlib import Path

import httpx
from PyQt6.QtCore import QThread, pyqtSignal

from tutor_desktop.update.manifest import UpdateError, UpdateInfo

logger = logging.getLogger(__name__)

DOWNLOAD_TIMEOUT_SECONDS = 30  # thời gian chờ mỗi lần đọc, không phải cả lượt tải
CHUNK_BYTES = 256 * 1024

# Tham số dòng lệnh của Inno Setup: /SILENT chỉ hiện thanh tiến trình, không hỏi gì; /CLOSEAPPLICATIONS đóng
# app nếu vẫn còn chạy; installer.iss tự mở lại app sau khi cài im lặng xong.
INSTALLER_ARGS = ("/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS")


class DownloadCancelledError(UpdateError):
    """Người dùng bấm Hủy khi đang tải."""


def _installer_name(info: UpdateInfo) -> str:
    return f"GiaSuExcel-Setup-{info.version}.exe"


def download_installer(
    info: UpdateInfo,
    folder: Path,
    *,
    on_progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
    transport: httpx.BaseTransport | None = None,
) -> Path:
    """Tải file cài đặt vào `folder`; mã SHA-256 không khớp thì xóa file và báo lỗi.

    `on_progress(đã_tải, tổng)`: tổng là 0 khi máy chủ không báo kích thước.
    """
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / _installer_name(info)
    partial = target.with_suffix(".part")
    try:
        sha256 = _stream_to(info.installer_url, partial, on_progress, cancelled, transport)
    except httpx.HTTPError as exc:
        partial.unlink(missing_ok=True)
        raise UpdateError("Tải bản cập nhật bị gián đoạn, thử lại sau") from exc
    except UpdateError:
        partial.unlink(missing_ok=True)
        raise
    if sha256 != info.sha256:
        partial.unlink(missing_ok=True)
        raise UpdateError("File cập nhật tải về bị hỏng (mã SHA-256 không khớp), thử lại sau")
    partial.replace(target)
    logger.info("Đã tải bản %s vào %s", info.version, target)
    return target


def _stream_to(
    url: str,
    path: Path,
    on_progress: Callable[[int, int], None] | None,
    cancelled: Callable[[], bool] | None,
    transport: httpx.BaseTransport | None,
) -> str:
    """Ghi dữ liệu tải về vào `path`, trả về mã SHA-256 (hex) tính trong lúc tải."""
    digest = hashlib.sha256()
    with (
        httpx.Client(timeout=DOWNLOAD_TIMEOUT_SECONDS, follow_redirects=True, transport=transport) as client,
        client.stream("GET", url) as response,
    ):
        if response.status_code != httpx.codes.OK:
            raise UpdateError(f"Máy chủ cập nhật báo lỗi {response.status_code}")
        total = int(response.headers.get("Content-Length", 0))
        done = 0
        with path.open("wb") as file:
            for chunk in response.iter_bytes(CHUNK_BYTES):
                if cancelled is not None and cancelled():
                    raise DownloadCancelledError("Đã hủy tải bản cập nhật")
                file.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if on_progress is not None:
                    on_progress(done, total)
    return digest.hexdigest()


def launch_installer(path: Path) -> None:
    """Chạy trình cài đặt tách khỏi app (app thoát ngay sau đó để trình cài đặt ghi đè được file)."""
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen([str(path), *INSTALLER_ARGS], creationflags=flags, close_fds=True)
    except OSError as exc:
        raise UpdateError(f"Không chạy được trình cài đặt: {exc.strerror or exc}") from exc
    logger.info("Đã chạy trình cài đặt %s", path)


class DownloadThread(QThread):
    """Tải file cài đặt ở luồng riêng để cửa sổ tiến trình không bị treo."""

    progress = pyqtSignal(int, int)  # đã tải, tổng (byte)
    succeeded = pyqtSignal(str)  # đường dẫn file cài đặt
    failed = pyqtSignal(str)  # thông báo lỗi tiếng Việt

    def __init__(self, info: UpdateInfo, folder: Path) -> None:
        super().__init__()
        self.info, self.folder = info, folder

    def run(self) -> None:
        try:
            path = download_installer(
                self.info,
                self.folder,
                on_progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except UpdateError as exc:
            self.failed.emit(str(exc))
            return
        self.succeeded.emit(str(path))
