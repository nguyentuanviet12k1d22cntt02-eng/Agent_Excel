"""Đối chiếu khung chỉ dẫn với một lưới có tiêu đề ẩn, không cần Excel."""

import json
import os
from itertools import groupby
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QRect  # noqa: E402
from PyQt6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from excel_core.address import column_index, column_letter  # noqa: E402
from excel_core.procedure import Operation, simulate  # noqa: E402
from excel_core.readers import read_workbook  # noqa: E402
from tutor_desktop.agent.guide import Guide, GuideItem, parse_guide, selection_matches  # noqa: E402
from tutor_desktop.agent.preview_session import PreviewSession  # noqa: E402
from tutor_desktop.monitor.watcher import ExcelWatcher  # noqa: E402
from tutor_desktop.ui import overlay  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[3] / "packages/excel_core/tests/fixtures"
CASES = json.loads((FIXTURES / "procedure_cases.json").read_text(encoding="utf-8-sig"))
SHEET = "Bài tập"
CHAINS = [
    ("FormatCellsMenu", "HideUnhideMenu", "ColumnsHide"),
    ("FormatCellsMenu", "HideUnhideMenu", "RowsHide"),
    ("FormatCellsMenu", "HideUnhideMenu", "ColumnsUnhide"),
    ("FormatCellsMenu", "HideUnhideMenu", "RowsUnhide"),
    ("InsertCellstMenu_Dropdown", "SheetColumnsInsert"),
    ("InsertCellstMenu_Dropdown", "SheetRowsInsert"),
    ("TableDeleteRowsAndColumnsMenu_Dropdown", "SheetColumnsDelete"),
    ("TableDeleteRowsAndColumnsMenu_Dropdown", "SheetRowsDelete"),
    ("FormatCellsMenu", "ColumnWidth"),
    ("FormatCellsMenu", "RowHeight"),
]


class GridLink:
    """Mô phỏng mép các tiêu đề đang hiện, kể cả khi dòng hoặc cột ẩn ở giữa."""

    def __init__(self, axis, hidden=()):
        names = [column_letter(n) if axis == "cols" else str(n) for n in range(1, 145)]
        self.headers = {}
        for index, name in enumerate(n for n in names if n not in hidden):
            start = index * 20
            self.headers[name] = (start, 0, start + 20, 16) if axis == "cols" else (0, start, 16, start + 20)
        self.address = None
        self.controls = {}

    def selection(self, _sheet):
        return self.address

    def header_rect(self, names):
        visible = [self.headers[n] for n in names if n in self.headers]
        if visible:
            return visible[0][:2] + visible[-1][2:]
        return None

    def ui_target(self, control, _tab):
        kind = self.controls.get(control)
        return ((800, 10, 830, 30), kind) if kind else None

    def is_foreground(self, _pid):
        return True

    def is_busy(self):
        return False


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _blocks(axis, lines):
    index = column_index if axis == "cols" else int
    return [
        tuple(name for _, name in group)
        for _, group in groupby(enumerate(lines), key=lambda pair: index(pair[1]) - pair[0])
    ]


def assert_selection_marks(watcher, link, guide):
    """Kiểm đúng mép, phần phủ và nhãn của từng nhóm tiêu đề."""
    item = guide.items[0]
    blocks = _blocks(item.axis, item.lines)
    marks = watcher._guide_marks(link, guide, busy=False)
    expected = []
    for index, block in enumerate(blocks):
        visible = [link.headers[n] for n in block if n in link.headers]
        if not visible:
            continue
        unit = "cột" if item.axis == "cols" else "dòng"
        span = block[0] if len(block) == 1 else f"{block[0]}–{block[-1]}"
        text = f"+ giữ Ctrl: {unit} {span}" if index else f"1/{len(guide.items)}. {item.text}"
        expected.append((visible[0][:2] + visible[-1][2:], text))
    assert [(mark.rect, mark.label) for mark in marks] == expected
    covered = {
        name
        for name, rect in link.headers.items()
        if any(
            m.rect[0] <= rect[0] and m.rect[1] <= rect[1] and m.rect[2] >= rect[2] and m.rect[3] >= rect[3]
            for m in marks
        )
    }
    assert covered == set(item.lines) & link.headers.keys()
    return marks


@pytest.mark.parametrize("case", list(CASES))
def test_header_marks_cover_only_the_intended_groups(app, case):
    steps = CASES[case]["steps"]
    starter = FIXTURES / "quy-trinh" / case.lower() / "de.xlsx"
    state = read_workbook(starter)
    watcher = ExcelWatcher(starter)
    for step in steps:
        page = state.sheet(SHEET)
        axis = step["axis"]
        hidden = page.hidden_cols if axis == "cols" else set(map(str, page.hidden_rows))
        selection = GuideItem("select", step["instruction"], axis, tuple(step.get("select", step["lines"])))
        assert_selection_marks(watcher, GridLink(axis, hidden), Guide((selection,), SHEET))
        (state,) = simulate(state, SHEET, [Operation.from_json(step)])


@pytest.mark.parametrize(
    ("lines", "address", "expected"),
    [
        (("D", "E", "F"), "$D:$F", True),
        (("D", "E", "F"), "$D$5:$F$9", True),
        (("D", "E", "H"), "$D:$E,$H:$H", True),
        (("D", "E", "H"), "$H:$H;$D:$E", True),
        (("D", "E", "H"), "$D:$H", False),
        (("D", "E", "H"), "$D:$E", False),
        (("D", "E", "H"), "$5:$7", False),
        (("D", "E", "H"), "$A$1:$XFD$1048576", False),
        (("D", "E", "H"), None, False),
    ],
)
def test_selected_lines_allow_com_areas_without_accepting_extra_columns(lines, address, expected):
    assert selection_matches(GuideItem("select", "Chọn", "cols", lines), address) is expected


@pytest.mark.parametrize("controls", CHAINS, ids=[chain[-1] for chain in CHAINS])
def test_marks_follow_each_menu_chain_forward_and_back(app, controls):
    items = (GuideItem("select", "Chọn", "cols", ("D",)),) + tuple(
        GuideItem("click", control, control=control, tab="TabHome" if i == 0 else None)
        for i, control in enumerate(controls)
    )
    link = GridLink("cols")
    watcher = ExcelWatcher(Path("de.xlsx"))
    guide = Guide(items, SHEET)
    assert watcher._guide_marks(link, guide, False)[0].label.startswith("1/")
    link.address = "$D:$D"
    for i, control in enumerate(controls):
        link.controls[control] = "control"
        (mark,) = watcher._guide_marks(link, guide, False)
        assert mark.label == f"{i + 2}/{len(items)}. {control}"
    link.controls = {controls[0]: "control"}
    assert watcher._guide_marks(link, guide, False)[0].label.startswith("2/")
    link.address = "$E:$E"
    assert watcher._guide_marks(link, guide, False)[0].label.startswith("1/")


def test_first_ribbon_target_can_be_the_inactive_tab(app):
    guide = Guide(
        (
            GuideItem("select", "Chọn D", "cols", ("D",)),
            GuideItem("click", "Bấm Format", control="FormatCellsMenu", tab="TabHome"),
        ),
        SHEET,
    )
    link = GridLink("cols")
    link.address = "$D:$D"
    link.controls["FormatCellsMenu"] = "tab"
    (mark,) = ExcelWatcher(Path("de.xlsx"))._guide_marks(link, guide, False)
    assert (mark.role, mark.label) == ("tab", "2/2. Mở thẻ chứa nút trước: Bấm Format")


def test_hidden_list_item_asks_to_scroll_instead_of_going_back(app):
    guide = Guide(
        (
            GuideItem("select_cells", "Chọn F7:F10", range="F7:F10"),
            GuideItem("click", "Mở danh sách định dạng số", control="NumberFormatGallery", tab="TabHome"),
            GuideItem("click", "Chọn Text", control="NumberFormatText", tab="TabHome"),
        ),
        SHEET,
    )
    link = GridLink("cols")
    link.address = "$F$7:$F$10"
    link.controls.update({"NumberFormatGallery": "control", "NumberFormatText": "scroll"})
    watcher = ExcelWatcher(Path("de.xlsx"))
    (mark,) = watcher._guide_marks(link, guide, False)
    assert watcher._guide_index == 2
    assert (mark.role, mark.label) == ("location", "3/3. Cuộn danh sách để thấy: Chọn Text")


def test_hidden_or_offscreen_headers_have_no_selection_mark(app):
    guide = Guide((GuideItem("select", "Bấm tiêu đề cột E", "cols", ("E",)),), SHEET)
    assert ExcelWatcher(Path("de.xlsx"))._guide_marks(GridLink("cols", {"E"}), guide, False) == []


@pytest.mark.parametrize(
    ("item", "selection"),
    [
        ({"action": "click", "text": "Bấm nút", "control": "UnknownControl"}, "$D:$D"),
        ({"action": "select", "text": "Chọn", "axis": "cols", "lines": []}, None),
        # PH-12: trước đây thiếu trục hoặc tên dòng sai làm watcher sập (ValueError)
        ({"action": "select", "text": "Chọn", "lines": ["D"]}, None),
        ({"action": "select", "text": "Chọn", "axis": "rows", "lines": ["D"]}, None),
        ({"action": "select", "text": "Chọn", "axis": "cols", "lines": ["XFE"]}, None),
        ({"action": "select_cells", "text": "Chọn", "range": "Z0"}, None),
        ({"action": "select_sheet", "text": "Mở trang"}, None),
        ({"action": "enter_formula", "text": "Gõ =SUM(C9:E9)", "range": "F9"}, None),
        ("không phải đối tượng", None),
    ],
)
def test_malformed_guide_does_not_crash_watcher(app, item, selection):
    link = GridLink("cols")
    link.address = selection
    guide = Guide(parse_guide({"guide": [item]}), SHEET)
    assert ExcelWatcher(Path("de.xlsx"))._marks(link, [], guide) == []


def test_preview_without_operation_keeps_the_regular_highlights():
    script = {
        "exercise": {"sheet": SHEET},
        "steps": [
            {
                "id": "regular",
                "targets": {"cells": [{"range": "B4", "role": "target", "label": "Tiêu đề"}]},
                "hints": [],
                "checks": [],
            }
        ],
    }
    session = PreviewSession(script, {})
    assert session.guide() == ()
    assert session.highlights(show_targets=True)[0].range == "B4"


@pytest.mark.xfail(strict=True, reason="PH-13: nhãn vượt mép màn hình", raises=AssertionError)
def test_overlay_labels_fit_the_screen_and_do_not_overlap(app, monkeypatch):
    screen = app.primaryScreen()
    widget = overlay._Overlay(screen)
    image = QImage(widget.size(), QImage.Format.Format_ARGB32)
    labels = []

    class RecordingPainter(QPainter):
        def __init__(self, _widget):
            super().__init__(image)

        def fillRect(self, rect, color):
            labels.append(QRect(rect))
            return super().fillRect(rect, color)

    monkeypatch.setattr(overlay, "QPainter", RecordingPainter)
    color = QColor("red")
    widget.boxes = [
        overlay._Box(
            QRect(widget.width() - 100, 30, 25, 16),
            "Chọn tiêu đề cột D và E, giữ Ctrl rồi chọn thêm cột H",
            color,
            False,
        ),
        overlay._Box(QRect(widget.width() - 60, 30, 25, 16), "+ giữ Ctrl: cột H", color, False),
    ]
    widget.paintEvent(None)
    assert len(labels) == 2 and not labels[0].intersects(labels[1])
    assert all(widget.rect().contains(rect) for rect in labels), labels
