"""Dời địa chỉ của điều kiện theo các thao tác chèn, xóa dòng/cột ở những bước sau.

Điều kiện của một bước ghi địa chỉ theo bố cục **lúc làm bước đó**. Bước sau chèn hay xóa dòng thì ô đã làm
nằm ở chỗ khác trong file làm xong (và trong đáp án): tiêu đề in đậm ở B17:H18,
sau khi xóa dòng 15 là B16:H17.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from excel_core.address import (
    MAX_COL,
    CellRange,
    area_text,
    column_index,
    column_letter,
    parse_area,
    parse_cols,
    parse_range,
    parse_rows,
)
from excel_core.procedure import Operation, move_range
from excel_core.snapshot import same_sheet

type Script = Mapping[str, Any]

RENAMED = "tên vùng còn được sửa hoặc xóa ở bước sau, chỉ chấm được ngay lúc làm bước này"
MOVED_AWAY = "ô của điều kiện bị xóa hoặc đổi chỗ ở bước sau, chỉ chấm được ngay lúc làm bước này"
# Tham số còn chứa địa chỉ khác (đối số công thức, công thức R1C1…) hoặc so với file đề cùng địa chỉ
_NOT_MOVABLE = frozenset({"formula_arguments", "formula_matches_r1c1", "data_unchanged", "visible_rows"})


def renamed_later(script: Script, index: int, check: Mapping[str, Any]) -> bool:
    """Bước sau còn đặt lại, sửa hay xóa chính tên vùng này: điều kiện chỉ đúng ngay lúc làm bước `index`."""
    if check["type"] != "defined_name":
        return False
    name = str(check["name"]).casefold()
    return any(
        other["type"] == "defined_name" and str(other["name"]).casefold() == name
        for step in script["steps"][index + 1 :]
        for other in step["checks"]
    )


def step_sheet(step: Mapping[str, Any], default_sheet: str) -> str:
    """Lấy trang tính của vùng thao tác chính, giống cách Desktop chọn trang khi vào bước."""
    cells = step["targets"]["cells"]
    if not cells:
        return step["targets"].get("sheet") or default_sheet  # bước chỉ dùng nút lệnh (in…)
    primary = next((cell for cell in cells if cell["role"] == "target"), cells[0])
    return primary.get("sheet") or default_sheet


def moves_between(script: Script, first: int, last: int, sheet: str) -> list[Operation]:
    """Các thao tác chèn, xóa trên trang `sheet` ở những bước có vị trí trong [first, last)."""
    default_sheet = script["exercise"]["sheet"]
    return [
        Operation.from_json(step["operation"])
        for step in script["steps"][first:last]
        if step.get("operation", {}).get("action") in ("insert", "delete")
        and same_sheet(step_sheet(step, default_sheet), sheet)
    ]


def _moved_lines(operations: Sequence[Operation], text: str, *, is_col: bool) -> str | None:
    if is_col:
        names = parse_cols(text)
        moved = move_range(operations, CellRange(column_index(names[0]), 1, column_index(names[-1]), 1))
        first, last = (moved.min_col, moved.max_col) if moved else (0, 0)
    else:
        rows = parse_rows(text)
        moved = move_range(operations, CellRange(1, rows.start, 1, rows.stop - 1))
        first, last = (moved.min_row, moved.max_row) if moved else (0, 0)
    if moved is None:
        return None
    start, end = (column_letter(first), column_letter(last)) if is_col else (str(first), str(last))
    return start if start == end and ":" not in text else f"{start}:{end}"


def _moved_area(operations: Sequence[Operation], text: str) -> str | None:
    """Vùng in sau khi dời; vùng theo cả cột "B:I" chỉ dời theo cột, theo cả dòng chỉ dời theo dòng."""
    area = parse_area(text)
    if area_text(area) != str(area):
        return _moved_lines(
            operations, text.replace("$", ""), is_col=area.min_row == 1 and area.width < MAX_COL
        )
    moved = move_range(operations, area)
    return str(moved) if moved else None


def relocate_check(check: Mapping[str, Any], operations: Sequence[Operation]) -> dict[str, Any] | None:
    """Điều kiện với địa chỉ sau khi làm thêm `operations`; None: không dời được (ô bị xóa, địa chỉ lồng)."""
    if not operations:
        return dict(check)
    moved = dict(check)
    if "range" in check:
        rng = move_range(operations, parse_range(check["range"]))
        if rng is None:
            return None
        moved["range"] = str(rng)
    if "source" in check and "source_sheet" not in check:  # nguồn của PivotTable nằm cùng trang
        source = move_range(operations, parse_range(check["source"]))
        if source is None:
            return None
        moved["source"] = str(source)
    if "print_area" in check:
        area = _moved_area(operations, str(check["print_area"]))
        if area is None:
            return None
        moved["print_area"] = area
    for key in ("rows", "cols", "title_rows", "title_cols"):
        if key in check:
            lines = _moved_lines(operations, check[key], is_col=key.endswith("cols"))
            if lines is None:
                return None
            moved[key] = lines
    if "same_as" in check:
        lines = _moved_lines(operations, str(check["same_as"]), is_col="cols" in check)
        if lines is None:
            return None
        moved["same_as"] = int(lines) if isinstance(check["same_as"], int) else lines
    for key, is_col in (("frozen_rows", False), ("frozen_cols", True)):
        # Excel dời đường cố định khung theo dòng, cột chèn/xóa phía trên, bên trái nó
        if check.get(key):
            box = CellRange(1, 1, check[key], 1) if is_col else CellRange(1, 1, 1, check[key])
            kept = move_range(operations, box)
            if kept is None:
                return None
            moved[key] = kept.max_col if is_col else kept.max_row
    changed = moved != dict(check)
    if changed and check["type"] in _NOT_MOVABLE:
        return None
    return moved
