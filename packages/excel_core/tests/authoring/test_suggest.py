"""Gợi ý bước từ chỗ khác nhau giữa đề và đáp án (GĐ9 bước 9.3) trên bộ dữ liệu thử 0.3, không cần LLM.

Bài dựng từ gợi ý phải: biên dịch không lỗi; mọi điều kiện đạt trên đáp án, không bước nào đạt sẵn trên đề;
bài làm đúng qua hết, mỗi bài làm sai của bộ dữ liệu thử trượt ít nhất một điều kiện.
"""

import json
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Border, Font, PatternFill, Side

from excel_core.address import parse_range
from excel_core.authoring import CheckState, compile_authoring, draft_self_check, draft_try_out
from excel_core.authoring.compile import MAX_CHECKPOINTS
from excel_core.authoring.suggest import (
    LAYOUT_SKIP,
    MOVED_SKIP,
    NOISE_SKIP,
    RANGES_PER_STEP,
    Task,
    _filter_condition,
    _header_footer_action,
    suggest_steps_from_files,
)
from excel_core.readers import read_workbook
from excel_core.script import self_check_files
from excel_core.snapshot import FrozenPanes

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CASES = json.loads((FIXTURES / "authoring_cases.json").read_text(encoding="utf-8"))["groups"]
GROUPS = {group["id"]: group for group in CASES}
LIVE_ONLY = {"range_selected", "observation_only", "learner_answer", "printed_to_pdf"}

EXPECTED = {
    "bieu-do": [("Doanh_thu", Task.CHART)],
    "cau-truc": [("Cau_truc", Task.LAYOUT)],
    "cong-thuc": [("Bang_luong", Task.FORMULA)] * 3,
    "dia-chi-nhieu-trang": [("Ban_hang", Task.FORMAT), ("Danh_muc", Task.DATA)],
    "nhap-lieu-dinh-dang": [
        *[("Nhap_lieu", Task.TYPE)] * 3,
        ("Nhap_lieu", Task.DATA),
        ("Nhap_lieu", Task.FORMAT),
    ],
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
    # Ý nghĩa tham số theo tiêu đề cột cùng dòng; bảng tra cố định $ để AI/giảng viên giải thích
    assert formula["argument_notes"] == {"C4": "cột Chức vụ"}
    sums = [block for s in steps[1:] for block in s.step["blocks"] if block["kind"] == "formula"]
    assert [block["argument_notes"] for block in sums] == [
        {"D4:E4": "cột Lương CB và Phụ cấp"},
        {"F4": "cột Tổng"},
    ]
    assert (fill["from"], fill["range"]) == ("E4", "E5:E9")
    types = [criterion["type"] for criterion in verify["criteria"]]
    assert types == ["is_formula", "value_equals", "formula_uses_function", "formula_consistent"]
    # Lời "Mức 1/2" chỉ dành cho giảng viên chọn mức, không vào điều kiện của bài
    assert all("description" not in criterion for criterion in verify["criteria"])


def test_formula_steps_explain_method_mistakes_by_error_code():
    """Desktop chỉ nêu lỗi cách làm công thức (gõ cứng, cộng từng ô) qua phản hồi theo mã lỗi của bước."""
    doc, steps = suggested("cong-thuc")
    codes = [[item["code"] for item in s.step["feedback"]] for s in steps]
    assert codes == [
        ["hardcoded_value", "missing_function", "inconsistent_formula", "absolute_reference"],
        ["hardcoded_value", "missing_function", "used_operator_instead", "inconsistent_formula"],
        ["hardcoded_value", "missing_function", "inconsistent_formula"],
    ]
    base = folder("cong-thuc")

    def said(attempt: str) -> list[str]:
        report = draft_try_out(
            doc, "bai-thu", base / f"{attempt}.xlsx", base / "de.xlsx", base / "dap-an.xlsx"
        ).report
        assert report is not None
        return [item["code"] for step in report["steps"] for item in step["feedback"]]

    assert "hardcoded_value" in said("sai-go-cung")
    assert said("sai-cong-tung-o") == ["used_operator_instead"]
    assert said("dung") == []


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
    assert steps[0].step["blocks"][0]["text"] == (
        "Sắp xếp cả bảng theo cột Lương giảm dần, mỗi dòng dữ liệu vẫn giữ nguyên nội dung."
    )


def test_page_setup_changes_become_one_step_with_header_footer():
    _, (page,) = suggested("trang-in")
    criteria = page.step["blocks"][-1]["criteria"]
    assert [criterion["type"] for criterion in criteria] == ["page_setup", "header_footer"]
    # Chỉ kiểm phần đáp án khác đề; lề, căn giữa giống đề thì không đòi (lề theo máy in, THVP02 Bài 14)
    assert criteria[0] == {
        "type": "page_setup",
        "sheet": "Bao_cao",
        "orientation": "landscape",
        "paper_size": "A4",
        "print_area": "A1:F20",
        "fit_to_pages_wide": 1,
    }
    assert criteria[1] == {
        "type": "header_footer",
        "sheet": "Bao_cao",
        "position": "footer_center",
        "contains": "Trang &P",
    }
    assert len(page.changes) == 5
    # Điều kiện đòi số trang thì lời giao việc và luồng hướng dẫn cũng phải nói tới (THVP02 Bài 13)
    assert "đánh số trang ở giữa chân trang" in page.step["blocks"][0]["text"]
    footer = next(b for b in page.step["blocks"] if b.get("control") == "custom_footer")
    assert "Center section nhập “Trang &[Page]”" in footer["instruction"]


def test_centered_page_number_uses_the_built_in_choice():
    check = {"type": "header_footer", "position": "header_center", "contains": "&P"}
    control, instruction = _header_footer_action(check)
    assert control == "header" and "Page 1" in instruction


def test_data_type_is_formatted_before_entering_data_one_step_per_category():
    _, steps = suggested("nhap-lieu-dinh-dang")
    assert [step.step["title"] for step in steps] == [
        "Định dạng cột Ngày nhập kiểu Date",
        "Định dạng cột Số lượng kiểu Number",
        "Định dạng cột Tỉ lệ hao hụt kiểu Percentage",
        "Nhập dữ liệu",
        "Định dạng: in đậm, tô màu nền, kẻ đường viền",
    ]
    assert steps[0].step["blocks"][0]["text"] == (
        "Định dạng cột Ngày nhập kiểu Date trước khi nhập (Excel hiểu đúng ngày và tự căn phải)."
    )


def test_type_step_guides_through_format_cells():
    """Thẻ Home → nút mở rộng nhóm Number → Format Cells: chọn loại, số chữ số thập phân, OK."""
    _, steps = suggested("nhap-lieu-dinh-dang")
    blocks = steps[2].step["blocks"]  # Percentage, 1 chữ số thập phân
    assert [(b["kind"], b.get("control")) for b in blocks[1:-1]] == [
        ("range", None),
        ("ribbon", "FormatCellsNumberDialog"),
        ("dialog", "category_percentage"),
        ("dialog", "decimal_places"),
        ("dialog", "ok"),
    ]
    assert blocks[4]["instruction"] == "Trong hộp thoại Format Cells, đặt Decimal places là 1."
    # Lỡ gõ trước khi định dạng: phản hồi theo mã lỗi của điều kiện định dạng số
    assert [item["code"] for item in steps[2].step["feedback"]] == ["wrong_category"]


def test_font_fill_and_border_ranges_are_guided_so_the_tutor_never_stops_at_select():
    """Bài 14: vùng chỉ có phông/nền/viền trước đây chỉ có "Chọn vùng", chọn xong gia sư đứng yên và vùng sau
    không được dẫn. Nay nhiều việc thì một lượt hộp thoại Format Cells (dẫn từng điều khiển), một việc có nút
    sẵn thì một nút thẻ Home; giữa hai vùng có Red Flag."""
    _, steps = suggested("nhap-lieu-dinh-dang")
    blocks = steps[-1].step["blocks"]
    assert [b["kind"] for b in blocks] == [
        *["task", "range", "ribbon", "dialog", "dialog", "dialog"],
        *["checkpoint", "range", "ribbon", "verify"],
    ]
    assert blocks[2]["control"] == "FormatCellsNumberDialog"
    assert [b["control"] for b in blocks[3:6]] == ["font_style", "fill_more_colors", "ok"]
    assert "Bold" in blocks[3]["instruction"] and "#D9E1F2" in blocks[4]["instruction"]
    assert [c["type"] for c in blocks[6]["criteria"]] == ["font", "fill"]
    assert blocks[8]["control"] == "BordersAll"  # A3:E6 kẻ đủ khung và đường bên trong: một nút
    assert all(b.get("in_guide", True) for b in blocks if b["kind"] == "range")
    # Thiếu viền: học viên được báo thiếu gì và cách kẻ, không chỉ "chưa đạt"
    feedback = {item["code"]: item["message"] for item in steps[-1].step["feedback"]}
    assert list(feedback) == ["missing_border", "wrong_border_style"]
    assert "nút Borders" in feedback["missing_border"]


def test_data_ranges_are_guided_one_by_one_with_red_flags():
    _, steps = suggested("nhap-lieu-dinh-dang")
    blocks = steps[3].step["blocks"]
    assert [b["kind"] for b in blocks] == ["task", "range", "checkpoint", "range", "verify"]
    assert blocks[2]["pass_message"] == "Đã nhập xong cột Ngày nhập."
    assert [c["range"] for c in blocks[2]["criteria"]] == ["C4:C6"]
    assert [c["range"] for c in blocks[-1]["criteria"]] == ["D4:E6"]  # không lặp điều kiện đã ở cờ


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


def _checked(result, starter: Path, solution: Path) -> list[str]:
    """Biên dịch bài gợi ý rồi tự kiểm trên hai file; trả về lỗi."""
    compiled = compile_authoring(result.doc("Bài thử", "Du_lieu"), "bai-thu")
    assert compiled.ok, [issue.message for issue in compiled.issues if issue.level == "error"]
    return list(self_check_files(compiled.script, starter, solution).errors)


def test_inserted_and_deleted_rows_become_steps_and_later_changes_follow_the_new_layout(tmp_path: Path):
    rows: list[list[object]] = [["Tên", "Số", "Ghi chú"], *([f"Mục {i}", i, f"gc {i}"] for i in range(1, 9))]
    starter = _save(tmp_path / "de.xlsx", rows)
    changed = [*rows[:3], *rows[4:6], [None, None, None], [None, None, None], *rows[6:]]  # xóa Mục 3
    changed[-1] = ["Mục 8", 80, "gc 8"]
    solution = _save(tmp_path / "dap-an.xlsx", changed)
    result = suggest_steps_from_files(starter, solution)

    assert [(step.task, step.step["title"]) for step in result.steps] == [
        (Task.STRUCTURE, "Xóa dòng 4"),
        (Task.STRUCTURE, "Chèn 2 dòng vào trước dòng 6"),
        (Task.DATA, "Nhập dữ liệu"),
    ]
    operations = [b for step in result.steps[:2] for b in step.step["blocks"] if b["kind"] == "operation"]
    assert [(b["action"], b["lines"], b.get("count", 1)) for b in operations] == [
        ("delete", ["4"], 1),
        ("insert", ["6"], 2),
    ]
    assert result.steps[1].step["blocks"][1]["range"] == "A6:A7"  # chọn 2 dòng thì Excel chèn 2 dòng
    assert result.skipped == ()
    assert _checked(result, starter, solution) == []


def test_rows_moved_without_a_check_stay_with_the_author(tmp_path: Path):
    """Chèn dòng ở cuối bảng: không ô nào bị dời nên không tự kiểm được, để giảng viên soạn tay."""
    skipped = {LAYOUT_SKIP, MOVED_SKIP}
    rows: list[list[object]] = [["Tên"], *([None] for _ in range(4)), ["Ký tên"]]
    starter = _save(tmp_path / "de.xlsx", rows)
    result = suggest_steps_from_files(starter, _save(tmp_path / "dap-an.xlsx", [*rows[:3], *rows[5:]]))
    assert all(skip.reason in skipped for skip in result.skipped)


def test_sort_is_recognised_when_a_blank_row_moves_to_the_end(tmp_path: Path):
    """THVP02 Bài 16: bảng có một dòng trống ở giữa, cột Thành tiền là công thức. Dòng đầu bảng đứng yên."""
    data = [["An", 5, 2], ["Dũng", 1, 7], [None, None, None], ["Bình", 9, 1], ["Cúc", 4, 3]]
    order = [0, 3, 4, 1, 2]

    def table(numbers: list[int]) -> list[list[object]]:
        return [["Tên hàng", "Số lượng", "Đơn giá"], *(data[n] for n in numbers)]

    starter = _save(tmp_path / "de.xlsx", table([0, 1, 2, 3, 4]))
    solution = _save(tmp_path / "dap-an.xlsx", table(order))
    result = suggest_steps_from_files(starter, solution)
    (step,) = result.steps
    assert step.task == Task.SORT
    (check,) = step.step["blocks"][-1]["criteria"]
    assert (check["range"], check["key_column"], check["order"]) == ("A1:C6", "Tên hàng", "asc")
    controls = [b["control"] for b in step.step["blocks"] if b["kind"] in {"ribbon", "dialog"}]
    assert controls == ["SortDialog", "sort_by", "order", "ok"]
    assert _checked(result, starter, solution) == []


@pytest.mark.parametrize("group_id", sorted(g for g in GROUPS if EXPECTED[g]))
def test_every_step_has_prepared_hints(group_id: str):
    _, steps = suggested(group_id)
    for step in steps:
        first, second = (step.step["hints"].get(level, {}).get("text", "") for level in ("1", "2"))
        assert first
        # Bước có hàm: bộ biên dịch tự viết gợi ý cấp 2 theo danh mục hàm
        assert second or step.task == Task.FORMULA


def test_added_sheet_and_many_ranges_are_split(tmp_path: Path):
    blank = [[None] * 12 for _ in range(30)]
    starter = _save(tmp_path / "de.xlsx", blank)
    filled = [row[:] for row in blank]
    for n in range(RANGES_PER_STEP + 2):
        filled[n * 2][0] = f"Giá trị {n}"  # các ô A1, A3, A5…: mỗi ô một vùng riêng, cùng một bảng
    solution = _save(tmp_path / "dap-an.xlsx", filled, extra_sheet="Tong_hop")
    result = suggest_steps_from_files(starter, solution)
    # Thêm trang tính trước; nội dung trang mới (A1 "Tổng hợp") cũng thành bước, không có bước trang in giả
    assert [(step.sheet, step.step["title"]) for step in result.steps] == [
        (None, "Thêm trang tính Tong_hop"),
        ("Du_lieu", "Nhập dữ liệu (1/2)"),
        ("Du_lieu", "Nhập dữ liệu (2/2)"),
        ("Tong_hop", "Nhập dữ liệu"),
    ]
    kinds = [block["kind"] for block in result.steps[1].step["blocks"]]
    # Tối đa 8 Red Flag một bước: bước chỉ gồm 9 vùng, vùng nào cũng vào luồng (vùng thứ 10 sang bước sau)
    assert (kinds.count("range"), kinds.count("checkpoint")) == (MAX_CHECKPOINTS + 1, MAX_CHECKPOINTS)
    assert all(block.get("in_guide", True) for block in result.steps[1].step["blocks"])
    doc = result.doc("Bài thử", "Du_lieu")
    # Bước thêm trang tính làm trên trang mặc định, chung nhóm với các bước của trang đó
    assert [(group["sheet"], len(group["steps"])) for group in doc["groups"]] == [
        ("Du_lieu", 3),
        ("Tong_hop", 1),
    ]
    compiled = compile_authoring(doc, "bai-thu")
    assert compiled.ok, [issue.message for issue in compiled.issues if issue.level == "error"]
    # Bước thêm trang tính dẫn bấm + rồi đổi tên tab (add_sheet), không dẫn "Chọn vùng A1" (học viên tưởng
    # bước kiểm ô A1)
    sheet_step = next(
        step for step in compiled.script["steps"] if step["title"].startswith("Thêm trang tính")
    )
    assert [(item["action"], item["sheet"]) for item in sheet_step["guide"]] == [("add_sheet", "Tong_hop")]
    assert "nút +" in sheet_step["hints"][3]["actions"][0]
    report = draft_self_check(doc, "bai-thu", starter, solution)
    assert {item.state for item in report.results} == {CheckState.PASSED}


def test_table_built_on_an_added_sheet_is_suggested_with_its_formatting(tmp_path: Path):
    """Bài tạo bảng (THVP02 Bài 14): học viên thêm trang rồi dựng bảng; gợi ý cả giá trị lẫn định dạng,
    so với trang trống (ô General, không viền, không tô; phông nền là phông hay gặp nhất của trang)."""
    starter = _save(tmp_path / "de.xlsx", [["Mẫu"]])
    book = load_workbook(starter)
    sheet = book.create_sheet("Bai_lam")
    for row in range(1, 5):
        for col in range(1, 4):
            sheet.cell(row, col, f"ô {row}-{col}").font = Font(name="Times New Roman", size=11)
    sheet["A1"].font = Font(name="Times New Roman", size=11, bold=True)
    sheet["A1"].fill = PatternFill("solid", fgColor="FFD9E1F2")
    thin = Side(style="thin")
    for row in sheet["A1:C4"]:
        for cell in row:
            cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
    sheet.merge_cells("A1:C1")
    book.save(tmp_path / "dap-an.xlsx")
    result = suggest_steps_from_files(starter, tmp_path / "dap-an.xlsx")
    assert result.steps[0].task == Task.SHEET
    kinds = {change.kind.value for step in result.steps[1:] for change in step.changes}
    assert {"value", "font", "fill", "border", "merged"} <= kinds
    assert all(step.sheet == "Bai_lam" for step in result.steps[1:])
    doc = result.doc("Tạo bảng", "Du_lieu")
    report = draft_self_check(doc, "bai-thu", starter, tmp_path / "dap-an.xlsx")
    assert report.compiled and {item.state for item in report.results} == {CheckState.PASSED}


def test_small_row_height_changes_are_noise_not_steps(tmp_path: Path):
    """Hai file lưu trên hai máy: chiều cao dòng tự động lệch 0,5–1,75 pt (13,8 ↔ 15); đổi thật (≥ 2 pt) vẫn
    thành bước."""
    starter = _save(tmp_path / "de.xlsx", [["Tên"], ["An"], ["Bình"]])
    book = load_workbook(starter)
    sheet = book.active
    assert sheet is not None
    for row in (1, 2, 3):
        sheet.row_dimensions[row].height = 13.8
    book.save(starter)
    book = load_workbook(starter)
    sheet = book.active
    assert sheet is not None
    sheet.row_dimensions[1].height = 30
    sheet.row_dimensions[2].height = 15
    sheet.row_dimensions[3].height = 15
    book.save(tmp_path / "dap-an.xlsx")
    result = suggest_steps_from_files(starter, tmp_path / "dap-an.xlsx")
    assert [change.range for step in result.steps for change in step.changes] == ["1:1"]
    assert {(skip.change.range, skip.reason) for skip in result.skipped} == {
        ("2:2", NOISE_SKIP),
        ("3:3", NOISE_SKIP),
    }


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
        (Task.TYPE, "Định dạng cột SĐT kiểu Text (dòng 2–3)"),
        (Task.DATA, "Nhập dữ liệu cột SĐT, cột Ghi chú (dòng 2–3)"),
        (Task.TYPE, "Định dạng cột Hệ số kiểu Number (dòng 9–10)"),
        (Task.DATA, "Nhập dữ liệu cột Hệ số (dòng 9–10)"),
    ]
    assert result.steps[0].step["blocks"][0]["text"] == (
        "Định dạng cột SĐT kiểu Text trước khi nhập (ô Text giữ nguyên số 0 ở đầu, không đổi thành số)."
    )
    assert (
        result.steps[1].step["blocks"][0]["text"]
        == "Nhập vào cột SĐT, cột Ghi chú: “0902”, “0903”, “gc 2”, “gc 3”."
    )
    assert result.steps[2].step["blocks"][0]["text"] == "Định dạng cột Hệ số kiểu Number trước khi nhập."
    # Số có 0 ở đầu: phản hồi khi giá trị sai nhắc định dạng Text trước khi gõ
    feedback = {item["code"]: item["message"] for item in result.steps[1].step["feedback"]}
    assert "số 0 ở đầu bị mất" in feedback["wrong_value"]
    assert compile_authoring(result.doc("Bài thử", "Du_lieu"), "bai-thu").ok


def test_labels_cover_several_columns_and_skip_answer_cells_above(tmp_path: Path):
    """Nhãn vùng nhiều cột theo tiêu đề đầu/cuối; ô ngay trên cũng là ô học viên làm thì tìm tiêu đề cao hơn,
    và vùng cùng cột nằm liền nhau gộp thành một lần chọn."""
    rows: list[list[object]] = [["Mã NV", "Họ tên", "Số ĐT", "Kết luận"], *([None] * 4 for _ in range(4))]
    rows[1][3] = "?"  # D2 có sẵn chữ mẫu: diff tách D2 (chữ → chữ) khỏi D3:D4 (trống → chữ)
    starter = _save(tmp_path / "de.xlsx", rows)
    book = load_workbook(starter)
    sheet = book["Du_lieu"]
    for row in (2, 3, 4):
        for col in (1, 2, 3):
            sheet.cell(row, col, f"x{row}{col}")
    sheet.cell(2, 4, "Dấu phẩy")
    sheet.cell(3, 4, "Dấu phẩy")
    sheet.cell(4, 4, "Dấu phẩy")
    book.save(tmp_path / "dap-an.xlsx")
    result = suggest_steps_from_files(starter, tmp_path / "dap-an.xlsx")
    data = next(step for step in result.steps if step.task == Task.DATA)
    ranges = [(b["range"], b.get("label")) for b in data.step["blocks"] if b["kind"] == "range"]
    assert ranges == [("A2:C4", "cột Mã NV đến Số ĐT"), ("D2:D4", "cột Kết luận")]


def test_alignment_and_row_height_steps_guide_through_the_ribbon(tmp_path: Path):
    """Chỉ bấm nút căn lề cho thuộc tính khác đề (bấm lại nút đang bật sẽ tắt nó); đổi chiều cao dòng qua
    Home → Format → Row Height, số đo trong lời không bị rà là số liệu bịa."""
    from openpyxl.styles import Alignment

    rows: list[list[object]] = [["Tên", "Ghi chú"], ["An", "a"], ["Bình", "b"]]
    starter = _save(tmp_path / "de.xlsx", rows)
    book = load_workbook(starter)
    sheet = book["Du_lieu"]
    for row in (2, 3):
        sheet.cell(row, 2).alignment = Alignment(horizontal="center", vertical="bottom", wrap_text=True)
    sheet.row_dimensions[1].height = 30.5
    book.save(tmp_path / "dap-an.xlsx")
    result = suggest_steps_from_files(starter, tmp_path / "dap-an.xlsx")
    align, height = result.steps
    assert [(b["kind"], b.get("control")) for b in align.step["blocks"][1:-1]] == [
        ("range", None),
        ("ribbon", "AlignCenter"),
        ("ribbon", "WrapText"),
    ]
    assert height.step["title"] == "Đổi chiều cao dòng"
    assert [b.get("control") for b in height.step["blocks"][1:-1]] == [None, "FormatCellsMenu", "RowHeight"]
    assert height.step["blocks"][3]["instruction"] == "Chọn Row Height, gõ 30.5 rồi bấm OK."
    doc = result.doc("Bài thử", "Du_lieu")
    report = draft_self_check(doc, "bai-thu", tmp_path / "de.xlsx", tmp_path / "dap-an.xlsx")
    assert report.compiled and [f.message for f in report.findings if f.level == "error"] == []
    assert not [f for f in report.findings if "30.5" in f.message]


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
    assert step.step["title"] == "Ẩn, hiện dòng/cột"
    assert [check["type"] for check in step.step["blocks"][-1]["criteria"]] == ["row_col_hidden"]
    assert step.step["blocks"][0]["text"] == "Ẩn cột D."  # một cột ghi "D", không ghi "D:D"


def test_merges_come_before_other_ranges_they_overlap():
    """Excel gộp ô thì xóa viền đã kẻ trên từng ô của vùng (cả nút Merge & Center): vùng gộp phải làm trước
    vùng kẻ viền chồng lên nó (bài 14 bảng chấm công: B10, C10:I10 rồi mới gộp B10:J10)."""
    from excel_core.authoring.suggest import _merges_first, _Unit
    from excel_core.diff import Change, ChangeKind

    def unit(address: str, kind: ChangeKind) -> _Unit:
        return _Unit(address, address, "", [Change("S", kind, address, "", "")], [], [], "")

    units = [
        unit("B3:B9", ChangeKind.BORDER),
        unit("B10", ChangeKind.BORDER),
        unit("C10:I10", ChangeKind.BORDER),
        unit("L5", ChangeKind.FONT),
        unit("B10:J10", ChangeKind.MERGED),
        unit("X1:Y1", ChangeKind.MERGED),  # không chồng vùng nào: giữ chỗ
    ]
    assert [u.address for u in _merges_first(units)] == ["B3:B9", "B10:J10", "B10", "C10:I10", "L5", "X1:Y1"]


def test_formula_without_a_function_copied_down_is_entered_once_then_filled(tmp_path: Path):
    """Bài 14: B13:B15 là =B12+1 sao chép xuống. Công thức không hàm trước đây không có điều kiện
    formula_consistent nên chỉ dẫn "Chọn vùng B13:B15" rồi đứng; nay nhập ở ô đầu rồi sao chép."""
    rows: list[list[object]] = [["STT"], [1], [None], [None], [None]]
    starter = _save(tmp_path / "de.xlsx", rows)
    solution = _save(tmp_path / "dap-an.xlsx", [["STT"], [1], ["=A2+1"], ["=A3+1"], ["=A4+1"]])
    (step,) = suggest_steps_from_files(starter, solution).steps
    blocks = step.step["blocks"]
    assert [b["kind"] for b in blocks] == ["task", "formula", "fill", "verify"]
    assert (blocks[1]["range"], blocks[2]["from"], blocks[2]["range"]) == ("A3", "A3", "A4:A5")
    assert "formula_consistent" in {c["type"] for c in blocks[-1]["criteria"]}


def test_page_setup_is_guided_inside_the_page_setup_dialog():
    """Trước đây luồng chỉ có "Chọn vùng A1:F20" (vùng in): chọn xong gia sư không dẫn gì thêm."""
    _, (step,) = suggested("trang-in")
    blocks = step.step["blocks"]
    area = next(b for b in blocks if b["kind"] == "range")
    assert area["range"] == "A1:F20" and area["in_guide"] is False
    actions = [b for b in blocks if b["kind"] in {"ribbon", "dialog"}]
    assert actions[0]["control"] == "PageSetupPageDialog"
    assert [b["control"] for b in actions[1:]] == [
        "landscape",
        "paper_size",
        "fit_to",
        "fit_pages_wide",
        "fit_pages_tall",
        "custom_footer",
        "print_area",
        "ok",
    ]
    assert actions[-2]["instruction"].endswith("gõ A1:F20.")
    assert actions[5]["instruction"] == "Xóa trống ô tall."  # đáp án chỉ ép chiều ngang
    assert compile_authoring(suggested("trang-in")[0], "trang-in").ok


def test_print_titles_and_cleared_print_area_are_guided(tmp_path: Path):
    """Mở Rộng 04, 06: bỏ vùng in cũ, lặp lại dòng tiêu đề ở đầu mỗi trang."""
    starter = _save(tmp_path / "de.xlsx", [["Tên", "Số"], ["Bút", 1]])
    solution = _save(tmp_path / "dap-an.xlsx", [["Tên", "Số"], ["Bút", 1]])
    book = load_workbook(starter)
    book["Du_lieu"].print_area = "A1:B1"
    book.save(starter)
    book = load_workbook(solution)
    book["Du_lieu"].print_title_rows = "1:1"
    book.save(solution)
    (step,) = suggest_steps_from_files(starter, solution).steps
    (check,) = step.step["blocks"][-1]["criteria"]
    assert check == {
        "type": "page_setup",
        "sheet": "Du_lieu",
        "print_area_cleared": True,
        "title_rows": "1:1",
    }
    dialogs = {b["control"]: b.get("instruction") for b in step.step["blocks"] if b["kind"] == "dialog"}
    assert dialogs["rows_to_repeat"].endswith("gõ $1:$1.")
    assert dialogs["print_area"].endswith("xóa trống.")
    assert "lặp lại dòng tiêu đề 1 ở đầu mỗi trang" in step.step["blocks"][0]["text"]


def test_merged_rows_and_differently_formatted_rows_are_not_selected_together(tmp_path: Path):
    """Bài 14: B8:H8, B9:H9 gộp ô, B10:H10 tô nền từng bị ghép thành một vùng B8:H10 (cùng các cột, liền nhau)
    rồi dẫn gộp và tô cả vùng. Chỉ ghép vùng định dạng giống hệt nhau, không ghép vùng gộp ô."""
    blank = [[None] * 8 for _ in range(12)]
    starter = _save(tmp_path / "de.xlsx", blank)
    path = _save(tmp_path / "dap-an.xlsx", blank)
    book = load_workbook(path)
    sheet = book["Du_lieu"]
    sheet.merge_cells("B8:H8")
    sheet.merge_cells("B9:H9")
    for col in "BCDEFGH":
        sheet[f"{col}10"].fill = PatternFill("solid", fgColor="FFFF00")
        sheet[f"{col}11"].fill = PatternFill("solid", fgColor="FFFF00")
    book.save(path)
    (step,) = suggest_steps_from_files(starter, path).steps
    blocks = step.step["blocks"]
    pairs = {(b["range"], blocks[i + 1]["control"]) for i, b in enumerate(blocks) if b["kind"] == "range"}
    assert pairs == {("B8:H8", "MergeCells"), ("B9:H9", "MergeCells"), ("B10:H11", "CellFillColorPicker")}


def _price_table(path: Path, *, title: str = "BẢNG GIÁ", money: str, filled: bool) -> Path:
    """Bảng giá nhỏ: tiêu đề và mã hàng có sẵn trong đề, học viên nhập cột Đơn giá."""
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Gia"
    sheet["B2"] = title
    for column, name in enumerate(("Mã hàng", "Đơn giá"), start=2):
        sheet.cell(4, column, name)
    for row, (code, price) in enumerate((("A01", 5000), ("A02", 12000), ("A03", 7000)), start=5):
        sheet.cell(row, 2, code)
        cell = sheet.cell(row, 3, price if filled else None)
        cell.number_format = money
    workbook.save(path)
    return path


DOLLAR = '_("$"* #,##0.00_);_("$"* \\(#,##0.00\\);_("$"* "-"??_);_(@_)'
PLAIN = '_(* #,##0.00_);_(* \\(#,##0.00\\);_(* "-"??_);_(@_)'


def test_overwritten_source_data_and_lost_number_format_fail(tmp_path: Path):
    """Lỗi L02: bài làm ghi đè tiêu đề của đề, hay xóa định dạng số, từng được chấm đạt."""
    starter = _price_table(tmp_path / "de.xlsx", money=DOLLAR, filled=False)
    solution = _price_table(tmp_path / "dap-an.xlsx", money=PLAIN, filled=True)
    result = suggest_steps_from_files(starter, solution)
    guarded = {(check["type"], check["range"]) for check in result.global_checks}
    assert guarded == {("data_unchanged", "B2"), ("data_unchanged", "B4:B7"), ("data_unchanged", "C4")}
    (data,) = result.steps
    kinds = [c["type"] for b in data.step["blocks"] if b["kind"] == "verify" for c in b["criteria"]]
    assert kinds == ["value_equals", "number_format"]

    doc = result.doc("Bảng giá", "Gia")
    assert compile_authoring(doc, "bang-gia").ok

    def failed(current: Path) -> bool:
        report = draft_try_out(doc, "bang-gia", current, starter, solution).report
        assert report is not None
        checks = [*report["global_checks"], *(c for step in report["steps"] for c in step["checks"])]
        return any(check["status"] == "failed" for check in checks)

    assert not failed(solution)
    assert failed(_price_table(tmp_path / "mat-dinh-dang.xlsx", money="General", filled=True))
    assert failed(_price_table(tmp_path / "ghi-de.xlsx", title="Xin chào", money=PLAIN, filled=True))


def test_currency_symbol_and_unit_are_suggested_and_checked(tmp_path: Path):
    """T13: nhập VND thay USD, "Bộ" thay "Cái" từng được chấm đạt."""

    def book(name: str, *formats: str) -> Path:
        wb = Workbook()
        ws = wb.active
        ws.title = "Gia"
        for col, (header, code) in enumerate(zip(("Giá", "Số lượng"), formats, strict=True), start=2):
            ws.cell(3, col, header)
            for row in (4, 5):
                ws.cell(row, col, row * 10).number_format = code
        wb.save(tmp_path / name)
        return tmp_path / name

    usd, unit = "_([$USD]\\ * #,##0.00_);_([$USD]\\ * \\(#,##0.00\\);_(@_)", '0\\ "Cái"'
    starter, solution = book("de.xlsx", "General", "General"), book("dap-an.xlsx", usd, unit)
    result = suggest_steps_from_files(starter, solution)
    assert [item.step["title"].split(" kiểu ")[1] for item in result.steps] == [
        "Accounting, ký hiệu USD",
        'Custom, mã 0 "Cái"',
    ]
    controls = [
        [item["control"] for item in step.step["blocks"] if item["kind"] == "dialog"] for step in result.steps
    ]
    assert controls == [
        ["category_accounting", "decimal_places", "currency_symbol", "ok"],
        ["category_custom", "custom_type", "ok"],
    ]
    doc = result.doc("Đơn vị", "Gia")
    assert compile_authoring(doc, "don-vi").ok

    def codes(name: str, *formats: str) -> set[str | None]:
        report = draft_try_out(doc, "don-vi", book(name, *formats), starter, solution).report
        assert report is not None
        return {c["code"] for step in report["steps"] for c in step["checks"] if c["status"] == "failed"}

    assert codes("dung.xlsx", usd, unit) == set()
    assert codes("sai-tien.xlsx", usd.replace("USD", "VND"), unit) == {"wrong_unit"}
    assert codes("sai-don-vi.xlsx", usd, '0 "Bộ"') == {"wrong_unit"}


def test_untouched_data_never_covers_cells_the_learner_changes():
    for group_id in sorted(GROUPS):
        result = suggest_steps_from_files(folder(group_id) / "de.xlsx", folder(group_id) / "dap-an.xlsx")
        assert len(result.global_checks) <= 20
        changed = [
            (c.sheet, parse_range(c.range))
            for item in result.steps
            for c in item.changes
            if c.range and c.kind.value in {"value", "formula"}
        ]
        for check in result.global_checks:
            area = parse_range(check["range"])
            assert not any(sheet == check["sheet"] and rng.intersects(area) for sheet, rng in changed)


def _frozen_book(path: Path, pane: str | None, *, top_left: str | None = None) -> Path:
    book = Workbook()
    sheet = book.active
    for row in range(1, 12):
        sheet.append([f"dòng {row}", row, row * 2])
    sheet.freeze_panes = pane
    if top_left:
        sheet.sheet_view.topLeftCell = top_left
    book.save(path)
    return path


def test_freeze_panes_is_suggested_guided_and_graded(tmp_path: Path):
    starter = _frozen_book(tmp_path / "de.xlsx", None)
    solution = _frozen_book(tmp_path / "dap-an.xlsx", "B4")
    result = suggest_steps_from_files(starter, solution)
    (step,) = result.steps
    assert step.task == "freeze"
    assert [(c.before, c.after) for c in step.changes] == [("không có", "3 dòng đầu, 1 cột đầu")]
    blocks = step.step["blocks"]
    assert [b["range"] for b in blocks if b["kind"] == "range"] == ["B4"]
    assert [b["control"] for b in blocks if b["kind"] == "ribbon"] == [
        "ViewFreezePanesGallery",
        "FreezePanes",
    ]
    assert blocks[-1]["criteria"] == [
        {"type": "freeze_panes", "frozen_rows": 3, "frozen_cols": 1, "sheet": "Sheet"}
    ]

    doc = result.doc("Cố định khung", "Sheet")
    assert compile_authoring(doc, "co-dinh-khung").ok
    for current, status in (
        (solution, "passed"),
        (starter, "failed"),
        (_frozen_book(tmp_path / "sai.xlsx", "B5"), "failed"),
    ):
        report = draft_try_out(doc, "co-dinh-khung", current, starter, solution).report
        assert report is not None
        assert [c["status"] for s in report["steps"] for c in s["checks"]] == [status], current.name


def test_panes_frozen_while_scrolled_count_from_the_top_visible_row(tmp_path: Path):
    path = _frozen_book(tmp_path / "cuon.xlsx", "A4", top_left="A3")
    (sheet,) = read_workbook(path).sheets.values()
    assert sheet.frozen == FrozenPanes(5, 0)


def test_filter_by_date_group_names_the_visible_date(tmp_path: Path):
    """Lọc theo nhóm ngày không đọc được tiêu chí: lời nêu ngày còn hiện, điều kiện không đòi tiêu chí."""
    from datetime import datetime

    from openpyxl.worksheet.filters import DateGroupItem, FilterColumn, Filters

    rows: list[list[object]] = [["Mã", "Ngày bán"], *[[f"H{d}", datetime(2025, 3, d)] for d in range(1, 6)]]
    starter = _save(tmp_path / "de.xlsx", rows)
    book = load_workbook(starter)
    sheet = book["Du_lieu"]
    sheet.auto_filter.ref = "A1:B6"
    day = DateGroupItem(year=2025, month=3, day=1, dateTimeGrouping="day")
    sheet.auto_filter.filterColumn.append(FilterColumn(colId=1, filters=Filters(dateGroupItem=[day])))
    for row in range(3, 7):
        sheet.row_dimensions[row].hidden = True
    book.save(tmp_path / "dap-an.xlsx")
    (item,) = suggest_steps_from_files(starter, tmp_path / "dap-an.xlsx").steps
    assert item.step["blocks"][0]["text"] == "Bật lọc cho bảng rồi chỉ hiện Ngày bán = 01/03/2025."
    checks = [c for b in item.step["blocks"] if b["kind"] == "verify" for c in b["criteria"]]
    (check,) = [c for c in checks if c["type"] == "autofilter"]
    assert check["column"] == "Ngày bán" and "criteria" not in check


def test_filter_step_points_at_the_filter_button():
    _, steps = suggested("sap-xep-loc")
    step = next(item.step for item in steps if item.task == Task.FILTER)
    button = next(b for b in step["blocks"] if b["kind"] == "ribbon")
    assert (button["tab"], button["control"]) == ("TabData", "Filter")
    assert "bấm mũi tên ở cột" in button["instruction"]


@pytest.mark.parametrize(
    ("values", "text"),
    [
        (["*Đường*"], "Tên SP có chứa “Đường”"),
        (["Gạo*"], "Tên SP bắt đầu bằng “Gạo”"),
        (["*lức"], "Tên SP kết thúc bằng “lức”"),
        (["Gạo lức", "Bún"], "Tên SP = Gạo lức, Bún"),
    ],
)
def test_filter_wildcards_are_written_as_words(values: list[str], text: str):
    assert _filter_condition("Tên SP", values) == text


def _question_book(path: Path, answer: str, count: object) -> Path:
    book = Workbook()
    sheet = book.active
    sheet["B2"], sheet["B3"] = "Câu 1: Đề bài yêu cầu làm gì? (đọc đề rồi trả lời)", answer
    sheet["B5"], sheet["B6"] = "Câu 2: Có mấy loại hàng?", count
    book.save(path)
    return path


def test_free_answer_is_not_compared_word_by_word(tmp_path: Path):
    starter = _question_book(tmp_path / "de.xlsx", "?", "?")
    solution = _question_book(tmp_path / "dap-an.xlsx", "Tổng hợp số lượng bán theo sản phẩm", 5)
    result = suggest_steps_from_files(starter, solution)
    criteria = [c for s in result.steps for c in s.step["blocks"][-1]["criteria"]]
    assert {(c["type"], c["range"]) for c in criteria} >= {("answered", "B3"), ("value_equals", "B6")}
    step = next(s.step for s in result.steps if s.step["blocks"][-1]["criteria"][0]["type"] == "answered")
    assert "Đề bài yêu cầu làm gì?" in step["blocks"][0]["text"]
    assert "Tổng hợp" not in json.dumps(step, ensure_ascii=False)
    assert [f["code"] for f in step["feedback"]] == ["not_answered"]

    doc = result.doc("Câu hỏi", "Sheet")
    assert compile_authoring(doc, "cau-hoi").ok
    other = _question_book(tmp_path / "khac.xlsx", "Tính xem mỗi mặt hàng bán được bao nhiêu", 5)
    for current, passed in ((solution, True), (other, True), (starter, False)):
        report = draft_try_out(doc, "cau-hoi", current, starter, solution).report
        assert report is not None
        assert all(c["status"] == "passed" for s in report["steps"] for c in s["checks"]) is passed


def test_moved_page_number_must_be_removed_from_its_old_place(tmp_path: Path):
    """Đề đánh số trang ở bên phải chân trang, đáp án chuyển ra giữa đầu trang (THVP02 Bài 13)."""

    def book(name: str, *, old: bool, new: bool) -> Path:
        workbook = Workbook()
        sheet = workbook.active
        sheet["A1"] = "Bảng kê"
        if old:
            sheet.oddFooter.right.text = "&P"
        if new:
            sheet.oddHeader.center.text = "&P"
        workbook.save(tmp_path / name)
        return tmp_path / name

    starter = book("de.xlsx", old=True, new=False)
    solution = book("dap-an.xlsx", old=False, new=True)
    result = suggest_steps_from_files(starter, solution)
    (page,) = result.steps
    assert [(c["type"], c["position"]) for c in page.step["blocks"][-1]["criteria"]] == [
        ("header_footer", "header_center"),
        ("header_footer_empty", "footer_right"),
    ]
    assert "xóa nội dung cũ bên phải chân trang" in page.step["blocks"][0]["text"]
    controls = [b["control"] for b in page.step["blocks"] if b.get("kind") == "dialog"]
    assert controls == ["custom_footer", "header", "ok"]

    doc = result.doc("Số trang", "Sheet")
    for current, codes in (
        (solution, []),
        (book("sai.xlsx", old=True, new=True), ["header_footer_not_empty"]),
    ):
        report = draft_try_out(doc, "so-trang", current, starter, solution).report
        assert report is not None
        found = [c["code"] for s in report["steps"] for c in s["checks"] if c["status"] != "passed"]
        assert found == codes


def _priced_book(path: Path, names: dict[str, str], formula: str | None = None, value: float = 0) -> Path:
    from openpyxl.workbook.defined_name import DefinedName

    book = Workbook()
    summary, data = book.active, book.create_sheet("Data")
    summary.title = "Tong"
    summary["A1"] = "Tổng tiền"
    data.append(["Tiền"])
    for number in range(1, 9):
        data.append([number * 10])
    if formula:
        summary["B1"] = formula
    for name, ref in names.items():
        book.defined_names[name] = DefinedName(name, attr_text=ref)
    book.save(path)
    return _cached(path, {"Tong": {"B1": value}}) if formula else path


def _cached(path: Path, values: dict[str, dict[str, float]]) -> Path:
    """Ghi giá trị đã tính vào ô công thức (openpyxl không tính, Excel mới tính)."""
    import re
    import zipfile

    order = load_workbook(path).sheetnames
    with zipfile.ZipFile(path) as source:
        parts = {item: source.read(item) for item in source.namelist()}
    for sheet, cells in values.items():
        part = f"xl/worksheets/sheet{order.index(sheet) + 1}.xml"
        text = parts[part].decode("utf-8")
        for cell, value in cells.items():
            text = re.sub(rf'(<c r="{cell}"[^>]*><f>[^<]*</f>)<v ?/?>(</v>)?', rf"\g<1><v>{value}</v>", text)
        parts[part] = text.encode("utf-8")
    with zipfile.ZipFile(path, "w") as target:
        for item, data in parts.items():
            target.writestr(item, data)
    return path


def _statuses(doc: dict, current: Path, starter: Path, solution: Path) -> list[str]:
    report = draft_try_out(doc, "ten-vung", current, starter, solution).report
    assert report is not None
    return [c["status"] for s in report["steps"] for c in s["checks"]]


def test_defined_name_is_suggested_before_the_formula_that_uses_it(tmp_path: Path):
    right = {"tbData.Tien": "Data!$A$2:$A$9"}
    starter = _priced_book(tmp_path / "de.xlsx", {})
    solution = _priced_book(tmp_path / "dap-an.xlsx", right, "=SUM(tbData.Tien)", 360)
    result = suggest_steps_from_files(starter, solution)
    assert [(s.sheet, s.task) for s in result.steps] == [("Data", "name"), ("Tong", "formula")]
    naming, formula = (s.step for s in result.steps)
    assert naming["blocks"][-1]["criteria"] == [
        {"type": "defined_name", "name": "tbData.Tien", "range": "A2:A9", "sheet": "Data"}
    ]
    assert [b["control"] for b in naming["blocks"] if b["kind"] == "ribbon"] == ["NameBox"]
    (typed,) = [b for b in formula["blocks"] if b["kind"] == "formula"]
    assert typed["arguments"] == [{"expression": "tbData.Tien"}]

    doc = result.doc("Tên vùng", "Tong")
    assert compile_authoring(doc, "ten-vung").ok
    assert set(_statuses(doc, solution, starter, solution)) == {"passed"}
    direct = _priced_book(tmp_path / "chon-thang.xlsx", right, "=SUM(Data!A2:A9)", 360)
    assert "failed" in _statuses(doc, direct, starter, solution)  # đúng giá trị nhưng không dùng tên
    short = _priced_book(tmp_path / "thieu.xlsx", {"tbData.Tien": "Data!$A$2:$A$8"}, "=SUM(tbData.Tien)", 360)
    assert _statuses(doc, short, starter, solution)[0] == "failed"


def test_editing_and_deleting_names_goes_through_name_manager(tmp_path: Path):
    starter = _priced_book(tmp_path / "de.xlsx", {"cu": "Data!$A$2", "Tien": "Data!$A$2:$A$5"})
    solution = _priced_book(tmp_path / "dap-an.xlsx", {"Tien": "Data!$A$2:$A$9"})
    result = suggest_steps_from_files(starter, solution)
    assert [s.step["title"] for s in result.steps] == ["Xóa tên vùng cu", "Sửa vùng của tên Tien"]
    for item in result.steps:
        assert [b["control"] for b in item.step["blocks"] if b["kind"] == "ribbon"] == ["NameManager"]
    doc = result.doc("Tên vùng", "Tong")
    assert compile_authoring(doc, "ten-vung").ok
    assert _statuses(doc, solution, starter, solution) == ["passed", "passed"]
    assert _statuses(doc, starter, starter, solution) == ["failed", "failed"]


def test_name_deleted_by_a_later_step_is_not_an_error_on_the_solution(tmp_path: Path):
    starter = _priced_book(tmp_path / "de.xlsx", {"cu": "Data!$A$2"})
    solution = _priced_book(tmp_path / "dap-an.xlsx", {})
    doc = suggest_steps_from_files(starter, solution).doc("Tên vùng", "Tong")
    script = compile_authoring(doc, "ten-vung").script
    first = json.loads(json.dumps(script["steps"][0]))
    first["id"] = "s0_sua"
    first["checks"] = [{"type": "defined_name", "name": "cu", "sheet": "Data", "range": "A2:A9"}]
    first["checkpoints"] = []
    script["steps"].insert(0, first)
    report = self_check_files(script, starter, solution)
    assert not report.errors
    assert any("tên vùng còn được sửa hoặc xóa" in w for w in report.warnings)


def _subtotal_book(path: Path, *, formula: str | None, value: float, hidden: tuple[int, ...] = ()) -> Path:
    book = Workbook()
    sheet = book.active
    sheet.title = "Tong"
    sheet.append(["Loại", "Tiền"])
    for number in range(2, 8):
        sheet.append(["A" if number < 5 else "B", number * 10])
    sheet["A9"] = "Tổng cộng"
    if formula:
        sheet["B9"] = formula
    if hidden:
        sheet.auto_filter.ref = "A1:B7"
        sheet.auto_filter.add_filter_column(0, ["A"])
        for row in hidden:
            sheet.row_dimensions[row].hidden = True
    book.save(path)
    return _cached(path, {"Tong": {"B9": value}}) if formula else path


def test_subtotal_is_graded_by_arguments_when_the_solution_is_filtered(tmp_path: Path):
    """L23: đáp án đã lọc nên ô SUBTOTAL là tổng sau lọc; làm đúng mà chưa lọc không được báo sai."""
    starter = _subtotal_book(tmp_path / "de.xlsx", formula=None, value=0)
    right = "=SUBTOTAL(9,B2:B7)"
    solution = _subtotal_book(tmp_path / "dap-an.xlsx", formula=right, value=90, hidden=(5, 6, 7))
    result = suggest_steps_from_files(starter, solution)
    step = next(s.step for s in result.steps if s.task == Task.FORMULA)
    types = {c["type"] for c in step["blocks"][-1]["criteria"]}
    assert "value_equals" not in types and "formula_arguments" in types
    doc = result.doc("Lọc", "Tong")
    only = {**doc, "groups": [{**doc["groups"][0], "steps": [step]}]}
    unfiltered = _subtotal_book(tmp_path / "chua-loc.xlsx", formula=right, value=270)
    assert set(_statuses(only, unfiltered, starter, solution)) == {"passed"}
    wrong = _subtotal_book(tmp_path / "sai.xlsx", formula="=SUBTOTAL(9,B2:B6)", value=200)
    assert "failed" in _statuses(only, wrong, starter, solution)


def test_subtotal_without_filter_still_compares_the_value(tmp_path: Path):
    starter = _subtotal_book(tmp_path / "de.xlsx", formula=None, value=0)
    solution = _subtotal_book(tmp_path / "dap-an.xlsx", formula="=SUBTOTAL(9,B2:B7)", value=270)
    (item,) = suggest_steps_from_files(starter, solution).steps
    types = {c["type"] for c in item.step["blocks"][-1]["criteria"]}
    assert "value_equals" in types and "formula_arguments" not in types


def _table_book(path: Path, *, blank_row: bool = False, **table) -> Path:
    from openpyxl.worksheet.table import Table, TableStyleInfo

    book = Workbook()
    sheet = book.active
    sheet.title = "Ban"
    sheet["A1"] = "Bảng kê bán hàng"
    sheet.append([])
    rows = [["Mã", "Tên", "Tiền"], *([f"H{n}", f"Hàng số {n}", n * 100] for n in range(1, 7))]
    if blank_row:
        rows.insert(4, [])
    for index, row in enumerate(rows, start=3):
        for col, value in enumerate(row, start=1):
            sheet.cell(index, col, value)
    if table:
        style = TableStyleInfo(name=table.pop("style", "TableStyleMedium2"), showRowStripes=True)
        added = Table(displayName=table.pop("name"), ref=table.pop("ref", "A3:C9"), **table)
        added.tableStyleInfo = style
        sheet.add_table(added)
    book.save(path)
    return path


@pytest.mark.parametrize("blank_row", [False, True])
def test_table_is_created_then_named_and_its_filter_is_not_a_task(tmp_path: Path, blank_row: bool):
    starter = _table_book(tmp_path / "de.xlsx", blank_row=blank_row)
    solution = _table_book(tmp_path / "dap-an.xlsx", name="Bang_ke")
    result = suggest_steps_from_files(starter, solution)
    assert [s.task for s in result.steps] == [*(["structure"] if blank_row else []), "table", "table"]
    made, named = (s.step for s in result.steps[-2:])
    base = {"type": "excel_table", "range": "A3:C9", "sheet": "Ban"}
    assert made["blocks"][-1]["criteria"] == [base]
    assert named["blocks"][-1]["criteria"] == [{**base, "name": "Bang_ke"}]
    assert [b["control"] for b in made["blocks"] if b["kind"] in {"ribbon", "dialog"}] == [
        "TableInsertExcel",
        "has_headers",
        "ok",
    ]
    doc = result.doc("Bảng", "Ban")
    assert compile_authoring(doc, "bang").ok
    assert set(_statuses(doc, solution, starter, solution)) == {"passed"}
    default_name = _table_book(tmp_path / "chua-dat-ten.xlsx", name="Table1")
    assert _statuses(doc, default_name, starter, solution)[-2:] == ["passed", "failed"]
    short = _table_book(tmp_path / "thieu-dong.xlsx", name="Bang_ke", ref="A3:C8")
    assert _statuses(doc, short, starter, solution)[-2:] == ["failed", "failed"]


def test_default_table_name_is_not_asked_and_totals_style_are(tmp_path: Path):
    starter = _table_book(tmp_path / "de.xlsx")
    plain = suggest_steps_from_files(starter, _table_book(tmp_path / "a.xlsx", name="Table1"))
    assert [s.step["title"] for s in plain.steps] == ["Chuyển dữ liệu thành Table"]
    solution = _table_book(
        tmp_path / "b.xlsx", name="Table1", ref="A3:C10", totalsRowCount=1, style="TableStyleLight9"
    )
    rich = suggest_steps_from_files(starter, solution).steps[-1].step
    assert rich["blocks"][-1]["criteria"] == [
        {
            "type": "excel_table",
            "range": "A3:C9",
            "totals_row": True,
            "style": "TableStyleLight9",
            "sheet": "Ban",
        }
    ]
    assert "Light 9" in rich["blocks"][0]["text"]


def test_table_turned_back_into_a_range(tmp_path: Path):
    starter = _table_book(tmp_path / "de.xlsx", name="Bang_ke")
    solution = _table_book(tmp_path / "dap-an.xlsx")
    result = suggest_steps_from_files(starter, solution)
    checks = [c for s in result.steps for c in s.step["blocks"][-1]["criteria"]]
    assert {"type": "excel_table", "range": "A3:C9", "exists": False, "sheet": "Ban"} in checks


PIVOT_FILE = Path(__file__).resolve().parents[1] / "fixtures" / "pivot.xlsx"


def _without_pivots(path: Path) -> Path:
    book = load_workbook(PIVOT_FILE)
    sheet = book["Bao cao"]
    sheet._pivots = []
    for row in sheet.iter_rows():
        for cell in row:
            cell.value = None
    book.save(path)
    return path


def test_pivot_steps_follow_the_order_of_work_and_ignore_its_cells(tmp_path: Path):
    starter = _without_pivots(tmp_path / "de.xlsx")
    result = suggest_steps_from_files(starter, PIVOT_FILE)
    # Ô, độ rộng cột do PivotTable ghi ra không thành bước nhập dữ liệu hay chỉnh cột
    assert {str(s.task) for s in result.steps} == {"pivot"}
    first = [c for s in result.steps for c in s.step["blocks"][-1]["criteria"] if c["range"] == "B4"]
    keys = [sorted(set(c) - {"type", "range", "sheet"}) for c in first]
    assert keys == [
        ["source", "source_sheet"],
        ["filter_fields", "row_fields", "values"],
        ["values"],
        ["layout"],
        ["total_row"],
        ["style"],
        ["banded_rows"],
        ["name"],
    ]
    assert first[0]["source"] == "A1:E13" and first[0]["source_sheet"] == "Du lieu"
    doc = result.doc("PivotTable", "Bao cao")
    assert compile_authoring(doc, "pivot").ok
    assert set(_statuses(doc, PIVOT_FILE, starter, PIVOT_FILE)) == {"passed"}
    assert set(_statuses(doc, starter, starter, PIVOT_FILE)) == {"failed"}


def test_existing_pivot_only_asks_for_what_changed(tmp_path: Path):
    starter = tmp_path / "de.xlsx"
    book = load_workbook(PIVOT_FILE)
    pivot = book["Bao cao"]._pivots[0]
    pivot.pivotTableStyleInfo.name = "PivotStyleLight16"
    pivot.rowGrandTotals = True
    book.save(starter)
    result = suggest_steps_from_files(starter, PIVOT_FILE)
    checks = [c for s in result.steps for c in s.step["blocks"][-1]["criteria"]]
    base = {"type": "pivot_table", "range": "B4", "sheet": "Bao cao"}
    assert checks == [{**base, "total_row": False}, {**base, "style": "PivotStyleMedium9"}]


def test_adjacent_lines_resized_alike_are_one_change(tmp_path: Path):
    """Quét chọn cả dải rồi gõ một cỡ: một thay đổi, kể cả khi dòng giữa dải vốn đã đúng cỡ."""
    starter = _save(tmp_path / "de.xlsx", [["Tên", "Lớp", "Điểm"], *([["An", "A1", 7]] * 5)])
    book = load_workbook(starter)
    sheet = book["Du_lieu"]
    for row, height in enumerate((20, 12, 25, 40, 15), start=2):
        sheet.row_dimensions[row].height = height
    for col in "ABC":
        sheet.column_dimensions[col].width = 9
    book.save(starter)
    for row in (2, 3, 4, 5):
        sheet.row_dimensions[row].height = 25
    sheet.row_dimensions[6].height = 30
    sheet.column_dimensions["B"].width = 15
    sheet.column_dimensions["C"].width = 15
    book.save(tmp_path / "dap-an.xlsx")
    result = suggest_steps_from_files(starter, tmp_path / "dap-an.xlsx")
    ranges = [(c.range, c.before, c.after) for step in result.steps for c in step.changes]
    assert ranges == [("2:5", "nhiều cỡ", "25"), ("6:6", "15", "30"), ("B:C", "8.29", "14.29")]
    report = draft_self_check(result.doc("Bài thử", "Du_lieu"), "bai", starter, tmp_path / "dap-an.xlsx")
    assert report.compiled and {item.state for item in report.results} == {CheckState.PASSED}


@pytest.mark.parametrize("styled", [True, False])
def test_cell_inside_a_table_is_named_after_the_header(tmp_path: Path, styled: bool):
    """Chỉ sửa một ô giữa bảng: gọi theo tiêu đề cột, không lấy dữ liệu ở ô ngay trên làm tên cột."""
    from openpyxl.styles import Font

    rows: list[list[object]] = [
        ["DANH SÁCH LỚP", None],
        ["Họ tên", "Xếp loại"],
        ["An", "Khá"],
        ["Bình", "Khá"],
    ]
    starter = _save(tmp_path / "de.xlsx", rows)
    book = load_workbook(starter)
    sheet = book["Du_lieu"]
    if styled:
        for col in (1, 2):
            sheet.cell(2, col).font = Font(bold=True)
        book.save(starter)
    sheet["B4"] = "Giỏi"
    book.save(tmp_path / "dap-an.xlsx")
    result = suggest_steps_from_files(starter, tmp_path / "dap-an.xlsx")
    assert [step.step["title"] for step in result.steps] == ["Nhập dữ liệu cột Xếp loại"]
