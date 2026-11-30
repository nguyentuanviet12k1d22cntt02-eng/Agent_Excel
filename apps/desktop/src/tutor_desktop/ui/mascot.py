"""Nhân vật gia sư từ ảnh page-mascot, hiển thị bằng Qt trong cửa sổ Desktop."""

from importlib import resources
from math import atan2, hypot, pi

from PyQt6.QtCore import QRectF, Qt, QTimer
from PyQt6.QtGui import QCursor, QHideEvent, QMouseEvent, QPainter, QPaintEvent, QPixmap, QShowEvent
from PyQt6.QtWidgets import QWidget

CHARACTERS = ("beard", "glasses")
REACTIONS = (
    "blink",
    "heart",
    "sparkle",
    "surprised",
    "wink",
    "bashful",
    "sleepy",
    "dizzy",
    "delighted",
)
POINTER_INTERVAL_MS = 80
REACTION_DURATION_MS = 560
DIRECTION_CELLS = (5, 8, 7, 6, 3, 0, 1, 2)
CENTER_CELL = 4


def _direction_for_offset(dx: int, dy: int, dead_zone: float) -> int:
    if hypot(dx, dy) < dead_zone:
        return CENTER_CELL
    sector = round(atan2(dy, dx) / (pi / 4)) % len(DIRECTION_CELLS)
    return DIRECTION_CELLS[sector]


class MascotWidget(QWidget):
    """Hiện một nhân vật, hướng nhìn theo con trỏ và biểu cảm trong thời gian ngắn."""

    def __init__(self, character: str = "beard", size: int = 96, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Nhân vật gia sư")
        self.setToolTip("Bấm để nhân vật phản ứng")
        self._motion_enabled = True
        self._direction = CENTER_CELL
        self._reaction: str | None = None
        self._sheets: dict[str, QPixmap] = {}
        self._pointer_timer = QTimer(self)
        self._pointer_timer.setInterval(POINTER_INTERVAL_MS)
        self._pointer_timer.timeout.connect(self._follow_pointer)
        self._reaction_timer = QTimer(self)
        self._reaction_timer.setSingleShot(True)
        self._reaction_timer.timeout.connect(self._clear_reaction)
        self.set_character(character)

    def set_character(self, character: str) -> None:
        """Đổi giữa hai nhân vật đã được đưa vào gói Desktop."""
        if character not in CHARACTERS:
            raise ValueError(f"Không có nhân vật {character!r}")
        base = resources.files("tutor_desktop.ui").joinpath("resources")
        sheets: dict[str, QPixmap] = {}
        for kind in ("directions", "reactions"):
            pixmap = QPixmap()
            if not pixmap.loadFromData(base.joinpath(f"{character}-{kind}.webp").read_bytes()):
                raise ValueError(f"Không đọc được ảnh {character}-{kind}.webp")
            if pixmap.width() != pixmap.height() or pixmap.width() % 3:
                raise ValueError(f"Ảnh {character}-{kind}.webp không có lưới vuông 3×3")
            sheets[kind] = pixmap
        self._sheets = sheets
        self.character = character
        self._reaction_timer.stop()
        self._reaction = None
        self._direction = CENTER_CELL
        self.update()

    def set_motion_enabled(self, enabled: bool) -> None:
        """Giữ hình đứng yên khi người dùng tắt chuyển động."""
        self._motion_enabled = enabled
        if enabled and self.isVisible():
            self._pointer_timer.start()
        else:
            self._pointer_timer.stop()
            self._reaction_timer.stop()
            self._direction = CENTER_CELL
            self._reaction = None
            self.update()

    def react(self, reaction: str, duration_ms: int = REACTION_DURATION_MS) -> None:
        """Hiện một biểu cảm rồi trở lại hướng nhìn theo con trỏ."""
        if reaction not in REACTIONS:
            raise ValueError(f"Không có biểu cảm {reaction!r}")
        if not self._motion_enabled:
            return
        self._reaction = reaction
        self._reaction_timer.start(max(1, duration_ms))
        self.update()

    def _clear_reaction(self) -> None:
        self._reaction = None
        self.update()

    def _follow_pointer(self) -> None:
        center = self.mapToGlobal(self.rect().center())
        pointer = QCursor.pos()
        direction = _direction_for_offset(
            pointer.x() - center.x(), pointer.y() - center.y(), self.width() / 2
        )
        if direction != self._direction:
            self._direction = direction
            if self._reaction is None:
                self.update()

    def paintEvent(self, _event: QPaintEvent | None) -> None:  # noqa: N802 — tên do Qt quy định
        kind = "reactions" if self._reaction else "directions"
        sheet = self._sheets[kind]
        index = REACTIONS.index(self._reaction) if self._reaction else self._direction
        cell = sheet.width() // 3
        source = QRectF((index % 3) * cell, (index // 3) * cell, cell, cell)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(QRectF(self.rect()), sheet, source)

    def mousePressEvent(self, event: QMouseEvent | None) -> None:  # noqa: N802 — tên do Qt quy định
        if event is not None and event.button() == Qt.MouseButton.LeftButton:
            self.react("blink")
        super().mousePressEvent(event)

    def showEvent(self, event: QShowEvent | None) -> None:  # noqa: N802 — tên do Qt quy định
        super().showEvent(event)
        if self._motion_enabled:
            self._pointer_timer.start()

    def hideEvent(self, event: QHideEvent | None) -> None:  # noqa: N802 — tên do Qt quy định
        self._pointer_timer.stop()
        self._reaction_timer.stop()
        self._reaction = None
        super().hideEvent(event)
