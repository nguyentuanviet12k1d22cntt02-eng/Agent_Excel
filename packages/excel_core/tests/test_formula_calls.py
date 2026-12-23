"""Tách lời gọi hàm và tham số (GĐ5 bước 5.2).

Ca "thật" lấy từ đáp án file mẫu công khai (`tests/fixtures`) và kịch bản viết tay b22; các ca còn lại theo
đúng dạng hàm trong phạm vi môn học (bài gốc ở `samples/_local` không đưa lên git). Mỗi ca so "dàn bài":
`TÊN(loại tham số, ...)`, hàm lồng viết lồng, `…` ở cuối là lời gọi chưa đóng ngoặc (đang gõ dở).
"""

from pathlib import Path

import openpyxl
import pytest

from excel_core.formula import FunctionCall, all_calls, function_calls

FIXTURES = Path(__file__).parent / "fixtures"


def outline(calls: tuple[FunctionCall, ...]) -> str:
    def one(call: FunctionCall) -> str:
        parts = [
            one(argument.calls[0]) if argument.kind == "call" else argument.kind
            for argument in call.arguments
        ]
        return f"{call.name}({', '.join(parts)}){'' if call.complete else '…'}"

    return " ".join(one(call) for call in calls)


REAL = [
    # đáp án file mẫu (tests/fixtures/authoring/cong-thuc, b22, quy-trinh/b10)
    ("=VLOOKUP(C4,$H$4:$I$6,2,FALSE)", "VLOOKUP(reference, reference, number, boolean)"),
    ("=VLOOKUP(C4,H4:I6,2,FALSE)", "VLOOKUP(reference, reference, number, boolean)"),
    ("=SUM(D4:E4)", "SUM(reference)"),
    ('=IF(F4>=10000000,"Cao","Thường")', "IF(expression, string, string)"),
    ("=SUM(C9:E9)", "SUM(reference)"),
    ("=SUM(C9:C19)", "SUM(reference)"),
    ("=SUM(F9:F19)", "SUM(reference)"),
    ("=SUM(H5:H10)", "SUM(reference)"),
    # kịch bản viết tay b22 (docs/kich-ban-tay/b22-ham-tinh-tong.md)
    ("=SUM($C$9:$E$9)", "SUM(reference)"),
    ("=SUM(C12,C16,C20)", "SUM(reference, reference, reference)"),
    ("=SUM(C9+D9+E9)", "SUM(expression)"),
    ("=SUM(C9,D9,E9)", "SUM(reference, reference, reference)"),
    ("=SUM(C20:E20)", "SUM(reference)"),
    ("=SUM(C9:D9)", "SUM(reference)"),
]

CURRICULUM = [
    ("=AVERAGE(C2:E2)", "AVERAGE(reference)"),
    ("=ROUND(AVERAGE(C2:E2),1)", "ROUND(AVERAGE(reference), number)"),
    ("=MAX(C2:C20)-MIN(C2:C20)", "MAX(reference) MIN(reference)"),
    ('=COUNTIF(D2:D30,"Nam")', "COUNTIF(reference, string)"),
    ('=COUNTIF(D2:D30,">=5")', "COUNTIF(reference, string)"),
    ('=SUMIF(B2:B30,"Hà Nội, cơ sở 1",E2:E30)', "SUMIF(reference, string, reference)"),
    ('=IF(AND(B2>=5,C2>=5),"Đạt","Chưa đạt")', "IF(AND(expression, expression), string, string)"),
    ('=IF(OR(B2<5,C2<5),"Thi lại","")', "IF(OR(expression, expression), string, string)"),
    (
        '=IF(B2>=8,"Giỏi",IF(B2>=6.5,"Khá",IF(B2>=5,"Trung bình","Yếu")))',
        "IF(expression, string, IF(expression, string, IF(expression, string, string)))",
    ),
    ("=VLOOKUP(B2,'Bảng giá'!$A$2:$C$10,3,0)", "VLOOKUP(reference, reference, number, number)"),
    ("=HLOOKUP(B2,Bang_tra!$B$1:$F$2,2,FALSE)", "HLOOKUP(reference, reference, number, boolean)"),
    ("=INDEX($C$2:$C$10,MATCH(F2,$A$2:$A$10,0))", "INDEX(reference, MATCH(reference, reference, number))"),
    ("=RANK(E2,$E$2:$E$30)", "RANK(reference, reference)"),
    ("=LEFT(A2,3)&MID(A2,5,2)", "LEFT(reference, number) MID(reference, number, number)"),
    ("=UPPER(TRIM(B2))", "UPPER(TRIM(reference))"),
    ("=DATE(YEAR(C2),MONTH(C2)+1,1)", "DATE(YEAR(reference), expression, number)"),
    ("=TODAY()-C2", "TODAY()"),
    (
        '=IFERROR(VLOOKUP(A2,$H$2:$I$9,2,FALSE),"Không có")',
        "IFERROR(VLOOKUP(reference, reference, number, boolean), string)",
    ),
    ("=_xlfn.XLOOKUP(A2,$H$2:$H$9,$I$2:$I$9)", "XLOOKUP(reference, reference, reference)"),
    ("=SUM(B:B)", "SUM(reference)"),
    ("=SUM(2:2)", "SUM(reference)"),
    ('=COUNTIF(A2:A10,"*,*")+COUNTA(B2:B10)', "COUNTIF(reference, string) COUNTA(reference)"),
    ('=IF(A2="","",A2*10%)', "IF(expression, string, expression)"),
    ("=SUM({1,2,3})", "SUM(expression)"),
    ("=IF(B2>0,#N/A,0)", "IF(expression, error, number)"),
]


@pytest.mark.parametrize(("formula", "expected"), REAL + CURRICULUM, ids=[f for f, _ in REAL + CURRICULUM])
def test_outline_of_real_and_curriculum_formulas(formula: str, expected: str):
    assert outline(function_calls(formula)) == expected


def test_there_are_at_least_thirty_cases_including_every_real_one():
    assert len(REAL) + len(CURRICULUM) >= 30
    found = set()
    for path in FIXTURES.rglob("dap-an.xlsx"):
        for sheet in openpyxl.load_workbook(path).worksheets:
            for row in sheet.iter_rows():
                found |= {
                    c.value
                    for c in row
                    if isinstance(c.value, str) and c.value.startswith("=") and "(" in c.value
                }
    real = {formula for formula, _ in REAL}
    # mọi dạng công thức có hàm trong đáp án công khai đều được tách đúng (các ô sao chép cùng dạng)
    for formula in found:
        assert outline(function_calls(formula)), formula
    assert {"=VLOOKUP(C4,$H$4:$I$6,2,FALSE)", "=SUM(C9:E9)", "=SUM(H5:H10)"} <= real & found


def test_arguments_keep_text_references_and_nested_calls():
    (call,) = function_calls("=VLOOKUP(B2,'Bảng giá'!$A$2:$C$10,3,0)")
    assert [a.text for a in call.arguments] == ["B2", "'Bảng giá'!$A$2:$C$10", "3", "0"]
    assert call.arguments[1].references == ("'Bảng giá'!$A$2:$C$10",)
    (outer,) = function_calls('=IF(AND(B2>=5,C2<>""),"Đạt, tốt",B2&"")')
    assert outer.arguments[0].calls[0].name == "AND"
    assert outer.arguments[0].references == ("B2", "C2")
    assert outer.arguments[1].references == ()  # "Đạt, tốt" là chuỗi, không tách theo dấu phẩy
    assert [c.name for c in all_calls("=ROUND(AVERAGE(C2:E2),1)+SUM(F2)")] == ["ROUND", "AVERAGE", "SUM"]


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("=SUM(", "SUM()…"),
        ("=SUM(A1:A3;B", "SUM(reference, expression)…"),
        ("=VLOOKUP(A2;$H$2:$I$9;2;FALSE)", "VLOOKUP(reference, reference, number, boolean)"),
        ("=ROUND(AVERAGE(C2:E2);1,5)", "ROUND(AVERAGE(reference), number)"),
        ('=IF(B2>=5;"Đạt";IF(', "IF(expression, string, IF()…)…"),
    ],
)
def test_formula_being_typed_with_the_local_separator(typed: str, expected: str):
    # Thanh công thức trên máy dùng dấu thập phân "," cho chuỗi với dấu phân cách ";" (spike S1)
    assert outline(function_calls(typed, separator=";")) == expected


def test_comma_inside_numbers_when_typing_with_semicolons():
    (call,) = function_calls("=ROUND(B2;1,5)", separator=";")
    assert [(a.text, a.kind) for a in call.arguments] == [("B2", "reference"), ("1,5", "number")]


def test_commas_between_table_columns_do_not_split_arguments():
    (call,) = function_calls("=VLOOKUP(tbX[[#This Row],[Mã A1]],tbDanhMuc[],2,0)")
    assert [a.text for a in call.arguments] == ["tbX[[#This Row],[Mã A1]]", "tbDanhMuc[]", "2", "0"]
    assert call.arguments[0].references == ()  # "A1" là chữ trong tên cột
    (typing,) = function_calls("=VLOOKUP([@[Mã nguyên", separator=";")
    assert [a.text for a in typing.arguments] == ["[@[Mã nguyên"] and not typing.complete
