"""Dẫn từng bước nhỏ khi gõ công thức (T7.7): chọn ô, gõ =SUM(, bôi vùng, dấu phân cách, đóng ngoặc, Enter.

Mẫu công thức của bước `enter_formula` (đã theo dấu phân cách của máy) được tách thành các bước nhỏ. Desktop
đọc thanh công thức qua UIA trong lúc học viên gõ (`ExcelLink.formula_bar_text`) và so chữ đã gõ với phần đầu
của mẫu để biết đang ở bước nhỏ nào: bước nhỏ xong khi chữ đã gõ bắt đầu bằng mọi phần tới hết bước đó (không
phân biệt hoa thường, bỏ dấu cách và dấu `$` ngoài chuỗi; thiếu `$` do `formula_typing` nhắc riêng).

Bước nhỏ gõ một tham số (ô, vùng, giá trị) có thể kèm ý nghĩa của tham số đó trong bảng (`notes` của
`enter_formula`, AI hay giảng viên viết): "Bấm vào ô B2 — mã hàng cần tra". Backend dùng cùng cách tách để
đưa AI danh sách bước gõ và các tham số cần giải thích.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from excel_core.formula import normalize_table_reference, table_reference_at

# Tham chiếu ô/vùng: tên trang (có thể trong ngoặc đơn) + ô, vùng ô, cả cột hoặc cả dòng
_SHEET = r"(?:'(?:[^']|'')+'|[A-Za-z_À-ỹ][\w.À-ỹ]*)!"
_CELL = r"\$?[A-Za-z]{1,3}\$?\d+"
_REFERENCE = re.compile(
    rf"(?:{_SHEET})?(?:{_CELL}(?::{_CELL})?|\$?[A-Za-z]{{1,3}}:\$?[A-Za-z]{{1,3}}|\$?\d+:\$?\d+)(?![\w(])"
)
_FUNCTION = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*\(")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?%?")


@dataclass(frozen=True)
class FormulaPart:
    """Một bước nhỏ: lời dẫn, phần công thức gõ xong bước này (None: bước chọn ô và bước Enter), vùng cần
    khoanh trên trang tính (None: khoanh ô nhận công thức), tham số gõ ở bước này như trong công thức
    ("C9:E9", ">=5"; None: bước mở hàm, dấu phân cách, đóng ngoặc...)."""

    text: str
    typed: str | None = None
    highlight: str | None = None
    argument: str | None = None


def formula_parts(formula: str, target: str, separator: str = ",") -> tuple[FormulaPart, ...]:
    """Các bước nhỏ để gõ `formula` (theo dấu phân cách `separator`) vào ô `target` (vùng nhiều ô thì chọn cả
    vùng, gõ ở ô đầu rồi Ctrl+Enter). Công thức không đọc được (thiếu dấu =) thì rỗng: Desktop giữ lời dẫn cả
    câu như cũ."""
    if not formula.startswith("="):
        return ()
    tokens = _tokens(formula[1:], separator)
    whole = ":" in target
    parts = [
        FormulaPart(
            f"Bôi đen vùng {target} (ô đầu {target.split(':')[0]} sẽ nhận chữ gõ)"
            if whole
            else f"Chọn ô {target}"
        )
    ]
    typed = "="
    opened: list[str] = []
    pending = ""  # chữ thường (toán tử, số, chuỗi) gom thành một bước "Gõ ..."
    for kind, text in tokens:
        if kind == "literal":
            pending += text
            continue
        if pending:
            typed += pending
            parts.append(FormulaPart(f"Gõ {pending.strip()}", typed, argument=pending.strip()))
            pending = ""
        typed += text
        if kind == "function":
            name = text[:-1].upper()
            if len(parts) == 1:
                label = f"Gõ ={name}("  # "=" và tên hàm đầu là một bước: học viên gõ liền "=SUM("
            elif opened:
                label = f"Gõ {name}( để mở hàm con {name}"
            else:
                label = f"Gõ {name}("
            parts.append(FormulaPart(label, typed))
            opened.append(name)
        elif kind == "reference":
            parts.append(FormulaPart(_reference_text(text), typed, _local(text), text))
        elif kind == "table":
            parts.append(FormulaPart(_table_text(text), typed, None, text))
        elif kind == "separator":
            parts.append(FormulaPart(f"Gõ dấu phân cách {separator} để sang tham số tiếp theo", typed))
        elif kind == "close":
            name = opened.pop() if opened else ""
            parts.append(FormulaPart(f"Gõ ) để đóng hàm {name}" if name else "Gõ )", typed))
    if pending:
        typed += pending
        parts.append(FormulaPart(f"Gõ {pending.strip()}", typed, argument=pending.strip()))
    if len(parts) > 1 and parts[1].typed and not parts[1].text.startswith("Gõ ="):
        # Công thức mở đầu bằng ô hay số (=B12+1): bước đầu nhắc gõ dấu = trước
        first = parts[1]
        parts[1] = FormulaPart(
            f"Gõ dấu = rồi {first.text[0].lower()}{first.text[1:]}",
            first.typed,
            first.highlight,
            first.argument,
        )
    parts.append(
        FormulaPart("Bấm Ctrl+Enter để nhập cho cả vùng" if whole else "Bấm Enter để nhập công thức")
    )
    return tuple(parts)


def formula_arguments(formula: str, separator: str = ",") -> list[str]:
    """Các tham số giải thích được của công thức (ô, vùng, giá trị gõ thẳng), theo thứ tự gõ, không lặp."""
    found = (part.argument for part in formula_parts(formula, "A1", separator) if part.argument)
    return list(dict.fromkeys(found))


def formula_functions(formula: str, separator: str = ",") -> list[str]:
    """Tên các hàm trong công thức (chữ hoa) theo thứ tự gặp, không lặp."""
    if not formula.startswith("="):
        return []
    names = (text[:-1].upper() for kind, text in _tokens(formula[1:], separator) if kind == "function")
    return list(dict.fromkeys(names))


def same_argument(left: str, right: str) -> bool:
    """Hai cách viết của cùng một tham số ("$H$2:$I$10" và "h2:i10", ">= 5" và ">=5")."""
    return _normal(left) == _normal(right)


def with_notes(parts: Sequence[FormulaPart], notes: Mapping[str, str]) -> tuple[FormulaPart, ...]:
    """Ghép ý nghĩa tham số vào lời dẫn bước nhỏ gõ tham số đó: "Bấm vào ô B2 — mã hàng cần tra"."""
    if not notes:
        return tuple(parts)
    out = []
    for part in parts:
        note = next(
            (text for key, text in notes.items() if part.argument and same_argument(key, part.argument)), None
        )
        out.append(replace(part, text=f"{part.text} — {note}") if note else part)
    return tuple(out)


def current_part(parts: Sequence[FormulaPart], typed: str | None, at_cell: bool) -> int:
    """Bước nhỏ đang làm: chưa đứng ở ô nhận công thức thì bước chọn ô; còn lại là bước đầu tiên chưa gõ xong
    (chữ đã gõ chưa bắt đầu bằng phần công thức tới hết bước đó). Gõ đủ cả công thức thì bước Enter."""
    if not parts:
        return 0
    if not at_cell:
        return 0
    done = _normal(typed or "")
    for index, part in enumerate(parts[1:], start=1):
        if part.typed is not None and not done.startswith(_normal(part.typed)):
            return index
    return len(parts) - 1


def _reference_text(reference: str) -> str:
    sheet, _, address = reference.rpartition("!")
    plain = address.replace("$", "").upper()
    where = f"trang {sheet.strip(chr(39))}, " if sheet else ""
    if ":" in plain:
        action = f"Bôi đen vùng {where}{plain} (kéo chuột từ {plain.split(':')[0]} tới {plain.split(':')[1]})"
    else:
        action = f"Bấm vào ô {where}{plain}"
    if "$" in address:
        action += f" rồi bấm F4 để cố định thành {address.upper()}"
    return action


def _table_text(reference: str) -> str:
    """Cột của Excel Table: bấm chuột vào ô, cột thì Excel tự ghi tên cột."""
    plain = normalize_table_reference(reference) or reference
    name, _, inner = plain.partition("[")
    columns = inner[:-1].removeprefix("@").strip("[]").replace("'", "")
    where = f" của bảng {name}" if name else ""
    if "[" in columns or "#" in columns or not columns:
        return f"Gõ {reference}"
    if inner.startswith("@"):
        return f"Bấm vào ô ở cột {columns}{where}, cùng dòng đang nhập (Excel ghi {plain})"
    return f"Bôi đen dữ liệu cột {columns}{where} (Excel ghi {plain})"


def _local(reference: str) -> str | None:
    """Vùng để khoanh trên trang đang làm; tham chiếu sang trang khác thì không khoanh."""
    if "!" in reference:
        return None
    address = reference.replace("$", "").upper()
    return address if re.fullmatch(rf"{_CELL}(?::{_CELL})?", address) else None


def _tokens(body: str, separator: str) -> list[tuple[str, str]]:
    """Tách phần sau dấu = thành: function ("SUM("), reference, separator, close, literal (còn lại)."""
    out: list[tuple[str, str]] = []
    i = 0
    depth = 0
    while i < len(body):
        ch = body[i]
        if ch == '"':
            end = i + 1
            while end < len(body):
                if body[end] == '"':
                    if end + 1 < len(body) and body[end + 1] == '"':
                        end += 2
                        continue
                    break
                end += 1
            out.append(("literal", body[i : end + 1]))
            i = end + 1
            continue
        table = (
            table_reference_at(body, i)
            if i == 0 or not (body[i - 1].isalnum() or body[i - 1] in "_.")
            else None
        )
        if table:
            out.append(("table", table))
            i += len(table)
            continue
        function = _FUNCTION.match(body, i)
        if function and not _REFERENCE.match(body, i):
            out.append(("function", function.group(0)))
            depth += 1
            i = function.end()
            continue
        reference = _REFERENCE.match(body, i)
        if reference and (i == 0 or not (body[i - 1].isalnum() or body[i - 1] == "_")):
            out.append(("reference", reference.group(0)))
            i = reference.end()
            continue
        if ch == separator and depth > 0:
            out.append(("separator", ch))
        elif ch == ")" and depth > 0:
            out.append(("close", ch))
            depth -= 1
        else:
            number = _NUMBER.match(body, i)
            text = number.group(0) if number and separator != "," else ch
            out.append(("literal", text))
            i += len(text)
            continue
        i += 1
    return out


def _plain_tables(text: str) -> str:
    """ "tbX[[#This Row],[Mã]]", "tbX[@Mã]" và "[@Mã]" là cùng một ô khi gõ trong Table tbX."""
    if "[" not in text:
        return text
    out, i, quoted = [], 0, False
    while i < len(text):
        quoted ^= text[i] == '"'
        inside = i > 0 and (text[i - 1].isalnum() or text[i - 1] in "_.")
        found = None if quoted or inside else table_reference_at(text, i)
        if found is None:
            out.append(text[i])
            i += 1
            continue
        plain = normalize_table_reference(found) or found
        out.append(plain[plain.index("[@") :] if "[@" in plain else plain)
        i += len(found)
    return "".join(out)


def _normal(text: str) -> str:
    """Chữ hoa, bỏ dấu cách và `$` ngoài chuỗi trong ngoặc kép; cột của Table về một cách viết."""
    out = []
    quoted = False
    for ch in _plain_tables(text):
        if ch == '"':
            quoted = not quoted
            out.append(ch)
        elif quoted:
            out.append(ch)
        elif ch not in " $":
            out.append(ch.upper())
    return "".join(out)
