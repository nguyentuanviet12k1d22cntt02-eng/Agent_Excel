"""Tên vùng (Name Manager): chuẩn hóa địa chỉ trỏ tới để hai bộ đọc cho cùng kết quả.

Tên dùng được cả workbook giữ nguyên ("tbData.Gia"); tên chỉ dùng trong một trang tính ghi "Trang!tên".
"""

import re
from collections.abc import Iterable

from excel_core.address import AddressError, CellRange, parse_range, split_sheet_reference

# Tên Excel tự tạo: vùng in, dòng lặp khi in, vùng lọc. Không phải tên học viên đặt
_BUILT_IN = re.compile(
    r"_xlnm\..*|_FilterDatabase|_xl.*|Print_Area|Print_Titles|Criteria|Extract", re.IGNORECASE
)
_ABSOLUTE = re.compile(r"\$[A-Z]{1,3}\$[0-9]{1,7}(:\$[A-Z]{1,3}\$[0-9]{1,7})?", re.IGNORECASE)
_NAME_TOKEN = re.compile(r"\"(?:[^\"]|\"\")*\"|'(?:[^']|'')*'|[^\W\d][\w.\\?]*")


def is_user_name(name: str) -> bool:
    """Tên người dùng đặt (bỏ tên Excel tự tạo); `name` có thể kèm trang tính."""
    return _BUILT_IN.fullmatch(name.rsplit("!", 1)[-1]) is None


def normalize_refers_to(text: str) -> str:
    """ "='Bai 02'!$G$10:$J$13" → "Bai 02!G10:J13". Vùng thiếu dấu $ (Excel dời theo ô đang chọn), hằng số,
    công thức, nhiều vùng, #REF! thì giữ nguyên văn (không có dấu =)."""
    body = text.strip().removeprefix("=")
    sheet, _, address = body.rpartition("!")
    if not sheet or not _ABSOLUTE.fullmatch(address):
        return body
    name, plain = split_sheet_reference(body)
    return f"{name}!{parse_range(plain)}"


def name_target(refers_to: str) -> tuple[str, CellRange] | None:
    """Trang tính và vùng mà tên trỏ tới; None khi không phải một vùng cố định."""
    sheet, _, address = refers_to.rpartition("!")
    if not sheet or "$" in address or "#" in refers_to:
        return None
    try:
        return sheet, parse_range(address)
    except AddressError:
        return None


def restore_names(formula: str, names: Iterable[str]) -> str:
    """Công thức chuẩn hóa viết hoa hết; trả tên vùng về đúng chữ đã đặt cho dễ đọc, dễ gõ theo."""
    spelled = {name.casefold(): name for name in names if "!" not in name}
    if not spelled:
        return formula
    return _NAME_TOKEN.sub(lambda m: spelled.get(m.group().casefold(), m.group()), formula)


def names_used(formula: str, names: Iterable[str]) -> set[str]:
    """Các tên vùng (chữ thường hóa) có trong công thức."""
    known = {name.rsplit("!", 1)[-1].casefold() for name in names}
    return known & {token.casefold() for token in _NAME_TOKEN.findall(formula)}
