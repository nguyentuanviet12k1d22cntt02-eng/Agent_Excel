"""Soạn bước bằng cách làm mẫu trên Excel (T6.13): gộp thao tác đang ghi và dựng bước authoring/1."""

from itertools import count
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from excel_core.authoring import compile_authoring
from excel_core.authoring.record import Action, ActionKind, add_action, build_step, describe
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


def _book(path: Path, rows: list[list[object]], style=None) -> Path:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = SHEET
    for row in rows:
        sheet.append(row)
    if style:
        style(sheet)
    book.save(path)
    return path


def _build(tmp_path: Path, before_rows, after_rows, actions, *, style=None):
    before = _book(tmp_path / "truoc.xlsx", before_rows)
    after = _book(tmp_path / "sau.xlsx", after_rows, style)
    return build_step(actions, *read_pair(before, after), step_id="rec_1", new_id=_ids(), default_sheet=SHEET)


def _compiles(step: dict) -> list:
    doc = {"format": FORMAT, "exercise": {"title": "Ghi", "sheet": SHEET}, "groups": []}
    doc["groups"].append({"id": "g1", "sheet": SHEET, "steps": [step]})
    return [issue for issue in compile_authoring(doc, "ghi-thu").issues if issue.level == "error"]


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
    assert recorded.sheet == SHEET and _compiles(recorded.step) == []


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
    assert [c["type"] for c in blocks[3]["criteria"]] == ["font"]
    assert [c["type"] for c in blocks[-1]["criteria"]] == ["fill"]
    assert _compiles(recorded.step) == []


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
