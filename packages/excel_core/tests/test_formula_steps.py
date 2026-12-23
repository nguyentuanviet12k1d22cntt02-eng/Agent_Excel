"""Dẫn từng bước nhỏ khi gõ công thức (T7.7): tách mẫu công thức, theo chữ đang gõ trên thanh công thức."""

import pytest

from excel_core.formula_steps import (
    FormulaPart,
    current_part,
    formula_arguments,
    formula_functions,
    formula_parts,
    with_notes,
)


def texts(formula: str, target: str = "F9", separator: str = ",") -> list[str]:
    return [part.text for part in formula_parts(formula, target, separator)]


def test_sum_is_split_into_select_open_drag_close_and_enter():
    parts = formula_parts("=SUM(C9:E9)", "F9")
    assert parts == (
        FormulaPart("Chọn ô F9"),
        FormulaPart("Gõ =SUM(", "=SUM("),
        FormulaPart("Bôi đen vùng C9:E9 (kéo chuột từ C9 tới E9)", "=SUM(C9:E9", "C9:E9", "C9:E9"),
        FormulaPart("Gõ ) để đóng hàm SUM", "=SUM(C9:E9)"),
        FormulaPart("Bấm Enter để nhập công thức"),
    )


def test_separators_follow_the_machine_and_absolute_ranges_ask_for_f4():
    assert texts("=VLOOKUP(B2;$H$2:$I$10;2;0)", "C2", ";") == [
        "Chọn ô C2",
        "Gõ =VLOOKUP(",
        "Bấm vào ô B2",
        "Gõ dấu phân cách ; để sang tham số tiếp theo",
        "Bôi đen vùng H2:I10 (kéo chuột từ H2 tới I10) rồi bấm F4 để cố định thành $H$2:$I$10",
        "Gõ dấu phân cách ; để sang tham số tiếp theo",
        "Gõ 2",
        "Gõ dấu phân cách ; để sang tham số tiếp theo",
        "Gõ 0",
        "Gõ ) để đóng hàm VLOOKUP",
        "Bấm Enter để nhập công thức",
    ]


def test_nested_calls_conditions_and_text_values():
    assert texts('=IF(AND(B2>=5,C2>=5),"Đạt","Trượt")', "D2")[1:9] == [
        "Gõ =IF(",
        "Gõ AND( để mở hàm con AND",
        "Bấm vào ô B2",
        "Gõ >=5",
        "Gõ dấu phân cách , để sang tham số tiếp theo",
        "Bấm vào ô C2",
        "Gõ >=5",
        "Gõ ) để đóng hàm AND",
    ]
    assert texts('=IF(AND(B2>=5,C2>=5),"Đạt","Trượt")', "D2")[10] == 'Gõ "Đạt"'


@pytest.mark.parametrize(
    ("formula", "expected"),
    [
        ("=B12+1", ["Chọn ô F9", "Gõ dấu = rồi bấm vào ô B12", "Gõ +1", "Bấm Enter để nhập công thức"]),
        (
            "=A1+SUM('Bài 02'!C1:C5)",
            [
                "Chọn ô F9",
                "Gõ dấu = rồi bấm vào ô A1",
                "Gõ +",
                "Gõ SUM(",  # không phải hàm con: nằm ngoài mọi ngoặc
                "Bôi đen vùng trang Bài 02, C1:C5 (kéo chuột từ C1 tới C5)",
                "Gõ ) để đóng hàm SUM",
                "Bấm Enter để nhập công thức",
            ],
        ),
        ("=ROUND(A1*1,5;2)", None),  # máy dùng ";": "1,5" là số thập phân, không phải dấu phân cách
    ],
)
def test_formulas_without_a_leading_function(formula: str, expected: list[str] | None):
    if expected is None:
        assert texts(formula, separator=";")[3:5] == [
            "Gõ *1,5",
            "Gõ dấu phân cách ; để sang tham số tiếp theo",
        ]
    else:
        assert texts(formula) == expected


def test_whole_range_targets_end_with_ctrl_enter_and_bad_formulas_have_no_parts():
    parts = texts("=C4*D4", "E4:E9")
    assert parts[0] == "Bôi đen vùng E4:E9 (ô đầu E4 sẽ nhận chữ gõ)"
    assert parts[-1] == "Bấm Ctrl+Enter để nhập cho cả vùng"
    assert formula_parts("SUM(", "F9") == ()


@pytest.mark.parametrize(
    ("typed", "at_cell", "expected"),
    [
        ("=SUM(", False, 0),  # chưa đứng ở ô nhận công thức
        (None, True, 1),  # không đọc được thanh công thức: bắt đầu từ gõ =SUM(
        ("", True, 1),
        ("=su", True, 1),  # đang gõ dở tên hàm
        ("=sum(", True, 2),  # chữ thường vẫn được
        ("=SUM(C9", True, 2),  # đang kéo chuột, mới tới C9
        ("=SUM( C9:E9", True, 3),
        ("=SUM($C$9:$E$9", True, 3),  # thừa $ không chặn (thiếu $ do nhắc lỗi riêng)
        ("=SUM(C9:E9)", True, 4),  # gõ đủ: bấm Enter
        ("=AVERAGE(", True, 1),  # gõ sai hàm: đứng ở bước đó, nhắc lỗi riêng
    ],
)
def test_current_part_follows_the_typed_text(typed: str | None, at_cell: bool, expected: int):
    assert current_part(formula_parts("=SUM(C9:E9)", "F9"), typed, at_cell) == expected


def test_arguments_and_functions_of_a_formula_for_the_ai_brief():
    formula = '=IF(AND(B2>=5,C2>=5),"Đạt","Trượt")'
    assert formula_arguments(formula) == ["B2", ">=5", "C2", '"Đạt"', '"Trượt"']
    assert formula_functions(formula) == ["IF", "AND"]
    assert formula_arguments("=VLOOKUP(B2,$H$2:$I$10,2,0)") == ["B2", "$H$2:$I$10", "2", "0"]
    assert formula_functions("=B12+1") == [] and formula_arguments("SUM(") == []


def test_notes_explain_the_argument_typed_at_each_sub_step():
    parts = formula_parts("=VLOOKUP(B2;$H$2:$I$10;2;0)", "C2", ";")
    notes = {"B2": "mã hàng cần tra", "H2:I10": "bảng giá", "0": "tìm khớp chính xác", "Z9": "không có"}
    texts = [part.text for part in with_notes(parts, notes)]
    assert texts[2] == "Bấm vào ô B2 — mã hàng cần tra"
    assert texts[4].endswith("cố định thành $H$2:$I$10 — bảng giá")  # khóa viết khác ($) vẫn khớp
    assert texts[6] == "Gõ 2"  # tham số chưa giải thích giữ nguyên
    assert texts[8] == "Gõ 0 — tìm khớp chính xác"
    assert with_notes(parts, {}) == parts


def test_table_columns_are_picked_with_the_mouse_and_accepted_in_every_spelling():
    parts = formula_parts("=VLOOKUP([@[Mã hàng]];tbDanhMuc;2;0)", "C9", ";")
    assert [part.text for part in parts[2:5]] == [
        "Bấm vào ô ở cột Mã hàng, cùng dòng đang nhập (Excel ghi [@[Mã hàng]])",
        "Gõ dấu phân cách ; để sang tham số tiếp theo",
        "Gõ tbDanhMuc",
    ]
    assert formula_parts("=SUM(tbNhap[SL])", "C9")[2].text == (
        "Bôi đen dữ liệu cột SL của bảng tbNhap (Excel ghi tbNhap[SL])"
    )
    for typed in (
        "=vlookup([@[Mã hàng]]",
        "=VLOOKUP(tbTon[@[Mã hàng]]",
        "=VLOOKUP(tbTon[[#This Row];[Mã hàng]]",
    ):
        assert current_part(parts, typed, at_cell=True) == 3
    assert current_part(parts, "=VLOOKUP([@[Mã h", at_cell=True) == 2
