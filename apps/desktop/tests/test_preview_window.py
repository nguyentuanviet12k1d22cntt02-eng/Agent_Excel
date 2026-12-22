"""Cửa sổ gia sư ở chế độ chạy thử phản ánh đúng trạng thái phiên (chạy Qt không cửa sổ thật: offscreen)."""

import copy
import json
import os
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QAbstractAnimation, QObject, QRect, QSettings, Qt, pyqtSignal  # noqa: E402
from PyQt6.QtWidgets import QApplication, QPushButton  # noqa: E402

from excel_core.checks import CheckStatus, reference_requests  # noqa: E402
from excel_core.readers import full_request, read_workbook  # noqa: E402
from excel_core.snapshot import parse_number_format, snapshot_to_dict  # noqa: E402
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
    dialog_seen = pyqtSignal(int, str)
    printed = pyqtSignal(object)
    marks_ready = pyqtSignal(int, int, str, list)
    foreground_changed = pyqtSignal(bool)
    guide_moved = pyqtSignal(int)
    selection_observed = pyqtSignal(int, str, str)
    selection_changed = pyqtSignal(str, str)
    clicked = pyqtSignal(object)
    list_separator_ready = pyqtSignal(str)
    formula_typing = pyqtSignal(str)
    formula_progress = pyqtSignal(int, int, list)
    excel_info = pyqtSignal(str, int)
    closed = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self.requests: list[Any] = []
        self.highlights: list[Any] = []
        self.visual_revision = 0
        self.focus: Any = None
        self.reads = 0
        self.selection_watch: tuple[int, tuple[str, ...]] = (0, ())

    def set_request(self, request: Any, *, read_now: bool = True) -> None:
        self.requests.append(request)

    def set_visuals(self, highlights: list[Any], guide: Any, focus: Any, sheets: tuple[str, ...] = ()) -> int:
        self.highlights = highlights
        self.guide = guide
        self.focus = focus
        self.sheets = sheets
        self.visual_revision += 1
        return self.visual_revision

    def request_read(self) -> None:
        self.reads += 1

    def set_selection_watch(self, epoch: int, sheets: tuple[str, ...]) -> None:
        self.selection_watch = (epoch, sheets)

    def set_dialog_watch(self, epoch: int, dialogs: tuple[str, ...], printing: bool) -> None:
        self.dialog_watch = (epoch, dialogs, printing)

    def set_click_watch(self, on: bool) -> None:
        self.click_watch = on

    def stop(self) -> None: ...

    def wait(self, _ms: int) -> bool:
        return True


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # type: ignore[return-value]


def window(
    settings: QSettings | None = None, script: dict = SCRIPT, *, learner: bool = False
) -> tuple[PreviewWindow, FakeWatcher]:
    checks = [*script["global_checks"], *(c for s in script["steps"] for c in s["checks"])]
    files = {"starter": B22 / "de.xlsx", "solution": B22 / "dap-an.xlsx"}
    references = {
        source: snapshot_to_dict(read_workbook(files[source], request))
        for source, request in reference_requests(checks, script["exercise"]["sheet"]).items()
    }
    bundle = {"exercise_title": "Hàm tính tổng SUM", "exercise_code": "b22", "revision": 1, "status": "draft"}
    watcher = FakeWatcher()
    return PreviewWindow(
        PreviewSession(script, references), bundle, watcher, None, settings=settings, learner=learner
    ), watcher  # type: ignore[arg-type]


def snapshot(name: str):
    path = B22 / name
    return read_workbook(path, full_request(path))


def test_window_shows_step_card_hints_and_progress(app: QApplication):
    view, watcher = window()
    assert view.step_title.text() == "Bước 1/3: Tổng tiền ngày đầu tiên"
    assert "Chưa" not in view.status.text()
    assert watcher.highlights == view.session.highlights(show_targets=True)
    assert watcher.focus.range == "F9"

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


def test_clicking_current_step_in_list_keeps_progress(app: QApplication):
    view, watcher = window()
    view.hint_button.click()
    view.hint_button.click()
    revision = watcher.visual_revision
    view.steps.itemClicked.emit(view.steps.item(0))
    assert view.session.index == 0
    assert view.session.hint_level == 2  # không bị đặt lại về đầu bước
    assert watcher.visual_revision == revision
    view.steps.itemClicked.emit(view.steps.item(1))
    assert view.session.index == 1
    assert view.session.hint_level == 0
    view.close()


def test_selection_condition_works_without_overlay_and_ignores_old_step_signals(app: QApplication):
    script = deepcopy(SCRIPT)
    script["steps"][0]["checks"].append({"type": "range_selected", "range": "F9"})
    view, watcher = window(script=script)
    view.show_targets.setChecked(False)
    epoch, sheets = watcher.selection_watch
    assert sheets == ("Bài 01",)
    watcher.snapshot_ready.emit(snapshot("dap-an.xlsx"))
    assert view.session.index == 0
    watcher.selection_observed.emit(epoch, "Bài 01", "$F$9")
    assert watcher.reads > 0
    watcher.snapshot_ready.emit(snapshot("dap-an.xlsx"))
    assert view.session.index == 1
    view._navigate(view.session.back)
    watcher.selection_observed.emit(epoch, "Bài 01", "F9")
    watcher.snapshot_ready.emit(snapshot("dap-an.xlsx"))
    assert view.session.index == 0
    view.close()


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
    marks = [MarkRect((0, 0, 1, 1), "Vùng của bước", "target")]
    watcher.marks_ready.emit(watcher.visual_revision, -1, "", marks)
    assert floating.isVisible()
    assert not floating.geometry().intersects(target)
    overlay.show.assert_called_with(marks)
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


def test_step_change_discards_old_marks_and_waits_for_the_target_sheet(app: QApplication) -> None:
    view, watcher = window()
    view.overlay = Mock()
    view.show()
    old_revision = watcher.visual_revision
    view._go(1)
    watcher.marks_ready.emit(old_revision, -1, "", [MarkRect((0, 0, 1, 1), "Vùng cũ", "target")])
    view.overlay.show.assert_not_called()

    watcher.marks_ready.emit(watcher.visual_revision, -1, "Bài 01", [])
    assert "Mở trang tính Bài 01" in view.sheet_notice.text()
    assert view.mascot_window.title.text() == view.sheet_notice.text()
    watcher.marks_ready.emit(watcher.visual_revision, -1, "", [])
    assert view.sheet_notice.isHidden()
    assert view.mascot_window.title.text() == view.session.current_step["task"]
    view.close()


def test_mascot_keeps_the_entire_instruction_visible(app: QApplication) -> None:
    view, _ = window()
    floating = view.mascot_window
    message = "Hãy quan sát vùng được khoanh và đọc từng mục. " * 9
    floating.set_step(1, 2, message)
    app.processEvents()
    assert floating.title.text() == message
    assert floating.title.height() >= floating.title.heightForWidth(floating.title.width())
    view.close()


def test_question_opens_after_selection_and_keeps_feedback_until_continue(app: QApplication) -> None:
    script = deepcopy(SCRIPT)
    step = script["steps"][0]
    step["guide"] = [
        {"action": "select_cells", "range": "F9", "text": "Chọn ô được khoanh."},
        {"action": "observe", "control": "NameBox", "text": "Nhìn vào Hộp Tên."},
    ]
    step["checks"] = [
        {
            "type": "learner_answer",
            "prompt": "Địa chỉ ô là gì?",
            "answer": "F9",
            "correct_message": "Chính xác!",
            "wrong_message": "Đọc chữ cột rồi số dòng trong Hộp Tên.",
        }
    ]
    view, watcher = window(script=script)
    view.show()
    floating = view.mascot_window
    assert floating.answer_form.isHidden() and view.answer_form.isHidden()
    watcher.marks_ready.emit(watcher.visual_revision, 1, "", [])
    assert floating.title.text() == "Nhìn vào Hộp Tên."
    form = floating.answer_form if floating.isVisible() else view.answer_form
    assert form.isVisible() and view.confirm.isHidden()
    if floating.isVisible():
        assert not floating.windowFlags() & Qt.WindowType.WindowTransparentForInput

    form.field.setText("1988")
    form.button.click()
    assert form.feedback.text() == "Đọc chữ cột rồi số dòng trong Hộp Tên."
    assert form.button.text() == "Thử lại" and view.session.index == 0
    form.field.setText(" f9 ")
    form.button.click()
    watcher.snapshot_ready.emit(snapshot("de.xlsx"))
    assert form.feedback.text() == "Chính xác!"
    assert form.button.text() == "Tiếp tục" and view.session.index == 0
    form.button.click()
    watcher.snapshot_ready.emit(snapshot("de.xlsx"))
    assert view.session.index == 1
    assert floating.answer_form.isHidden() and view.answer_form.isHidden()
    assert floating.windowFlags() & Qt.WindowType.WindowTransparentForInput
    view.close()


def test_format_then_entry_hint_refocuses_and_waits_for_value(app: QApplication) -> None:
    script = deepcopy(SCRIPT)
    step = script["steps"][0]
    step["hints"][3]["guide"] = [
        {"action": "select_cells", "range": "F9", "text": "Chọn ô cần định dạng."},
        {"action": "click", "control": "NumberFormatGallery", "text": "Mở Định dạng số."},
        {"action": "click", "control": "NumberFormatNumber", "text": "Chọn Số."},
        {"action": "select_cells", "range": "F10", "text": "Nhập dữ liệu vào ô được khoanh."},
    ]
    step["checks"] = [
        {"type": "number_format", "range": "F9", "categories": ["number"]},
        {"type": "value_equals", "range": "F10", "expected": {"from": "solution"}},
    ]
    step.pop("feedback", None)
    starter = snapshot("de.xlsx")
    sheet = starter.sheets["Bài 01"]

    def with_format(code: str):
        cells = {**sheet.cells, "F9": replace(sheet.cell("F9"), number_format=parse_number_format(code))}
        return replace(starter, sheets={sheet.name: replace(sheet, cells=cells)})

    view, watcher = window(script=script)
    for _ in range(3):
        view.hint_button.click()
    watcher.snapshot_ready.emit(with_format("@"))
    assert watcher.guide.active_index is None and watcher.focus.range == "F9"

    watcher.snapshot_ready.emit(with_format("0.00"))
    assert view.session.index == 0
    assert watcher.guide.active_index == 3 and watcher.focus.range == "F10"
    assert "Thao tác 4/4" in view.guide.text()
    assert view.mascot_window.title.text() == "Nhập dữ liệu vào ô được khoanh."

    watcher.snapshot_ready.emit(with_format("@"))
    assert watcher.guide.active_index is None and watcher.focus.range == "F9"

    watcher.snapshot_ready.emit(with_format("0.00"))
    answer = snapshot("dap-an.xlsx").sheets[sheet.name].cell("F10").value
    formatted = with_format("0.00")
    entered = replace(sheet.cell("F10"), value=answer, value_kind="number")
    current_sheet = formatted.sheets[sheet.name]
    final = replace(
        formatted, sheets={sheet.name: replace(current_sheet, cells={**current_sheet.cells, "F10": entered})}
    )
    watcher.snapshot_ready.emit(final)
    assert view.session.index == 1
    view.close()


def test_location_and_detailed_hints_share_one_live_instruction_on_the_steps_sheet(app: QApplication) -> None:
    script = deepcopy(SCRIPT)
    step = script["steps"][0]
    step["targets"]["cells"][0]["sheet"] = "Bài 02"
    step["hints"][3]["guide"] = [
        {"action": "select_cells", "range": "B16:B17", "text": "Chọn hai ô STT."},
        {"action": "click", "control": "MergeCenter", "tab": "TabHome", "text": "Bấm Gộp và căn giữa."},
    ]
    view, watcher = window(script=script)
    for _ in range(2):
        view.hint_button.click()
    assert watcher.guide is None
    view.hint_button.click()
    assert watcher.guide.sheet == "Bài 02" and watcher.focus.range == "B16:B17"
    assert watcher.highlights == [] and view.hints.text() == ""
    assert "Chọn hai ô STT." in view.guide.text() and "Bấm Gộp" not in view.guide.text()
    assert "Gợi ý cấp 3" in view.guide.text()
    assert view.guide_navigation.isHidden()

    watcher.marks_ready.emit(watcher.visual_revision, 1, "", [])
    assert "Thao tác 2/2" in view.guide.text() and "Chọn hai ô" not in view.guide.text()
    assert view.mascot_window.title.text() == "Bấm Gộp và căn giữa."
    revision = watcher.visual_revision
    view.hint_button.click()
    assert watcher.visual_revision == revision and watcher.highlights == []
    assert "Gợi ý cấp 4 · Thao tác 2/2" in view.guide.text()
    watcher.marks_ready.emit(watcher.visual_revision, 0, "", [])
    assert "Thao tác 1/2" in view.guide.text()
    assert view.mascot_window.title.text() == "Chọn hai ô STT."
    view.close()


def test_level_four_text_only_actions_can_be_read_one_at_a_time(app: QApplication) -> None:
    view, watcher = window()
    for _ in range(4):
        view.hint_button.click()
    first, second = SCRIPT["steps"][0]["hints"][3]["actions"]
    assert view.mascot_window.title.text() == first
    assert len(watcher.highlights) == 1 and watcher.highlights[0].control is None
    view.guide_next.click()
    assert view.mascot_window.title.text() == second
    view.guide_previous.click()
    assert view.mascot_window.title.text() == first
    view.close()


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


def test_broken_finished_step_brings_the_tutor_back_to_it(app: QApplication):
    """Làm xong cả bài rồi xóa một ô của bước 2: cửa sổ quay về bước 2, báo rõ lý do, chỉ trang tính của bước;
    sửa lại thì đi tiếp tới chỗ chưa xong (ở đây: xong bài)."""
    view, watcher = window()
    solution = snapshot("dap-an.xlsx")
    for _ in SCRIPT["steps"]:
        watcher.snapshot_ready.emit(solution)
    assert view.session.finished

    starter = snapshot("de.xlsx")
    page = solution.sheets["Bài 01"]
    cells = {**page.cells, "F12": starter.sheets["Bài 01"].cell("F12")}
    watcher.snapshot_ready.emit(replace(solution, sheets={"Bài 01": replace(page, cells=cells)}))

    assert view.session.index == 1
    assert "Kết quả bước 2" in view.message and "vừa bị thay đổi" in view.message
    assert view.steps.item(1).text().startswith("▶") and view.steps.item(2).text().startswith("✓")
    assert watcher.sheets == ("Bài 01",)

    watcher.snapshot_ready.emit(solution)
    assert view.session.finished and view.message.startswith("✓ Đạt bước 2")
    view.close()


def test_typing_hint_and_list_separator_from_the_watcher(app: QApplication):
    # GĐ5 bước 5.7: luồng giám sát báo dấu phân cách và câu nhắc lúc đang gõ công thức
    view, watcher = window()
    watcher.list_separator_ready.emit(";")
    assert view.session.list_separator == ";"
    watcher.formula_typing.emit("Tham số thứ 2 cần cố định bằng dấu $: $H$4:$I$6.")
    assert view.feedback.isVisibleTo(view) and "cố định bằng dấu $" in view.feedback.text()
    watcher.formula_typing.emit("")
    assert "cố định" not in view.feedback.text() or not view.feedback.isVisibleTo(view)
    view.close()


# ----- Gửi kết quả chạy thử khi đóng cửa sổ (GĐ8 bước 8.3) -----


def recording_window(on_finish: Any) -> tuple[PreviewWindow, FakeWatcher]:
    """Cửa sổ gia sư gửi kết quả chạy thử qua `on_finish` (client giả, GĐ8 bước 8.3)."""
    view, watcher = window()
    view._on_finish = on_finish
    return view, watcher


def test_closing_the_window_sends_the_run_once(app: QApplication):
    sent: list[dict] = []
    view, watcher = recording_window(sent.append)
    watcher.excel_info.emit("16.0.20326", 1033)
    watcher.snapshot_ready.emit(snapshot("dap-an.xlsx"))
    view.close()
    view.close()
    assert len(sent) == 1
    assert sent[0]["ui_language"] == "en-US"
    assert sent[0]["results"]["steps"][0]["status"] == "passed"


def test_window_closed_before_any_check_sends_nothing(app: QApplication):
    sent: list[dict] = []
    view, _ = recording_window(sent.append)
    view.close()
    assert sent == []


def test_send_failure_does_not_block_closing(app: QApplication):
    def offline(_payload: dict) -> None:
        raise ConnectionError("mất mạng")

    view, watcher = recording_window(offline)
    watcher.snapshot_ready.emit(snapshot("de.xlsx"))
    view.close()
    assert not view.isVisible()


def test_formula_sub_steps_are_listed_under_the_current_action(app: QApplication):
    # T7.7: luồng giám sát báo bước nhỏ khi gõ công thức; cửa sổ liệt kê dưới thao tác đang dẫn
    script = copy.deepcopy(SCRIPT)
    step = script["steps"][0]
    step["guide"] = [
        {"action": "enter_formula", "range": "F9", "formula": "=SUM(C9:E9)", "text": "Gõ =SUM(C9:E9)."}
    ]
    view, watcher = window(script=script)
    view.show_targets.setChecked(True)
    texts = ["Chọn ô F9", "Gõ =SUM(", "Bôi đen vùng C9:E9", "Gõ ) để đóng hàm SUM", "Bấm Enter"]
    watcher.formula_progress.emit(0, 2, texts)
    body = view.guide.text()
    assert "✓ 2. Gõ =SUM(" in body and "▶ 3. Bôi đen vùng C9:E9" in body and "• 4. Gõ )" in body
    watcher.formula_progress.emit(-1, -1, [])
    assert "Bôi đen vùng" not in view.guide.text()
    view.close()


def test_learner_window_hides_teacher_tools(app: QApplication) -> None:
    # Học viên (T7.4): không có chi tiết điều kiện, bỏ qua bước, làm lại; dòng phụ là mã bài thay vì bản nháp
    learner, watcher = window(learner=True)
    teacher, _ = window()

    def buttons(win: PreviewWindow) -> set[str]:
        return {button.text() for button in win.findChildren(QPushButton)}

    watcher.opened.emit("b22.xlsx")

    assert learner.windowTitle() == "Gia sư Excel"
    assert "Mã bài b22" in learner.subheader.text() and "b22.xlsx" in learner.subheader.text()
    assert learner.show_checks.parent() is None
    assert {"Bỏ qua bước →", "Làm lại từ đầu"} <= buttons(teacher)
    assert not {"Bỏ qua bước →", "Làm lại từ đầu"} & buttons(learner)
    assert {"← Bước trước", "Chấm lại"} <= buttons(learner)
    assert learner.hint_button.text().startswith("Xin gợi ý")
