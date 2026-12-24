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
from excel_core.ribbon_catalog import MENU_ITEMS, ribbon_locator
from excel_core.snapshot import CELL_GROUPS, RangeRequest, ReadRequest
from tutor_desktop.__main__ import layout_starter
from tutor_desktop.agent.guide import Guide, GuideItem
from tutor_desktop.agent.preview_session import PreviewSession
from tutor_desktop.monitor.excel_link import UIA_ERRORS, ExcelLink, dialog_hwnd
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
def isolated_excel(isolated_excel_session):
    import uiautomation as auto

    with isolated_excel_session() as excel:
        _move(excel)
        excel.Visible = True
        _move(excel)
        with auto.UIAutomationInitializerInThread():
            yield excel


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


def _log_excel_version(link):
    logger.info(
        "Excel %s, build %s, LCID %s",
        link.excel.Version,
        link.excel.Build,
        link.excel.LanguageSettings.LanguageID(2),
    )


def test_catalog_marks_merge_button_and_unmerge_item(open_sample):
    import win32con
    import win32gui

    link = open_sample("a01")
    _log_excel_version(link)
    win32gui.SetWindowPos(link.hwnd, 0, 30, 30, 1400, 800, win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
    _select_tab(link)
    sheet = link.workbook.Worksheets(SHEET)
    sheet.Range("B8:B9").Merge()
    sheet.Range("B8").Select()
    merge = link.ui_target("MergeCenter", "TabHome")
    assert merge and merge[1] == "control"
    name_box = link.ui_target("NameBox", None)
    assert name_box and name_box[1] == "control"
    dropdown = "MergeCenterMenu_Dropdown"
    target = "UnmergeCells"
    guide = Guide(
        (
            GuideItem("select_cells", "Chọn ô gộp", range="B8:B9"),
            GuideItem("click", "Mở menu Gộp ô", control=dropdown, tab="TabHome"),
            GuideItem("click", "Bỏ gộp ô", control=target, tab="TabHome"),
        ),
        SHEET,
    )
    watcher = ExcelWatcher(link.path)
    (before,) = _mark_at(watcher, link, guide, 1)
    assert link.ui_target(target, "TabHome") == (before.rect, "parent")
    root = _pattern(link._ribbon_control(dropdown))
    assert root is not None
    previous = win32gui.GetForegroundWindow()
    try:
        button = link._ribbon_control(dropdown)
        assert button is not None
        win32gui.SetForegroundWindow(link.hwnd)
        # Expand() của nút tách có thể báo Expanded dù menu chưa được vẽ trên Excel.
        button.GetLegacyIAccessiblePattern().DoDefaultAction()
        (item,) = _mark_at(watcher, link, guide, 2)
        element = link._menu_element(target)
        assert element is not None and element.Name == "Unmerge Cells"
        assert link.ui_target(target, "TabHome") == (item.rect, "control")
        assert item.role == "menu" and item.rect != before.rect
        for code in ("MergeAcross", "MergeCells"):
            option = link.ui_target(code, "TabHome")
            assert option and option[1] == "control" and option[0] != item.rect
    finally:
        root.Collapse()
        if previous and previous != link.hwnd:
            with contextlib.suppress(win32gui.error):
                win32gui.SetForegroundWindow(previous)
    assert _mark_at(watcher, link, guide, 1) == [before]


def test_catalog_marks_text_in_number_format_list(open_sample):
    """Ô Number Format: chưa mở thì chỉ vào ô; mở rồi thì khoanh dòng Text, Text còn khuất thì nhắc cuộn."""
    import uiautomation as auto
    import win32api
    import win32con
    import win32gui

    link = open_sample("a01")
    _log_excel_version(link)
    # Excel hẹp thu nhóm Number thành một nút (PH-24): mở rộng bằng màn hình để ô Number Format hiện đủ
    width = win32api.GetSystemMetrics(win32con.SM_CXSCREEN)
    win32gui.SetWindowPos(link.hwnd, 0, 0, 0, width, 900, win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
    _select_tab(link)
    link.workbook.Worksheets(SHEET).Range("F7:F10").Select()
    gallery, target = "NumberFormatGallery", "NumberFormatText"
    guide = Guide(
        (
            GuideItem("select_cells", "Chọn F7:F10", range="F7:F10"),
            GuideItem("click", "Mở danh sách định dạng số", control=gallery, tab="TabHome"),
            GuideItem("click", "Chọn Text", control=target, tab="TabHome"),
        ),
        SHEET,
    )
    watcher = ExcelWatcher(link.path)
    (closed,) = _mark_at(watcher, link, guide, 1)
    assert link.ui_target(target, "TabHome") == (closed.rect, "parent")
    combo = _pattern(link._ribbon_control(gallery))
    assert combo is not None
    previous = win32gui.GetForegroundWindow()
    try:
        win32gui.SetForegroundWindow(link.hwnd)
        combo.Expand()
        (mark,) = _mark_at(watcher, link, guide, 2)
        element = link._menu_element(target)
        assert element is not None and element.ControlTypeName == "ListItemControl" and element.Name == "Text"
        general = link.ui_target("NumberFormatGeneral", "TabHome")
        assert general and general[1] == "control"
        # Mọi dòng khai báo trong danh mục đều tìm được khi danh sách đang mở (đã kiểm trên Excel)
        for code in [key for key, item in MENU_ITEMS.items() if item.parent == gallery]:
            found = link.ui_target(code, "TabHome")
            assert found and found[1] in {"control", "scroll"}, code
        logger.info("Dòng Text đang khuất trong danh sách: %s", element.IsOffscreen)
        if element.IsOffscreen:
            assert mark.label == "3/3. Cuộn danh sách để thấy: Chọn Text" and mark.role == "location"
            assert link.ui_target(target, "TabHome") == (mark.rect, "scroll")
            element.GetPattern(auto.PatternId.ScrollItemPattern).ScrollIntoView()
            time.sleep(0.3)
            (mark,) = _mark_at(watcher, link, guide, 2)
        r = element.BoundingRectangle
        assert mark.role == "menu" and mark.rect == (r.left, r.top, r.right, r.bottom)
        assert link.ui_target(target, "TabHome") == (mark.rect, "control")
    finally:
        combo.Collapse()
        if previous and previous != link.hwnd:
            with contextlib.suppress(win32gui.error):
                win32gui.SetForegroundWindow(previous)
    assert _mark_at(watcher, link, guide, 1) == [closed]


def test_catalog_marks_filter_on_data_tab(open_sample):
    link = open_sample("a01")
    _log_excel_version(link)
    _select_tab(link, "TabData")
    target = link.ui_target("Filter", "TabData")
    assert target and target[1] == "control"


def test_catalog_marks_format_cells_dialog(open_sample):
    import uiautomation as auto
    import win32con
    import win32gui

    link = open_sample("a01")
    _log_excel_version(link)
    _select_tab(link)
    owner = link.hwnd
    launcher = "FormatCellsNumberDialog"
    code = "FormatCellsWindow"
    guide = Guide(
        (
            GuideItem("click", "Mở Định dạng ô", control=launcher, tab="TabHome"),
            GuideItem("observe", "Xem hộp thoại Định dạng ô", control=code, tab="TabHome"),
        ),
        SHEET,
    )
    watcher = ExcelWatcher(link.path)
    (before,) = _mark_at(watcher, link, guide, 0)

    def invoke():
        with auto.UIAutomationInitializerInThread():
            button = auto.ControlFromHandle(owner).ButtonControl(AutomationId=launcher, searchDepth=30)
            button.GetInvokePattern().Invoke()

    worker = threading.Thread(target=invoke, daemon=True)
    worker.start()
    locator = ribbon_locator(code, "TabHome")
    assert locator is not None
    try:
        deadline = time.monotonic() + 5
        hwnd = None
        while time.monotonic() < deadline:
            hwnd = dialog_hwnd(owner, locator)
            if hwnd is not None:
                break
            time.sleep(0.05)
        assert hwnd, "Không tìm thấy cửa sổ Format Cells của workbook thử"
        (mark,) = watcher._guide_marks(link, guide, busy=True)
        assert watcher._guide_index == 1 and mark.role == "menu"
        assert mark.rect == win32gui.GetWindowRect(hwnd)
        assert mark.rect != before.rect
    finally:
        hwnd = dialog_hwnd(owner, locator)
        if hwnd:
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
        worker.join(timeout=3)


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


def test_leaving_the_steps_sheet_points_back_to_its_tab(open_sample):
    """Bước làm ở "Bài tập" mà học viên mở "Đối chiếu": đọc đúng trang đang mở, chỉ tab "Bài tập" (tab có thật
    trên Excel), nhớ cuộn lại vùng làm bài; ở đúng trang hoặc đang ở file khác thì không chỉ."""
    from tutor_desktop.agent.preview_session import Highlight  # noqa: PLC0415

    link = open_sample("b09")
    watcher = ExcelWatcher(link.path)
    focus = Highlight("Vùng làm bài", "D5", SHEET)
    watcher.set_visuals([], None, focus, (SHEET,))
    assert link.active_sheet_name() == SHEET
    assert watcher._wrong_sheet_marks(link, (SHEET,)) is None

    link.workbook.Worksheets("Đối chiếu").Activate()
    watcher._focus = None  # đã cuộn tới vùng làm bài lúc vào bước
    assert link.active_sheet_name() == "Đối chiếu"
    (tab,) = watcher._wrong_sheet_marks(link, (SHEET,)) or [None]
    assert tab is not None and tab.label == f"Bấm vào trang tính {SHEET} để làm tiếp"
    assert tab.rect == link.sheet_tab_rect(SHEET) and watcher._waiting_sheet == SHEET
    assert watcher._focus == focus
    assert watcher._wrong_sheet_marks(link, (SHEET, "Đối chiếu")) is None  # trang vùng nguồn: không lệch

    other = link.excel.Workbooks.Add()
    try:
        assert link.active_sheet_name() is None
        assert watcher._wrong_sheet_marks(link, (SHEET,)) is None
    finally:
        other.Close(SaveChanges=False)
    link.workbook.Worksheets(SHEET).Activate()
    assert watcher._wrong_sheet_marks(link, (SHEET,)) is None
    assert link.reveal_cells(focus.range, SHEET)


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
    watcher.set_visuals([], _guide("cols", ("F",), (FORMAT, HIDE)))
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


def test_authored_bai_06_runs_on_excel_and_names_the_wrong_column(open_sample):
    # GĐ4 bước 4.3: kịch bản biên dịch từ tài liệu soạn bằng khối (Red Flag đề xuất), làm thật trên Excel
    from excel_core.authoring import compile_authoring, find_authoring_schema_file

    doc_path = find_authoring_schema_file().parent / "examples" / "bai-06-quy-trinh.json"
    script = compile_authoring(json.loads(doc_path.read_text(encoding="utf-8")), "bai-06-thu").script
    assert script is not None
    link = open_sample("b01")
    session = PreviewSession(script, {}, layout_starter(link.path, script))

    def evaluate():
        return session.evaluate(link.snapshot(session.read_request()))

    sheet = link.workbook.Worksheets(SHEET)
    _apply_b01(link, script["steps"][0])
    assert evaluate().advanced
    sheet.Columns("F").Insert()  # PH-20: chèn trước "Nhóm" thay vì trước "Số lượng"
    wrong = evaluate()
    assert not wrong.advanced and "chèn cột F khác hướng dẫn" in wrong.deviation, wrong
    sheet.Columns("F").Delete()
    for step in script["steps"][1:5]:
        _apply_b01(link, step)
        assert evaluate().advanced, step["operation"]
    deleted = link.excel.Union(sheet.Columns("D"), sheet.Columns("E"), sheet.Columns("I"))
    deleted.Delete()  # PH-21: xóa nhầm cột "Số lượng" (I) thay vì cột trống H
    wrong = evaluate()
    assert not wrong.advanced and "xóa cột I khác hướng dẫn" in wrong.deviation, wrong
    assert session.index == 5


def test_authored_b22_guides_formulas_reads_typing_and_grades_on_excel(isolated_excel, tmp_path):
    """GĐ5 bước 5.7: kịch bản b22 soạn bằng khối Nhập/Sao chép công thức chạy trên Excel thật."""
    import win32api
    import win32con
    import win32gui

    from excel_core.authoring import compile_authoring, find_authoring_schema_file
    from excel_core.readers import full_request, read_workbook
    from excel_core.snapshot import snapshot_to_dict
    from tutor_desktop.agent.formula_typing import typing_problem

    fixtures = Path(__file__).resolve().parents[3] / "packages/excel_core/tests/fixtures/b22"
    doc = json.loads(
        (find_authoring_schema_file().parent / "examples" / "b22-cong-thuc.json").read_text(encoding="utf-8")
    )
    script = compile_authoring(doc, "b22-thu").script
    references = {
        name: snapshot_to_dict(
            read_workbook(fixtures / f"{file}.xlsx", full_request(fixtures / f"{file}.xlsx"))
        )
        for name, file in (("starter", "de"), ("solution", "dap-an"))
    }
    copy = tmp_path / "b22.xlsx"
    shutil.copyfile(fixtures / "de.xlsx", copy)
    link = ExcelLink(copy, excel_factory=lambda: isolated_excel)
    link.open()
    try:
        sheet = link.workbook.Worksheets("Bài 01")
        sheet.Activate()
        _move(isolated_excel)
        separator = link.list_separator()
        session = PreviewSession(script, references)
        session.list_separator = separator
        watcher = ExcelWatcher(link.path)
        watcher._separator = separator

        def evaluate():
            session.note_change()
            return session.evaluate(link.snapshot(session.read_request()))

        # Khoanh ô nhập công thức; mẫu công thức trong lời dẫn theo dấu phân cách của máy
        sheet.Range("F9").Select()
        guide = Guide(session.guide(), "Bài 01")
        (item,) = guide.items
        assert item.action == "enter_formula" and item.formula == "=SUM(C9:E9)"
        marks = watcher._guide_marks(link, guide, False)
        assert len(marks) == 1 and marks[0].rect == link.cell_rect("F9", "Bài 01")

        # Đang gõ dở (chưa Enter) sai vùng: đọc thanh công thức, nhắc ngay
        grid = win32gui.FindWindowEx(win32gui.FindWindowEx(link.hwnd, 0, "XLDESK", None), 0, "EXCEL7", None)
        # Ca trước chọn thẻ Ribbon qua UIA làm tiêu điểm bàn phím nằm ở Ribbon: ký tự gửi vào lưới bị bỏ qua.
        # Học viên gõ thật thì luôn vào ô; ở đây trả tiêu điểm về lưới trước khi giả lập gõ.
        import uiautomation as auto

        auto.ControlFromHandle(grid).SetFocus()
        # T7.7: gõ dở "=SUM(" thì Excel bận (đang sửa ô), khung chuyển sang vùng cần bôi đen
        for ch in "=SUM(":
            win32api.PostMessage(grid, win32con.WM_CHAR, ord(ch), 0)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not (link.formula_bar_text() or "").endswith("("):
            time.sleep(0.05)
        assert link.is_busy()
        (mark,) = watcher._guide_marks(link, guide, True)
        assert mark.label.startswith("1/1 · 3/5. Bôi đen vùng C9:E9")
        assert mark.rect == watcher._formula_cache.rects["C9:E9"]  # type: ignore[union-attr]
        win32api.PostMessage(grid, win32con.WM_KEYDOWN, win32con.VK_ESCAPE, 0)
        time.sleep(0.5)
        for ch in f"=SUM(C9:D9{separator}":
            win32api.PostMessage(grid, win32con.WM_CHAR, ord(ch), 0)
        deadline = time.monotonic() + 5
        typed = ""
        while time.monotonic() < deadline and not typed.endswith(separator):
            typed = link.formula_bar_text() or ""
            time.sleep(0.05)
        assert typing_problem(typed, item.formula or "", separator) == "Tham số thứ 1 nên là vùng C9:E9."
        win32api.PostMessage(grid, win32con.WM_KEYDOWN, win32con.VK_ESCAPE, 0)
        time.sleep(0.5)

        # Sau Enter: sai vùng thì không qua bước, mã lỗi đúng; sửa lại thì qua
        sheet.Range("F9").Formula = "=SUM(C9:D9)"
        wrong = evaluate()
        assert not wrong.advanced
        assert any(s.result.code == "argument_wrong_range" for s in wrong.checks), wrong
        sheet.Range("F9").Formula = "=SUM(C9:E9)"
        assert evaluate().advanced

        # Sao chép: khoanh nút điền ở góc ô nguồn và vùng đích
        guide = Guide(session.guide(), "Bài 01")
        assert [i.action for i in guide.items] == ["fill"]
        marks = watcher._guide_marks(link, guide, False)
        source = link.cell_rect("F9", "Bài 01")
        assert source is not None and len(marks) == 2
        assert marks[0].rect[2] - marks[0].rect[0] == 2 * 6 and marks[0].rect[0] == source[2] - 6
        sheet.Range("F10:F19").Formula = "=SUM(C10:E10)"  # Excel dời địa chỉ tương đối như khi kéo nút điền
        assert evaluate().advanced

        # Dòng TỔNG CỘNG: nhập ô đầu, qua Red Flag giữa bước, rồi sao chép ngang
        sheet.Range("C20").Formula = "=SUM(C9:C19)"
        assert not evaluate().advanced and session.index == 2
        sheet.Range("D20:F20").Formula = "=SUM(D9:D19)"
        assert evaluate().advanced and session.finished
    finally:
        link.workbook.Close(SaveChanges=False)


def test_table_design_tab_and_table_name_box_are_found(open_sample):
    """Thẻ Table Design không có AutomationId: đang ở thẻ khác thì khoanh thẻ (tìm theo tên), mở thẻ rồi thì
    khoanh ô Table Name."""
    link = open_sample("b09")
    sheet = link.workbook.Worksheets(SHEET)
    table = sheet.ListObjects.Add(1, sheet.Range("L1:M4"), None, 1)
    sheet.Range("L2").Select()
    time.sleep(1)
    _select_tab(link)
    found = link.ribbon_rect("TableName", "TabTableToolsDesignExcel")
    assert found is not None and found[1] == "tab"
    tab = link._ribbon_control("TabTableToolsDesignExcel")
    tab.GetSelectionItemPattern().Select()
    time.sleep(1)
    found = link.ribbon_rect("TableName", "TabTableToolsDesignExcel")
    assert found is not None and found[1] == "control"
    table.Unlist()


def test_insert_button_of_published_lessons_is_boxed_without_slowing_excel(open_sample):
    """Bài Nhân sự bước 6: kịch bản đã phát hành ghi InsertCellstMenu. Phải khoanh đúng mũi tên, tìm nhanh."""
    link = open_sample("a01")
    _select_tab(link)
    link._forget_ribbon()
    started = time.perf_counter()
    target = link.ui_target("InsertCellstMenu", "TabHome")
    assert target is not None and target[1] == "control"
    assert link.ui_target("InsertCellstMenu_Dropdown", "TabHome") == target
    item = link.ui_target("SheetColumnsInsert", "TabHome")
    assert item == (target[0], "parent")
    assert link.ui_target("KhongCoNutNay", "TabHome")[1] == "missing"
    assert time.perf_counter() - started < 3  # trước đây riêng lượt không thấy nút mất 4–10 giây
