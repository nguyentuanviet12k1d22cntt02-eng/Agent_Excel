"""Lời của bước gợi ý: thay đổi định dạng nói bằng chữ, giá trị phải nhập, gợi ý cấp 1–2.

Cấp 1 nhắc điều cần nghĩ tới, cấp 2 chỉ công cụ. Không ghi địa chỉ ô (gia sư đã khoanh) và không ghi số liệu.
Giảng viên sửa lại theo cách dạy của mình.
"""

from typing import Any

from excel_core.address import AddressError, parse_area
from excel_core.diff import Change, ChangeKind
from excel_core.snapshot import WorkbookSnapshot
from excel_core.snapshot.model import CellSnapshot

type Json = dict[str, Any]

HORIZONTAL = {"left": "căn trái", "center": "căn giữa", "right": "căn phải", "justify": "căn đều hai bên"}
VERTICAL = {"top": "căn sát trên", "center": "căn giữa theo chiều dọc", "bottom": "căn sát dưới"}
MAX_ENTRY_CELLS = 4
MAX_ENTRY_TEXT = 60


def _first_cells(
    change: Change, starter: WorkbookSnapshot, solution: WorkbookSnapshot
) -> tuple[CellSnapshot, CellSnapshot] | None:
    if change.sheet not in starter.sheets or change.sheet not in solution.sheets:
        return None
    try:
        cell = parse_area(change.range or "").top_left
    except AddressError:
        return None
    return starter.sheets[change.sheet].cell(cell), solution.sheets[change.sheet].cell(cell)


def _font(before: CellSnapshot, after: CellSnapshot) -> list[str]:
    old, new = before.font, after.font
    if new is None:
        return []
    out = []
    for name, word in (("bold", "in đậm"), ("italic", "in nghiêng"), ("underline", "gạch chân")):
        if old is None or getattr(old, name) != getattr(new, name):
            if getattr(new, name):
                out.append(word)
            elif old is not None:
                out.append(f"bỏ {word}")
    if old is None or old.name != new.name:
        out.append(f"phông {new.name}")
    if old is None or old.size != new.size:
        out.append(f"cỡ chữ {new.size:g}".replace(".", ","))
    if old is not None and old.color != new.color:
        out.append("đổi màu chữ")
    return out


def _alignment(before: CellSnapshot, after: CellSnapshot) -> list[str]:
    old, new = before.alignment, after.alignment
    if new is None:
        return []
    out = []
    if (old is None or old.horizontal != new.horizontal) and new.horizontal in HORIZONTAL:
        out.append(HORIZONTAL[new.horizontal])
    if (old is None or old.vertical != new.vertical) and new.vertical in VERTICAL:
        out.append(VERTICAL[new.vertical])
    if new.wrap_text and (old is None or not old.wrap_text):
        out.append("tự xuống dòng (Wrap Text)")
    return out


def format_words(
    changes: list[Change], starter: WorkbookSnapshot, solution: WorkbookSnapshot, fallback: dict[Any, str]
) -> list[str]:
    """ "in đậm", "cỡ chữ 14", "căn giữa"… thay cho "phông chữ", "căn lề": học viên không thấy file đáp án."""
    out: list[str] = []
    for change in changes:
        cells = _first_cells(change, starter, solution)
        words: list[str] = []
        if change.kind == ChangeKind.MERGED:
            words = ["bỏ gộp ô" if change.after == "bỏ gộp" else "gộp ô"]
        elif change.kind == ChangeKind.FILL and cells is not None:
            filled = cells[1].fill is not None and cells[1].fill.color is not None
            words = ["tô màu nền" if filled else "bỏ màu nền"]
        elif change.kind == ChangeKind.BORDER:
            words = ["kẻ đường viền"]
        elif cells is not None:
            words = _font(*cells) if change.kind == ChangeKind.FONT else _alignment(*cells)
        out += words or [fallback[change.kind]]
    return list(dict.fromkeys(out))


def entry_words(changes: list[Change], solution: WorkbookSnapshot) -> str:
    """Nội dung phải gõ khi chỉ có vài ô chữ hoặc số nguyên: `“Tổng cộng”, “Ghi chú”`; nhiều hơn thì rỗng."""
    values = []
    for change in changes:
        if change.sheet not in solution.sheets:
            return ""
        try:
            cells = list(parse_area(change.range or "").cells())
        except AddressError:
            return ""
        if len(values) + len(cells) > MAX_ENTRY_CELLS:
            return ""
        values += [solution.sheets[change.sheet].cell(address).value for address in cells]
    texts = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, str | int | float):
            return ""
        text = f"{value:g}" if isinstance(value, float) else str(value)
        if not text.strip() or len(text) > MAX_ENTRY_TEXT or "\n" in text or "e+" in text:
            return ""
        texts.append(f"“{text.strip()}”")
    return ", ".join(texts)


def hints(first: str, second: str = "") -> Json:
    """Gợi ý cấp 1 và 2 của tài liệu soạn; cấp 3–4 bộ biên dịch tự sinh."""
    return {"1": {"text": first}, **({"2": {"text": second}} if second else {})}


FIXED_HINTS: dict[str, Json] = {
    "sheet": hints(
        "Mỗi trang tính là một tab ở đáy cửa sổ Excel. Bài cần thêm trang nào, tên là gì?",
        "Bấm nút + cạnh các tab ở đáy cửa sổ, rồi bấm đúp vào tab mới để đổi tên.",
    ),
    "type": hints(
        "Excel hiển thị số, ngày, mã số theo kiểu dữ liệu của ô. Hãy đặt kiểu trước khi gõ.",
        "Dùng hộp thoại Format Cells, thẻ Number, chọn đúng loại trong danh sách Category.",
    ),
    "answer": hints(
        "Đọc lại đề bài và xem dữ liệu liên quan trên trang tính trước khi trả lời.",
        "Chọn ô được khoanh, gõ câu trả lời theo cách hiểu của bạn rồi nhấn Enter.",
    ),
    "data": hints(
        "Đọc tiêu đề cột và đề bài để biết từng ô cần nội dung gì, gõ đúng dấu và chính tả.",
        "Chọn ô được khoanh, gõ nội dung rồi nhấn Enter để xuống ô dưới, Tab để sang ô bên phải.",
    ),
    "format": hints(
        "Chọn đúng cả vùng cần trình bày trước, rồi mới đổi định dạng.",
        "Dùng các nút ở thẻ Home (nhóm Font, Alignment) hoặc hộp thoại Format Cells.",
    ),
    "layout": hints(
        "Việc này làm trên cả dòng hoặc cả cột, không phải trên từng ô.",
        "Thẻ Home, nhóm Cells, nút Format: chọn mục chiều cao dòng, độ rộng cột hoặc Hide & Unhide.",
    ),
    "filter": hints(
        "Lọc chỉ ẩn các dòng không thỏa điều kiện, không xóa dữ liệu.",
        "Thẻ Data, nút Filter; sau đó bấm mũi tên ở tiêu đề cột cần lọc và chọn giá trị.",
    ),
    "chart": hints(
        "Xác định cột nào là nhãn, cột nào là số liệu cần vẽ, rồi chọn đúng các cột đó.",
        "Thẻ Insert, nhóm Charts: chọn loại biểu đồ đề bài yêu cầu.",
    ),
    "page": hints(
        "Hình dung trang giấy khi in ra: hướng giấy, khổ giấy, phần nào của bảng được in.",
        "Thẻ Page Layout, bấm nút mở rộng ở góc nhóm Page Setup để mở hộp thoại Page Setup.",
    ),
    "name": hints(
        "Tên vùng gồm chữ, số, dấu chấm, dấu gạch dưới, không có khoảng trắng. Gõ đúng tên đề bài yêu cầu.",
        "Đặt tên mới bằng Hộp Tên bên trái thanh công thức; sửa hoặc xóa tên bằng Formulas, Name Manager.",
    ),
    "table": hints(
        "Table giúp Excel hiểu cả vùng là một bảng: tự mở rộng khi thêm dòng, có nút lọc và tên riêng.",
        "Bấm một ô trong bảng rồi nhấn Ctrl+T để tạo Table; tên, dòng tổng, kiểu bảng ở thẻ Table Design.",
    ),
    "pivot": hints(
        "PivotTable gom dữ liệu thành báo cáo: chọn trường nào làm dòng, trường nào làm số liệu cần tính?",
        "Bấm một ô trong PivotTable để hiện khung PivotTable Fields và hai thẻ PivotTable Analyze, Design.",
    ),
    "freeze": hints(
        "Khi cuộn trang, phần nào của bảng cần luôn nhìn thấy?",
        "Excel khóa các dòng phía trên và các cột bên trái ô đang chọn: thẻ View, nút Freeze Panes.",
    ),
}


def formula_hints(has_function: bool) -> Json:
    first = "Ô này phải là công thức để kết quả tự tính lại khi số liệu đổi. Cần những ô nào để tính?"
    # Bước có hàm: bộ biên dịch tự viết cấp 2 theo danh mục hàm
    return hints(first, "" if has_function else "Gõ dấu =, bấm vào các ô số liệu và nối bằng phép toán.")


def replace_hints(old: str, new: str) -> Json:
    second = (
        f"Thẻ Home, nút Find & Select → Replace (hoặc Ctrl+H): gõ “{old}” vào Find what,"
        f" “{new}” vào Replace with."
    )
    return hints(
        "Chọn đúng cả cột cần đổi trước khi thay để không ảnh hưởng tới các cột khác.",
        second[:600],
    )


def sort_hints(key: str, descending: bool) -> Json:
    order = "Largest to Smallest hoặc Z to A" if descending else "Smallest to Largest hoặc A to Z"
    return hints(
        "Các ô trên cùng một dòng phải đi cùng nhau: chọn cả bảng, không chọn riêng một cột.",
        f"Thẻ Data, nút Sort: ở Sort by chọn cột {key}, ở Order chọn {order}.",
    )


def structure_hints(action: str, is_col: bool) -> Json:
    axis, sheet_axis = ("cột", "Columns") if is_col else ("dòng", "Rows")
    if action == "insert":
        where = "bên trái cột" if is_col else "phía trên dòng"
        return hints(
            f"Excel chèn {axis} mới vào {where} đang chọn.",
            f"Thẻ Home, nhóm Cells: bấm Insert rồi chọn Insert Sheet {sheet_axis}.",
        )
    if action == "delete":
        return hints(
            f"Phải xóa cả {axis}, không chỉ xóa nội dung trong ô bằng phím Delete.",
            f"Thẻ Home, nhóm Cells: bấm Delete rồi chọn Delete Sheet {sheet_axis}.",
        )
    word = "Hide" if action == "hide" else "Unhide"
    first = (
        f"Ẩn {axis} thì dữ liệu vẫn còn, chỉ không hiện ra."
        if action == "hide"
        else f"Muốn hiện lại {axis} đang ẩn, phải chọn cả hai {axis} nằm hai bên nó."
    )
    return hints(first, f"Thẻ Home, nhóm Cells, nút Format: vào Hide & Unhide, chọn {word} {sheet_axis}.")
