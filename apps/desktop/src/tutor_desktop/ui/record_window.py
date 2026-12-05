"""Cửa sổ ghi thao tác để soạn bước (T6.13).

Giảng viên làm mẫu trên file đề trong Excel; cửa sổ hiện các thao tác vừa nhận ra của bước đang ghi (xóa được
thao tác thừa). "Ghi nhận bước": lưu bản sao trạng thái file, dựng bước (khối dẫn theo thao tác, điều kiện
chấm theo thay đổi của bước; thêm trang tính rồi làm trên trang đó thành hai bước), cho xem lại tên bước, yêu
cầu, các khối của từng bước; "Lưu bước" thêm các bước vào cuối nhóm trang tính của chúng trong bản đang soạn
trên máy chủ (một lần lưu) rồi ghi bước tiếp theo từ trạng thái hiện tại.
"""

import logging
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from excel_core.authoring.record import (
    Action,
    RecordedStep,
    add_action,
    build_steps,
    describe,
    describe_block,
)
from excel_core.diff.workbook_diff import read_pair
from tutor_desktop.agent.record_draft import (
    append_step,
    block_id_maker,
    new_doc,
    next_step_id,
    step_count,
    step_id_maker,
)
from tutor_desktop.api_client.client import ApiClient, ApiError
from tutor_desktop.monitor.action_recorder import RecorderThread

logger = logging.getLogger(__name__)

type Json = dict[str, Any]

TITLE = "Ghi thao tác soạn bước"
HELP = (
    "Làm mẫu trên file đề trong Excel: bôi vùng, bấm nút trên Ribbon, thao tác trong hộp thoại, gõ công thức"
    " rồi kéo sao chép. Dùng chuột để bấm lệnh (phím tắt như Ctrl+B không được ghi). Xong một bước thì bấm"
    " Ghi nhận bước."
)


class StepBuilder(QThread):
    """Đọc hai trạng thái và dựng bước ngoài luồng giao diện (đọc file, so khác nhau mất vài giây)."""

    built = pyqtSignal(object)  # list[RecordedStep]
    failed = pyqtSignal(str)

    def __init__(self, job: Callable[[], list[RecordedStep]]) -> None:
        super().__init__()
        self._job = job

    def run(self) -> None:
        try:
            self.built.emit(self._job())
        except Exception as exc:  # noqa: BLE001 — báo lên cửa sổ, không làm sập ứng dụng
            logger.exception("Không dựng được bước")
            self.failed.emit(str(exc))


class StepPreviewDialog(QDialog):
    """Xem lại bước vừa dựng: sửa tên bước và lời yêu cầu, xem các khối và điều kiện trước khi lưu."""

    def __init__(
        self, recorded: RecordedStep, number: int, part: str = "", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Bước {number} vừa ghi{part}")
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Trang tính: {recorded.sheet}"))
        layout.addWidget(QLabel("Tên bước"))
        self.title = QLineEdit(recorded.step.get("title", ""))
        self.title.setMaxLength(120)
        layout.addWidget(self.title)
        layout.addWidget(QLabel("Yêu cầu cho học viên"))
        task = next((b for b in recorded.step["blocks"] if b["kind"] == "task"), {})
        self.text = QPlainTextEdit(task.get("text", ""))
        self.text.setFixedHeight(70)
        layout.addWidget(self.text)
        layout.addWidget(QLabel("Các khối của bước (thứ tự gia sư dẫn)"))
        blocks = QListWidget()
        blocks.addItems([describe_block(b) for b in recorded.step["blocks"] if b["kind"] != "task"])
        layout.addWidget(blocks)
        notes = []
        if recorded.criteria == 0:
            notes.append("Bước chưa có điều kiện chấm tự động: thêm khối Xác nhận hoặc Kiểm chứng trên Web.")
        notes += list(recorded.notes)
        notes += [f"Chưa soạn được: {item}" for item in recorded.skipped]
        if notes:
            warning = QLabel("\n".join(notes))
            warning.setWordWrap(True)
            warning.setStyleSheet("color: #9a3412;")
            layout.addWidget(warning)
        buttons = QDialogButtonBox()
        buttons.addButton("Lưu bước vào bản soạn", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Quay lại ghi tiếp", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def edited(self, step: Json) -> Json:
        title = self.title.text().strip() or step.get("title", "")
        text = self.text.toPlainText().strip()
        blocks = [
            {**b, "text": text or b.get("text", "")} if b["kind"] == "task" else b for b in step["blocks"]
        ]
        return {**step, "title": title, "blocks": blocks}


class RecordWindow(QWidget):
    def __init__(
        self,
        client: ApiClient,
        exercise: Mapping[str, Any],
        starter: Path,
        recorder: RecorderThread,
        folder: Path,
    ) -> None:
        super().__init__()
        self.client, self.exercise, self.recorder, self.folder = client, exercise, recorder, folder
        self.exercise_id = str(exercise["id"])
        self.before = starter
        self.actions: list[Action] = []
        self.sheets: list[str] = []
        self.saved = 0
        self._builder: StepBuilder | None = None
        self._pending_after: Path | None = None
        self.setWindowTitle(f"{TITLE} — {exercise.get('title', '')}")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.resize(420, 520)

        layout = QVBoxLayout(self)
        self.heading = QLabel()
        self.heading.setStyleSheet("font-weight: 600; font-size: 14px;")
        layout.addWidget(self.heading)
        hint = QLabel(HELP)
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.remove = QPushButton("Xóa thao tác đã chọn")
        self.remove.clicked.connect(self._remove_selected)
        self.clear = QPushButton("Xóa hết")
        self.clear.clicked.connect(self._clear)
        row.addWidget(self.remove)
        row.addWidget(self.clear)
        layout.addLayout(row)
        self.status = QLabel("Đang mở file đề trong Excel…")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        row = QHBoxLayout()
        self.record = QPushButton("Ghi nhận bước")
        self.record.setDefault(True)
        self.record.setEnabled(False)
        self.record.clicked.connect(self._capture)
        self.finish = QPushButton("Kết thúc")
        self.finish.clicked.connect(self.close)
        row.addWidget(self.record, 1)
        row.addWidget(self.finish)
        layout.addLayout(row)

        recorder.opened.connect(self._opened)
        recorder.action.connect(self._on_action)
        recorder.captured.connect(self._captured)
        recorder.capture_failed.connect(self._capture_failed)
        recorder.closed.connect(lambda: self._stopped("File đề đã đóng trong Excel: dừng ghi."))
        recorder.failed.connect(self._stopped)
        self._refresh()

    # ------------------------------------------------------------ thao tác đang ghi
    def _opened(self, sheets: list[str]) -> None:
        self.sheets = sheets
        self.record.setEnabled(True)
        self.status.setText("Đang ghi. Làm bước đầu tiên trên Excel.")
        self.recorder.request_selection()

    def _on_action(self, action: Action) -> None:
        if self._builder is not None:
            return  # đang dựng bước: thao tác lúc này thuộc bước sau, giảng viên làm lại sau khi lưu
        self.actions = add_action(self.actions, action)
        self._refresh()

    def _remove_selected(self) -> None:
        row = self.list.currentRow()
        if 0 <= row < len(self.actions):
            del self.actions[row]
            self._refresh()

    def _clear(self) -> None:
        self.actions = []
        self._refresh()
        self.status.setText(
            "Đã xóa danh sách thao tác. Thay đổi trên file vẫn còn: muốn bỏ thì Ctrl+Z trong Excel."
        )

    def _refresh(self) -> None:
        number = self.saved + 1
        self.heading.setText(f"Đang ghi bước {number} — đã lưu {self.saved} bước")
        current = self.list.currentRow()
        self.list.clear()
        self.list.addItems([f"{i}. {describe(a)}" for i, a in enumerate(self.actions, 1)])
        if 0 <= current < self.list.count():
            self.list.setCurrentRow(current)
        else:
            self.list.scrollToBottom()

    # ------------------------------------------------------------ ghi nhận bước
    def _capture(self) -> None:
        if not self.actions:
            self.status.setText("Chưa có thao tác nào trong bước này.")
            return
        stamp = datetime.now().strftime("%H%M%S")
        self._pending_after = self.folder / f"sau-buoc-{self.saved + 1}-{stamp}.xlsx"
        self._busy(True, "Đang lưu trạng thái file và dựng bước…")
        self.recorder.request_capture(self._pending_after)

    def _capture_failed(self, message: str) -> None:
        self._busy(False, message)

    def _captured(self, path: str) -> None:
        try:
            draft = self.client.script_draft(self.exercise_id)
        except ApiError as exc:
            self._busy(False, f"Không đọc được bản đang soạn: {exc}")
            return
        doc = self._doc(draft)
        if doc is None:
            return
        new_id, new_step_id = block_id_maker(doc), step_id_maker(doc)
        before, after, actions = self.before, Path(path), list(self.actions)
        default_sheet = self._default_sheet()

        def job() -> list[RecordedStep]:
            pair = read_pair(before, after)
            return build_steps(
                actions, *pair, new_step_id=new_step_id, new_id=new_id, default_sheet=default_sheet
            )

        self._builder = StepBuilder(job)
        self._builder.built.connect(self._built)
        self._builder.failed.connect(lambda message: self._busy(False, f"Không dựng được bước: {message}"))
        self._builder.finished.connect(self._builder_done)
        self._builder.start()

    def _builder_done(self) -> None:
        self._builder = None

    def _default_sheet(self) -> str:
        """Trang tính mặc định của bài (như Web), không có thì trang đang mở khi bắt đầu ghi."""
        return str(self.exercise.get("sheet_name") or (self.sheets[0] if self.sheets else "Sheet1"))

    def _doc(self, draft: Mapping[str, Any] | None) -> Json | None:
        if draft is None:
            title = str(self.exercise.get("title") or self.exercise.get("code") or "Bài tập")
            return new_doc(title, self._default_sheet())
        content = draft.get("content")
        if not isinstance(content, dict) or content.get("format") != "authoring/1":
            self._busy(
                False,
                "Bản đang soạn là kiểu cũ chưa chuyển được: mở trang soạn trên Web để chuyển hoặc bỏ bản đó.",
            )
            return None
        return content

    def _built(self, recorded: list[RecordedStep]) -> None:
        """Xem lại từng bước (thêm trang rồi làm trên trang đó ra hai bước); bỏ một bước thì chưa lưu gì."""
        edited: list[tuple[Json, str]] = []
        for index, item in enumerate(recorded):
            part = f" ({index + 1}/{len(recorded)})" if len(recorded) > 1 else ""
            dialog = StepPreviewDialog(item, self.saved + index + 1, part, self)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                self._busy(False, "Chưa lưu: ghi tiếp thao tác của bước này rồi bấm Ghi nhận bước.")
                return
            edited.append((dialog.edited(item.step), item.sheet))
        try:
            saved, steps = self._save(edited)
        except ApiError as exc:
            self._busy(False, f"Không lưu được bước: {exc}")
            return
        self.saved += len(steps)
        assert self._pending_after is not None
        self.before, self.actions = self._pending_after, []
        ids = {b["id"] for step in steps for b in step["blocks"]}
        errors = [
            i for i in saved.get("issues", []) if i.get("level") == "error" and i.get("block_id") in ids
        ]
        total = step_count(saved.get("content", {}))
        names = ", ".join(f"“{step['title']}”" for step in steps)
        criteria = sum(item.criteria for item in recorded)
        message = f"Đã lưu {names} ({criteria} điều kiện chấm). Bản soạn có {total} bước."
        if errors:
            message += " Còn lỗi cần sửa trên Web: " + "; ".join(str(e.get("message")) for e in errors[:3])
        self._busy(False, message + " Làm bước tiếp theo.")
        self.recorder.request_selection()

    def _save(self, recorded: list[tuple[Json, str]]) -> tuple[Mapping[str, Any], list[Json]]:
        """Đọc lại bản mới nhất rồi chèn các bước trong một lần lưu (Web có thể vừa lưu); bản trên máy chủ đổi
        giữa chừng thì thử lại. Trả về bản đã lưu và các bước đúng như đã chèn (mã có thể đã đổi)."""
        for attempt in range(2):
            draft = self.client.script_draft(self.exercise_id)
            doc = self._doc(draft)
            if doc is None:
                raise ApiError(422, "script_draft_format", "Bản đang soạn là kiểu cũ.")
            used = block_id_maker(doc)
            steps: list[Json] = []
            for step, sheet in recorded:
                existing = {
                    b.get("id")
                    for g in doc.get("groups", [])
                    for s in g.get("steps", [])
                    for b in s["blocks"]
                }
                blocks = [{**b, "id": used()} if b["id"] in existing else b for b in step["blocks"]]
                fresh = {**step, "blocks": blocks}
                if any(s.get("id") == step["id"] for g in doc.get("groups", []) for s in g.get("steps", [])):
                    fresh["id"] = next_step_id(doc)
                doc = append_step(doc, fresh, sheet)
                steps.append(fresh)
            token = draft.get("edit_token") if draft else None
            try:
                return self.client.save_script_draft(self.exercise_id, token, doc), steps
            except ApiError as exc:
                if exc.status != 409 or attempt:
                    raise
        raise AssertionError("không tới được")

    def _busy(self, busy: bool, message: str) -> None:
        self.record.setEnabled(not busy)
        self.remove.setEnabled(not busy)
        self.clear.setEnabled(not busy)
        self.status.setText(message)
        self._refresh()

    def _stopped(self, message: str) -> None:
        self.record.setEnabled(False)
        self.status.setText(message)

    def closeEvent(self, event: Any) -> None:  # noqa: N802 — tên do Qt quy định
        if self.actions:
            answer = QMessageBox.question(
                self,
                TITLE,
                "Bước đang ghi chưa được lưu. Vẫn kết thúc?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self.recorder.stop()
        self.recorder.wait(3000)
        event.accept()
