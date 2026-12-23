"""defined_name: đặt, sửa, xóa tên vùng (Name Manager)."""

import dataclasses

import pytest

from excel_core.checks import CheckStatus
from excel_core.names import normalize_refers_to, restore_names

GIA = {"type": "defined_name", "name": "tbData.Gia", "sheet": "Data", "range": "B2:B9"}


@pytest.mark.parametrize(
    ("names", "code"),
    [
        ({"tbData.Gia": "Data!B2:B9"}, None),
        ({"TBDATA.GIA": "DATA!B2:B9"}, None),
        ({}, "missing_name"),
        ({"tbData.Gia2": "Data!B2:B9"}, "missing_name"),
        ({"tbData.Gia": "Data!B2:B8"}, "wrong_name_range"),
        ({"tbData.Gia": "Khac!B2:B9"}, "wrong_name_range"),
        ({"tbData.Gia": "Data!B2:$B$9"}, "wrong_name_range"),
        ({"tbData.Gia": "#REF!"}, "wrong_name_range"),
        ({"Data!tbData.Gia": "Data!B2:B9"}, "wrong_name_scope"),
    ],
)
def test_name_points_at_the_range(kit, names: dict[str, str], code: str | None):
    book = dataclasses.replace(kit.book(kit.sheet()), names=names)
    assert kit.run(GIA, book).code == code


def test_name_must_be_gone(kit):
    check = {"type": "defined_name", "name": "tbData.Gia", "exists": False}
    book = kit.book(kit.sheet())
    assert kit.run(check, dataclasses.replace(book, names={"khac": "Data!A1"})).passed
    for name in ("tbdata.gia", "Data!tbData.Gia"):
        left = dataclasses.replace(book, names={name: "Data!A1"})
        assert kit.run(check, left).code == "name_still_exists"


def test_names_not_read_is_not_a_failure(kit):
    assert kit.run(GIA, kit.book(kit.sheet())).status == CheckStatus.NOT_EVALUABLE


@pytest.mark.parametrize(
    ("raw", "text"),
    [
        ("='Bai 02'!$G$10:$J$13", "Bai 02!G10:J13"),
        ("Data!$B$2", "Data!B2"),
        ("='Ông''A'!$A$1", "Ông'A!A1"),
        ("=Data!B2:B9", "Data!B2:B9"),
        ("=0.1", "0.1"),
        ("=Data!#REF!", "Data!#REF!"),
    ],
)
def test_refers_to_is_normalized(raw: str, text: str):
    assert normalize_refers_to(raw) == text


def test_formula_gets_the_spelling_of_the_name_back():
    names = {"tbData.Gia": "Data!B2:B9"}
    assert restore_names('=SUM(TBDATA.GIA)&"TBDATA.GIA"', names) == '=SUM(tbData.Gia)&"TBDATA.GIA"'
    assert restore_names("=SUM(TBDATA.GIA2)", names) == "=SUM(TBDATA.GIA2)"
