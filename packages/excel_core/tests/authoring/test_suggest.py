"""Gợi ý bước từ chỗ khác nhau giữa đề và đáp án (GĐ9 bước 9.3) trên bộ dữ liệu thử 0.3, không cần LLM.

Bài dựng từ gợi ý phải: biên dịch không lỗi; mọi điều kiện đạt trên đáp án, không bước nào đạt sẵn trên đề;
bài làm đúng qua hết, mỗi bài làm sai của bộ dữ liệu thử trượt ít nhất một điều kiện.
"""

import json
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from excel_core.authoring import CheckState, compile_authoring, draft_self_check, draft_try_out
from excel_core.authoring.suggest import (
    LAYOUT_SKIP,
    MOVED_SKIP,
    RANGES_PER_STEP,
    Task,
    suggest_steps_from_files,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CASES = json.loads((FIXTURES / "authoring_cases.json").read_text(encoding="utf-8"))["groups"]
GROUPS = {group["id"]: group for group in CASES}
LIVE_ONLY = {"range_selected", "observation_only", "learner_answer", "printed_to_pdf"}

EXPECTED = {
    "bieu-do": [("Doanh_thu", Task.CHART)],
    "cau-truc": [("Cau_truc", Task.LAYOUT)],
    "cong-thuc": [("Bang_luong", Task.FORMULA)] * 3,
    "dia-chi-nhieu-trang": [("Ban_hang", Task.FORMAT), ("Danh_muc", Task.DATA)],
    "nhap-lieu-dinh-dang": [("Nhap_lieu", Task.TYPE), ("Nhap_lieu", Task.DATA), ("Nhap_lieu", Task.FORMAT)],
    "quan-sat-tuong-tac": [],
    "sap-xep-loc": [("Nhan_vien", Task.SORT), ("Nhan_vien", Task.FILTER)],
    "trang-in": [("Bao_cao", Task.PAGE)],
}


def folder(group_id: str) -> Path:
    return FIXTURES / "authoring" / group_id


def suggested(group_id: str) -> tuple[dict, list]:
    result = suggest_steps_from_files(folder(group_id) / "de.xlsx", folder(group_id) / "dap-an.xlsx")
    return result.doc(GROUPS[group_id]["title"], GROUPS[group_id]["sheet"]), list(result.steps)


def test_every_group_has_an_expectation():
    assert set(EXPECTED) == set(GROUPS)


@pytest.mark.parametrize("group_id", sorted(GROUPS))
def test_steps_follow_the_kind_of_change(group_id: str):
    _, steps = suggested(group_id)
    assert [(step.sheet, step.task) for step in steps] == EXPECTED[group_id]


@pytest.mark.parametrize("group_id", sorted(g for g in GROUPS if EXPECTED[g]))
def test_suggested_exercise_compiles_and_passes_on_solution_not_on_starter(group_id: str):
    doc, _ = suggested(group_id)
    compiled = compile_authoring(doc, "bai-thu")
    assert compiled.ok, [issue for issue in compiled.issues if issue.level == "error"]
    report = draft_self_check(doc, "bai-thu", folder(group_id) / "de.xlsx", folder(group_id) / "dap-an.xlsx")
    assert report.compiled
    for result in report.results:
        expected = CheckState.NEEDS_EXCEL if result.type in LIVE_ONLY else CheckState.PASSED
        assert result.state == expected, (result.path, result.message)
    # Không bước nào đạt sẵn trên file đề, không Red Flag hay quy trình lỗi
    assert [f.message for f in report.findings if f.level == "error"] == []


ATTEMPTS = [
    (group["id"], attempt) for group in CASES if EXPECTED[group["id"]] for attempt in group["attempts"]
]


@pytest.mark.parametrize(("group_id", "attempt"), ATTEMPTS, ids=[f"{g}/{a}" for g, a in ATTEMPTS])
def test_correct_attempt_passes_and_every_wrong_attempt_fails(group_id: str, attempt: str):
    doc, _ = suggested(group_id)
    base = folder(group_id)
    report = draft_try_out(
        doc, "bai-thu", base / f"{attempt}.xlsx", base / "de.xlsx", base / "dap-an.xlsx"
    ).report
    assert report is not None
    failed = [check for step in report["steps"] for check in step["checks"] if check["status"] == "failed"]
    if attempt == "dung":
        assert failed == []
    else:
        assert failed, f"{attempt} lọt qua mọi điều kiện gợi ý"


def test_formula_steps_enter_once_then_copy_with_level_1_2_checks():
    _, steps = suggested("cong-thuc")
    first = steps[0].step
    assert first["title"] == "Tính cột Phụ cấp bằng hàm VLOOKUP"
    kinds = [block["kind"] for block in first["blocks"]]
    assert kinds == ["task", "formula", "fill", "verify"]
    formula, fill, verify = first["blocks"][1:]
    assert (formula["range"], formula["function"]) == ("E4", "VLOOKUP")
    assert formula["arguments"][1] == {"range": "$H$4:$I$6", "absolute": True}
    assert (fill["from"], fill["range"]) == ("E4", "E5:E9")
    types = [criterion["type"] for criterion in verify["criteria"]]
    assert types == ["is_formula", "value_equals", "formula_uses_function", "formula_consistent"]
    # Lời "Mức 1/2" chỉ dành cho giảng viên chọn mức, không vào điều kiện của bài
    assert all("description" not in criterion for criterion in verify["criteria"])


def test_sort_is_recognised_from_rows_that_only_moved():
    _, steps = suggested("sap-xep-loc")
    (sort,) = steps[0].step["blocks"][-1]["criteria"]
    assert sort == {
        "type": "sorted_by",
        "sheet": "Nhan_vien",
        "range": "A3:D9",
        "key_column": "Lương",
        "order": "desc",
    }
    assert steps[0].step["blocks"][0]["text"] == "Sắp xếp vùng A3:D9 theo cột Lương giảm dần."


def test_page_setup_changes_become_one_step_with_header_footer():
    _, (page,) = suggested("trang-in")
    criteria = page.step["blocks"][-1]["criteria"]
    assert [criterion["type"] for criterion in criteria] == ["page_setup", "header_footer"]
    assert criteria[1] == {
        "type": "header_footer",
        "sheet": "Bao_cao",
        "position": "footer_center",
        "contains": "Trang &P",
    }
    assert len(page.changes) == 5


def test_only_first_range_of_a_step_goes_into_the_flow():
    _, steps = suggested("nhap-lieu-dinh-dang")
    ranges = [block for block in steps[0].step["blocks"] if block["kind"] == "range"]
    assert [block["range"] for block in ranges] == ["C4:C6", "D4:D6", "E4:E6"]
    assert "in_guide" not in ranges[0]
    assert all(block["in_guide"] is False for block in ranges[1:])


def test_data_type_is_formatted_before_entering_data():
    _, steps = suggested("nhap-lieu-dinh-dang")
    assert [step.step["title"] for step in steps] == [
        "Định dạng kiểu dữ liệu",
        "Nhập dữ liệu",
        "Định dạng ô: phông chữ, màu nền, đường viền",
    ]
    assert steps[0].step["blocks"][0]["text"] == (
        "Định dạng kiểu dữ liệu trước khi nhập: cột Ngày nhập → Date; cột Số lượng → Number; "
        "cột Tỉ lệ hao hụt → Percentage."
    )


def _save(path: Path, rows: list[list[object]], *, extra_sheet: str | None = None) -> Path:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Du_lieu"
    for row in rows:
        sheet.append(row)
    if extra_sheet:
        book.create_sheet(extra_sheet)["A1"] = "Tổng hợp"
    book.save(path)
    return path


def test_inserted_rows_are_skipped_with_reason(tmp_path: Path):
    rows: list[list[object]] = [["Tên", "Số", "Ghi chú"], *([f"Mục {i}", i, f"gc {i}"] for i in range(1, 9))]
    starter = _save(tmp_path / "de.xlsx", rows)
    changed = [*rows[:4], [None, None, None], *rows[4:]]
    changed[-1] = ["Mục 8", 80, "gc 8"]
    result = suggest_steps_from_files(starter, _save(tmp_path / "dap-an.xlsx", changed))
    assert result.steps == ()
    assert {(skip.change.kind, skip.reason) for skip in result.skipped} == {
        ("row_inserted", LAYOUT_SKIP),
        ("value", MOVED_SKIP),
    }


def test_added_sheet_and_many_ranges_are_split(tmp_path: Path):
    blank = [[None] * 12 for _ in range(30)]
    starter = _save(tmp_path / "de.xlsx", blank)
    filled = [row[:] for row in blank]
    for n in range(RANGES_PER_STEP + 2):
        filled[n * 2][0] = f"Giá trị {n}"  # các ô A1, A3, A5…: mỗi ô một vùng riêng
    solution = _save(tmp_path / "dap-an.xlsx", filled, extra_sheet="Tong_hop")
    result = suggest_steps_from_files(starter, solution)
    titles = [step.step["title"] for step in result.steps]
    assert titles == ["Nhập dữ liệu (1/2)", "Nhập dữ liệu (2/2)", "Thêm trang tính Tong_hop"]
    assert len(result.steps[0].step["blocks"]) == RANGES_PER_STEP + 2  # Yêu cầu, các vùng, Kiểm chứng
    assert result.steps[-1].sheet is None  # bước thêm trang tính làm trên trang tính mặc định
    doc = result.doc("Bài thử", "Du_lieu")
    assert [group["sheet"] for group in doc["groups"]] == ["Du_lieu"]
    assert compile_authoring(doc, "bai-thu").ok


def test_each_table_on_a_sheet_gets_its_own_steps(tmp_path: Path):
    """Hai bảng cách xa nhau trên một trang tính: mỗi bảng đủ cụm kiểu dữ liệu → nhập, tên bước ghi dải dòng;
    tiêu đề nhiều dòng chỉ lấy dòng đầu, tiêu đề bắt đầu bằng “Cột” không lặp chữ."""
    rows: list[list[object]] = [[None] * 3 for _ in range(12)]
    rows[0] = ["Cột SĐT", None, "Ghi chú\n(gõ thử để thấy mất số 0)"]
    rows[7] = ["Hệ số:", None, None]
    starter = _save(tmp_path / "de.xlsx", rows)
    book = load_workbook(starter)
    sheet = book["Du_lieu"]
    for row in (2, 3):
        sheet.cell(row, 1, f"090{row}").number_format = "@"
        sheet.cell(row, 3, f"gc {row}")
    for row in (9, 10):
        sheet.cell(row, 1, row / 4).number_format = "0.00"
    book.save(tmp_path / "dap-an.xlsx")
    result = suggest_steps_from_files(starter, tmp_path / "dap-an.xlsx")
    assert [(step.task, step.step["title"]) for step in result.steps] == [
        (Task.TYPE, "Định dạng kiểu dữ liệu (dòng 2–3)"),
        (Task.DATA, "Nhập dữ liệu (dòng 2–3)"),
        (Task.TYPE, "Định dạng kiểu dữ liệu (dòng 9–10)"),
        (Task.DATA, "Nhập dữ liệu (dòng 9–10)"),
    ]
    assert result.steps[1].step["blocks"][0]["text"] == "Nhập dữ liệu vào cột SĐT, cột Ghi chú như đáp án."
    assert (
        result.steps[2].step["blocks"][0]["text"]
        == "Định dạng kiểu dữ liệu trước khi nhập: cột Hệ số → Number."
    )
    assert compile_authoring(result.doc("Bài thử", "Du_lieu"), "bai-thu").ok


def test_hidden_columns_are_suggested_when_the_table_does_not_start_at_a1(tmp_path: Path):
    """Vùng đang dùng bắt đầu từ B2 (như bài 08): ẩn cột vẫn có điều kiện chấm ở dòng 1."""
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Du_lieu"
    for row in range(2, 6):
        for col in range(2, 6):
            sheet.cell(row, col, f"{row}-{col}")
    book.save(tmp_path / "de.xlsx")
    sheet.column_dimensions["D"].hidden = True
    book.save(tmp_path / "dap-an.xlsx")
    result = suggest_steps_from_files(tmp_path / "de.xlsx", tmp_path / "dap-an.xlsx")
    assert result.skipped == ()
    (step,) = result.steps
    assert step.task == Task.LAYOUT
    assert [check["type"] for check in step.step["blocks"][-1]["criteria"]] == ["row_col_hidden"]
    assert step.step["blocks"][0]["text"] == "Ẩn cột D."  # một cột ghi "D", không ghi "D:D"
