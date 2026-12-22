"""Gợi ý bước chèn, xóa dòng/cột khi so file đề với đáp án, và trạng thái file đề sau các bước đó.

Xóa trước, từ dưới lên (dòng/cột chưa xóa giữ nguyên số), rồi chèn từ trên xuống theo vị trí trong đáp án,
cuối cùng ẩn/hiện. Làm xong thì bố cục trùng đáp án: thay đổi còn lại của trang tính so được theo địa chỉ và
gợi ý như bài thường. Ẩn/hiện phải là thao tác của quy trình: tự kiểm so bố cục cuối quy trình với đáp án.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from excel_core.address import cell_address, column_index, column_letter
from excel_core.diff import LAYOUT_KINDS, Change, ChangeKind, diff_workbooks
from excel_core.procedure import Operation, ProcedureError, apply_operation, with_sheet
from excel_core.script.operation_preview import OperationStep, preview_operation
from excel_core.snapshot import SnapshotMissingError, WorkbookSnapshot

type Json = dict[str, Any]

_DELETES = {ChangeKind.ROW_DELETED: "rows", ChangeKind.COL_DELETED: "cols"}
_INSERTS = {ChangeKind.ROW_INSERTED: "rows", ChangeKind.COL_INSERTED: "cols"}
_VISIBILITY = {ChangeKind.ROW_HIDDEN: "rows", ChangeKind.COL_HIDDEN: "cols"}


@dataclass(frozen=True)
class StructureStep:
    change: Change
    operation: Json
    checks: tuple[Json, ...]

    @property
    def action(self) -> str:
        return self.operation["action"]

    @property
    def inserting(self) -> bool:
        return self.action == "insert"

    @property
    def is_col(self) -> bool:
        return self.operation["axis"] == "cols"

    @property
    def count(self) -> int:
        return self.operation.get("count", 1) if self.inserting else len(self.operation["lines"])

    @property
    def target(self) -> str:
        """Các ô phải chọn trước khi bấm Insert/Delete: mỗi dòng (cột) một ô ở cột A (dòng 1)."""
        first = _index(self.operation["lines"][0], self.is_col)
        last = first + self.count - 1
        if self.is_col:
            return f"{cell_address(first, 1)}:{cell_address(last, 1)}"
        return f"{cell_address(1, first)}:{cell_address(1, last)}"

    @property
    def label(self) -> str:
        first = _index(self.operation["lines"][0], self.is_col)
        last = first + self.count - 1
        names = [column_letter(n) if self.is_col else str(n) for n in (first, last)]
        axis = "cột" if self.is_col else "dòng"
        return f"{axis} {names[0]}" if first == last else f"{axis} {names[0]} đến {names[1]}"


@dataclass(frozen=True)
class Structure:
    steps: tuple[StructureStep, ...]
    staged: WorkbookSnapshot  # file đề sau khi làm các bước


def _index(name: str, is_col: bool) -> int:
    return column_index(name) if is_col else int(name)


def _span(change: Change, is_col: bool) -> tuple[int, int]:
    first, _, last = (change.range or "").partition(":")
    return _index(first, is_col), _index(last or first, is_col)


def _lines(change: Change, axis: str) -> list[str]:
    first, last = _span(change, axis == "cols")
    return [column_letter(n) if axis == "cols" else str(n) for n in range(first, last + 1)]


def _operations(changes: Sequence[Change]) -> list[tuple[Change, Json]]:
    out: list[tuple[Change, Json]] = []
    deletes = [change for change in changes if change.kind in _DELETES]
    deletes.sort(key=lambda c: _span(c, _DELETES[c.kind] == "cols"), reverse=True)
    for change in deletes:
        axis = _DELETES[change.kind]
        out.append((change, {"action": "delete", "axis": axis, "lines": _lines(change, axis)}))
    inserts = [change for change in changes if change.kind in _INSERTS]
    inserts.sort(key=lambda c: _span(c, _INSERTS[c.kind] == "cols"))
    for change in inserts:
        axis = _INSERTS[change.kind]
        names = _lines(change, axis)
        count = {"count": len(names)} if len(names) > 1 else {}
        out.append((change, {"action": "insert", "axis": axis, "lines": names[:1], **count}))
    return out


def _apply(workbook: WorkbookSnapshot, sheet: str, operation: Json) -> WorkbookSnapshot:
    return with_sheet(workbook, apply_operation(workbook.sheet(sheet), Operation.from_json(operation)))


def structure_steps(
    sheet: str, changes: Sequence[Change], starter: WorkbookSnapshot, solution: WorkbookSnapshot
) -> Structure | None:
    """None: không mô phỏng được, hoặc có thao tác không tự kiểm được (giảng viên soạn tay)."""
    planned = _operations([change for change in changes if change.kind in LAYOUT_KINDS])
    out = []
    staged = starter
    try:
        for _, operation in planned:
            staged = _apply(staged, sheet, operation)
        for change in diff_workbooks(staged, solution).changes:
            if change.sheet == sheet and change.kind in _VISIBILITY:
                axis = _VISIBILITY[change.kind]
                action = "hide" if change.after == "ẩn" else "unhide"
                planned.append((change, {"action": action, "axis": axis, "lines": _lines(change, axis)}))
        steps = [OperationStep(sheet, operation) for _, operation in planned]
        staged = starter
        for index, (change, operation) in enumerate(planned):
            checks = preview_operation(starter, solution, steps, index).checks
            if not checks:
                return None
            out.append(StructureStep(change, operation, checks))
            staged = _apply(staged, sheet, operation)
        left = diff_workbooks(staged, solution).changes
    except ProcedureError, SnapshotMissingError:
        return None
    if any(change.sheet == sheet and change.kind in LAYOUT_KINDS for change in left):
        return None
    return Structure(tuple(out), staged)
