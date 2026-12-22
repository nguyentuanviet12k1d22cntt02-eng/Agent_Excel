"""Xem trước một thao tác cấu trúc khi soạn thủ công (GĐ4 bước 4.2).

Giảng viên ghi các thao tác (ẩn, hiện, chèn, xóa, đổi kích thước) theo đề; trình soạn cần biết trạng thái
mong đợi sau thao tác đang soạn và đề xuất Red Flag kiểm đúng trạng thái đó. Làm lần lượt mọi thao tác trước
nó trên file đề (`excel_core.procedure`), so trạng thái trước/sau thao tác, rồi đề xuất điều kiện:

- ẩn/hiện: `row_col_hidden` từng cột/dòng;
- đổi kích thước: `row_col_size` theo số đo (thiếu số đo thì lấy theo đáp án, như tự kiểm);
- chèn/xóa: `value_equals` chữ ở ô tiêu đề bị dời chỗ ("Đơn vị" nằm ở G4 sau khi chèn).

Chỉ giữ điều kiện đạt trên trạng thái sau và trượt trên trạng thái trước (như `suggest_checks`).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from excel_core.address import CellRange, cell_address, parse_cell, parse_range
from excel_core.checks import CheckContext, CheckStatus, run_check
from excel_core.diff import Change, diff_workbooks
from excel_core.procedure import (
    Operation,
    ProcedureError,
    apply_operation,
    check_operation,
    resolve_sizes,
    with_sheet,
)
from excel_core.script.schema import valid_step_check
from excel_core.snapshot import (
    RangeRequest,
    ReadRequest,
    SheetNotFoundError,
    SnapshotMissingError,
    WorkbookSnapshot,
)

type Check = dict[str, Any]

MAX_MOVED_CHECKS = 4  # chèn/xóa: kiểm vài tiêu đề bị dời là đủ nhận ra làm đúng chỗ
ACTION_NAMES = {"hide": "ẩn", "unhide": "hiện", "insert": "chèn", "delete": "xóa", "resize": "đổi kích thước"}


def from_a1(request: ReadRequest) -> ReadRequest:
    """Mở rộng mọi vùng đọc về A1: điều kiện dòng/cột đọc ô đầu của dòng/cột (E1, A3), thao tác chèn/xóa
    dời cả phần bảng nằm trước vùng đang dùng. Dùng với `full_request` của file đề và đáp án."""
    ranges = []
    for read in request.ranges:
        box = parse_range(read.range)
        ranges.append(RangeRequest(read.sheet, str(CellRange(1, 1, box.max_col, box.max_row)), read.groups))
    return ReadRequest(tuple(ranges), request.sheets)


@dataclass(frozen=True)
class OperationStep:
    sheet: str
    operation: Mapping[str, Any]


@dataclass(frozen=True)
class OperationPreview:
    sheet: str
    operation: dict[str, Any]  # đã điền kích thước còn thiếu theo đáp án
    changes: tuple[Change, ...]  # trạng thái trước → sau trên trang tính của thao tác
    checks: tuple[Check, ...]


def preview_operation(
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
    steps: Sequence[OperationStep],
    index: int,
) -> OperationPreview:
    """`steps`: mọi thao tác cấu trúc của bài theo thứ tự; xem trước thao tác thứ `index`.

    Ném ProcedureError khi thao tác không làm được trên trạng thái lúc đó."""
    if not 0 <= index < len(steps):
        raise ProcedureError("Không có thao tác cần xem trước")
    try:
        ops = [Operation.from_json(step.operation) for step in steps]
    except (ValueError, TypeError) as exc:
        raise ProcedureError(str(exc)) from exc
    ops = _resolved(ops, steps, solution, index)
    current = starter
    for number, (step, op) in enumerate(zip(steps[: index + 1], ops, strict=False), start=1):
        try:
            page = current.sheet(step.sheet)
            check_operation(page, op)
            after = with_sheet(current, apply_operation(page, op))
        except (SheetNotFoundError, SnapshotMissingError) as exc:
            raise ProcedureError(f"Thao tác {number}: {exc}") from exc
        except ProcedureError as exc:
            raise ProcedureError(f"Thao tác {number}: {exc}") from exc
        if number == index + 1:
            sheet = step.sheet
            changes = tuple(c for c in diff_workbooks(current, after).changes if c.sheet == sheet)
            checks = tuple(_verified(operation_checks(current, after, sheet, op), current, after, sheet))
            return OperationPreview(sheet, op.to_json(), changes, checks)
        current = after
    raise ProcedureError("Không có thao tác cần xem trước")  # pragma: no cover


def _resolved(
    ops: list[Operation], steps: Sequence[OperationStep], solution: WorkbookSnapshot, index: int
) -> list[Operation]:
    """Điền kích thước còn thiếu theo đáp án (dời qua các thao tác sau trên cùng trang tính). Thao tác sau
    thao tác đang xem không suy được số đo thì để nguyên: không chặn việc xem trước thao tác phía trước."""
    resolved = list(ops)
    for k, op in enumerate(ops):
        if op.action != "resize" or all(line in op.sizes for line in op.lines):
            continue
        later = [ops[j] for j in range(k + 1, len(ops)) if steps[j].sheet == steps[k].sheet]
        try:
            resolved[k] = resolve_sizes([op, *later], solution.sheet(steps[k].sheet))[0]
        except (ProcedureError, SheetNotFoundError, SnapshotMissingError) as exc:
            if k <= index:
                raise ProcedureError(f"Thao tác {k + 1}: {str(exc).removeprefix('Thao tác 1: ')}") from exc
    return resolved


def operation_checks(
    before: WorkbookSnapshot, after: WorkbookSnapshot, sheet: str, op: Operation
) -> list[Check]:
    """Điều kiện đề xuất cho trạng thái sau thao tác (chưa lọc)."""
    axis = op.axis
    names = [op.name(n) for n in op.lines]
    if op.action in ("hide", "unhide"):
        hidden = op.action == "hide"
        word = "ẩn" if hidden else "hiện"
        return [
            {
                "type": "row_col_hidden",
                axis: name,
                "hidden": hidden,
                "description": f"{_axis_word(op)} {name} đang {word}.",
            }
            for name in names
        ]
    if op.action == "resize":
        return [
            {
                "type": "row_col_size",
                axis: name,
                "equals": round(op.sizes[line], 2),
                "description": f"{_axis_word(op)} {name} {_size_word(op)} {_number(op.sizes[line])}.",
            }
            for line, name in zip(op.lines, names, strict=True)
            if line in op.sizes
        ]
    return _moved_label_checks(before, after, sheet, op)


def _moved_label_checks(
    before: WorkbookSnapshot, after: WorkbookSnapshot, sheet: str, op: Operation
) -> list[Check]:
    """Chèn/xóa: chữ ở ô đầu tiên của mỗi cột (dòng) bị dời, gần chỗ thao tác nhất trước. Phần bị dời không có
    chữ nào (xóa dòng giữa bảng, bên dưới chỉ còn số thứ tự) thì kiểm số."""
    return _moved_cells(before, sheet, op, str) or _moved_cells(before, sheet, op, (int, float))


def _moved_cells(
    before: WorkbookSnapshot, sheet: str, op: Operation, kind: type | tuple[type, ...]
) -> list[Check]:
    page = before.sheet(sheet)
    # dòng/cột cũ → (vị trí trong dòng/cột, địa chỉ mới, nội dung)
    first_text: dict[int, tuple[int, str, str | float]] = {}
    for address, cell in page.cells.items():
        value = cell.value.strip() if isinstance(cell.value, str) else cell.value
        if not isinstance(value, kind) or isinstance(value, bool) or value == "":
            continue
        col, row = parse_cell(address)
        line, across = (col, row) if op.is_col else (row, col)
        moved = op.map_line(line)
        if moved is None or moved == line:
            continue
        new = cell_address(moved, row) if op.is_col else cell_address(col, moved)
        if line not in first_text or across < first_text[line][0]:
            first_text[line] = (across, new, value)
    anchor = op.lines[0]
    word = ACTION_NAMES[op.action]
    checks = []
    for line in sorted(first_text, key=lambda n: (abs(n - anchor), n))[:MAX_MOVED_CHECKS]:
        _, address, text = first_text[line]
        shown = text if isinstance(text, str) else _number(text)
        checks.append(
            {
                "type": "value_equals",
                "range": address,
                "expected": {"from": "literal", "value": text},
                "description": f"“{shown[:60]}” nằm đúng chỗ sau khi {word} ({address}).",
            }
        )
    return sorted(checks, key=lambda check: parse_cell(check["range"]))


def _verified(
    checks: list[Check], before: WorkbookSnapshot, after: WorkbookSnapshot, sheet: str
) -> list[Check]:
    kept = []
    for candidate in checks:
        check = {**candidate, "sheet": sheet}
        if not valid_step_check(check):
            continue
        try:
            was = run_check(check, CheckContext(before, sheet, before, after))
            now = run_check(check, CheckContext(after, sheet, before, after))
        except SnapshotMissingError:
            continue
        if now.passed and was.status == CheckStatus.FAILED:
            kept.append(check)
    return kept


def _number(value: float) -> str:
    return f"{value:g}".replace(".", ",")


def _size_word(op: Operation) -> str:
    return "rộng" if op.is_col else "cao"


def _axis_word(op: Operation) -> str:
    return "Cột" if op.is_col else "Dòng"


__all__ = [
    "OperationPreview",
    "OperationStep",
    "from_a1",
    "operation_checks",
    "preview_operation",
]
