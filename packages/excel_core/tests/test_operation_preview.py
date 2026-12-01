"""Xem trước thao tác cấu trúc khi soạn thủ công (GĐ4 bước 4.2), trên bộ mẫu b01 (kiểu bài 06)."""

from functools import cache
from pathlib import Path

import pytest

from excel_core.procedure import Operation, ProcedureError, simulate, structure_changes
from excel_core.readers import full_request, read_workbook
from excel_core.script.operation_preview import OperationStep, from_a1, preview_operation
from excel_core.snapshot import WorkbookSnapshot

FOLDER = Path(__file__).parent / "fixtures" / "quy-trinh" / "b01"
SHEET = "Bài tập"
OPERATIONS = [
    {"action": "unhide", "axis": "cols", "lines": ["E"]},
    {"action": "insert", "axis": "cols", "lines": ["H"]},
    {"action": "hide", "axis": "cols", "lines": ["H"]},
    {"action": "resize", "axis": "cols", "lines": ["I", "J"]},  # số đo lấy theo đáp án
    {"action": "unhide", "axis": "cols", "lines": ["H"]},
    {"action": "delete", "axis": "cols", "lines": ["D", "E", "H"]},
]
STEPS = [OperationStep(SHEET, operation) for operation in OPERATIONS]


@cache
def book(name: str) -> WorkbookSnapshot:
    path = FOLDER / f"{name}.xlsx"
    return read_workbook(path, from_a1(full_request(path)))


def preview(index: int, steps: list[OperationStep] = STEPS):
    return preview_operation(book("de"), book("dap-an"), steps, index)


def test_simulating_all_six_operations_reaches_the_excel_answer():
    ops = [Operation.from_json(op) for op in OPERATIONS[:3]] + [
        Operation.from_json({**OPERATIONS[3], "sizes": preview(3).operation["sizes"]}),
        *(Operation.from_json(op) for op in OPERATIONS[4:]),
    ]
    final = simulate(book("de"), SHEET, ops)[-1]
    assert structure_changes(final, book("dap-an"), SHEET) == []


@pytest.mark.parametrize(
    ("index", "descriptions"),
    [
        (0, ["Cột E đang hiện."]),
        (2, ["Cột H đang ẩn."]),
        (3, ["Cột I rộng 14,92.", "Cột J rộng 14,92."]),
        (4, ["Cột H đang hiện."]),
        (
            5,
            [
                "“Nhóm” nằm đúng chỗ sau khi xóa (D4).",
                "“Đơn vị” nằm đúng chỗ sau khi xóa (E4).",
                "“Số lượng” nằm đúng chỗ sau khi xóa (F4).",
                "“Đơn giá” nằm đúng chỗ sau khi xóa (G4).",
            ],
        ),
    ],
)
def test_suggested_checks_follow_the_state_after_the_operation(index, descriptions):
    result = preview(index)
    assert [check["description"] for check in result.checks] == descriptions
    assert all(check["sheet"] == SHEET for check in result.checks)


def test_insert_checks_headers_moved_right_of_the_new_column():
    result = preview(1)
    assert [(c["range"], c["expected"]["value"]) for c in result.checks] == [
        ("I4", "Số lượng"),
        ("J4", "Đơn giá"),
        ("K4", "Thành tiền"),
    ]
    assert [(change.kind.value, change.range) for change in result.changes] == [("col_inserted", "H:H")]


def test_resize_without_sizes_takes_them_from_the_solution():
    assert preview(3).operation == {
        "action": "resize",
        "axis": "cols",
        "lines": ["I", "J"],
        "sizes": {"I": 14.92, "J": 14.92},
    }


def test_meaningless_operation_is_reported_with_its_number():
    steps = [OperationStep(SHEET, {"action": "unhide", "axis": "cols", "lines": ["F"]})]
    with pytest.raises(ProcedureError, match="Thao tác 1: Cột F đang không ẩn"):
        preview(0, steps)
    with pytest.raises(ProcedureError, match="Thao tác 1"):
        preview(0, [OperationStep("Không có", OPERATIONS[0])])
