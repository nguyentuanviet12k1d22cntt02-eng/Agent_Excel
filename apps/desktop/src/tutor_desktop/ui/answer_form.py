"""Khung trả lời cho bước có câu hỏi trong kịch bản."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget


class AnswerForm(QWidget):
    """Gửi câu trả lời và cho học viên đọc phản hồi trước khi tiếp tục."""

    submitted = pyqtSignal(str)
    continued = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.prompt = QLabel()
        self.feedback = QLabel()
        for label in (self.prompt, self.feedback):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
        self.field = QLineEdit()
        self.field.setAccessibleName("Câu trả lời")
        self.field.setPlaceholderText("Nhập câu trả lời")
        self.field.setMaxLength(120)
        self.prompt.setBuddy(self.field)
        self.button = QPushButton("Kiểm tra")
        self.button.clicked.connect(self._send)
        self.field.returnPressed.connect(self._send)
        self.field.textChanged.connect(self._update_button)
        self._correct = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(6)
        for widget in (self.prompt, self.field, self.feedback, self.button):
            layout.addWidget(widget)
        self.set_question("")
        self.hide()

    def set_question(self, prompt: str) -> None:
        """Bắt đầu câu hỏi của bước mới."""
        self._correct = False
        self.prompt.setText(prompt)
        self.field.setReadOnly(False)
        self.field.clear()
        self.feedback.clear()
        self.feedback.hide()
        self.button.setText("Kiểm tra")
        self._update_button()

    def show_result(self, correct: bool, message: str) -> None:
        """Hiện lời giải thích và cho thử lại hoặc tiếp tục."""
        self._correct = correct
        self.feedback.setText(message)
        self.feedback.show()
        self.field.setReadOnly(correct)
        self.button.setText("Tiếp tục" if correct else "Thử lại")
        self._update_button()

    def _update_button(self) -> None:
        self.button.setEnabled(self._correct or bool(self.field.text().strip()))

    def _send(self) -> None:
        if self._correct:
            self.continued.emit()
        elif self.field.text().strip():
            self.submitted.emit(self.field.text())
            if not self._correct:
                self.field.selectAll()
