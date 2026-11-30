"""Mascot dùng ảnh đi kèm gói Desktop và dừng chuyển động khi cửa sổ ẩn."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from tutor_desktop.ui.mascot import MascotWidget, _direction_for_offset  # noqa: E402


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # type: ignore[return-value]


@pytest.mark.parametrize(
    ("dx", "dy", "expected"),
    [(0, 0, 4), (100, 0, 5), (0, 100, 7), (-100, 0, 3), (0, -100, 1)],
)
def test_mascot_looks_toward_pointer(dx: int, dy: int, expected: int) -> None:
    assert _direction_for_offset(dx, dy, 48) == expected


def test_both_characters_render_from_packaged_sheets(app: QApplication) -> None:
    mascot = MascotWidget(size=96)
    mascot.show()
    app.processEvents()
    beard = mascot.grab().toImage()

    mascot.set_character("glasses")
    app.processEvents()
    glasses = mascot.grab().toImage()

    assert not beard.isNull() and not glasses.isNull()
    assert beard.pixelColor(48, 48) != glasses.pixelColor(48, 48)
    assert mascot.character == "glasses"
    assert mascot._pointer_timer.isActive()
    mascot.close()
    assert not mascot._pointer_timer.isActive()


def test_reaction_ends_and_motion_can_be_disabled(app: QApplication) -> None:
    mascot = MascotWidget()
    mascot.show()
    app.processEvents()
    assert mascot._pointer_timer.isActive()

    mascot.react("delighted", duration_ms=10)
    assert mascot._reaction == "delighted"
    QTest.qWait(30)
    assert mascot._reaction is None

    mascot.set_motion_enabled(False)
    mascot.react("heart")
    assert mascot._reaction is None
    assert not mascot._pointer_timer.isActive()
    mascot.close()
