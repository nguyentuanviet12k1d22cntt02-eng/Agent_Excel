"""Đánh giá tiến độ Desktop trên quy trình nhiều bước từ Backend với LLM giả."""

import dataclasses
import json
from pathlib import Path

import pytest

from excel_core.procedure import Operation, simulate, with_sheet
from excel_core.readers import read_workbook
from excel_core.snapshot import CELL_GROUPS, CellSnapshot, RangeRequest, ReadRequest
from tutor_desktop.agent.preview_session import PreviewSession

ROOT = Path(__file__).resolve().parents[3]
BOOKS = ROOT / "packages/excel_core/tests/fixtures/quy-trinh"
SCRIPTS = Path(__file__).parent / "fixtures"
SHEET = "Bài tập"
REQUEST = ReadRequest((RangeRequest(SHEET, "A1:P16", CELL_GROUPS),))


@pytest.fixture
def preview():
    script = json.loads((SCRIPTS / "b01-procedure.json").read_text(encoding="utf-8"))
    starter = read_workbook(BOOKS / "b01/de.xlsx", REQUEST)
    ops = [Operation.from_json(step["operation"]) for step in script["steps"]]
    return PreviewSession(script, {}, starter), [starter, *simulate(starter, SHEET, ops)]


def _changed(state, action, lines, axis="cols"):
    op = Operation.from_json({"action": action, "axis": axis, "lines": lines})
    (current,) = simulate(state, SHEET, [op])
    return current


def test_preview_advances_by_state_without_selection_or_menu_and_rewinds(preview):
    session, states = preview
    assert not session.evaluate(states[0]).advanced
    assert session.evaluate(states[1]).advanced
    assert session.evaluate(states[2]).advanced
    result = session.evaluate(states[1])
    assert result.rewound_to == 1 and session.index == 1
    for state in states[2:]:
        assert session.evaluate(state).advanced
    assert session.finished


def test_preview_does_not_advance_for_an_action_in_the_wrong_order(preview):
    session, states = preview

    result = session.evaluate(_changed(states[0], "insert", ["H"]))

    assert not result.advanced
    assert session.index == 0
    assert result.deviation


@pytest.mark.parametrize(
    ("before", "action", "lines", "mentioned"),
    [
        (0, "hide", ["D", "F"], "D"),
        (1, "insert", ["F"], "chèn cột F"),  # PH-20: dải cột trống D–F, chèn trước "Nhóm" là cột F
        (
            5,
            "delete",
            ["D", "E", "I"],
            "xóa cột I",
        ),  # PH-21: số cột vẫn bằng mong đợi nhưng mất cột "Số lượng"
    ],
)
def test_preview_stays_at_the_current_step_on_a_wrong_operation(preview, before, action, lines, mentioned):
    session, states = preview
    for state in states[1 : before + 1]:
        assert session.evaluate(state).advanced

    result = session.evaluate(_changed(states[before], action, lines))

    assert not result.advanced and session.index == before
    assert any(mentioned in message for message in result.deviation), result


def test_unrelated_column_width_does_not_count_as_structure_deviation(preview):
    session, states = preview
    starter = states[0]
    sheet = starter.sheet(SHEET)
    changed = with_sheet(starter, dataclasses.replace(sheet, col_widths={**sheet.col_widths, "C": 25}))

    result = session.evaluate(changed)

    assert not result.deviation and not result.advanced and session.index == 0


def test_preview_detects_an_extra_unhidden_column():
    # PH-22: điều kiện của bước (cột E hiện) đạt nhưng hiện thừa cột F: chưa qua bước, báo đúng cột
    starter = read_workbook(BOOKS / "a15/de.xlsx", REQUEST)
    script = json.loads((SCRIPTS / "a15-procedure.json").read_text(encoding="utf-8"))
    session = PreviewSession(script, {}, starter)

    result = session.evaluate(_changed(starter, "unhide", ["E", "F"]))

    assert not result.advanced and session.index == 0
    assert result.deviation == ("cột F đang hiện",)


def test_extra_cell_outside_the_table_does_not_count_as_structure_deviation(preview):
    session, states = preview
    starter = states[0]
    sheet = starter.sheet(SHEET)
    changed = with_sheet(
        starter,
        dataclasses.replace(sheet, cells={**sheet.cells, "M15": CellSnapshot(value=42, value_kind="number")}),
    )

    result = session.evaluate(changed)

    assert not result.deviation and not result.advanced and session.index == 0
