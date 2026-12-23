"""Phiên chạy thử: chấm theo bước, tự chuyển bước, gợi ý từng cấp, nhắc khi phá dữ liệu gốc."""

import json
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

from excel_core.address import parse_range
from excel_core.checks import CheckResult, CheckStatus, PrintJob, reference_requests
from excel_core.readers import full_request, read_workbook
from excel_core.snapshot import (
    CellSnapshot,
    FrozenPanes,
    PivotInfo,
    PropertyGroup,
    TableInfo,
    parse_number_format,
    snapshot_to_dict,
)
from tutor_desktop.agent.preview_session import GateState, PreviewSession

REPO = Path(__file__).resolve().parents[3]
B22 = REPO / "packages" / "excel_core" / "tests" / "fixtures" / "b22"
SCRIPT = json.loads(
    (REPO / "schemas/tutor-script/v1/examples/b22-ham-tinh-tong.json").read_text(encoding="utf-8")
)


def session(script: dict = SCRIPT) -> PreviewSession:
    checks = [*script["global_checks"], *(c for s in script["steps"] for c in s["checks"])]
    files = {"starter": B22 / "de.xlsx", "solution": B22 / "dap-an.xlsx"}
    references = {
        source: snapshot_to_dict(read_workbook(files[source], request))
        for source, request in reference_requests(checks, script["exercise"]["sheet"]).items()
    }
    return PreviewSession(script, references)


def read(name: str):
    path = B22 / name
    return read_workbook(path, full_request(path))


def test_untouched_file_stays_on_first_step_without_feedback():
    preview = session()

    result = preview.evaluate(read("de.xlsx"))

    assert (result.step_index, result.status, result.advanced) == (0, CheckStatus.FAILED, False)
    assert result.feedback is None  # chưa sửa gì: không nhắc lỗi
    assert result.global_violations == ()


def test_step_requires_selection_and_remembers_it_while_other_checks_are_pending():
    script = deepcopy(SCRIPT)
    script["steps"][0]["checks"].append({"type": "range_selected", "range": "F9"})
    preview = session()
    preview.script = script
    epoch = preview.selection_epoch
    assert preview.selection_sheets == ("Bài 01",)

    assert not preview.evaluate(read("dap-an.xlsx")).advanced
    assert not preview.note_selection(epoch, "Trang khác", "F9")
    assert not preview.note_selection(epoch, "Bài 01", "F9:F10")
    assert preview.note_selection(epoch, "Bài 01", "$F$9")
    assert not preview.note_selection(epoch, "Bài 01", "F9")
    assert not preview.evaluate(read("de.xlsx")).advanced
    assert not preview.note_selection(epoch, "Bài 01", "G9")
    assert preview.evaluate(read("dap-an.xlsx")).advanced

    preview.back()
    assert preview.selected_ranges == set()
    assert not preview.note_selection(epoch, "Bài 01", "F9")
    assert not preview.evaluate(read("dap-an.xlsx")).advanced
    assert preview.note_selection(preview.selection_epoch, "Bài 01", "F9")
    assert preview.evaluate(read("dap-an.xlsx")).advanced
    preview.restart()
    assert not preview.evaluate(read("dap-an.xlsx")).advanced


def gated_script() -> dict:
    """Bước 1 cần thêm chọn vùng, nhưng Red Flag chỉ lấy giá trị F9 làm bằng chứng."""
    script = deepcopy(SCRIPT)
    step = script["steps"][0]
    step["checks"][2]["id"] = "s1_value"
    step["checks"].append({"type": "range_selected", "range": "F9"})
    step["checkpoints"] = [
        {
            "after": len(step.get("guide", [])),
            "checks": ["s1_value"],
            "pass_message": "Tổng tiền đã đúng.",
            "fail_message": "Ô Tổng tiền chưa đúng, sửa ô được khoanh.",
        }
    ]
    return script


def test_checkpoint_pass_ends_the_step_without_waiting_for_the_rest():
    preview = session(gated_script())
    assert not preview.evaluate(read("de.xlsx")).advanced  # lần đọc đầu của bước: mốc so sánh

    result = preview.evaluate(read("dap-an.xlsx"))

    assert result.advanced and result.step_index == 0 and preview.index == 1
    assert result.gate is not None and result.gate.state == GateState.PASSED
    assert result.gate.message == "Tổng tiền đã đúng."
    assert preview.gate is None and "s1_first_total" in preview.done


def test_checkpoint_needs_learner_action_and_every_final_flag():
    """Bài 09 bản 6: file đề đã định dạng Số sẵn nên cờ định dạng đạt ngay khi mở — không được hoàn thành."""
    script = gated_script()
    step = script["steps"][0]
    step["checks"][0]["id"] = "s1_formula"
    step["checkpoints"].append({"after": 0, "checks": ["s1_formula"], "pass_message": "Có công thức."})
    preview = session(script)

    # Mở đúng file đáp án (mọi cờ đạt sẵn): chưa có thao tác nào trong bước nên chưa tính
    opened = preview.evaluate(read("dap-an.xlsx"))
    assert not opened.advanced and opened.gate is None and preview.index == 0

    # Một cờ cuối đạt mà cờ cuối khác chưa đạt: không hoàn thành, báo cờ chưa đạt
    states = [
        replace(state, result=CheckResult.fail("wrong_value", ["F9"]))
        if state.check.get("id") == "s1_value"
        else state
        for state in preview.evaluate(read("de.xlsx")).checks
    ]
    states = [replace(s, result=CheckResult.ok()) if s.check.get("id") == "s1_formula" else s for s in states]
    _, final = preview._gates(step, states, (), None, acted=True)
    assert final is not None and final.state == GateState.FAILED

    # Học viên làm tiếp tới khi đúng: bài khác mốc ban đầu nên cờ được tính, mọi cờ cuối đạt
    preview.go_to(0)
    assert not preview.evaluate(read("de.xlsx")).advanced
    assert preview.evaluate(read("dap-an.xlsx")).advanced


def test_checkpoint_fail_flags_only_wrong_cells_after_a_change():
    preview = session(gated_script())
    for _ in range(3):
        preview.next_hint()

    first = preview.evaluate(read("de.xlsx"))
    assert first.gate is None and preview.gate is None  # chưa sửa gì: chưa gắn cờ, vẫn hướng dẫn

    preview.note_change()
    result = preview.evaluate(read("de.xlsx"))

    assert not result.advanced and result.gate is not None
    assert result.gate.state == GateState.FAILED
    assert result.gate.message == "Ô Tổng tiền chưa đúng, sửa ô được khoanh."
    marks = preview.highlights()
    assert [(m.range, m.role) for m in marks] == [("F9", "flag")]  # bỏ khung gợi ý, chỉ chỉ ô sai


def test_checkpoint_without_evidence_never_passes():
    script = gated_script()
    script["steps"][0]["checkpoints"][0]["checks"] = ["khong_co"]
    preview = session(script)
    preview.evaluate(read("de.xlsx"))

    result = preview.evaluate(read("dap-an.xlsx"))

    assert not result.advanced
    assert result.gate is not None and result.gate.state == GateState.UNVERIFIED


def test_flag_in_the_middle_skips_actions_before_it_only():
    script = gated_script()
    step = script["steps"][0]
    step["guide"] = [
        {"action": "select_cells", "range": "F9", "text": "Chọn ô Tổng tiền."},
        {"action": "click", "control": "AutoSum", "tab": "TabHome", "text": "Bấm Tính tổng."},
        {"action": "select_cells", "range": "F9", "text": "Kiểm lại ô Tổng tiền."},
    ]
    step["checks"][0]["id"] = "s1_formula"
    step["checkpoints"] = [
        {"after": 2, "checks": ["s1_formula"], "pass_message": "Đã có công thức."},
        {"after": 3, "checks": ["s1_value", "s1_formula"], "pass_message": "Xong bước."},
    ]
    preview = session(script)
    preview.hint_level = 3  # cấp chỉ vị trí: dẫn theo guide của bước
    preview.note_change()
    starter = preview.evaluate(read("de.xlsx"))
    assert not starter.advanced and preview.guide_start == 0
    assert len(preview.guide()) == 3

    # Cờ giữa đạt (đã có công thức), cờ cuối chưa: bỏ hai thao tác trước cờ giữa, cờ cuối gắn cờ đỏ
    states = [
        replace(state, result=CheckResult.ok()) if state.check.get("id") == "s1_formula" else state
        for state in starter.checks
    ]
    start, final = preview._gates(step, states, (), None, acted=True)
    assert start == 2 and final is not None and final.state == GateState.FAILED
    preview.guide_start = start
    assert [item.text for item in preview.guide()] == ["Kiểm lại ô Tổng tiền."]

    # Cờ cuối đạt: hoàn thành bước luôn
    assert preview.evaluate(read("dap-an.xlsx")).advanced


def test_finished_file_walks_through_every_step():
    preview = session()
    solution = read("dap-an.xlsx")

    passed = []
    while not preview.finished:
        result = preview.evaluate(solution)
        assert result.advanced
        passed.append(result.step_index)

    assert passed == [0, 1, 2]
    assert preview.done == {s["id"] for s in SCRIPT["steps"]}
    assert preview.evaluate(solution).finished


def test_feedback_follows_error_code_after_a_change():
    preview = session()
    starter = read("de.xlsx")
    sheet = starter.sheets["Bài 01"]
    # Gõ =C9+D9+E9 (không dùng SUM): đúng giá trị nhưng sai cách
    f9 = CellSnapshot(
        value=95000.0, value_kind="number", formula="=C9+D9+E9", formula_r1c1="=RC[-3]+RC[-2]+RC[-1]"
    )
    typed = replace(starter, sheets={"Bài 01": replace(sheet, cells={**sheet.cells, "F9": f9})})
    preview.note_change()

    result = preview.evaluate(typed)

    assert result.status == CheckStatus.FAILED
    assert result.feedback is not None and result.feedback["code"] == "used_operator_instead"


def test_overwriting_source_data_is_reported_at_once():
    preview = session()
    starter = read("de.xlsx")
    sheet = starter.sheets["Bài 01"]
    broken = replace(
        starter,
        sheets={
            "Bài 01": replace(
                sheet, cells={**sheet.cells, "C9": CellSnapshot(value=1.0, value_kind="number")}
            )
        },
    )

    result = preview.evaluate(broken)

    assert [v.check["type"] for v in result.global_violations] == ["data_unchanged"]


def test_hints_go_up_one_level_at_a_time_and_location_level_highlights():
    preview = session()

    levels = [preview.next_hint()["level"] for _ in range(5)]  # type: ignore[index]

    assert levels == [1, 2, 3, 4, 4]
    marks = preview.highlights()
    assert [m.range or m.control for m in marks] == ["F9", "C9:E9", "AutoSum"]
    assert [(m.label, m.role) for m in marks[:2]] == [
        ("Tổng tiền ngày đầu", "hint"),
        ("3 khoản tiền ngày đầu", "source"),
    ]
    # Bật khoanh vùng của bước khi đã có gợi ý cấp 3: mỗi vùng chỉ một khung (trước đây hai khung chồng nhãn)
    assert preview.highlights(show_targets=True) == marks
    preview.go_to(0)
    targets = preview.highlights(show_targets=True)
    assert [(m.range, m.role) for m in targets[:2]] == [("F9", "target"), ("C9:E9", "source")]


def test_notice_anchors_are_highlighted_before_hints():
    script = deepcopy(SCRIPT)
    step = script["steps"][0]
    step["task_anchor"] = {"range": "F9"}
    long_text = "Lưu ý: " + "chỉ dùng hàm SUM cho cả ba khoản tiền " * 3
    step["notices"] = [
        {"text": "Không sửa cột Đơn giá."},
        {"text": long_text, "anchor": {"sheet": script["exercise"]["sheet"], "range": "C9:E9"}},
    ]
    preview = session(script)

    assert preview.notices == ["Không sửa cột Đơn giá.", long_text]
    marks = preview.highlights()
    assert [(m.range, m.role) for m in marks] == [("F9", "notice"), ("C9:E9", "notice")]
    assert marks[0].label == "" and marks[0].sheet == script["exercise"]["sheet"]
    assert marks[1].label.endswith("…") and len(marks[1].label) == 60
    # Gợi ý cấp 3 vẫn khoanh sau vị trí thông báo
    for _ in range(3):
        preview.next_hint()
    assert [m.role for m in preview.highlights()][:3] == ["notice", "notice", "hint"]
    preview.go_to(1)
    assert preview.notices == [] and preview.highlights() == []


def test_navigation_resets_hint_level():
    preview = session()
    preview.next_hint()
    preview.skip()
    assert (preview.index, preview.hint_level) == (1, 0)
    preview.back()
    preview.back()
    assert preview.index == 0
    preview.go_to(99)
    assert preview.finished and preview.highlights() == []


def test_number_format_controls_confirmation_and_retires_ribbon_guide():
    starter = read("de.xlsx")
    sheet = starter.sheets["Bài 01"]
    starter = replace(
        starter,
        sheets={
            sheet.name: replace(
                sheet,
                cells={**sheet.cells, "F9": CellSnapshot(number_format=parse_number_format("@"))},
            )
        },
    )
    formatted = replace(
        starter,
        sheets={
            sheet.name: replace(
                sheet,
                cells={**sheet.cells, "F9": CellSnapshot(number_format=parse_number_format("0.00"))},
            )
        },
    )
    format_step = {
        **SCRIPT["steps"][0],
        "checks": [
            {"type": "number_format", "range": "F9", "categories": ["number"]},
            {"type": "observation_only", "confirm_text": "Bấm Đã xong."},
        ],
        "guide": [
            {"action": "click", "control": "NumberFormatGallery", "text": "Mở Định dạng số."},
            {"action": "click", "control": "NumberFormatNumber", "text": "Chọn Số."},
        ],
    }
    preview = PreviewSession({**SCRIPT, "global_checks": [], "steps": [format_step, SCRIPT["steps"][1]]}, {})

    preview.evaluate(starter)
    preview.confirm()
    assert not preview.confirmed and preview.guiding(show_targets=True)

    assert not preview.evaluate(formatted).advanced
    assert preview.ready_to_confirm and not preview.guiding(show_targets=True)

    preview.confirm()
    assert not preview.evaluate(starter).advanced
    assert not preview.confirmed and preview.guiding(show_targets=True)

    assert not preview.evaluate(formatted).advanced
    preview.confirm()
    assert preview.evaluate(formatted).advanced
    assert preview.index == 1 and not preview.ready_to_confirm


def test_merge_only_counts_as_learner_action_for_a_flag():
    """Gộp ô không đổi giá trị ô nào (Excel cũng không báo sự kiện sửa ô): vẫn phải tính là đã thao tác."""
    script = deepcopy(SCRIPT)
    step = script["steps"][0]
    step["checks"].append({"id": "s1_merge", "type": "merged", "range": "B16:B17"})
    step["checkpoints"] = [
        {"after": len(step.get("guide", [])), "checks": ["s1_merge"], "pass_message": "Đã gộp ô."}
    ]
    preview = session(script)
    starter = read("de.xlsx")
    sheet = starter.sheets["Bài 01"]
    assert "B16:B17" not in sheet.merged
    assert not preview.evaluate(starter).advanced  # mốc so sánh của bước

    merged = replace(
        starter, sheets={**starter.sheets, "Bài 01": replace(sheet, merged=(*sheet.merged, "B16:B17"))}
    )
    result = preview.evaluate(merged)
    assert result.advanced and result.gate is not None and result.gate.state == GateState.PASSED
    assert result.gate.message == "Đã gộp ô."


def test_two_flags_like_lesson_07_guide_segment_by_segment():
    """Bài 07 bản 2: gộp B16:B17 (cờ giữa) rồi gộp C16:C17 (cờ cuối). Gộp xong ô đầu thì dẫn tiếp ô sau,
    không chấm sai cờ cuối khi học viên chưa làm tới; làm sai ở đoạn cuối thì mới khoanh đỏ."""
    script = deepcopy(SCRIPT)
    step = script["steps"][0]
    step["guide"] = [
        {"action": "select_cells", "range": "B16:B17", "text": "Bôi 2 ô này"},
        {"action": "click", "control": "MergeCenter", "text": "Trộn ô lại"},
        {"action": "select_cells", "range": "C16:C17", "text": "bôi"},
        {"action": "click", "control": "MergeCenter", "text": "trộn lại"},
    ]
    step["checks"] = [
        {"type": "observation_only", "confirm_text": "Bấm Đã xong."},
        {"id": "cp1", "type": "merged", "range": "B16:B17"},
        {"id": "cp2", "type": "merged", "range": "C16:C17"},
    ]
    step["checkpoints"] = [
        {"after": 2, "checks": ["cp1"], "pass_message": "Đã gộp B16:B17."},
        {"after": 4, "checks": ["cp2"], "pass_message": "Xong bước.", "fail_message": "Gộp lại C16:C17."},
    ]
    preview = session(script)
    starter = read("de.xlsx")
    sheet = starter.sheets["Bài 01"]

    def with_merges(*areas: str):
        return replace(
            starter, sheets={**starter.sheets, "Bài 01": replace(sheet, merged=(*sheet.merged, *areas))}
        )

    assert not preview.evaluate(starter).advanced
    first = preview.evaluate(with_merges("B16:B17"))
    assert not first.advanced and first.gate is None and preview.gate is None  # không báo sai cờ cuối
    assert [item.text for item in preview.guide()] == ["bôi", "trộn lại"]  # dẫn tiếp đoạn sau

    # Làm sai ở đoạn cuối (gộp lệch C16:D17): lúc này mới khoanh đỏ đúng ô cần sửa
    wrong = preview.evaluate(with_merges("B16:B17", "C16:D17"))
    assert wrong.gate is not None and wrong.gate.state == GateState.FAILED
    assert wrong.gate.message == "Gộp lại C16:C17."

    done = preview.evaluate(with_merges("B16:B17", "C16:C17"))
    assert done.advanced and done.gate is not None and done.gate.message == "Xong bước."


def with_cells(snapshot, source, addresses: tuple[str, ...], sheet: str = "Bài 01"):
    """Bài làm `snapshot` nhưng các ô `addresses` lấy như ở `source` (ví dụ xóa lại về như file đề)."""
    page = snapshot.sheets[sheet]
    cells = {**page.cells, **{a: source.sheets[sheet].cell(a) for a in addresses}}
    return replace(snapshot, sheets={**snapshot.sheets, sheet: replace(page, cells=cells)})


def test_breaking_a_finished_step_goes_back_to_it_then_on_to_the_unfinished_step():
    """Mỗi bước là một quy trình: làm xong cả bài rồi xóa một ô của bước 2 → quay lại bước 2 (bước 3 vẫn
    giữ dấu xong); sửa lại thì đi thẳng tới chỗ chưa xong, không bắt làm lại bước 3."""
    preview = session()
    solution, starter = read("dap-an.xlsx"), read("de.xlsx")
    while not preview.finished:
        assert preview.evaluate(solution).advanced

    broken = preview.evaluate(with_cells(solution, starter, ("F12",)))

    assert broken.rewound_to == 1 and broken.regressed and not broken.advanced
    assert preview.index == 1 and not preview.finished
    assert preview.done == {"s1_first_total", "s3_grand_total"}

    fixed = preview.evaluate(solution)
    assert fixed.advanced and fixed.step_index == 1
    assert preview.finished and preview.done == {s["id"] for s in SCRIPT["steps"]}


def test_cells_a_later_step_still_changes_are_not_guarded_for_the_earlier_step():
    """F9 của bước 1 nằm trong vùng F9:F19 mà bước 2 còn làm tiếp: đang ở bước 2 mà F9 khác đi là việc của
    bước 2, không kéo về bước 1. Vùng của bước 2 thì được canh khi đang làm bước 3, và được đọc kèm."""
    preview = session()
    solution, starter = read("dap-an.xlsx"), read("de.xlsx")
    assert preview.evaluate(solution).advanced
    assert [check["range"] for _, check in preview._guarded_checks()] == []
    result = preview.evaluate(with_cells(solution, starter, ("F9",)))
    assert result.rewound_to is None and preview.index == 1

    assert preview.evaluate(solution).advanced
    guarded = preview._guarded_checks()
    assert {index for index, _ in guarded} == {1}
    assert {check["range"] for _, check in guarded} == {"F9:F19"}
    current = read_workbook(B22 / "dap-an.xlsx", preview.read_request())
    assert current.sheets["Bài 01"].has_read(parse_range("F9:F19"), PropertyGroup.VALUES)


def test_skipped_steps_and_procedure_scripts_are_not_guarded():
    preview = session()
    preview.skip()
    preview.skip()
    assert preview._guarded_checks() == []  # bỏ qua không phải đã xong

    script = deepcopy(SCRIPT)
    script["steps"][2]["operation"] = {"action": "hide", "axis": "cols", "lines": ["G"]}
    procedure = session(script)
    procedure.done = {"s1_first_total", "s2_copy_down"}
    procedure.index = 2
    assert procedure._guarded_checks() == []  # quy trình: quay lui theo trạng thái mong đợi


def test_work_sheets_start_with_the_steps_own_sheet():
    script = deepcopy(SCRIPT)
    cells = script["steps"][2]["targets"]["cells"]
    cells[0]["sheet"] = "Bài 02"
    preview = session(script)
    assert preview.work_sheets == ("Bài 01",)
    preview.go_to(2)
    assert preview.work_sheets == ("Bài 02", "Bài 01")
    preview.go_to(3)
    assert preview.work_sheets == ()


def test_finished_steps_are_reread_in_turns_so_each_read_stays_small(monkeypatch):
    """Bài dài (THVP02 Bài 14, 38 bước): đọc lại mọi bước đã xong mỗi lượt mất tới 20 s. Mỗi lượt chỉ đọc một
    phần điều kiện của bước đã xong, xoay vòng; sau vài lượt mọi điều kiện đều được đọc lại, bước bị phá vẫn
    bị phát hiện."""
    from tutor_desktop.agent import preview_session as module

    monkeypatch.setattr(module, "GUARD_BATCH", 2)
    preview = session()
    solution, starter = read("dap-an.xlsx"), read("de.xlsx")
    while not preview.finished:
        assert preview.evaluate(solution).advanced
    guarded = preview._guarded_checks()
    assert len(guarded) > 2 and preview.guard_rotates

    full = len(module.read_requests([c for _, c in guarded], preview.sheet)["current"].ranges)
    seen = []
    for _ in range(len(guarded)):
        window = preview._guard_window()
        assert len(window) == 2
        assert len(preview.read_request().ranges) <= full
        seen += [check for _, check in window]
        preview.evaluate(solution)
    assert all(any(check is other for other in seen) for _, check in guarded)

    broken = preview.evaluate(with_cells(solution, starter, ("F12",)))
    assert broken.rewound_to == 1 and broken.regressed


def test_freezing_panes_counts_as_the_learners_action():
    """Cố định khung không đổi ô nào và Excel không báo sự kiện: chỉ thấy qua bản đọc trang tính."""
    step = {
        **SCRIPT["steps"][0],
        "checks": [{"type": "freeze_panes", "frozen_rows": 5, "frozen_cols": 0}],
        "guide": [],
    }
    step.pop("checkpoints", None)
    preview = PreviewSession({**SCRIPT, "global_checks": [], "steps": [step]}, {})
    before = read("de.xlsx")
    sheet = SCRIPT["exercise"]["sheet"]

    def frozen(rows: int):
        changed = replace(before.sheets[sheet], frozen=FrozenPanes(rows, 0))
        return replace(before, sheets={**before.sheets, sheet: changed})

    assert not preview.evaluate(before).advanced
    assert not preview.evaluate(frozen(4)).advanced
    assert preview.evaluate(frozen(5)).advanced


def live_step(check: dict, guide: list | None = None) -> PreviewSession:
    """Phiên một bước chỉ có điều kiện trong phiên, không có vùng ô (bước in, chèn hàm bằng hộp thoại)."""
    step = {
        **SCRIPT["steps"][0],
        "targets": {"cells": [], "sheet": SCRIPT["exercise"]["sheet"]},
        "checks": [check],
        "guide": guide or [],
        "hints": [{"level": 1, "text": "Gợi ý."}],
    }
    step.pop("checkpoints", None)
    return PreviewSession({**SCRIPT, "global_checks": [], "steps": [step]}, {})


def test_each_print_step_needs_its_own_print():
    """Bài in nhiều lần (Mở Rộng 04): lần in ở bước đầu không làm bước in sau tự đạt."""
    first = live_step({"type": "printed_to_pdf"}).steps[0]
    steps = [{**first, "id": "in_1"}, {**first, "id": "in_2"}]
    preview = PreviewSession({**SCRIPT, "global_checks": [], "steps": steps}, {})
    current = read("de.xlsx")
    preview.note_printed(None)
    assert preview.evaluate(current).advanced and preview.index == 1
    assert preview.evaluate(current).checks[0].result.code == "not_printed"
    preview.note_printed(None)
    assert preview.evaluate(current).advanced and preview.finished


def test_printing_needs_the_right_pages_and_copies():
    preview = live_step({"type": "printed_to_pdf", "from_page": 1, "to_page": 1, "copies": 2})
    current = read("de.xlsx")
    assert preview.watches_printing
    assert preview.evaluate(current).checks[0].result.code == "not_printed"
    preview.note_printed(PrintJob(copies=2))
    assert preview.evaluate(current).checks[0].result.code == "wrong_print_pages"
    preview.note_printed(PrintJob(copies=1, from_page=1, to_page=1))
    assert preview.evaluate(current).checks[0].result.code == "wrong_copies"
    preview.note_printed(PrintJob(copies=2, from_page=1, to_page=1))
    assert preview.evaluate(current).advanced


def test_opening_the_required_dialog_is_seen_only_in_its_step():
    preview = live_step({"type": "dialog_opened", "dialog": "InsertFunction"})
    current = read("de.xlsx")
    assert preview.watched_dialogs == ("InsertFunction",)
    assert not preview.evaluate(current).advanced
    assert not preview.note_dialog(preview.selection_epoch - 1, "InsertFunction")  # tín hiệu của bước trước
    assert not preview.note_dialog(preview.selection_epoch, "Sort")
    assert preview.note_dialog(preview.selection_epoch, "InsertFunction")
    assert preview.evaluate(current).advanced


def named(name: str, **fields) -> dict:
    return {"type": "defined_name", "name": name, "sheet": "Bài 01", **fields}


def test_naming_a_range_counts_as_work_and_is_kept_until_a_later_step_changes_it():
    """Đặt tên vùng không sửa ô nào, vẫn là thao tác của bước; bước sau xóa tên thì không bị lùi lại, còn xóa
    nhầm tên không bước nào nhắc lại thì lùi về đúng bước đặt tên đó."""
    script = deepcopy(SCRIPT)
    script["global_checks"] = []
    checks = (
        [named("Tam", range="C9:C19")],
        [named("tbBai.Phi", range="D9:D19")],
        [named("tam", exists=False)],
    )
    for step, wanted in zip(script["steps"], checks, strict=True):
        step["checks"] = wanted
        step.pop("checkpoints", None)
    preview = session(script)
    starter = read("de.xlsx")

    def book(**names: str):
        return replace(starter, names={key.replace("_", "."): ref for key, ref in names.items()})

    tam, phi = "Bài 01!C9:C19", "Bài 01!D9:D19"
    assert not preview.evaluate(book()).advanced
    before = preview._baseline
    assert preview.evaluate(book(Tam="Bài 01!C9:C18")).status == CheckStatus.FAILED
    assert preview._evidence(book(Tam=tam)) != before
    assert preview.evaluate(book(Tam=tam)).advanced
    assert preview.evaluate(book(Tam=tam, tbBai_Phi=phi)).advanced
    last = preview.evaluate(book(tbBai_Phi=phi))
    assert last.advanced and last.finished

    broken = preview.evaluate(book())
    assert broken.regressed and broken.rewound_to == 1


def test_creating_a_table_counts_as_work():
    """Chuyển thành Table, đổi tên bảng không sửa ô nào, vẫn là thao tác của bước."""
    script = deepcopy(SCRIPT)
    script["global_checks"] = []
    base = {"type": "excel_table", "sheet": "Bài 01", "range": "B8:D19"}
    checks = ([base], [{**base, "name": "Bang_phi"}], [{**base, "totals_row": True}])
    for step, wanted in zip(script["steps"], checks, strict=True):
        step["checks"] = wanted
        step.pop("checkpoints", None)
    preview = session(script)
    starter = read("de.xlsx")

    def book(*tables: TableInfo):
        return replace(
            starter, sheets={**starter.sheets, "Bài 01": replace(starter.sheets["Bài 01"], tables=tables)}
        )

    assert not preview.evaluate(book()).advanced
    before = preview._baseline
    made = TableInfo("Table1", "B8:D19")
    assert preview._evidence(book(made)) != before
    assert preview.evaluate(book(made)).advanced
    assert preview.evaluate(book(made)).status == CheckStatus.FAILED
    named_table = replace(made, name="Bang_phi")
    assert preview.evaluate(book(named_table)).advanced
    last = preview.evaluate(book(replace(named_table, range="B8:D20", totals_row=True)))
    assert last.advanced and last.finished


def test_changing_a_pivot_counts_as_work():
    """Tạo, đổi tên PivotTable là thao tác của bước dù điều kiện không nhìn ô nào."""
    script = deepcopy(SCRIPT)
    script["global_checks"] = []
    base = {"type": "pivot_table", "sheet": "Bài 01", "range": "G8"}
    checks = ([base], [{**base, "layout": "tabular"}], [{**base, "name": "Pivot_phi"}])
    for step, wanted in zip(script["steps"], checks, strict=True):
        step["checks"] = wanted
        step.pop("checkpoints", None)
    preview = session(script)
    starter = read("de.xlsx")

    def book(*pivots: PivotInfo):
        page = replace(starter.sheets["Bài 01"], pivots=pivots)
        return replace(starter, sheets={**starter.sheets, "Bài 01": page})

    assert not preview.evaluate(book()).advanced
    made = PivotInfo("PivotTable1", "G8:I25", layout="compact")
    assert preview.evaluate(book(made)).advanced
    tabular = replace(made, layout="tabular")
    assert preview.evaluate(book(tabular)).advanced
    last = preview.evaluate(book(replace(tabular, name="Pivot_phi")))
    assert last.advanced and last.finished
