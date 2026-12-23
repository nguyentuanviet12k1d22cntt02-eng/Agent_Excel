"""formula_arguments — công thức gọi đúng hàm với đúng tham số (GĐ5 bước 5.3).

Kiểm từng tham số theo vị trí: vùng tham chiếu (`range`) hoặc giá trị (`value`). Vùng ghi theo **ô đầu** của
vùng kiểm (`range` của điều kiện) và dời theo từng ô như khi sao chép công thức, trừ phần có `$`; nhờ vậy một
điều kiện áp cho cả vùng đã sao chép (như so theo R1C1). `absolute: true` bắt buộc học viên ghi đúng các
dấu `$` như vùng mong đợi: thiếu `$` mà sao chép xuống làm vùng tra trượt thì trả `argument_not_absolute`,
không phải `argument_wrong_range`, để phản hồi chỉ đúng lỗi hay gặp.

Mã lỗi theo thứ tự ưu tiên: gõ số thay công thức, sai hàm, thiếu tham số, thiếu `$`, sai vùng, sai giá trị, ô
trống. Hàm cần kiểm có thể nằm lồng (`=IFERROR(VLOOKUP(...),"")`): lấy lời gọi đầu tiên đúng tên.

Tham số là **hàm con** (`call`, GĐ5 bước 5.8: IF lồng AND/OR) thì kiểm tên hàm con (`wrong_function`) rồi từng
tham số của nó, đệ quy; **biểu thức** (`expression`, như `B2>=5`) so theo R1C1 nên áp cho cả vùng sao chép.
"""

import re
from collections.abc import Mapping
from typing import Any

from excel_core.address import column_index, column_letter, parse_cell
from excel_core.checks.base import (
    CheckContext,
    CheckResult,
    CheckSpec,
    CheckSpecError,
    Failures,
    Read,
    cell_read,
    check_range,
    sheet_read,
)
from excel_core.formula import FormulaArgument, FormulaError, FunctionCall, all_calls, to_r1c1
from excel_core.snapshot import PropertyGroup, table_at

TYPE = "formula_arguments"
CODES = (
    "hardcoded_value",
    "wrong_function",
    "argument_missing",
    "argument_not_absolute",
    "argument_wrong_range",
    "argument_wrong_value",
    "empty",
)

_ENDPOINT = re.compile(r"^(\$?)([A-Za-z]{1,3})(\$?)([0-9]{1,7})$")


def reads(check: CheckSpec, sheet: str) -> list[Read]:
    cells = cell_read("current", sheet, check["range"], PropertyGroup.VALUES, PropertyGroup.FORMULAS)
    # Tham số ghi theo cột của Excel Table: cần biết ô nằm trong Table nào: "[@Mã]" là "tbX[@Mã]"
    structured = any("[" in text for text in _expressions(list(check["arguments"])))
    return [cells, *([sheet_read("current", sheet, PropertyGroup.TABLES)] if structured else [])]


def _split(reference: str) -> tuple[str, list[tuple[bool, int, bool, int]]]:
    """ "'Bảng giá'!$A$2:C10" → ("bảng giá", [(cột $, cột, dòng $, dòng), ...]); sai thì CheckSpecError."""
    sheet = ""
    if "!" in reference:
        sheet, reference = reference.rsplit("!", 1)
        sheet = sheet.strip("'").replace("''", "'").casefold()
    points = []
    for endpoint in reference.split(":"):
        match = _ENDPOINT.match(endpoint)
        if not match:
            raise CheckSpecError(f"vùng tham số không phải ô hoặc vùng A1: {reference!r}")
        col_abs, letters, row_abs, digits = match.groups()
        points.append((bool(col_abs), column_index(letters.upper()), bool(row_abs), int(digits)))
    return sheet, points


def _target(points: list[tuple[bool, int, bool, int]], dcol: int, drow: int, relative: bool = False) -> str:
    """Địa chỉ (không $) của vùng sau khi sao chép lệch (dcol, drow); `relative`: coi như không có $."""
    parts = []
    for col_abs, col, row_abs, row in points:
        new_col = col if col_abs and not relative else col + dcol
        new_row = row if row_abs and not relative else row + drow
        parts.append(f"{column_letter(new_col)}{new_row}" if new_col >= 1 and new_row >= 1 else "?")
    return ":".join(parts)


def _anchors(points: list[tuple[bool, int, bool, int]]) -> list[tuple[bool, bool]]:
    return [(col_abs, row_abs) for col_abs, _, row_abs, _ in points]


def _range_code(expected: Mapping[str, Any], argument: FormulaArgument, dcol: int, drow: int) -> str | None:
    if argument.kind != "reference":
        return "argument_wrong_range"
    want_sheet, want = _split(str(expected["range"]))
    try:
        got_sheet, got = _split(argument.text)
    except CheckSpecError:
        return "argument_wrong_range"
    if want_sheet != got_sheet or len(want) != len(got):
        return "argument_wrong_range"
    absolute = bool(expected.get("absolute"))
    target = _target(want, dcol, drow)
    actual = _target(got, 0, 0)
    marks_ok = not absolute or all(
        (not wc or gc) and (not wr or gr)
        for (wc, wr), (gc, gr) in zip(_anchors(want), _anchors(got), strict=True)
    )
    if actual == target:
        return None if marks_ok else "argument_not_absolute"
    # Thiếu $ nên sao chép làm vùng tra trượt theo: đúng vùng nếu ghi vùng mong đợi không có $
    if absolute and not marks_ok and actual == _target(want, dcol, drow, relative=True):
        return "argument_not_absolute"
    return "argument_wrong_range"


def _value_matches(expected: Any, argument: FormulaArgument) -> bool:
    text = argument.text
    if isinstance(expected, bool):
        if argument.kind == "boolean":
            return (text.upper() == "TRUE") == expected
        return argument.kind == "number" and float(text) == float(expected)  # FALSE ≡ 0 như Excel
    if isinstance(expected, int | float):
        return argument.kind == "number" and float(text.rstrip("%")) == float(expected)
    if argument.kind != "string":
        return False
    return text[1:-1].replace('""', '"').casefold() == str(expected).casefold()


def _expression_matches(
    expected: str,
    argument: FormulaArgument,
    first: tuple[int, int],
    here: tuple[int, int],
    table: str | None,
) -> bool:
    """So biểu thức theo R1C1: biểu thức mong đợi tính ở ô đầu, biểu thức học viên tính ở chính ô của nó."""
    try:
        want = to_r1c1(f"={expected}", first[1], first[0], table)
        got = to_r1c1(f"={argument.text}", here[1], here[0], table)
    except FormulaError:
        return False
    return want.upper() == got.upper()


def _call_code(
    call: FunctionCall,
    expected: list[Mapping[str, Any]],
    first: tuple[int, int],
    here: tuple[int, int],
    table: str | None,
) -> str | None:
    dcol, drow = here[0] - first[0], here[1] - first[1]
    codes = []
    for item in expected:
        position = int(item["position"])
        argument = call.arguments[position - 1] if position <= len(call.arguments) else None
        if argument is None or argument.kind == "empty":
            codes.append("argument_missing")
        elif "range" in item:
            if code := _range_code(item, argument, dcol, drow):
                codes.append(code)
        elif "call" in item:
            nested = item["call"]
            inner = argument.calls[0] if argument.kind == "call" else None
            if inner is None or inner.name != str(nested["function"]).upper():
                codes.append("wrong_function")
            elif code := _call_code(inner, list(nested["arguments"]), first, here, table):
                codes.append(code)
        elif "expression" in item:
            if not _expression_matches(str(item["expression"]), argument, first, here, table):
                codes.append("argument_wrong_value")
        elif not _value_matches(item.get("value"), argument):
            codes.append("argument_wrong_value")
    return min(codes, key=CODES.index) if codes else None


def _ranges(items: list[Mapping[str, Any]]) -> list[str]:
    found = []
    for item in items:
        if "range" in item:
            found.append(str(item["range"]))
        elif "call" in item:
            found += _ranges(list(item["call"].get("arguments", [])))
    return found


def _expressions(items: list[Mapping[str, Any]]) -> list[str]:
    found = []
    for item in items:
        if "expression" in item:
            found.append(str(item["expression"]))
        elif "call" in item:
            found += _expressions(list(item["call"].get("arguments", [])))
    return found


def evaluate(check: CheckSpec, ctx: CheckContext) -> CheckResult:
    target = check_range(check)
    sheet = ctx.sheet(check)
    sheet.require(target, PropertyGroup.FORMULAS)
    function = str(check["function"]).upper()
    expected = list(check["arguments"])
    for text in _ranges(expected):
        _split(text)  # tham số sai cú pháp: báo ngay, không đợi gặp ô có công thức
    first_col, first_row = parse_cell(target.top_left)
    tables = sheet.tables if PropertyGroup.TABLES in sheet.sheet_groups else ()
    failures = Failures(CODES)
    for address, cell in sheet.iter_cells(target):
        if cell.formula is None:
            failures.add("empty" if cell.value_kind == "empty" else "hardcoded_value", address)
            continue
        call = next((c for c in all_calls(cell.formula) if c.name == function), None)
        if call is None:
            failures.add("wrong_function", address)
            continue
        col, row = parse_cell(address)
        table = table_at(tables, row, col)
        if code := _call_code(call, expected, (first_col, first_row), (col, row), table):
            failures.add(code, address)
    return failures.result()
