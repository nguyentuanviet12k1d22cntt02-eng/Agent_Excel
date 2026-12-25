"""Gom công thức lặp lại của bảng chia nhóm và xếp công thức theo thứ tự làm được."""

from pathlib import Path

from openpyxl import Workbook

from excel_core.authoring import draft_self_check
from excel_core.authoring.suggest import Task, plan_suggestions_from_files, suggest_steps_from_files
from excel_core.authoring.suggest_plan import StepSuggestion, separate_work

HEADER = ["Tên", "Lương", "Thưởng", "Cộng"]


def _payroll(path: Path, *, solved: bool, extra: dict[str, str] | None = None) -> Path:
    """Bảng lương hai phòng, dòng tổng của phòng nằm TRÊN các dòng nhân viên."""
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Luong"
    for row in (
        HEADER,
        ["Phòng A"],
        ["An", 5, 1],
        ["Bình", 6, 2],
        ["Phòng B"],
        ["Chi", 7, 1],
        ["Dũng", 8, 3],
    ):
        sheet.append(row)
    if solved:
        for row in (3, 4, 6, 7):
            sheet[f"D{row}"] = f"=B{row}+C{row}"
        sheet["D2"], sheet["D5"] = "=SUM(D3:D4)", "=SUM(D6:D7)"
        for address, formula in (extra or {}).items():
            sheet[address] = formula
    book.save(path)
    return path


def _ranges(result) -> list[list[str | None]]:
    return [[change.range for change in step.changes] for step in result.steps]


def test_repeated_formula_of_each_group_is_one_step(tmp_path: Path) -> None:
    """Cùng công thức ở hai phòng: một bước; dòng tổng đứng trên vẫn làm sau vì nó cộng các dòng đó."""
    starter = _payroll(tmp_path / "de.xlsx", solved=False)
    solution = _payroll(tmp_path / "dap-an.xlsx", solved=True)
    result = suggest_steps_from_files(starter, solution)
    ranges = _ranges(result)
    assert ranges[0] == ["D3:D4", "D6:D7"]
    assert sorted(address for group in ranges[1:] for address in group) == ["D2", "D5"]
    task = result.steps[0].step["blocks"][0]["text"]
    assert task.count("nhập công thức") == 1


def test_plan_items_match_the_default_steps(tmp_path: Path) -> None:
    """AI nhận mỗi công thức lặp lại là một mã, dựng theo mã ra đúng bước mặc định."""
    plan = plan_suggestions_from_files(
        _payroll(tmp_path / "de.xlsx", solved=False), _payroll(tmp_path / "dap-an.xlsx", solved=True)
    )
    assert [c.range for c in plan.items[0].changes] == ["D3:D4", "D6:D7"]
    arranged = plan.arrange([[item.id] for item in plan.items]).suggestions
    assert _ranges(arranged) == _ranges(plan.default())


def test_outline_cannot_put_a_total_before_its_details(tmp_path: Path) -> None:
    plan = plan_suggestions_from_files(
        _payroll(tmp_path / "de.xlsx", solved=False), _payroll(tmp_path / "dap-an.xlsx", solved=True)
    )
    backwards = [[item.id] for item in reversed(plan.items)]
    assert _ranges(plan.arrange(backwards).suggestions)[0] == ["D3:D4", "D6:D7"]


def test_two_tables_repeating_an_exercise_stay_separate(tmp_path: Path) -> None:
    def build(path: Path, *, solved: bool) -> Path:
        book = Workbook()
        sheet = book.active
        assert sheet is not None
        for start in (1, 8):
            for offset, row in enumerate((HEADER[:3], ["An", 5], ["Bình", 6])):
                for col, value in enumerate(row, start=1):
                    sheet.cell(start + offset, col, value)
            if solved:
                for row in (start + 1, start + 2):
                    sheet.cell(row, 3, f"=B{row}*2")
        book.save(path)
        return path

    result = suggest_steps_from_files(
        build(tmp_path / "de.xlsx", solved=False), build(tmp_path / "dap-an.xlsx", solved=True)
    )
    assert _ranges(result) == [["C2:C3"], ["C9:C10"]]


def test_group_needing_a_result_in_between_is_split(tmp_path: Path) -> None:
    """D6 dùng D5, D5 dùng D3:D4: không gom D6 với D3 được vì phải làm D5 ở giữa."""
    starter = _payroll(tmp_path / "de.xlsx", solved=False)
    book_path = tmp_path / "dap-an.xlsx"
    chained = {"D2": "=B2+C1", "D3": "=D2*2", "D4": "=B4", "D5": "=SUM(D3:D4)", "D6": "=D5*2", "D7": "=B7"}
    _payroll(book_path, solved=True, extra=chained)
    order = [address for group in _ranges(suggest_steps_from_files(starter, book_path)) for address in group]
    assert order.index("D3") < order.index("D5") < order.index("D6")


def test_running_balance_does_not_hang(tmp_path: Path) -> None:
    """Hai cột dùng lẫn nhau theo từng dòng tạo vòng phụ thuộc: vẫn dựng đủ bước."""

    def build(path: Path, *, solved: bool) -> Path:
        book = Workbook()
        sheet = book.active
        assert sheet is not None
        sheet.append(["Ngày", "Thu", "Đầu ngày", "Cuối ngày"])
        for day in range(1, 5):
            sheet.append([day, day * 10])
        if solved:
            sheet["C2"] = 0
            for row in range(2, 6):
                sheet[f"D{row}"] = f"=C{row}+B{row}"
                if row > 2:
                    sheet[f"C{row}"] = f"=D{row - 1}"
        book.save(path)
        return path

    result = suggest_steps_from_files(
        build(tmp_path / "de.xlsx", solved=False), build(tmp_path / "dap-an.xlsx", solved=True)
    )
    assert sorted(address for group in _ranges(result) for address in group) == ["C2", "C3:C5", "D2:D5"]
    assert result.skipped == ()


def test_total_inside_a_table_is_named_after_its_group(tmp_path: Path) -> None:
    starter = _payroll(tmp_path / "de.xlsx", solved=False)
    solution = _payroll(tmp_path / "dap-an.xlsx", solved=True)
    titles = [step.step["title"] for step in suggest_steps_from_files(starter, solution).steps]
    assert any("“Phòng B”" in title for title in titles), titles


def test_draft_from_grouped_formulas_passes_self_check(tmp_path: Path) -> None:
    starter = _payroll(tmp_path / "de.xlsx", solved=False)
    solution = _payroll(tmp_path / "dap-an.xlsx", solved=True)
    report = draft_self_check(
        suggest_steps_from_files(starter, solution).doc("Bài thử", "Luong"), "bai", starter, solution
    )
    assert report.compiled and [f.message for f in report.findings if f.level == "error"] == []


def test_sheets_follow_the_workbook_order(tmp_path: Path) -> None:
    """Trang có xóa dòng vẫn đứng đúng chỗ, không bị đẩy xuống sau trang chỉ nhập công thức."""

    def build(path: Path, *, solved: bool) -> Path:
        book = Workbook()
        first = book.active
        assert first is not None
        first.title = "Bai 01"
        for row in (["Tên", "Số"], ["An", 1], *([] if solved else [[None, None]]), ["Bình", 2], ["Chi", 3]):
            first.append(row)
        second = book.create_sheet("Bai 02")
        for row in (["Số", "Gấp đôi"], [1], [2]):
            second.append(row)
        if solved:
            second["B2"], second["B3"] = "=A2*2", "=A3*2"
        book.save(path)
        return path

    result = suggest_steps_from_files(
        build(tmp_path / "de.xlsx", solved=False), build(tmp_path / "dap-an.xlsx", solved=True)
    )
    assert [step.sheet for step in result.steps] == ["Bai 01", "Bai 02"]


def test_outline_group_of_different_columns_is_split(tmp_path: Path) -> None:
    """AI xếp hai cột công thức vào một bước: mỗi cột vẫn là một bước. Dòng tổng các phòng thì gộp được."""

    def build(path: Path, *, solved: bool) -> Path:
        book = Workbook()
        sheet = book.active
        assert sheet is not None
        for row in ([*HEADER, "Đôi"], ["Phòng A"], ["An", 5, 1], ["Phòng B"], ["Chi", 7, 1], ["Dũng", 8, 3]):
            sheet.append(row)
        if solved:
            for row in (3, 5, 6):
                sheet[f"D{row}"], sheet[f"E{row}"] = f"=SUM(B{row}:C{row})", f"=SUM(B{row}:C{row})*2"
            for column in "DE":
                sheet[f"{column}2"] = f"=SUM({column}3:{column}3)"
                sheet[f"{column}4"] = f"=SUM({column}5:{column}6)"
        book.save(path)
        return path

    plan = plan_suggestions_from_files(
        build(tmp_path / "de.xlsx", solved=False), build(tmp_path / "dap-an.xlsx", solved=True)
    )
    items = {tuple(change.range for change in item.changes): item.id for item in plan.items}
    details = [items[key] for key in items if len(key) > 1]
    totals = [items[key] for key in items if len(key) == 1]
    assert len(details) == 2 and len(totals) == 2
    arranged = plan.arrange([details, totals])
    assert arranged.group_of == (0, 0, 1)


def test_only_loose_tasks_of_the_same_kind_may_share_a_step() -> None:
    def step(task: Task) -> StepSuggestion:
        return StepSuggestion("Bài 1", task, (), {})

    for task in (Task.PIVOT, Task.TABLE, Task.TYPE, Task.FILTER):
        assert separate_work(step(task), step(task))
    for task in (Task.DATA, Task.FORMAT, Task.LAYOUT, Task.PAGE):
        assert not separate_work(step(task), step(task))
    assert not separate_work(step(Task.TYPE), step(Task.DATA))
