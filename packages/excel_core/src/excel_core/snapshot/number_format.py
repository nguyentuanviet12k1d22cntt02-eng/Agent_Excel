"""Phân tích mã định dạng số en-US thành ý nghĩa: loại, số chữ số thập phân, dấu nghìn.

Điều kiện `number_format` so theo ý nghĩa, không so chuỗi mã (danh-muc-dieu-kien.md mục 1): máy vi-VN và
en-US cho mã khác nhau, Comma Style mỗi máy một kiểu (`_(* #,##0.00_)...` hoặc `_-* #,##0.00_-...`).
"""

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from excel_core.snapshot.model import NumberCategory, NumberFormatInfo

SHORT_DATE = "short_date"
# Định dạng ngày dựng sẵn id 14: openpyxl đọc ra "mm-dd-yy", COM (LCID 1033) ra "m/d/yyyy" (T2.1)
_SHORT_DATE_CODES = frozenset({"mm-dd-yy", "m/d/yyyy", "m/d/yy", "mm/dd/yyyy", "mm/dd/yy"})
_CURRENCY_TEXT = frozenset({"$", "€", "£", "¥", "₫", "đ", "vnd", "vnđ", "usd"})

_QUOTED = re.compile(r'"([^"]*)"')
_BRACKET = re.compile(r"\[([^\]]*)\]")
_ESCAPED = re.compile(r"\\(.)")
_PAD_OR_FILL = re.compile(r"[_*](.)")


def _sections(code: str) -> list[str]:
    """Tách mã theo dấu ";" nằm ngoài nháy, ngoài ngoặc vuông và không bị thoát: dương; âm; không; chữ."""
    parts = [""]
    quoted = bracketed = escaped = False
    for char in code:
        if escaped:
            escaped = False
        elif char == '"':
            quoted = not quoted
        elif not quoted and char == "\\":
            escaped = True
        elif not quoted and char == "[":
            bracketed = True
        elif not quoted and char == "]":
            bracketed = False
        elif char == ";" and not quoted and not bracketed:
            parts.append("")
            continue
        parts[-1] += char
    return parts


def _first_section(code: str) -> str:
    """Phần định dạng cho số dương."""
    return _sections(code)[0]


def _has_currency(section: str) -> bool:
    for text in _QUOTED.findall(section):
        if text.strip().lower() in _CURRENCY_TEXT:
            return True
    for text in _BRACKET.findall(section):
        if text.startswith("$") and len(text) > 1 and text[1] != "-":
            return True  # [$€-x], [$₫-42A]; còn [$-409] chỉ là mã vùng
    bare = _BRACKET.sub("", _QUOTED.sub("", section))
    return any(symbol in bare for symbol in ("$", "€", "£", "¥", "₫"))


def _strip_literals(section: str) -> tuple[str, set[str]]:
    """Bỏ chữ trong nháy, ký tự thoát, ký tự đệm; trả về phần còn lại và các thẻ trong ngoặc vuông."""
    brackets = {b.lower() for b in _BRACKET.findall(section)}
    text = _QUOTED.sub("", section)
    text = _BRACKET.sub("", text)
    text = _ESCAPED.sub("", text)
    text = _PAD_OR_FILL.sub("", text)
    return text, brackets


def _decimals(numeric: str) -> int:
    if "." not in numeric:
        return 0
    after = numeric.split(".", 1)[1]
    count = 0
    for char in after:
        if char in "0#?":
            count += 1
        elif char in "eE%":
            break
    return count


def _thousands(numeric: str) -> bool:
    integer = numeric.split(".", 1)[0]
    # Dấu phẩy nằm giữa hai ký tự chữ số mới là dấu nghìn; dấu phẩy ở cuối là chia cho 1.000
    return re.search(r"[0#?],+[0#?]", integer) is not None


def _date_time_category(text: str, brackets: set[str]) -> NumberCategory | None:
    lowered = text.lower()
    if any(b in ("h", "hh", "m", "mm", "s", "ss") for b in brackets):
        return "time"
    has_date = re.search(r"[yd]", lowered) is not None
    has_time = re.search(r"[hs]", lowered) is not None or "am/pm" in lowered or "a/p" in lowered
    if has_date:
        return "date"
    if has_time:
        return "time"
    if "m" in lowered and not re.search(r"[0#?]", lowered):
        return "date"  # chỉ có tháng, ví dụ "mmmm"
    return None


def normalize_date_pattern(code: str) -> str:
    """Mẫu ngày để so sánh: chữ thường, bỏ mã vùng; định dạng ngày dựng sẵn → "short_date"."""
    lowered = _BRACKET.sub("", code.lower()).strip()
    lowered = lowered.replace("\\", "").replace(";@", "")
    return SHORT_DATE if lowered in _SHORT_DATE_CODES else lowered


@lru_cache(maxsize=1024)
def parse_number_format(code: str | None) -> NumberFormatInfo:
    """Mã định dạng en-US → NumberFormatInfo. Mã rỗng hoặc None coi như General."""
    raw = (code or "General").strip() or "General"
    section = _first_section(raw)
    text, brackets = _strip_literals(section)
    stripped = text.strip()

    if stripped.lower() in ("general", ""):
        if not stripped and _QUOTED.search(section):
            return NumberFormatInfo(raw, "custom", None, False)
        return NumberFormatInfo(raw, "general", None, False)
    if stripped == "@":
        return NumberFormatInfo(raw, "text", None, False)

    date_or_time = _date_time_category(stripped, brackets)
    if date_or_time is not None:
        pattern = normalize_date_pattern(raw) if date_or_time == "date" else None
        return NumberFormatInfo(raw, date_or_time, None, False, pattern)

    has_digits = re.search(r"[0#?]", stripped) is not None
    if not has_digits:
        return NumberFormatInfo(raw, "custom", None, False)

    decimals = _decimals(stripped)
    thousands = _thousands(stripped)
    if re.search(r"[eE][+-]", stripped):
        category: NumberCategory = "scientific"
    elif "%" in stripped:
        category = "percent"
    elif "/" in stripped:
        category = "fraction"
    elif "*" in section and re.search(r"(?<!\\)\*", _QUOTED.sub("", section)):
        category = "accounting"  # ký tự lấp đầy "* " là dấu hiệu của định dạng kế toán
    elif _has_currency(section):
        category = "currency"
    else:
        category = "number"
    return NumberFormatInfo(raw, category, decimals, thousands)


_COLOR = re.compile(r"(black|blue|cyan|green|magenta|red|white|yellow|color ?\d+)", re.IGNORECASE)
_TOKEN = re.compile(r'"([^"]*)"|\[([^\]]*)\]|\\(.)|[_*].|(General|[0#?.,]+)|(.)', re.IGNORECASE | re.DOTALL)


@dataclass(frozen=True)
class DisplayText:
    """Phần nhìn thấy ngoài chữ số của mã định dạng, theo ba trường hợp: số dương, số âm, số 0."""

    texts: tuple[str, str, str]  # chữ và vị trí so với số: "USD#", "#Cái", "0000-000-000"
    colors: tuple[str | None, str | None, str | None]

    @property
    def plain(self) -> bool:
        """Chỉ có số: không ký hiệu tiền, đơn vị, dấu ngăn hay màu. Số âm hiện dấu trừ hay ngoặc đơn,
        số 0 hiện gạch ngang vẫn là chỉ có số."""
        others = {text.strip("-()") for text in self.texts[1:]}
        return self.texts[0] in ("#", "#%") and others <= {"", "#", "#%"} and not any(self.colors)


def _section_text(section: str) -> tuple[str, str | None]:
    """Chữ hiển thị của một phần: bỏ khoảng trắng, ký tự đệm; cụm chữ số thành "#", hoặc các số 0 khi phần đó
    bắt buộc nhiều chữ số (số điện thoại 0000-000-000; "0###" hiện như "0000")."""
    out: list[str] = []
    color = None
    padded = False
    in_decimals = False
    for quoted, bracket, escaped, digits, bare in _TOKEN.findall(section):
        if bracket:
            if _COLOR.fullmatch(bracket):
                color = bracket.lower().replace(" ", "")
            elif bracket.startswith("$"):
                out.append(bracket[1:].split("-", 1)[0])
            elif bracket[0] in "<>=":
                out.append(f"[{bracket}]")
        elif digits:
            whole, dot, _ = digits.partition(".")
            run = ""
            if not in_decimals:
                for char in whole:
                    padded = padded or char == "0"
                    run += "0" if padded and char in "0#?" else ""
            in_decimals = in_decimals or bool(dot)
            out.append(run or "#")
        else:
            out.append(quoted or escaped or bare)
    text = "".join("".join(out).split())
    if text.count("0") <= 1:
        text = text.replace("0", "#")
    return unicodedata.normalize("NFC", text), color


@lru_cache(maxsize=1024)
def display_text(code: str | None) -> DisplayText:
    """Chữ và màu người học nhìn thấy quanh con số. Hai mã viết khác nhau mà hiện giống nhau thì bằng nhau:
    `0 "Cái"` và `0\\ "Cái"`, `"USD"` và `[$USD]`; phần âm và phần 0 không ghi thì lấy theo phần dương.

    Tiền tệ, kế toán: số âm và số 0 mỗi máy một kiểu (dấu trừ, ngoặc đơn, gạch ngang) nên chỉ so phần dương.
    """
    raw = (code or "General").strip() or "General"
    parts = _sections(raw)[:3]
    found = [_section_text(part) for part in parts]
    positive, color = found[0]
    if parse_number_format(raw).category in ("currency", "accounting"):
        return DisplayText((positive,) * 3, (color,) * 3)
    if len(found) < 2:
        found.append((f"-{positive}", color))
    if len(found) < 3:
        found.append(found[0])
    texts, colors = zip(*found, strict=True)
    return DisplayText(texts, colors)
