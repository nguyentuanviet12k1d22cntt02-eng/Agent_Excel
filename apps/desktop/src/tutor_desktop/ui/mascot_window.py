"""Cửa sổ nổi cho Cô Kính, đồng bộ với bước của gia sư Excel."""

from PyQt6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt, pyqtSignal
from PyQt6.QtGui import QCloseEvent, QHideEvent
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget

from tutor_desktop.ui.mascot import MascotWidget

WINDOW_WIDTH = 220
WINDOW_MARGIN = 12
TRANSITION_MS = 260


class MascotWindow(QWidget):
    """Hiện Cô Kính trong cửa sổ có thể kéo bằng thanh tiêu đề."""

    dismissed = pyqtSignal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setWindowTitle("Cô Kính — Gia sư Excel")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.progress = QLabel()
        self.progress.setTextFormat(Qt.TextFormat.PlainText)
        self.progress.setStyleSheet("font-weight: 600; color: #1f5fa8")
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setWordWrap(True)
        self.mascot = MascotWidget("glasses", size=160, parent=self)
        layout = QVBoxLayout(self)
        layout.addWidget(self.progress)
        layout.addWidget(self.mascot, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.title)
        self.setFixedWidth(WINDOW_WIDTH)
        self.adjustSize()
        self._step: tuple[int, bool] | None = None
        self._motion_enabled = True
        self._transition = QPropertyAnimation(self, b"windowOpacity", self)
        self._transition.setDuration(TRANSITION_MS)
        self._transition.setEasingCurve(QEasingCurve.Type.OutCubic)

    def place_near(self, tutor: QWidget) -> None:
        """Đặt khung bên cạnh cửa sổ gia sư, trong vùng màn hình còn dùng được."""
        screen = tutor.screen()
        if screen is None:
            return
        area = screen.availableGeometry()
        x = tutor.x() - self.width() - WINDOW_MARGIN
        if x < area.left():
            x = tutor.geometry().right() + WINDOW_MARGIN
        x = max(area.left(), min(x, area.right() - self.width()))
        y = max(area.top(), min(tutor.y() + 40, area.bottom() - self.height()))
        self.move(QPoint(x, y))

    def set_step(self, index: int, total: int, title: str, *, finished: bool = False) -> None:
        """Cập nhật tên bước và chuyển nhẹ khi quy trình sang bước khác."""
        step = (index, finished)
        self.progress.setText("Hoàn thành bài" if finished else f"Bước {index}/{total}")
        self.title.setText(title)
        if step != self._step and self._step is not None and self.isVisible() and self._motion_enabled:
            self._transition.stop()
            self._transition.setStartValue(0.55)
            self._transition.setEndValue(1.0)
            self._transition.start()
        self._step = step

    def set_motion_enabled(self, enabled: bool) -> None:
        """Đồng bộ lựa chọn chuyển động của người dùng với cửa sổ nổi."""
        self._motion_enabled = enabled
        self.mascot.set_motion_enabled(enabled)
        if not enabled:
            self._transition.stop()
            self.setWindowOpacity(1.0)

    def closeEvent(self, event: QCloseEvent | None) -> None:  # noqa: N802 — tên do Qt quy định
        self.dismissed.emit()
        super().closeEvent(event)

    def hideEvent(self, event: QHideEvent | None) -> None:  # noqa: N802 — tên do Qt quy định
        self._transition.stop()
        self.setWindowOpacity(1.0)
        super().hideEvent(event)
