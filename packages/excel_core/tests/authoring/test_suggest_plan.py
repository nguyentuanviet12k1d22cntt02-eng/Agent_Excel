"""Kiểm thử kế hoạch gợi ý (`SuggestionPlan`), sắp dàn ý (`arrange`), gộp bước và `keep_order`."""

import json
import re
import zipfile
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.workbook.defined_name import DefinedName

from excel_core.authoring import CheckState, compile_authoring, draft_self_check
from excel_core.authoring.compile import MAX_GUIDE_ITEMS
from excel_core.authoring.suggest import (
    OUTLINE_SKIP,
    Task,
    merge_steps,
    plan_suggestions_from_files,
    suggest_steps_from_files,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"

REVERSE_FIXTURES = [
    ("authoring/bieu-do", "Doanh_thu"),
    ("authoring/cau-truc", "Cau_truc"),
    ("authoring/cong-thuc", "Bang_luong"),
    ("authoring/dia-chi-nhieu-trang", "Ban_hang"),
    ("authoring/nhap-lieu-dinh-dang", "Nhap_lieu"),
    ("authoring/sap-xep-loc", "Nhan_vien"),
    ("authoring/trang-in", "Bao_cao"),
    ("quy-trinh/b05", "Bài tập"),
    ("quy-trinh/b06", "Bài tập"),
    ("b09", "2. Bang_Ke_Ban_Hang"),
    ("b22", "Bài 01"),
    ("ham-long", "Ket_qua"),
]


def _cache_formulas(path: Path, values: dict[str, dict[str, float]]) -> Path:
    """Ghi giá trị đã tính vào ô công thức (openpyxl không tính công thức khi lưu)."""
    order = load_workbook(path).sheetnames
    with zipfile.ZipFile(path) as source:
        parts = {item: source.read(item) for item in source.namelist()}
    for sheet, cells in values.items():
        part = f"xl/worksheets/sheet{order.index(sheet) + 1}.xml"
        text = parts[part].decode("utf-8")
        for cell, value in cells.items():
            text = re.sub(
                rf'(<c r="{cell}"[^>]*><f>[^<]*</f>)<v ?/?>(</v>)?',
                rf"\g<1><v>{value}</v>",
                text,
            )
        parts[part] = text.encode("utf-8")
    with zipfile.ZipFile(path, "w") as target:
        for item, data in parts.items():
            target.writestr(item, data)
    return path


def _assert_clean_self_check(doc: dict, starter: Path, solution: Path) -> None:
    report = draft_self_check(doc, "bai-thu", starter, solution)
    assert report.compiled, [issue.message for issue in report.issues]
    assert [f.message for f in report.findings if f.level == "error"] == []
    for result in report.results:
        assert result.state in {CheckState.PASSED, CheckState.NEEDS_EXCEL}, (result.path, result.message)


@pytest.mark.parametrize(("rel_dir", "sheet"), REVERSE_FIXTURES, ids=[rel for rel, _ in REVERSE_FIXTURES])
def test_default_matches_suggest_steps_is_idempotent_and_items_match_changes(rel_dir: str, sheet: str):
    folder = FIXTURES / rel_dir
    starter, solution = folder / "de.xlsx", folder / "dap-an.xlsx"

    plan = plan_suggestions_from_files(starter, solution)
    first = plan.default()
    second = plan.default()
    legacy = suggest_steps_from_files(starter, solution)

    assert first == legacy
    assert first == second
    assert json.dumps(first.doc("Bài thử", sheet), ensure_ascii=False) == json.dumps(
        legacy.doc("Bài thử", sheet), ensure_ascii=False
    )

    item_changes = {change for item in plan.items for change in item.changes}
    default_changes = {change for step in first.steps for change in step.changes}
    assert item_changes == default_changes
    assert [item.id for item in plan.items] == [f"c{i}" for i in range(1, len(plan.items) + 1)]


def test_arrange_rejects_unknown_duplicate_and_empty_groups():
    folder = FIXTURES / "authoring" / "cong-thuc"
    plan = plan_suggestions_from_files(folder / "de.xlsx", folder / "dap-an.xlsx")
    ids = [item.id for item in plan.items]
    assert len(ids) == 3

    with pytest.raises(ValueError, match="c99"):
        plan.arrange([["c99"]])
    with pytest.raises(ValueError, match=ids[0]):
        plan.arrange([[ids[0], ids[0]]])
    with pytest.raises(ValueError, match=ids[1]):
        plan.arrange([[ids[0], ids[1]], [ids[1]]])
    with pytest.raises(ValueError, match="Nhóm"):
        plan.arrange([[ids[0]], []])


def test_arrange_omitted_item_goes_to_skipped_with_outline_reason():
    folder = FIXTURES / "authoring" / "cong-thuc"
    plan = plan_suggestions_from_files(folder / "de.xlsx", folder / "dap-an.xlsx")
    kept, omitted = plan.items[:2], plan.items[2]

    arranged = plan.arrange([[item.id] for item in kept])

    assert len(arranged.suggestions.steps) == 2
    assert arranged.group_of == (0, 1)
    outline_skips = [skip for skip in arranged.suggestions.skipped if skip.reason == OUTLINE_SKIP]
    assert [skip.change for skip in outline_skips] == list(omitted.changes)


def test_arrange_keeps_formulas_in_a_doable_order():
    """Dàn ý để cột Xếp loại lên đầu nhưng nó cần cột tổng, cột tổng cần phụ cấp: kéo về thứ tự làm được."""
    folder = FIXTURES / "authoring" / "cong-thuc"
    plan = plan_suggestions_from_files(folder / "de.xlsx", folder / "dap-an.xlsx")
    default_titles = [step.step["title"] for step in plan.default().steps]
    c1, c2, c3 = (item.id for item in plan.items)

    arranged = plan.arrange([[c3], [c1], [c2]])

    assert [step.step["title"] for step in arranged.suggestions.steps] == [
        default_titles[0],
        default_titles[1],
        default_titles[2],
    ]
    assert arranged.group_of == (1, 2, 0)
    doc = arranged.suggestions.doc("Công thức", "Bang_luong", keep_order=True)
    _assert_clean_self_check(doc, folder / "de.xlsx", folder / "dap-an.xlsx")


def test_arrange_merges_formula_and_format_on_same_sheet(tmp_path: Path):
    def make_book(path: Path, *, with_solution: bool) -> Path:
        book = Workbook()
        sheet = book.active
        assert sheet is not None
        sheet.title = "Ban_hang"
        sheet.append(["Số lượng", "Đơn giá", "Thành tiền"])
        for row in range(2, 6):
            sheet.cell(row, 1, row)
            sheet.cell(row, 2, 100)
            if with_solution:
                cell = sheet.cell(row, 3, f"=A{row}*B{row}")
                cell.font = Font(bold=True)
        book.save(path)
        if with_solution:
            _cache_formulas(path, {"Ban_hang": {f"C{r}": r * 100 for r in range(2, 6)}})
        return path

    starter = make_book(tmp_path / "de.xlsx", with_solution=False)
    solution = make_book(tmp_path / "dap-an.xlsx", with_solution=True)
    plan = plan_suggestions_from_files(starter, solution)
    formula_item = next(item for item in plan.items if item.task == Task.FORMULA)
    format_item = next(item for item in plan.items if item.task == Task.FORMAT)

    for order in ([formula_item.id, format_item.id], [format_item.id, formula_item.id]):
        arranged = plan.arrange([order])
        assert len(arranged.suggestions.steps) == 1
        assert arranged.group_of == (0,)
        step = arranged.suggestions.steps[0].step
        block_ids = [block["id"] for block in step["blocks"]]
        assert len(block_ids) == len(set(block_ids))
        assert step["blocks"][0]["kind"] == "task"
        assert step["blocks"][-1]["kind"] == "verify"
        types = {c["type"] for c in step["blocks"][-1]["criteria"]}
        assert {"is_formula", "value_equals", "font"} <= types
        doc = arranged.suggestions.doc("Gộp bước", "Ban_hang", keep_order=True)
        assert compile_authoring(doc, "gop-buoc").ok
        _assert_clean_self_check(doc, starter, solution)


def test_merge_steps_leaves_steps_adjacent_when_guide_limit_exceeded(tmp_path: Path):
    """Vượt giới hạn số thao tác luồng thì không gộp mà để thành các bước liền nhau."""
    starter = tmp_path / "de.xlsx"
    solution = tmp_path / "dap-an.xlsx"
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "S"
    for row in range(1, 30):
        sheet.cell(row, 1, f"v{row}")
    book.save(starter)
    for row in range(1, 30, 2):
        sheet.cell(row, 1).font = Font(name="Arial", size=14, bold=True)
    book.save(solution)

    default_steps = suggest_steps_from_files(starter, solution).steps
    assert len(default_steps) >= 2
    merged = merge_steps(default_steps)
    assert len(merged) >= 2
    for step in merged:
        doc = {
            "format": "authoring/1",
            "exercise": {"title": "T", "sheet": "S"},
            "groups": [{"id": "g1", "sheet": "S", "steps": [step.step]}],
        }
        compiled = compile_authoring(doc, "vuot-gioi-han")
        assert compiled.ok, [i.message for i in compiled.errors]
        assert len(compiled.script["steps"][0].get("guide", ())) <= MAX_GUIDE_ITEMS


def test_keep_order_opens_new_group_when_returning_to_previous_sheet(tmp_path: Path):
    starter = tmp_path / "de.xlsx"
    solution = tmp_path / "dap-an.xlsx"
    for path, filled in ((starter, False), (solution, True)):
        book = Workbook()
        s1 = book.active
        assert s1 is not None
        s1.title = "Trang_A"
        s2 = book.create_sheet("Trang_B")
        s1["A1"], s1["A5"], s2["A1"] = "Mục 1", "Mục 2", "Mục B"
        if filled:
            s1["A2"] = "Nhập A1"
            s1["A6"] = "Nhập A2"
            s2["A2"] = "Nhập B1"
        book.save(path)

    plan = plan_suggestions_from_files(starter, solution)
    a_items = [item.id for item in plan.items if item.sheet == "Trang_A"]
    b_items = [item.id for item in plan.items if item.sheet == "Trang_B"]
    assert len(a_items) == 2 and len(b_items) == 1

    arranged = plan.arrange([[a_items[0]], [b_items[0]], [a_items[1]]])
    grouped_doc = arranged.suggestions.doc("Quay lại trang", "Trang_A", keep_order=False)
    ordered_doc = arranged.suggestions.doc("Quay lại trang", "Trang_A", keep_order=True)

    assert [group["sheet"] for group in grouped_doc["groups"]] == ["Trang_A", "Trang_B"]
    assert [group["sheet"] for group in ordered_doc["groups"]] == ["Trang_A", "Trang_B", "Trang_A"]
    _assert_clean_self_check(ordered_doc, starter, solution)


def test_structure_items_placed_later_or_mixed_are_moved_first_in_quy_trinh_b06():
    folder = FIXTURES / "quy-trinh" / "b06"
    plan = plan_suggestions_from_files(folder / "de.xlsx", folder / "dap-an.xlsx")
    structs = [item.id for item in plan.items if item.task == Task.STRUCTURE]
    others = [item.id for item in plan.items if item.task != Task.STRUCTURE]
    assert len(structs) >= 2 and others

    # Đặt thao tác cấu trúc đảo ngược sau các mục khác, và trộn chung nhóm với mục khác cùng trang
    arranged = plan.arrange([[*others, structs[-1]], [structs[0]]])
    tasks = [step.task for step in arranged.suggestions.steps]
    assert tasks[: len(structs)] == [Task.STRUCTURE] * len(structs)
    struct_changes = [step.changes for step in arranged.suggestions.steps[: len(structs)]]
    expected_changes = [item.changes for item in plan.items if item.task == Task.STRUCTURE]
    assert struct_changes == expected_changes
    doc = arranged.suggestions.doc("Bài 06", "Bài tập", keep_order=True)
    _assert_clean_self_check(doc, folder / "de.xlsx", folder / "dap-an.xlsx")


def test_defined_name_is_moved_before_formula_that_uses_it(tmp_path: Path):
    def make_book(path: Path, *, with_solution: bool) -> Path:
        book = Workbook()
        summary = book.active
        assert summary is not None
        summary.title = "Tong"
        data = book.create_sheet("Data")
        summary["A1"] = "Tổng tiền"
        summary["A2"] = "Ghi chú"
        data.append(["Tiền"])
        for n in range(1, 5):
            data.append([n * 10])
        if with_solution:
            book.defined_names["tbTien"] = DefinedName("tbTien", attr_text="Data!$A$2:$A$5")
            summary["B1"] = "=SUM(tbTien)"
            summary["B2"] = "Hoàn tất"
        book.save(path)
        return _cache_formulas(path, {"Tong": {"B1": 100}}) if with_solution else path

    starter = make_book(tmp_path / "de.xlsx", with_solution=False)
    solution = make_book(tmp_path / "dap-an.xlsx", with_solution=True)
    plan = plan_suggestions_from_files(starter, solution)
    name_id = next(item.id for item in plan.items if item.task == Task.NAME)
    formula_id = next(item.id for item in plan.items if item.task == Task.FORMULA)
    data_id = next(item.id for item in plan.items if item.task == Task.DATA)

    # Dàn ý đặt ghi chú → công thức → tên vùng: chỉ dời tên vùng lên trước công thức, giữ ghi chú ở đầu
    arranged = plan.arrange([[data_id], [formula_id], [name_id]])

    assert [step.task for step in arranged.suggestions.steps] == [Task.DATA, Task.NAME, Task.FORMULA]
    assert arranged.group_of == (0, 2, 1)
    doc = arranged.suggestions.doc("Tên vùng", "Tong", keep_order=True)
    _assert_clean_self_check(doc, starter, solution)


def test_added_sheet_is_moved_before_items_on_that_sheet(tmp_path: Path):
    starter = tmp_path / "de.xlsx"
    solution = tmp_path / "dap-an.xlsx"
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Chinh"
    sheet["A1"] = "Gốc"
    book.save(starter)
    added = book.create_sheet("Moi")
    added["A1"] = "Nội dung trang mới"
    book.save(solution)

    plan = plan_suggestions_from_files(starter, solution)
    sheet_item = next(item.id for item in plan.items if item.task == Task.SHEET)
    new_sheet_item = next(item.id for item in plan.items if item.sheet == "Moi")

    arranged = plan.arrange([[new_sheet_item], [sheet_item]])

    assert [step.task for step in arranged.suggestions.steps] == [Task.SHEET, Task.DATA]
    doc = arranged.suggestions.doc("Thêm trang", "Chinh", keep_order=True)
    _assert_clean_self_check(doc, starter, solution)


@pytest.mark.parametrize(("rel_dir", "sheet"), REVERSE_FIXTURES, ids=[rel for rel, _ in REVERSE_FIXTURES])
def test_reversed_single_item_groups_pass_draft_self_check(rel_dir: str, sheet: str):
    folder = FIXTURES / rel_dir
    starter, solution = folder / "de.xlsx", folder / "dap-an.xlsx"
    plan = plan_suggestions_from_files(starter, solution)
    assert plan.items

    reversed_outline = [[item.id] for item in reversed(plan.items)]
    arranged = plan.arrange(reversed_outline)

    assert len(arranged.group_of) == len(arranged.suggestions.steps)
    doc = arranged.suggestions.doc("Đảo ngược", sheet, keep_order=True)
    _assert_clean_self_check(doc, starter, solution)


def test_default_groups_match_default_steps_and_arrange_cleanly(tmp_path: Path):
    from openpyxl.worksheet.table import Table, TableStyleInfo

    # 1) Bài nhiều bước gộp vùng (nhap-lieu-dinh-dang)
    folder = FIXTURES / "authoring" / "nhap-lieu-dinh-dang"
    plan = plan_suggestions_from_files(folder / "de.xlsx", folder / "dap-an.xlsx")
    groups = plan.default_groups()
    assert len(groups) == len(plan.default().steps)
    assert [item_id for group in groups for item_id in group] == [item.id for item in plan.items]
    arranged = plan.arrange(groups)
    assert len(arranged.suggestions.steps) == len(plan.default().steps)

    # 2) Bài có Excel Table (1 mục sinh 2 bước mặc định): mã mục không bị lặp, dựng lại thì gộp thành một bước
    starter, solution = tmp_path / "de.xlsx", tmp_path / "dap-an.xlsx"
    book = Workbook()
    ws = book.active
    assert ws is not None
    ws.title = "Ban"
    ws.append(["Mã", "Tiền"])
    for n in range(1, 5):
        ws.append([f"H{n}", n * 100])
    book.save(starter)
    tbl = Table(displayName="Bang_ke", ref="A1:B5")
    tbl.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(tbl)
    book.save(solution)

    tbl_plan = plan_suggestions_from_files(starter, solution)
    tbl_groups = tbl_plan.default_groups()
    assert len(tbl_groups) == 1
    assert len(tbl_plan.default().steps) == 2
    arranged_table = tbl_plan.arrange(tbl_groups).suggestions
    assert len(arranged_table.steps) == 1
    _assert_clean_self_check(arranged_table.doc("Bảng", "Ban", keep_order=True), starter, solution)
