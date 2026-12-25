"""Kiểm thử soát lỗi lời hướng dẫn (`ai/word_check.py`), đặc biệt `MISSING_CRITERION`."""

from typing import Any

import pytest

from tutor_backend.ai.step_writer import DraftStep
from tutor_backend.ai.word_check import WordCode, size_mismatch_doubt, word_issues


def _step(
    step_id: str = "s1",
    *,
    title: str = "Tính kết quả",
    task: str = "Thực hiện yêu cầu.",
    hint1: str = "Đọc kỹ đề bài.",
    hint2: str = "Nhập công thức ở ô đầu rồi sao chép.",
    formula: str | None = None,
) -> DraftStep:
    blocks: list[dict[str, Any]] = [{"id": "b1", "kind": "task", "text": task}]
    if formula is not None:
        blocks.append({"id": "b2", "kind": "formula", "range": "F4", "formula": formula})
    return DraftStep(
        sheet="Bang1",
        task="formula",
        step={
            "id": step_id,
            "title": title,
            "blocks": blocks,
            "hints": {"1": {"text": hint1}, "2": {"text": hint2}},
        },
    )


def test_detects_address_number_answer_tool_and_duplicate_title():
    steps = [
        _step(
            "s1",
            title="Tính tổng",
            task="Tính ô F4 với hệ số 987654.",
            hint1="Mở thẻ Home rồi dùng hàm SUM.",
            hint2="Gõ =SUM(D4:E4) rồi nhấn Enter.",
            formula="=SUM(D4:E4)",
        ),
        _step("s2", title="Tính tổng", task="Tính tổng theo yêu cầu."),
    ]
    found = word_issues(steps, numbers=(100.0, 200.0))
    codes_s1 = {issue.code for issue in found["s1"]}
    assert codes_s1 == {
        WordCode.ADDRESS,
        WordCode.NUMBER,
        WordCode.ANSWER,
        WordCode.TOOL,
        WordCode.TITLE,
    }
    assert {issue.code for issue in found["s2"]} == {WordCode.TITLE}


@pytest.mark.parametrize(
    "task",
    [
        "Nếu doanh thu từ 10000000 trở lên thì ghi Cao, ngược lại ghi Thường.",
        "Nếu doanh thu từ 10.000.000 trở lên thì ghi cao, ngược lại ghi thường.",
        "Doanh thu đạt 10,000,000 trở lên ghi Cao, dưới mức đó ghi Thường.",
        "Doanh thu từ 10 triệu trở lên ghi Cao, còn lại ghi Thường.",
    ],
)
def test_missing_criterion_accepts_vietnamese_number_formats_and_case_insensitive_labels(task: str):
    step = _step("s1", task=task, formula='=IF(F4>=10000000,"Cao","Thường")')
    assert word_issues([step], numbers=(500.0,))["s1"] == ()


def test_missing_criterion_reports_missing_threshold_and_label():
    step = _step(
        "s1",
        task="Xếp loại theo doanh thu, mức thấp ghi Thường.",
        formula='=IF(F4>=10000000,"Cao","Thường")',
    )
    issues = word_issues([step], numbers=())["s1"]
    assert len(issues) == 1
    assert issues[0].code == WordCode.MISSING_CRITERION
    assert issues[0].field == "task"
    assert "còn thiếu mốc hoặc nhãn: 10000000, Cao" in issues[0].message


@pytest.mark.parametrize(
    ("formula", "task"),
    [
        ("=IF(F4>0, F4*0.05, 0)", "Tính thưởng bằng 5% doanh thu."),
        ("=IF(F4>0, F4*5%, 0)", "Tính thưởng bằng 0.05 lần doanh thu."),
        ("=IF(F4>0, F4*5%, 0)", "Tính thưởng bằng 0,05 lần doanh thu."),
        ('=SUMIF(C4:C10, ">=5", D4:D10)', "Tính tổng các dòng có số lượng từ 5 trở lên."),
        ('=COUNTIFS(B4:B10, "Nam", C4:C10, ">=8")', "Đếm nhân viên nam đạt từ 8 trở lên."),
        ('=AVERAGEIFS(D4:D10, B4:B10, "Kế toán")', "Tính lương trung bình của phòng kế toán."),
        (
            '=IF(LEFT(B4, 2)="HN", "Hà Nội", "Tỉnh khác")',
            "Mã bắt đầu bằng HN ghi Hà Nội, còn lại ghi Tỉnh khác.",
        ),
        ('=IF(A4="", "", IF(A4=1, TRUE, FALSE))', "Kiểm tra dữ liệu của dòng."),
    ],
)
def test_missing_criterion_percent_criteria_operators_and_ignored_values(formula: str, task: str):
    step = _step("s1", task=task, formula=formula)
    issues = [i for i in word_issues([step], numbers=())["s1"] if i.code == WordCode.MISSING_CRITERION]
    assert issues == []


def test_missing_criterion_catches_missing_sumif_and_ifs_constants():
    s_sumif = _step("s1", task="Tính tổng các dòng đạt yêu cầu.", formula='=SUMIF(C4:C10, ">=5", D4:D10)')
    s_ifs = _step(
        "s2", title="Xếp loại", task="Xếp loại học lực theo điểm.", formula='=IFS(D4>=8,"Giỏi",D4>=6.5,"Khá")'
    )
    found = word_issues([s_sumif, s_ifs], numbers=())
    assert "5" in found["s1"][0].message
    assert "8, Giỏi, 6.5, Khá" in found["s2"][0].message


def test_wildcards_in_criteria_are_not_required_in_the_task():
    step = _step(task="Đếm nhân viên họ An.", formula='=COUNTIF(B4:B10,"*An*")')
    assert word_issues([step], numbers=())["s1"] == ()


def _sized(sizes: tuple[str, ...], *sources: str) -> DraftStep:
    changes = [{"kind": "col_width", "range": "A:A", "before": "8.43", "after": size} for size in sizes]
    return DraftStep(sheet="Bang1", task="layout", step={"id": "s1"}, changes=changes, sources=sources)


@pytest.mark.parametrize(
    ("sizes", "source", "doubted"),
    [
        (("13.29", "24.29"), "4. Đặt độ rộng cột A là 14, cột D là 25.", True),
        (("14", "25"), "4. Đặt độ rộng cột A là 14, cột D là 25.", False),
        (("13.86",), "Câu 4: Đặt độ rộng cột A là 14.", False),  # Excel làm tròn theo điểm ảnh
        (("14", "30.5"), "Cột A rộng 14, cột D vừa nội dung.", False),
        (("20",), "Tăng độ rộng cột A5 cho vừa nội dung.", False),  # đề không ghi số
        ((), "Tô nền 3 dòng đầu.", False),
    ],
)
def test_size_in_assignment_differs_from_solution(sizes: tuple[str, ...], source: str, doubted: bool):
    doubt = size_mismatch_doubt(_sized(sizes, source))
    assert (doubt is not None) == doubted
    if doubt:
        assert "14, 25" in doubt
        assert "13,29, 24,29" in doubt


def test_thousands_separator_is_not_a_strange_number():
    """Đề và lời viết "200.000", công thức viết 200000: không phải số lạ; 300.000 thì vẫn là số lạ."""
    steps = [
        _step("s1", title="Giá bán", task="Giá bán là 200.000."),
        _step("s2", title="Giá khác", task="Giá bán là 300.000."),
    ]
    found = word_issues(steps, numbers=(200000.0,))
    assert WordCode.NUMBER not in {issue.code for issue in found["s1"]}
    assert WordCode.NUMBER in {issue.code for issue in found["s2"]}
