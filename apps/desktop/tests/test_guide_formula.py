"""Dẫn nhập và sao chép công thức (GĐ5 bước 5.7): đọc guide, chỗ dẫn, mẫu theo dấu phân cách, nhắc lúc gõ."""

import json

import pytest

from excel_core.authoring import compile_authoring, find_authoring_schema_file
from tutor_desktop.agent.formula_typing import typing_problem
from tutor_desktop.agent.guide import UNSUPPORTED, local_formula, parse_guide, position
from tutor_desktop.agent.preview_session import PreviewSession

STEP = {
    "guide": [
        {"action": "select_cells", "range": "F9", "text": "Chọn ô F9."},
        {
            "action": "enter_formula",
            "range": "F9",
            "formula": "=SUM(C9:E9,1.5)",
            "text": "Gõ =SUM(C9:E9,1.5) rồi Enter.",
        },
        {"action": "fill", "from": "F9", "range": "F10:F19", "text": "Kéo nút điền tới F19."},
        {
            "action": "fill",
            "from": "F9",
            "range": "F10:F19",
            "method": "copy_paste",
            "text": "Ctrl+C, Ctrl+V.",
        },
        {"action": "enter_formula", "range": "F9", "formula": "SUM(", "text": "Mẫu hỏng."},
    ]
}


def test_parse_formula_and_fill_items_with_the_local_separator():
    items = parse_guide(STEP, separator=";")
    assert [item.action for item in items] == ["select_cells", "enter_formula", "fill", "fill", UNSUPPORTED]
    assert items[1].formula == "=SUM(C9:E9;1.5)"
    assert items[1].text == "Gõ =SUM(C9:E9;1.5) rồi Enter."
    assert (items[2].source, items[2].range, items[2].method) == ("F9", "F10:F19", "fill_handle")
    assert items[3].method == "copy_paste"
    assert parse_guide(STEP)[1].formula == "=SUM(C9:E9,1.5)"


def test_local_formula_keeps_commas_inside_strings_and_sheet_names():
    assert (
        local_formula("=IF(A1>0,\"a, b\",SUM('X, Y'!A1:A3,2))", ";")
        == "=IF(A1>0;\"a, b\";SUM('X, Y'!A1:A3;2))"
    )
    # Cột của Excel Table: máy ngăn bằng ";" thì Excel cũng ghi ";" giữa hai cột, tên cột giữ nguyên
    assert (
        local_formula("=SUM(tbA[[#All],[Giá, VND]],[@[Số '[1']]],2)", ";")
        == "=SUM(tbA[[#All];[Giá, VND]];[@[Số '[1']]];2)"
    )


def test_typing_a_table_formula_correctly_is_not_flagged():
    expected = local_formula("=VLOOKUP(tbTon[[#This Row],[Mã hàng]],tbDanhMuc,2,0)", ";")
    assert typing_problem("=VLOOKUP([@[Mã hàng]];tbDanhMuc;2;0)", expected, ";") is None
    assert typing_problem("=VLOOKUP([@[Mã hàng]];tbDanhMuc;2;1)", expected, ";") == "Tham số thứ 4 nên là 0."


@pytest.mark.parametrize(
    ("selected", "done", "expected"),
    [
        (False, set(), 0),  # chưa chọn ô: dẫn chọn ô
        (True, set(), 1),  # chọn rồi: dẫn nhập công thức
        (True, {1}, 2),  # nhập xong: dẫn sao chép
        (True, {1, 2, 3}, 3),  # xong hết: đứng ở thao tác cuối chờ Red Flag
    ],
)
def test_position_moves_by_cells_that_already_have_formulas(selected, done, expected):
    items = parse_guide({"guide": STEP["guide"][:4]})
    assert position(items, selected, lambda _: False, lambda i: i in done) == expected


@pytest.mark.parametrize(
    ("typed", "message"),
    [
        ("=VLOO", None),
        ("=VLOOKUP(C4;$H$4:$I", None),  # đang gõ dở tham số
        ("=HLOOKUP(", "Bước này dùng hàm VLOOKUP, không phải HLOOKUP."),
        ("=VLOOKUP(C5;", "Tham số thứ 1 nên là vùng C4."),
        ("=VLOOKUP(C4;H4:I6;", "Tham số thứ 2 cần cố định bằng dấu $: $H$4:$I$6."),
        ("=VLOOKUP(C4;$H$4:$I$6;3;", "Tham số thứ 3 nên là 2."),
        ("=VLOOKUP(C4;$H$4:$I$6;2)", "VLOOKUP cần 4 tham số, mới có 3."),
        ("=vlookup(c4;$h$4:$i$6;2;false)", None),
        ("123", None),
    ],
)
def test_typing_problem_only_reports_certain_mistakes(typed, message):
    assert typing_problem(typed, "=VLOOKUP(C4;$H$4:$I$6;2;FALSE)", ";") == message


def test_preview_session_shows_formulas_with_the_learners_separator():
    doc_path = find_authoring_schema_file().parent / "examples" / "b22-cong-thuc.json"
    script = compile_authoring(json.loads(doc_path.read_text(encoding="utf-8")), "b22-thu").script
    session = PreviewSession(script, {})
    session.list_separator = ";"
    (item,) = [i for i in session.guide() if i.action == "enter_formula"]
    assert item.formula == "=SUM(C9:E9)"  # một tham số: không có dấu phân cách để đổi
    session.go_to(2)
    session.hint_level = 4
    actions = session.hint(4)["actions"]
    assert any("=SUM(C9:C19)" in action for action in actions)
    assert any(i.action == "fill" for i in session.guide())


def test_nested_breakdown_hint_shows_the_inner_call_with_the_local_separator():
    # GĐ5 bước 5.8: gợi ý cấp 4 tách nhỏ IF lồng AND; hàm con cũng đổi sang dấu ";" của máy
    doc_path = find_authoring_schema_file().parent / "examples" / "ket-qua-if-and.json"
    script = compile_authoring(json.loads(doc_path.read_text(encoding="utf-8")), "if-and").script
    session = PreviewSession(script, {})
    session.list_separator = ";"
    actions = session.hint(4)["actions"]
    assert actions[1] == "Gõ hàm con AND(B2>=5;C2>=5) rồi gõ dấu ngăn cách tham số."
    (item,) = session.guide()
    assert item.formula == '=IF(AND(B2>=5;C2>=5);"Đạt";"Chưa đạt")'
