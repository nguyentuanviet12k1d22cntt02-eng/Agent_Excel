"""Hộp thoại báo có bản mới và cửa sổ tiến trình tải bản cập nhật."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QProgressDialog,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from tutor_desktop.update import DownloadThread, UpdateInfo

MEGABYTE = 1024 * 1024


class UpdateDialog(QDialog):
    """Báo có bản mới, hiện ghi chú thay đổi. Bản bắt buộc thì nút còn lại là Thoát thay vì Để sau."""

    def __init__(
        self, info: UpdateInfo, current: str, *, required: bool, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Gia sư Excel — có bản cập nhật")
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)
        message = f"Đã có phiên bản <b>{info.version}</b> (bạn đang dùng {current})."
        if required:
            message += "<br>Bản đang dùng không còn hỗ trợ, cần cập nhật để tiếp tục."
        layout.addWidget(QLabel(message))
        if info.notes:
            notes = QTextBrowser()
            notes.setMarkdown(info.notes)
            notes.setOpenExternalLinks(True)
            layout.addWidget(notes)
        buttons = QDialogButtonBox()
        self.update_button = buttons.addButton("Cập nhật ngay", QDialogButtonBox.ButtonRole.AcceptRole)
        self.later_button = buttons.addButton(
            "Thoát" if required else "Để sau", QDialogButtonBox.ButtonRole.RejectRole
        )
        self.update_button.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class DownloadDialog(QProgressDialog):
    """Hiện tiến trình của `DownloadThread`; xong thì `installer_path` là file cài đặt, lỗi thì `error`."""

    def __init__(self, thread: DownloadThread, parent: QWidget | None = None) -> None:
        super().__init__("Đang tải bản cập nhật…", "Hủy", 0, 0, parent)
        self.setWindowTitle("Gia sư Excel — cập nhật")
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setMinimumDuration(0)
        self.setAutoClose(False)
        self.setAutoReset(False)
        self.installer_path: str | None = None
        self.error: str | None = None
        self.thread_ = thread
        thread.progress.connect(self._on_progress)
        thread.succeeded.connect(self._on_succeeded)
        thread.failed.connect(self._on_failed)
        self.canceled.connect(thread.requestInterruption)

    def exec(self) -> int:
        self.thread_.start()
        result = super().exec()
        # Bấm Hủy thì luồng dừng ở lần đọc tiếp theo; chờ để không xóa luồng khi nó còn chạy.
        self.thread_.wait()
        return result

    def _on_progress(self, done: int, total: int) -> None:
        if total > 0:
            self.setMaximum(total)
            self.setValue(min(done, total))
            self.setLabelText(f"Đang tải bản cập nhật… {done / MEGABYTE:.1f} / {total / MEGABYTE:.1f} MB")
        else:
            self.setLabelText(f"Đang tải bản cập nhật… {done / MEGABYTE:.1f} MB")

    def _on_succeeded(self, path: str) -> None:
        self.installer_path = path
        self.accept()

    def _on_failed(self, message: str) -> None:
        self.error = message
        self.reject()
