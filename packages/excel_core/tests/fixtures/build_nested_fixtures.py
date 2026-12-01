"""Dựng bộ file mẫu hàm lồng nhau (GĐ5 bước 5.8): `ham-long/` gồm đề và đáp án "Kết quả" = IF lồng AND.

Bảng điểm giả: Lý thuyết (B), Thực hành (C); Kết quả (D) "Đạt" khi cả hai từ 5 trở lên, còn lại "Chưa đạt".
Đáp án được một phiên Excel riêng tính và lưu (cần Windows có Excel). Số liệu tự soạn, được phép công khai.

    .venv\\Scripts\\python packages\\excel_core\\tests\\fixtures\\build_nested_fixtures.py
"""

from pathlib import Path

import openpyxl
from build_fixtures import recalculate_with_excel, scrub_author

HERE = Path(__file__).resolve().parent
OUT = HERE / "ham-long"
SHEET = "Ket_qua"
SCORES = [("An", 7, 8), ("Bình", 4.5, 9), ("Chi", 6, 5), ("Dũng", 8, 3), ("Hà", 5, 5), ("Khoa", 2, 4)]


def build(solution: bool) -> openpyxl.Workbook:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = SHEET
    sheet["A1"], sheet["B1"], sheet["C1"], sheet["D1"] = "Học viên", "Lý thuyết", "Thực hành", "Kết quả"
    for row, (name, theory, practice) in enumerate(SCORES, start=2):
        sheet.cell(row, 1, name)
        sheet.cell(row, 2, theory)
        sheet.cell(row, 3, practice)
        if solution:
            sheet.cell(row, 4, f'=IF(AND(B{row}>=5,C{row}>=5),"Đạt","Chưa đạt")')
    return workbook


def main() -> None:
    OUT.mkdir(exist_ok=True)
    paths = []
    for name, solution in (("de", False), ("dap-an", True)):
        path = OUT / f"{name}.xlsx"
        build(solution).save(path)
        paths.append(path)
    recalculate_with_excel([OUT / "dap-an.xlsx"])
    for path in paths:
        scrub_author(path)


if __name__ == "__main__":
    main()
