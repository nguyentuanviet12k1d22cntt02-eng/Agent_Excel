"""Dẫn từng thao tác trên Excel (step.guide): chỗ đang dẫn theo vùng chọn và menu đang mở, tự quay lui khi
lệch; phiên chạy thử kịch bản theo quy trình báo bấm nhầm lệnh và lùi bước khi hoàn tác (không cần Excel).

Đã chạy thật trên Excel (bài 06): mở file → 1/4 khoanh tiêu đề cột D→F; chọn D→F → 2/4 nút Format; mở menu →
3/4 Hide & Unhide; mở menu con → 4/4 Unhide Columns; đóng menu → về 2/4; chỉ chọn cột D → về 1/4.
"""

import os
from pathlib import Path
from typing import Any

import openpyxl
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from excel_core.readers import read_workbook  # noqa: E402
from excel_core.snapshot import PropertyGroup, RangeRequest, ReadRequest, same_sheet  # noqa: E402
from tutor_desktop.agent.guide import (  # noqa: E402
    UNSUPPORTED,
    UNSUPPORTED_NOTE,
    Guide,
    GuideItem,
    fresh_sheet,
    has_sheet,
    parse_guide,
    position,
    selected_lines,
)
from tutor_desktop.agent.preview_session import Highlight, PreviewSession  # noqa: E402
from tutor_desktop.monitor.watcher import ExcelWatcher  # noqa: E402

SHEET = "S"
GUIDE = [
    {"action": "select", "axis": "cols", "lines": ["D", "E", "F"], "text": "Kéo chọn tiêu đề cột D → F"},
    {"action": "click", "control": "FormatCellsMenu", "tab": "TabHome", "text": "Bấm nút Format"},
    {"action": "click", "control": "HideUnhideMenu", "text": "Trỏ vào Hide & Unhide"},
    {"action": "click", "control": "ColumnsUnhide", "text": "Chọn Unhide Columns"},
]


def test_selected_lines_reads_whole_columns_cells_and_several_areas():
    assert selected_lines("$D:$F", "cols") == {"D", "E", "F"}
    assert selected_lines("$D$5:$F$9", "cols") == {"D", "E", "F"}
    assert selected_lines("$D:$E,$H:$H", "cols") == {"D", "E", "H"}
    assert selected_lines("$5:$7", "rows") == {"5", "6", "7"}
    assert selected_lines("$5:$7", "cols") == {"*"}  # chọn cả dòng: phủ mọi cột, không khớp bước chọn cột


def test_parse_guide_keeps_valid_items_as_they_are():
    items = parse_guide({"guide": GUIDE})
    assert [item.action for item in items] == ["select", "click", "click", "click"]
    assert items[0].lines == ("D", "E", "F")


@pytest.mark.parametrize(
    "item",
    [
        {"action": "select", "text": "Chọn", "lines": ["D"]},  # thiếu trục
        {"action": "select", "text": "Chọn", "axis": "rows", "lines": ["D"]},  # dòng phải là số
        {"action": "select", "text": "Chọn", "axis": "rows", "lines": ["0"]},
        {"action": "select", "text": "Chọn", "axis": "cols", "lines": ["XFE"]},  # vượt cột cuối XFD
        {"action": "select", "text": "Chọn", "axis": "cols", "lines": "D"},
        {"action": "select_cells", "text": "Chọn", "range": "Z0"},
        {"action": "select_cells", "text": "Chọn"},
        {"action": "select_sheet", "text": "Mở trang", "sheet": " "},
        {"action": "click", "text": "Bấm", "control": "1Nut"},
        {"action": "enter_formula", "text": "Gõ =SUM(C9:E9)", "range": "F9"},  # loại thao tác chưa biết
        {"action": "click", "control": "Bold"},  # thiếu lời dẫn
        "không phải đối tượng",
    ],
)
def test_parse_guide_turns_malformed_items_into_unsupported_placeholders(item: Any):
    # PH-12: mục hỏng không làm sập luồng giám sát; giữ đúng vị trí để checkpoints[].after vẫn đếm đúng
    first, bad, last = parse_guide({"guide": [GUIDE[1], item, GUIDE[3]]})
    assert (first.control, last.control) == ("FormatCellsMenu", "ColumnsUnhide")
    assert bad.action == UNSUPPORTED
    assert bad.text.endswith(UNSUPPORTED_NOTE)


def test_unsupported_item_keeps_its_text_for_the_tutor_window():
    (item,) = parse_guide({"guide": [{"action": "enter_formula", "text": "Gõ =SUM(C9:E9)", "range": "F9"}]})
    assert item.text == f"Gõ =SUM(C9:E9) {UNSUPPORTED_NOTE}"


def test_position_skips_unsupported_items_when_looking_for_the_button_on_screen():
    items = parse_guide({"guide": [GUIDE[0], {"action": "dialog", "text": "Chọn tab Number"}, GUIDE[1]]})
    assert position(items, True, lambda i: i == 2) == 2


def test_position_goes_forward_with_the_screen_and_back_when_it_changes():
    items = parse_guide({"guide": GUIDE})

    def at(selected: bool, shown: set[int]) -> int:
        return position(items, selected, lambda i: i in shown)

    assert at(False, {1, 2, 3}) == 0  # chưa chọn đúng vùng: dù menu đang mở vẫn dẫn chọn vùng trước
    assert at(True, {1}) == 1  # chọn xong: chỉ nút Format
    assert at(True, {1, 2}) == 2  # menu Format mở: chỉ Hide & Unhide
    assert at(True, {1, 2, 3}) == 3  # menu con mở: chỉ Unhide Columns
    assert at(True, set()) == 1  # nút chưa hiện (đang ở thẻ khác): vẫn ở bước bấm nút (khung chỉ vào thẻ)


def test_position_stays_in_first_select_click_pair_when_later_buttons_are_also_visible():
    """Nhiều cặp chọn → bấm trong một guide (gộp B16:B17, C16:C17, rồi ngắt dòng): nút của cặp cuối cũng hiện
    trên Ribbon, nhưng vùng đầu vừa chọn xong thì phải dẫn bấm nút của cặp đầu, không nhảy tới cuối."""
    items = parse_guide(
        {
            "guide": [
                {"action": "select_cells", "range": "B16:B17", "text": "Bôi 2 ô"},
                {"action": "click", "control": "MergeCenter", "tab": "TabHome", "text": "Bấm Gộp"},
                {"action": "select_cells", "range": "C16:C17", "text": "Bôi 2 ô"},
                {"action": "click", "control": "MergeCenter", "tab": "TabHome", "text": "Bấm Gộp"},
                {"action": "select_cells", "range": "C16", "text": "Chọn C16"},
                {"action": "click", "control": "WrapText", "tab": "TabHome", "text": "Bấm Ngắt dòng"},
            ]
        }
    )
    everything = {1, 3, 5}
    assert position(items, False, lambda i: i in everything) == 0
    assert position(items, True, lambda i: i in everything) == 1
    assert position(items, True, lambda i: False) == 1


class FakeLink:
    """Excel giả cho luồng giám sát: vùng chọn, tiêu đề cột, nút/mục menu đang hiện."""

    def __init__(self) -> None:
        self.address = "$A$1"
        self.open: set[str] = {"FormatCellsMenu"}

    def selection(self, _sheet: str) -> str:
        return self.address

    def header_rect(self, names: tuple[str, ...]) -> tuple[int, int, int, int]:
        assert names == ("D", "E", "F")
        return 100, 10, 300, 30

    def ui_target(self, control: str, _tab: str | None) -> tuple[tuple[int, int, int, int], str] | None:
        return ((400, 10, 480, 40), "control") if control in self.open else None


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # type: ignore[return-value]


def test_watcher_marks_only_the_current_place_and_reports_moves(app: QApplication):
    watcher = ExcelWatcher(Path("bai-06.xlsx"))
    moves: list[int] = []
    watcher.guide_moved.connect(moves.append)
    link, guide = FakeLink(), Guide(parse_guide({"guide": GUIDE}), SHEET)

    (mark,) = watcher._guide_marks(link, guide, busy=False)  # type: ignore[arg-type]
    assert (mark.rect, mark.label) == ((100, 10, 300, 30), "1/4. Kéo chọn tiêu đề cột D → F")
    link.address = "$D:$F"
    link.open |= {"HideUnhideMenu"}
    (mark,) = watcher._guide_marks(link, guide, busy=False)  # type: ignore[arg-type]
    assert mark.label == "3/4. Trỏ vào Hide & Unhide"
    link.address = "$A$1"  # Excel bận: dùng vùng chọn đọc lần trước ($D:$F)
    (mark,) = watcher._guide_marks(link, guide, busy=True)  # type: ignore[arg-type]
    assert mark.label.startswith("3/4")
    link.open = {"FormatCellsMenu"}
    watcher._guide_marks(link, guide, busy=False)  # type: ignore[arg-type]
    assert moves == [0, 2, 0]  # bỏ chọn vùng: quay về bước chọn


def test_open_tab_without_the_button_is_not_asked_to_be_opened_again(app: QApplication):
    """Thẻ Home đang mở mà không nhận ra nút: bảo tìm trong thẻ, không bảo "mở thẻ" (học viên bấm mãi mà lời
    dẫn không đổi). Mục menu chưa có tên trong danh mục: menu mở rồi thì dẫn sang mục đó."""

    class RibbonLink(FakeLink):
        kinds = {"InsertCellstMenu": "missing", "SheetColumnsInsert": "missing"}

        def ui_target(self, control: str, _tab: str | None):
            return (10, 10, 60, 30), self.kinds[control]

    watcher, link = ExcelWatcher(Path("ud-nhan-su.xlsx")), RibbonLink()
    link.address = "$D:$F"
    items = (
        parse_guide({"guide": GUIDE})[0],
        GuideItem("click", "Bấm mũi tên ở nút Insert.", control="InsertCellstMenu", tab="TabHome"),
        GuideItem("click", "Chọn Insert Sheet Columns.", control="SheetColumnsInsert", tab="TabHome"),
    )
    (mark,) = watcher._guide_marks(link, Guide(items, SHEET), busy=False)  # type: ignore[arg-type]
    assert mark.label == "2/3. Tìm trong thẻ đang mở này: Bấm mũi tên ở nút Insert."
    link.kinds = {"InsertCellstMenu": "control", "SheetColumnsInsert": "open_menu"}
    (mark,) = watcher._guide_marks(link, Guide(items, SHEET), busy=False)  # type: ignore[arg-type]
    assert mark.label == "3/3. Chọn trong menu đang mở: Chọn Insert Sheet Columns."


def test_verified_format_overlays_entry_cells_even_if_menu_is_closed(app: QApplication):
    class EntryLink(FakeLink):
        def cell_rect(self, address: str, sheet: str) -> tuple[int, int, int, int]:
            assert (address, sheet) == ("E7:E10", SHEET)
            return 100, 40, 260, 140

    watcher = ExcelWatcher(Path("bai-09.xlsx"))
    items = (
        GuideItem("select_cells", "Chọn vùng định dạng.", range="E7:E10"),
        GuideItem("click", "Mở Định dạng số.", control="NumberFormatGallery"),
        GuideItem("click", "Chọn Số.", control="NumberFormatNumber"),
        GuideItem("select_cells", "Nhập dữ liệu.", range="E7:E10"),
    )
    link = EntryLink()
    (mark,) = watcher._guide_marks(link, Guide(items, SHEET, active_index=3), busy=False)  # type: ignore[arg-type]
    assert (mark.label, mark.rect) == ("4/4. Nhập dữ liệu.", (100, 40, 260, 140))


def test_unmerge_guide_moves_to_the_menu_item_and_back_when_closed(app: QApplication):
    watcher = ExcelWatcher(Path("bai-07.xlsx"))
    link = FakeLink()
    link.address = "$B$20:$E$20"
    link.open = {"MergeCenterMenu_Dropdown"}
    guide = Guide(
        (
            GuideItem("select_cells", "Chọn ô đang gộp.", range="B20:E20"),
            GuideItem("click", "Mở menu Gộp ô.", control="MergeCenterMenu_Dropdown"),
            GuideItem("click", "Bấm Unmerge Cells.", control="UnmergeCells"),
        ),
        SHEET,
    )
    (arrow,) = watcher._guide_marks(link, guide, busy=False)  # type: ignore[arg-type]
    assert arrow.role == "location" and arrow.label.startswith("2/3.")

    link.open.add("UnmergeCells")
    (item,) = watcher._guide_marks(link, guide, busy=False)  # type: ignore[arg-type]
    assert item.role == "menu" and item.label == "3/3. Bấm Unmerge Cells."

    link.open.remove("UnmergeCells")
    assert watcher._guide_marks(link, guide, busy=False) == [arrow]  # type: ignore[arg-type]


# ---------------------------------------------------------------- phiên chạy thử: bấm nhầm lệnh, hoàn tác
def build(path: Path, gap: int, hidden: tuple[str, ...] = ()) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = SHEET
    ws["B2"] = "DANH SÁCH HÀNG"
    rows = (("Mã hàng", "Tên hàng", "Số lượng", "Đơn giá"), ("A01", "Bút", 10, 5000))
    for row, values in enumerate(rows, start=4):
        for index, value in enumerate(values):
            ws.cell(row, 2 + index + (gap if index >= 2 else 0), value)
    for column in hidden:
        ws.column_dimensions[column].hidden = True
    wb.save(path)
    return path


def literal(address: str, value: str) -> dict[str, Any]:
    return {"type": "value_equals", "range": address, "expected": {"from": "literal", "value": value}}


def proc_step(step_id: str, operation: dict[str, Any], checks: list[dict[str, Any]]) -> dict[str, Any]:
    hints = [{"level": n, "text": "Gợi ý."} for n in range(1, 5)]
    return {
        "id": step_id,
        "title": step_id,
        "task": "Làm.",
        "targets": {"cells": [{"range": "D4", "role": "target"}]},
        "operation": operation,
        "checks": checks,
        "hints": hints,
        "guide": GUIDE,
    }


SCRIPT = {
    "schema_version": "1",
    "exercise": {"id": "quy-trinh", "title": "Cột", "sheet": SHEET},
    "steps": [
        proc_step(
            "hien_e",
            {"action": "unhide", "axis": "cols", "lines": ["E"]},
            [{"type": "row_col_hidden", "cols": "E", "hidden": False}],
        ),
        proc_step(
            "xoa_d_e",
            {"action": "delete", "axis": "cols", "lines": ["D", "E"]},
            [literal("C4", "Tên hàng"), literal("D4", "Số lượng")],
        ),
    ],
}
BOX = ReadRequest((RangeRequest(SHEET, "A1:H6", frozenset({PropertyGroup.VALUES, PropertyGroup.STRUCTURE})),))


def test_wrong_command_is_reported_and_undo_goes_back_a_step(tmp_path: Path):
    starter = build(tmp_path / "de.xlsx", gap=2, hidden=("E",))
    session = PreviewSession(SCRIPT, {}, read_workbook(starter, BOX))
    assert session.layout_boxes and session.guide()[0] == GuideItem(
        "select", "Kéo chọn tiêu đề cột D → F", "cols", ("D", "E", "F")
    )
    assert session.guiding(show_targets=True) and not session.guiding()

    def evaluate(path: Path) -> Any:
        return session.evaluate(read_workbook(path, BOX))

    wrong = evaluate(
        build(tmp_path / "an-nham.xlsx", gap=2, hidden=("D", "E", "F"))
    )  # Hide Columns thay Unhide
    assert wrong.deviation == ("cột D đang bị ẩn", "cột F đang bị ẩn") and session.index == 0
    assert evaluate(build(tmp_path / "hien-e.xlsx", gap=2)).advanced  # làm lại đúng: qua bước 1
    undone = evaluate(starter)  # Ctrl+Z: cột E ẩn lại như lúc bắt đầu bước 1
    assert undone.rewound_to == 0 and session.index == 0 and "hien_e" not in session.done


def test_menu_items_used_by_generated_guides_are_in_the_catalog():
    from tutor_desktop.monitor.excel_link import MENU_ITEMS, menu_name  # noqa: PLC0415

    # Mã backend ghi vào step.guide (tutor_backend/ai/procedure.py, _CLICKS) cho mục trong menu thả xuống
    used = {"HideUnhideMenu", "ColumnsHide", "ColumnsUnhide", "RowsHide", "RowsUnhide", "ColumnWidth"}
    used |= {"RowHeight", "SheetColumnsInsert", "SheetRowsInsert", "SheetColumnsDelete", "SheetRowsDelete"}
    assert used <= MENU_ITEMS.keys()
    assert menu_name("Column Width...") == menu_name("column width") == "column width"


def test_menu_closing_while_the_tutor_looks_does_not_stop_the_watcher(app: QApplication):
    """Bấm Unhide Columns: menu đóng đúng lúc gia sư đang duyệt các mục, UIA báo COMError 0x80040201."""
    import _ctypes  # noqa: PLC0415

    class ClosingMenu(FakeLink):
        def ui_target(self, control: str, _tab: str | None) -> Any:
            raise _ctypes.COMError(-2147220991, "An event was unable to invoke any of the subscribers", None)

        def is_foreground(self, _pid: int) -> bool:
            return True

        def is_busy(self) -> bool:
            return False

    watcher = ExcelWatcher(Path("bai-06.xlsx"))
    link = ClosingMenu()
    link.address = "$D:$F"
    guide = Guide(parse_guide({"guide": GUIDE}), SHEET)
    assert watcher._marks(link, [], guide) == []  # type: ignore[arg-type]  # bỏ nhịp này, không ném lỗi


def test_non_adjacent_columns_get_one_box_per_block(app: QApplication):
    """Bước xóa D, E, H: hai khung D–E và H, không một khung trùm D→H (cả F, G) như trước."""
    from tutor_desktop.agent.guide import line_blocks  # noqa: PLC0415

    delete = [
        {"action": "select", "axis": "cols", "lines": ["D", "E", "H"], "text": "Chọn D → E, giữ Ctrl chọn H"},
        {
            "action": "click",
            "control": "TableDeleteRowsAndColumnsMenu_Dropdown",
            "tab": "TabHome",
            "text": "▾",
        },
    ]
    items = parse_guide({"guide": delete})
    assert line_blocks(items[0]) == [("D", "E"), ("H",)]
    assert line_blocks(GuideItem("select", "", "rows", ("12", "10", "11", "15"))) == [
        ("10", "11", "12"),
        ("15",),
    ]

    class Headers(FakeLink):
        def header_rect(self, names: tuple[str, ...]) -> tuple[int, int, int, int]:
            return {("D", "E"): (100, 10, 300, 30), ("H",): (500, 10, 560, 30)}[names]

    watcher = ExcelWatcher(Path("bai-06.xlsx"))
    marks = watcher._guide_marks(Headers(), Guide(items, SHEET), busy=False)  # type: ignore[arg-type]
    assert [(m.rect, m.label) for m in marks] == [
        ((100, 10, 300, 30), "1/2. Chọn D → E, giữ Ctrl chọn H"),
        ((500, 10, 560, 30), "+ giữ Ctrl: cột H"),
    ]


def test_select_sheet_marks_the_sheet_tab_then_moves_on(app: QApplication):
    class SheetLink(FakeLink):
        def __init__(self) -> None:
            super().__init__()
            self.active = "Bài 01"

        def selection(self, sheet: str) -> str | None:
            return self.address if sheet == self.active else None

        def sheet_tab_rect(self, name: str) -> tuple[int, int, int, int]:
            assert name == "Bài 02"
            return 252, 939, 347, 987

        def cell_rect(self, address: str, sheet: str) -> tuple[int, int, int, int] | None:
            return (10, 10, 50, 30) if sheet == self.active else None

    watcher = ExcelWatcher(Path("bai-07.xlsx"))
    moves: list[int] = []
    watcher.guide_moved.connect(moves.append)
    items = parse_guide(
        {
            "guide": [
                {"action": "select_sheet", "sheet": "Bài 02", "text": "Mở trang tính Bài 02."},
                {"action": "select_cells", "range": "B16:B17", "text": "Chọn B16:B17."},
                {"action": "click", "control": "FormatCellsMenu", "text": "Bấm Format."},
            ]
        }
    )
    assert items[0].sheet == "Bài 02"
    link, guide = SheetLink(), Guide(items, "Bài 02")
    (tab,) = watcher._guide_marks(link, guide, busy=False)  # type: ignore[arg-type]
    assert (tab.rect, tab.label) == ((252, 939, 347, 987), "1/3. Mở trang tính Bài 02.")
    assert watcher._waiting_sheet == "Bài 02"
    link.active = "Bài 02"
    (cells,) = watcher._guide_marks(link, guide, busy=False)  # type: ignore[arg-type]
    assert cells.label == "2/3. Chọn B16:B17."
    link.address = "$B$16:$B$17"
    (button,) = watcher._guide_marks(link, guide, busy=False)  # type: ignore[arg-type]
    assert button.label == "3/3. Bấm Format."
    assert moves == [0, 1, 2]


def test_add_sheet_points_to_the_plus_button_then_the_new_tab_until_renamed(app: QApplication):
    # Bài 14 (THVP02): thêm 2 trang "Bài làm - …". Chưa có trang mới: khoanh nút +; có trang vừa thêm (tên mặc
    # định) thì khoanh tab đó, nhắc nhấp đúp rồi gõ tên; đổi tên xong thì sang trang kế tiếp
    class Sheets(FakeLink):
        def __init__(self) -> None:
            super().__init__()
            self.names = ["Bảng Báo Giá", "Phiếu Thu"]

        def sheet_names(self) -> list[str]:
            return list(self.names)

        def add_sheet_rect(self) -> tuple[int, int, int, int]:
            return 671, 986, 703, 1018

        def sheet_tab_rect(self, name: str) -> tuple[int, int, int, int]:
            return {"Sheet1": (222, 986, 288, 1018), "Sheet2": (300, 986, 366, 1018)}[name]

    watcher = ExcelWatcher(Path("bai-14.xlsx"))
    moves: list[int] = []
    watcher.guide_moved.connect(moves.append)
    items = parse_guide(
        {
            "guide": [
                {
                    "action": "add_sheet",
                    "sheet": "Bài làm - Bảng Báo Giá",
                    "text": "Thêm Bài làm - Bảng Báo Giá.",
                },
                {"action": "add_sheet", "sheet": "Bài làm - Phiếu Thu", "text": "Thêm Bài làm - Phiếu Thu."},
            ]
        }
    )
    assert [item.action for item in items] == ["add_sheet", "add_sheet"]
    link, guide = Sheets(), Guide(items, "Bảng Báo Giá")

    def mark() -> tuple[tuple[int, int, int, int], str]:
        (only,) = watcher._guide_marks(link, guide, busy=False)  # type: ignore[arg-type]
        return only.rect, only.label

    assert mark() == ((671, 986, 703, 1018), "1/2. Bấm + để thêm trang mới, đặt tên Bài làm - Bảng Báo Giá")
    link.names.insert(1, "Sheet1")
    assert mark() == ((222, 986, 288, 1018), "1/2. Nhấp đúp tab Sheet1 rồi gõ tên: Bài làm - Bảng Báo Giá")
    link.names[1] = "bài làm - bảng báo giá"  # Excel không phân biệt hoa thường tên trang
    assert mark() == ((671, 986, 703, 1018), "2/2. Bấm + để thêm trang mới, đặt tên Bài làm - Phiếu Thu")
    link.names.append("Sheet2")
    assert mark()[1] == "2/2. Nhấp đúp tab Sheet2 rồi gõ tên: Bài làm - Phiếu Thu"
    link.names[-1] = "Bài làm - Phiếu Thu"
    assert watcher._guide_marks(link, guide, busy=False) == []  # type: ignore[arg-type]  # chờ điều kiện
    assert moves == [0, 1]


def test_fresh_sheet_is_new_since_guiding_started_or_has_a_default_name():
    baseline = frozenset({"Bảng Báo Giá", "Sheet1"})
    # Sheet1 có từ trước khi dẫn (học viên bấm + trước) vẫn nhận ra nhờ tên mặc định
    assert fresh_sheet(["Bảng Báo Giá", "Sheet1"], baseline, ["Bài làm"]) == "Sheet1"
    assert (
        fresh_sheet(["Bảng Báo Giá", "Trang tính3"], frozenset({"Bảng Báo Giá"}), ["Bài làm"])
        == "Trang tính3"
    )
    # Trang mới đặt tên khác (gõ sai tên) cũng là trang vừa thêm: khoanh để đổi lại
    assert fresh_sheet(["Bảng Báo Giá", "Bai lam"], frozenset({"Bảng Báo Giá"}), ["Bài làm"]) == "Bai lam"
    assert fresh_sheet(["Bảng Báo Giá", "Bài làm"], frozenset({"Bảng Báo Giá"}), ["Bài làm"]) is None
    assert has_sheet([" Bài Làm "], "bài làm")


def test_wrong_sheet_points_to_the_sheet_tab_without_a_sheet_step(app: QApplication):
    class OtherSheet(FakeLink):
        def selection(self, _sheet: str) -> None:
            return None

        def cell_rect(self, _address: str, _sheet: str) -> None:
            return None

        def sheet_tab_rect(self, name: str) -> tuple[int, int, int, int]:
            return (1, 2, 3, 4) if name == "Bài 02" else (0, 0, 0, 0)

    watcher = ExcelWatcher(Path("bai-07.xlsx"))
    guide = Guide((GuideItem("select_cells", "Chọn B16:B17.", range="B16:B17"),), "Bài 02")
    (tab,) = watcher._guide_marks(OtherSheet(), guide, busy=False)  # type: ignore[arg-type]
    assert tab.rect == (1, 2, 3, 4) and "mở trang tính trước" in tab.label


class SheetsLink(FakeLink):
    """Excel giả có nhiều trang tính: trang đang mở, tab ở đáy cửa sổ, cuộn tới vùng làm bài."""

    def __init__(self, active: str) -> None:
        super().__init__()
        self.active = active
        self.revealed: list[tuple[str, str | None]] = []

    def is_foreground(self, _pid: int) -> bool:
        return True

    def is_busy(self) -> bool:
        return False

    def active_sheet_name(self) -> str:
        return self.active

    def selection(self, sheet: str | None) -> str | None:
        return self.address if sheet is None or same_sheet(sheet, self.active) else None

    def sheet_tab_rect(self, name: str) -> tuple[int, int, int, int]:
        return {"Bài 01": (100, 900, 160, 920), "Bài 02": (170, 900, 230, 920)}[name]

    def reveal_cells(self, address: str, sheet: str | None) -> bool:
        if sheet is None or not same_sheet(sheet, self.active):
            return False
        self.revealed.append((address, sheet))
        return True

    def cell_rect(self, _address: str, sheet: str | None) -> tuple[int, int, int, int] | None:
        return (10, 10, 50, 30) if sheet is not None and same_sheet(sheet, self.active) else None


def test_leaving_the_steps_sheet_points_back_to_its_tab_every_time(app: QApplication):
    """Bước làm ở Bài 01 mà học viên mở Bài 02 (giữa chừng, kể cả sau khi đã cuộn tới vùng làm bài): mỗi nhịp
    đều chỉ tab Bài 01; quay về thì cuộn lại tới vùng làm bài và dẫn tiếp từ thao tác đầu."""
    watcher = ExcelWatcher(Path("bai-07.xlsx"))
    moves: list[int] = []
    watcher.guide_moved.connect(moves.append)
    link = SheetsLink("Bài 01")
    focus = Highlight("Vùng làm bài", "C8", "Bài 01")
    guide = Guide(parse_guide({"guide": GUIDE}), "Bài 01")
    watcher.set_visuals([], guide, focus, ("Bài 01",))

    link.address = "$D:$F"  # đang làm dở: đã chọn đúng cột, tới thao tác bấm Format
    (mark,) = watcher._marks(link, [], guide, focus, ("Bài 01",))  # type: ignore[arg-type]
    assert mark.label == "2/4. Bấm nút Format" and link.revealed == [("C8", "Bài 01")]
    assert watcher._focus is None  # chỉ cuộn một lần khi đang đúng trang

    link.active = "Bài 02"  # lệch: mở trang khác
    (tab,) = watcher._marks(link, [], guide, None, ("Bài 01",))  # type: ignore[arg-type]
    assert (tab.rect, tab.label) == ((100, 900, 160, 920), "Bấm vào trang tính Bài 01 để làm tiếp")
    assert watcher._waiting_sheet == "Bài 01" and moves[-1] == 0
    assert watcher._focus == focus  # về đúng trang thì cuộn lại tới vùng làm bài

    link.active = "Bài 01"
    (mark,) = watcher._marks(link, [], guide, watcher._focus, ("Bài 01",))  # type: ignore[arg-type]
    assert mark.label == "2/4. Bấm nút Format" and watcher._waiting_sheet == ""
    assert link.revealed == [("C8", "Bài 01"), ("C8", "Bài 01")]
    assert moves == [1, 0, 1]


def test_sheet_tab_named_with_other_letter_case_is_the_steps_sheet(app: QApplication):
    """Bài 14: học viên đặt tab "Bài làm - Bảng báo giá", kịch bản ghi "Bài làm - Bảng Báo Giá". Excel coi là
    một trang: không bắt mở lại trang, dẫn tiếp thao tác của bước."""
    watcher = ExcelWatcher(Path("bai-14.xlsx"))
    link = SheetsLink("bài 01")
    guide = Guide(parse_guide({"guide": GUIDE}), "Bài 01")
    link.address = "$D:$F"
    (mark,) = watcher._marks(link, [], guide, None, ("Bài 01",))  # type: ignore[arg-type]
    assert mark.label == "2/4. Bấm nút Format" and watcher._waiting_sheet == ""


def test_sheets_where_the_step_works_are_not_a_deviation(app: QApplication):
    """Vùng nguồn ở trang khác: đứng ở trang đó không bị kéo về; ở file khác thì không chỉ tab."""
    watcher = ExcelWatcher(Path("bai-07.xlsx"))
    link = SheetsLink("Bài 02")
    marks = [Highlight("Vùng nguồn", "A1:A5", "Bài 02", role="source")]
    (mark,) = watcher._marks(link, marks, None, None, ("Bài 01", "Bài 02"))  # type: ignore[arg-type]
    assert mark.role == "source" and watcher._waiting_sheet == ""

    class OtherBook(SheetsLink):
        def active_sheet_name(self) -> None:
            return None

    assert watcher._marks(OtherBook("Bài 01"), marks, None, None, ("Bài 01",)) == []  # type: ignore[arg-type]


def test_cells_after_opening_a_sheet_are_boxed_on_that_sheet(app: QApplication):
    """Chuỗi "mở trang Bài 02 → chọn B16:B17" của bước có trang chính Bài 01: khoanh ô trên Bài 02."""
    watcher = ExcelWatcher(Path("bai-07.xlsx"))
    items = parse_guide(
        {
            "guide": [
                {"action": "select_sheet", "sheet": "Bài 02", "text": "Mở trang tính Bài 02."},
                {"action": "select_cells", "range": "B16:B17", "text": "Chọn B16:B17."},
                {"action": "click", "control": "FormatCellsMenu", "text": "Bấm Format."},
            ]
        }
    )
    (cells,) = watcher._guide_marks(SheetsLink("Bài 02"), Guide(items, "Bài 01"), busy=False)  # type: ignore[arg-type]
    assert (cells.label, cells.rect) == ("2/3. Chọn B16:B17.", (10, 10, 50, 30))
