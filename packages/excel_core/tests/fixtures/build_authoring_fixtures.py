"""Dựng bộ dữ liệu thử cho trình soạn kịch bản thủ công: 8 nhóm bài của ma trận nghiệm thu.

Mỗi nhóm có file đề, file đáp án, bài làm đúng và các bài làm sai cố ý, ghi trong `authoring/<nhóm>/`.
Điều kiện kiểm chứng và lỗi mong đợi của từng bài làm nằm ở `authoring_cases.json` (test:
`tests/test_authoring_fixtures.py`). Dữ liệu do nhóm tự soạn, số liệu giả, được phép công khai.

    .venv\\Scripts\\python packages\\excel_core\\tests\\fixtures\\build_authoring_fixtures.py

File có công thức được một phiên Excel riêng mở, tính và lưu (cần Windows có Excel); `--no-excel` bỏ bước
này (file công thức khi đó không có giá trị đã tính, test nhóm "cong-thuc" sẽ trượt).
"""

import argparse
import json
import logging
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import openpyxl
from build_fixtures import recalculate_with_excel, scrub_author
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Border, Font, PatternFill, Side
from openpyxl.worksheet.properties import PageSetupProperties
from openpyxl.worksheet.worksheet import Worksheet

logger = logging.getLogger(__name__)

HERE = Path(__file__).resolve().parent
OUT = HERE / "authoring"
CASES = json.loads((HERE / "authoring_cases.json").read_text(encoding="utf-8"))
THIN = Side(style="thin")
HEADER_FILL = PatternFill("solid", fgColor="FFD9E1F2")

type Builder = Callable[[str], openpyxl.Workbook]


def _sheet(title: str) -> tuple[openpyxl.Workbook, Worksheet]:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = title
    return wb, ws


def _rows(ws: Worksheet, top: int, rows: list[tuple[object, ...]]) -> None:
    for r, values in enumerate(rows):
        for c, value in enumerate(values, start=1):
            ws.cell(top + r, c, value)


# ---------------------------------------------------------------- 1. Địa chỉ ô và nhiều trang tính

CITIES = ["Hà Nội", "Đà Nẵng", "Cần Thơ"]


def dia_chi_nhieu_trang(variant: str) -> openpyxl.Workbook:
    """Ban_hang: gộp tiêu đề B2:F2. Danh_muc: nhập tên chi nhánh vào C4:C6."""
    wb, sales = _sheet("Ban_hang")
    sales["B2"] = "BÁO CÁO BÁN HÀNG THEO CHI NHÁNH (số liệu giả)"
    _rows(sales, 4, [("Mã CN", "Doanh thu"), ("CN1", 120), ("CN2", 95), ("CN3", 143)])
    catalog = wb.create_sheet("Danh_muc")
    _rows(catalog, 3, [("Mã CN", "", "Tên chi nhánh"), ("CN1",), ("CN2",), ("CN3",)])
    if variant == "de":
        return wb
    if variant != "sai-chua-gop":
        sales.merge_cells("B2:F2")
    target = sales if variant == "sai-nhap-nham-trang" else catalog
    for row, city in enumerate(CITIES, start=4):
        target.cell(row, 3, city)
    return wb


# ---------------------------------------------------------------- 2. Nhập liệu và định dạng

STOCK = [("SP01", "Bút bi", 1250, 0.05), ("SP02", "Giấy in", 320, 0.1), ("SP03", "Bìa hồ sơ", 15000, 0.125)]


def nhap_lieu_dinh_dang(variant: str) -> openpyxl.Workbook:
    """Bảng A3:E6: nhập Ngày nhập, Số lượng, Tỉ lệ; định dạng số; tiêu đề đậm, tô nền; kẻ viền cả bảng."""
    wb, ws = _sheet("Nhap_lieu")
    ws["A1"] = "PHIẾU NHẬP KHO (số liệu giả)"
    _rows(ws, 3, [("Mã", "Tên hàng", "Ngày nhập", "Số lượng", "Tỉ lệ hao hụt")])
    for row, (code, name, _, _) in enumerate(STOCK, start=4):
        ws.cell(row, 1, code)
        ws.cell(row, 2, name)
    if variant == "de":
        return wb
    start = date(2026, 11, 2)
    for row, (_, _, qty, rate) in enumerate(STOCK, start=4):
        ws.cell(row, 3, start + timedelta(days=row - 4)).number_format = "dd/mm/yyyy"
        ws.cell(row, 4, str(qty) if variant == "sai-so-dang-chu" else qty).number_format = "#,##0"
        ws.cell(row, 5, rate).number_format = "General" if variant == "sai-dinh-dang" else "0.0%"
    for cell in ws[3]:
        cell.font = Font(bold=True)
        cell.fill = HEADER_FILL
    if variant != "sai-thieu-vien":
        for row in ws.iter_rows(min_row=3, max_row=6, max_col=5):
            for cell in row:
                cell.border = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
    return wb


# ---------------------------------------------------------------- 3. Công thức

STAFF = [
    ("NV01", "An", "TP", 9_000_000),
    ("NV02", "Bình", "NV", 7_000_000),
    ("NV03", "Châu", "PP", 8_000_000),
    ("NV04", "Dũng", "NV", 6_500_000),
    ("NV05", "Hà", "TP", 9_500_000),
    ("NV06", "Long", "NV", 7_200_000),
]
ALLOWANCE = [("TP", 3_000_000), ("PP", 2_000_000), ("NV", 1_000_000)]


def cong_thuc(variant: str) -> openpyxl.Workbook:
    """Bảng lương A3:G9: Phụ cấp (VLOOKUP bảng H4:I6), Tổng (SUM), Xếp loại (IF)."""
    wb, ws = _sheet("Bang_luong")
    ws["A1"] = "BẢNG LƯƠNG THÁNG (số liệu giả)"
    _rows(ws, 3, [("Mã NV", "Họ tên", "Chức vụ", "Lương CB", "Phụ cấp", "Tổng", "Xếp loại")])
    _rows(ws, 4, STAFF)
    ws["H3"], ws["I3"] = "Chức vụ", "Phụ cấp"
    for row, (code, amount) in enumerate(ALLOWANCE, start=4):
        ws.cell(row, 8, code)
        ws.cell(row, 9, amount)
    if variant == "de":
        return wb
    table = {"sai-thieu-tuyet-doi": "H4:I6", "sai-vung-tra": "$H$4:$I$5"}.get(variant, "$H$4:$I$6")
    allowance = dict(ALLOWANCE)
    for row, (_, _, role, base) in enumerate(STAFF, start=4):
        lookup = f"=VLOOKUP(C{row},{_shift(table, row - 4)},2,FALSE)"
        if variant == "sai-ham-tra-cuu":  # đúng giá trị nhưng không dùng VLOOKUP
            lookup = f"=INDEX($I$4:$I$6,MATCH(C{row},$H$4:$H$6,0))"
        elif variant == "sai-thieu-tham-so":  # thiếu tham số thứ 4 (tra gần đúng)
            lookup = f"=VLOOKUP(C{row},$H$4:$I$6,2)"
        elif variant == "sai-cot-tra":  # trả cột 1 (Chức vụ) thay vì cột 2 (Phụ cấp)
            lookup = f"=VLOOKUP(C{row},$H$4:$I$6,1,FALSE)"
        ws.cell(row, 5, lookup)
        if variant == "sai-go-cung":
            ws.cell(row, 6, base + allowance[role])
        elif variant == "sai-cong-tung-o":
            ws.cell(row, 6, f"=D{row}+E{row}")
        else:
            ws.cell(row, 6, f"=SUM(D{row}:E{row})")
        ws.cell(row, 7, f'=IF(F{row}>=10000000,"Cao","Thường")')
    return wb


def _shift(table: str, rows: int) -> str:
    """Vùng tương đối như khi sao chép công thức xuống `rows` dòng; vùng có $ thì giữ nguyên."""
    if "$" in table:
        return table
    first, last = table.split(":")
    return f"{first[0]}{int(first[1:]) + rows}:{last[0]}{int(last[1:]) + rows}"


# ---------------------------------------------------------------- 4. Cấu trúc trang tính


def cau_truc(variant: str) -> openpyxl.Workbook:
    """Ẩn cột D (Ghi chú nội bộ), đặt độ rộng cột B là 30."""
    wb, ws = _sheet("Cau_truc")
    _rows(ws, 1, [("STT", "Họ tên", "Lớp", "Ghi chú nội bộ", "Điểm")])
    for n in range(1, 7):
        ws.append([n, f"Học viên {n}", "K26", "không in", 5 + n % 5])
    if variant == "de":
        return wb
    ws.column_dimensions["E" if variant == "sai-an-nham-cot" else "D"].hidden = True
    ws.column_dimensions["B"].width = 20 if variant == "sai-do-rong" else 30
    return wb


# ---------------------------------------------------------------- 5. Sắp xếp và lọc

EMPLOYEES = [
    ("NV01", "An", "Kế toán", 8_500_000),
    ("NV02", "Bình", "Kinh doanh", 12_000_000),
    ("NV03", "Châu", "Kỹ thuật", 15_500_000),
    ("NV04", "Dũng", "Kinh doanh", 9_800_000),
    ("NV05", "Hà", "Kế toán", 11_200_000),
    ("NV06", "Long", "Kinh doanh", 13_700_000),
]
FILTER_DEPT = "Kinh doanh"


def sap_xep_loc(variant: str) -> openpyxl.Workbook:
    """Sắp xếp A3:D9 theo Lương giảm dần rồi lọc Phòng = Kinh doanh."""
    wb, ws = _sheet("Nhan_vien")
    ws["A1"] = "DANH SÁCH NHÂN VIÊN (số liệu giả)"
    _rows(ws, 3, [("Mã NV", "Họ tên", "Phòng", "Lương")])
    if variant == "de":
        _rows(ws, 4, EMPLOYEES)
        return wb
    ordered = sorted(EMPLOYEES, key=lambda e: e[3], reverse=True)
    if variant == "sai-sap-mot-cot":
        # Chỉ sắp cột Lương: các dòng không còn giữ nguyên
        ordered = [(*e[:3], s[3]) for e, s in zip(EMPLOYEES, ordered, strict=True)]
    if variant == "sai-xoa-dong":
        # Xóa các dòng không thuộc phòng thay vì lọc
        _rows(ws, 4, [e for e in ordered if e[2] == FILTER_DEPT])
        return wb
    _rows(ws, 4, ordered)
    ws.auto_filter.ref = "A3:D9"
    ws.auto_filter.add_filter_column(2, [FILTER_DEPT])
    for row, employee in enumerate(ordered, start=4):
        ws.row_dimensions[row].hidden = employee[2] != FILTER_DEPT
    return wb


# ---------------------------------------------------------------- 6. Trang in


def trang_in(variant: str) -> openpyxl.Workbook:
    """Giấy A4 ngang, vừa 1 trang bề ngang, vùng in A1:F20, số trang ở giữa chân trang."""
    wb, ws = _sheet("Bao_cao")
    ws["A1"] = "BÁO CÁO DOANH THU (số liệu giả)"
    _rows(ws, 3, [("Tháng", "Miền Bắc", "Miền Trung", "Miền Nam", "Tổng", "Ghi chú")])
    for month in range(1, 13):
        ws.append([month, 100 + month, 80 + month * 2, 120 + month * 3, None, ""])
    if variant == "de":
        return wb
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = "portrait" if variant == "sai-giay-doc" else "landscape"
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_area = "A1:F20"
    if variant != "sai-thieu-so-trang":
        ws.oddFooter.center.text = "Trang &P"
    return wb


# ---------------------------------------------------------------- 7. Biểu đồ

REVENUE = [("Tháng 1", 120), ("Tháng 2", 135), ("Tháng 3", 128), ("Tháng 4", 150), ("Tháng 5", 162)]


def bieu_do(variant: str) -> openpyxl.Workbook:
    """Biểu đồ cột từ A3:B8, có tiêu đề "Doanh thu"."""
    wb, ws = _sheet("Doanh_thu")
    _rows(ws, 3, [("Tháng", "Doanh thu"), *REVENUE])
    if variant == "de":
        return wb
    chart = LineChart() if variant == "sai-bieu-do-duong" else BarChart()
    if isinstance(chart, BarChart):
        chart.type = "col"
    chart.add_data(Reference(ws, min_col=2, min_row=3, max_row=8), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=4, max_row=8))
    if variant != "sai-thieu-tieu-de":
        chart.title = "Doanh thu 5 tháng đầu năm"
    ws.add_chart(chart, "D3")
    return wb


# ---------------------------------------------------------------- 8. Quan sát và tương tác


def quan_sat_tuong_tac(variant: str) -> openpyxl.Workbook:
    """Bài chỉ quan sát và trả lời câu hỏi: file không đổi. Bài làm sai sửa vào dữ liệu gốc."""
    wb, ws = _sheet("Quan_sat")
    _rows(ws, 1, [("Ô", "Nội dung"), ("B2", "Hộp Tên hiện địa chỉ ô đang chọn")])
    _rows(ws, 4, [("Sản phẩm", "Số lượng"), ("Bút", 10), ("Vở", 25), ("Thước", 7)])
    if variant == "sai-sua-du-lieu":
        ws["B6"] = 30
    if variant == "sai-xoa-o":
        ws["B5"] = None
    return wb


BUILDERS: dict[str, Builder] = {
    "dia-chi-nhieu-trang": dia_chi_nhieu_trang,
    "nhap-lieu-dinh-dang": nhap_lieu_dinh_dang,
    "cong-thuc": cong_thuc,
    "cau-truc": cau_truc,
    "sap-xep-loc": sap_xep_loc,
    "trang-in": trang_in,
    "bieu-do": bieu_do,
    "quan-sat-tuong-tac": quan_sat_tuong_tac,
}


def variants(group: dict) -> list[str]:
    """Tên các file của một nhóm: đề, đáp án và mọi bài làm trong `authoring_cases.json`."""
    return ["de", "dap-an", *group["attempts"]]


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Dựng dữ liệu thử cho trình soạn kịch bản thủ công.")
    parser.add_argument("--no-excel", action="store_true", help="không mở Excel tính lại công thức")
    parser.add_argument("--only", nargs="+", choices=sorted(BUILDERS), help="chỉ dựng các nhóm này")
    args = parser.parse_args()
    written: list[Path] = []
    needs_excel: list[Path] = []
    for group in CASES["groups"]:
        name = group["id"]
        if args.only and name not in args.only:
            continue
        folder = OUT / name
        folder.mkdir(parents=True, exist_ok=True)
        for variant in variants(group):
            path = folder / f"{variant}.xlsx"
            BUILDERS[name](variant).save(path)
            written.append(path)
            if group.get("formulas"):
                needs_excel.append(path)
    if needs_excel and not args.no_excel:
        recalculate_with_excel(needs_excel)
    for path in written:
        scrub_author(path)
    logger.info("Đã dựng %d file trong %s", len(written), OUT.relative_to(HERE))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
