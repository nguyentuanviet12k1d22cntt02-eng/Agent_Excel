"""Soát lỗi lời hướng dẫn AI viết cho từng bước (GĐ4).

Gom các luật soát lời dùng chung cho vòng tự sửa (`ai/review.py`) và bộ đo (`ai/evaluation.py`):
- ghi địa chỉ ô;
- số liệu không có trong file;
- lộ công thức;
- gợi ý cấp 1 nêu công cụ hoặc tên hàm;
- trùng tên bước;
- thiếu mốc hoặc nhãn của công thức điều kiện (`MISSING_CRITERION`).
"""

import re
import unicodedata
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from openpyxl.formula.tokenizer import Token, Tokenizer, TokenizerError

from excel_core.checks.values import FLOAT_EPSILON
from excel_core.diff import ChangeKind
from excel_core.formula import FormulaArgument, all_calls, function_name
from excel_core.function_catalog import function_catalog
from excel_core.script.hint_text import mentioned_addresses, number_known, significant_numbers
from tutor_backend.ai.step_writer import DraftStep, block_formula

type Json = dict[str, Any]

CONDITIONAL_FUNCTIONS = frozenset(
    {"IF", "IFS", "SUMIF", "SUMIFS", "COUNTIF", "COUNTIFS", "AVERAGEIF", "AVERAGEIFS"}
)
_LOGICAL_WRAPPERS = frozenset({"AND", "OR", "NOT"})
_CRITERIA_OPERATORS = (">=", "<=", "<>", "=", ">", "<")

_TOOL = re.compile(r"\b(Ctrl|thẻ|nút|hộp thoại|Ribbon)\b", re.IGNORECASE)
_WORD = re.compile(r"[A-Z][A-Z0-9.]+")
_TASK_NUMBER = re.compile(
    r"(?<![\w.,])(-?\d+(?:[.,]\d+)*)\s*(%|nghìn|ngàn|triệu|tỷ|tỉ)?(?![A-Za-z0-9À-ỹ])",
    re.IGNORECASE,
)
_UNIT_SCALE = {
    "%": 0.01,
    "nghìn": 1_000.0,
    "ngàn": 1_000.0,
    "triệu": 1_000_000.0,
    "tỷ": 1_000_000_000.0,
    "tỉ": 1_000_000_000.0,
}
_FIELD_LABELS = {
    "title": "Tên bước",
    "task": "Yêu cầu bước",
    "hint1": "Gợi ý cấp 1",
    "hint2": "Gợi ý cấp 2",
}


class WordCode(StrEnum):
    """Mã lỗi lời viết máy soát được."""

    ADDRESS = "address"
    NUMBER = "number"
    ANSWER = "answer"
    TOOL = "tool"
    TITLE = "title"
    MISSING_CRITERION = "missing_criterion"


@dataclass(frozen=True)
class WordIssue:
    """Một lỗi lời viết của bước kèm trường chứa lỗi và câu giải thích tiếng Việt."""

    code: WordCode
    field: str
    message: str


@dataclass(frozen=True)
class _CriterionConstant:
    kind: str  # "number" | "text"
    display: str
    number: float | None = None
    text: str | None = None


def step_words(step: Mapping[str, Any]) -> dict[str, str]:
    """Lời AI viết của một bước: tên, yêu cầu, gợi ý cấp 1–2."""
    task = next((block["text"] for block in step.get("blocks", []) if block.get("kind") == "task"), "")
    hints = step.get("hints", {})
    return {
        "title": str(step.get("title", "")),
        "task": str(task),
        "hint1": str(hints.get("1", {}).get("text", "")),
        "hint2": str(hints.get("2", {}).get("text", "")),
    }


def _plain(text: str) -> str:
    return re.sub(r"\s+", "", text).casefold()


def _parse_formula_number(raw: str) -> float | None:
    text = raw.strip()
    if not text:
        return None
    percent = text.endswith("%")
    body = text[:-1].strip() if percent else text
    try:
        value = float(body)
    except ValueError:
        return None
    return value / 100.0 if percent else value


def _is_ignored_number(value: float) -> bool:
    return abs(value) <= FLOAT_EPSILON or abs(value - 1.0) <= FLOAT_EPSILON


def _text_constant(text: str) -> _CriterionConstant | None:
    """Nhãn chữ, bỏ ký tự đại diện ở hai đầu ("*An*" chỉ cần nêu An)."""
    label = text.strip("*?").strip()
    return _CriterionConstant("text", label, text=label) if label else None


def _criterion_from_string(raw_quoted: str) -> _CriterionConstant | None:
    inner = raw_quoted[1:-1].replace('""', '"').strip()
    if not inner or inner.upper() in {"TRUE", "FALSE"}:
        return None
    for op in _CRITERIA_OPERATORS:
        if inner.startswith(op):
            rest = inner[len(op) :].strip()
            if not rest or rest.upper() in {"TRUE", "FALSE"}:
                return None
            number = _parse_formula_number(rest)
            if number is not None:
                if _is_ignored_number(number):
                    return None
                return _CriterionConstant("number", rest, number=number)
            return _text_constant(rest)
    number = _parse_formula_number(inner)
    if number is not None:
        if _is_ignored_number(number):
            return None
        return _CriterionConstant("number", inner, number=number)
    return _text_constant(inner)


def _constants_from_expression(expression: str) -> list[_CriterionConstant]:
    """Lấy hằng số (số, chuỗi) nằm ngoài lời gọi hàm phụ trong một biểu thức điều kiện/kết quả."""
    try:
        tokens = Tokenizer(f"={expression}").items
    except TokenizerError:
        return []
    found: list[_CriterionConstant] = []
    skip_depth = 0
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok.type == Token.FUNC and tok.subtype == Token.OPEN:
            if skip_depth > 0 or function_name(tok.value) not in _LOGICAL_WRAPPERS:
                skip_depth += 1
            idx += 1
            continue
        if tok.type == Token.FUNC and tok.subtype == Token.CLOSE:
            if skip_depth > 0:
                skip_depth -= 1
            idx += 1
            continue
        if skip_depth > 0:
            idx += 1
            continue
        if tok.type == Token.OPERAND and tok.subtype == Token.NUMBER:
            neg = idx > 0 and tokens[idx - 1].type == Token.OP_PRE and tokens[idx - 1].value == "-"
            pct = (
                idx + 1 < len(tokens)
                and tokens[idx + 1].type == Token.OP_POST
                and tokens[idx + 1].value == "%"
            )
            display = ("-" if neg else "") + tok.value + ("%" if pct else "")
            value = _parse_formula_number(display)
            if value is not None and not _is_ignored_number(value):
                found.append(_CriterionConstant("number", display, number=value))
            idx += 2 if pct else 1
            continue
        if tok.type == Token.OPERAND and tok.subtype == Token.TEXT:
            item = _criterion_from_string(tok.value)
            if item is not None:
                found.append(item)
        idx += 1
    return found


def _constants_from_argument(argument: FormulaArgument) -> list[_CriterionConstant]:
    if argument.kind in {"empty", "reference", "boolean", "error"}:
        return []
    if argument.kind == "number":
        value = _parse_formula_number(argument.text)
        if value is None or _is_ignored_number(value):
            return []
        return [_CriterionConstant("number", argument.text, number=value)]
    if argument.kind == "string":
        item = _criterion_from_string(argument.text)
        return [item] if item is not None else []
    if argument.kind == "call":
        if not argument.calls:
            return []
        inner = argument.calls[0]
        if inner.name in _LOGICAL_WRAPPERS:
            out: list[_CriterionConstant] = []
            for sub in inner.arguments:
                out.extend(_constants_from_argument(sub))
            return out
        return []
    return _constants_from_expression(argument.text)


def _relevant_argument_indices(name: str, count: int) -> range:
    if name in {"IF", "IFS"}:
        return range(count)
    if name in {"SUMIF", "COUNTIF", "AVERAGEIF"}:
        return range(1, min(2, count))
    if name in {"SUMIFS", "AVERAGEIFS"}:
        return range(2, count, 2)
    if name == "COUNTIFS":
        return range(1, count, 2)
    return range(0)


def formula_criteria_constants(formula: str) -> list[_CriterionConstant]:
    """Các mốc số và nhãn chuỗi viết thẳng trong điều kiện/kết quả của hàm điều kiện."""
    if not formula:
        return []
    seen: set[tuple[str, str]] = set()
    constants: list[_CriterionConstant] = []
    for call in all_calls(formula):
        if call.name not in CONDITIONAL_FUNCTIONS:
            continue
        for idx in _relevant_argument_indices(call.name, len(call.arguments)):
            for item in _constants_from_argument(call.arguments[idx]):
                key = (
                    ("number", f"{item.number:.12g}")
                    if item.number is not None
                    else ("text", unicodedata.normalize("NFC", item.text or "").casefold())
                )
                if key not in seen:
                    seen.add(key)
                    constants.append(item)
    return constants


def _parse_prose_number(raw: str) -> list[float]:
    """Đọc số trong tiếng Việt: nhận 10000000, 10.000.000, 10,000,000, 10,5, 0.05."""
    sign = -1.0 if raw.startswith("-") else 1.0
    body = raw[1:] if raw.startswith("-") else raw
    dots, commas = body.count("."), body.count(",")
    if dots == 0 and commas == 0:
        return [sign * float(body)]
    if dots > 0 and commas > 0:
        if body.rfind(",") > body.rfind("."):
            return [sign * float(body.replace(".", "").replace(",", "."))]
        return [sign * float(body.replace(",", ""))]
    sep = "." if dots > 0 else ","
    parts = body.split(sep)
    if len(parts) > 2:
        if all(len(part) == 3 for part in parts[1:]):
            return [sign * float("".join(parts))]
        return []
    left, right = parts
    decimal_val = sign * float(f"{left}.{right}")
    if len(right) == 3 and left != "0":
        return [sign * float(f"{left}{right}"), decimal_val]
    return [decimal_val]


def _task_numbers(task: str) -> list[float]:
    values: list[float] = []
    for match in _TASK_NUMBER.finditer(task):
        raw, unit = match.group(1), match.group(2)
        parsed = _parse_prose_number(raw)
        scale = _UNIT_SCALE.get(unit.casefold(), 1.0) if unit else 1.0
        for value in parsed:
            values.append(value * scale)
    return values


def _text_in_task(label: str, task_nfc_lower: str) -> bool:
    target = unicodedata.normalize("NFC", label).casefold()
    if not target:
        return True
    if target[0].isalnum() and target[-1].isalnum():
        pattern = rf"(?<![A-Za-z0-9_À-ỹ]){re.escape(target)}(?![A-Za-z0-9_À-ỹ])"
        return re.search(pattern, task_nfc_lower) is not None
    return target in task_nfc_lower


def _missing_criteria(formulas: Sequence[str], task: str) -> list[str]:
    constants: list[_CriterionConstant] = []
    seen: set[tuple[str, str]] = set()
    for formula in formulas:
        for item in formula_criteria_constants(formula):
            key = (
                ("number", f"{item.number:.12g}")
                if item.number is not None
                else ("text", unicodedata.normalize("NFC", item.text or "").casefold())
            )
            if key not in seen:
                seen.add(key)
                constants.append(item)
    if not constants:
        return []
    numbers_in_task = _task_numbers(task)
    task_lower = unicodedata.normalize("NFC", task).casefold()
    missing: list[str] = []
    for item in constants:
        if item.kind == "number" and item.number is not None:
            if not any(
                abs(found - item.number) <= max(1e-6, FLOAT_EPSILON * abs(item.number))
                for found in numbers_in_task
            ):
                missing.append(item.display)
        elif item.kind == "text" and item.text is not None and not _text_in_task(item.text, task_lower):
            missing.append(item.display)
    return missing


def _step_extra_numbers(step: Mapping[str, Any], formulas: Sequence[str]) -> list[float]:
    extra: list[float] = []
    for block in step.get("blocks", ()):
        kind = block.get("kind")
        if kind == "operation":
            for val in block.get("sizes", {}).values():
                if isinstance(val, int | float) and not isinstance(val, bool):
                    extra.append(float(val))
        elif kind in ("verify", "checkpoint"):
            for criterion in block.get("criteria", ()):
                if criterion.get("type") == "row_col_size":
                    eq = criterion.get("equals")
                    if isinstance(eq, int | float) and not isinstance(eq, bool):
                        extra.append(float(eq))
    for formula in formulas:
        for item in formula_criteria_constants(formula):
            if item.number is not None:
                extra.append(item.number)
    return extra


def word_issues(
    steps: Sequence[DraftStep | Mapping[str, Any]],
    numbers: Collection[float] | None,
) -> dict[str, tuple[WordIssue, ...]]:
    """Soát lỗi lời viết cho từng bước; trả ánh xạ mã bước → danh sách `WordIssue`."""
    raw_steps = [item.step if isinstance(item, DraftStep) else item for item in steps]
    words_list = [step_words(step) for step in raw_steps]
    titles = [_plain(words["title"]) for words in words_list]
    functions = function_catalog()
    base_numbers = list(numbers) if numbers is not None else None

    out: dict[str, tuple[WordIssue, ...]] = {}
    for step, words, title in zip(raw_steps, words_list, titles, strict=True):
        step_id = str(step["id"])
        issues: list[WordIssue] = []

        raw_formulas = [
            block_formula(block) for block in step.get("blocks", ()) if block.get("kind") == "formula"
        ]
        plain_formulas = [_plain(f).removeprefix("=") for f in raw_formulas if f]

        # 1. Ghi địa chỉ ô
        for field_name in ("title", "task", "hint1", "hint2"):
            addresses = mentioned_addresses(words[field_name])
            if addresses:
                unique = ", ".join(dict.fromkeys(addresses))
                issues.append(
                    WordIssue(
                        WordCode.ADDRESS,
                        field_name,
                        f"{_FIELD_LABELS[field_name]} có ghi địa chỉ ô ({unique}), "
                        "hãy bỏ vì gia sư đã khoanh sẵn.",
                    )
                )

        # 2. Số liệu không có trong file
        if base_numbers is not None:
            pool = base_numbers + _step_extra_numbers(step, raw_formulas)
            for field_name in ("task", "hint1", "hint2"):
                bad = [
                    token
                    for token, value in significant_numbers(words[field_name])
                    if not number_known(token, value, pool)
                ]
                if bad:
                    unique = ", ".join(dict.fromkeys(bad))
                    issues.append(
                        WordIssue(
                            WordCode.NUMBER,
                            field_name,
                            f"{_FIELD_LABELS[field_name]} có số liệu không có trong file ({unique}).",
                        )
                    )

        # 3. Lộ công thức
        for field_name in ("title", "task", "hint1", "hint2"):
            plain_field = _plain(words[field_name])
            if any(formula and formula in plain_field for formula in plain_formulas):
                issues.append(
                    WordIssue(
                        WordCode.ANSWER,
                        field_name,
                        f"{_FIELD_LABELS[field_name]} không được chép nguyên công thức đáp án.",
                    )
                )

        # 4. Gợi ý cấp 1 nêu công cụ hoặc tên hàm
        hint1 = words["hint1"]
        if _TOOL.search(hint1) or any(word in functions for word in _WORD.findall(hint1)):
            issues.append(
                WordIssue(
                    WordCode.TOOL,
                    "hint1",
                    "Gợi ý cấp 1 không được nêu tên hàm hoặc công cụ (thẻ, nút, hộp thoại, phím tắt).",
                )
            )

        # 5. Trùng tên bước
        if titles.count(title) > 1:
            issues.append(
                WordIssue(
                    WordCode.TITLE,
                    "title",
                    "Tên bước bị trùng với bước khác trong bài, hãy đặt tên phân biệt rõ hơn.",
                )
            )

        # 6. Thiếu mốc hoặc nhãn của công thức điều kiện
        missing = _missing_criteria(raw_formulas, words["task"])
        if missing:
            issues.append(
                WordIssue(
                    WordCode.MISSING_CRITERION,
                    "task",
                    f"Yêu cầu bước còn thiếu mốc hoặc nhãn: {', '.join(missing)}.",
                )
            )

        out[step_id] = tuple(issues)
    return out


_SIZE_KINDS = frozenset({ChangeKind.COL_WIDTH.value, ChangeKind.ROW_HEIGHT.value})
_LINE_NUMBER = re.compile(r"^\s*(?:câu|bài|yêu cầu)?\s*\d+\s*[.):]", re.IGNORECASE)
_CELL_ADDRESS = re.compile(r"\$?[A-Z]{1,3}\$?\d+")
_PLAIN_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
# Excel làm tròn độ rộng cột theo điểm ảnh: gõ 14 có thể đọc lại thành 13,86
_SIZE_TOLERANCE = 0.2


def size_mismatch_doubt(step: DraftStep) -> str | None:
    """Câu đề ghi độ rộng cột, chiều cao dòng khác file lời giải (đề ghi 14, lời giải 13,29).

    Lời hướng dẫn và điều kiện chấm lấy số của lời giải nên tự kiểm vẫn đạt; chỉ câu đề mới lộ ra chỗ vênh.
    Chỉ báo khi vừa có số trong đề không khớp cỡ nào, vừa có cỡ không khớp số nào: câu đề có thể nhắc thêm số
    dòng, hay chỉ ghi cỡ của một cột.
    """
    sizes = [float(change["after"]) for change in step.changes if change.get("kind") in _SIZE_KINDS]
    numbers: list[float] = []
    for line in step.sources:
        text = _CELL_ADDRESS.sub(" ", _LINE_NUMBER.sub(" ", line))
        numbers += [float(token.replace(",", ".")) for token in _PLAIN_NUMBER.findall(text)]

    def unmatched(values: list[float], others: list[float]) -> list[float]:
        return [v for v in dict.fromkeys(values) if all(abs(v - o) > _SIZE_TOLERANCE for o in others)]

    lone_numbers, lone_sizes = unmatched(numbers, sizes), unmatched(sizes, numbers)
    if not lone_numbers or not lone_sizes:
        return None
    asked, solved = (
        ", ".join(f"{v:g}".replace(".", ",") for v in values) for values in (lone_numbers, lone_sizes)
    )
    return f"Đề ghi {asked} nhưng cỡ dòng, cột trong file lời giải là {solved}. Bạn xem lại một trong hai."
