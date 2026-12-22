"""Đăng nhập (học viên và giảng viên) và chọn bản kịch bản để chạy thử (chế độ giảng viên)."""

from collections.abc import Collection, Mapping
from typing import Any

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from tutor_desktop.api_client.client import ApiClient, ApiError
from tutor_desktop.server import LEGACY_DEFAULT_SERVER, server_url

STATUS_NAMES = {
    "draft": "nháp",
    "pending_review": "chờ duyệt",
    "approved": "đã duyệt",
    "published": "đang phát hành",
    "archived": "lưu trữ",
}
ORIGIN_NAMES = {"ai": "AI sinh", "teacher": "giảng viên viết", "ai_edited": "AI sinh, giảng viên sửa"}
STAFF_ROLES = ("admin", "teacher")
SERVER_HINT = "Để nguyên, trừ khi giảng viên đưa địa chỉ máy chủ khác"


class LoginDialog(QDialog):
    """Đăng nhập bằng tài khoản của trang quản trị (nhớ địa chỉ máy chủ và email).

    `roles`: vai trò được vào (ghi thao tác chỉ cho giảng viên); None là mọi vai trò.
    """

    def __init__(self, settings: QSettings, roles: Collection[str] | None = None) -> None:
        super().__init__()
        self.settings = settings
        self.roles = roles
        self.client: ApiClient | None = None
        self.setWindowTitle("Gia sư Excel — đăng nhập")
        self.setMinimumWidth(420)
        saved = str(settings.value("server", "") or "")
        self.server = QLineEdit(saved if saved and saved != LEGACY_DEFAULT_SERVER else server_url())
        self.email = QLineEdit(str(settings.value("email", "")))
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.error = QLabel()
        self.error.setStyleSheet("color: #b42318")
        self.error.setWordWrap(True)
        hint = QLabel(SERVER_HINT)
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #5d6a63")
        form = QFormLayout()
        form.addRow("Máy chủ", self.server)
        form.addRow("", hint)
        form.addRow("Email", self.email)
        form.addRow("Mật khẩu", self.password)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if ok is not None and cancel is not None:
            ok.setText("Đăng nhập")
            cancel.setText("Thoát")
        buttons.accepted.connect(self._login)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.error)
        layout.addWidget(buttons)
        (self.password if self.email.text() else self.email).setFocus()

    def _login(self) -> None:
        client = ApiClient(self.server.text().strip() or server_url())
        try:
            user = client.login(self.email.text().strip(), self.password.text())
        except ApiError as exc:
            self.error.setText(str(exc))
            return
        if self.roles is not None and user.get("role") not in self.roles:
            self.error.setText("Chức năng này dành cho giảng viên và quản trị viên.")
            return
        self.settings.setValue("server", client.base_url)
        self.settings.setValue("email", self.email.text().strip())
        self.client = client
        self.accept()


class PickerDialog(QDialog):
    """Chọn bài và bản kịch bản (mọi trạng thái, kể cả nháp) để chạy thử, hoặc chọn bài để ghi thao tác.

    Bấm "Ghi thao tác để soạn bước" thì `record_exercise_id` là id bài đang chọn (kể cả bài chưa có kịch bản).
    """

    def __init__(self, client: ApiClient) -> None:
        super().__init__()
        self.client = client
        self.version: Mapping[str, Any] | None = None
        self.record_exercise_id: str | None = None
        self.setWindowTitle("Chọn bài để chạy thử hoặc ghi thao tác")
        self.resize(520, 420)
        self.exercises = QComboBox()
        self.versions = QListWidget()
        self.error = QLabel()
        self.error.setStyleSheet("color: #b42318")
        self.error.setWordWrap(True)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok is not None:
            ok.setText("Chạy thử trên Excel")
        self.record_button = buttons.addButton(
            "Ghi thao tác để soạn bước", QDialogButtonBox.ButtonRole.ActionRole
        )
        if self.record_button is not None:
            self.record_button.clicked.connect(self._record)
        buttons.accepted.connect(self._choose)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Bài tập"))
        layout.addWidget(self.exercises)
        layout.addWidget(QLabel("Bản kịch bản"))
        layout.addWidget(self.versions)
        layout.addWidget(self.error)
        layout.addWidget(buttons)
        self.versions.itemDoubleClicked.connect(lambda _: self._choose())
        self.exercises.currentIndexChanged.connect(self._load_versions)
        try:
            for exercise in client.exercises():
                self.exercises.addItem(f"{exercise['title']} ({exercise['code']})", exercise["id"])
        except ApiError as exc:
            self.error.setText(str(exc))

    def _load_versions(self) -> None:
        self.versions.clear()
        exercise_id = self.exercises.currentData()
        if not exercise_id:
            return
        try:
            versions = self.client.script_versions(exercise_id)
        except ApiError as exc:
            self.error.setText(str(exc))
            return
        if not versions:
            self.error.setText(
                "Bài này chưa có kịch bản: bấm Ghi thao tác để soạn bước, hoặc soạn trên trang quản trị."
            )
        for version in versions:
            status = STATUS_NAMES.get(version["status"], version["status"])
            origin = ORIGIN_NAMES.get(version["origin"], version["origin"])
            item = QListWidgetItem(f"Bản {version['revision']} · {status} · {origin}")
            item.setData(256, version)  # Qt.ItemDataRole.UserRole
            self.versions.addItem(item)
        if versions:
            self.versions.setCurrentRow(0)

    def _record(self) -> None:
        exercise_id = self.exercises.currentData()
        if not exercise_id:
            self.error.setText("Chọn một bài tập.")
            return
        self.record_exercise_id = str(exercise_id)
        self.accept()

    def _choose(self) -> None:
        item = self.versions.currentItem()
        if item is None:
            self.error.setText("Chọn một bản kịch bản.")
            return
        self.version = item.data(256)
        self.accept()
