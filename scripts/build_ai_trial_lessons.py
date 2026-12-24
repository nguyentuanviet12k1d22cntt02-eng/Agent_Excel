"""Dựng 5 bài thử AI soạn hướng dẫn (T5.8, kế hoạch AI soạn quy trình GĐ6): file đề và file lời giải.

Bài do nhóm tự soạn, số liệu giả, câu đề ghi ngay trong trang tính. Không dùng 5 bài này để chỉnh lời nhắc AI.
Cần Excel trên Windows: lời giải phải được Excel tính để có giá trị của công thức.

    .venv\\Scripts\\python scripts/build_ai_trial_lessons.py <thư mục ra>
"""

import sys
from collections.abc import Callable, Sequence
from datetime import date
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.worksheet import Worksheet

Rows = Sequence[Sequence[object]]
MONEY = "#,##0"


def put(ws: Worksheet, top: int, left: int, rows: Rows) -> None:
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            if value is not None:
                ws.cell(top + r, left + c, value)


def fill_down(ws: Worksheet, column: str, first: int, last: int, formula: str) -> None:
    """Điền công thức xuống cột; `{r}` trong mẫu là số dòng."""
    for r in range(first, last + 1):
        ws[f"{column}{r}"] = formula.replace("{r}", str(r))


def number_format(ws: Worksheet, cells: str, code: str) -> None:
    for row in ws[cells]:
        for cell in row:
            cell.number_format = code


# ---------------------------------------------------------------- 1. Hóa đơn văn phòng phẩm


def invoice_starter() -> Workbook:
    book = Workbook()
    ws = book.active
    ws.title = "Hoa don"
    ws["A1"] = "HÓA ĐƠN VĂN PHÒNG PHẨM"
    head = ["STT", "Mặt hàng", "Số lượng", "Đơn giá", "Thành tiền", "Giảm giá", "Thanh toán"]
    goods = [
        ("Giấy A4", 40, 65000),
        ("Bút bi", 120, 4000),
        ("Sổ tay", 25, 32000),
        ("Kẹp giấy", 60, 9000),
        ("Bìa hồ sơ", 200, 7500),
        ("Mực in", 6, 310000),
    ]
    put(ws, 3, 1, [head, *[[i, *item] for i, item in enumerate(goods, 1)]])
    ws["B10"] = "Tổng cộng"
    put(
        ws,
        12,
        1,
        [
            ["Yêu cầu:"],
            ["1. Tính cột Thành tiền bằng Số lượng nhân Đơn giá."],
            ["2. Tính cột Giảm giá: Thành tiền từ 1.000.000 trở lên thì giảm 5% Thành tiền, còn lại ghi 0."],
            ["3. Tính cột Thanh toán bằng Thành tiền trừ Giảm giá."],
            ["4. Tính dòng Tổng cộng cho ba cột Thành tiền, Giảm giá và Thanh toán."],
            ["5. Định dạng các cột tiền có dấu phân cách hàng nghìn, không có số lẻ."],
        ],
    )
    return book


def solve_invoice(book: Workbook) -> None:
    ws = book["Hoa don"]
    fill_down(ws, "E", 4, 9, "=C{r}*D{r}")
    fill_down(ws, "F", 4, 9, "=IF(E{r}>=1000000,E{r}*5%,0)")
    fill_down(ws, "G", 4, 9, "=E{r}-F{r}")
    for column in "EFG":
        ws[f"{column}10"] = f"=SUM({column}4:{column}9)"
    number_format(ws, "D4:G10", MONEY)


# ---------------------------------------------------------------- 2. Bảng điểm


def grades_starter() -> Workbook:
    book = Workbook()
    ws = book.active
    ws.title = "Bang diem"
    ws["A1"] = "BẢNG ĐIỂM LỚP TIN HỌC VĂN PHÒNG"
    head = ["STT", "Học viên", "Word", "Excel", "PowerPoint", "Điểm TB", "Hạng", "Xếp loại"]
    scores = [
        ("Học viên 01", 8, 9, 8.5),
        ("Học viên 02", 6.5, 5, 7),
        ("Học viên 03", 4, 5.5, 4.5),
        ("Học viên 04", 9, 8.5, 9.5),
        ("Học viên 05", 7, 6, 6.5),
        ("Học viên 06", 5, 4, 6.5),
        ("Học viên 07", 7.5, 8, 9),
        ("Học viên 08", 3.5, 6, 5),
    ]
    put(ws, 3, 1, [head, *[[i, *item] for i, item in enumerate(scores, 1)]])
    put(ws, 3, 10, [["Xếp loại", "Số học viên"], ["Giỏi"], ["Khá"], ["Trung bình"], ["Yếu"]])
    put(
        ws,
        14,
        1,
        [
            ["Câu 1: Tính Điểm TB của ba môn, làm tròn 1 chữ số thập phân."],
            ["Câu 2: Xếp hạng học viên theo Điểm TB, điểm cao nhất hạng 1."],
            ["Câu 3: Xếp loại: Điểm TB từ 8 là Giỏi, từ 6,5 là Khá, từ 5 là Trung bình, còn lại Yếu."],
            ["Câu 4: Đếm số học viên của từng loại vào bảng thống kê bên phải."],
        ],
    )
    return book


def solve_grades(book: Workbook) -> None:
    ws = book["Bang diem"]
    fill_down(ws, "F", 4, 11, "=ROUND(AVERAGE(C{r}:E{r}),1)")
    fill_down(ws, "G", 4, 11, "=RANK(F{r},$F$4:$F$11,0)")
    fill_down(ws, "H", 4, 11, '=IF(F{r}>=8,"Giỏi",IF(F{r}>=6.5,"Khá",IF(F{r}>=5,"Trung bình","Yếu")))')
    fill_down(ws, "K", 4, 7, "=COUNTIF($H$4:$H$11,J{r})")


# ---------------------------------------------------------------- 3. Giao hàng, hai trang tính


def delivery_starter() -> Workbook:
    book = Workbook()
    ws = book.active
    ws.title = "Don hang"
    ws["A1"] = "THEO DÕI ĐƠN GIAO HÀNG"
    head = ["Mã đơn", "Ngày giao", "Mã khu vực", "Tên khu vực", "Cân nặng (kg)", "Phí giao", "Tháng"]
    orders = [
        ("DH01", date(2026, 3, 5), "KV1", 12),
        ("DH02", date(2026, 3, 18), "KV3", 4),
        ("DH03", date(2026, 4, 2), "KV2", 9),
        ("DH04", date(2026, 4, 21), "KV1", 20),
        ("DH05", date(2026, 5, 11), "KV3", 7),
        ("DH06", date(2026, 5, 30), "KV2", 15),
    ]
    put(ws, 3, 1, [head, *[[a, b, c, None, d] for a, b, c, d in orders]])
    for row in ws["B4:B9"]:
        row[0].number_format = "dd/mm/yyyy"
    put(
        ws,
        12,
        1,
        [
            ["1) Dựa vào trang Bang gia, điền Tên khu vực theo Mã khu vực."],
            ["2) Tính Phí giao bằng Cân nặng nhân Đơn giá mỗi kg của khu vực trong trang Bang gia."],
            ["3) Lấy ra Tháng của Ngày giao."],
            ["4) Ở trang Tong hop, tính tổng Phí giao và số đơn của từng khu vực."],
        ],
    )
    prices = book.create_sheet("Bang gia")
    put(
        prices,
        1,
        1,
        [
            ["Mã khu vực", "Tên khu vực", "Đơn giá mỗi kg"],
            ["KV1", "Nội thành", 5000],
            ["KV2", "Ngoại thành", 8000],
            ["KV3", "Liên tỉnh", 15000],
        ],
    )
    summary = book.create_sheet("Tong hop")
    put(summary, 1, 1, [["Mã khu vực", "Tổng phí giao", "Số đơn"], ["KV1"], ["KV2"], ["KV3"]])
    return book


def solve_delivery(book: Workbook) -> None:
    ws = book["Don hang"]
    fill_down(ws, "D", 4, 9, "=VLOOKUP(C{r},'Bang gia'!$A$2:$C$4,2,0)")
    fill_down(ws, "F", 4, 9, "=E{r}*VLOOKUP(C{r},'Bang gia'!$A$2:$C$4,3,0)")
    fill_down(ws, "G", 4, 9, "=MONTH(B{r})")
    summary = book["Tong hop"]
    fill_down(summary, "B", 2, 4, "=SUMIF('Don hang'!$C$4:$C$9,A{r},'Don hang'!$F$4:$F$9)")
    fill_down(summary, "C", 2, 4, "=COUNTIF('Don hang'!$C$4:$C$9,A{r})")


# ---------------------------------------------------------------- 4. Trình bày và trang in


def layout_starter() -> Workbook:
    book = Workbook()
    ws = book.active
    ws.title = "Lich truc"
    ws["A1"] = "LỊCH TRỰC PHÒNG MÁY THÁNG 6"
    head = ["Ngày", "Ca sáng", "Ca chiều", "Ghi chú"]
    rows = [[date(2026, 6, d), f"Nhóm {1 + d % 3}", f"Nhóm {1 + (d + 1) % 3}"] for d in range(1, 11)]
    put(ws, 3, 1, [head, *rows])
    for row in ws["A4:A13"]:
        row[0].number_format = "dd/mm/yyyy"
    put(
        ws,
        3,
        7,
        [
            ["Yêu cầu trình bày"],
            ["1. Gộp ô A1:D1, canh giữa tiêu đề, in đậm, cỡ chữ 16."],
            ["2. Dòng tiêu đề bảng: in đậm, canh giữa, tô nền màu vàng."],
            ["3. Kẻ khung mảnh cho toàn bảng A3:D13."],
            ["4. Đặt độ rộng cột A là 14, cột D là 25."],
            ["5. Cố định các dòng từ đầu trang tới hết dòng tiêu đề bảng."],
            ["6. Đặt trang in khổ A4, hướng ngang."],
        ],
    )
    return book


def solve_layout(book: Workbook) -> None:
    ws = book["Lich truc"]
    ws.merge_cells("A1:D1")
    ws["A1"].font = Font(name="Calibri", size=16, bold=True)
    ws["A1"].alignment = Alignment(horizontal="center")
    thin = Side(style="thin")
    for row in ws["A3:D13"]:
        for cell in row:
            cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for cell in ws["A3:D3"][0]:
        cell.font = Font(name="Calibri", size=11, bold=True)
        cell.alignment = Alignment(horizontal="center")
        cell.fill = PatternFill("solid", fgColor="FFFF00")
    # Độ rộng lưu trong file lớn hơn số Excel hiện 5 điểm ảnh (phông Calibri 11: 5/7 ký tự)
    ws.column_dimensions["A"].width = 14 + 5 / 7
    ws.column_dimensions["D"].width = 25 + 5 / 7
    ws.freeze_panes = "A4"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = 9


# ---------------------------------------------------------------- 5. Tách chuỗi, tính lương ca


def shifts_starter() -> Workbook:
    book = Workbook()
    ws = book.active
    ws.title = "Cham cong"
    ws["A1"] = "BẢNG CHẤM CÔNG LÀM THEO CA"
    head = ["Mã nhân viên", "Giờ vào", "Giờ ra", "Bộ phận", "Loại hợp đồng", "Số giờ", "Tiền công"]
    people = [
        ("BH-CT-01", 8, 17),
        ("KT-TV-02", 7, 12),
        ("BH-TV-03", 13, 21),
        ("KT-CT-04", 8, 16),
        ("BH-CT-05", 9, 18),
        ("KT-TV-06", 14, 20),
    ]
    put(ws, 3, 1, [head, *people])
    put(ws, 3, 10, [["Loại hợp đồng", "CT", "TV"], ["Tiền mỗi giờ", 45000, 30000]])
    put(
        ws,
        12,
        1,
        [
            ["a. Bộ phận là 2 ký tự đầu của Mã nhân viên."],
            ["b. Loại hợp đồng là 2 ký tự thứ 4 và 5 của Mã nhân viên."],
            ["c. Số giờ bằng Giờ ra trừ Giờ vào."],
            ["d. Tiền công bằng Số giờ nhân Tiền mỗi giờ, dò theo Loại hợp đồng ở bảng bên phải."],
            ["e. Sắp xếp bảng theo Tiền công giảm dần."],
        ],
    )
    return book


def solve_shifts(book: Workbook) -> None:
    ws = book["Cham cong"]
    people = [[ws.cell(r, c).value for c in range(1, 4)] for r in range(4, 10)]
    rate = {"CT": 45000, "TV": 30000}
    people.sort(key=lambda row: -(row[2] - row[1]) * rate[row[0][3:5]])
    put(ws, 4, 1, people)
    fill_down(ws, "D", 4, 9, "=LEFT(A{r},2)")
    fill_down(ws, "E", 4, 9, "=MID(A{r},4,2)")
    fill_down(ws, "F", 4, 9, "=C{r}-B{r}")
    fill_down(ws, "G", 4, 9, "=F{r}*HLOOKUP(E{r},$K$3:$L$4,2,0)")


LESSONS: dict[str, tuple[str, Callable[[], Workbook], Callable[[Workbook], None]]] = {
    "hoa-don": ("Hóa đơn văn phòng phẩm", invoice_starter, solve_invoice),
    "bang-diem": ("Bảng điểm và xếp loại", grades_starter, solve_grades),
    "giao-hang": ("Phí giao hàng theo khu vực", delivery_starter, solve_delivery),
    "lich-truc": ("Trình bày lịch trực", layout_starter, solve_layout),
    "cham-cong": ("Chấm công theo ca", shifts_starter, solve_shifts),
}


def recalculate(paths: Sequence[Path]) -> None:
    """Mở và lưu bằng Excel để công thức có giá trị."""
    import win32com.client

    excel = win32com.client.DispatchEx("Excel.Application")
    excel.DisplayAlerts = False
    try:
        for path in paths:
            book = excel.Workbooks.Open(str(path.resolve()))
            excel.CalculateFull()
            book.Save()
            book.Close(False)
    finally:
        excel.Quit()


def main() -> int:
    out = Path(sys.argv[1])
    paths = []
    for code, (_title, starter, solve) in LESSONS.items():
        folder = out / code
        folder.mkdir(parents=True, exist_ok=True)
        starter().save(folder / "de.xlsx")
        book = load_workbook(folder / "de.xlsx")
        solve(book)
        book.save(folder / "dap-an.xlsx")
        paths += [folder / "de.xlsx", folder / "dap-an.xlsx"]
    recalculate(paths)
    print(f"Đã dựng {len(LESSONS)} bài vào {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
