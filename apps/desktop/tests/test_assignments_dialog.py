"""Màn hình "Bài của tôi" (T7.4): danh sách bài, trạng thái làm dở, hạn nộp, khi chưa có bài hoặc mất mạng."""

import os
from datetime import UTC, datetime
from typing import Any

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from tutor_desktop.api_client.client import ApiError  # noqa: E402
from tutor_desktop.ui.assignments_dialog import EMPTY, AssignmentsDialog, due_text, item_text  # noqa: E402

ASSIGNMENTS = [
    {"exercise_code": "b22", "title": "Hàm SUM", "revision": 2, "due_at": None},
    {"exercise_code": "b23", "title": "Định dạng số", "revision": 1, "due_at": "2026-12-25T10:00:00+00:00"},
]


@pytest.fixture
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # type: ignore[return-value]


def _dialog(assignments: list[dict[str, Any]], started: frozenset[str] = frozenset()) -> AssignmentsDialog:
    return AssignmentsDialog(lambda: assignments, lambda code: code in started, "Nguyễn Văn A")


def test_due_text_marks_overdue_assignments() -> None:
    now = datetime(2026, 12, 26, tzinfo=UTC)

    assert due_text(None) == ""
    assert due_text("không phải ngày") == ""
    assert due_text("2026-12-25T10:00:00+00:00", now).endswith("(đã quá hạn)")
    assert "(đã quá hạn)" not in due_text("2026-12-27T10:00:00+00:00", now)


def test_item_text_shows_title_code_and_progress() -> None:
    text = item_text(ASSIGNMENTS[0], in_progress=True)

    assert text.splitlines()[0] == "Hàm SUM"
    assert "Mã bài b22" in text and "đang làm dở" in text


def test_dialog_lists_assignments_and_starts_the_selected_one(app: QApplication) -> None:
    dialog = _dialog(ASSIGNMENTS)

    dialog.items.setCurrentRow(1)
    dialog.start_button.click()

    assert dialog.items.count() == 2
    assert dialog.chosen == ASSIGNMENTS[1]
    assert dialog.fresh is False


def test_unfinished_assignment_offers_continue_and_restart(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    dialog = _dialog(ASSIGNMENTS, frozenset({"b22"}))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)

    assert dialog.start_button.text() == "Làm tiếp"
    assert not dialog.restart_button.isHidden()
    dialog.restart_button.click()

    assert dialog.chosen == ASSIGNMENTS[0]
    assert dialog.fresh is True


def test_new_assignment_hides_restart(app: QApplication) -> None:
    dialog = _dialog(ASSIGNMENTS)

    assert dialog.start_button.text() == "Bắt đầu làm bài"
    assert dialog.restart_button.isHidden()


def test_no_assignment_explains_what_to_do(app: QApplication) -> None:
    dialog = _dialog([])

    assert dialog.message.text() == EMPTY
    assert not dialog.start_button.isEnabled()


def test_load_failure_is_shown_and_reload_recovers(app: QApplication) -> None:
    calls = {"count": 0}

    def load() -> list[dict[str, Any]]:
        calls["count"] += 1
        if calls["count"] == 1:
            raise ApiError(0, "network", "Không kết nối được máy chủ")
        return ASSIGNMENTS

    dialog = AssignmentsDialog(load, lambda _: False, "")
    assert "Không kết nối được máy chủ" in dialog.message.text()

    dialog.reload()

    assert dialog.items.count() == 2
    assert dialog.message.isHidden()
