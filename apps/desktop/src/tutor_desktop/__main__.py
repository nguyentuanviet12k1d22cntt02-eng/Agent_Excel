r"""Điểm khởi động Desktop gia sư.

    .venv\Scripts\python -m tutor_desktop                    thư viện bài, không cần đăng nhập
    .venv\Scripts\python -m tutor_desktop --version <id>     chạy thử thẳng một bản kịch bản (id trên Web)
    .venv\Scripts\python -m tutor_desktop --record <id>      soạn bước bằng cách làm mẫu (id bài tập)
    GiaSuExcel.exe giasuexcel://record/<id>               như trên, khi bấm nút trên Web (app đã cài)
    .venv\Scripts\python -m tutor_desktop --self-test        kiểm dữ liệu đi kèm (dùng cho bản đóng gói)

Bản đóng gói tự kiểm tra bản mới khi khởi động (tutor_desktop.update, xem apps/desktop/packaging/README.md).

Mở app là thấy thư viện bài (tutor_desktop.lesson_library): các bài giảng viên đã đưa lên GitHub, không cần
đăng nhập. Chọn bài thì app tải file đề và kịch bản, mở file bài làm trong Excel và hiện cửa sổ gia sư; đóng
cửa sổ gia sư thì quay lại thư viện.

Học viên lớp thực nghiệm đăng nhập (T7.4): chọn bài trong danh sách bài được giao, app tải file đề và kịch
bản đang phát hành, mở file bài làm trong Excel và hiện cửa sổ gia sư. Nhóm đối chứng chỉ mở file, không có
gia sư. Gửi tiến độ: T7.9.

Giảng viên: chọn bản kịch bản (kể cả nháp), app tải một bản sao file đề gốc, mở trong Excel đang chạy và hiện
cửa sổ gia sư bên cạnh.
"""

import argparse
import logging
import logging.handlers
import os
import shutil
import sys
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from types import TracebackType
from typing import Any

from PyQt6.QtCore import QSettings, QStandardPaths
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox

from excel_core.address import CellRange, parse_range
from excel_core.readers import full_request, read_workbook
from excel_core.script.self_check import procedure_sheets
from excel_core.snapshot import PropertyGroup, RangeRequest, ReadRequest, WorkbookSnapshot
from tutor_desktop import __version__
from tutor_desktop.agent.preview_session import PreviewSession
from tutor_desktop.api_client.client import ApiClient, ApiError
from tutor_desktop.app_link import AppLinkError, parse_app_link
from tutor_desktop.learner import LearnerExercise, prepare_exercise
from tutor_desktop.lesson_library import LessonLibrary, LibraryError, library_source, prepare_lesson
from tutor_desktop.monitor.action_recorder import RecorderThread
from tutor_desktop.monitor.watcher import ExcelWatcher
from tutor_desktop.self_test import run_self_test
from tutor_desktop.storage.learner_workspace import LearnerWorkspace, WorkspaceError
from tutor_desktop.ui.assignments_dialog import AssignmentsDialog
from tutor_desktop.ui.dialogs import STAFF_ROLES, LoginDialog, PickerDialog
from tutor_desktop.ui.library_dialog import LibraryDialog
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
STUDENT_ROLE = "student"
LOG_MAX_BYTES = 1024 * 1024
LOG_BACKUPS = 3

logger = logging.getLogger(__name__)


def _data_folder(name: str) -> Path:
    """Thư mục con trong dữ liệu riêng của app (%LOCALAPPDATA%\\Gia sư Excel\\<name>)."""
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    return Path(base) / name


def _documents_folder() -> Path:
    """Bài làm của học viên: Documents\\Gia sư Excel, chỗ học viên tự mở lại được."""
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    return Path(base) / APP_NAME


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


def _login(settings: QSettings, roles: tuple[str, ...] | None = None) -> ApiClient | None:
    login = LoginDialog(settings, roles)
    if login.exec() != QDialog.DialogCode.Accepted:
        return None
    return login.client


def _run_tutor(
    app: QApplication,
    session: PreviewSession,
    bundle: Mapping[str, Any],
    path: Path,
    settings: QSettings,
    *,
    on_finish: Callable[[Mapping[str, Any]], None] | None = None,
    learner: bool = False,
) -> int:
    """Mở `path` trong Excel và cửa sổ gia sư bên cạnh; chạy tới khi đóng cửa sổ."""
    watcher = ExcelWatcher(path, show_excel=True)
    watcher.set_request(session.read_request())
    window = PreviewWindow(
        session, bundle, watcher, OverlayManager(app), settings=settings, on_finish=on_finish, learner=learner
    )
    window.show()
    watcher.start()
    return app.exec()


def run_preview(app: QApplication, client: ApiClient, settings: QSettings, version_id: str | None) -> int:
    """Giảng viên chạy thử một bản kịch bản trên bản sao file đề gốc."""
    if version_id is None:
        picker = PickerDialog(client)
        if picker.exec() != QDialog.DialogCode.Accepted:
            return 0
        if picker.record_exercise_id is not None:
            return run_record(app, client, picker.record_exercise_id)
        if picker.version is None:
            return 0
        version_id = str(picker.version["id"])
    try:
        bundle = client.preview_bundle(version_id)
        path = _preview_copy(client, bundle)
    except ApiError as exc:
        QMessageBox.critical(None, APP_NAME, f"Không tải được kịch bản: {exc}")
        return 1
    session = PreviewSession(bundle["content"], bundle["references"], layout_starter(path, bundle["content"]))
    chosen = version_id
    return _run_tutor(
        app,
        session,
        bundle,
        path,
        settings,
        on_finish=lambda payload: client.record_preview_run(chosen, payload),
    )


def _choose_exercise(client: ApiClient, workspace: LearnerWorkspace) -> LearnerExercise | None:
    """Danh sách bài được giao cho tới khi học viên chọn được một bài mở được (hoặc thoát)."""
    name = str((client.user or {}).get("full_name", ""))
    while True:
        dialog = AssignmentsDialog(client.assignments, workspace.in_progress, name)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.chosen is None:
            return None
        try:
            return prepare_exercise(client, workspace, dialog.chosen, fresh=dialog.fresh)
        except (ApiError, WorkspaceError, OSError) as exc:
            QMessageBox.warning(None, APP_NAME, f"Chưa mở được bài: {exc}")


def _learner_workspace() -> LearnerWorkspace:
    return LearnerWorkspace(_documents_folder(), _data_folder("hoc-vien"))


def run_learner(app: QApplication, client: ApiClient, settings: QSettings) -> int:
    """Học viên đăng nhập làm bài được giao (T7.4)."""
    exercise = _choose_exercise(client, _learner_workspace())
    if exercise is None:
        return 0
    return _open_exercise(app, exercise, settings)


def _open_exercise(app: QApplication, exercise: LearnerExercise, settings: QSettings) -> int:
    """Mở bài đã chuẩn bị: có gia sư thì chạy tới khi đóng cửa sổ gia sư, nhóm đối chứng chỉ mở file."""
    notes = []
    if exercise.set_aside is not None:
        notes.append(f"Bài làm trước đó được cất ở {exercise.set_aside}.")
    if exercise.offline:
        notes.append("Không kết nối được máy chủ, đang dùng bài đã lưu trên máy.")
    if notes:
        QMessageBox.information(None, APP_NAME, "\n".join(notes))
    if not exercise.tutored:
        # Nhóm đối chứng (FR-D15): làm bài trên Excel, không có gia sư
        os.startfile(exercise.work_file)  # chỉ có trên Windows: mở bằng app mặc định (Excel)
        QMessageBox.information(
            None,
            APP_NAME,
            f"Bài {exercise.title} đã mở trong Excel. Đợt này bạn tự làm bài, không có gia sư hướng dẫn.\n"
            f"File bài làm: {exercise.work_file}",
        )
        return 0
    script = exercise.script
    starter = layout_starter(exercise.original_file, script["content"])
    session = PreviewSession(script["content"], script["references"], starter)
    return _run_tutor(app, session, exercise.bundle(), exercise.work_file, settings, learner=True)


def run_signed_in(app: QApplication, settings: QSettings) -> int | None:
    """Đăng nhập từ thư viện bài: học viên làm bài được giao, giảng viên chạy thử. Hủy thì None."""
    client = _login(settings)
    if client is None:
        return None
    if (client.user or {}).get("role") == STUDENT_ROLE:
        return run_learner(app, client, settings)
    return run_preview(app, client, settings, None)


def run_library(app: QApplication, settings: QSettings) -> int:
    """Thư viện bài không cần đăng nhập; làm xong một bài (đóng cửa sổ gia sư) thì quay lại thư viện."""
    library = LessonLibrary(library_source(), _data_folder("thu-vien"))
    workspace = _learner_workspace()
    while True:
        dialog = LibraryDialog(library.catalog, workspace.in_progress)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return 0
        if dialog.login_requested:
            result = run_signed_in(app, settings)
            if result is None:
                continue
            return result
        if dialog.chosen is None:
            continue
        try:
            exercise = prepare_lesson(library, workspace, dialog.chosen, fresh=dialog.fresh)
        except (LibraryError, WorkspaceError, OSError, ValueError) as exc:
            QMessageBox.warning(None, APP_NAME, f"Chưa mở được bài: {exc}")
            continue
        _open_exercise(app, exercise, settings)


def run_record(app: QApplication, client: ApiClient, exercise_id: str) -> int:
    """Ghi thao tác để soạn bước (T6.13): mở bản sao file đề, làm mẫu, mỗi bước lưu vào bản soạn."""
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
    sys.excepthook = _log_uncaught
    logger.info("%s %s", APP_NAME, __version__)


def _log_uncaught(kind: type[BaseException], error: BaseException, trace: TracebackType | None) -> None:
    """Lỗi không ai bắt: ghi log rồi chạy tiếp. Mặc định PyQt tắt cả app mà không để lại dấu."""
    logger.critical("Lỗi chưa được xử lý", exc_info=(kind, error, trace))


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
    parser.add_argument(
        "link", nargs="?", help="link giasuexcel://record/<id> hoặc giasuexcel://preview/<id> (nút trên Web)"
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
    settings = QSettings("TDMU", "GiaSuExcel")
    if args.link:
        try:
            link = parse_app_link(args.link)
        except AppLinkError as exc:
            QMessageBox.warning(None, APP_NAME, str(exc))
            return 1
        logger.info("Mở từ link: %s %s", link.action, link.target_id)
        if link.action == "record":
            args.exercise_id = link.target_id
        else:
            args.version_id = link.target_id
    if args.exercise_id:
        client = _login(settings, STAFF_ROLES)
        return run_record(app, client, args.exercise_id) if client is not None else 0
    if args.version_id:
        client = _login(settings, STAFF_ROLES)
        return run_preview(app, client, settings, args.version_id) if client is not None else 0
    return run_library(app, settings)


if __name__ == "__main__":
    sys.exit(main())
