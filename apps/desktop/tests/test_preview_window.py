"""Cửa sổ gia sư ở chế độ chạy thử phản ánh đúng trạng thái phiên (chạy Qt không cửa sổ thật: offscreen)."""

import json
import os
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QAbstractAnimation, QObject, QRect, QSettings, Qt, pyqtSignal  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from excel_core.checks import CheckStatus, reference_requests  # noqa: E402
from excel_core.readers import full_request, read_workbook  # noqa: E402
from excel_core.snapshot import snapshot_to_dict  # noqa: E402
from tutor_desktop.agent.preview_session import Evaluation, PreviewSession  # noqa: E402
from tutor_desktop.monitor.watcher import MarkRect  # noqa: E402
from tutor_desktop.ui.preview_window import PreviewWindow  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
B22 = REPO / "packages" / "excel_core" / "tests" / "fixtures" / "b22"
SCRIPT = json.loads(
    (REPO / "schemas/tutor-script/v1/examples/b22-ham-tinh-tong.json").read_text(encoding="utf-8")
)


class FakeWatcher(QObject):
    """Có cùng signal và phương thức như ExcelWatcher, không đụng tới Excel."""

    opened = pyqtSignal(str)
    snapshot_ready = pyqtSignal(object)
    changed = pyqtSignal()
    printed = pyqtSignal()
    marks_ready = pyqtSignal(list)
    foreground_changed = pyqtSignal(bool)
    guide_moved = pyqtSignal(int)
    closed = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self.requests: list[Any] = []
        self.highlights: list[Any] = []
        self.reads = 0

    def set_request(self, request: Any) -> None:
        self.requests.append(request)

    def set_highlights(self, highlights: list[Any]) -> None:
        self.highlights = highlights

    def set_guide(self, guide: Any) -> None:
        self.guide = guide

    def request_read(self) -> None:
        self.reads += 1

    def stop(self) -> None: ...

    def wait(self, _ms: int) -> bool:
        return True


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # type: ignore[return-value]


def window(settings: QSettings | None = None) -> tuple[PreviewWindow, FakeWatcher]:
    checks = [*SCRIPT["global_checks"], *(c for s in SCRIPT["steps"] for c in s["checks"])]
    files = {"starter": B22 / "de.xlsx", "solution": B22 / "dap-an.xlsx"}
    references = {
        source: snapshot_to_dict(read_workbook(files[source], request))
        for source, request in reference_requests(checks, SCRIPT["exercise"]["sheet"]).items()
    }
    bundle = {"exercise_title": "Hàm tính tổng SUM", "revision": 1, "status": "draft"}
    watcher = FakeWatcher()
    return PreviewWindow(
        PreviewSession(SCRIPT, references), bundle, watcher, None, settings=settings
    ), watcher  # type: ignore[arg-type]


def snapshot(name: str):
    path = B22 / name
    return read_workbook(path, full_request(path))


def test_window_shows_step_card_hints_and_progress(app: QApplication):
    view, watcher = window()
    assert view.step_title.text() == "Bước 1/3: Tổng tiền ngày đầu tiên"
    assert "Chưa" not in view.status.text()

    watcher.snapshot_ready.emit(snapshot("de.xlsx"))
    assert "Chưa đạt" in view.status.text()

    view.hint_button.click()
    assert view.mascot_window.mascot._reaction == "wink"
    view.hint_button.click()
    view.hint_button.click()
    assert "Cấp 3 — Chỉ vị trí" in view.hints.text()
    assert [h.range or h.control for h in watcher.highlights] == ["F9", "C9:E9", "AutoSum"]

    watcher.snapshot_ready.emit(snapshot("dap-an.xlsx"))  # làm xong bước 1
    assert view.step_title.text().startswith("Bước 2/3")
    assert "✓ Đạt bước 1" in view.status.text()
    assert view.mascot_window.mascot._reaction == "delighted"
    assert view.session.hint_level == 0
    assert watcher.highlights == view.session.highlights(show_targets=True)
    assert len(watcher.requests) == 1  # đổi phần cần đọc theo bước mới


def test_window_reaches_completion_and_can_restart(app: QApplication):
    view, watcher = window()
    finished = snapshot("dap-an.xlsx")
    for _ in SCRIPT["steps"]:
        watcher.snapshot_ready.emit(finished)
    assert view.step_title.text() == "🎉 Hoàn thành bài"
    assert "Bạn đã hoàn thành bài hàm SUM!" in view.task.text()
    assert view.mascot_window.mascot._reaction == "heart"

    view.session.restart()
    view._navigate(lambda: None)
    assert view.step_title.text().startswith("Bước 1/3")


def test_mascot_choice_and_motion_persist(app: QApplication, tmp_path: Path) -> None:
    settings = QSettings(str(tmp_path / "mascot.ini"), QSettings.Format.IniFormat)
    view, _ = window(settings)
    assert view.mascot_window.mascot.character == "beard"

    view.mascot_selector.setCurrentIndex(1)
    view.mascot_motion.setChecked(False)
    settings.sync()
    assert settings.value("mascot/character") == "glasses"
    assert settings.value("mascot/motion_enabled", type=bool) is False
    assert view.mascot_window.mascot.character == "glasses"
    view.show()
    app.processEvents()
    assert view.mascot_window.isVisible()
    view.close()

    reopened, _ = window(settings)
    assert reopened.mascot_window.mascot.character == "glasses"
    assert not reopened.mascot_motion.isChecked()
    reopened.close()


def test_mascot_can_switch_in_a_transparent_overlay_without_losing_progress(
    app: QApplication, tmp_path: Path
) -> None:
    settings = QSettings(str(tmp_path / "mascot.ini"), QSettings.Format.IniFormat)
    view, watcher = window(settings)
    view.mascot_selector.setCurrentIndex(1)
    view.show()
    app.processEvents()
    floating = view.mascot_window
    assert floating.isVisible()
    assert floating.progress.text() == "Bước 1/3"
    assert floating.title.text() == view.session.current_step["task"]
    assert floating.windowFlags() & Qt.WindowType.WindowTransparentForInput
    assert floating.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert floating.grab().toImage().pixelColor(0, 0).alpha() == 0
    target = QRect(floating.pos(), floating.mascot.size())
    overlay = Mock()
    overlay.screen_rect.return_value = (floating.screen(), target)
    view.overlay = overlay
    watcher.marks_ready.emit([MarkRect((0, 0, 1, 1), "Vùng của bước", "target")])
    assert floating.isVisible()
    assert not floating.geometry().intersects(target)
    overlay.show.assert_called_with([])
    watcher.foreground_changed.emit(False)
    assert not floating.isVisible()
    watcher.foreground_changed.emit(True)
    assert floating.isVisible()
    view.showMinimized()
    app.processEvents()
    assert not floating.isVisible()
    view.showNormal()
    app.processEvents()
    assert floating.isVisible()

    view.hint_button.click()
    assert floating.mascot._reaction == "wink"
    assert floating.title.text() == view.session.hint(1)["text"]
    watcher.snapshot_ready.emit(snapshot("dap-an.xlsx"))
    assert floating.progress.text() == "Bước 2/3"
    assert floating.mascot._reaction == "delighted"
    assert floating._transition.state() == QAbstractAnimation.State.Running

    position, instruction = floating.pos(), floating.title.text()
    view.mascot_selector.setCurrentIndex(0)
    assert floating.mascot.character == "beard"
    assert floating.isVisible()
    assert floating.pos() == position
    assert floating.progress.text() == "Bước 2/3" and floating.title.text() == instruction
    view.hint_button.click()
    assert floating.mascot._reaction == "wink"
    view.mascot_selector.setCurrentIndex(1)
    assert floating.mascot.character == "glasses"
    assert floating.isVisible()

    view.close()
    assert not floating.isVisible()
    assert settings.value("mascot/character") == "glasses"


def test_mascot_warning_reacts_once_until_alert_clears(app: QApplication) -> None:
    view, watcher = window()
    react = Mock()
    view.mascot_window.mascot.react = react
    warning = Evaluation(0, (), CheckStatus.FAILED, (), None, False, False, deviation=("sai bước",))
    waiting = Evaluation(0, (), CheckStatus.FAILED, (), None, False, False)
    feedback = Evaluation(
        0, (), CheckStatus.FAILED, (), {"code": "sai-o", "message": "Sửa lại ô"}, False, False
    )
    view.session.evaluate = Mock(side_effect=(warning, warning, waiting, warning, feedback, feedback))  # type: ignore[method-assign]

    for _ in range(6):
        watcher.snapshot_ready.emit(snapshot("de.xlsx"))

    assert react.call_count == 3
