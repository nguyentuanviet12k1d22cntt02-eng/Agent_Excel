"""Kịch bản theo quy trình trong đề (T5.9): AI chép quy trình, code làm thử trên file đề và kiểm khớp đáp án,
mỗi thao tác thành một bước kiểm theo trạng thái ngay sau thao tác. Bài nhỏ kiểu bài 06: hiện cột E đang ẩn
rồi xóa hai cột trống D, E."""

import dataclasses
import json
import re
from pathlib import Path
from typing import Any

import openpyxl
import pytest

from excel_core.checks import CheckStatus
from excel_core.procedure import Operation, ProcedureError, map_line, resolve_sizes, simulate, with_sheet
from excel_core.readers import read_workbook
from excel_core.script.grade import grade, grade_files
from excel_core.script.self_check import self_check_files, self_check_request
from tutor_backend.ai.exercise_analysis import analyze_exercise
from tutor_backend.ai.llm_client import LLMOutputError, LLMResponse
from tutor_backend.ai.plan import Plan, PlanStep, plan_issues
from tutor_backend.ai.procedure import extract_procedure, guide, parse_procedure, wants_procedure
from tutor_backend.ai.script_agent import GenerationOutcome, generate_script
from tutor_backend.ai.script_builder import ExerciseInfo

SHEET = "Bài tập"
HEADERS = ("Mã hàng", "Tên hàng", "Số lượng", "Đơn giá")
PROMPT = "Hiển thị cột E. Xóa các cột trống D, E."


def build(path: Path, gap: int, hidden: str | None = None) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = SHEET
    ws["B2"] = "DANH SÁCH HÀNG"
    ws.merge_cells(start_row=2, start_column=2, end_row=2, end_column=5 + gap)
    rows = (HEADERS, ("A01", "Bút", 10, 5000), ("A02", "Vở", 20, 12000))
    for row, values in enumerate(rows, start=4):
        for index, value in enumerate(values):
            ws.cell(row, 2 + index + (gap if index >= 2 else 0), value)
    if hidden:
        ws.column_dimensions[hidden].hidden = True
    wb.save(path)
    return path


@pytest.fixture
def files(tmp_path: Path) -> tuple[Path, Path]:
    return build(tmp_path / "de.xlsx", gap=2, hidden="E"), build(tmp_path / "dap-an.xlsx", gap=0)


def operation(instruction: str, action: str, lines: list[str], side: str = "none") -> dict[str, Any]:
    return {
        "instruction": instruction,
        "action": action,
        "axis": "cols",
        "lines": lines,
        "side": side,
        "count": None,
        "size": None,
    }


RIGHT = {
    "operations": [
        operation("Hiển thị cột E", "unhide", ["E"]),
        operation("Xóa các cột trống D, E", "delete", ["D", "E"]),
    ]
}
FORGOT_UNHIDE_AND_E = {"operations": [operation("Xóa cột trống", "delete", ["D"])]}


class FakeLLM:
    model = "fake-model"

    def __init__(self, responses: list[object]) -> None:
        self.responses = list(responses)
        self.requests: list[tuple[str, str]] = []

    def complete_json(self, system: str, user: str, schema: dict, schema_name: str) -> LLMResponse:
        self.requests.append((schema_name, user))
        return LLMResponse(self.responses.pop(0), prompt_tokens=100, completion_tokens=50, duration_ms=5)


def test_insert_after_a_column_becomes_insert_before_the_next():
    (step,) = parse_procedure({"operations": [operation("Chèn cột sau G", "insert", ["G"], "after")]})
    assert step.operation.to_json() == {"action": "insert", "axis": "cols", "lines": ["H"]}
    with pytest.raises(ProcedureError, match="thao tác 1"):
        parse_procedure({"operations": [operation("Ẩn cột", "hide", ["G7"])]})


def test_wrong_procedure_is_sent_back_and_the_fixed_one_becomes_steps(files: tuple[Path, Path]):
    analysis = analyze_exercise(*files, SHEET)
    assert wants_procedure(analysis, PROMPT)
    llm = FakeLLM([FORGOT_UNHIDE_AND_E, RIGHT])

    outcome = extract_procedure(analysis, "Bài cột", PROMPT, None, llm, max_attempts=3)

    assert outcome.attempts == 2 and outcome.operations == 2 and outcome.issues == []
    assert "còn phải" in llm.requests[1][1]  # lỗi gửi lại AI: làm hết mà bảng vẫn khác đáp án
    assert outcome.analysis is not None
    p1, p2 = outcome.analysis.changes  # không còn khác biệt nào ngoài quy trình
    assert (p1.id, p1.kind, p1.operation) == (
        "p1",
        "col_hidden",
        {"action": "unhide", "axis": "cols", "lines": ["E"]},
    )
    assert p1.range == "D2:F6" and "kẹp cột E" in p1.label  # khoanh hai cột kẹp cột đang ẩn
    assert p1.checks == (
        {"type": "row_col_hidden", "cols": "E", "hidden": False, "description": "Cột E đang hiện."},
    )
    assert p2.operation == {"action": "delete", "axis": "cols", "lines": ["D", "E"]}
    assert [c["range"] for c in p2.checks] == ["C4", "D4", "E4"]  # Tên hàng giữ chỗ, Số lượng/Đơn giá dời
    assert p2.codes() == ["wrong_value", "empty"]
    # Chuỗi thao tác dẫn từng bước: chọn đúng cột (hiện cột E: kéo D → F) rồi nút, mục menu
    steps = [g.get("lines") or g["control"] for g in p1.guide]
    assert steps == [["D", "E", "F"], "FormatCellsMenu", "HideUnhideMenu", "ColumnsUnhide"]
    assert p1.guide[1]["tab"] == "TabHome" and "tab" not in p1.guide[2]
    assert [g.get("lines") or g["control"] for g in p2.guide] == [
        ["D", "E"],
        "TableDeleteRowsAndColumnsMenu_Dropdown",
        "SheetColumnsDelete",
    ]
    assert (
        outcome.analysis.global_checks == ()
    )  # dữ liệu dời chỗ giữa chừng: không kiểm giữ nguyên theo địa chỉ


def plan_step(title: str, ids: tuple[str, ...]) -> PlanStep:
    return PlanStep(
        title=title,
        task=f"{title}.",
        change_ids=ids,
        ui_controls=("FormatCellsMenu",),
        hint_orientation="Nhớ lại yêu cầu của đề.",
        hint_tool="Dùng nhóm Cells trên thẻ Home.",
        hint_location="Chọn vùng được khoanh rồi bấm nút được khoanh.",
        hint_detailed="Làm như sau:",
        actions=("Kéo chọn các cột được khoanh.", "Bấm lệnh trên thẻ Home."),
        alternative=None,
        feedback=(),
        reference_ids=(),
    )


def test_procedure_steps_must_stay_separate_and_in_order(files: tuple[Path, Path]):
    analysis = extract_procedure(
        analyze_exercise(*files, SHEET), "Bài cột", PROMPT, None, FakeLLM([RIGHT]), 1
    ).analysis
    assert analysis is not None

    def issues(*steps: PlanStep) -> list[str]:
        return plan_issues(Plan("Tóm tắt", (), "Xong", steps), analysis)

    assert issues(plan_step("Hiện cột E", ("p1",)), plan_step("Xóa cột", ("p2",))) == []
    assert any("bước riêng" in i for i in issues(plan_step("Cả hai", ("p1", "p2"))))
    assert any("đúng thứ tự" in i for i in issues(plan_step("Xóa cột", ("p2",)), plan_step("Hiện", ("p1",))))


def plan_json(*steps: tuple[str, list[str]], feedback: bool = True) -> dict[str, Any]:
    return {
        "summary": "Thao tác với cột.",
        "skills": ["sheet_structure"],
        "completion_message": "Xong rồi!",
        "steps": [
            {
                "title": title,
                "task": f"{title}.",
                "change_ids": ids,
                "ui_controls": ["FormatCellsMenu"],
                "hint_orientation": "Nhớ lại yêu cầu của đề.",
                "hint_tool": "Dùng nhóm Cells trên thẻ Home.",
                "hint_location": "Chọn vùng được khoanh rồi bấm nút được khoanh.",
                "hint_detailed": "Làm như sau:",
                "actions": ["Kéo chọn các cột được khoanh.", "Bấm lệnh trên thẻ Home."],
                "alternative": None,
                "feedback": [{"code": "wrong_value", "message": "Các cột chưa xóa đúng."}]
                if feedback
                else [],
                "reference_ids": [],
            }
            for title, ids in steps
        ],
    }


def test_generated_script_follows_the_procedure_and_passes_self_check(files: tuple[Path, Path]):
    llm = FakeLLM([RIGHT, plan_json(("Hiện cột E", ["p1"]), ("Xóa các cột trống", ["p2"]))])
    info = ExerciseInfo("bai-cot", "Bài cột", SHEET, PROMPT)
    stages: list[str] = []

    outcome = generate_script(analyze_exercise(*files, SHEET), info, [], llm, files, 3, stages.append)

    assert outcome.ok, outcome.remaining_issues
    assert stages == ["procedure", "llm", "self_check"]
    assert outcome.script is not None
    assert [s.get("operation", {}).get("action") for s in outcome.script["steps"]] == ["unhide", "delete"]
    assert [t["range"] for t in outcome.script["steps"][1]["targets"]["cells"]] == ["D2:E6"]
    assert outcome.report is not None and outcome.report["generation"]["procedure"]["operations"] == 2
    assert outcome.prompt_tokens == 200  # gồm cả lần AI chép quy trình


def test_procedure_that_never_matches_falls_back_to_the_diff(files: tuple[Path, Path]):
    analysis = analyze_exercise(*files, SHEET)
    ids = [c.id for c in analysis.changes]
    llm = FakeLLM(
        [FORGOT_UNHIDE_AND_E, FORGOT_UNHIDE_AND_E, plan_json(("Xóa các cột trống", ids), feedback=False)]
    )
    info = ExerciseInfo("bai-cot", "Bài cột", SHEET, PROMPT)

    outcome = generate_script(analysis, info, [], llm, files, 2)

    assert outcome.script is not None and all("operation" not in s for s in outcome.script["steps"])
    assert outcome.report is not None
    assert any("chưa dựng được" in w for w in outcome.report["warnings"])


_CASE_DIR = Path(__file__).resolve().parents[4] / "packages/excel_core/tests/fixtures"
_CASES = json.loads((_CASE_DIR / "procedure_cases.json").read_text(encoding="utf-8-sig"))
_CHECK_TYPES = {
    "hide": "row_col_hidden",
    "unhide": "row_col_hidden",
    "resize": "row_col_size",
    "insert": "value_equals",
    "delete": "value_equals",
}
_MENU_CHAINS = {
    "cols": {
        "hide": ("FormatCellsMenu", "HideUnhideMenu", "ColumnsHide"),
        "unhide": ("FormatCellsMenu", "HideUnhideMenu", "ColumnsUnhide"),
        "insert": ("InsertCellstMenu_Dropdown", "SheetColumnsInsert"),
        "delete": ("TableDeleteRowsAndColumnsMenu_Dropdown", "SheetColumnsDelete"),
        "resize": ("FormatCellsMenu", "ColumnWidth"),
    },
    "rows": {
        "hide": ("FormatCellsMenu", "HideUnhideMenu", "RowsHide"),
        "unhide": ("FormatCellsMenu", "HideUnhideMenu", "RowsUnhide"),
        "insert": ("InsertCellstMenu_Dropdown", "SheetRowsInsert"),
        "delete": ("TableDeleteRowsAndColumnsMenu_Dropdown", "SheetRowsDelete"),
        "resize": ("FormatCellsMenu", "RowHeight"),
    },
}


def _matrix_files(case: str) -> tuple[Path, Path]:
    folder = _CASE_DIR / "quy-trinh" / case.lower()
    return folder / "de.xlsx", folder / "dap-an.xlsx"


def _matrix_procedure(case: str) -> dict[str, Any]:
    items = []
    for step in _CASES[case]["steps"]:
        item = operation(step["instruction"], step["action"], step["lines"])
        item.update(axis=step["axis"], count=step.get("count"))
        if "after" in step:
            item.update(side="after", lines=[step["after"]])
        if "sizes" in step and not step.get("implicit_size"):
            item["size"] = next(iter(step["sizes"].values()))
        items.append(item)
    return {"operations": items}


class _MatrixLLM(FakeLLM):
    """Chép thao tác soạn sẵn và chia đúng một mục thành một bước theo mã Backend đưa ra."""

    def __init__(self, procedure_responses: list[object]) -> None:
        super().__init__(procedure_responses)

    def complete_json(self, system: str, user: str, schema: dict, schema_name: str) -> LLMResponse:
        if schema_name == "tutor_procedure":
            item = self.responses[0]
            if isinstance(item, LLMOutputError):
                self.requests.append((schema_name, user))
                self.responses.pop(0)
                raise item
            return super().complete_json(system, user, schema, schema_name)
        self.requests.append((schema_name, user))
        ids = list(dict.fromkeys(re.findall(r"^([pc][0-9]+) \| ", user, re.MULTILINE)))
        return LLMResponse(
            plan_json(*[(f"Thao tác {i}", [key]) for i, key in enumerate(ids, 1)], feedback=False), 100, 50, 5
        )


def _run_matrix(case: str, llm: FakeLLM | None = None, attempts: int = 1) -> GenerationOutcome:
    paths = _matrix_files(case)
    info = ExerciseInfo("quy-trinh-" + case.lower(), "Bảng kê hàng hóa", SHEET)
    llm = llm or _MatrixLLM([_matrix_procedure(case)] * attempts)
    return generate_script(analyze_exercise(*paths, SHEET), info, [], llm, paths, attempts)


def _procedure_steps(outcome: GenerationOutcome) -> list[dict[str, Any]]:
    assert outcome.script is not None, outcome.remaining_issues
    return [s for s in outcome.script["steps"] if "operation" in s]


_FLOW_FAILURES = {
    "A24": "PH-03: chèn sau cột cuối không tạo diff",
    "A28": "PH-03: chèn sau dòng cuối không tạo diff",
    "A33": "PH-04: sinh thêm bước gộp ô sau khi đã xóa đúng cột",
    "A47": "PH-01: Excel hiện cột ẩn khi đổi độ rộng",
    "B01": "PH-06: chấm vượt các bước chưa thực hiện",
    "B02": "PH-04: sinh thêm bước gộp ô sau khi đã xóa đúng cột",
    "B03": "PH-05: bỏ quy trình nếu các thao tác triệt tiêu nhau",
    "B07": "PH-09: lấy cùng độ rộng cuối cho hai bước",
    "B09": "PH-07: điều kiện xóa cột cuối đạt sẵn",
    "B11": "PH-05: thay đổi kích thước cột ẩn không tạo diff",
}


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(c, marks=pytest.mark.xfail(strict=True, reason=_FLOW_FAILURES[c], raises=AssertionError))
        if c in _FLOW_FAILURES
        else c
        for c in _CASES
        if c != "B08-31"
    ],
)
def test_procedure_matrix_generates_and_grades_each_action(case: str):
    files = _matrix_files(case)
    outcome = _run_matrix(case)
    expected = _CASES[case]["steps"]
    assert outcome.ok, outcome.remaining_issues
    assert outcome.script and outcome.report
    assert outcome.report["schema_ok"] and not outcome.report["errors"]
    assert outcome.report["generation"].get("procedure", {}).get("operations", 0) == len(expected)
    script = outcome.script
    steps = _procedure_steps(outcome)
    assert script["steps"][: len(expected)] == steps
    request = self_check_request(script, *files)
    starter, solution = (read_workbook(path, request) for path in files)
    sizes = solution.sheet(SHEET)
    for index, (step, want) in enumerate(zip(steps, expected, strict=True)):
        actual = step["operation"]
        assert {k: actual[k] for k in ("action", "axis", "lines")} == {
            k: want[k] for k in ("action", "axis", "lines")
        }
        assert actual.get("count", 1) == want.get("count", 1)
        if "sizes" in want:
            expected_sizes = want["sizes"]
            if want.get("implicit_size") and case != "B07":
                remaining = [Operation.from_json(item) for item in expected[index + 1 :]]
                op = Operation.from_json(want)
                expected_sizes = {
                    op.name(line): round(sizes.col_widths[op.name(map_line(remaining, line))], 2)
                    for line in op.lines
                }
            assert actual["sizes"] == expected_sizes
        assert {c["type"] for c in step["checks"]} == {_CHECK_TYPES[want["action"]]}
    assert not any(step.status == CheckStatus.PASSED for step in grade_files(script, files[0], *files).steps)
    assert all(step.status == CheckStatus.PASSED for step in grade_files(script, files[1], *files).steps)
    for number, state in enumerate(
        simulate(starter, SHEET, [Operation.from_json(s["operation"]) for s in steps]), 1
    ):
        # Một lần đọc file bài làm có cùng vùng yêu cầu ở mọi trạng thái.
        current = with_sheet(
            state, dataclasses.replace(state.sheet(SHEET), read_ranges=starter.sheet(SHEET).read_ranges)
        )
        grades = grade(script, current, starter, solution).steps[: len(steps)]
        assert [g.status == CheckStatus.PASSED for g in grades] == [i < number for i in range(len(steps))], (
            number
        )
    if case == "B06":
        assert not script.get("global_checks")
        assert len(script["steps"]) > len(expected)
    if case == "B10":
        assert len(script["steps"]) == len(expected)


@pytest.mark.parametrize("case", list(_CASES))
def test_generated_guide_uses_expected_selection_and_ribbon_commands(case: str):
    # Kiểm riêng chuỗi dẫn của thao tác, kể cả khi giai đoạn sinh bỏ quy trình.
    starter, solution = map(read_workbook, _matrix_files(case))
    state = starter
    for step in _CASES[case]["steps"]:
        operation = Operation.from_json(step)
        if step.get("autofit"):
            operation = resolve_sizes([dataclasses.replace(operation, sizes={})], solution.sheet(SHEET))[0]
        select, *clicks = guide(operation, state.sheet(SHEET))
        assert select["axis"] == step["axis"]
        assert select["lines"] == step.get("select", step["lines"])
        assert tuple(click["control"] for click in clicks) == _MENU_CHAINS[step["axis"]][step["action"]]
        assert clicks[0]["tab"] == "TabHome"
        assert all("tab" not in click for click in clicks[1:])
        if operation.action == "resize":
            assert all(
                f"{size:g}".replace(".", ",") in clicks[-1]["text"] for size in operation.sizes.values()
            )
        (state,) = simulate(state, SHEET, [operation])


def test_procedure_with_31_actions_falls_back_with_warning():
    llm = _MatrixLLM([_matrix_procedure("B08-31")])
    outcome = _run_matrix("B08-31", llm)
    assert outcome.script is not None and not _procedure_steps(outcome)
    assert outcome.report and any("quá nhiều thao tác (31)" in w for w in outcome.report["warnings"])


def test_empty_procedure_falls_back_without_warning():
    outcome = _run_matrix("A01", _MatrixLLM([{"operations": []}]))
    assert outcome.ok and not _procedure_steps(outcome)
    assert outcome.report and outcome.report["generation"]["procedure"]["issues"] == []
    assert not any("chưa dựng được" in w for w in outcome.report["warnings"])


def test_unusable_procedure_response_is_retried_and_tokens_are_counted():
    failure = LLMOutputError("AI trả về nội dung rỗng", 11, 7, 13)
    llm = _MatrixLLM([failure, _matrix_procedure("A01")])
    outcome = _run_matrix("A01", llm, attempts=2)
    assert outcome.ok and len(_procedure_steps(outcome)) == 1
    assert (outcome.prompt_tokens, outcome.completion_tokens, outcome.llm_ms) == (211, 107, 23)
    assert str(failure) in llm.requests[1][1]


@pytest.mark.parametrize(
    "bad",
    [
        {"lines": ["5"]},
        {"lines": ["E:G"]},
        {"action": "insert", "lines": ["E", "F"]},
        pytest.param(
            {"action": "insert", "lines": ["E"], "count": 0},
            marks=pytest.mark.xfail(
                strict=True, reason="PH-10: chèn 0 bị đổi thành chèn 1", raises=AssertionError
            ),
        ),
        {"action": "explode"},
    ],
)
def test_invalid_procedure_values_are_sent_back_to_the_model(bad: dict):
    item = _matrix_procedure("A01")["operations"][0]
    llm = _MatrixLLM([{"operations": [{**item, **bad}]}, _matrix_procedure("A01")])
    outcome = _run_matrix("A01", llm, attempts=2)
    assert outcome.ok and len(_procedure_steps(outcome)) == 1
    assert "thao tác 1" in llm.requests[1][1]


@pytest.mark.parametrize(
    ("case", "bad_action", "message"),
    [
        ("A01", "unhide", "Thao tác 1: Cột F đang không ẩn"),
        ("A10", "hide", "Thao tác 1: Cột E đã ẩn sẵn"),
    ],
)
def test_meaningless_operation_error_names_the_action_number(case: str, bad_action: str, message: str):
    payload = _matrix_procedure(case)
    item = {**payload["operations"][0], "action": bad_action}
    llm = _MatrixLLM([{"operations": [item]}, payload])
    outcome = _run_matrix(case, llm, attempts=2)
    assert outcome.ok and message in llm.requests[1][1]


@pytest.mark.parametrize("error", ["gộp", "thứ tự", "chưa thuộc bước"])
def test_bad_procedure_plan_is_repaired_or_returns_the_draft(error: str):
    case = "B01"
    valid = [(f"Thao tác {i}", [f"p{i}"]) for i in range(1, 7)]
    wrong = {
        "gộp": [("Cả hai", ["p1", "p2"]), *valid[2:]],
        "thứ tự": valid[::-1],
        "chưa thuộc bước": valid[1:],
    }[error]
    first = FakeLLM([_matrix_procedure(case), plan_json(*wrong, feedback=False)])
    failed = _run_matrix(case, first)
    assert failed.script is not None and not failed.ok
    assert any(error in issue for issue in failed.remaining_issues)
    retry = FakeLLM(
        [_matrix_procedure(case), plan_json(*wrong, feedback=False), plan_json(*valid, feedback=False)]
    )
    outcome = _run_matrix(case, retry, attempts=2)
    assert outcome.ok and error in retry.requests[-1][1]


@pytest.mark.parametrize("early", [True, False], ids=["so-do-o-cap-1", "cap-4-thieu-so-do"])
@pytest.mark.xfail(strict=True, reason="PH-11: không kiểm số đo theo cấp gợi ý", raises=AssertionError)
def test_resize_measurement_is_limited_to_the_detailed_hint(early):
    case = "A40"
    plan = plan_json(("Đổi độ rộng cột", ["p1"]), feedback=False)
    if early:
        plan["steps"][0]["hint_orientation"] = "Đặt độ rộng là 25."
        plan["steps"][0]["hint_detailed"] = "Nhập độ rộng 25."
    else:
        plan["steps"][0]["hint_detailed"] = "Đổi độ rộng theo mẫu."
    llm = FakeLLM([_matrix_procedure(case), plan])
    outcome = _run_matrix(case, llm)
    assert not outcome.ok, outcome.script["steps"][0]["hints"]


def test_changes_on_another_sheet_are_planned_and_checked_there():
    case = "B09"
    llm = _MatrixLLM([_matrix_procedure(case)])
    outcome = _run_matrix(case, llm)
    assert outcome.script is not None
    other = [
        s
        for s in outcome.script["steps"]
        if any(target.get("sheet") == "Đối chiếu" for target in s["targets"]["cells"])
    ]
    assert len(other) == 1
    assert all(check.get("sheet") == "Đối chiếu" for check in other[0]["checks"])
    requests = [request for schema, request in llm.requests if schema == "tutor_script_plan"]
    assert len(requests) == 2
    assert "Mốc mới ở sheet khác" not in requests[0]
    assert "p1 |" not in requests[1] and "Mốc mới ở sheet khác" in requests[1]


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("A25", "PH-15: yêu cầu bấm tiêu đề đang ẩn"),
        ("A35", "PH-15: yêu cầu bấm tiêu đề đang ẩn"),
        ("A47", "PH-15: yêu cầu bấm tiêu đề đang ẩn"),
        ("A14", "PH-16: đầu mút cột A đang ẩn"),
        ("A17", "PH-16: đầu mút dòng 1 đang ẩn"),
        ("A15", "PH-17: đầu mút F đang ẩn và phải giữ ẩn"),
        ("A13", "PH-18: vừa yêu cầu giữ Ctrl vừa yêu cầu không giữ Ctrl"),
        ("A43", "PH-19: yêu cầu nhập hai số đo vào một hộp thoại"),
    ],
)
@pytest.mark.xfail(strict=True, reason="Lời dẫn không thể làm đúng bằng chuột", raises=AssertionError)
def test_selection_and_resize_text_are_actionable(case, reason):
    (step,) = _CASES[case]["steps"]
    before = read_workbook(_matrix_files(case)[0]).sheet(SHEET)
    op = Operation.from_json(step)
    select, *clicks = guide(op, before)
    hidden = before.hidden_cols if op.is_col else {str(row) for row in before.hidden_rows}
    text = select["text"]
    if op.action == "unhide":
        assert not ("giữ Ctrl rồi" in text and "không giữ Ctrl" in text), (reason, text)
    assert not ({select["lines"][0], select["lines"][-1]} & hidden), (reason, text)
    if op.action == "resize":
        assert ";" not in clicks[-1]["text"], (reason, clicks[-1]["text"])


def test_reordering_new_fixture_procedure_fails_self_check():
    outcome = _run_matrix("B01")
    assert outcome.script is not None and outcome.ok
    script = outcome.script
    script["steps"][0], script["steps"][2] = script["steps"][2], script["steps"][0]
    assert not self_check_files(script, *_matrix_files("B01")).ok


@pytest.mark.xfail(strict=True, reason="PH-25: bỏ sót các câu đề ngắn trong ô", raises=AssertionError)
def test_numbered_short_procedure_instructions_are_visible_to_the_model(tmp_path: Path):
    original, solution = _matrix_files("B01")
    starter = tmp_path / "de.xlsx"
    book = openpyxl.load_workbook(original)
    sheet = book[SHEET]
    instructions = [step["instruction"] for step in _CASES["B01"]["steps"]]
    for number, instruction in enumerate(instructions, 1):
        sheet.cell(13 + number, 1, f"{number}. {instruction}")
    # Lưu qua openpyxl để đề chỉ còn trong ô, giống biến thể D03.
    book.save(starter)
    book.close()

    analysis = analyze_exercise(starter, solution, SHEET)

    text = "\n".join(analysis.workbook_text)
    assert all(instruction in text for instruction in instructions), text


@pytest.mark.xfail(
    strict=True, reason="PH-27: chấp nhận chèn nhầm rồi sinh bước bù dữ liệu", raises=AssertionError
)
def test_wrong_insertion_in_written_procedure_falls_back_instead_of_adding_data_step():
    payload = _matrix_procedure("B01")
    payload["operations"][1].update(instruction="Chèn cột trống sau cột F", lines=["F"])
    llm = _MatrixLLM([payload])

    outcome = _run_matrix("B01", llm)

    assert outcome.ok, outcome.remaining_issues
    assert not _procedure_steps(outcome)
    assert outcome.report and any("chưa dựng được" in warning for warning in outcome.report["warnings"])
