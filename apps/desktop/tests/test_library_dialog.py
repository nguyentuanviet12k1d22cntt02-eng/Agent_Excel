"""Màn hình thư viện bài: thẻ bài, tìm kiếm, làm dở, mất mạng, nút Đăng nhập."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QLabel, QMessageBox  # noqa: E402

from tutor_desktop.lesson_library import Lesson, LessonCatalog, LibraryError  # noqa: E402
from tutor_desktop.ui.library_dialog import EMPTY, NO_MATCH, OFFLINE, LibraryDialog, steps_text  # noqa: E402


def _lesson(code: str, title: str, steps: int = 3) -> Lesson:
    return Lesson(
        code=code,
        title=title,
        summary=f"Mô tả {title}",
        skills=("function_math_stat",),
        revision=1,
        steps=tuple(f"Bước {i}" for i in range(1, steps + 1)),
        starter_file=f"{code}-ban-1.xlsx",
        starter_sha256="0" * 64,
        script_file=f"{code}-ban-1.json",
        script_sha256="0" * 64,
    )


LESSONS = (_lesson("b22", "Hàm tính tổng SUM"), _lesson("b23", "Định dạng số", steps=6))


@pytest.fixture
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # type: ignore[return-value]


def _dialog(catalog: LessonCatalog, started: frozenset[str] = frozenset()) -> LibraryDialog:
    return LibraryDialog(lambda: catalog, lambda code: code in started, background=False)


def _texts(card) -> list[str]:
    return [label.text() for label in card.findChildren(QLabel)]


def test_cards_show_lesson_details(app: QApplication) -> None:
    dialog = _dialog(LessonCatalog(LESSONS, offline=False))

    assert [card.lesson.code for card in dialog.cards] == ["b22", "b23"]
    texts = _texts(dialog.cards[0])
    assert "Hàm tính tổng SUM" in texts
    assert "3 bước" in texts and "Hàm toán học và thống kê" in texts
    assert dialog.cards[0].start_button.text() == "Bắt đầu"
    assert dialog.cards[0].restart_button is None
    assert not dialog.message.isVisibleTo(dialog)


def test_steps_text_shortens_long_lessons() -> None:
    assert steps_text(LESSONS[0]) == "1. Bước 1\n2. Bước 2\n3. Bước 3"
    assert steps_text(LESSONS[1]).endswith("… và 2 bước nữa")


def test_start_closes_with_chosen_lesson(app: QApplication) -> None:
    dialog = _dialog(LessonCatalog(LESSONS, offline=False))

    dialog.cards[1].start_button.click()

    assert dialog.chosen == LESSONS[1] and not dialog.fresh and not dialog.login_requested
    assert dialog.result() == dialog.DialogCode.Accepted


def test_in_progress_lesson_offers_continue_and_restart(app: QApplication, monkeypatch) -> None:
    dialog = _dialog(LessonCatalog(LESSONS, offline=False), frozenset({"b22"}))
    card = dialog.cards[0]
    assert card.start_button.text() == "Làm tiếp"
    assert "Đang làm dở" in _texts(card)
    assert card.restart_button is not None

    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.No)
    card.restart_button.click()
    assert dialog.chosen is None

    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    card.restart_button.click()
    assert dialog.chosen == LESSONS[0] and dialog.fresh


def test_search_filters_cards_without_accents(app: QApplication) -> None:
    dialog = _dialog(LessonCatalog(LESSONS, offline=False))

    dialog.search_box.setText("dinh dang")
    assert [card.lesson.code for card in dialog.cards] == ["b23"]

    dialog.search_box.setText("không có bài này")
    assert dialog.cards == [] and dialog.message.text() == NO_MATCH

    dialog.search_box.clear()
    assert len(dialog.cards) == 2


def test_offline_empty_and_error_messages(app: QApplication) -> None:
    assert _dialog(LessonCatalog(LESSONS, offline=True)).message.text() == OFFLINE
    assert _dialog(LessonCatalog((), offline=False)).message.text() == EMPTY

    def fail() -> LessonCatalog:
        raise LibraryError("Chưa tải được danh sách bài.")

    dialog = LibraryDialog(fail, lambda code: False, background=False)
    assert dialog.cards == [] and dialog.message.text() == "Chưa tải được danh sách bài."


def test_teacher_login_button(app: QApplication) -> None:
    dialog = _dialog(LessonCatalog(LESSONS, offline=False))
    (button,) = [
        b for b in dialog.findChildren(type(dialog.cards[0].start_button)) if b.text() == "Đăng nhập"
    ]

    button.click()

    assert dialog.login_requested and dialog.chosen is None


def test_background_loading_keeps_window_responsive(app: QApplication) -> None:
    dialog = LibraryDialog(lambda: LessonCatalog(LESSONS, offline=False), lambda code: False)
    assert dialog.message.text().startswith("Đang tải danh sách bài")
    assert not dialog.reload_button.isEnabled()

    loader = dialog._loader
    assert loader is not None and loader.wait(5000)
    app.processEvents()

    assert [card.lesson.code for card in dialog.cards] == ["b22", "b23"]
    assert dialog.reload_button.isEnabled()
