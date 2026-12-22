"""Cửa sổ gia sư ở chế độ chạy thử (T7.6): thẻ yêu cầu, tiến độ, gợi ý từng cấp, phản hồi, chi tiết điều kiện.

Nhận dữ liệu qua signal của luồng giám sát (quy tắc code 2.3 mục 5); không gọi COM, không gọi API.
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from html import escape
from typing import Any

from PyQt6.QtCore import QSettings, Qt, QTimer
from PyQt6.QtGui import QCloseEvent, QHideEvent, QShowEvent
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from excel_core.snapshot import WorkbookSnapshot
from tutor_desktop.agent.guide import ADD_SHEET, Guide
from tutor_desktop.agent.preview_record import RunRecorder
from tutor_desktop.agent.preview_session import (
    LOCATION_LEVEL,
    MAX_HINT_LEVEL,
    Evaluation,
    Gate,
    Highlight,
    PreviewSession,
)
from tutor_desktop.monitor.watcher import ExcelWatcher, MarkRect
from tutor_desktop.ui import preview_text as pt
from tutor_desktop.ui.answer_form import AnswerForm
from tutor_desktop.ui.mascot import CHARACTERS
from tutor_desktop.ui.mascot_window import MascotWindow
from tutor_desktop.ui.overlay import OverlayManager

IDLE_TICK_MS = 1000

WINDOW_WIDTH = 400
MARGIN = 12


logger = logging.getLogger(__name__)


def _label(text: str = "", *, bold: bool = False, size: int = 0, color: str = "") -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.RichText)
    style = []
    if bold:
        style.append("font-weight: 600")
    if size:
        style.append(f"font-size: {size}pt")
    if color:
        style.append(f"color: {color}")
    label.setStyleSheet("; ".join(style))
    return label


class PreviewWindow(QWidget):
    def __init__(
        self,
        session: PreviewSession,
        bundle: Mapping[str, Any],
        watcher: ExcelWatcher,
        overlay: OverlayManager | None,
        *,
        settings: QSettings | None = None,
        on_finish: Callable[[Mapping[str, Any]], None] | None = None,
        learner: bool = False,
    ) -> None:
        super().__init__()
        self.session, self.bundle, self.watcher, self.overlay = session, bundle, watcher, overlay
        # Học viên (T7.4): ẩn công cụ của giảng viên (chi tiết điều kiện, bỏ qua bước, làm lại từ đầu)
        self.learner = learner
        self._file_word = "bài làm" if learner else "chạy thử"
        self.settings = settings
        # Kết quả chạy thử gửi Backend khi đóng cửa sổ (GĐ8 bước 8.3); chưa chấm lần nào thì không gửi
        self.recorder = RunRecorder(session.script)
        self._on_finish = on_finish
        self.last: Evaluation | None = None
        self._last_mascot_alert: tuple[str, ...] = ()
        self._mascot_marks: list[MarkRect] = []
        self._last_gate: tuple[Gate | None, int] | None = None
        self._excel_or_tutor_active = True
        self._visual_revision = 0
        self._waiting_sheet = ""
        self.message = ""
        self.typing_message = ""  # nhắc khi công thức đang gõ lệch mẫu (đọc thanh công thức, GĐ5 bước 5.7)
        # Bước nhỏ khi gõ công thức (T7.7): vị trí thao tác, bước nhỏ đang làm, lời các bước nhỏ
        self.formula_progress: tuple[int, int, tuple[str, ...]] = (-1, -1, ())
        self.guide_index = 0
        self.setWindowTitle("Gia sư Excel" if learner else "Gia sư Excel — chạy thử")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._build()
        self._sync_mascot_visibility()
        watcher.opened.connect(self._on_opened)
        watcher.excel_info.connect(self.recorder.set_excel)
        watcher.snapshot_ready.connect(self._on_snapshot)
        watcher.selection_observed.connect(self._on_selection)
        watcher.dialog_seen.connect(self._on_dialog)
        watcher.selection_changed.connect(self._on_chain_selection)
        watcher.clicked.connect(self._on_chain_click)
        watcher.list_separator_ready.connect(self._on_list_separator)
        watcher.formula_typing.connect(self._on_formula_typing)
        watcher.formula_progress.connect(self._on_formula_progress)
        watcher.changed.connect(self.session.note_change)
        watcher.printed.connect(self._on_printed)
        watcher.marks_ready.connect(self._on_marks)
        watcher.foreground_changed.connect(self._on_foreground_changed)
        watcher.closed.connect(
            lambda: self._fatal(
                "File bài làm đã bị đóng trong Excel. Mở lại ứng dụng và chọn Làm tiếp để làm tiếp."
                if learner
                else "File chạy thử đã bị đóng trong Excel. Mở lại để chạy tiếp."
            )
        )
        watcher.failed.connect(self._fatal)
        # Tín hiệu dừng của bước (signals.idle_seconds, max_auto_level): mỗi giây hỏi phiên có cần tự lên cấp
        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(IDLE_TICK_MS)
        self._idle_timer.timeout.connect(self._on_idle_tick)
        self._idle_timer.start()
        self._sync()

    # ------------------------------------------------------------ dựng giao diện
    def _build(self) -> None:
        self.header = _label(escape(str(self.bundle["exercise_title"])), bold=True, size=11)
        self.subheader = _label(pt.subheader_text(self.bundle, learner=self.learner), color="#5d6a63")
        character_controls = self._build_character_controls()
        self._build_step_widgets()
        self._build_guide_widgets()
        self._build_answer_forms()

        body = QWidget()
        layout = QVBoxLayout(body)
        heading = QVBoxLayout()
        heading.addWidget(self.header)
        heading.addWidget(self.subheader)
        heading.addStretch()
        top = QHBoxLayout()
        top.addLayout(heading, 1)
        top.addLayout(character_controls)
        layout.addLayout(top)
        focus_controls = QHBoxLayout()
        focus_controls.addWidget(self.show_targets)
        focus_controls.addWidget(self.reveal_target)
        for widget in (
            self.step_title,
            self.sheet_notice,
            self.task,
            self.confirm_instruction,
            self.confirm,
            self.answer_form,
            self.status,
            self.violation,
            self.feedback,
            self.hint_button,
            self.hints,
            self.guide,
            self.guide_navigation,
        ):
            layout.addWidget(widget)
        layout.addLayout(focus_controls)
        layout.addWidget(self.steps)
        if not self.learner:
            layout.addWidget(self.show_checks)
            layout.addWidget(self.checks)
        layout.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        outer = QVBoxLayout(self)
        outer.addWidget(scroll)
        outer.addLayout(self._build_navigation_buttons())
        self._place_on_screen()

    def _build_character_controls(self) -> QVBoxLayout:
        """Chọn nhân vật, bật/tắt chuyển động; lưu lựa chọn vào QSettings."""
        character = str(self.settings.value("mascot/character", "beard")) if self.settings else "beard"
        if character not in CHARACTERS:
            character = "beard"
        self.mascot_window = MascotWindow(self, character)
        self.mascot_selector = QComboBox()
        self.mascot_selector.setAccessibleName("Chọn nhân vật gia sư")
        self.mascot_selector.addItem("Anh Râu", "beard")
        self.mascot_selector.addItem("Cô Kính", "glasses")
        self.mascot_selector.setCurrentIndex(CHARACTERS.index(character))
        self.mascot_selector.currentIndexChanged.connect(self._select_mascot)
        self.mascot_motion = QCheckBox("Chuyển động")
        self.mascot_motion.setAccessibleName("Bật hoặc tắt chuyển động của nhân vật")
        motion = self.settings.value("mascot/motion_enabled", True, type=bool) if self.settings else True
        self.mascot_motion.setChecked(motion)
        self.mascot_window.set_motion_enabled(motion)
        self.mascot_motion.toggled.connect(self._toggle_mascot_motion)
        controls = QVBoxLayout()
        controls.addWidget(self.mascot_selector)
        controls.addWidget(self.mascot_motion)
        return controls

    def _build_step_widgets(self) -> None:
        """Danh sách bước, yêu cầu, trạng thái chấm và nút Đã xong."""
        self.steps = QListWidget()
        self.steps.setMaximumHeight(130)
        self.steps.itemClicked.connect(lambda item: self._go(self.steps.row(item)))
        self.step_title = _label(bold=True, size=12)
        self.task = _label()
        self.sheet_notice = _label(bold=True, color="#1f5fa8")
        self.status = _label(bold=True)
        self.violation = _label(color="#b42318")
        self.feedback = _label(color="#1f5fa8")
        self.show_checks = QCheckBox("Xem chi tiết điều kiện kiểm")
        self.show_checks.toggled.connect(lambda _: self._render_checks())
        self.checks = _label(color="#5d6a63")
        self.confirm = QPushButton("Đã xong")
        self.confirm.clicked.connect(self._confirm)
        self.confirm_instruction = _label()

    def _build_guide_widgets(self) -> None:
        """Nút xin gợi ý, khối hướng dẫn thao tác và các nút khoanh vùng trên Excel."""
        self.hint_button = QPushButton("Xin gợi ý")
        self.hint_button.clicked.connect(lambda: self._next_hint())
        self.hints = _label()
        self.guide = _label()
        self.guide_previous = QPushButton("Thao tác trước")
        self.guide_next = QPushButton("Thao tác tiếp theo")
        self.guide_previous.clicked.connect(lambda: self._move_hint_action(-1))
        self.guide_next.clicked.connect(lambda: self._move_hint_action(1))
        self.guide_navigation = QWidget()
        guide_buttons = QHBoxLayout(self.guide_navigation)
        guide_buttons.setContentsMargins(0, 0, 0, 0)
        guide_buttons.addWidget(self.guide_previous)
        guide_buttons.addWidget(self.guide_next)
        self.show_targets = QCheckBox("Tự khoanh vùng trên Excel")
        self.show_targets.setChecked(True)
        self.show_targets.toggled.connect(lambda _: self._sync_highlights())
        self.reveal_target = QPushButton("Về vùng đang hướng dẫn")
        self.reveal_target.clicked.connect(self._sync_highlights)

    def _build_answer_forms(self) -> None:
        """Hai ô trả lời (trong cửa sổ và nổi cạnh mascot) luôn giữ cùng nội dung."""
        self.answer_form = AnswerForm()
        floating_answer = self.mascot_window.answer_form
        for form in (self.answer_form, floating_answer):
            form.submitted.connect(self._submit_answer)
            form.continued.connect(self._confirm)
        self.answer_form.field.textEdited.connect(floating_answer.field.setText)
        floating_answer.field.textEdited.connect(self.answer_form.field.setText)

    def _build_navigation_buttons(self) -> QHBoxLayout:
        buttons = QHBoxLayout()
        actions = [("← Bước trước", self.session.back)]
        if not self.learner:
            actions += [("Bỏ qua bước →", self.session.skip), ("Làm lại từ đầu", self.session.restart)]
        for label, action in actions:
            button = QPushButton(label)
            button.clicked.connect(lambda _, act=action: self._navigate(act))
            buttons.addWidget(button)
        recheck = QPushButton("Chấm lại")
        recheck.clicked.connect(self.watcher.request_read)
        buttons.addWidget(recheck)
        return buttons

    def _place_on_screen(self) -> None:
        self.resize(WINDOW_WIDTH, 720)
        screen = QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.move(area.right() - WINDOW_WIDTH - MARGIN, area.top() + MARGIN)

    # ------------------------------------------------------------ nhận từ luồng giám sát
    def _on_opened(self, name: str) -> None:
        self.subheader.setText(pt.subheader_text(self.bundle, name, learner=self.learner))

    def _on_snapshot(self, snapshot: WorkbookSnapshot) -> None:
        was_ready = self.session.ready_to_confirm
        previous_entry_index = self.session.entry_guide_index
        evaluation = self.session.evaluate(snapshot)
        self.last = evaluation
        if self.session.guard_rotates and not evaluation.advanced:
            # Lượt sau đọc phần điều kiện bước đã xong kế tiếp (xoay vòng), không ép đọc ngay
            self.watcher.set_request(self.session.read_request(), read_now=False)
        self.recorder.note(evaluation)
        if evaluation.advanced:
            self._last_mascot_alert = ()
            self._last_gate = None
            self.guide_index = 0
            done = self.session.steps[evaluation.step_index]["title"]
            self.message = f"✓ Đạt bước {evaluation.step_index + 1}: {done}"
            if evaluation.gate is not None:
                self.message += f" — 🚩 {evaluation.gate.message}"
            self.watcher.set_request(self.session.read_request())
            self._sync()
            self.mascot_window.mascot.react("heart" if evaluation.finished else "delighted")
        elif evaluation.rewound_to is not None:
            self._last_mascot_alert = ()
            self.guide_index = 0
            step = self.session.steps[evaluation.rewound_to]
            number = evaluation.rewound_to + 1
            if evaluation.regressed:
                self.message = (
                    f"↩ Kết quả bước {number} ({step['title']}) vừa bị thay đổi: quay lại bước này"
                    " để làm lại, xong sẽ đi tiếp chỗ đang làm dở."
                )
            else:
                self.message = (
                    f"↩ Bảng đã quay về trước bước {number} ({step['title']}): làm lại từ bước này."
                )
            self.watcher.set_request(self.session.read_request())
            self._sync()
            self.mascot_window.mascot.react("surprised")
        else:
            gate = (self.session.gate, self.session.guide_start)
            if (
                was_ready != self.session.ready_to_confirm
                or previous_entry_index != self.session.entry_guide_index
                or gate != self._last_gate
            ):
                self._last_gate = gate
                self.guide_index = 0
                self._sync_highlights()
            self._render_status()
            self._sync_mascot_instruction()
            alert_parts = [*evaluation.deviation, *(str(v.result.code) for v in evaluation.global_violations)]
            if evaluation.feedback:
                alert_parts.append(str(evaluation.feedback["code"]))
            alert = tuple(alert_parts)
            if alert and alert != self._last_mascot_alert:
                self.mascot_window.mascot.react("surprised")
            self._last_mascot_alert = alert

    def _on_printed(self, job: Any) -> None:
        self.session.note_printed(job)
        self.watcher.request_read()

    def _on_list_separator(self, separator: str) -> None:
        """Excel dùng ";" giữa tham số (máy dùng dấu thập phân ","): mẫu công thức trong lời dẫn đổi theo."""
        if separator != self.session.list_separator:
            self.session.list_separator = separator
            self._sync()

    def _on_formula_typing(self, message: str) -> None:
        self.typing_message = message
        self._render_status()
        if message:
            self.mascot_window.mascot.react("surprised")

    def _on_formula_progress(self, guide_index: int, part: int, texts: list[str]) -> None:
        self.formula_progress = (guide_index, part, tuple(texts))
        self._render_guide()

    def _formula_parts(self) -> tuple[tuple[str, ...], int]:
        """Bước nhỏ của thao tác nhập công thức đang dẫn (rỗng khi thao tác đang hiện không phải nó)."""
        index, part, texts = self.formula_progress
        if index < 0 or index != self.guide_index or not self.session.guide():
            return (), -1
        return texts, part

    def _on_selection(self, epoch: int, sheet: str, address: str) -> None:
        if self.session.note_selection(epoch, sheet, address):
            self.watcher.request_read()

    def _on_dialog(self, epoch: int, dialog: str) -> None:
        if self.session.note_dialog(epoch, dialog):
            self.watcher.request_read()

    def _on_chain_selection(self, sheet: str, address: str) -> None:
        if self.session.note_chain_selection(sheet, address):
            self._chain_moved()

    def _on_chain_click(self, action: Any) -> None:
        if self.session.note_click(action):
            self._chain_moved()

    def _chain_moved(self) -> None:
        """Chuỗi thao tác của bước vừa tiến (hoặc gãy, lùi về lần chọn vùng): dẫn tiếp chỗ mới, chấm lại ngay
        để Red Flag "đã làm đủ chuỗi" đạt không phải chờ lượt đọc định kỳ."""
        self._sync_highlights()
        self.watcher.request_read()

    def _on_marks(self, revision: int, guide_index: int, waiting_sheet: str, marks: list[MarkRect]) -> None:
        if revision != self._visual_revision:
            return
        self._mascot_marks = marks
        if waiting_sheet != self._waiting_sheet or guide_index >= 0 and guide_index != self.guide_index:
            self._waiting_sheet = waiting_sheet
            self.guide_index = max(0, guide_index)
            self._render_guide()
        if self.overlay is not None:
            draw = self.show_targets.isChecked() or self.session.hint_level >= LOCATION_LEVEL
            self.overlay.show(marks if self._excel_or_tutor_active and draw else [])
        self._sync_mascot_visibility()

    def _on_foreground_changed(self, active: bool) -> None:
        self._excel_or_tutor_active = active
        if not active and self.overlay is not None:
            self.overlay.hide()
        self._sync_mascot_visibility()

    def _fatal(self, message: str) -> None:
        self.status.setText(f"<span style='color:#b42318'>{escape(message)}</span>")
        self._on_foreground_changed(False)
        if self.overlay is not None:
            self.overlay.hide()

    # ------------------------------------------------------------ thao tác của giảng viên
    def _navigate(self, action: Any) -> None:
        action()
        self._last_mascot_alert = ()
        self.message = ""
        self.last = None
        self.guide_index = 0
        self.watcher.set_request(self.session.read_request())
        self._sync()

    def _go(self, index: int) -> None:
        """Nhảy tới bước được bấm trong danh sách; bấm lại bước đang làm thì giữ nguyên tiến độ."""
        if index == self.session.index:
            self.steps.setCurrentRow(index)
            return
        self._navigate(lambda: self.session.go_to(index))

    def _on_idle_tick(self) -> None:
        # R2: Excel và cửa sổ gia sư đều không ở trước (giảng viên làm việc khác) thì không tự lên tiếng
        if self._excel_or_tutor_active:
            self._next_hint(self.session.tick)

    def _next_hint(self, ask: Any = None) -> None:
        """Xin thêm một cấp (bấm nút) hoặc `ask` = `session.tick` để tự lên cấp khi dừng đủ lâu."""
        show = self.show_targets.isChecked()
        previous_guide = self.session.guide() if self.session.guiding(show) else ()
        previous_level = self.session.hint_level
        (ask or self.session.next_hint)()
        if ask is not None and self.session.hint_level == previous_level:
            return
        if self.session.hint_level > previous_level:
            self.mascot_window.mascot.react("wink")
        self._render_hints()
        if previous_level != self.session.hint_level and self.session.hint_level >= LOCATION_LEVEL:
            guide = self.session.guide()
            if not guide or guide != previous_guide:
                self.guide_index = 0
                self._sync_highlights()
            else:
                self._render_guide()
        else:
            self._sync_mascot_instruction()

    def _sync_mascot_visibility(self) -> None:
        if not (self.isVisible() and not self.isMinimized() and self._excel_or_tutor_active):
            self.mascot_window.hide()
            self.answer_form.hide()
            return
        targets = []
        if self.overlay is not None:
            for mark in sorted(self._mascot_marks, key=pt.mascot_order):
                located = self.overlay.screen_rect(mark)
                if located is not None:
                    targets.append(located)
        answer_ready = self._answer_ready()
        self.mascot_window.set_answer_visible(answer_ready)
        floating = self.mascot_window.place_near(self, targets)
        self.mascot_window.setVisible(floating)
        self.answer_form.setVisible(answer_ready and not floating)

    def _select_mascot(self) -> None:
        character = str(self.mascot_selector.currentData())
        self.mascot_window.mascot.set_character(character)
        if self.settings is not None:
            self.settings.setValue("mascot/character", character)

    def _toggle_mascot_motion(self, enabled: bool) -> None:
        self.mascot_window.set_motion_enabled(enabled)
        if self.settings is not None:
            self.settings.setValue("mascot/motion_enabled", enabled)

    def _confirm(self) -> None:
        self.session.confirm()
        self.watcher.request_read()

    def _answer_ready(self) -> bool:
        guide = self.session.guide()
        return self.session.question is not None and (
            self.session.answer_correct
            or not self._waiting_sheet
            and (not guide or self.guide_index == len(guide) - 1)
        )

    def _submit_answer(self, answer: str) -> None:
        question = self.session.question
        if question is None or not self._answer_ready() or self.session.answer_correct:
            return
        self.session.submit_answer(answer)
        correct = self.session.answer_correct
        message = question["correct_message" if correct else "wrong_message"]
        for form in (self.answer_form, self.mascot_window.answer_form):
            form.show_result(correct, message)
        self.mascot_window.fit_content()
        self.mascot_window.mascot.react("delighted" if correct else "surprised")
        self._render_status()
        self._sync_mascot_visibility()

    # ------------------------------------------------------------ hiển thị
    def _sync(self) -> None:
        self.steps.clear()
        for number, step in enumerate(self.session.steps, start=1):
            mark = (
                "✓" if step["id"] in self.session.done else "▶" if number - 1 == self.session.index else " "
            )
            self.steps.addItem(QListWidgetItem(f"{mark}  {number}. {step['title']}"))
        if not self.session.finished:
            self.steps.setCurrentRow(self.session.index)
        title, task, confirmation = pt.task_html(self.session)
        self.step_title.setText(title)
        self.task.setText(task)
        self.confirm_instruction.setText(escape(confirmation))
        self.confirm_instruction.setVisible(bool(confirmation))
        self.confirm.setVisible(bool(confirmation))
        question = self.session.question
        prompt = question["prompt"] if question else ""
        for form in (self.answer_form, self.mascot_window.answer_form):
            form.set_question(prompt)
        self.hint_button.setEnabled(self.session.current_step is not None)
        self._render_hints()
        self._render_status()
        self._sync_highlights()

    def _render_status(self) -> None:
        evaluation = self.last
        self.confirm.setEnabled(self.session.ready_to_confirm)
        self.status.setText(
            pt.status_html(self.session, evaluation, self.message, confirm_shown=not self.confirm.isHidden())
        )
        violation = pt.violation_html(evaluation)
        self.violation.setVisible(violation is not None)
        if violation is not None:
            self.violation.setText(violation)
        feedback = pt.feedback_html(evaluation)
        if self.typing_message:
            feedback = f"✍ Gia sư: “{escape(self.typing_message)}”"
        self.feedback.setVisible(feedback is not None)
        if feedback is not None:
            self.feedback.setText(feedback)
        self._render_checks()

    def _render_hints(self) -> None:
        level = self.session.hint_level
        self.hints.setText(pt.hints_html(self.session))
        self.hint_button.setText(pt.hint_button_text(level))
        self.hint_button.setEnabled(not self.session.finished and level < MAX_HINT_LEVEL)

    def _render_checks(self) -> None:
        shown = self.show_checks.isChecked()
        self.checks.setVisible(shown)
        self.checks.setText(pt.checks_html(self.last) if shown else "")

    def _sync_highlights(self) -> None:
        """Cập nhật khung theo bước và cuộn tới vùng đầu tiên khi cần."""
        self.watcher.set_selection_watch(self.session.selection_epoch, self.session.selection_sheets)
        self.watcher.set_dialog_watch(
            self.session.selection_epoch, self.session.watched_dialogs, self.session.watches_printing
        )
        self.watcher.set_click_watch(self.session.chain is not None)
        show = self.show_targets.isChecked()
        detailed = self.session.hint_level == MAX_HINT_LEVEL
        highlights = self.session.highlights(show)
        if self.session.ready_to_confirm:
            highlights = [item for item in highlights if item.range]
        focus = None
        can_reveal = show or self.session.hint_level >= LOCATION_LEVEL
        if can_reveal:
            cells = [item for item in highlights if item.range]
            cells = [item for item in cells if item.role != "notice"]
            focus = next((item for item in cells if item.role != "source"), cells[0] if cells else None)
        entry_index = self.session.guide_active_index
        flagged = self.session.gate.flagged if self.session.gate else ()
        guide = (
            Guide(self.session.guide(), self.session.current_sheet, entry_index)
            if self.session.guiding(show) and not flagged
            else None
        )
        if flagged:
            # Red Flag: không dẫn lại từ đầu, đưa thẳng tới ô sai đầu tiên
            highlights, focus = list(flagged), flagged[0]
        if guide and can_reveal:
            target_index = entry_index if entry_index is not None else 0
            target = guide.items[target_index]
            if target.range:
                focus = Highlight(target.text, target.range, guide.sheet)
            if entry_index is not None:
                self.guide_index = entry_index
        if detailed and guide is None:
            highlights = [focus] if focus else []
        self._visual_revision = self.watcher.set_visuals(
            [] if guide else highlights, guide, focus, self._work_sheets(guide, flagged)
        )
        self.reveal_target.setEnabled(focus is not None)
        self._mascot_marks = []
        self._waiting_sheet = ""
        if self.overlay is not None:
            self.overlay.hide()
        self._render_guide()

    def _work_sheets(self, guide: Guide | None, flagged: Sequence[Highlight]) -> tuple[str, ...]:
        """Trang tính học viên được đứng khi làm bước (trang đầu: trang gia sư chỉ về khi họ mở trang khác).

        Đang dẫn từng thao tác: trang của chuỗi thao tác (chuỗi mở đầu bằng "mở trang tính" thì luồng
        giám sát tự chỉ tab của thao tác đó; chuỗi có "thêm trang tính" thì Excel tự mở trang vừa thêm, không
        chỉ về trang cũ). Không dẫn: trang các vùng của bước, ô sai của Red Flag trước."""
        if guide is not None:
            if guide.items[0].action == "select_sheet" or any(
                item.action == ADD_SHEET for item in guide.items
            ):
                return ()
            return (guide.sheet,)
        return tuple(
            dict.fromkeys([*(mark.sheet for mark in flagged if mark.sheet), *self.session.work_sheets])
        )

    def _sync_mascot_instruction(self) -> None:
        step = self.session.current_step
        total = len(self.session.steps)
        notice = (
            f"Mở trang tính {self._waiting_sheet} trong file {self._file_word}."
            if self._waiting_sheet
            else ""
        )
        self.sheet_notice.setText(escape(notice))
        self.sheet_notice.setVisible(bool(notice))
        if step is None:
            message = self.session.script.get("completion", {}).get("message", "Bạn đã làm xong mọi bước.")
            self.mascot_window.set_step(total, total, message, finished=True)
        else:
            lines = self._guide_lines()
            parts, part = self._formula_parts()
            if parts and 0 <= self.guide_index < len(lines):
                # Đang gõ công thức từng bước: nhân vật nói bước nhỏ đang làm
                lines = tuple(
                    f"{part + 1}/{len(parts)}. {parts[part]}" if i == self.guide_index else line
                    for i, line in enumerate(lines)
                )
            instruction, item = pt.mascot_instruction(
                self.session, self.last, lines, self.guide_index, notice
            )
            self.mascot_window.set_step(self.session.index + 1, total, instruction, guide_index=item)
        self._sync_mascot_visibility()

    def _guide_lines(self) -> tuple[str, ...]:
        if self.session.ready_to_confirm and self.session.entry_guide_index is None:
            return ()
        items = self.session.guide() if self.session.guiding(self.show_targets.isChecked()) else ()
        if items:
            return tuple(item.text for item in items)
        hint = self.session.hint(MAX_HINT_LEVEL) if self.session.hint_level == MAX_HINT_LEVEL else None
        return tuple(hint["actions"]) if hint else ()

    def _move_hint_action(self, delta: int) -> None:
        lines = self._guide_lines()
        if self.session.hint_level == MAX_HINT_LEVEL and not self.session.guide() and lines:
            self.guide_index = max(0, min(self.guide_index + delta, len(lines) - 1))
            self._render_guide()

    def _render_guide(self) -> None:
        self._sync_mascot_instruction()
        lines = self._guide_lines()
        detailed = self.session.hint_level == MAX_HINT_LEVEL
        self.guide.setVisible(bool(lines))
        manual = detailed and not self.session.guide() and bool(lines)
        self.guide_navigation.setVisible(manual)
        if not lines:
            return
        parts, part = self._formula_parts()
        body, index = pt.guide_html(
            self.session, lines, self.guide_index, manual=manual, parts=parts, part_index=part
        )
        if pt.shows_single_action(self.session):
            self.guide_previous.setEnabled(index > 0)
            self.guide_next.setEnabled(index < len(lines) - 1)
        self.guide.setText(body)

    def _send_record(self) -> None:
        if self._on_finish is None or not self.recorder.evaluated:
            return
        on_finish, self._on_finish = self._on_finish, None  # gửi một lần
        try:
            on_finish(self.recorder.payload())
        except Exception:  # noqa: BLE001 — mất mạng không được chặn việc đóng cửa sổ
            logger.warning("Không gửi được kết quả chạy thử lên máy chủ", exc_info=True)

    def closeEvent(self, event: QCloseEvent | None) -> None:  # noqa: N802 — tên do Qt quy định
        self._send_record()
        self.mascot_window.close()
        self.watcher.stop()
        self.watcher.wait(3000)
        if self.overlay is not None:
            self.overlay.hide()
        super().closeEvent(event)

    def showEvent(self, event: QShowEvent | None) -> None:  # noqa: N802 — tên do Qt quy định
        super().showEvent(event)
        self._sync_mascot_visibility()

    def hideEvent(self, event: QHideEvent | None) -> None:  # noqa: N802 — tên do Qt quy định
        self.mascot_window.hide()
        super().hideEvent(event)
