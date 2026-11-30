"""Dựng cặp đề/đáp án kiểu bài 07 cho kiểm thử đầu cuối (số liệu giả): python make_bai07.py <thư mục>.

Bai_1: gộp B2:F2 ở đáp án. Bai_2: A1:D1 gộp ở đề, bỏ gộp ở đáp án; ô Tổng cộng ở C5 (câu hỏi Hộp Tên).
"""

import sys
from pathlib import Path

import openpyxl


def build(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, solution in (("de", False), ("dap-an", True)):
        wb = openpyxl.Workbook()
        first = wb.active
        first.title = "Bai_1"
        first["B2"] = "BẢNG GIÁ (số liệu giả)"
        second = wb.create_sheet("Bai_2")
        second["A1"] = "DANH SÁCH"
        second["B5"], second["C5"] = "Tổng cộng", 42
        if solution:
            first.merge_cells("B2:F2")
        else:
            second.merge_cells("A1:D1")
        wb.save(folder / f"{name}.xlsx")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
