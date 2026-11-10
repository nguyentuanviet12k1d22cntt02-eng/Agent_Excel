"""Lớp nhân vật hướng dẫn đồng bộ với bước của gia sư Excel."""

from textwrap import shorten

from PyQt6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, Qt
from PyQt6.QtGui import QHideEvent, QScreen
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget

from tutor_desktop.ui.mascot import MascotWidget

WINDOW_WIDTH = 220
WINDOW_MARGIN = 12
TRANSITION_MS = 260
INSTRUCTION_LENGTH = 155


class MascotWindow(QWidget):
    """Hiện nhân vật và ô thoại trên lớp trong suốt, cho phép bấm xuyên qua."""

    def __init__(self, parent: QWidget, character: str) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowTransparentForInput,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.progress = QLabel()
        self.progress.setTextFormat(Qt.TextFormat.PlainText)
        self.progress.setStyleSheet("font-weight: 600; color: palette(text)")
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setWordWrap(True)
        self.mascot = MascotWidget(character, size=148, parent=self)
        bubble = QWidget()
        bubble.setObjectName("mascotSpeech")
        bubble.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        bubble.setStyleSheet(
            "#mascotSpeech { background: palette(base); border: 1px solid palette(mid); "
            "border-radius: 12px; }"
            "#mascotSpeech QLabel { color: palette(text); background: transparent; }"
        )
        speech = QVBoxLayout(bubble)
        speech.setContentsMargins(12, 8, 12, 8)
        speech.setSpacing(3)
        speech.addWidget(self.progress)
        speech.addWidget(self.title)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.mascot, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(bubble)
        self.setFixedWidth(WINDOW_WIDTH)
        self.adjustSize()
        self._step: tuple[int, bool, int | None] | None = None
        self._motion_enabled = True
        self._transition = QPropertyAnimation(self, b"windowOpacity", self)
        self._transition.setDuration(TRANSITION_MS)
        self._transition.setEasingCurve(QEasingCurve.Type.OutCubic)

    def place_near(self, tutor: QWidget, targets: list[tuple[QScreen, QRect]]) -> bool:
        """Tìm chỗ cạnh vùng cần làm và tránh che các vùng Excel đã xác định."""
        tutor_rect = tutor.frameGeometry()
        screen, anchor = targets[0] if targets else (tutor.screen(), tutor_rect)
        if screen is None:
            return False
        area = screen.availableGeometry()
        width, height = self.width(), self.height()
        if width > area.width() or height > area.height():
            return False
        right, bottom = area.right() - width + 1, area.bottom() - height + 1
        blocked = [tutor_rect, *(rect.adjusted(-4, -24, 4, 4) for _, rect in targets)]
        x_middle = anchor.center().x() - width // 2
        y_middle = anchor.center().y() - height // 2 if targets else anchor.top() + WINDOW_MARGIN
        candidates = (
            (anchor.left() - width - WINDOW_MARGIN, y_middle),
            (anchor.right() + WINDOW_MARGIN, y_middle),
            (x_middle, anchor.bottom() + WINDOW_MARGIN),
            (x_middle, anchor.top() - height - WINDOW_MARGIN - 20),
            (area.left(), area.top()),
            (right, area.top()),
            (area.left(), bottom),
            (right, bottom),
        )
        for x, y in candidates:
            position = QPoint(max(area.left(), min(x, right)), max(area.top(), min(y, bottom)))
            proposed = QRect(position, self.size())
            if not any(proposed.intersects(rect) for rect in blocked):
                self.move(position)
                return True
        return False

    def set_step(
        self,
        index: int,
        total: int,
        instruction: str,
        *,
        finished: bool = False,
        guide_index: int | None = None,
    ) -> None:
        """Cập nhật tên bước và chuyển nhẹ khi quy trình sang bước khác."""
        step = (index, finished, guide_index)
        progress = "Hoàn thành bài" if finished else f"Bước {index}/{total}"
        instruction = shorten(instruction, width=INSTRUCTION_LENGTH, placeholder="…")
        if (progress, instruction) != (self.progress.text(), self.title.text()):
            self.progress.setText(progress)
            self.title.setText(instruction)
            self.adjustSize()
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

    def hideEvent(self, event: QHideEvent | None) -> None:  # noqa: N802 — tên do Qt quy định
        self._transition.stop()
        self.setWindowOpacity(1.0)
        super().hideEvent(event)
