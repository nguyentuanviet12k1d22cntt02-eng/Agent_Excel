"""Màn hình "Bài của tôi" cho học viên (T7.4): danh sách bài được giao, bắt đầu hoặc làm tiếp một bài."""

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from tutor_desktop.api_client.client import ApiError

GUIDE = (
    "Chọn một bài rồi bấm <b>Bắt đầu làm bài</b>. Excel sẽ mở file đề, cửa sổ gia sư hiện bên phải màn hình "
    "và hướng dẫn bạn từng bước."
)
EMPTY = "Bạn chưa được giao bài nào. Khi giảng viên giao bài, bấm Tải lại danh sách."
ROLE = Qt.ItemDataRole.UserRole

type Assignment = Mapping[str, Any]


def due_text(due_at: str | None, now: datetime | None = None) -> str:
    """`"2026-12-25T17:00:00+07:00"` thành `"Hạn nộp 25/12/2026 17:00"` theo giờ máy học viên; quá hạn thì
    nói rõ."""
    if not due_at:
        return ""
    try:
        due = datetime.fromisoformat(due_at)
    except ValueError:
        return ""
    if due.tzinfo is None:
        due = due.replace(tzinfo=UTC)
    text = f"Hạn nộp {due.astimezone().strftime('%d/%m/%Y %H:%M')}"
    if due < (now or datetime.now(UTC)):
        text += " (đã quá hạn)"
    return text


def item_text(assignment: Assignment, in_progress: bool) -> str:
    details = [f"Mã bài {assignment['exercise_code']}"]
    if due := due_text(assignment.get("due_at")):
        details.append(due)
    if in_progress:
        details.append("đang làm dở")
    return f"{assignment['title']}\n{' · '.join(details)}"


class AssignmentsDialog(QDialog):
    """Chọn bài. Đóng bằng Bắt đầu thì `chosen` là bài đã chọn, `fresh` cho biết có làm lại từ đầu không."""

    def __init__(
        self, load: Callable[[], list[Assignment]], in_progress: Callable[[str], bool], learner_name: str
    ) -> None:
        super().__init__()
        self._load, self._in_progress = load, in_progress
        self.chosen: Assignment | None = None
        self.fresh = False
        self.setWindowTitle("Gia sư Excel — bài của tôi")
        self.resize(560, 480)
        greeting = QLabel(f"Xin chào {learner_name}" if learner_name else "Xin chào")
        greeting.setStyleSheet("font-size: 14pt; font-weight: 600")
        guide = QLabel(GUIDE)
        guide.setWordWrap(True)
        self.items = QListWidget()
        font = QFont(self.items.font())
        font.setPointSize(font.pointSize() + 1)
        self.items.setFont(font)
        self.items.setSpacing(4)
        self.items.itemDoubleClicked.connect(lambda _: self._start(fresh=False))
        self.items.currentItemChanged.connect(lambda *_: self._sync_buttons())
        self.message = QLabel()
        self.message.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(greeting)
        layout.addWidget(guide)
        layout.addWidget(self.items, 1)
        layout.addWidget(self.message)
        layout.addLayout(self._build_buttons())
        self.reload()

    def _build_buttons(self) -> QHBoxLayout:
        self.start_button = QPushButton("Bắt đầu làm bài")
        self.start_button.setDefault(True)
        self.start_button.setMinimumHeight(36)
        self.start_button.setStyleSheet("font-weight: 600; padding: 4px 16px")
        self.start_button.clicked.connect(lambda: self._start(fresh=False))
        self.restart_button = QPushButton("Làm lại từ đầu")
        self.restart_button.clicked.connect(self._confirm_restart)
        reload_button = QPushButton("Tải lại danh sách")
        reload_button.clicked.connect(self.reload)
        quit_button = QPushButton("Thoát")
        quit_button.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addWidget(reload_button)
        buttons.addStretch(1)
        buttons.addWidget(quit_button)
        buttons.addWidget(self.restart_button)
        buttons.addWidget(self.start_button)
        return buttons

    def reload(self) -> None:
        self.items.clear()
        try:
            assignments = self._load()
        except ApiError as exc:
            self._show_message(f"Không tải được danh sách bài: {exc}", error=True)
            assignments = []
        else:
            self._show_message("" if assignments else EMPTY)
        for assignment in assignments:
            item = QListWidgetItem(item_text(assignment, self._in_progress(str(assignment["exercise_code"]))))
            item.setData(ROLE, assignment)
            self.items.addItem(item)
        if assignments:
            self.items.setCurrentRow(0)
        self._sync_buttons()

    def _show_message(self, text: str, *, error: bool = False) -> None:
        self.message.setStyleSheet("color: #b42318" if error else "color: #5d6a63")
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def _current(self) -> Assignment | None:
        item = self.items.currentItem()
        return item.data(ROLE) if item is not None else None

    def _sync_buttons(self) -> None:
        current = self._current()
        started = current is not None and self._in_progress(str(current["exercise_code"]))
        self.start_button.setEnabled(current is not None)
        self.start_button.setText("Làm tiếp" if started else "Bắt đầu làm bài")
        self.restart_button.setVisible(started)

    def _confirm_restart(self) -> None:
        answer = QMessageBox.question(
            self,
            "Làm lại từ đầu",
            "Mở lại file đề mới để làm từ đầu? Bài đang làm được cất sang file khác, không bị xóa.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._start(fresh=True)

    def _start(self, *, fresh: bool) -> None:
        current = self._current()
        if current is None:
            return
        self.chosen, self.fresh = current, fresh
        self.accept()
