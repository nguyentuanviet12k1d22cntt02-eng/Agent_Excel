"""Kiểm thử gom chữ đề bài (`assignment_text.py`): thứ tự, lọc cột dữ liệu, hình vẽ, cắt dài và đề rỗng."""

import zipfile
from pathlib import Path

from openpyxl import Workbook

from excel_core.authoring.assignment_text import MAX_LINE_LENGTH, MAX_LINES, AssignmentLine, assignment_lines

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
XDR = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
DRAWING_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing"


def _add_shape(path: Path, paragraphs: list[str], *, row: int, col: int, sheet_index: int = 1) -> None:
    """Chèn một hộp văn bản vào sheet thứ `sheet_index` (1-indexed) của file .xlsx."""
    body = "".join(f"<a:p><a:r><a:t>{text}</a:t></a:r></a:p>" for text in paragraphs)
    drawing = (
        f'<xdr:wsDr xmlns:xdr="{XDR}" xmlns:a="{A}">'
        f"<xdr:twoCellAnchor><xdr:from><xdr:col>{col - 1}</xdr:col><xdr:row>{row - 1}</xdr:row></xdr:from>"
        '<xdr:sp><xdr:nvSpPr><xdr:cNvPr id="2" name="Box 1"/></xdr:nvSpPr>'
        f"<xdr:txBody>{body}</xdr:txBody></xdr:sp></xdr:twoCellAnchor></xdr:wsDr>"
    )
    rels = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{DRAWING_REL}" Target="../drawings/drawing{sheet_index}.xml"/>'
        "</Relationships>"
    )
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr(f"xl/drawings/drawing{sheet_index}.xml", drawing)
        archive.writestr(f"xl/worksheets/_rels/sheet{sheet_index}.xml.rels", rels)


def test_order_merges_prompt_shapes_and_cells_by_sheet_and_position(tmp_path: Path):
    path = tmp_path / "de.xlsx"
    book = Workbook()
    first = book.active
    assert first is not None
    first.title = "Trang_1"
    first["B2"] = "Yêu cầu: nhập dữ liệu cho bảng"
    first["A6"] = "1. Định dạng phông chữ"
    first["C3"] = "=SUM(A1:A2)"  # ô công thức: phải bỏ qua
    first["D2"] = "Ngắn thôi"  # ít hơn 4 từ, không dấu hiệu: bỏ qua
    second = book.create_sheet("Trang_2")
    second["A1"] = "a) Vẽ biểu đồ"
    second["A2"] = "- Lọc"
    second["A3"] = "Câu 2: Sắp xếp bảng theo lương"
    book.save(path)
    _add_shape(path, ["Tính tổng cột Thành tiền", "Định dạng tiền tệ"], row=4, col=2, sheet_index=1)

    lines = assignment_lines(path, prompt_text="Hướng dẫn chung cho bài.\n\nLàm lần lượt từng trang.")

    assert lines == (
        AssignmentLine("d1", "Hướng dẫn chung cho bài.", "prompt", None, 0, 0),
        AssignmentLine("d2", "Làm lần lượt từng trang.", "prompt", None, 0, 0),
        AssignmentLine("d3", "Yêu cầu: nhập dữ liệu cho bảng", "cell", "Trang_1", 2, 2),
        AssignmentLine("d4", "Tính tổng cột Thành tiền", "shape", "Trang_1", 4, 2),
        AssignmentLine("d5", "Định dạng tiền tệ", "shape", "Trang_1", 4, 2),
        AssignmentLine("d6", "1. Định dạng phông chữ", "cell", "Trang_1", 6, 1),
        AssignmentLine("d7", "a) Vẽ biểu đồ", "cell", "Trang_2", 1, 1),
        AssignmentLine("d8", "- Lọc", "cell", "Trang_2", 2, 1),
        AssignmentLine("d9", "Câu 2: Sắp xếp bảng theo lương", "cell", "Trang_2", 3, 1),
    )


def test_filters_out_data_columns_while_keeping_instruction_columns(tmp_path: Path):
    path = tmp_path / "du-lieu.xlsx"
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Du_lieu"
    # Cột A: 4 ô chuỗi liền nhau là địa chỉ dài, không dấu hiệu và không từ yêu cầu → bỏ cả đoạn
    for row, address in enumerate(
        (
            "Số 12 phố Huế Hà Nội",
            "Số 34 đường Láng Hà Nội",
            "Số 56 Nguyễn Trãi Hà Nội",
            "Số 78 Giải Phóng Hà Nội",
        ),
        start=2,
    ):
        sheet.cell(row, 1, address)
    # Cột B: 4 ô chuỗi liền nhau có từ "chính" (chứa chuỗi con "in" nhưng không phải cả từ) → vẫn bỏ
    for row, item in enumerate(
        (
            "Mặt hàng chính hãng một",
            "Mặt hàng chính hãng hai",
            "Mặt hàng chính hãng ba",
            "Mặt hàng chính hãng bốn",
        ),
        start=2,
    ):
        sheet.cell(row, 2, item)
    # Cột D: 4 ô chuỗi liền nhau nhưng có từ yêu cầu ("tính", "định dạng") → giữ lại các câu hợp lệ
    instructions = (
        "Hãy tính cột Thành tiền",
        "Định dạng cột Đơn giá đẹp mắt",
        "Tô màu nền cho dòng tiêu đề",
        "Thống kê tổng số lượng hàng",
    )
    for row, text in enumerate(instructions, start=2):
        sheet.cell(row, 4, text)
    book.save(path)

    lines = assignment_lines(path)

    assert [line.text for line in lines] == list(instructions)
    assert all(line.col == 4 and line.source == "cell" for line in lines)


def test_reads_shape_texts_from_quy_trinh_b05():
    lines = assignment_lines(FIXTURES / "quy-trinh" / "b05" / "de.xlsx")
    shapes = [line for line in lines if line.source == "shape"]

    assert [line.text for line in shapes] == [
        "1. Chèn dòng trước dòng 4",
        "2. Ẩn cột C",
        "3. Xóa dòng 9 và 10",
        "4. Chỉnh chiều cao dòng 5 là 30",
    ]
    assert all(line.sheet == "Bài tập" and line.row > 0 and line.col > 0 for line in shapes)
    # Cột dữ liệu tên hàng, ghi chú trong bảng không lọt vào danh sách câu đề
    assert not any("Mặt hàng" in line.text or "Ghi chú" in line.text for line in lines)


def test_clips_long_lines_dedupes_same_sheet_and_caps_total_count(tmp_path: Path):
    path = tmp_path / "dai.xlsx"
    book = Workbook()
    first = book.active
    assert first is not None
    first.title = "S1"
    long_cell = "Yêu cầu: " + "a" * 450
    first["A1"] = long_cell
    first["A2"] = long_cell  # trùng y hệt trên cùng trang S1 → bỏ
    second = book.create_sheet("S2")
    second["A1"] = long_cell  # khác trang → giữ
    for idx in range(2, MAX_LINES + 20):
        second.cell(idx, 1, f"{idx}. Hãy tính giá trị dòng {idx}")
    book.save(path)
    long_shape = "Ghi chú hình vẽ: " + "b" * 450
    _add_shape(path, [long_shape], row=3, col=1, sheet_index=1)

    long_prompt = "Đề bài: " + "c" * 450
    lines = assignment_lines(path, prompt_text=f"{long_prompt}\n{long_prompt}")

    assert len(lines) == MAX_LINES
    assert lines[0].id == "d1" and lines[-1].id == f"d{MAX_LINES}"
    assert all(len(line.text) <= MAX_LINE_LENGTH for line in lines)
    assert lines[0].source == "prompt" and len(lines[0].text) == MAX_LINE_LENGTH
    s1_lines = [line for line in lines if line.sheet == "S1"]
    assert [(line.source, len(line.text)) for line in s1_lines] == [
        ("cell", MAX_LINE_LENGTH),
        ("shape", MAX_LINE_LENGTH),
    ]
    assert any(line.sheet == "S2" and line.text == s1_lines[0].text for line in lines)


def test_empty_workbook_returns_no_lines(tmp_path: Path):
    path = tmp_path / "trong.xlsx"
    Workbook().save(path)

    assert assignment_lines(path) == ()
    assert assignment_lines(path, prompt_text="   \n\t ") == ()
