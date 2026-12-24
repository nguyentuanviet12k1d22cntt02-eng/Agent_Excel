"""Kiểm thử bộ tạo "bài cố ý làm sai" (`wrong_answers.py`) trên snapshot dựng tay và fixture có sẵn."""

import copy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from excel_core.authoring import CheckState, StepProbe, draft_probe, probe_steps
from excel_core.authoring import self_check as authoring_self_check
from excel_core.authoring.suggest import suggest_steps_from_files
from excel_core.authoring.wrong_answers import (
    MAX_PER_STEP,
    SKIP_LIVE_ONLY,
    SKIP_PROCEDURE,
    SKIP_RENAMED_LATER,
    SKIP_SOLUTION_FAILS,
)
from excel_core.diff import Change, ChangeKind
from excel_core.formula import to_r1c1
from excel_core.snapshot import (
    CELL_GROUPS,
    SHEET_GROUPS,
    AlignmentInfo,
    BorderInfo,
    CellSnapshot,
    FontInfo,
    FrozenPanes,
    RangeRead,
    SheetSnapshot,
    TableInfo,
    WorkbookSnapshot,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
NOW = datetime(2026, 12, 24, tzinfo=UTC)


def _sheet(
    name: str = "Bai1",
    cells: dict[str, CellSnapshot] | None = None,
    read_range: str = "A1:Z30",
    **extra: Any,
) -> SheetSnapshot:
    return SheetSnapshot(
        name=name,
        cells=cells or {},
        read_ranges=(RangeRead(read_range, CELL_GROUPS),),
        sheet_groups=SHEET_GROUPS,
        **extra,
    )


def _wb(
    sheets: dict[str, SheetSnapshot],
    names: dict[str, str] | None = None,
) -> WorkbookSnapshot:
    sheet_names = tuple(sheets.keys())
    return WorkbookSnapshot(
        source="openpyxl",
        taken_at=NOW,
        exercise_id=None,
        sheet_names=sheet_names,
        active_sheet=sheet_names[0] if sheet_names else None,
        sheets=sheets,
        names=names if names is not None else {},
    )


def _formula_cell(formula: str, value: float | str, row: int, col: int) -> CellSnapshot:
    kind = "text" if isinstance(value, str) else "number"
    return CellSnapshot(
        value=value,
        value_kind=kind,
        formula=formula,
        formula_r1c1=to_r1c1(formula, row, col),
    )


def _script(steps: list[dict[str, Any]], sheet: str = "Bai1") -> dict[str, Any]:
    return {"exercise": {"sheet": sheet}, "steps": steps}


def test_formula_step_tight_checks_pass_and_dropping_is_formula_misses_hardcoded():
    starter = _wb(
        {
            "Bai1": _sheet(
                cells={
                    "D4": CellSnapshot(value=10.0, value_kind="number"),
                    "E4": CellSnapshot(value=20.0, value_kind="number"),
                    "D5": CellSnapshot(value=30.0, value_kind="number"),
                    "E5": CellSnapshot(value=40.0, value_kind="number"),
                }
            )
        }
    )
    solution = _wb(
        {
            "Bai1": _sheet(
                cells={
                    **starter.sheets["Bai1"].cells,
                    "F4": _formula_cell("=SUM(D4:E4)", 30.0, 4, 6),
                    "F5": _formula_cell("=SUM(D5:E5)", 70.0, 5, 6),
                }
            )
        }
    )
    changes = {"s1": [Change("Bai1", ChangeKind.FORMULA, "F4:F5", "trống", "=SUM(D4:E4)")]}
    tight = _script(
        [
            {
                "id": "s1",
                "checks": [
                    {"type": "is_formula", "range": "F4:F5"},
                    {"type": "formula_uses_function", "range": "F4:F5", "functions": ["SUM"]},
                    {"type": "formula_consistent", "range": "F4:F5"},
                    {"type": "value_equals", "range": "F4:F5", "expected": {"from": "solution"}},
                ],
            }
        ]
    )
    probed = probe_steps(tight, changes, starter, solution)
    assert probed["s1"] == StepProbe(tried=3, missed=(), skipped=None)

    # Bỏ các điều kiện công thức, chỉ còn value_equals: lọt đúng kiểu "gõ số thay cho công thức"
    only_value = _script(
        [
            {
                "id": "s1",
                "checks": [{"type": "value_equals", "range": "F4:F5", "expected": {"from": "solution"}}],
            }
        ]
    )
    loose = probe_steps(only_value, changes, starter, solution)["s1"]
    assert loose.tried == 3
    assert [(m.tag, m.label, m.change_index) for m in loose.missed] == [
        ("formula_hardcoded", "gõ số thay cho công thức", 0)
    ]


@pytest.mark.parametrize(
    ("formula", "fn_name", "extra_check"),
    [
        (
            "=VLOOKUP(B4,$G$4:$H$8,2,0)",
            "VLOOKUP",
            {
                "type": "formula_arguments",
                "range": "C4:C5",
                "function": "VLOOKUP",
                "arguments": [{"position": 4, "value": 0}],
            },
        ),
        (
            "=VLOOKUP(B4,$G$4:$H$8,2,FALSE)",
            "VLOOKUP",
            {"type": "formula_matches_r1c1", "range": "C4:C5", "r1c1": "=VLOOKUP(RC[-1],R4C7:R8C8,2,FALSE)"},
        ),
        (
            "=MATCH(B4,$G$4:$G$8,0)",
            "MATCH",
            {
                "type": "formula_arguments",
                "range": "C4:C5",
                "function": "MATCH",
                "arguments": [{"position": 3, "value": 0}],
            },
        ),
    ],
)
def test_lookup_exact_match_missed_by_value_equals_only_and_caught_by_formula_check(
    formula: str, fn_name: str, extra_check: dict[str, Any]
):
    starter = _wb({"Bai1": _sheet()})
    row5_formula = formula.replace("B4", "B5")
    solution = _wb(
        {
            "Bai1": _sheet(
                cells={
                    "C4": _formula_cell(formula, 100.0, 4, 3),
                    "C5": _formula_cell(row5_formula, 200.0, 5, 3),
                }
            )
        }
    )
    changes = {"s1": [Change("Bai1", ChangeKind.FORMULA, "C4:C5", "trống", formula)]}

    only_val = _script(
        [
            {
                "id": "s1",
                "checks": [
                    {"type": "is_formula", "range": "C4:C5"},
                    {"type": "formula_uses_function", "range": "C4:C5", "functions": [fn_name]},
                    {"type": "value_equals", "range": "C4:C5", "expected": {"from": "solution"}},
                ],
            }
        ]
    )
    loose = probe_steps(only_val, changes, starter, solution)["s1"]
    assert loose.tried == 4
    assert [m.tag for m in loose.missed] == ["formula_lookup_approx"]
    assert fn_name in loose.missed[0].label

    tight = _script([{"id": "s1", "checks": [*only_val["steps"][0]["checks"], extra_check]}])
    assert probe_steps(tight, changes, starter, solution)["s1"].missed == ()


@pytest.mark.parametrize(
    ("checked_sides", "expected_tag", "expected_label"),
    [
        (["top", "left", "right"], "border_missing_bottom", "thiếu viền dưới"),
        (["top", "bottom", "left"], "border_missing_right", "thiếu viền phải"),
    ],
)
def test_border_check_missing_one_side_catches_leak(
    checked_sides: list[str], expected_tag: str, expected_label: str
):
    all_sides = BorderInfo(top="thin", bottom="thin", left="thin", right="thin")
    starter = _wb({"Bai1": _sheet(cells={"B2": CellSnapshot(border=BorderInfo())})})
    solution = _wb({"Bai1": _sheet(cells={"B2": CellSnapshot(border=all_sides)})})
    changes = {"s1": [Change("Bai1", ChangeKind.BORDER, "B2", "không", "viền")]}

    loose = _script([{"id": "s1", "checks": [{"type": "border", "range": "B2", "sides": checked_sides}]}])
    probe = probe_steps(loose, changes, starter, solution)["s1"]
    assert any(m.tag == expected_tag and m.label == expected_label for m in probe.missed)

    tight = _script([{"id": "s1", "checks": [{"type": "border", "range": "B2", "sides": ["outline"]}]}])
    assert probe_steps(tight, changes, starter, solution)["s1"].missed == ()


def test_equal_cells_are_not_counted_and_merged_interior_does_not_false_positive():
    same_font = FontInfo("Calibri", 11.0, True, False, False, "#000000")
    same_cell = CellSnapshot(value=10.0, value_kind="number", font=same_font)
    all_sides = BorderInfo(top="thin", bottom="thin", left="thin", right="thin")
    starter = _wb(
        {
            "Bai1": _sheet(
                cells={
                    "A1": same_cell,
                    "B2": CellSnapshot(value="Tiêu đề", value_kind="text", border=BorderInfo()),
                    "C2": CellSnapshot(border=BorderInfo()),
                }
            )
        }
    )
    solution = _wb(
        {
            "Bai1": _sheet(
                cells={
                    "A1": same_cell,
                    "B2": CellSnapshot(value="Tiêu đề", value_kind="text", border=all_sides),
                    "C2": CellSnapshot(border=all_sides),
                },
                merged=("B2:C2",),
            )
        }
    )
    script = _script(
        [
            {
                "id": "s_same_val",
                "checks": [{"type": "value_equals", "range": "A1", "expected": {"from": "solution"}}],
            },
            {"id": "s_same_font", "checks": [{"type": "font", "range": "A1", "bold": True}]},
            {
                "id": "s_merge",
                "checks": [
                    {"type": "merged", "range": "B2:C2"},
                    {"type": "border", "range": "B2:C2", "sides": ["outline"]},
                ],
            },
        ]
    )
    changes = {
        "s_same_val": [Change("Bai1", ChangeKind.VALUE, "A1", "10", "10")],
        "s_same_font": [Change("Bai1", ChangeKind.FONT, "A1", "đậm", "đậm")],
        "s_merge": [
            Change("Bai1", ChangeKind.MERGED, "B2:C2", "chưa gộp", "B2:C2"),
            Change("Bai1", ChangeKind.BORDER, "B2:C2", "không", "viền"),
        ],
    }
    probed = probe_steps(script, changes, starter, solution)
    # Ô A1 giống nhau giữa đề và lời giải: bỏ phần "còn như đề" (VALUE còn thử sai giá trị; FONT = 0)
    assert probed["s_same_val"].tried == 1 and probed["s_same_val"].missed == ()
    assert probed["s_same_font"] == StepProbe(tried=0, missed=(), skipped=None)
    # Cạnh phải của B2 nằm bên trong vùng gộp B2:C2 -> không thử cạnh nội bộ đó, không báo nhầm
    assert probed["s_merge"].tried > 0 and probed["s_merge"].missed == ()


def test_tolerance_exceeded_so_value_wrong_is_still_caught():
    starter = _wb({"Bai1": _sheet()})
    solution = _wb({"Bai1": _sheet(cells={"B2": CellSnapshot(value=100.0, value_kind="number")})})
    script = _script(
        [
            {
                "id": "s1",
                "checks": [
                    {
                        "type": "value_equals",
                        "range": "B2",
                        "tolerance": 5.0,
                        "expected": {"from": "solution"},
                    }
                ],
            }
        ]
    )
    changes = {"s1": [Change("Bai1", ChangeKind.VALUE, "B2", "trống", "100")]}

    probe = probe_steps(script, changes, starter, solution)["s1"]
    assert probe.tried == 2 and probe.missed == ()


def test_live_only_failing_solution_and_renamed_later_are_skipped():
    starter = _wb({"Bai1": _sheet()}, names={})
    solution = _wb(
        {"Bai1": _sheet(cells={"A1": CellSnapshot(value=1.0, value_kind="number")})},
        names={"DonGia": "Bai1!B2:B5"},
    )
    script = _script(
        [
            {"id": "s_live", "checks": [{"type": "printed_to_pdf"}]},
            {
                "id": "s_fail",
                "checks": [
                    {"type": "value_equals", "range": "A1", "expected": {"from": "literal", "value": 999}}
                ],
            },
            {"id": "s_name_1", "checks": [{"type": "defined_name", "name": "DonGia", "range": "B2:B5"}]},
            {"id": "s_name_2", "checks": [{"type": "defined_name", "name": "DonGia", "range": "B2:B5"}]},
        ]
    )
    changes = {
        "s_name_1": [Change("Bai1", ChangeKind.DEFINED_NAME, None, "", "DonGia = Bai1!$B$2:$B$5")],
        "s_name_2": [Change("Bai1", ChangeKind.DEFINED_NAME, None, "", "DonGia = Bai1!$B$2:$B$5")],
    }
    probed = probe_steps(script, changes, starter, solution)
    assert probed["s_live"] == StepProbe(0, (), SKIP_LIVE_ONLY)
    assert probed["s_fail"] == StepProbe(0, (), SKIP_SOLUTION_FAILS)
    assert probed["s_name_1"] == StepProbe(0, (), SKIP_RENAMED_LATER)
    assert probed["s_name_2"] == StepProbe(1, (), None)


def test_procedure_skips_operation_sheet_but_still_probes_other_sheets():
    starter = _wb({"Trang1": _sheet("Trang1"), "Trang2": _sheet("Trang2")})
    solution = _wb(
        {
            "Trang1": _sheet("Trang1", cells={"B2": CellSnapshot(value=5.0, value_kind="number")}),
            "Trang2": _sheet("Trang2", cells={"B2": CellSnapshot(value=9.0, value_kind="number")}),
        }
    )
    script = _script(
        [
            {
                "id": "s_op",
                "operation": {"action": "insert", "axis": "rows", "at": 2, "count": 1},
                "targets": {"cells": [{"sheet": "Trang1", "range": "2:2", "role": "target"}]},
                "checks": [
                    {
                        "type": "value_equals",
                        "sheet": "Trang1",
                        "range": "B2",
                        "expected": {"from": "solution"},
                    }
                ],
            },
            {
                "id": "s_same_sheet",
                "targets": {"cells": [{"sheet": "Trang1", "range": "B2", "role": "target"}]},
                "checks": [
                    {
                        "type": "value_equals",
                        "sheet": "Trang1",
                        "range": "B2",
                        "expected": {"from": "solution"},
                    }
                ],
            },
            {
                "id": "s_other_sheet",
                "targets": {"cells": [{"sheet": "Trang2", "range": "B2", "role": "target"}]},
                "checks": [
                    {
                        "type": "value_equals",
                        "sheet": "Trang2",
                        "range": "B2",
                        "expected": {"from": "solution"},
                    }
                ],
            },
        ],
        sheet="Trang1",
    )
    changes = {
        "s_same_sheet": [Change("Trang1", ChangeKind.VALUE, "B2", "trống", "5")],
        "s_other_sheet": [Change("Trang2", ChangeKind.VALUE, "B2", "trống", "9")],
    }
    probed = probe_steps(script, changes, starter, solution)
    assert probed["s_op"] == StepProbe(0, (), SKIP_PROCEDURE)
    assert probed["s_same_sheet"] == StepProbe(0, (), SKIP_PROCEDURE)
    assert probed["s_other_sheet"] == StepProbe(2, (), None)


def test_sheet_and_workbook_mutations_caps_and_immutability():
    starter = _wb({"Bai1": _sheet("Bai1")})
    solution = _wb(
        {
            "Bai1": _sheet(
                "Bai1",
                cells={f"A{i}": CellSnapshot(value=float(i), value_kind="number") for i in range(1, 15)},
                frozen=FrozenPanes(rows=1, cols=0),
                tables=(TableInfo(name="tb1", range="A1:A14"),),
            ),
            "BaoCao": _sheet("BaoCao"),
        }
    )
    before = copy.deepcopy(solution)
    script = _script(
        [
            {"id": "s_freeze", "checks": [{"type": "freeze_panes", "frozen_rows": 1}]},
            {"id": "s_sheet", "checks": [{"type": "sheet_exists", "name_pattern": "^BaoCao$"}]},
            {"id": "s_table", "checks": [{"type": "excel_table", "range": "A1:A14"}]},
            {
                "id": "s_many",
                "checks": [{"type": "value_equals", "range": "A1:A14", "expected": {"from": "solution"}}],
            },
        ]
    )
    changes = {
        "s_freeze": [Change("Bai1", ChangeKind.FREEZE_PANES, None, "không", "1 dòng")],
        "s_sheet": [Change("BaoCao", ChangeKind.SHEET_ADDED, None, "", "BaoCao")],
        "s_table": [
            Change("Bai1", ChangeKind.TABLE, "A1:A14", "", "tb1"),
            Change("Bai1", ChangeKind.COL_INSERTED, "Z:Z", "", "chèn"),
        ],
        "s_many": [Change("Bai1", ChangeKind.VALUE, f"A{i}", "trống", str(i)) for i in range(1, 15)],
    }
    probed = probe_steps(script, changes, starter, solution)
    assert probed["s_freeze"] == StepProbe(1, (), None)
    assert probed["s_sheet"] == StepProbe(1, (), None)
    assert probed["s_table"] == StepProbe(1, (), None)
    assert probed["s_many"].tried == MAX_PER_STEP and probed["s_many"].missed == ()
    # Snapshot lời giải không bị sửa sau khi thăm dò
    assert solution == before


def test_draft_probe_reads_files_once_on_real_fixtures(monkeypatch: pytest.MonkeyPatch):
    folder = FIXTURES / "authoring" / "cong-thuc"
    starter, solution = folder / "de.xlsx", folder / "dap-an.xlsx"
    suggestions = suggest_steps_from_files(starter, solution)
    doc = suggestions.doc("Bảng lương", "Bang_luong")
    changes_by_step = {item.step["id"]: item.changes for item in suggestions.steps}

    real_read = authoring_self_check.read_workbook
    reads = 0

    def counting_read(*args: Any, **kwargs: Any) -> Any:
        nonlocal reads
        reads += 1
        return real_read(*args, **kwargs)

    monkeypatch.setattr(authoring_self_check, "read_workbook", counting_read)
    report, probes = draft_probe(doc, "cong-thuc", changes_by_step, starter, solution)

    assert reads == 2  # mỗi file (đề, đáp án) chỉ đọc thành snapshot đúng một lần
    assert report.compiled
    assert all(r.state in {CheckState.PASSED, CheckState.NEEDS_EXCEL} for r in report.results)
    assert len(probes) == len(suggestions.steps) == 3
    for probe in probes.values():
        assert probe.skipped is None
        assert probe.tried > 0
        assert probe.missed == ()


def test_draft_probe_skips_procedural_steps_on_real_fixture():
    folder = FIXTURES / "quy-trinh" / "b06"
    starter, solution = folder / "de.xlsx", folder / "dap-an.xlsx"
    suggestions = suggest_steps_from_files(starter, solution)
    doc = suggestions.doc("Bài 06", "Bài tập")
    changes_by_step = {item.step["id"]: item.changes for item in suggestions.steps}

    report, probes = draft_probe(doc, "b06", changes_by_step, starter, solution)

    assert report.compiled
    assert any(p.skipped == SKIP_PROCEDURE for p in probes.values())


def test_general_alignment_that_looks_the_same_is_not_a_mistake():
    left = AlignmentInfo("left", "bottom", False)
    starter = _wb(
        {"Bai1": _sheet("Bai1", {"A1": CellSnapshot("Mã", "text"), "A2": CellSnapshot(1, "number")})}
    )
    solution = _wb(
        {
            "Bai1": _sheet(
                "Bai1",
                {
                    "A1": CellSnapshot("Mã", "text", alignment=left),
                    "A2": CellSnapshot(1, "number", alignment=left),
                },
            )
        }
    )
    script = _script(
        [{"id": "s1", "checks": [{"type": "alignment", "range": "A1:A2", "horizontal": ["left"]}]}]
    )
    changes = [Change("Bai1", ChangeKind.ALIGNMENT, "A1:A2", "general", "left")]
    probe = probe_steps(script, {"s1": changes}, starter, solution)["s1"]
    assert (probe.tried, probe.missed) == (1, ())  # chỉ ô số để General mới là làm sai


def test_free_answer_is_reported_as_not_graded():
    starter = _wb({"Bai1": _sheet("Bai1", {})})
    solution = _wb({"Bai1": _sheet("Bai1", {"A1": CellSnapshot("Vì địa chỉ tương đối", "text")})})
    script = _script([{"id": "s1", "checks": [{"type": "answered", "range": "A1"}]}])
    probe = probe_steps(script, {"s1": [Change("Bai1", ChangeKind.VALUE, "A1", "", "x")]}, starter, solution)[
        "s1"
    ]
    assert [wrong.tag for wrong in probe.missed] == ["answer_not_graded"]
