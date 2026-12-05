"""Dẫn từng bước nhỏ khi gõ công thức (T7.7) trên Excel: khung và nhãn theo chữ trên thanh công thức.

Cách tách công thức thành bước nhỏ: `packages/excel_core/tests/test_formula_steps.py`."""

import pytest
from PyQt6.QtWidgets import QApplication

from tutor_desktop.agent.guide import Guide, parse_guide
from tutor_desktop.monitor.watcher import ExcelWatcher

SHEET = "Bài 01"


class FormulaLink:
    """Excel giả: ô đang chọn, khung các ô/vùng, chữ trên thanh công thức; `busy` thì mọi lệnh COM bị từ chối
    (học viên đang gõ trong ô)."""

    def __init__(self) -> None:
        self.active = "F9"
        self.typed = ""
        self.busy = False

    def _com(self) -> None:
        if self.busy:
            raise AssertionError("Excel đang sửa ô: không được gọi COM")

    def cell_rect(self, address: str, _sheet: str) -> tuple[int, int, int, int]:
        self._com()
        return {"F9": (500, 90, 560, 110), "C9:E9": (200, 90, 440, 110)}[address]

    def active_cell(self, _sheet: str) -> str:
        self._com()
        return self.active

    def has_formula(self, _address: str, _sheet: str) -> bool:
        self._com()
        return False

    def selection(self, _sheet: str) -> str:
        self._com()
        return f"${self.active[0]}${self.active[1:]}"

    def ui_target(self, _control: str, _tab: str | None) -> None:
        return None

    def formula_bar_text(self) -> str:
        return self.typed


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # type: ignore[return-value]


def guide_for(stepwise: bool = True) -> Guide:
    item = {"action": "enter_formula", "range": "F9", "formula": "=SUM(C9:E9)", "text": "Gõ =SUM(C9:E9)."}
    if not stepwise:
        item["stepwise"] = False  # type: ignore[assignment]
    return Guide(parse_guide({"guide": [item]}), SHEET)


def test_watcher_moves_the_frame_and_label_with_the_typing_even_while_excel_is_busy(app: QApplication):
    watcher, link = ExcelWatcher(SHEET), FormulaLink()
    progress: list[tuple[int, int, list[str]]] = []
    watcher.formula_progress.connect(lambda *args: progress.append(args))
    guide = guide_for()

    link.active = "A1"
    (mark,) = watcher._guide_marks(link, guide, busy=False)  # type: ignore[arg-type]
    assert (mark.rect, mark.label) == ((500, 90, 560, 110), "1/1 · 1/5. Chọn ô F9")

    link.active = "F9"
    (mark,) = watcher._guide_marks(link, guide, busy=False)  # type: ignore[arg-type]
    assert mark.label == "1/1 · 2/5. Gõ =SUM("

    # Đang gõ trong ô: Excel từ chối COM, khung lấy theo vị trí đã đọc, bước theo thanh công thức
    link.busy, link.typed = True, "=SUM("
    (mark,) = watcher._guide_marks(link, guide, busy=True)  # type: ignore[arg-type]
    assert (mark.rect, mark.label) == (
        (200, 90, 440, 110),
        "1/1 · 3/5. Bôi đen vùng C9:E9 (kéo chuột từ C9 tới E9)",
    )
    link.typed = "=SUM(C9:E9"
    (mark,) = watcher._guide_marks(link, guide, busy=True)  # type: ignore[arg-type]
    assert (mark.rect, mark.label) == ((500, 90, 560, 110), "1/1 · 4/5. Gõ ) để đóng hàm SUM")
    link.typed = "=SUM(C9:E9)"
    (mark,) = watcher._guide_marks(link, guide, busy=True)  # type: ignore[arg-type]
    assert mark.label == "1/1 · 5/5. Bấm Enter để nhập công thức"
    assert [(index, part) for index, part, _ in progress] == [(0, 0), (0, 1), (0, 2), (0, 3), (0, 4)]
    assert progress[-1][2][2] == "Bôi đen vùng C9:E9 (kéo chuột từ C9 tới E9)"


def test_stepwise_can_be_turned_off_per_item(app: QApplication):
    watcher, link = ExcelWatcher(SHEET), FormulaLink()
    (mark,) = watcher._guide_marks(link, guide_for(stepwise=False), busy=False)  # type: ignore[arg-type]
    assert mark.label == "1/1. Gõ =SUM(C9:E9)."
    assert guide_for().items[0].stepwise and not guide_for(stepwise=False).items[0].stepwise


def test_argument_notes_are_shown_next_to_the_sub_step_being_typed(app: QApplication):
    item = {
        "action": "enter_formula",
        "range": "C2",
        "formula": "=ROUND(B2*1.5,2)",
        "notes": {"B2": "giá gốc", "*1.5": "nhân hệ số", "2": "  ", "x": 3},
        "text": "Gõ.",
    }
    (parsed,) = parse_guide({"guide": [item]}, ";")
    assert parsed.notes == (("B2", "giá gốc"), ("*1.5", "nhân hệ số"))  # lời trống, khóa lạ bị bỏ
    watcher, link = ExcelWatcher(SHEET), FormulaLink()
    watcher._separator = ";"  # Excel của học viên dùng dấu ;
    link.active = "C2"
    link.cell_rect = lambda _address, _sheet: (0, 0, 10, 10)  # type: ignore[method-assign]
    link.typed = "=ROUND("
    (mark,) = watcher._guide_marks(link, Guide((parsed,), SHEET), busy=False)  # type: ignore[arg-type]
    assert mark.label == "1/1 · 3/8. Bấm vào ô B2 — giá gốc"
