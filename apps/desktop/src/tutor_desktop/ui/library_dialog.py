"""Màn hình đầu của app: thư viện bài có gia sư hướng dẫn, mỗi bài một thẻ, không cần đăng nhập."""

from collections.abc import Callable

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from tutor_desktop.lesson_library import Lesson, LessonCatalog, LibraryError, search

ACCENT = "#1d6f42"  # xanh Excel
MUTED = "#5d6a63"
ERROR = "#b42318"
COLUMNS = 2
MAX_STEPS_SHOWN = 4

GUIDE = (
    "Chọn một bài và bấm <b>Bắt đầu</b>: Excel mở file đề, gia sư hiện bên phải màn hình và hướng dẫn "
    "từng bước."
)
EMPTY = "Thư viện chưa có bài nào. Khi giảng viên đưa bài lên, bấm Tải lại."
NO_MATCH = "Không có bài nào khớp với từ đang tìm."
OFFLINE = "Đang dùng danh sách bài đã lưu trên máy (không kết nối được Internet)."
LOADING = (
    "Đang tải danh sách bài… Lần mở đầu tiên trong ngày có thể mất tới 1 phút, vì máy chủ đang khởi động."
)

# Luồng tải còn chạy khi đã đóng màn hình (bấm Thoát lúc đang tải): giữ tham chiếu tới khi luồng xong
_unfinished: set[QThread] = set()


class _CatalogLoader(QThread):
    """Tải danh sách bài ngoài luồng giao diện: máy chủ đang ngủ thì cửa sổ vẫn hiện và không bị treo."""

    loaded = pyqtSignal(object)  # LessonCatalog hoặc LibraryError

    def __init__(self, load: Callable[[], LessonCatalog]) -> None:
        super().__init__()
        self._load = load

    def run(self) -> None:
        try:
            result: LessonCatalog | LibraryError = self._load()
        except LibraryError as exc:
            result = exc
        self.loaded.emit(result)


# Cùng nhãn với Web (apps/web/src/features/script-editor/wholeExercise.ts)
SKILL_LABELS = {
    "data_entry": "Nhập liệu",
    "cell_formatting": "Định dạng ô",
    "number_formatting": "Định dạng số",
    "sheet_structure": "Dòng, cột, trang tính",
    "page_setup": "Trang in",
    "formula_basics": "Công thức cơ bản",
    "function_math_stat": "Hàm toán học và thống kê",
    "function_logical": "Hàm logic",
    "function_text": "Hàm văn bản",
    "function_datetime": "Hàm ngày và giờ",
    "function_lookup": "Hàm tìm kiếm và tham chiếu",
    "sort": "Sắp xếp",
    "filter": "Lọc",
    "chart": "Biểu đồ",
}

STYLE = f"""
QFrame#card {{ background: white; border: 1px solid #d5ddd8; border-radius: 10px; }}
QFrame#card:hover {{ border-color: {ACCENT}; }}
QLabel#title {{ font-size: 13pt; font-weight: 600; color: #1f2a24; }}
QLabel#chip {{ background: #e7f2ec; color: {ACCENT}; border-radius: 8px; padding: 2px 8px; }}
QLabel#started {{ background: #fff4e5; color: #9a4b00; border-radius: 8px; padding: 2px 8px; }}
QPushButton#start {{
    background: {ACCENT}; color: white; border: none; border-radius: 6px; padding: 6px 18px; font-weight: 600;
}}
QPushButton#start:hover {{ background: #185c37; }}
QPushButton#restart {{ padding: 6px 12px; }}
"""


def steps_text(lesson: Lesson) -> str:
    shown = [f"{index}. {step}" for index, step in enumerate(lesson.steps[:MAX_STEPS_SHOWN], start=1)]
    if len(lesson.steps) > MAX_STEPS_SHOWN:
        shown.append(f"… và {len(lesson.steps) - MAX_STEPS_SHOWN} bước nữa")
    return "\n".join(shown)


class LessonCard(QFrame):
    def __init__(self, lesson: Lesson, started: bool, choose: Callable[[Lesson, bool], None]) -> None:
        super().__init__()
        self.lesson = lesson
        self.setObjectName("card")
        title = QLabel(lesson.title)
        title.setObjectName("title")
        title.setWordWrap(True)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        for text in (
            f"{len(lesson.steps)} bước",
            *(SKILL_LABELS.get(skill, skill) for skill in lesson.skills),
        ):
            chip = QLabel(text)
            chip.setObjectName("chip")
            chips.addWidget(chip)
        if started:
            badge = QLabel("Đang làm dở")
            badge.setObjectName("started")
            chips.addWidget(badge)
        chips.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.addWidget(title)
        layout.addLayout(chips)
        if lesson.summary:
            summary = QLabel(lesson.summary)
            summary.setWordWrap(True)
            layout.addWidget(summary)
        if lesson.steps:
            steps = QLabel(steps_text(lesson))
            steps.setStyleSheet(f"color: {MUTED}")
            steps.setWordWrap(True)
            layout.addWidget(steps)
        layout.addStretch(1)
        layout.addLayout(self._buttons(started, choose))

    def _buttons(self, started: bool, choose: Callable[[Lesson, bool], None]) -> QHBoxLayout:
        self.start_button = QPushButton("Làm tiếp" if started else "Bắt đầu")
        self.start_button.setObjectName("start")
        self.start_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_button.clicked.connect(lambda: choose(self.lesson, False))
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.restart_button: QPushButton | None = None
        if started:
            self.restart_button = QPushButton("Làm lại từ đầu")
            self.restart_button.setObjectName("restart")
            self.restart_button.clicked.connect(lambda: choose(self.lesson, True))
            buttons.addWidget(self.restart_button)
        buttons.addWidget(self.start_button)
        return buttons


class LibraryDialog(QDialog):
    """Chọn bài. Đóng bằng nút của một thẻ thì `chosen` là bài đó và `fresh` cho biết có làm lại từ đầu không;
    bấm Đăng nhập thì `login_requested`."""

    def __init__(
        self,
        load: Callable[[], LessonCatalog],
        in_progress: Callable[[str], bool],
        *,
        background: bool = True,
    ) -> None:
        super().__init__()
        self._load, self._in_progress, self._background = load, in_progress, background
        self._loader: _CatalogLoader | None = None
        self._notice, self._notice_is_error = "", False
        self._lessons: tuple[Lesson, ...] = ()
        self.chosen: Lesson | None = None
        self.fresh = False
        self.login_requested = False
        self.cards: list[LessonCard] = []
        self.setWindowTitle("Gia sư Excel")
        self.setStyleSheet(STYLE)
        self.resize(900, 680)
        heading = QLabel("Gia sư Excel")
        heading.setStyleSheet(f"font-size: 20pt; font-weight: 700; color: {ACCENT}")
        guide = QLabel(GUIDE)
        guide.setWordWrap(True)
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Tìm bài, ví dụ: hàm SUM")
        self.search_box.setClearButtonEnabled(True)
        self.search_box.setMinimumHeight(32)
        self.search_box.textChanged.connect(lambda _: self._fill())
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setSpacing(14)
        self._stretch_row = 0  # dòng trống cuối lưới nhận phần cao thừa, thẻ giữ chiều cao vừa nội dung
        for column in range(COLUMNS):
            self.grid.setColumnStretch(column, 1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(self.grid_host)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 14)
        layout.addWidget(heading)
        layout.addWidget(guide)
        layout.addWidget(self.search_box)
        layout.addWidget(self.message)
        layout.addWidget(scroll, 1)
        layout.addLayout(self._footer())
        self.reload()

    def _footer(self) -> QHBoxLayout:
        self.reload_button = reload_button = QPushButton("Tải lại")
        reload_button.clicked.connect(self.reload)
        login_button = QPushButton("Đăng nhập")
        login_button.setToolTip("Dành cho giảng viên và học viên lớp thực nghiệm (cần địa chỉ máy chủ)")
        login_button.setFlat(True)
        login_button.setStyleSheet(f"color: {MUTED}; text-decoration: underline")
        login_button.clicked.connect(self._request_login)
        quit_button = QPushButton("Thoát")
        quit_button.clicked.connect(self.reject)
        footer = QHBoxLayout()
        footer.addWidget(reload_button)
        footer.addWidget(login_button)
        footer.addStretch(1)
        footer.addWidget(quit_button)
        return footer

    def reload(self) -> None:
        """Tải lại danh sách: ở luồng riêng (`background`), hoặc ngay (test)."""
        if self._loader is not None:
            return
        if not self._background:
            try:
                result: LessonCatalog | LibraryError = self._load()
            except LibraryError as exc:
                result = exc
            self._apply(result)
            return
        self._show_message(LOADING)
        self.reload_button.setEnabled(False)
        self._loader = _CatalogLoader(self._load)
        self._loader.loaded.connect(self._apply)
        _unfinished.add(self._loader)
        self._loader.finished.connect(lambda loader=self._loader: _unfinished.discard(loader))
        self._loader.start()

    def _apply(self, result: object) -> None:
        self._loader = None
        self.reload_button.setEnabled(True)
        if isinstance(result, LessonCatalog):
            self._lessons = result.lessons
            self._notice, self._notice_is_error = (OFFLINE if result.offline else ""), False
        else:
            self._lessons = ()
            self._notice, self._notice_is_error = str(result), True
        self._fill()

    def done(self, result: int) -> None:
        if self._loader is not None:
            self._loader.loaded.disconnect(self._apply)  # đóng rồi thì bỏ kết quả tải
            self._loader = None
        super().done(result)

    def _fill(self) -> None:
        for card in self.cards:
            self.grid.removeWidget(card)
            card.deleteLater()
        lessons = search(self._lessons, self.search_box.text())
        self.cards = [LessonCard(lesson, self._in_progress(lesson.code), self._choose) for lesson in lessons]
        for index, card in enumerate(self.cards):
            self.grid.addWidget(card, index // COLUMNS, index % COLUMNS)
        self.grid.setRowStretch(self._stretch_row, 0)
        self._stretch_row = (len(self.cards) + COLUMNS - 1) // COLUMNS
        self.grid.setRowStretch(self._stretch_row, 1)
        if self._notice:
            self._show_message(self._notice, error=self._notice_is_error)
        elif not self._lessons:
            self._show_message(EMPTY)
        else:
            self._show_message("" if lessons else NO_MATCH)

    def _show_message(self, text: str, *, error: bool = False) -> None:
        self.message.setStyleSheet(f"color: {ERROR}" if error else f"color: {MUTED}")
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def _choose(self, lesson: Lesson, fresh: bool) -> None:
        if fresh:
            answer = QMessageBox.question(
                self,
                "Làm lại từ đầu",
                "Mở lại file đề mới để làm từ đầu? Bài đang làm được cất sang file khác, không bị xóa.",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.chosen, self.fresh = lesson, fresh
        self.accept()

    def _request_login(self) -> None:
        self.login_requested = True
        self.accept()
