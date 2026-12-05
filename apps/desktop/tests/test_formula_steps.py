"""Dẫn từng bước nhỏ khi gõ công thức (T7.7): tách mẫu công thức, theo chữ đang gõ trên thanh công thức."""

import pytest
from PyQt6.QtWidgets import QApplication

from tutor_desktop.agent.formula_steps import FormulaPart, current_part, formula_parts
from tutor_desktop.agent.guide import Guide, parse_guide
from tutor_desktop.monitor.watcher import ExcelWatcher

SHEET = "Bài 01"


def texts(formula: str, target: str = "F9", separator: str = ",") -> list[str]:
    return [part.text for part in formula_parts(formula, target, separator)]


def test_sum_is_split_into_select_open_drag_close_and_enter():
    parts = formula_parts("=SUM(C9:E9)", "F9")
    assert parts == (
        FormulaPart("Chọn ô F9"),
        FormulaPart("Gõ =SUM(", "=SUM("),
        FormulaPart("Bôi đen vùng C9:E9 (kéo chuột từ C9 tới E9)", "=SUM(C9:E9", "C9:E9"),
        FormulaPart("Gõ ) để đóng hàm SUM", "=SUM(C9:E9)"),
        FormulaPart("Bấm Enter để nhập công thức"),
    )


def test_separators_follow_the_machine_and_absolute_ranges_ask_for_f4():
    assert texts("=VLOOKUP(B2;$H$2:$I$10;2;0)", "C2", ";") == [
        "Chọn ô C2",
        "Gõ =VLOOKUP(",
        "Bấm vào ô B2",
        "Gõ dấu phân cách ; để sang tham số tiếp theo",
        "Bôi đen vùng H2:I10 (kéo chuột từ H2 tới I10) rồi bấm F4 để cố định thành $H$2:$I$10",
        "Gõ dấu phân cách ; để sang tham số tiếp theo",
        "Gõ 2",
        "Gõ dấu phân cách ; để sang tham số tiếp theo",
        "Gõ 0",
        "Gõ ) để đóng hàm VLOOKUP",
        "Bấm Enter để nhập công thức",
    ]


def test_nested_calls_conditions_and_text_values():
    assert texts('=IF(AND(B2>=5,C2>=5),"Đạt","Trượt")', "D2")[1:9] == [
        "Gõ =IF(",
        "Gõ AND( để mở hàm con AND",
        "Bấm vào ô B2",
        "Gõ >=5",
        "Gõ dấu phân cách , để sang tham số tiếp theo",
        "Bấm vào ô C2",
        "Gõ >=5",
        "Gõ ) để đóng hàm AND",
    ]
    assert texts('=IF(AND(B2>=5,C2>=5),"Đạt","Trượt")', "D2")[10] == 'Gõ "Đạt"'


@pytest.mark.parametrize(
    ("formula", "expected"),
    [
        ("=B12+1", ["Chọn ô F9", "Gõ dấu = rồi bấm vào ô B12", "Gõ +1", "Bấm Enter để nhập công thức"]),
        (
            "=A1+SUM('Bài 02'!C1:C5)",
            [
                "Chọn ô F9",
                "Gõ dấu = rồi bấm vào ô A1",
                "Gõ +",
                "Gõ SUM(",  # không phải hàm con: nằm ngoài mọi ngoặc
                "Bôi đen vùng trang Bài 02, C1:C5 (kéo chuột từ C1 tới C5)",
                "Gõ ) để đóng hàm SUM",
                "Bấm Enter để nhập công thức",
            ],
        ),
        ("=ROUND(A1*1,5;2)", None),  # máy dùng ";": "1,5" là số thập phân, không phải dấu phân cách
    ],
)
def test_formulas_without_a_leading_function(formula: str, expected: list[str] | None):
    if expected is None:
        assert texts(formula, separator=";")[3:5] == [
            "Gõ *1,5",
            "Gõ dấu phân cách ; để sang tham số tiếp theo",
        ]
    else:
        assert texts(formula) == expected


def test_whole_range_targets_end_with_ctrl_enter_and_bad_formulas_have_no_parts():
    parts = texts("=C4*D4", "E4:E9")
    assert parts[0] == "Bôi đen vùng E4:E9 (ô đầu E4 sẽ nhận chữ gõ)"
    assert parts[-1] == "Bấm Ctrl+Enter để nhập cho cả vùng"
    assert formula_parts("SUM(", "F9") == ()


@pytest.mark.parametrize(
    ("typed", "at_cell", "expected"),
    [
        ("=SUM(", False, 0),  # chưa đứng ở ô nhận công thức
        (None, True, 1),  # không đọc được thanh công thức: bắt đầu từ gõ =SUM(
        ("", True, 1),
        ("=su", True, 1),  # đang gõ dở tên hàm
        ("=sum(", True, 2),  # chữ thường vẫn được
        ("=SUM(C9", True, 2),  # đang kéo chuột, mới tới C9
        ("=SUM( C9:E9", True, 3),
        ("=SUM($C$9:$E$9", True, 3),  # thừa $ không chặn (thiếu $ do nhắc lỗi riêng)
        ("=SUM(C9:E9)", True, 4),  # gõ đủ: bấm Enter
        ("=AVERAGE(", True, 1),  # gõ sai hàm: đứng ở bước đó, nhắc lỗi riêng
    ],
)
def test_current_part_follows_the_typed_text(typed: str | None, at_cell: bool, expected: int):
    assert current_part(formula_parts("=SUM(C9:E9)", "F9"), typed, at_cell) == expected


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
