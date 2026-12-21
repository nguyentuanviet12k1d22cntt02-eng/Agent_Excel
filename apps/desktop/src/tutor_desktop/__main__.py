r"""Điểm khởi động Desktop gia sư.

    .venv\Scripts\python -m tutor_desktop                    chế độ chạy thử cho giảng viên
    .venv\Scripts\python -m tutor_desktop --version <id>     chạy thử thẳng một bản kịch bản (id trên Web)
    .venv\Scripts\python -m tutor_desktop --record <id>      soạn bước bằng cách làm mẫu (id bài tập)
    .venv\Scripts\python -m tutor_desktop --self-test        kiểm dữ liệu đi kèm (dùng cho bản đóng gói)

Bản đóng gói tự kiểm tra bản mới khi khởi động (tutor_desktop.update, xem apps/desktop/packaging/README.md).

Chạy thử: đăng nhập bằng tài khoản giảng viên, chọn bản kịch bản (kể cả nháp), app tải một bản sao file đề
gốc, mở trong Excel đang chạy và hiện cửa sổ gia sư bên cạnh. Chế độ học viên (tự nhận bài, gợi ý theo tín
hiệu, gửi tiến độ) làm tiếp ở GĐ7.
"""

import argparse
import logging
import logging.handlers
import shutil
import sys
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QSettings, QStandardPaths
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox

from excel_core.address import CellRange, parse_range
from excel_core.readers import full_request, read_workbook
from excel_core.script.self_check import procedure_sheets
from excel_core.snapshot import PropertyGroup, RangeRequest, ReadRequest, WorkbookSnapshot
from tutor_desktop import __version__
from tutor_desktop.agent.preview_session import PreviewSession
from tutor_desktop.api_client.client import ApiClient, ApiError
from tutor_desktop.monitor.action_recorder import RecorderThread
from tutor_desktop.monitor.watcher import ExcelWatcher
from tutor_desktop.self_test import run_self_test
from tutor_desktop.ui.dialogs import LoginDialog, PickerDialog
from tutor_desktop.ui.overlay import OverlayManager
from tutor_desktop.ui.preview_window import PreviewWindow
from tutor_desktop.ui.record_window import RecordWindow
from tutor_desktop.ui.update_dialog import DownloadDialog, UpdateDialog
from tutor_desktop.update import (
    DownloadThread,
    UpdateError,
    fetch_update_info,
    launch_installer,
    manifest_url,
    update_check_enabled,
)

APP_NAME = "Gia sư Excel"
LOG_MAX_BYTES = 1024 * 1024
LOG_BACKUPS = 3

logger = logging.getLogger(__name__)


def _data_folder(name: str) -> Path:
    """Thư mục con trong dữ liệu riêng của app (%LOCALAPPDATA%\\Gia sư Excel\\<name>)."""
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    return Path(base) / name


def _preview_copy(client: ApiClient, bundle: dict) -> Path:
    """Bản sao mới của file đề gốc cho mỗi lần chạy thử (lần trước sửa gì cũng không ảnh hưởng lần sau)."""
    folder = _data_folder("chay-thu")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = folder / f"{bundle['exercise_code']}-ban-{bundle['revision']}-{stamp}.xlsx"
    return client.download_original_starter(str(bundle["exercise_id"]), target)


def layout_starter(path: Path, script: dict) -> WorkbookSnapshot | None:
    """File đề đọc từ A1 tới hết vùng đang dùng (giá trị + cấu trúc): dựng trạng thái mong đợi sau từng bước
    của kịch bản theo quy trình (báo bấm nhầm lệnh, quay lui khi hoàn tác). Đọc trước khi Excel mở file."""
    sheets = procedure_sheets(script)
    if not sheets:
        return None
    groups = frozenset({PropertyGroup.VALUES, PropertyGroup.STRUCTURE})
    ranges = tuple(
        RangeRequest(read.sheet, str(CellRange(1, 1, used.max_col, used.max_row)), groups)
        for read in full_request(path).ranges
        if read.sheet in sheets
        for used in (parse_range(read.range),)
    )
    return read_workbook(path, ReadRequest(ranges))


def run_preview(app: QApplication, version_id: str | None) -> int:
    settings = QSettings("TDMU", "GiaSuExcel")
    login = LoginDialog(settings)
    if login.exec() != QDialog.DialogCode.Accepted or login.client is None:
        return 0
    client = login.client
    if version_id is None:
        picker = PickerDialog(client)
        if picker.exec() != QDialog.DialogCode.Accepted or picker.version is None:
            return 0
        version_id = str(picker.version["id"])
    try:
        bundle = client.preview_bundle(version_id)
        path = _preview_copy(client, bundle)
    except ApiError as exc:
        QMessageBox.critical(None, APP_NAME, f"Không tải được kịch bản: {exc}")
        return 1
    session = PreviewSession(bundle["content"], bundle["references"], layout_starter(path, bundle["content"]))
    watcher = ExcelWatcher(path, show_excel=True)
    watcher.set_request(session.read_request())
    window = PreviewWindow(
        session,
        bundle,
        watcher,
        OverlayManager(app),
        settings=settings,
        on_finish=lambda payload: client.record_preview_run(version_id, payload),
    )
    window.show()
    watcher.start()
    return app.exec()


def run_record(app: QApplication, exercise_id: str) -> int:
    """Ghi thao tác để soạn bước (T6.13): mở bản sao file đề, làm mẫu, mỗi bước lưu vào bản soạn."""
    settings = QSettings("TDMU", "GiaSuExcel")
    login = LoginDialog(settings)
    if login.exec() != QDialog.DialogCode.Accepted or login.client is None:
        return 0
    client = login.client
    folder = _data_folder("ghi-thao-tac") / datetime.now().strftime("%Y%m%d-%H%M%S")
    try:
        exercise = client.exercise(exercise_id)
        starter = client.download_original_starter(exercise_id, folder / f"{exercise['code']}-de.xlsx")
    except ApiError as exc:
        QMessageBox.critical(None, APP_NAME, f"Không tải được bài tập: {exc}")
        return 1
    # Excel mở bản làm việc; bản đề giữ nguyên làm trạng thái trước bước 1
    working = folder / f"{exercise['code']}-dang-ghi.xlsx"
    shutil.copyfile(starter, working)
    recorder = RecorderThread(working)
    window = RecordWindow(client, exercise, starter, recorder, folder)
    window.show()
    recorder.start()
    return app.exec()


def offer_update() -> bool:
    """Kiểm tra bản mới khi khởi động (T7.10). Trả về True khi app phải thoát: đã chạy trình cài đặt bản mới,
    hoặc bản đang dùng thấp hơn bản tối thiểu mà người dùng không cập nhật."""
    if not update_check_enabled():
        return False
    try:
        info = fetch_update_info(manifest_url())
    except UpdateError as exc:
        # Mất mạng hay máy chủ lỗi thì vẫn cho dùng bản đang có.
        logger.warning("Bỏ qua kiểm tra cập nhật: %s", exc)
        return False
    if not info.is_newer_than(__version__):
        return False
    required = info.is_required_for(__version__)
    if UpdateDialog(info, __version__, required=required).exec() != QDialog.DialogCode.Accepted:
        return required
    download = DownloadDialog(DownloadThread(info, _data_folder("cap-nhat")))
    download.exec()
    if download.installer_path is None:
        if download.error:
            QMessageBox.warning(None, APP_NAME, download.error)
        return required
    try:
        launch_installer(Path(download.installer_path))
    except UpdateError as exc:
        QMessageBox.critical(None, APP_NAME, str(exc))
        return required
    return True


def _setup_logging() -> None:
    """Bản đóng gói không có console: ghi log ra file để còn tra lỗi trên máy học viên."""
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if getattr(sys, "frozen", False):
        folder = _data_folder("logs")
        folder.mkdir(parents=True, exist_ok=True)
        handlers = [
            logging.handlers.RotatingFileHandler(
                folder / "desktop.log", maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUPS, encoding="utf-8"
            )
        ]
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", handlers=handlers
    )
    logger.info("%s %s", APP_NAME, __version__)


def main(argv: list[str] | None = None) -> int:
    # Console Windows mặc định dùng cp1252, in tiếng Việt sẽ lỗi (quy-tac-code.md mục 2.2)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="python -m tutor_desktop", description="Gia sư Excel trên Windows.")
    parser.add_argument("--version", dest="version_id", help="id bản kịch bản cần chạy thử (xem trên Web)")
    parser.add_argument(
        "--record", dest="exercise_id", help="id bài tập cần soạn bằng cách làm mẫu trên Excel (xem trên Web)"
    )
    parser.add_argument(
        "--self-test", action="store_true", help="kiểm bản đóng gói có đủ dữ liệu đi kèm (mã thoát 0 là đạt)"
    )
    args = parser.parse_args(argv)
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    _setup_logging()
    if args.self_test:
        return run_self_test()
    if offer_update():
        return 0
    if args.exercise_id:
        return run_record(app, args.exercise_id)
    return run_preview(app, args.version_id)


if __name__ == "__main__":
    sys.exit(main())
