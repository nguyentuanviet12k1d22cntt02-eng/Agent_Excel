"""Soạn bước bằng cách làm mẫu trên Excel (T6.13): gộp thao tác đang ghi và dựng bước authoring/1."""

from itertools import count
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Border, Font, PatternFill, Side

from excel_core.authoring import compile_authoring
from excel_core.authoring.record import (
    Action,
    ActionKind,
    RecordedStep,
    _OwnCriteria,
    add_action,
    build_steps,
    describe,
)
from excel_core.authoring.schema import FORMAT
from excel_core.diff.workbook_diff import read_pair

SHEET = "Du_lieu"


def _record(*actions: Action) -> list[Action]:
    out: list[Action] = []
    for action in actions:
        out = add_action(out, action)
    return out


def select(address: str, sheet: str = SHEET) -> Action:
    return Action(ActionKind.SELECT, sheet=sheet, range=address)


def edit(address: str, sheet: str = SHEET) -> Action:
    return Action(ActionKind.EDIT, sheet=sheet, range=address)


def ribbon(control: str) -> Action:
    return Action(ActionKind.RIBBON, control=control)


def dialog(name: str, control: str | None = None, tab: str | None = None) -> Action:
    return Action(ActionKind.DIALOG, dialog=name, control=control, tab=tab)


def _ids():
    numbers = count(1)
    return lambda: f"b{next(numbers):06d}"


def _book(path: Path, rows: list[list[object]], style=None, extra=None) -> Path:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = SHEET
    for row in rows:
        sheet.append(row)
    if style:
        style(sheet)
    if extra:
        extra(book)
    book.save(path)
    return path


def _build_all(
    tmp_path: Path, before_rows, after_rows, actions, *, style=None, extra=None
) -> list[RecordedStep]:
    before = _book(tmp_path / "truoc.xlsx", before_rows)
    after = _book(tmp_path / "sau.xlsx", after_rows, style, extra)
    steps = count(1)
    return build_steps(
        actions,
        *read_pair(before, after),
        new_step_id=lambda: f"ghi_{next(steps)}",
        new_id=_ids(),
        default_sheet=SHEET,
    )


def _build(tmp_path: Path, before_rows, after_rows, actions, *, style=None) -> RecordedStep:
    (recorded,) = _build_all(tmp_path, before_rows, after_rows, actions, style=style)
    return recorded


def _doc(*recorded: RecordedStep) -> dict:
    doc = {"format": FORMAT, "exercise": {"title": "Ghi", "sheet": SHEET}, "groups": []}
    for item in recorded:
        group = next((g for g in doc["groups"] if g["sheet"] == item.sheet), None)
        if group is None:
            group = {"id": f"g{len(doc['groups']) + 1}", "sheet": item.sheet, "steps": []}
            doc["groups"].append(group)
        group["steps"].append(item.step)
    return doc


def _script(*recorded: RecordedStep) -> dict:
    return compile_authoring(_doc(*recorded), "ghi-thu").script


def _compiles(*recorded: RecordedStep) -> list:
    """Lỗi biên dịch khi các bước vào cuối nhóm trang tính của chúng (như Desktop lưu vào bản đang soạn)."""
    return [issue for issue in compile_authoring(_doc(*recorded), "ghi-thu").issues if issue.level == "error"]


def test_dragging_a_selection_keeps_only_the_last_range():
    assert _record(select("B5"), select("B5:C5"), select("B5:H5")) == [select("B5:H5")]


def test_cells_reached_by_enter_while_typing_are_not_selections():
    """Nhập B2, Enter (Excel tự chọn B3), nhập B3, Enter… chỉ còn: chọn B2, nhập B2:B4."""
    actions = _record(
        select("B2"), edit("B2"), select("B3"), edit("B3"), select("B4"), edit("B4"), select("B5")
    )
    assert actions[:2] == [select("B2"), edit("B2:B4")]
    assert actions[2].kind == ActionKind.SELECT and actions[2].after_edit


def test_selection_left_by_a_paste_is_not_a_new_step():
    assert _record(select("A3"), edit("A3:A5"), select("A3:A5")) == [select("A3"), edit("A3:A5")]


def test_cancel_drops_what_was_done_in_the_dialog_and_its_opener():
    actions = _record(
        select("A1"),
        ribbon("FormatCellsNumberDialog"),
        dialog("FormatCells", tab="font"),
        dialog("FormatCells", "font_style"),
        dialog("FormatCells", "cancel"),
    )
    assert actions == [select("A1")]


def test_opening_a_tab_then_a_control_of_that_tab_keeps_the_control():
    actions = _record(dialog("FormatCells", tab="alignment"), dialog("FormatCells", "merge_cells"))
    assert actions == [dialog("FormatCells", "merge_cells")]


def test_descriptions_name_what_excel_shows():
    assert describe(ribbon("MergeCells")) == "Bấm Gộp ô"
    assert describe(dialog("FormatCells", "merge_cells")).startswith(
        "Trong hộp thoại Format Cells, tab Alignment"
    )
    assert describe(Action(ActionKind.OTHER, name="Share")).startswith("Bấm “Share”")
    assert Action.from_json(select("A1").to_json()) == select("A1")


def test_formula_typed_once_then_filled_becomes_formula_and_fill_blocks(tmp_path: Path):
    rows: list[list[object]] = [["STT"], [1], [None], [None], [None]]
    actions = _record(select("A3"), edit("A3"), select("A4"), select("A3"), edit("A3:A5"), select("A3:A5"))
    recorded = _build(tmp_path, rows, [["STT"], [1], ["=A2+1"], ["=A3+1"], ["=A4+1"]], actions)
    blocks = recorded.step["blocks"]
    assert [b["kind"] for b in blocks] == ["task", "formula", "fill", "verify"]
    assert (blocks[1]["range"], blocks[1]["formula"], blocks[2]["range"]) == ("A3", "=A2+1", "A4:A5")
    assert "formula_consistent" in {c["type"] for c in blocks[-1]["criteria"]}
    assert recorded.sheet == SHEET and _compiles(recorded) == []


def test_formatting_two_ranges_records_buttons_and_a_red_flag_between(tmp_path: Path):
    rows: list[list[object]] = [["Mã", "Tên"], ["A1", "An"], ["A2", "Bình"]]

    def style(sheet) -> None:
        for cell in sheet["A1:B1"][0]:
            cell.font = Font(bold=True)
        sheet["A2"].fill = PatternFill("solid", fgColor="FFFF00")

    actions = _record(select("A1:B1"), ribbon("Bold"), select("A2"), ribbon("CellFillColorPicker"))
    recorded = _build(tmp_path, rows, rows, actions, style=style)
    blocks = recorded.step["blocks"]
    assert [b["kind"] for b in blocks] == [
        "task",
        "range",
        "ribbon",
        "checkpoint",
        "range",
        "ribbon",
        "verify",
    ]
    assert (blocks[2]["control"], blocks[2]["tab"], blocks[2]["label"]) == ("Bold", "TabHome", "In đậm")
    # Đoạn bấm công cụ đạt khi làm đủ chuỗi thao tác (chọn đúng vùng, bấm đúng nút), không so định dạng
    assert blocks[3]["criteria"] == [{"type": "actions_done"}]
    assert blocks[-1]["criteria"] == [{"type": "actions_done"}]
    assert _compiles(recorded) == []
    script = _script(recorded)
    (step,) = script["steps"]
    assert [c["through"] for c in step["checks"]] == [2, 4]  # Red Flag sau 2 thao tác, cuối bước: cả 4
    assert [g["after"] for g in step["checkpoints"]] == [2]


def test_typing_values_guides_selecting_the_whole_input_range(tmp_path: Path):
    rows: list[list[object]] = [["Tên"], [None], [None]]
    actions = _record(select("A2"), edit("A2"), select("A3"), edit("A3"), select("A4"))
    recorded = _build(tmp_path, rows, [["Tên"], ["An"], ["Bình"]], actions)
    blocks = recorded.step["blocks"]
    assert [b["kind"] for b in blocks] == ["task", "range", "verify"]  # bỏ ô Excel tự chọn sau Enter cuối
    assert blocks[1]["range"] == "A2:A3" and blocks[1]["label"] == "cột Tên"
    assert {c["type"] for c in blocks[-1]["criteria"]} == {"value_equals"}


def test_step_without_a_change_has_no_check_and_lists_unknown_clicks(tmp_path: Path):
    rows: list[list[object]] = [["Tên"]]
    actions = _record(select("A1"), Action(ActionKind.OTHER, name="Share"))
    recorded = _build(tmp_path, rows, rows, actions)
    assert [b["kind"] for b in recorded.step["blocks"]] == ["task", "range"]
    assert recorded.criteria == 0 and recorded.notes[0].startswith("Bấm “Share”")
    assert recorded.step["title"] == "Bước làm mẫu trên Excel"


NEW = "Bảng tính 1"


def test_adding_a_sheet_then_making_a_table_on_it_becomes_two_valid_steps(tmp_path: Path):
    """Lần thử đầu trên máy giảng viên: thêm trang (Excel đặt tạm Sheet1 rồi đổi tên), kẻ viền cả bảng, tô
    nền dòng tiêu đề, gõ tiêu đề. Trước đây thành một bước ở nhóm "Sheet1", Red Flag gom cả nền và chữ (làm
    sau) vào cờ đầu, vùng sau thiếu cờ."""
    thin = Side(style="thin")

    def table(book) -> None:
        sheet = book.create_sheet(NEW)
        for col, text in zip("CDE", ("Stt", "Xin chào", "hello"), strict=True):
            sheet[f"{col}4"] = text
        for row in sheet["C4:F9"]:
            for cell in row:
                cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
        for cell in sheet["C4:F4"][0]:
            cell.fill = PatternFill("solid", fgColor="FFFF00")

    actions = _record(
        select("B2"),
        Action(ActionKind.ADD_SHEET, sheet="Sheet1"),
        select("A1", "Sheet1"),
        Action(ActionKind.SHEET, sheet=NEW),
        select("C4:F9", NEW),
        ribbon("BordersGallery_Dropdown"),
        Action(ActionKind.RIBBON, control="BordersAll", tab="TabHome"),
        select("C4:F4", NEW),
        ribbon("CellFillColorPicker"),
        select("C4", NEW),
        edit("C4", NEW),
        select("D4", NEW),
        edit("D4", NEW),
        select("E4", NEW),
        edit("E4", NEW),
        select("F4", NEW),
    )
    add, work = _build_all(tmp_path, [["x"]], [["x"]], actions, extra=table)
    assert add.sheet == SHEET and work.sheet == NEW
    assert [b["kind"] for b in add.step["blocks"]] == ["task", "range", "sheet", "verify"]
    assert add.step["blocks"][1]["in_guide"] is False  # A1 chỉ là vùng mục tiêu bắt buộc
    assert (add.step["blocks"][2]["sheet"], add.step["blocks"][2]["add"]) == (NEW, True)
    kinds = [b["kind"] for b in work.step["blocks"]]
    assert kinds == [
        *["task", "range", "ribbon", "ribbon", "checkpoint", "range", "ribbon"],
        *["checkpoint", "range", "verify"],
    ]
    flags = [b for b in work.step["blocks"] if b["kind"] == "checkpoint"]
    assert [f["criteria"] for f in flags] == [[{"type": "actions_done"}], [{"type": "actions_done"}]]
    verify = work.step["blocks"][-1]["criteria"]
    assert {c["type"] for c in verify} == {"value_equals", "actions_done"}
    # Giá trị gõ ghi sẵn theo trạng thái làm mẫu, không lấy từ file đáp án (đáp án có thể không có trang này)
    values = {c["range"]: c["expected"] for c in verify if c["type"] == "value_equals"}
    assert values == {
        "C4": {"from": "literal", "value": "Stt"},
        "D4": {"from": "literal", "value": "Xin chào"},
        "E4": {"from": "literal", "value": "hello"},
    }
    assert work.step["blocks"][-2]["range"] == "C4:E4"
    assert _compiles(add, work) == []


def test_an_action_that_changes_nothing_is_still_a_link_of_the_chain(tmp_path: Path):
    rows: list[list[object]] = [["Mã", "Tên"], ["A1", "An"]]

    def style(sheet) -> None:
        sheet["B2"].font = Font(bold=True)

    actions = _record(select("A1"), ribbon("ShapesInsertGallery"), select("B2"), ribbon("Bold"))
    recorded = _build(tmp_path, rows, rows, actions, style=style)
    blocks = recorded.step["blocks"]
    # Chèn hình không đổi ô nào nhưng vẫn là thao tác của chuỗi: Red Flag "đã làm đủ chuỗi" vẫn đặt được
    assert [b["kind"] for b in blocks] == [
        "task",
        "range",
        "ribbon",
        "checkpoint",
        "range",
        "ribbon",
        "verify",
    ]
    assert not recorded.notes
    assert _compiles(recorded) == []


def test_border_like_the_solution_becomes_the_recorded_style(tmp_path: Path):
    """Đoạn không dẫn được (không bấm công cụ) vẫn kiểm viền, nhưng theo kiểu nét vừa làm mẫu, không so với
    file đáp án của bài."""
    thin = Side(style="thin")

    def style(sheet) -> None:
        for row in sheet["A1:B2"]:
            for cell in row:
                cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)

    rows: list[list[object]] = [["x", "y"], ["z", "w"]]
    _book(tmp_path / "a.xlsx", rows)
    _book(tmp_path / "b.xlsx", rows, style=style)
    _, after = read_pair(tmp_path / "a.xlsx", tmp_path / "b.xlsx")
    own = _OwnCriteria(after, SHEET)
    criterion = {"type": "border", "range": "A1:B2", "sides": ["outline", "inside"], "match_solution": True}
    assert own.detach([criterion]) == [
        {"type": "border", "range": "A1:B2", "sides": ["outline", "inside"], "style": "thin"}
    ]


def test_border_on_only_some_sides_becomes_a_check_for_those_sides(tmp_path: Path):
    """Gộp B2:D2 rồi kẻ viền đôi cạnh dưới (đường gạch dưới tiêu đề): trước đây báo "viền ngoài chỉ có ở một
    phần cạnh" và không đặt điều kiện nào."""
    double = Side(style="double")

    def style(sheet) -> None:
        sheet.merge_cells("B2:D2")
        for cell in sheet["B2:D2"][0]:
            cell.border = Border(bottom=double)

    rows: list[list[object]] = [[None], [None]]
    _book(tmp_path / "a.xlsx", rows)
    _book(tmp_path / "b.xlsx", rows, style=style)
    _, after = read_pair(tmp_path / "a.xlsx", tmp_path / "b.xlsx")
    own = _OwnCriteria(after, SHEET)
    criterion = {"type": "border", "range": "B2:D2", "sides": ["outline"], "match_solution": True}
    assert own.detach([criterion]) == [
        {"type": "border", "range": "B2:D2", "sides": ["bottom"], "style": "double"}
    ]
    assert own.notes == []


def test_clicking_a_cell_after_finishing_is_not_guided(tmp_path: Path):
    rows: list[list[object]] = [["Mã", "Tên"], ["A1", "An"]]

    def style(sheet) -> None:
        for cell in sheet["A1:B1"][0]:
            cell.font = Font(bold=True)

    actions = _record(select("A1:B1"), ribbon("Bold"), select("D5"))
    recorded = _build(tmp_path, rows, rows, actions, style=style)
    assert [b["kind"] for b in recorded.step["blocks"]] == ["task", "range", "ribbon", "verify"]


def test_typing_into_a_merged_cell_guides_selecting_the_merged_cell(tmp_path: Path):
    """Gộp B2:D2 rồi gõ luôn: Excel chỉ báo sửa B2, nhưng bấm vào ô gộp thì vùng chọn là B2:D2 — không dẫn
    "Chọn vùng B2" (học viên không chọn riêng được B2 trong ô đã gộp)."""
    rows: list[list[object]] = [[None], [None]]

    def merge(sheet) -> None:
        sheet.merge_cells("B2:D2")

    actions = _record(select("B2:D2"), ribbon("MergeCenter"), edit("B2"))
    recorded = _build(tmp_path, rows, [[None], [None, "Bảng giá"]], actions, style=merge)
    ranges = [b for b in recorded.step["blocks"] if b["kind"] == "range"]
    assert [b["range"] for b in ranges] == ["B2:D2", "B2:D2"]
    assert ranges[1]["instruction"] == "Chọn ô đã gộp B2:D2."
    assert _compiles(recorded) == []
