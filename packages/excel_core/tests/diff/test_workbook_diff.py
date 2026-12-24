from dataclasses import replace
from datetime import datetime
from pathlib import Path

from excel_core.diff import ChangeKind, diff_files, diff_workbooks
from excel_core.snapshot import (
    ALL_GROUPS,
    CELL_GROUPS,
    SHEET_GROUPS,
    AutoFilterInfo,
    BorderInfo,
    CellSnapshot,
    ChartInfo,
    FontInfo,
    PageSetupInfo,
    PropertyGroup,
    RangeRead,
    SheetSnapshot,
    TableInfo,
    WorkbookSnapshot,
    parse_number_format,
)

S = "Bài 01"


def workbook(*sheets: SheetSnapshot, names: tuple[str, ...] | None = None) -> WorkbookSnapshot:
    return WorkbookSnapshot(
        source="openpyxl",
        taken_at=datetime(2026, 11, 7),
        exercise_id=None,
        sheet_names=names or tuple(s.name for s in sheets),
        active_sheet=None,
        sheets={s.name: s for s in sheets},
    )


def sheet(cells: dict[str, CellSnapshot] | None = None, **extra) -> SheetSnapshot:
    return SheetSnapshot(
        name=S,
        cells=cells or {},
        read_ranges=(RangeRead("A1:J30", CELL_GROUPS),),
        sheet_groups=SHEET_GROUPS,
        **extra,
    )


def kinds_and_ranges(diff) -> set[tuple[ChangeKind, str | None]]:
    return {(c.kind, c.range) for c in diff}


def test_b09_fixture_diff(b09_files: tuple[Path, Path]):
    diff = diff_files(*b09_files)
    assert kinds_and_ranges(diff) == {
        (ChangeKind.VALUE, "F10:G14"),
        (ChangeKind.VALUE, "I10:I14"),
        (ChangeKind.NUMBER_FORMAT, "F10:F14"),
        (ChangeKind.NUMBER_FORMAT, "G10:H14"),
        (ChangeKind.NUMBER_FORMAT, "I10:I14"),
        (ChangeKind.ALIGNMENT, "F10:I14"),
    }
    # H10:H14 cùng công thức ở hai file: giá trị khác nhau chỉ là hệ quả, không tính là thay đổi
    assert not diff.of_kind(ChangeKind.FORMULA)


def test_b22_fixture_groups_copied_formulas(b22_files: tuple[Path, Path]):
    diff = diff_files(*b22_files)
    formulas = diff.of_kind(ChangeKind.FORMULA)
    assert [(c.range, c.after) for c in formulas] == [
        ("F9:F19", "=SUM(C9:E9) (R1C1 =SUM(RC[-3]:RC[-1]))"),
        ("C20:F20", "=SUM(C9:C19) (R1C1 =SUM(R[-11]C:R[-1]C))"),
    ]


def test_same_file_has_no_changes(b22_files: tuple[Path, Path]):
    starter, _ = b22_files
    assert len(diff_files(starter, starter)) == 0


def test_formula_overwritten_by_value():
    before = sheet({"H10": CellSnapshot(value=0.0, value_kind="number", formula="=F10*G10")})
    after = sheet({"H10": CellSnapshot(value=500.0, value_kind="number")})
    (change,) = diff_workbooks(workbook(before), workbook(after))
    assert (change.kind, change.range, change.before, change.after) == (
        ChangeKind.FORMULA,
        "H10",
        "=F10*G10",
        "số",
    )


def test_fields_not_read_on_both_sides_are_ignored():
    before = SheetSnapshot(
        name=S,
        cells={"A1": CellSnapshot(value=1.0, value_kind="number")},
        read_ranges=(RangeRead("A1", frozenset({PropertyGroup.VALUES})),),
    )
    after = sheet({"A1": CellSnapshot(value=1.0, value_kind="number", number_format=None)})
    assert len(diff_workbooks(workbook(before), workbook(after))) == 0


def test_structure_changes():
    before = sheet(row_heights={5: 15.0, 6: 15.0}, col_widths={"B": 8.43})
    after = sheet(
        merged=("B2:F2",),
        hidden_rows=frozenset({7, 8, 9}),
        hidden_cols=frozenset({"D"}),
        row_heights={5: 30.0, 6: 15.2},
        col_widths={"B": 20.0},
    )
    found = kinds_and_ranges(diff_workbooks(workbook(before), workbook(after)))
    assert found == {
        (ChangeKind.MERGED, "B2:F2"),
        (ChangeKind.ROW_HIDDEN, "7:9"),
        (ChangeKind.COL_HIDDEN, "D:D"),
        (ChangeKind.ROW_HEIGHT, "5:5"),  # dòng 6 lệch 0,2 pt: dưới ngưỡng
        (ChangeKind.COL_WIDTH, "B:B"),
    }


def test_sheet_object_changes():
    page = PageSetupInfo("portrait", "A4", (1.9, 1.9, 1.8, 1.8), (None, None), False, None, {})
    before = sheet(page_setup=page)
    after = sheet(
        page_setup=PageSetupInfo("landscape", "A4", (1.9, 1.9, 1.8, 1.8), (None, None), False, None, {}),
        autofilter=AutoFilterInfo("A1:F20", {"Đơn giá": (">=5",)}),
        charts=(ChartInfo("column", "Doanh thu", ()),),
    )
    diff = diff_workbooks(workbook(before), workbook(after))
    page_changes = diff.of_kind(ChangeKind.PAGE_SETUP)
    assert [(c.before, c.after) for c in page_changes] == [("orientation=portrait", "orientation=landscape")]
    assert diff.of_kind(ChangeKind.AUTOFILTER)[0].before == "không có"
    assert diff.of_kind(ChangeKind.CHART)
    assert not diff.cell_changes()  # thay đổi theo sheet không có địa chỉ ô


def test_sheet_added_and_removed():
    starter = workbook(sheet(), names=(S, "Nháp"))
    solution = workbook(sheet(), names=(S, "Tổng hợp"))
    found = kinds_and_ranges(diff_workbooks(starter, solution))
    assert found == {(ChangeKind.SHEET_ADDED, None), (ChangeKind.SHEET_REMOVED, None)}


def test_to_text_is_one_line_per_change(b09_files: tuple[Path, Path]):
    text = diff_files(*b09_files).to_text()
    assert len(text.splitlines()) == 6
    assert "[2. Bang_Ke_Ban_Hang] F10:I14 alignment" in text


def test_all_groups_constant_is_complete():
    assert ALL_GROUPS == CELL_GROUPS | SHEET_GROUPS


def test_number_format_excel_copies_into_new_formula_is_ignored():
    # Gõ =SUM(C9:E9) vào ô General: Excel tự lấy định dạng của C9 (T2.6, b22)
    accounting = parse_number_format(r'_(* #,##0_);_(* \(#,##0\);_(* "-"??_);_(@_)')
    source = CellSnapshot(value=25000.0, value_kind="number", number_format=accounting)
    general = parse_number_format("General")
    before = sheet({"C9": source, "F9": CellSnapshot(number_format=general)})
    after = sheet(
        {
            "C9": source,
            "F9": CellSnapshot(
                value=25000.0, value_kind="number", formula="=SUM(C9:E9)", number_format=accounting
            ),
        }
    )
    diff = diff_workbooks(workbook(before), workbook(after))
    assert [c.kind for c in diff] == [ChangeKind.FORMULA]


def test_number_format_same_as_source_formatted_by_author_is_kept():
    # Đề yêu cầu "định dạng các cột tiền": cột công thức trùng định dạng với cột nguồn cũng là việc phải làm
    money, general = parse_number_format("#,##0"), parse_number_format("General")
    price = CellSnapshot(value=5.0, value_kind="number", number_format=general)
    empty = CellSnapshot(number_format=general)

    def solved(formula: str) -> CellSnapshot:
        return CellSnapshot(value=5.0, value_kind="number", formula=formula, number_format=money)

    before = sheet({"D4": price, "E4": empty, "F4": empty})
    after = sheet({"D4": replace(price, number_format=money), "E4": solved("=D4*1"), "F4": solved("=E4-0")})
    changes = kinds_and_ranges(diff_workbooks(workbook(before), workbook(after)))
    assert (ChangeKind.NUMBER_FORMAT, "D4:F4") in changes

    # Nguồn có sẵn định dạng từ file đề: Excel tự chép qua cả hai cột công thức, không phải việc của đề
    ready = sheet({"D4": replace(price, number_format=money), "E4": empty, "F4": empty})
    changes = kinds_and_ranges(diff_workbooks(workbook(ready), workbook(after)))
    assert not any(kind == ChangeKind.NUMBER_FORMAT for kind, _ in changes)


def test_number_format_chosen_by_author_is_kept():
    percent = parse_number_format("0%")
    general = parse_number_format("General")
    source = CellSnapshot(value=5.0, value_kind="number", number_format=general)
    before = sheet({"C9": source, "F9": CellSnapshot(number_format=general)})
    after = sheet(
        {
            "C9": source,
            "F9": CellSnapshot(value=0.5, value_kind="number", formula="=C9/10", number_format=percent),
        }
    )
    kinds = {c.kind for c in diff_workbooks(workbook(before), workbook(after))}
    assert kinds == {ChangeKind.FORMULA, ChangeKind.NUMBER_FORMAT}


def test_hidden_cells_of_a_merge_only_count_their_borders():
    """THVP02 Bài 07: ô bị gộp (B17 trong B16:B17) của đáp án còn lưu phông mặc định; Excel hiện phông ô đầu
    nên đó không phải thay đổi học viên làm. Viền của ô bị gộp là khung ngoài vùng gộp: vẫn tính."""

    bold = FontInfo("Times New Roman", 12, True, False, False, "#000000")
    plain = FontInfo("Aptos Narrow", 11, False, False, False, "#000000")
    before = sheet(
        {
            "B16": CellSnapshot(font=plain, border=BorderInfo()),
            "B17": CellSnapshot(font=bold, border=BorderInfo()),
        }
    )
    after = sheet(
        {
            "B16": CellSnapshot(value="Mã", value_kind="text", font=bold, border=BorderInfo(top="thin")),
            "B17": CellSnapshot(font=plain, border=BorderInfo(bottom="thin")),
        },
        merged=("B16:B17",),
    )
    found = kinds_and_ranges(diff_workbooks(workbook(before), workbook(after)))
    assert found == {
        (ChangeKind.VALUE, "B16"),
        (ChangeKind.FONT, "B16"),
        (ChangeKind.BORDER, "B16"),
        (ChangeKind.BORDER, "B17"),
        (ChangeKind.MERGED, "B16:B17"),
    }


def test_serial_number_shown_as_date_is_a_format_change_only():
    """THVP02 Bài 10: số seri 45658 đổi sang Short Date: chỉ đổi định dạng, giá trị giữ nguyên."""
    before = sheet(
        {"E7": CellSnapshot(value=45658.0, value_kind="number", number_format=parse_number_format(None))}
    )
    after = sheet(
        {
            "E7": CellSnapshot(
                value=datetime(2025, 1, 1), value_kind="date", number_format=parse_number_format("mm-dd-yy")
            )
        }
    )
    assert kinds_and_ranges(diff_workbooks(workbook(before), workbook(after))) == {
        (ChangeKind.NUMBER_FORMAT, "E7")
    }
    other_day = sheet(
        {
            "E7": CellSnapshot(
                value=datetime(2025, 1, 2), value_kind="date", number_format=parse_number_format("mm-dd-yy")
            )
        }
    )
    assert (ChangeKind.VALUE, "E7") in kinds_and_ranges(diff_workbooks(workbook(before), workbook(other_day)))


def test_font_of_an_empty_cell_is_not_a_change():
    """THVP02 Bài 14: ô trống mang phông theo định dạng cả dòng (Excel thấy Times New Roman 12, openpyxl đọc
    phông mặc định); phông ô trống không hiện gì nên không thành thay đổi. Ô có chữ thì vẫn so phông."""
    plain = FontInfo("Aptos Narrow", 11, False, False, False, "#000000")
    times = FontInfo("Times New Roman", 12, False, False, False, "#000000")
    before = sheet({"H3": CellSnapshot(font=times), "G3": CellSnapshot(font=times)})
    after = sheet(
        {"H3": CellSnapshot(font=plain), "G3": CellSnapshot(value="Tên", value_kind="text", font=plain)}
    )
    assert kinds_and_ranges(diff_workbooks(workbook(before), workbook(after))) == {
        (ChangeKind.VALUE, "G3"),
        (ChangeKind.FONT, "G3"),
    }


def test_sheets_differing_only_in_letter_case_are_paired():
    """Bài làm đặt tab khác hoa thường với trạng thái mong đợi: vẫn so nội dung, không báo thêm/xóa trang."""
    before = sheet({"H10": CellSnapshot(value=1.0, value_kind="number")})
    after = sheet({"H10": CellSnapshot(value=2.0, value_kind="number")})
    found = kinds_and_ranges(diff_workbooks(workbook(before), workbook(after, names=(S.lower(),))))
    assert found == {(ChangeKind.VALUE, "H10")}


def test_outline_lost_when_excel_makes_a_table_is_not_a_change():
    """Excel tự bỏ viền khung ngoài khi tạo Table; viền khác ở mép bảng vẫn là thay đổi."""
    full = CellSnapshot(value=1.0, value_kind="number", border=BorderInfo("thin", "thin", "thin", "thin"))

    def cell(**sides) -> CellSnapshot:
        return replace(full, border=replace(full.border, **sides))

    before = sheet({a: full for a in ("B2", "C2", "B3", "C3")})
    corners = {
        "B2": cell(top=None, left=None),
        "C2": cell(top=None, right=None),
        "B3": cell(bottom=None, left=None),
        "C3": cell(bottom=None, right=None),
    }
    table = TableInfo("Bang", "B2:C3")
    made = diff_workbooks(workbook(before), workbook(sheet(corners, tables=(table,))))
    assert kinds_and_ranges(made) == {(ChangeKind.TABLE, "B2:C3")}
    plain = diff_workbooks(workbook(before), workbook(sheet(corners)))
    assert ChangeKind.BORDER in {c.kind for c in plain}
    inside = {**corners, "B2": cell(top=None, left=None, right=None)}
    found = kinds_and_ranges(diff_workbooks(workbook(before), workbook(sheet(inside, tables=(table,)))))
    assert (ChangeKind.BORDER, "B2") in found
