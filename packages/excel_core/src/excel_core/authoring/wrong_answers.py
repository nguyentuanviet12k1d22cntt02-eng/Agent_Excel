"""Thăm dò độ chặt của điều kiện chấm bằng các "bài cố ý làm sai" trên snapshot (GĐ4).

Lấy snapshot lời giải làm bài làm đúng, biến đổi tối thiểu một phần tử theo lỗi học viên hay mắc
(`dataclasses.replace` trên snapshot frozen, không ghi file, không mở Excel), rồi chấm riêng bước đó bằng
`run_check`. Bản sai nào vẫn đạt là bị "lọt" và được báo ra để giảng viên siết điều kiện chấm.
"""

import math
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from openpyxl.formula.tokenizer import Token, Tokenizer, TokenizerError

from excel_core.address import (
    MAX_COL,
    MAX_ROW,
    AddressError,
    cell_address,
    parse_cell,
    parse_cols,
    parse_range,
    parse_rows,
)
from excel_core.authoring.compile import compile_authoring
from excel_core.authoring.self_check import (
    FILE_ERRORS,
    DraftSelfCheck,
    Finding,
    draft_self_check_snapshots,
    read_self_check_snapshots,
)
from excel_core.checks import LIVE_ONLY_TYPES, CheckContext, CheckStatus, run_check
from excel_core.checks.alignment import DEFAULT_ALIGNMENT, effective_horizontal
from excel_core.checks.values import values_equal
from excel_core.diff import Change, ChangeKind
from excel_core.formula import FormulaError, all_calls, normalize_table_reference, parse_formula, to_r1c1
from excel_core.script.relocate import renamed_later, step_sheet
from excel_core.script.self_check import is_procedure, procedure_sheets
from excel_core.snapshot import (
    EMPTY_CELL,
    CellSnapshot,
    PivotInfo,
    SheetSnapshot,
    TableInfo,
    WorkbookSnapshot,
    find_sheet,
    same_sheet,
    table_at,
)

MAX_PER_CHANGE = 4
MAX_PER_STEP = 12

SKIP_LIVE_ONLY = "chỉ kiểm được trên Excel"
SKIP_SOLUTION_FAILS = "bước chưa đạt trên lời giải"
SKIP_PROCEDURE = "bước thuộc quy trình chèn, xóa"
SKIP_RENAMED_LATER = "tên vùng còn được sửa hoặc xóa ở bước sau"

_LOOKUP_ARG_INDEX = {"VLOOKUP": 3, "HLOOKUP": 3, "MATCH": 2}
_CELL_ENDPOINT = re.compile(r"^(\$?)([A-Za-z]{1,3})(\$?)([1-9][0-9]{0,6})$")
_ROW_ENDPOINT = re.compile(r"^(\$?)([1-9][0-9]{0,6})$")

_STYLE_FIELDS: dict[ChangeKind, tuple[str, str]] = {
    ChangeKind.NUMBER_FORMAT: ("number_format", "định dạng số"),
    ChangeKind.FONT: ("font", "phông chữ"),
    ChangeKind.FILL: ("fill", "màu nền"),
    ChangeKind.BORDER: ("border", "đường viền"),
    ChangeKind.ALIGNMENT: ("alignment", "căn lề"),
}
_BORDER_SIDES = ("top", "bottom", "left", "right")
_BORDER_OPPOSITE = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}
_BORDER_STEP = {"top": (0, -1), "bottom": (0, 1), "left": (-1, 0), "right": (1, 0)}
_BORDER_LABELS = {
    "top": "thiếu viền trên",
    "bottom": "thiếu viền dưới",
    "left": "thiếu viền trái",
    "right": "thiếu viền phải",
}


@dataclass(frozen=True)
class WrongAnswer:
    """Một bản làm sai vẫn qua được mọi điều kiện chấm của bước."""

    tag: str
    label: str
    change_index: int


@dataclass(frozen=True)
class StepProbe:
    """Kết quả thăm dò một bước: số bản sai đã thử, các bản bị lọt, và lý do bỏ qua (nếu có)."""

    tried: int
    missed: tuple[WrongAnswer, ...] = ()
    skipped: str | None = None


@dataclass(frozen=True)
class _Candidate:
    tag: str
    label: str
    snapshot: WorkbookSnapshot


def _optional_sheet(workbook: WorkbookSnapshot, name: str) -> SheetSnapshot | None:
    found = find_sheet(workbook.sheets, name)
    return workbook.sheets[found] if found is not None else None


def _with_sheet(workbook: WorkbookSnapshot, sheet: SheetSnapshot) -> WorkbookSnapshot:
    key = find_sheet(workbook.sheets, sheet.name) or sheet.name
    sheets = dict(workbook.sheets)
    sheets[key] = sheet
    return replace(workbook, sheets=sheets)


def _with_cells(
    workbook: WorkbookSnapshot, sheet: SheetSnapshot, updates: Mapping[str, CellSnapshot]
) -> WorkbookSnapshot:
    cells = dict(sheet.cells)
    cells.update(updates)
    return _with_sheet(workbook, replace(sheet, cells=cells))


def _evaluate_step(
    checks: Sequence[Mapping[str, Any]],
    current: WorkbookSnapshot,
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
    default_sheet: str,
) -> tuple[bool, int]:
    """Chấm mọi điều kiện chấm được trên file của bước; trả (đạt hết và có >= 1 điều kiện, số điều kiện)."""
    evaluable = 0
    all_passed = True
    ctx = CheckContext(current=current, default_sheet=default_sheet, starter=starter, solution=solution)
    for check in checks:
        if check.get("type") in LIVE_ONLY_TYPES:
            continue
        result = run_check(check, ctx)
        if result.status == CheckStatus.NOT_EVALUABLE:
            continue
        evaluable += 1
        if not result.passed:
            all_passed = False
    return (all_passed and evaluable > 0), evaluable


def _max_tolerance(checks: Sequence[Mapping[str, Any]]) -> float:
    return max(
        (float(check.get("tolerance", 0.0)) for check in checks if check.get("type") == "value_equals"),
        default=0.0,
    )


def _merged_owner(sheet: SheetSnapshot) -> dict[tuple[int, int], str]:
    owner: dict[tuple[int, int], str] = {}
    for merged in sheet.merged:
        try:
            rng = parse_range(merged)
        except AddressError:
            continue
        for row in rng.rows():
            for col in rng.cols():
                owner.setdefault((col, row), merged)
    return owner


def _merged_interior(sheet: SheetSnapshot) -> frozenset[str]:
    """Các ô nằm trong vùng gộp nhưng không phải ô góc trên trái."""
    interior: set[str] = set()
    for merged in sheet.merged:
        try:
            rng = parse_range(merged)
        except AddressError:
            continue
        top_left = rng.top_left
        for addr in rng.cells():
            if addr != top_left:
                interior.add(addr)
    return frozenset(interior)


def _eligible_cells(sheet: SheetSnapshot, range_text: str | None) -> list[str]:
    if not range_text:
        return []
    try:
        rng = parse_range(range_text)
    except AddressError:
        return []
    interior = _merged_interior(sheet)
    return [addr for addr in rng.cells() if addr not in interior]


def _different_value(cell: CellSnapshot, tolerance: float, *, distinct_text: bool) -> Any:
    """Tạo giá trị khác đáp án và vượt `tolerance`; không tạo được thì trả None."""
    value = cell.value
    if cell.value_kind == "number" and isinstance(value, int | float) and not isinstance(value, bool):
        step = max(1.0, tolerance + 1.0, abs(float(value)) * 1e-6)
        candidate: Any = float(value) + step
    elif cell.value_kind == "date" and isinstance(value, datetime):
        days = max(1, math.ceil(tolerance) + 1)
        candidate = value + timedelta(days=days)
    elif cell.value_kind == "date" and isinstance(value, int | float) and not isinstance(value, bool):
        candidate = float(value) + max(1.0, tolerance + 1.0)
    elif cell.value_kind == "text" and isinstance(value, str):
        fallback = "khac_dap_an" if value != "khac_dap_an" else "khac_dap_an_2"
        candidate = fallback if distinct_text else value + "x"
    elif cell.value_kind == "logical" and isinstance(value, bool):
        candidate = not value
    else:
        return None
    if values_equal(candidate, value, tolerance):
        return None
    return candidate


def _shift_endpoint_row(endpoint: str) -> str | None:
    if match := _CELL_ENDPOINT.match(endpoint):
        col_abs, letters, row_abs, digits = match.groups()
        if row_abs:
            return None
        row = int(digits)
        shifted = row - 1 if row >= MAX_ROW else row + 1
        return f"{col_abs}{letters}{shifted}"
    if match := _ROW_ENDPOINT.match(endpoint):
        row_abs, digits = match.groups()
        if row_abs:
            return None
        row = int(digits)
        shifted = row - 1 if row >= MAX_ROW else row + 1
        return str(shifted)
    return None


def _shift_reference_token(token_value: str) -> str | None:
    if normalize_table_reference(token_value) is not None:
        return None
    if "!" in token_value:
        sheet, ref = token_value.rsplit("!", 1)
        prefix = sheet + "!"
    else:
        prefix, ref = "", token_value
    endpoints = ref.split(":")
    if len(endpoints) > 2:
        return None
    changed = False
    rebuilt: list[str] = []
    for endpoint in endpoints:
        shifted = _shift_endpoint_row(endpoint)
        if shifted is not None:
            rebuilt.append(shifted)
            changed = True
        else:
            rebuilt.append(endpoint)
    return prefix + ":".join(rebuilt) if changed else None


def _shift_first_relative_ref(formula: str, row: int, col: int, table: str | None) -> tuple[str, str] | None:
    """Dịch tham chiếu tương đối đầu tiên của công thức đi 1 dòng; trả (công thức A1, R1C1 mới)."""
    try:
        parse_formula(formula)
        tokens = Tokenizer(formula).items
    except FormulaError, TokenizerError:
        return None
    rebuilt: list[str] = []
    shifted = False
    for token in tokens:
        if not shifted and token.type == Token.OPERAND and token.subtype == Token.RANGE:
            candidate = _shift_reference_token(token.value)
            if candidate is not None:
                rebuilt.append(candidate)
                shifted = True
                continue
        rebuilt.append(token.value)
    if not shifted:
        return None
    new_formula = "=" + "".join(rebuilt)
    try:
        new_r1c1 = to_r1c1(new_formula, row, col, table)
    except FormulaError:
        return None
    return new_formula, new_r1c1


def _flip_lookup_exact_match(
    formula: str, row: int, col: int, table: str | None
) -> tuple[str, str, str] | None:
    """Đổi tham số tìm chính xác (0/FALSE) của VLOOKUP/HLOOKUP/MATCH sang tìm gần đúng (1/TRUE)."""
    for call in all_calls(formula):
        arg_index = _LOOKUP_ARG_INDEX.get(call.name)
        if arg_index is None or not call.complete or len(call.arguments) != arg_index + 1:
            continue
        last_arg = call.arguments[arg_index]
        replacement: str | None = None
        if last_arg.kind == "number":
            try:
                if float(last_arg.text) == 0.0:
                    replacement = "1"
            except ValueError:
                replacement = None
        elif last_arg.kind == "boolean" and last_arg.text.upper() == "FALSE":
            replacement = "TRUE"
        if replacement is None:
            continue
        head, sep, tail = call.text[:-1].rpartition(",")
        if not sep or tail.strip() != last_arg.text:
            continue
        new_call = f"{head}{sep}{tail.replace(last_arg.text, replacement, 1)})"
        new_formula = formula.replace(call.text, new_call, 1)
        if new_formula == formula:
            continue
        try:
            new_r1c1 = to_r1c1(new_formula, row, col, table)
        except FormulaError:
            continue
        return call.name, new_formula, new_r1c1
    return None


def _formula_candidates(
    change: Change,
    checks: Sequence[Mapping[str, Any]],
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
) -> Iterator[_Candidate]:
    sol_sheet = _optional_sheet(solution, change.sheet)
    if sol_sheet is None:
        return
    cells = _eligible_cells(sol_sheet, change.range)
    if not cells:
        return
    start_sheet = _optional_sheet(starter, change.sheet)

    # (a) Ô cuối của vùng còn như file đề
    last_addr = cells[-1]
    sol_last = sol_sheet.cell(last_addr)
    start_last = start_sheet.cell(last_addr) if start_sheet is not None else EMPTY_CELL
    if start_last != sol_last:
        label = "bỏ sót ô cuối của vùng" if len(cells) > 1 else "chưa nhập công thức (còn như file đề)"
        yield _Candidate(
            "formula_last_like_starter",
            label,
            _with_cells(solution, sol_sheet, {last_addr: start_last}),
        )

    first_addr = next((addr for addr in cells if sol_sheet.cell(addr).formula is not None), None)
    if first_addr is None:
        return
    sol_first = sol_sheet.cell(first_addr)
    first_formula = sol_first.formula
    if first_formula is None:
        return
    col, row = parse_cell(first_addr)
    table = table_at(sol_sheet.tables, row, col)

    # (b) Ô đầu có giá trị đúng nhưng gõ tay, không có công thức
    # Bước sắp xếp: công thức đi theo dòng, học viên không gõ công thức nào
    hardcoded = replace(sol_first, formula=None, formula_r1c1=None)
    if hardcoded != sol_first and not any(check.get("type") == "sorted_by" for check in checks):
        label = (
            "gõ số thay cho công thức"
            if sol_first.value_kind in ("number", "date")
            else "gõ giá trị tay thay cho công thức"
        )
        yield _Candidate(
            "formula_hardcoded",
            label,
            _with_cells(solution, sol_sheet, {first_addr: hardcoded}),
        )

    # (c) Ô đầu giữ công thức nhưng dịch tham chiếu tương đối đầu tiên 1 dòng, giá trị đổi theo
    tolerance = _max_tolerance(checks)
    wrong_val = _different_value(sol_first, tolerance, distinct_text=False)
    if wrong_val is not None:
        shifted = _shift_first_relative_ref(first_formula, row, col, table)
        if shifted is not None:
            new_formula, new_r1c1 = shifted
            if new_formula != first_formula and new_r1c1 != sol_first.formula_r1c1:
                mutated = replace(sol_first, value=wrong_val, formula=new_formula, formula_r1c1=new_r1c1)
                yield _Candidate(
                    "formula_shifted_ref",
                    "công thức lệch dòng tham chiếu và ra giá trị sai",
                    _with_cells(solution, sol_sheet, {first_addr: mutated}),
                )

    # (d) VLOOKUP/HLOOKUP/MATCH với tham số cuối 0/FALSE → 1/TRUE, giữ nguyên giá trị
    flipped = _flip_lookup_exact_match(first_formula, row, col, table)
    if flipped is not None:
        fn_name, new_formula, new_r1c1 = flipped
        mutated = replace(sol_first, formula=new_formula, formula_r1c1=new_r1c1)
        if mutated != sol_first:
            yield _Candidate(
                "formula_lookup_approx",
                f"dùng tìm gần đúng thay cho tìm chính xác trong hàm {fn_name}",
                _with_cells(solution, sol_sheet, {first_addr: mutated}),
            )


def _value_candidates(
    change: Change,
    checks: Sequence[Mapping[str, Any]],
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
) -> Iterator[_Candidate]:
    sol_sheet = _optional_sheet(solution, change.sheet)
    if sol_sheet is None:
        return
    cells = _eligible_cells(sol_sheet, change.range)
    if not cells:
        return
    start_sheet = _optional_sheet(starter, change.sheet)

    last_addr = cells[-1]
    sol_last = sol_sheet.cell(last_addr)
    start_last = start_sheet.cell(last_addr) if start_sheet is not None else EMPTY_CELL
    if start_last != sol_last:
        label = "bỏ sót ô cuối của vùng" if len(cells) > 1 else "ô chưa nhập dữ liệu (còn như file đề)"
        yield _Candidate(
            "value_last_like_starter",
            label,
            _with_cells(solution, sol_sheet, {last_addr: start_last}),
        )

    first_addr = cells[0]
    sol_first = sol_sheet.cell(first_addr)
    wrong_val = _different_value(sol_first, _max_tolerance(checks), distinct_text=True)
    if wrong_val is not None:
        mutated = replace(sol_first, value=wrong_val)
        if mutated != sol_first:
            # Câu trả lời tự do: điều kiện `answered` chỉ biết ô đã được điền, giảng viên cần biết điều đó
            free_answer = any(check.get("type") == "answered" for check in checks)
            yield _Candidate(
                "answer_not_graded" if free_answer else "value_wrong",
                "trả lời sai vẫn đạt (app chỉ kiểm là đã trả lời)" if free_answer else "nhập sai giá trị",
                _with_cells(solution, sol_sheet, {first_addr: mutated}),
            )


def _same_alignment_on_screen(left: CellSnapshot, right: CellSnapshot) -> bool:
    """Căn General của ô chữ nhìn giống căn trái: học viên để nguyên cũng không phải làm sai."""
    a, b = left.alignment or DEFAULT_ALIGNMENT, right.alignment or DEFAULT_ALIGNMENT
    return effective_horizontal(left) == effective_horizontal(right) and (a.vertical, a.wrap_text) == (
        b.vertical,
        b.wrap_text,
    )


def _edge_style(sheet: SheetSnapshot | None, col: int, row: int, side: str) -> str | None:
    """Kiểu đường viền nhìn thấy tại cạnh (cột, dòng, hướng), xét cả ô kề như `checks/border.py`."""
    if sheet is None:
        return None
    own = sheet.cell(cell_address(col, row)).border
    if own is not None and getattr(own, side):
        style = getattr(own, side)
        return None if style == "none" else style
    dc, dr = _BORDER_STEP[side]
    if 1 <= col + dc <= MAX_COL and 1 <= row + dr <= MAX_ROW:
        neighbour = sheet.cell(cell_address(col + dc, row + dr)).border
        if neighbour is not None:
            style = getattr(neighbour, _BORDER_OPPOSITE[side])
            return None if style == "none" else style
    return None


def _covered_border_sides(
    checks: Sequence[Mapping[str, Any]], default_sheet: str, sheet_name: str, col: int, row: int
) -> set[str]:
    covered: set[str] = set()
    for check in checks:
        if check.get("type") != "border":
            continue
        if not same_sheet(check.get("sheet") or default_sheet, sheet_name):
            continue
        try:
            rng = parse_range(check["range"])
        except KeyError, AddressError:
            continue
        for side in check.get("sides", []):
            if side in ("outline", "top") and row == rng.min_row and rng.min_col <= col <= rng.max_col:
                covered.add("top")
            if side in ("outline", "bottom") and row == rng.max_row and rng.min_col <= col <= rng.max_col:
                covered.add("bottom")
            if side in ("outline", "left") and col == rng.min_col and rng.min_row <= row <= rng.max_row:
                covered.add("left")
            if side in ("outline", "right") and col == rng.max_col and rng.min_row <= row <= rng.max_row:
                covered.add("right")
            if side in ("inside", "inside_horizontal") and rng.min_col <= col <= rng.max_col:
                if rng.min_row <= row < rng.max_row:
                    covered.add("bottom")
                if rng.min_row < row <= rng.max_row:
                    covered.add("top")
            if side in ("inside", "inside_vertical") and rng.min_row <= row <= rng.max_row:
                if rng.min_col <= col < rng.max_col:
                    covered.add("right")
                if rng.min_col < col <= rng.max_col:
                    covered.add("left")
    return covered


def _remove_border_edge(
    solution: WorkbookSnapshot, sol_sheet: SheetSnapshot, col: int, row: int, side: str
) -> WorkbookSnapshot | None:
    addr = cell_address(col, row)
    updates: dict[str, CellSnapshot] = {}
    own_cell = sol_sheet.cell(addr)
    if own_cell.border is not None and getattr(own_cell.border, side) is not None:
        updates[addr] = replace(own_cell, border=replace(own_cell.border, **{side: None}))
    dc, dr = _BORDER_STEP[side]
    if 1 <= col + dc <= MAX_COL and 1 <= row + dr <= MAX_ROW:
        n_addr = cell_address(col + dc, row + dr)
        n_cell = sol_sheet.cell(n_addr)
        opp = _BORDER_OPPOSITE[side]
        if n_cell.border is not None and getattr(n_cell.border, opp) is not None:
            updates[n_addr] = replace(n_cell, border=replace(n_cell.border, **{opp: None}))
    return _with_cells(solution, sol_sheet, updates) if updates else None


def _revert_border_cell(
    solution: WorkbookSnapshot,
    sol_sheet: SheetSnapshot,
    start_sheet: SheetSnapshot | None,
    addr: str,
    change_range: str | None,
) -> WorkbookSnapshot | None:
    sol_cell = sol_sheet.cell(addr)
    start_cell = start_sheet.cell(addr) if start_sheet is not None else EMPTY_CELL
    updates: dict[str, CellSnapshot] = {}
    if sol_cell.border != start_cell.border:
        updates[addr] = replace(sol_cell, border=start_cell.border)
    try:
        box = parse_range(change_range) if change_range else None
    except AddressError:
        box = None
    col, row = parse_cell(addr)
    for side in _BORDER_SIDES:
        start_style = _edge_style(start_sheet, col, row, side)
        if start_style is not None:
            continue
        dc, dr = _BORDER_STEP[side]
        nc, nr = col + dc, row + dr
        if not (1 <= nc <= MAX_COL and 1 <= nr <= MAX_ROW):
            continue
        if box is not None and box.contains_cell(nc, nr):
            continue
        n_addr = cell_address(nc, nr)
        n_cell = sol_sheet.cell(n_addr)
        opp = _BORDER_OPPOSITE[side]
        if n_cell.border is not None and getattr(n_cell.border, opp) is not None:
            updates[n_addr] = replace(n_cell, border=replace(n_cell.border, **{opp: None}))
    return _with_cells(solution, sol_sheet, updates) if updates else None


def _style_candidates(
    change: Change,
    checks: Sequence[Mapping[str, Any]],
    default_sheet: str,
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
) -> Iterator[_Candidate]:
    sol_sheet = _optional_sheet(solution, change.sheet)
    if sol_sheet is None:
        return
    cells = _eligible_cells(sol_sheet, change.range)
    if not cells:
        return
    start_sheet = _optional_sheet(starter, change.sheet)
    field_name, vn_name = _STYLE_FIELDS[change.kind]
    first_addr, last_addr = cells[0], cells[-1]

    def revert_one(addr: str) -> WorkbookSnapshot | None:
        if change.kind == ChangeKind.BORDER:
            return _revert_border_cell(solution, sol_sheet, start_sheet, addr, change.range)
        sol_cell = sol_sheet.cell(addr)
        start_cell = start_sheet.cell(addr) if start_sheet is not None else EMPTY_CELL
        sol_val, start_val = getattr(sol_cell, field_name), getattr(start_cell, field_name)
        if sol_val == start_val:
            return None
        reverted = replace(sol_cell, **{field_name: start_val})
        if change.kind == ChangeKind.ALIGNMENT and _same_alignment_on_screen(sol_cell, reverted):
            return None
        return _with_cells(solution, sol_sheet, {addr: reverted})

    if len(cells) > 1:
        if snap := revert_one(last_addr):
            yield _Candidate(
                f"{change.kind.value}_last_like_starter",
                f"bỏ sót {vn_name} ở ô cuối của vùng",
                snap,
            )
        if snap := revert_one(first_addr):
            yield _Candidate(
                f"{change.kind.value}_first_like_starter",
                f"chưa đổi {vn_name} ở ô đầu của vùng",
                snap,
            )
    elif snap := revert_one(first_addr):
        yield _Candidate(f"{change.kind.value}_like_starter", f"chưa đổi {vn_name}", snap)

    if change.kind != ChangeKind.BORDER:
        return
    col, row = parse_cell(first_addr)
    owner = _merged_owner(sol_sheet)
    here_merge = owner.get((col, row))
    changed_sides: list[str] = []
    for side in _BORDER_SIDES:
        dc, dr = _BORDER_STEP[side]
        if here_merge is not None and here_merge == owner.get((col + dc, row + dr)):
            continue
        sol_style = _edge_style(sol_sheet, col, row, side)
        start_style = _edge_style(start_sheet, col, row, side)
        if sol_style is not None and sol_style != start_style:
            changed_sides.append(side)
    covered = _covered_border_sides(checks, default_sheet, change.sheet, col, row)
    # Ưu tiên thử cạnh chưa có điều kiện phủ trước để không bỏ lọt khi vướng trần 4 bản sai/Change
    ordered_sides = sorted(changed_sides, key=lambda s: s in covered)
    for side in ordered_sides:
        if snap := _remove_border_edge(solution, sol_sheet, col, row, side):
            yield _Candidate(f"border_missing_{side}", _BORDER_LABELS[side], snap)


def _structure_candidates(
    change: Change, starter: WorkbookSnapshot, solution: WorkbookSnapshot
) -> Iterator[_Candidate]:
    sol_sheet = _optional_sheet(solution, change.sheet)
    if sol_sheet is None or not change.range:
        return
    start_sheet = _optional_sheet(starter, change.sheet)

    if change.kind == ChangeKind.MERGED:
        try:
            target = parse_range(change.range)
        except AddressError:
            return
        has_exact = any(parse_range(m) == target for m in sol_sheet.merged)
        if has_exact:
            new_merged = tuple(m for m in sol_sheet.merged if parse_range(m) != target)
            if new_merged != sol_sheet.merged:
                yield _Candidate(
                    "merged_missing",
                    "chưa gộp ô",
                    _with_sheet(solution, replace(sol_sheet, merged=new_merged)),
                )
        elif start_sheet is not None and any(parse_range(m) == target for m in start_sheet.merged):
            new_merged = (*sol_sheet.merged, str(target))
            yield _Candidate(
                "merged_like_starter",
                "vẫn đang gộp ô như file đề",
                _with_sheet(solution, replace(sol_sheet, merged=new_merged)),
            )
        return

    if change.kind == ChangeKind.ROW_HIDDEN:
        try:
            rows = set(parse_rows(change.range))
        except AddressError:
            return
        start_hidden = start_sheet.hidden_rows if start_sheet is not None else frozenset()
        new_hidden = frozenset((sol_sheet.hidden_rows - rows) | (start_hidden & rows))
        if new_hidden != sol_sheet.hidden_rows:
            yield _Candidate(
                "row_hidden_like_starter",
                "chưa ẩn hoặc hiện dòng như yêu cầu",
                _with_sheet(solution, replace(sol_sheet, hidden_rows=new_hidden)),
            )
        return

    if change.kind == ChangeKind.COL_HIDDEN:
        try:
            cols = set(parse_cols(change.range))
        except AddressError:
            return
        start_hidden = start_sheet.hidden_cols if start_sheet is not None else frozenset()
        new_hidden = frozenset((sol_sheet.hidden_cols - cols) | (start_hidden & cols))
        if new_hidden != sol_sheet.hidden_cols:
            yield _Candidate(
                "col_hidden_like_starter",
                "chưa ẩn hoặc hiện cột như yêu cầu",
                _with_sheet(solution, replace(sol_sheet, hidden_cols=new_hidden)),
            )
        return

    if change.kind == ChangeKind.ROW_HEIGHT:
        try:
            rows = parse_rows(change.range)
        except AddressError:
            return
        heights = dict(sol_sheet.row_heights)
        start_heights = start_sheet.row_heights if start_sheet is not None else {}
        for r in rows:
            if r in start_heights:
                heights[r] = start_heights[r]
            else:
                heights.pop(r, None)
        if heights != dict(sol_sheet.row_heights):
            yield _Candidate(
                "row_height_like_starter",
                "chưa chỉnh chiều cao dòng",
                _with_sheet(solution, replace(sol_sheet, row_heights=heights)),
            )
        return

    if change.kind == ChangeKind.COL_WIDTH:
        try:
            cols = parse_cols(change.range)
        except AddressError:
            return
        widths = dict(sol_sheet.col_widths)
        start_widths = start_sheet.col_widths if start_sheet is not None else {}
        for c in cols:
            if c in start_widths:
                widths[c] = start_widths[c]
            else:
                widths.pop(c, None)
        if widths != dict(sol_sheet.col_widths):
            yield _Candidate(
                "col_width_like_starter",
                "chưa chỉnh độ rộng cột",
                _with_sheet(solution, replace(sol_sheet, col_widths=widths)),
            )


def _revert_ranged_objects[T: (TableInfo, PivotInfo)](
    sol_items: tuple[T, ...], start_items: tuple[T, ...], range_text: str | None
) -> tuple[T, ...]:
    """Đưa riêng Table hoặc PivotTable ở `range_text` về trạng thái của đề; không khớp thì đưa cả nhóm."""
    if range_text:
        try:
            target = parse_range(range_text)
        except AddressError:
            target = None
        if target is not None:
            kept = tuple(item for item in sol_items if parse_range(item.range) != target)
            restored = tuple(item for item in start_items if parse_range(item.range) == target)
            candidate = (*kept, *restored)
            if candidate != sol_items:
                return candidate
    return start_items


def _sheet_or_workbook_candidates(
    change: Change, starter: WorkbookSnapshot, solution: WorkbookSnapshot
) -> Iterator[_Candidate]:
    if change.kind == ChangeKind.DEFINED_NAME:
        if solution.names is None:
            return
        raw = change.after or change.before
        name = raw.split("=", 1)[0].strip()
        if not name:
            return
        new_names = {k: v for k, v in solution.names.items() if k.casefold() != name.casefold()}
        if starter.names is not None:
            for k, v in starter.names.items():
                if k.casefold() == name.casefold():
                    new_names[k] = v
        if new_names != dict(solution.names):
            yield _Candidate(
                "defined_name_like_starter",
                "chưa đặt hoặc sửa tên vùng",
                replace(solution, names=new_names),
            )
        return

    if change.kind == ChangeKind.SHEET_ADDED:
        new_names = tuple(n for n in solution.sheet_names if not same_sheet(n, change.sheet))
        if new_names != solution.sheet_names:
            new_sheets = {k: v for k, v in solution.sheets.items() if not same_sheet(k, change.sheet)}
            yield _Candidate(
                "sheet_added_missing",
                "chưa thêm trang tính mới",
                replace(solution, sheet_names=new_names, sheets=new_sheets),
            )
        return

    if change.kind == ChangeKind.SHEET_REMOVED:
        if not any(same_sheet(n, change.sheet) for n in solution.sheet_names):
            new_names = (*solution.sheet_names, change.sheet)
            new_sheets = dict(solution.sheets)
            if old := _optional_sheet(starter, change.sheet):
                new_sheets[old.name] = old
            yield _Candidate(
                "sheet_removed_present",
                "chưa xóa trang tính",
                replace(solution, sheet_names=new_names, sheets=new_sheets),
            )
        return

    sol_sheet = _optional_sheet(solution, change.sheet)
    if sol_sheet is None:
        return
    start_sheet = _optional_sheet(starter, change.sheet)

    if change.kind == ChangeKind.FREEZE_PANES:
        target_val = start_sheet.frozen if start_sheet is not None else None
        if target_val != sol_sheet.frozen:
            yield _Candidate(
                "freeze_panes_like_starter",
                "chưa cố định khung",
                _with_sheet(solution, replace(sol_sheet, frozen=target_val)),
            )
    elif change.kind == ChangeKind.PAGE_SETUP:
        target_val = start_sheet.page_setup if start_sheet is not None else None
        if target_val != sol_sheet.page_setup:
            yield _Candidate(
                "page_setup_like_starter",
                "chưa thiết lập trang in",
                _with_sheet(solution, replace(sol_sheet, page_setup=target_val)),
            )
    elif change.kind == ChangeKind.AUTOFILTER:
        target_val = start_sheet.autofilter if start_sheet is not None else None
        if target_val != sol_sheet.autofilter:
            yield _Candidate(
                "autofilter_like_starter",
                "chưa lọc dữ liệu",
                _with_sheet(solution, replace(sol_sheet, autofilter=target_val)),
            )
    elif change.kind == ChangeKind.CHART:
        target_val = start_sheet.charts if start_sheet is not None else ()
        if target_val != sol_sheet.charts:
            yield _Candidate(
                "chart_like_starter",
                "chưa tạo biểu đồ đúng yêu cầu",
                _with_sheet(solution, replace(sol_sheet, charts=target_val)),
            )
    elif change.kind == ChangeKind.TABLE:
        start_tables = start_sheet.tables if start_sheet is not None else ()
        new_tables = _revert_ranged_objects(sol_sheet.tables, start_tables, change.range)
        if new_tables != sol_sheet.tables:
            yield _Candidate(
                "table_like_starter",
                "chưa tạo hoặc sửa bảng Excel Table",
                _with_sheet(solution, replace(sol_sheet, tables=new_tables)),
            )
    elif change.kind == ChangeKind.PIVOT:
        start_pivots = start_sheet.pivots if start_sheet is not None else ()
        new_pivots = _revert_ranged_objects(sol_sheet.pivots, start_pivots, change.range)
        if new_pivots != sol_sheet.pivots:
            yield _Candidate(
                "pivot_like_starter",
                "chưa tạo hoặc sửa PivotTable",
                _with_sheet(solution, replace(sol_sheet, pivots=new_pivots)),
            )


def _candidates_for_change(
    change: Change,
    checks: Sequence[Mapping[str, Any]],
    default_sheet: str,
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
) -> Iterator[_Candidate]:
    if change.kind == ChangeKind.FORMULA:
        yield from _formula_candidates(change, checks, starter, solution)
    elif change.kind == ChangeKind.VALUE:
        yield from _value_candidates(change, checks, starter, solution)
    elif change.kind in _STYLE_FIELDS:
        yield from _style_candidates(change, checks, default_sheet, starter, solution)
    elif change.kind in (
        ChangeKind.MERGED,
        ChangeKind.ROW_HIDDEN,
        ChangeKind.COL_HIDDEN,
        ChangeKind.ROW_HEIGHT,
        ChangeKind.COL_WIDTH,
    ):
        yield from _structure_candidates(change, starter, solution)
    else:
        yield from _sheet_or_workbook_candidates(change, starter, solution)


def _step_touches_sheets(step: Mapping[str, Any], default_sheet: str, target_sheets: frozenset[str]) -> bool:
    if not target_sheets:
        return False
    sheets = [step_sheet(step, default_sheet)] if "targets" in step else [default_sheet]
    sheets += [str(check.get("sheet") or default_sheet) for check in step.get("checks", [])]
    return any(same_sheet(sheet, target) for sheet in sheets for target in target_sheets)


def probe_steps(
    script: Mapping[str, Any],
    changes_by_step: Mapping[str, Sequence[Change]],
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
) -> dict[str, StepProbe]:
    """Tạo các bản làm sai theo từng bước và chấm để phát hiện điều kiện chấm quá lỏng."""
    default_sheet = str(script["exercise"]["sheet"])
    proc_sheets = procedure_sheets(script) if is_procedure(script) else frozenset()
    out: dict[str, StepProbe] = {}

    for index, step in enumerate(script["steps"]):
        step_id = str(step["id"])
        checks = list(step.get("checks", []))

        if "operation" in step or _step_touches_sheets(step, default_sheet, proc_sheets):
            out[step_id] = StepProbe(0, (), SKIP_PROCEDURE)
            continue
        if any(renamed_later(script, index, check) for check in checks):
            out[step_id] = StepProbe(0, (), SKIP_RENAMED_LATER)
            continue

        passed_solution, evaluable = _evaluate_step(checks, solution, starter, solution, default_sheet)
        if evaluable == 0:
            out[step_id] = StepProbe(0, (), SKIP_LIVE_ONLY)
            continue
        if not passed_solution:
            out[step_id] = StepProbe(0, (), SKIP_SOLUTION_FAILS)
            continue

        tried = 0
        missed: list[WrongAnswer] = []
        for change_index, change in enumerate(changes_by_step.get(step_id, ())):
            if tried >= MAX_PER_STEP:
                break
            candidates = _candidates_for_change(change, checks, default_sheet, starter, solution)
            for per_change, candidate in enumerate(candidates):
                if per_change >= MAX_PER_CHANGE or tried >= MAX_PER_STEP:
                    break
                tried += 1
                passed_wrong, _ = _evaluate_step(checks, candidate.snapshot, starter, solution, default_sheet)
                if passed_wrong:
                    missed.append(WrongAnswer(candidate.tag, candidate.label, change_index))
        out[step_id] = StepProbe(tried, tuple(missed), None)

    return out


def draft_probe(
    doc: Any,
    exercise_code: str,
    changes_by_step: Mapping[str, Sequence[Change]],
    starter_path: Path | str,
    solution_path: Path | str,
) -> tuple[DraftSelfCheck, dict[str, StepProbe]]:
    """Biên dịch `doc`, đọc hai file đề/đáp án một lần rồi chạy cả tự kiểm và thăm dò bản làm sai."""
    compiled = compile_authoring(doc, exercise_code)
    if compiled.script is None:
        return DraftSelfCheck(False, issues=compiled.errors), {}
    try:
        starter_snapshot, solution_snapshot = read_self_check_snapshots(
            compiled.script, starter_path, solution_path
        )
    except FILE_ERRORS as exc:
        finding = Finding("error", "", f"Không đọc được file đề hoặc đáp án để tự kiểm: {exc}")
        return DraftSelfCheck(True, findings=(finding,)), {}
    report = draft_self_check_snapshots(doc, compiled, starter_snapshot, solution_snapshot)
    probes = probe_steps(compiled.script, changes_by_step, starter_snapshot, solution_snapshot)
    return report, probes
