"""Kiểm thử nhận diện và dựng bước Tìm và thay thế (`suggest_replace.py`, `suggest.py`, `suggest_plan.py`)."""

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

from excel_core.authoring import CheckState, draft_self_check
from excel_core.authoring.suggest import Task, plan_suggestions_from_files, suggest_steps_from_files
from excel_core.ribbon_catalog import COMMANDS

SHEET = "Danh_sach"
WRONG_VALUE_FEEDBACK = (
    "Có ô chưa được thay, hoặc thay nhầm ô khác: hoàn tác (Ctrl+Z) rồi làm lại"
    " bằng Find Next và Replace từng ô."
)


def _write_table(
    path: Path,
    *,
    prompt: str | None,
    headers: list[str],
    rows: list[list[object]],
    bold_cells: tuple[str, ...] = (),
) -> Path:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = SHEET
    if prompt is not None:
        sheet["A1"] = prompt
    for col, text in enumerate(headers, start=1):
        cell = sheet.cell(3, col, text)
        cell.font = Font(bold=True)
    for offset, row in enumerate(rows, start=4):
        for col, value in enumerate(row, start=1):
            sheet.cell(offset, col, value)
    for address in bold_cells:
        sheet[address].font = Font(bold=True)
    book.save(path)
    return path


def _assert_clean_self_check(doc: dict, starter: Path, solution: Path) -> None:
    report = draft_self_check(doc, "bai-thay-the", starter, solution)
    assert report.compiled, [issue.message for issue in report.issues]
    assert [finding.message for finding in report.findings if finding.level == "error"] == []
    for result in report.results:
        assert result.state == CheckState.PASSED, (result.path, result.message)
    assert report.diff_coverage == 1.0


def test_ribbon_controls_exist_in_catalog():
    assert "SelectMenuExcel" in COMMANDS
    assert "ReplaceDialog" in COMMANDS


def test_whole_cell_scattered_replacement_becomes_one_step_and_passes_self_check(tmp_path: Path):
    prompt = "Câu 1: Thay chữ Nam thành Khác ở cột Giới tính."
    headers = ["Mã", "Họ tên", "Giới tính"]
    base_rows: list[list[object]] = [
        ["NV1", "An", "Nam"],
        ["NV2", "Bình", "Nữ"],
        ["NV3", "Chi", "Nam"],
        ["NV4", "Dũng", "Nam"],
        ["NV5", "Hà", "Nữ"],
        ["NV6", "Hải", "Nữ"],
        ["NV7", "Lan", "Nữ"],
        ["NV8", "Minh", "Nam"],
        ["NV9", "Nga", "Nữ"],
    ]
    solved_rows = [[code, name, "Khác" if sex == "Nam" else sex] for code, name, sex in base_rows]
    starter = _write_table(tmp_path / "de.xlsx", prompt=prompt, headers=headers, rows=base_rows)
    solution = _write_table(tmp_path / "dap-an.xlsx", prompt=prompt, headers=headers, rows=solved_rows)

    result = suggest_steps_from_files(starter, solution)

    assert len(result.steps) == 1
    assert result.skipped == ()
    suggestion = result.steps[0]
    assert suggestion.task == Task.DATA
    step = suggestion.step
    assert step["title"] == "Thay “Nam” thành “Khác” ở cột Giới tính"
    blocks = step["blocks"]
    assert [block["kind"] for block in blocks] == ["task", "range", "ribbon", "ribbon", "verify"]
    assert blocks[1]["range"] == "C4:C12"
    assert (blocks[2]["tab"], blocks[2]["control"]) == ("TabHome", "SelectMenuExcel")
    assert blocks[2]["instruction"] == "Thẻ Home, nhóm Editing: bấm Find & Select."
    assert (blocks[3]["tab"], blocks[3]["control"]) == ("TabHome", "ReplaceDialog")
    assert "Find what gõ Nam, Replace with gõ Khác." in blocks[3]["instruction"]
    assert blocks[3]["instruction"].endswith("Không đánh dấu Match case. Bấm Replace All.")
    assert blocks[4]["criteria"] == [
        {
            "type": "value_equals",
            "sheet": SHEET,
            "range": "C4:C12",
            "expected": {"from": "solution"},
        }
    ]
    assert step["feedback"] == [{"code": "wrong_value", "message": WRONG_VALUE_FEEDBACK}]
    _assert_clean_self_check(result.doc("Tìm và thay thế", SHEET), starter, solution)


def test_partial_replacement_in_single_cell_is_recognised(tmp_path: Path):
    prompt = "Thay tên đệm Nam thành Hùng."
    headers = ["Mã", "Họ tên"]
    base_rows: list[list[object]] = [
        ["NV1", "Lê Văn An"],
        ["NV2", "Trần Nam Anh"],
        ["NV3", "Phạm Thị Hoa"],
    ]
    solved_rows: list[list[object]] = [
        ["NV1", "Lê Văn An"],
        ["NV2", "Trần Hùng Anh"],
        ["NV3", "Phạm Thị Hoa"],
    ]
    starter = _write_table(tmp_path / "de.xlsx", prompt=prompt, headers=headers, rows=base_rows)
    solution = _write_table(tmp_path / "dap-an.xlsx", prompt=prompt, headers=headers, rows=solved_rows)

    plan = plan_suggestions_from_files(starter, solution)

    assert len(plan.items) == 1
    rep = plan.items[0].replacement
    assert rep is not None
    assert (rep.old, rep.new, rep.area, rep.match_case) == ("Nam", "Hùng", "B4:B6", False)
    result = plan.default()
    assert [s.step["title"] for s in result.steps] == ["Thay “Nam” thành “Hùng” ở cột Họ tên"]
    _assert_clean_self_check(result.doc("Đổi tên đệm", SHEET), starter, solution)


def test_single_whole_cell_change_is_not_a_replacement(tmp_path: Path):
    prompt = "Sửa giới tính thành Khác."
    headers = ["Mã", "Giới tính"]
    starter = _write_table(
        tmp_path / "de.xlsx",
        prompt=prompt,
        headers=headers,
        rows=[["NV1", "Nam"], ["NV2", "Nữ"]],
    )
    solution = _write_table(
        tmp_path / "dap-an.xlsx",
        prompt=prompt,
        headers=headers,
        rows=[["NV1", "Khác"], ["NV2", "Nữ"]],
    )

    plan = plan_suggestions_from_files(starter, solution)

    assert all(item.replacement is None for item in plan.items)
    assert plan.default().steps[0].step["title"].startswith("Nhập dữ liệu")


def test_unchanged_cell_with_old_value_still_recognised(tmp_path: Path):
    prompt = "Thay hai ô Nam đầu tiên thành Khác."
    headers = ["Mã", "Giới tính"]
    base_rows: list[list[object]] = [["NV1", "Nam"], ["NV2", "Nữ"], ["NV3", "Nam"], ["NV4", "Nam"]]
    solved_rows: list[list[object]] = [["NV1", "Khác"], ["NV2", "Nữ"], ["NV3", "Khác"], ["NV4", "Nam"]]
    starter = _write_table(tmp_path / "de.xlsx", prompt=prompt, headers=headers, rows=base_rows)
    solution = _write_table(tmp_path / "dap-an.xlsx", prompt=prompt, headers=headers, rows=solved_rows)

    plan = plan_suggestions_from_files(starter, solution)

    assert len(plan.items) == 1
    rep = plan.items[0].replacement
    assert rep is not None
    assert (rep.old, rep.new, rep.area, rep.everywhere) == ("Nam", "Khác", "B4:B7", False)
    instruction = plan.default().steps[0].step["blocks"][3]["instruction"]
    assert "Find Next" in instruction and "Replace All" not in instruction
    _assert_clean_self_check(plan.default().doc("Thay một phần cột", SHEET), starter, solution)


def test_mixed_case_old_sets_match_case_false_and_uses_most_common_spelling(tmp_path: Path):
    prompt = "Thay toàn bộ nam (không phân biệt hoa thường) thành Khác."
    headers = ["Mã", "Giới tính"]
    base_rows: list[list[object]] = [
        ["NV1", "nam"],
        ["NV2", "Nam"],
        ["NV3", "Nữ"],
        ["NV4", "Nam"],
        ["NV5", "NAM"],
    ]
    solved_rows: list[list[object]] = [
        ["NV1", "Khác"],
        ["NV2", "Khác"],
        ["NV3", "Nữ"],
        ["NV4", "Khác"],
        ["NV5", "Khác"],
    ]
    starter = _write_table(tmp_path / "de.xlsx", prompt=prompt, headers=headers, rows=base_rows)
    solution = _write_table(tmp_path / "dap-an.xlsx", prompt=prompt, headers=headers, rows=solved_rows)

    plan = plan_suggestions_from_files(starter, solution)
    rep = plan.items[0].replacement
    assert rep is not None
    assert (rep.old, rep.new, rep.match_case) == ("Nam", "Khác", False)
    step = plan.default().steps[0].step
    assert "Không đánh dấu Match case." in step["blocks"][3]["instruction"]
    _assert_clean_self_check(plan.default().doc("Không phân biệt hoa thường", SHEET), starter, solution)


def test_new_missing_from_starter_is_not_recognised_as_replacement(tmp_path: Path):
    headers = ["Mã", "Giới tính"]
    base_rows: list[list[object]] = [["NV1", "Nam"], ["NV2", "Nữ"], ["NV3", "Nam"]]
    solved_rows: list[list[object]] = [["NV1", "Khác"], ["NV2", "Nữ"], ["NV3", "Khác"]]
    starter = _write_table(tmp_path / "de.xlsx", prompt=None, headers=headers, rows=base_rows)
    solution = _write_table(tmp_path / "dap-an.xlsx", prompt=None, headers=headers, rows=solved_rows)

    plan = plan_suggestions_from_files(starter, solution)

    assert all(item.replacement is None for item in plan.items)
    assert all(step.step["title"].startswith("Nhập dữ liệu") for step in plan.default().steps)


def test_different_replacement_words_in_same_column_are_not_recognised(tmp_path: Path):
    prompt = "Sửa thành Khác và Ẩn."
    headers = ["Mã", "Giới tính"]
    base_rows: list[list[object]] = [["NV1", "Nam"], ["NV2", "Nữ"], ["NV3", "Nam"]]
    solved_rows: list[list[object]] = [["NV1", "Khác"], ["NV2", "Nữ"], ["NV3", "Ẩn"]]
    starter = _write_table(tmp_path / "de.xlsx", prompt=prompt, headers=headers, rows=base_rows)
    solution = _write_table(tmp_path / "dap-an.xlsx", prompt=prompt, headers=headers, rows=solved_rows)

    plan = plan_suggestions_from_files(starter, solution)

    assert all(item.replacement is None for item in plan.items)
    assert all(step.step["title"].startswith("Nhập dữ liệu") for step in plan.default().steps)


def test_two_columns_with_replacements_produce_two_steps(tmp_path: Path):
    prompt = "Thay Nam thành Khác ở Giới tính; thay Kế toán thành Tài chính ở Phòng ban."
    headers = ["Mã", "Giới tính", "Tuổi", "Phòng ban"]
    base_rows: list[list[object]] = [
        ["NV1", "Nam", 25, "Kế toán"],
        ["NV2", "Nữ", 28, "Nhân sự"],
        ["NV3", "Nam", 30, "Kế toán"],
        ["NV4", "Nữ", 26, "Kinh doanh"],
    ]
    solved_rows: list[list[object]] = [
        ["NV1", "Khác", 25, "Tài chính"],
        ["NV2", "Nữ", 28, "Nhân sự"],
        ["NV3", "Khác", 30, "Tài chính"],
        ["NV4", "Nữ", 26, "Kinh doanh"],
    ]
    starter = _write_table(tmp_path / "de.xlsx", prompt=prompt, headers=headers, rows=base_rows)
    solution = _write_table(tmp_path / "dap-an.xlsx", prompt=prompt, headers=headers, rows=solved_rows)

    plan = plan_suggestions_from_files(starter, solution)

    assert len(plan.items) == 2
    assert [item.replacement.area for item in plan.items if item.replacement] == ["B4:B7", "D4:D7"]
    result = plan.default()
    assert [step.step["title"] for step in result.steps] == [
        "Thay “Nam” thành “Khác” ở cột Giới tính",
        "Thay “Kế toán” thành “Tài chính” ở cột Phòng ban",
    ]
    assert result.skipped == ()
    _assert_clean_self_check(result.doc("Hai cột thay thế", SHEET), starter, solution)


def test_format_change_on_replaced_cell_stays_separate(tmp_path: Path):
    prompt = "Thay Nam thành Khác và in đậm dòng đầu."
    headers = ["Mã", "Giới tính"]
    base_rows: list[list[object]] = [["NV1", "Nam"], ["NV2", "Nữ"], ["NV3", "Nam"]]
    solved_rows: list[list[object]] = [["NV1", "Khác"], ["NV2", "Nữ"], ["NV3", "Khác"]]
    starter = _write_table(tmp_path / "de.xlsx", prompt=prompt, headers=headers, rows=base_rows)
    solution = _write_table(
        tmp_path / "dap-an.xlsx",
        prompt=prompt,
        headers=headers,
        rows=solved_rows,
        bold_cells=("B4",),
    )

    plan = plan_suggestions_from_files(starter, solution)
    result = plan.default()

    assert [step.task for step in result.steps] == [Task.DATA, Task.FORMAT]
    assert result.skipped == ()
    all_changes = [change for step in result.steps for change in step.changes]
    assert len(all_changes) == len(set(all_changes))
    _assert_clean_self_check(result.doc("Thay thế kèm định dạng", SHEET), starter, solution)


def test_arrange_with_replacement_item_matches_default(tmp_path: Path):
    prompt = "Thay Nam thành Khác trong cột Giới tính."
    headers = ["Mã", "Họ tên", "Giới tính"]
    base_rows: list[list[object]] = [
        ["NV1", "An", "Nam"],
        ["NV2", "Bình", "Nữ"],
        ["NV3", "Chi", "Nam"],
        ["NV4", "Dũng", "Nữ"],
        ["NV5", "Hà", "Nam"],
    ]
    solved_rows = [[code, name, "Khác" if sex == "Nam" else sex] for code, name, sex in base_rows]
    starter = _write_table(tmp_path / "de.xlsx", prompt=prompt, headers=headers, rows=base_rows)
    solution = _write_table(tmp_path / "dap-an.xlsx", prompt=prompt, headers=headers, rows=solved_rows)

    plan = plan_suggestions_from_files(starter, solution)
    assert len(plan.items) == 1
    rep_item = plan.items[0]
    assert rep_item.replacement is not None
    assert plan.default_groups() == ((rep_item.id,),)

    default_result = plan.default()
    arranged = plan.arrange([[rep_item.id]])

    assert arranged.suggestions == default_result
    assert arranged.group_of == (0,)


def test_match_case_only_when_it_avoids_a_wrong_cell(tmp_path: Path):
    """“nam bộ” phải giữ nguyên: không bật Match case thì Replace All thay nhầm nó."""
    prompt = "Thay chữ Nam thành Khác, giữ nguyên chữ nam viết thường."
    headers = ["Mã", "Ghi chú"]
    base_rows: list[list[object]] = [["1", "Nam"], ["2", "nam bộ"], ["3", "Nam"]]
    solved_rows: list[list[object]] = [["1", "Khác"], ["2", "nam bộ"], ["3", "Khác"]]
    starter = _write_table(tmp_path / "de.xlsx", prompt=prompt, headers=headers, rows=base_rows)
    solution = _write_table(tmp_path / "dap-an.xlsx", prompt=prompt, headers=headers, rows=solved_rows)
    rep = plan_suggestions_from_files(starter, solution).items[0].replacement
    assert rep is not None and (rep.match_case, rep.everywhere) == (True, True)


def test_new_value_seen_only_as_data_is_not_a_replacement(tmp_path: Path):
    """“Khá” có sẵn ở dòng khác của cột: học viên tự xếp loại, tên bước “Thay … thành Khá” là lộ đáp án."""
    headers = ["Mã", "Xếp loại"]
    base_rows: list[list[object]] = [["1", "Chưa xếp"], ["2", "Khá"], ["3", "Chưa xếp"]]
    solved_rows: list[list[object]] = [["1", "Khá"], ["2", "Khá"], ["3", "Khá"]]
    prompt = "Xếp loại các học viên còn lại."
    starter = _write_table(tmp_path / "de.xlsx", prompt=prompt, headers=headers, rows=base_rows)
    solution = _write_table(tmp_path / "dap-an.xlsx", prompt=prompt, headers=headers, rows=solved_rows)
    items = plan_suggestions_from_files(starter, solution).items
    assert items and all(item.replacement is None for item in items)
