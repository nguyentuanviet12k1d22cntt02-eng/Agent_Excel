"""Dẫn từng bước nhỏ khi gõ công thức (T7.7): chọn ô, gõ =SUM(, bôi vùng, dấu phân cách, đóng ngoặc, Enter.

Mẫu công thức của bước `enter_formula` (đã theo dấu phân cách của máy) được tách thành các bước nhỏ. Desktop
đọc thanh công thức qua UIA trong lúc học viên gõ (`ExcelLink.formula_bar_text`) và so chữ đã gõ với phần đầu
của mẫu để biết đang ở bước nhỏ nào: bước nhỏ xong khi chữ đã gõ bắt đầu bằng mọi phần tới hết bước đó (không
phân biệt hoa thường, bỏ dấu cách và dấu `$` ngoài chuỗi; thiếu `$` do `formula_typing` nhắc riêng).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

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
    khoanh trên trang tính (None: khoanh ô nhận công thức)."""

    text: str
    typed: str | None = None
    highlight: str | None = None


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
            parts.append(FormulaPart(f"Gõ {pending.strip()}", typed))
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
            parts.append(FormulaPart(_reference_text(text), typed, _local(text)))
        elif kind == "separator":
            parts.append(FormulaPart(f"Gõ dấu phân cách {separator} để sang tham số tiếp theo", typed))
        elif kind == "close":
            name = opened.pop() if opened else ""
            parts.append(FormulaPart(f"Gõ ) để đóng hàm {name}" if name else "Gõ )", typed))
    if pending:
        typed += pending
        parts.append(FormulaPart(f"Gõ {pending.strip()}", typed))
    if len(parts) > 1 and parts[1].typed and not parts[1].text.startswith("Gõ ="):
        # Công thức mở đầu bằng ô hay số (=B12+1): bước đầu nhắc gõ dấu = trước
        first = parts[1]
        parts[1] = FormulaPart(
            f"Gõ dấu = rồi {first.text[0].lower()}{first.text[1:]}", first.typed, first.highlight
        )
    parts.append(
        FormulaPart("Bấm Ctrl+Enter để nhập cho cả vùng" if whole else "Bấm Enter để nhập công thức")
    )
    return tuple(parts)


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


def _normal(text: str) -> str:
    """Chữ hoa, bỏ dấu cách và `$` ngoài chuỗi trong ngoặc kép."""
    out = []
    quoted = False
    for ch in text:
        if ch == '"':
            quoted = not quoted
            out.append(ch)
        elif quoted:
            out.append(ch)
        elif ch not in " $":
            out.append(ch.upper())
    return "".join(out)
