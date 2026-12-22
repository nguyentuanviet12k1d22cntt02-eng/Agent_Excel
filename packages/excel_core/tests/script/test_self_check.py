"""Tầng 3 — tự kiểm trên file đề và file đáp án (T4.5: "2 kịch bản viết tay chạy qua được")."""

import copy
import os
import re
from collections.abc import Callable
from pathlib import Path

import pytest

from excel_core.readers import read_workbook
from excel_core.script import find_schema_file, load_script, self_check, self_check_files, self_check_request

EXAMPLES = find_schema_file().parent / "examples"
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CASES = {"b09": "b09-du-lieu-dang-so", "b22": "b22-ham-tinh-tong"}


def files(name: str) -> tuple[Path, Path]:
    return FIXTURES / name / "de.xlsx", FIXTURES / name / "dap-an.xlsx"


@pytest.mark.parametrize("name", sorted(CASES))
def test_hand_written_scripts_pass_self_check(name: str):
    report = self_check_files(load_script(EXAMPLES / f"{CASES[name]}.json"), *files(name))
    assert report.ok, report.errors
    assert report.diff_coverage == 1.0
    assert all(c.passes_on_solution for c in report.checks)
    assert report.hint_text_issues == ()


def test_guard_check_passing_on_starter_is_only_a_warning():
    # b09 bước 4: công thức Thành tiền có sẵn trên đề; điều kiện giữ công thức đạt sẵn là đúng ý
    report = self_check_files(load_script(EXAMPLES / "b09-du-lieu-dang-so.json"), *files("b09"))
    assert report.ok
    assert any("s4_amount_format" in w and "formula_matches_r1c1" in w for w in report.warnings)


@pytest.fixture(scope="module")
def b22_snapshots():
    script = load_script(EXAMPLES / "b22-ham-tinh-tong.json")
    request = self_check_request(script, *files("b22"))
    starter, solution = files("b22")
    return script, read_workbook(starter, request), read_workbook(solution, request)


def run_mutated(snapshots, change: Callable[[dict], object]):
    script, starter, solution = snapshots
    copied = copy.deepcopy(script)
    change(copied)
    return self_check(copied, starter, solution)


def test_check_failing_on_solution_is_an_error(b22_snapshots):
    def wrong_function(s: dict) -> None:
        s["steps"][0]["checks"][1]["functions"] = ["AVERAGE"]

    report = run_mutated(b22_snapshots, wrong_function)
    assert not report.ok
    assert any("s1_first_total" in e and "không đạt trên đáp án" in e for e in report.errors)
    # Trình soạn Web đọc đúng mẫu câu này để khoanh khối chứa điều kiện (saveReadiness.ts, REPORT_CHECK)
    assert any(
        re.match(r"^bước s1_first_total, điều kiện 1 \(formula_uses_function\): ", e) for e in report.errors
    )


def test_selection_condition_is_valid_and_warns_about_live_only_verification(b22_snapshots):
    report = run_mutated(
        b22_snapshots,
        lambda script: script["steps"][0]["checks"].append({"type": "range_selected", "range": "F9"}),
    )
    assert report.ok, report.errors
    assert any("range_selected" in warning and "không tự kiểm được" in warning for warning in report.warnings)


def test_selection_requirement_keeps_a_step_meaningful_when_file_values_are_unchanged(b22_snapshots):
    def select_source(script: dict) -> None:
        script["steps"][0]["checks"] = [
            {"type": "data_unchanged", "range": "C9:E19"},
            {"type": "range_selected", "range": "C9:E19"},
        ]

    report = run_mutated(b22_snapshots, select_source)
    assert report.ok, report.errors


def test_step_already_done_on_starter_is_an_error(b22_snapshots):
    def only_guard(s: dict) -> None:
        s["steps"][0]["checks"] = [{"type": "data_unchanged", "range": "C9:E19"}]

    report = run_mutated(b22_snapshots, only_guard)
    assert "bước s1_first_total: mọi điều kiện đã đạt sẵn trên file đề" in report.errors


def test_red_flag_already_passing_on_starter_is_an_error(b22_snapshots):
    def flags(s: dict) -> None:
        step = s["steps"][0]
        step["checks"].append({"type": "data_unchanged", "id": "s1_guard", "range": "C9:E19"})
        step["checks"][2]["id"] = "s1_value"
        step["checkpoints"] = [
            {"after": 0, "checks": ["s1_guard"], "pass_message": "Dữ liệu gốc còn nguyên."},
            {"after": 0, "checks": ["s1_value"], "pass_message": "Tổng tiền đúng."},
        ]

    errors = run_mutated(b22_snapshots, flags).errors
    assert [e for e in errors if "điểm kiểm tra" in e] == [
        "bước s1_first_total: điểm kiểm tra 1 đã đạt sẵn trên file đề,"
        " không chứng minh được học viên đã làm (chọn tiêu chí khác)"
    ]


def test_uncovered_diff_is_reported(b22_snapshots):
    report = run_mutated(b22_snapshots, lambda s: s["steps"].pop())  # bỏ bước dòng TỔNG CỘNG
    assert report.diff_coverage == 0.5
    assert report.uncovered_ranges == ("Bài 01!C20:F20 (formula)",)


def test_hint_text_with_address_and_invented_number(b22_snapshots):
    def chatty_hint(s: dict) -> None:
        s["steps"][0]["hints"][1]["text"] = "Gõ =SUM(C9:E9) vào ô F9, kết quả sẽ là 123.456."

    issues = run_mutated(b22_snapshots, chatty_hint).hint_text_issues
    assert {i["text"] for i in issues} == {"C9:E9", "F9", "123.456"}


def test_function_keys_and_paper_sizes_are_not_addresses(b22_snapshots):
    def keys(s: dict) -> None:
        s["steps"][0]["hints"][1]["text"] = "Bấm F4 để cố định địa chỉ, in trên khổ A4, chữ màu #002060."

    assert run_mutated(b22_snapshots, keys).hint_text_issues == ()


def test_report_to_dict_matches_api_shape(b22_snapshots):
    data = run_mutated(b22_snapshots, lambda s: None).to_dict()
    assert set(data) >= {"checks", "diff_coverage", "uncovered_ranges", "hint_text_issues"}
    assert set(data["checks"][0]) >= {"step_id", "check_index", "passes_on_solution", "fails_on_starter"}


LOCAL = Path(__file__).resolve().parents[4] / "samples" / "_local"


@pytest.mark.parametrize("name", sorted(CASES))
def test_hand_written_scripts_on_center_samples(name: str):
    """Chạy trên bài gốc của trung tâm (không lên git): chỉ khi bật EXCEL_CORE_LOCAL_SAMPLES=1."""
    folder = LOCAL / CASES[name]
    if os.environ.get("EXCEL_CORE_LOCAL_SAMPLES") != "1" or not (folder / "dap-an.xlsx").is_file():
        pytest.skip("cần samples/_local và EXCEL_CORE_LOCAL_SAMPLES=1")
    report = self_check_files(
        load_script(EXAMPLES / f"{CASES[name]}.json"), folder / "de.xlsx", folder / "dap-an.xlsx"
    )
    assert report.ok, report.errors


def test_formula_arguments_example_passes_on_solution_and_fails_on_starter():
    # GĐ5 bước 5.3: điều kiện formula_arguments đạt trên đáp án, trượt trên đề
    folder = FIXTURES / "authoring" / "cong-thuc"
    report = self_check_files(
        load_script(EXAMPLES / "bang-luong-vlookup.json"), folder / "de.xlsx", folder / "dap-an.xlsx"
    )
    assert report.ok, report.errors
    arguments = [c for c in report.checks if c.type == "formula_arguments"]
    assert len(arguments) == 2
    assert all(c.passes_on_solution and c.fails_on_starter for c in arguments)


def test_dialog_example_passes_self_check():
    """Ví dụ thao tác trong hộp thoại (GĐ6 bước 6.2): Format Cells → Number → Currency trên bộ file b09."""
    report = self_check_files(load_script(EXAMPLES / "b09-dinh-dang-hop-thoai.json"), *files("b09"))
    assert report.ok, report.errors
    assert all(c.passes_on_solution for c in report.checks)
    assert report.hint_text_issues == ()


def test_generated_select_action_is_not_a_written_address(b22_snapshots):
    def generated(s: dict) -> None:
        s["steps"][0]["hints"][3]["actions"][0] = "Chọn vùng B17:H18."

    assert run_mutated(b22_snapshots, generated).hint_text_issues == ()


def test_dates_in_text_are_compared_as_one_value(b22_snapshots):
    def dated(s: dict) -> None:
        s["steps"][0]["hints"][1]["text"] = "Lọc các dòng bán ngày 31/12/1999, bỏ qua mẫu 99/99/2025."

    assert [i["text"] for i in run_mutated(b22_snapshots, dated).hint_text_issues] == ["31/12/1999"]


@pytest.mark.parametrize(
    "text",
    [
        "Chọn ô đầu cột Tổng tiền, gõ =SUM(C9:E9) rồi Enter.",
        "Kéo nút điền ở góc dưới phải ô F9 tới hết cột Tổng tiền.",
        "Sao chép ô F9 (Ctrl+C), chọn F10:F19 rồi dán (Ctrl+V).",
    ],
)
def test_generated_formula_and_fill_actions_are_not_reported(b22_snapshots, text: str):
    def generated(script):
        script["steps"][0]["hints"][-1]["actions"] = [text]

    assert run_mutated(b22_snapshots, generated).hint_text_issues == ()
