"""Kiểm chuỗi dẫn trên một phiên Excel tách riêng, cửa sổ ngoài màn hình."""

import contextlib
import json
import logging
import os
import shutil
import threading
import time
from pathlib import Path

import pytest

from excel_core.checks import CheckContext, run_check
from excel_core.procedure import Operation
from excel_core.snapshot import CELL_GROUPS, RangeRequest, ReadRequest
from tutor_desktop.__main__ import layout_starter
from tutor_desktop.agent.guide import Guide, GuideItem
from tutor_desktop.agent.preview_session import PreviewSession
from tutor_desktop.monitor.excel_link import UIA_ERRORS, ExcelLink
from tutor_desktop.monitor.watcher import ExcelWatcher

logger = logging.getLogger(__name__)

pytestmark = [
    pytest.mark.excel,
    pytest.mark.skipif(os.environ.get("EXCEL_TESTS") != "1", reason="cần Excel thật: đặt EXCEL_TESTS=1"),
]
BOOKS = Path(__file__).resolve().parents[3] / "packages/excel_core/tests/fixtures/quy-trinh"
SCRIPT_PATH = Path(__file__).parent / "fixtures/b01-procedure.json"
SHEET = "Bài tập"
REQUEST = ReadRequest((RangeRequest(SHEET, "A1:P16", CELL_GROUPS),))
FORMAT = "FormatCellsMenu"
HIDE = "HideUnhideMenu"
INSERT = "InsertCellstMenu_Dropdown"
DELETE = "TableDeleteRowsAndColumnsMenu_Dropdown"
CHAINS = [
    ("a01", "F5", "cols", ("F",), (FORMAT, HIDE, "ColumnsHide")),
    ("a04", "D6", "rows", ("6",), (FORMAT, HIDE, "RowsHide")),
    ("a10", "D5:F5", "cols", ("D", "E", "F"), (FORMAT, HIDE, "ColumnsUnhide")),
    ("a16", "D6:D8", "rows", ("6", "7", "8"), (FORMAT, HIDE, "RowsUnhide")),
    ("a20", "F5", "cols", ("F",), (INSERT, "SheetColumnsInsert")),
    ("a26", "D5", "rows", ("5",), (INSERT, "SheetRowsInsert")),
    ("a30", "E5", "cols", ("E",), (DELETE, "SheetColumnsDelete")),
    ("a36", "D7", "rows", ("7",), (DELETE, "SheetRowsDelete")),
    ("a40", "C5", "cols", ("C",), (FORMAT, "ColumnWidth")),
    ("a45", "D4", "rows", ("4",), (FORMAT, "RowHeight")),
]


def _move(excel, width=1600, height=900):
    import win32con
    import win32gui

    flags = win32con.SWP_NOACTIVATE | win32con.SWP_NOZORDER
    win32gui.SetWindowPos(int(excel.Hwnd), 0, -32000, -32000, width, height, flags)


@pytest.fixture(scope="module")
def isolated_excel():
    import pythoncom
    import uiautomation as auto
    import win32com.client

    pythoncom.CoInitialize()
    excel = None
    try:
        excel = win32com.client.DispatchEx("Excel.Application")
        excel.DisplayAlerts = False
        _move(excel)
        excel.Visible = True
        _move(excel)
        with auto.UIAutomationInitializerInThread():
            yield excel
    finally:
        try:
            if excel is not None:
                try:
                    for i in range(excel.Workbooks.Count, 0, -1):
                        excel.Workbooks(i).Close(SaveChanges=False)
                finally:
                    excel.Quit()
        finally:
            pythoncom.CoUninitialize()


@pytest.fixture
def open_sample(isolated_excel, tmp_path):
    links = []

    def open_copy(name):
        copy = tmp_path / f"{name}.xlsx"
        shutil.copyfile(BOOKS / name / "de.xlsx", copy)
        link = ExcelLink(copy, excel_factory=lambda: isolated_excel)
        link.open()
        links.append(link)
        link.workbook.Worksheets(SHEET).Activate()
        isolated_excel.ActiveWindow.ScrollRow = 1
        isolated_excel.ActiveWindow.ScrollColumn = 1
        _move(isolated_excel)
        return link

    yield open_copy
    for link in reversed(links):
        link.ensure_open()
        link.workbook.Close(SaveChanges=False)


def _select_tab(link, tab="TabHome"):
    import uiautomation as auto

    control = link._uia_window().Control(searchDepth=30, AutomationId=tab)
    assert control.Exists(1, 0.05), tab
    control.GetPattern(auto.PatternId.SelectionItemPattern).Select()
    link._ribbon.clear()


def _pattern(element):
    import uiautomation as auto

    assert element is not None
    return element.GetPattern(auto.PatternId.ExpandCollapsePattern)


def _mark_at(watcher, link, guide, index):
    deadline = time.monotonic() + 2
    marks = []
    while time.monotonic() < deadline:
        marks = watcher._guide_marks(link, guide, busy=False)
        if watcher._guide_index == index and marks:
            return marks
        time.sleep(0.05)
    pytest.fail(f"Chờ vị trí {index + 1}/{len(guide.items)}, nhận {watcher._guide_index + 1}, {marks!r}")


def _guide(axis, names, controls):
    items = (GuideItem("select", "Chọn tiêu đề", axis, names),)
    return Guide(
        items
        + tuple(
            GuideItem("click", c, control=c, tab="TabHome" if n == 0 else None)
            for n, c in enumerate(controls)
        ),
        SHEET,
    )


@pytest.mark.parametrize(
    ("case", "selection", "axis", "names", "controls"), CHAINS, ids=[chain[-1][-1] for chain in CHAINS]
)
def test_excel_ui_marks_all_menu_stages(open_sample, case, selection, axis, names, controls):
    link = open_sample(case)
    _select_tab(link)
    sheet = link.workbook.Worksheets(SHEET)
    guide = _guide(axis, names, controls)
    watcher = ExcelWatcher(link.path)
    sheet.Range("A1").Select()
    _mark_at(watcher, link, guide, 0)
    sheet.Range(selection).Select()
    _mark_at(watcher, link, guide, 1)
    root = _pattern(link._ribbon_control(controls[0]))
    assert root is not None
    try:
        root.Expand()
        _mark_at(watcher, link, guide, 2)
        if len(controls) == 3:
            sub = _pattern(link._menu_element(controls[1]))
            assert sub is not None
            sub.Expand()
            _mark_at(watcher, link, guide, 3)
        target = link.ui_target(controls[-1], None)
        assert target and target[1] == "control"
    finally:
        root.Collapse()
    _mark_at(watcher, link, guide, 1)
    sheet.Range("A1").Select()
    _mark_at(watcher, link, guide, 0)


@pytest.mark.parametrize(
    ("zoom", "freeze"),
    [
        (50, False),
        (100, False),
        (200, False),
        pytest.param(
            100,
            True,
            marks=pytest.mark.xfail(
                strict=True,
                reason="PH-23: cố định ngăn làm mất khung tiêu đề",
                raises=AssertionError,
            ),
        ),
    ],
)
def test_excel_header_edges_match_cell_edges(open_sample, zoom, freeze):
    link = open_sample("a01")
    window = link.excel.ActiveWindow
    window.Zoom = zoom
    if freeze:
        window.SplitRow, window.SplitColumn = 3, 2
        window.FreezePanes = True
        link.workbook.Worksheets(SHEET).Range("D6").Select()
    for names, address, sides in [(("D", "E"), "D5:E5", (0, 2)), (("6", "7"), "D6:D7", (1, 3))]:
        header = link.header_rect(names)
        cells = link.cell_rect(address, SHEET)
        assert header and cells, (zoom, freeze, names, header, cells)
        assert all(abs(header[i] - cells[i]) <= 3 for i in sides), (zoom, freeze, names, header, cells)


@pytest.mark.parametrize(
    ("case", "axis", "names", "scroll"),
    [("a50", "cols", ("AA", "AB"), 25), ("a51", "rows", ("122", "123", "124"), 120)],
)
def test_scrolling_reveals_a_remote_header(open_sample, case, axis, names, scroll):
    link = open_sample(case)
    watcher = ExcelWatcher(link.path)
    guide = _guide(axis, names, (FORMAT, HIDE))
    assert watcher._guide_marks(link, guide, False) == []
    if axis == "cols":
        link.excel.ActiveWindow.ScrollColumn = scroll
    else:
        link.excel.ActiveWindow.ScrollRow = scroll
    _mark_at(watcher, link, guide, 0)


def test_excel_points_at_home_when_insert_tab_is_active(open_sample):
    link = open_sample("a01")
    _select_tab(link, "TabInsert")
    before = link.ui_target(FORMAT, "TabHome")
    assert before and before[1] == "tab", before


@pytest.mark.xfail(strict=True, reason="PH-24: khung quay về thẻ Home khi Excel hẹp", raises=AssertionError)
def test_excel_finds_format_after_window_is_narrowed(open_sample):
    link = open_sample("a01")
    _select_tab(link)
    _move(link.excel, width=700)
    link._ribbon.clear()
    try:
        found = link.ui_target(FORMAT, "TabHome")
        assert found and found[1] == "control", found
    finally:
        _move(link.excel)


def test_excel_snapshot_preserves_selection_on_a_merged_table(open_sample):
    link = open_sample("a01")
    sheet = link.workbook.Worksheets(SHEET)
    sheet.Range("B2:I2").UnMerge()
    sheet.Range("H:H").Select()
    sheet.Range("B2:I2").Merge()
    assert link.selection(SHEET) == "$H:$H"
    for _ in range(5):
        snapshot = link.snapshot(REQUEST)
        assert snapshot.sheet(SHEET).merged == ("B2:I2",)
        assert link.selection(SHEET) == "$H:$H"


def _apply_b01(link, step):
    op = Operation.from_json(step["operation"])
    sheet = link.workbook.Worksheets(SHEET)
    if op.action == "insert":
        sheet.Columns(op.name(op.lines[0])).Insert()
    elif op.action == "delete":
        selection = sheet.Columns(op.name(op.lines[0]))
        for n in op.lines[1:]:
            selection = link.excel.Union(selection, sheet.Columns(op.name(n)))
        selection.Delete()
    else:
        for n in op.lines:
            line = sheet.Columns(op.name(n))
            if op.action == "resize":
                line.ColumnWidth = op.sizes[n]
            else:
                line.Hidden = op.action == "hide"


def test_preview_accepts_the_six_excel_actions_and_rewinds_after_undo(open_sample):
    link = open_sample("b01")
    script = json.loads(SCRIPT_PATH.read_text(encoding="utf-8"))
    session = PreviewSession(script, {}, layout_starter(link.path, script))

    def evaluate():
        return session.evaluate(link.snapshot(session.read_request()))

    sheet = link.workbook.Worksheets(SHEET)
    sheet.Range("D:F").EntireColumn.Hidden = True
    wrong = evaluate()
    assert wrong.deviation == ("cột D đang bị ẩn", "cột F đang bị ẩn") and not wrong.advanced
    sheet.Range("D:F").EntireColumn.Hidden = False
    assert evaluate().advanced
    _apply_b01(link, script["steps"][1])
    assert evaluate().advanced
    sheet.Columns("H").Delete()
    assert evaluate().rewound_to == 1
    for step in script["steps"][1:]:
        _apply_b01(link, step)
        assert evaluate().advanced, step["operation"]
    assert session.finished


def test_guide_returns_after_changing_sheet_and_workbook(open_sample):
    link = open_sample("b09")
    watcher = ExcelWatcher(link.path)
    guide = _guide("cols", ("D",), (FORMAT, HIDE))
    _select_tab(link)
    link.workbook.Worksheets(SHEET).Range("D5").Select()
    _mark_at(watcher, link, guide, 1)
    link.workbook.Worksheets("Đối chiếu").Activate()
    assert link.selection(SHEET) is None
    other = link.excel.Workbooks.Add()
    try:
        assert link.selection(SHEET) is None
        watcher._guide_marks(link, guide, False)
    finally:
        other.Close(SaveChanges=False)
    link.workbook.Worksheets(SHEET).Activate()
    _mark_at(watcher, link, guide, 1)


@pytest.mark.parametrize(
    ("axis", "expected"), [("cols", n) for n in (8.43, 12, 12.5, 20)] + [("rows", n) for n in (15, 18.75, 30)]
)
def test_excel_size_checks_pass_with_the_com_measurement(open_sample, axis, expected):
    link = open_sample("a01")
    sheet = link.workbook.Worksheets(SHEET)
    if axis == "cols":
        sheet.Columns("C").ColumnWidth = expected
    else:
        sheet.Rows(5).RowHeight = expected
    current = link.snapshot(REQUEST)
    page = current.sheet(SHEET)
    line = "C" if axis == "cols" else "5"
    actual = page.col_widths["C"] if axis == "cols" else page.row_heights[5]
    result = run_check({"type": "row_col_size", axis: line, "equals": expected}, CheckContext(current, SHEET))
    logger.info("%s %s → %s (lệch %+.3f)", axis, expected, actual, actual - expected)
    assert result.passed, (expected, actual, result)


def test_watcher_emits_closed_when_its_workbook_closes(isolated_excel, tmp_path):
    copy = tmp_path / "dong.xlsx"
    shutil.copyfile(BOOKS / "a01/de.xlsx", copy)
    watcher = ExcelWatcher(copy, excel_factory=lambda: isolated_excel)
    signals = []
    watcher.set_guide(_guide("cols", ("F",), (FORMAT, HIDE)))
    watcher.opened.connect(lambda name: isolated_excel.Workbooks(name).Close(SaveChanges=False))
    watcher.closed.connect(lambda: signals.append("closed"))
    watcher.failed.connect(signals.append)
    watcher.run()
    assert signals == ["closed"]


def test_watcher_handles_structural_changes_for_two_minutes(open_sample):
    link = open_sample("a01")
    watcher = ExcelWatcher(link.path)
    sheet = link.workbook.Worksheets(SHEET)
    guide = _guide("cols", ("F",), (FORMAT, HIDE))
    deadline = time.monotonic() + 120
    count = 0
    while time.monotonic() < deadline:
        # Chỉ thao tác trên file chép. Sau mỗi thao tác Excel có thể tự cập nhật vùng chọn.
        sheet.Columns("F").Hidden = count % 2 == 0
        sheet.Rows(7).RowHeight = 18 if count % 2 == 0 else 15
        before = link.selection(SHEET)
        link.snapshot(REQUEST)
        watcher._guide_marks(link, guide, False)
        assert link.selection(SHEET) == before
        count += 1
        time.sleep(0.08)
    logger.info("%s vòng trong 120 giây", count)


@pytest.mark.parametrize(
    ("case", "selection", "axis", "names", "controls"), CHAINS, ids=[chain[-1][-1] for chain in CHAINS]
)
def test_menu_toggle_race_keeps_computing_marks(open_sample, case, selection, axis, names, controls):
    import uiautomation as auto

    link = open_sample(case)
    _select_tab(link)
    link.workbook.Worksheets(SHEET).Range(selection).Select()
    hwnd = link.hwnd
    guide = _guide(axis, names, controls)
    watcher = ExcelWatcher(link.path)
    stop = threading.Event()
    toggles = []

    def toggle():
        with auto.UIAutomationInitializerInThread():
            window = auto.ControlFromHandle(hwnd)
            root = window.Control(searchDepth=30, AutomationId=controls[0])
            while not stop.is_set():
                with contextlib.suppress(*UIA_ERRORS):
                    pattern = _pattern(root)
                    if pattern is None:
                        return
                    try:
                        pattern.Expand()
                        time.sleep(0.12)
                        if len(controls) == 3:
                            sub = root.MenuItemControl(searchDepth=8, Name="Hide & Unhide")
                            if sub.Exists(0, 0):
                                _pattern(sub).Expand()
                        time.sleep(0.10)
                        toggles.append(1)
                    finally:
                        pattern.Collapse()
                time.sleep(0.04)

    thread = threading.Thread(target=toggle, daemon=True)
    thread.start()
    calls = 0
    try:
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            watcher._guide_marks(link, guide, busy=False)
            calls += 1
    finally:
        stop.set()
        thread.join(timeout=3)
    assert not thread.is_alive()
    assert toggles and calls
    logger.info("%s: %s lần mở/đóng, %s lần tính khung", controls[-1], len(toggles), calls)
