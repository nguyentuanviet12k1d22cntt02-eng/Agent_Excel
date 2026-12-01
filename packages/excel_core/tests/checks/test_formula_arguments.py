"""formula_arguments (GĐ5 bước 5.3): các ca biên ngoài bộ file mẫu "Công thức"."""

import pytest

from excel_core.checks import CheckStatus, run_check
from excel_core.snapshot import CellSnapshot

LOOKUP = {
    "type": "formula_arguments",
    "range": "E4:E5",
    "function": "VLOOKUP",
    "arguments": [
        {"position": 1, "range": "C4"},
        {"position": 2, "range": "'Bảng giá'!$H$4:$I$6", "absolute": True},
        {"position": 3, "value": 2},
        {"position": 4, "value": False},
    ],
}


def formula(text: str) -> CellSnapshot:
    return CellSnapshot(value=0, value_kind="number", formula=text)


def result(kit, cells: dict[str, CellSnapshot], check=LOOKUP):
    return run_check(check, kit.ctx(kit.book(cells)))


def test_nested_lookup_on_another_sheet_copied_down_passes(kit):
    cells = {
        "E4": formula("=IFERROR(VLOOKUP(C4,'bảng giá'!$H$4:$I$6,2,0),\"\")"),
        "E5": formula("=IFERROR(VLOOKUP(C5,'bảng giá'!$H$4:$I$6,2,0),\"\")"),
    }
    assert result(kit, cells).status == CheckStatus.PASSED  # FALSE ≡ 0, tên trang không phân biệt hoa thường


@pytest.mark.parametrize(
    ("e5", "code"),
    [
        ("=VLOOKUP(C5,'Bảng giá'!H5:I7,2,FALSE)", "argument_not_absolute"),  # thiếu $, sao chép trượt
        ("=VLOOKUP(C4,'Bảng giá'!$H$4:$I$6,2,FALSE)", "argument_wrong_range"),  # tra theo C4 ở mọi dòng
        ("=VLOOKUP(C5,$H$4:$I$6,2,FALSE)", "argument_wrong_range"),  # thiếu tên trang tính
        ("=VLOOKUP(C5,'Bảng giá'!$H$4:$I$6,3,FALSE)", "argument_wrong_value"),
        ("=VLOOKUP(C5,'Bảng giá'!$H$4:$I$6)", "argument_missing"),
        ("=HLOOKUP(C5,'Bảng giá'!$H$4:$I$6,2,FALSE)", "wrong_function"),
    ],
)
def test_each_code_on_the_copied_cell(kit, e5, code):
    cells = {"E4": formula("=VLOOKUP(C4,'Bảng giá'!$H$4:$I$6,2,FALSE)"), "E5": formula(e5)}
    got = result(kit, cells)
    assert (got.status, got.code, got.cells) == (CheckStatus.FAILED, code, ("E5",))


def test_first_cell_without_dollar_is_not_absolute_even_if_it_points_right(kit):
    cells = {
        "E4": formula("=VLOOKUP(C4,'Bảng giá'!H4:I6,2,FALSE)"),
        "E5": formula("=VLOOKUP(C5,'Bảng giá'!$H$4:$I$6,2,FALSE)"),
    }
    assert result(kit, cells).code == "argument_not_absolute"


def test_typed_number_and_empty_cell(kit):
    cells = {"E4": CellSnapshot(value=3000000, value_kind="number")}
    got = result(kit, cells)
    assert got.code == "hardcoded_value" and "empty" in got.detail


def test_string_value_is_case_insensitive(kit):
    check = {
        "type": "formula_arguments",
        "range": "B2",
        "function": "COUNTIF",
        "arguments": [{"position": 1, "range": "A2:A9"}, {"position": 2, "value": "nam"}],
    }
    assert result(kit, {"B2": formula('=COUNTIF(A2:A9,"Nam")')}, check).status == CheckStatus.PASSED
    assert result(kit, {"B2": formula('=COUNTIF(A2:A9,"Nữ")')}, check).code == "argument_wrong_value"


def test_malformed_expected_range_is_not_evaluable(kit):
    check = {**LOOKUP, "arguments": [{"position": 2, "range": "H4:"}]}
    assert result(kit, {"E4": formula("=VLOOKUP(C4,H4:I6,2)")}, check).status == CheckStatus.NOT_EVALUABLE


# ---------------------------------------------------------------- hàm lồng nhau (GĐ5 bước 5.8)

NESTED = {
    "type": "formula_arguments",
    "range": "E4:E5",
    "function": "IF",
    "arguments": [
        {
            "position": 1,
            "call": {
                "function": "AND",
                "arguments": [{"position": 1, "expression": "B4>=5"}, {"position": 2, "expression": "C4>=5"}],
            },
        },
        {"position": 2, "value": "Đạt"},
        {"position": 3, "value": "Chưa đạt"},
    ],
}


def if_and(row: int, inner: str = "AND", left: str = "B", limit: str = "5") -> CellSnapshot:
    return formula(f'=IF({inner}({left}{row}>={limit},C{row}>=5),"Đạt","Chưa đạt")')


def test_nested_and_with_expressions_copied_down_passes(kit):
    cells = {"E4": if_and(4), "E5": formula('=IF(AND(B5 >= 5, C5>=5),"đạt","Chưa đạt")')}
    assert result(kit, cells, NESTED).status == CheckStatus.PASSED


@pytest.mark.parametrize(
    ("e5", "code"),
    [
        (if_and(5, inner="OR"), "wrong_function"),  # hàm con sai
        (if_and(5, left="D"), "argument_wrong_value"),  # biểu thức xét sai cột
        (if_and(5, limit="6"), "argument_wrong_value"),  # sai ngưỡng
        (if_and(4), "argument_wrong_value"),  # chép tay không dời dòng: vẫn xét dòng 4
        ('=IF(AND(B5>=5),"Đạt","Chưa đạt")', "argument_missing"),
        ('=IF(B5>=5,"Đạt","Chưa đạt")', "wrong_function"),  # thiếu hàm con
    ],
)
def test_nested_codes(kit, e5, code):
    cells = {"E4": if_and(4), "E5": e5 if isinstance(e5, CellSnapshot) else formula(e5)}
    got = result(kit, cells, NESTED)
    assert (got.status, got.code, got.cells) == (CheckStatus.FAILED, code, ("E5",))


def test_schema_accepts_nested_calls_and_expressions():
    from excel_core.script.schema import valid_step_check

    assert valid_step_check(NESTED)
    assert not valid_step_check(
        {**NESTED, "arguments": [{"position": 1, "call": {"function": "and", "arguments": []}}]}
    )
