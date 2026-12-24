"""Tìm dòng tiêu đề của cột chứa một vùng ô nằm giữa bảng (để gọi tên cột trong lời hướng dẫn)."""

from excel_core.address import CellRange, cell_address
from excel_core.snapshot import SheetSnapshot


def header_row(sheet: SheetSnapshot, area: CellRange, below: int | None = None) -> int:
    """Dòng tiêu đề của cột đầu vùng `area`; `below` là dòng bắt đầu tìm lên (mặc định dòng ngay trên vùng).

    Học viên có khi chỉ sửa một ô giữa bảng: ô ngay trên là dữ liệu của người khác, không phải tên cột. Đi lên
    qua các ô có chữ, lấy dòng đầu tiên in đậm khác ô dữ liệu, không có thì dòng tô nền khác, không có nữa thì
    dòng trên cùng của bảng. Dòng chỉ có một ô chữ (tên bảng, lời dặn) không tính. Không thấy dòng nào hợp thì
    trả dòng ngay trên vùng.
    """
    col = area.min_col
    nearest = below if below is not None else area.min_row - 1
    data = _look(sheet, col, area.min_row)
    rows: list[int] = []
    row = nearest
    while row >= 1 and _filled(sheet, col, row):
        if _filled(sheet, col + 1, row) or (col > 1 and _filled(sheet, col - 1, row)):
            rows.append(row)
        row -= 1
    bold = next((r for r in rows if _look(sheet, col, r)[0] and not data[0]), None)
    if bold is not None:
        return bold
    tinted = next((r for r in rows if _look(sheet, col, r)[1] != data[1]), None)
    if tinted is not None:
        return tinted
    return rows[-1] if rows else nearest


def _filled(sheet: SheetSnapshot, col: int, row: int) -> bool:
    return not sheet.cell(cell_address(col, row)).is_empty


def _look(sheet: SheetSnapshot, col: int, row: int) -> tuple[bool, str | None]:
    cell = sheet.cell(cell_address(col, row))
    return (cell.font is not None and cell.font.bold, cell.fill.color if cell.fill is not None else None)
