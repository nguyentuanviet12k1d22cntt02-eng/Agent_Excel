"""Gợi ý từ workbook và kiểm ánh xạ khi chuyển kịch bản, dùng dữ liệu của bài đích."""

from collections.abc import Iterator
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from excel_core.address import (
    MAX_COL,
    MAX_ROW,
    AddressError,
    CellRange,
    column_index,
    parse_area,
    parse_cols,
    parse_range,
    parse_rows,
)
from excel_core.authoring import FORMAT, authoring_schema_issues, compile_authoring
from excel_core.authoring.compile import block_at
from excel_core.authoring.suggest import suggest_steps_from_files
from excel_core.diff import LAYOUT_KINDS, Change, ChangeKind, diff_workbooks
from excel_core.diff.workbook_diff import read_pair
from excel_core.procedure import ProcedureError
from excel_core.readers import full_request, read_workbook
from excel_core.script import validate_script
from excel_core.script.operation_preview import OperationStep, from_a1, preview_operation
from excel_core.script.suggestions import suggest_checks
from tutor_backend.core.errors import InvalidError
from tutor_backend.models import Exercise
from tutor_backend.schemas.script_authoring import (
    AuthoringTransferPreview,
    AuthoringTransferRequest,
    OperationChange,
    OperationPreviewOut,
    OperationPreviewRequest,
    ScriptTransferPreview,
    ScriptTransferRequest,
    SkippedChange,
    StepSuggestion,
    StepSuggestions,
    SuggestedChange,
    TransferLocation,
    WorkbookChange,
    WorkbookLocation,
    WorkbookSuggestions,
)
from tutor_backend.services.script_draft_service import validate_draft_content
from tutor_backend.services.storage import FileStore
from tutor_backend.services.workbook_job import workbook_job

type Content = dict[str, Any]
CHANGE_PAGE_SIZE = 50
CELL_FIELDS = ("range", "data_range", "print_area", "rows", "cols", "same_as", "title_rows", "title_cols")


def _first_cells(check: Content) -> str | None:
    """Vùng khoanh của điều kiện trang in. Chỉ nhận địa chỉ ô: vùng in cả cột "B:I" thì lấy B1:I1."""
    if "print_area" not in check:
        return None
    area = parse_area(check["print_area"])
    last_row = 1 if area.height == MAX_ROW else area.max_row
    last_col = 1 if area.width == MAX_COL else area.max_col
    return str(CellRange(area.min_col, area.min_row, last_col, last_row))


def _touches(change: Change, area: CellRange | None) -> bool:
    """Thay đổi nằm trong vùng đang xét; thay đổi cấp trang tính (in trang, biểu đồ…) luôn được giữ."""
    if area is None or not change.range:
        return True
    try:
        return parse_area(change.range).intersects(area)
    except AddressError:
        return True


@workbook_job
def workbook_suggestions(
    store: FileStore,
    exercise: Exercise,
    *,
    sheet: str | None = None,
    offset: int = 0,
    cell_range: str | None = None,
) -> WorkbookSuggestions:
    """So sánh đề và đáp án; nếu chèn/xóa làm đổi tọa độ, giữ diff để giảng viên xét theo thứ tự.

    `cell_range` (cần kèm `sheet`) chỉ giữ thay đổi chạm vào vùng đó: dùng cho "Lấy từ đáp án" của Red Flag.
    """
    area = parse_range(cell_range) if cell_range else None
    starter_path = store.path(exercise.starter_file_path)
    solution_path = store.path(exercise.solution_file_path)
    starter, solution = read_pair(starter_path, solution_path)
    diff = diff_workbooks(starter, solution)
    moved_sheets = {change.sheet for change in diff if change.kind in LAYOUT_KINDS}
    rows = []
    matches = [
        (index, change)
        for index, change in enumerate(diff.changes)
        if (not sheet or sheet == change.sheet) and _touches(change, area)
    ]
    for index, change in matches[offset : offset + CHANGE_PAGE_SIZE]:
        checks = suggest_checks(change, starter, solution) if change.sheet not in moved_sheets else []
        candidate_range = next(
            (region for check in checks if (region := check.get("range") or _first_cells(check))),
            None,
        )
        target_range = candidate_range or change.range or "A1"
        if change.kind in {
            ChangeKind.ROW_HEIGHT,
            ChangeKind.ROW_HIDDEN,
            ChangeKind.ROW_INSERTED,
            ChangeKind.ROW_DELETED,
        }:
            first, _, last = target_range.partition(":")
            target_range = f"A{first}:A{last or first}"
        elif change.kind in {
            ChangeKind.COL_WIDTH,
            ChangeKind.COL_HIDDEN,
            ChangeKind.COL_INSERTED,
            ChangeKind.COL_DELETED,
        }:
            first, _, last = target_range.partition(":")
            target_range = f"{first}1:{last or first}1"
        rows.append(
            WorkbookChange(
                index=index,
                sheet=change.sheet,
                kind=change.kind,
                range=change.range,
                target_range=target_range,
                before=change.before[:250],
                after=change.after[:250],
                checks=checks,
            )
        )
    next_offset = offset + len(rows)
    return WorkbookSuggestions(
        total=len(matches),
        sheets=list(dict.fromkeys(change.sheet for change in diff)),
        next_offset=next_offset if next_offset < len(matches) else None,
        changes=rows,
    )


def _change_out(change: Change) -> dict[str, Any]:
    return {
        "sheet": change.sheet,
        "kind": change.kind,
        "range": change.range,
        "before": change.before[:250],
        "after": change.after[:250],
    }


@workbook_job
def step_suggestions(store: FileStore, exercise: Exercise) -> StepSuggestions:
    """Gợi ý bước của tài liệu soạn từ chỗ khác nhau giữa đề và đáp án (GĐ9 bước 9.3), không gọi LLM."""
    result = suggest_steps_from_files(
        store.path(exercise.starter_file_path), store.path(exercise.solution_file_path)
    )
    return StepSuggestions(
        total_changes=result.total_changes,
        steps=[
            StepSuggestion(
                sheet=item.sheet,
                task=item.task,
                title=item.step["title"],
                changes=[SuggestedChange(**_change_out(change)) for change in item.changes],
                step=item.step,
            )
            for item in result.steps
        ],
        skipped=[SkippedChange(**_change_out(item.change), reason=item.reason) for item in result.skipped],
        global_checks=list(result.global_checks),
    )


@workbook_job
def operation_preview(
    store: FileStore, exercise: Exercise, body: OperationPreviewRequest
) -> OperationPreviewOut:
    """Làm lần lượt các thao tác cấu trúc trên file đề tới thao tác đang soạn (GĐ4 bước 4.2): trạng thái sau
    thao tác và điều kiện đề xuất cho Red Flag. Thao tác không làm được thì 422 `operation_invalid`."""
    starter_path = store.path(exercise.starter_file_path)
    solution_path = store.path(exercise.solution_file_path)
    starter = read_workbook(starter_path, from_a1(full_request(starter_path)))
    solution = read_workbook(solution_path, from_a1(full_request(solution_path)))
    steps = [OperationStep(item.sheet, item.operation) for item in body.operations]
    try:
        result = preview_operation(starter, solution, steps, body.index)
    except (ProcedureError, ValueError, TypeError) as exc:
        raise InvalidError(str(exc), code="operation_invalid") from exc
    return OperationPreviewOut(
        sheet=result.sheet,
        operation=result.operation,
        changes=[
            OperationChange(kind=c.kind.value, range=c.range, before=c.before[:250], after=c.after[:250])
            for c in result.changes
        ],
        checks=list(result.checks),
    )


def _dimensions(path: Path) -> dict[str, str]:
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        return {sheet.title: sheet.calculate_dimension(force=True) for sheet in book.worksheets}
    finally:
        book.close()


def _sheet_fields(node: Any) -> Iterator[Content]:
    if isinstance(node, dict):
        if isinstance(node.get("sheet"), str):
            yield node
        for value in node.values():
            yield from _sheet_fields(value)
    elif isinstance(node, list):
        for item in node:
            yield from _sheet_fields(item)


@dataclass(frozen=True)
class _RangeUse:
    path: str
    node: Any
    key: str | int
    sheet: str
    scope: str = "either"
    address_type: str = "range"


def _ranges(node: Content, base: str, sheet: str, scope: str = "either") -> Iterator[_RangeUse]:
    sheet = node.get("sheet") or sheet
    for key in CELL_FIELDS:
        if key in node:
            address_type = key.removeprefix("title_")
            if key == "same_as":
                address_type = "rows" if node[key].isdigit() else "cols"
            yield _RangeUse(f"{base}/{key}", node, key, sheet, scope, address_type)
    if "axis" in node and "lines" in node:
        for i, _ in enumerate(node["lines"]):
            yield _RangeUse(f"{base}/lines/{i}", node["lines"], i, sheet, scope, node["axis"])
    expected = node.get("expected")
    if expected and expected["from"] == "range":
        yield from _ranges(expected, f"{base}/expected", sheet, scope)


def _range_uses(content: Content) -> Iterator[_RangeUse]:
    opening = content["exercise"]["sheet"]
    for i, check in enumerate(content.get("global_checks", [])):
        yield from _ranges(check, f"/global_checks/{i}", opening, "both")
    for i, step in enumerate(content["steps"]):
        base = f"/steps/{i}"
        cells = step["targets"]["cells"]
        primary = next((cell for cell in cells if cell["role"] == "target"), cells[0] if cells else {})
        guide_sheet = primary.get("sheet") or step["targets"].get("sheet") or opening
        for j, cell in enumerate(cells):
            yield from _ranges(cell, f"{base}/targets/cells/{j}", opening)
        for j, check in enumerate(step["checks"]):
            expected = check.get("expected", {})
            scope = "solution" if expected.get("from") == "solution" else "either"
            yield from _ranges(check, f"{base}/checks/{j}", opening, scope)
        for j, item in enumerate(step.get("guide", [])):
            yield from _ranges(item, f"{base}/guide/{j}", guide_sheet)
        if operation := step.get("operation"):
            yield from _ranges(operation, f"{base}/operation", guide_sheet)
        for j, hint in enumerate(step["hints"]):
            for k, mark in enumerate(hint.get("highlight", [])):
                if cell := mark.get("cells"):
                    yield from _ranges(cell, f"{base}/hints/{j}/highlight/{k}/cells", opening)
            for k, item in enumerate(hint.get("guide", [])):
                yield from _ranges(item, f"{base}/hints/{j}/guide/{k}", guide_sheet)


def _outside(address: str, key: str, bounds: list[str]) -> bool:
    if key == "rows":
        lines = parse_rows(address)
        return not any(lines.stop - 1 <= parse_range(bound).max_row for bound in bounds)
    if key == "cols":
        cols = parse_cols(address)
        return not any(column_index(cols[-1]) <= parse_range(bound).max_col for bound in bounds)
    area = parse_area(address) if key == "print_area" else parse_range(address)
    boxes = [parse_range(bound) for bound in bounds]
    if area.height == MAX_ROW:  # vùng in theo cả cột "B:I": chỉ so theo cột
        return not any(area.max_col <= box.max_col for box in boxes)
    if area.width == MAX_COL:
        return not any(area.max_row <= box.max_row for box in boxes)
    return not any(box.contains(area) for box in boxes)


def _location(use: _RangeUse, starter: dict[str, str], solution: dict[str, str]) -> WorkbookLocation:
    address = use.node[use.key]
    location = WorkbookLocation(path=use.path, sheet=use.sheet, range=address)
    before, after = starter.get(use.sheet), solution.get(use.sheet)
    if not (before or after):
        location.level, location.message = "error", "Trang tính không có trong hai workbook của bài đích."
    elif use.scope == "solution" and not after:
        location.level, location.message = (
            "error",
            "Điều kiện lấy kết quả từ trang tính không có trong file đáp án.",
        )
    elif use.scope == "both" and (not before or not after):
        location.level, location.message = "error", "Điều kiện toàn bài cần trang tính có trong cả hai file."
    elif address:
        bounds = [bound for bound in ([after] if use.scope == "solution" else [before, after]) if bound]
        try:
            outside = _outside(address, use.address_type, bounds)
        except AddressError:
            location.level, location.message = "error", "Địa chỉ vượt giới hạn Excel hoặc sai định dạng."
        else:
            if outside:
                location.level, location.message = (
                    "warning",
                    "Vùng nằm ngoài vùng dữ liệu đã dùng của workbook.",
                )
    return location


def _normalize_groups(content: Content) -> None:
    if "sheet_groups" not in content:
        return
    groups: list[Content] = []
    for group in content["sheet_groups"]:
        if groups and groups[-1]["sheet"] == group["sheet"]:
            groups[-1]["step_ids"].extend(group["step_ids"])
        else:
            groups.append(group)
    if len({group["sheet"] for group in groups}) < len(groups):
        content.pop("sheet_groups")
    else:
        content["sheet_groups"] = groups


def preview_transfer(
    store: FileStore, exercise: Exercise, body: ScriptTransferRequest
) -> ScriptTransferPreview:
    """Tạo bản xem trước độc lập, kiểm trang tính, vùng ô và liên kết nội bộ tại đúng trường."""
    validate_draft_content(body.content)
    content = deepcopy(body.content)
    source_code = content["exercise"]["id"]
    source_sheets = list(
        dict.fromkeys(
            [
                content["exercise"]["sheet"],
                *(node["sheet"] for node in _sheet_fields(content) if node["sheet"]),
            ]
        )
    )
    for node in _sheet_fields(content):
        node["sheet"] = body.sheet_map.get(node["sheet"], node["sheet"])
    if source_code != exercise.code:
        content["exercise"].update(id=exercise.code, title=exercise.title)
        content["revision"] = 1
        notes = content.get("meta", {}).get("notes")
        content["meta"] = {"origin": "teacher", **({"notes": notes} if notes else {})}
    if body.sheet_map:
        _normalize_groups(content)
    starter = _dimensions(store.path(exercise.starter_file_path))
    solution = _dimensions(store.path(exercise.solution_file_path))
    uses = list(_range_uses(content))
    for use in uses:
        if use.path in body.range_map:
            use.node[use.key] = body.range_map[use.path]
    validate_draft_content(content, exercise.code)
    locations = [_location(use, starter, solution) for use in uses]
    opening = content["exercise"]["sheet"]
    if opening not in starter:
        locations.insert(
            0,
            WorkbookLocation(
                path="/exercise/sheet",
                sheet=opening,
                level="error",
                message="Trang tính mở đầu phải có trong file đề của bài đích.",
            ),
        )
    for i, group in enumerate(content.get("sheet_groups", [])):
        sheet = group["sheet"]
        if sheet not in starter and sheet not in solution:
            locations.append(
                WorkbookLocation(
                    path=f"/sheet_groups/{i}/sheet",
                    sheet=sheet,
                    level="error",
                    message="Trang tính của nhóm không có trong workbook đích.",
                )
            )
    for i, step in enumerate(content["steps"]):
        for j, check in enumerate(step["checks"]):
            sheet = check.get("sheet")
            if (
                sheet
                and sheet not in starter
                and sheet not in solution
                and not any(key in check for key in CELL_FIELDS)
            ):
                locations.append(
                    WorkbookLocation(
                        path=f"/steps/{i}/checks/{j}/sheet",
                        sheet=sheet,
                        level="error",
                        message="Trang tính kiểm chứng không có trong workbook đích.",
                    )
                )
    validation = validate_script(content)
    return ScriptTransferPreview(
        content=content,
        source_code=source_code,
        source_sheets=source_sheets,
        starter_sheets=list(starter),
        solution_sheets=list(solution),
        locations=locations,
        reference_errors=[
            {"path": issue.path, "message": issue.message} for issue in validation.cross_reference_issues
        ],
    )


# ---------------------------------------------------------------- tài liệu soạn sang bài khác (GĐ9 bước 9.2)

_UNCHECKED = frozenset({"arguments"})  # tham số công thức: bộ biên dịch kiểm, có thể kèm $ và tên trang


def _own_sheet(node: Content) -> str | None:
    sheet = node.get("sheet")
    return sheet if isinstance(sheet, str) and sheet else None


def _doc_uses(doc: Content) -> Iterator[tuple[_RangeUse | None, str, Content, str]]:
    """Mọi địa chỉ ô trong tài liệu soạn kèm trang tính áp dụng (khối → nhóm → trang mặc định của bài), và
    mọi nút ghi trang tính mà không có địa chỉ (để kiểm trang tính có trong bài).

    Phần tử: (dùng địa chỉ hoặc None, vị trí, nút, trang tính).
    """

    def walk(
        node: Any, path: str, sheet: str, scope: str
    ) -> Iterator[tuple[_RangeUse | None, str, Content, str]]:
        if isinstance(node, list):
            for i, item in enumerate(node):
                yield from walk(item, f"{path}/{i}", sheet, scope)
            return
        if not isinstance(node, dict):
            return
        sheet = _own_sheet(node) or sheet
        expected = node.get("expected")
        here = "solution" if isinstance(expected, dict) and expected.get("from") == "solution" else scope
        has_address = any(isinstance(node.get(key), str) for key in CELL_FIELDS) or (
            "axis" in node and isinstance(node.get("lines"), list)
        )
        if has_address:
            for use in _ranges(node, path, sheet, here):
                yield use, use.path, node, use.sheet
        if node.get("kind") == "fill" and isinstance(node.get("from"), str):
            yield _RangeUse(f"{path}/from", node, "from", sheet, here), f"{path}/from", node, sheet
        if _own_sheet(node) and not has_address:
            yield None, f"{path}/sheet", node, sheet
        for key, value in node.items():
            if key not in _UNCHECKED and key != "expected" and isinstance(value, dict | list):
                yield from walk(value, f"{path}/{key}", sheet, scope)

    default = doc.get("exercise", {}).get("sheet") or ""
    for i, check in enumerate(doc.get("global_checks", [])):
        yield from walk(check, f"/global_checks/{i}", default, "both")
    for g, group in enumerate(doc.get("groups", [])):
        yield from walk(group, f"/groups/{g}", default, "either")


def _set_pointer(doc: Content, pointer: str, value: str) -> None:
    parts = [part.replace("~1", "/").replace("~0", "~") for part in pointer.split("/")[1:]]
    node: Any = doc
    try:
        for part in parts[:-1]:
            node = node[int(part)] if isinstance(node, list) else node[part]
        key: Any = int(parts[-1]) if isinstance(node, list) else parts[-1]
        if not parts or not isinstance(node[key], str):
            raise KeyError(pointer)
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise InvalidError(
            "Không sửa được chỗ này",
            code="transfer_path_invalid",
            errors=[{"path": f"/range_map{pointer}", "message": "không phải địa chỉ ô trong tài liệu soạn"}],
        ) from exc
    node[key] = value


def preview_authoring_transfer(
    store: FileStore, exercise: Exercise, body: AuthoringTransferRequest
) -> AuthoringTransferPreview:
    """Đổi trang tính (`sheet_map`), sửa từng địa chỉ (`range_map`), đặt tên bài theo bài này rồi rà mọi chỗ
    lệch với file đề, đáp án của bài; kèm kết quả biên dịch cho bài này. Không lưu gì."""
    content = deepcopy(body.content)
    if content.get("format") != FORMAT:
        raise InvalidError(
            "Chỉ nhận tài liệu soạn authoring/1 (file xuất từ trang soạn)",
            code="transfer_invalid",
            errors=[{"path": "/content/format", "message": f"phải là {FORMAT}"}],
        )
    if issues := authoring_schema_issues(content):
        errors = [{"path": f"/content{issue.path}", "message": issue.message} for issue in issues[:20]]
        raise InvalidError("Tài liệu soạn sai cấu trúc", code="transfer_invalid", errors=errors)
    source_sheets = list(dict.fromkeys(sheet for _, _, _, sheet in _doc_uses(content) if sheet))
    for node in _sheet_fields(content):
        node["sheet"] = body.sheet_map.get(node["sheet"], node["sheet"])
    for pointer, address in body.range_map.items():
        _set_pointer(content, pointer, address)
    content["exercise"]["title"] = exercise.title
    starter = _dimensions(store.path(exercise.starter_file_path))
    solution = _dimensions(store.path(exercise.solution_file_path))
    locations: list[TransferLocation] = []
    opening = content["exercise"].get("sheet")
    if opening and opening not in starter:
        locations.append(
            TransferLocation(
                path="/exercise/sheet",
                sheet=opening,
                level="error",
                message="Trang tính mở đầu phải có trong file đề của bài này.",
            )
        )
    for use, path, _, sheet in _doc_uses(content):
        if use is None:
            if sheet not in starter and sheet not in solution:
                message = "Trang tính không có trong hai workbook của bài này."
                locations.append(
                    TransferLocation(
                        path=path,
                        block_id=block_at(content, path),
                        sheet=sheet,
                        level="error",
                        message=message,
                    )
                )
            continue
        found = _location(use, starter, solution)
        if found.level and found.message:
            locations.append(
                TransferLocation(
                    path=found.path,
                    block_id=block_at(content, found.path),
                    sheet=found.sheet,
                    range=found.range,
                    level=found.level,
                    message=found.message,
                )
            )
    compiled = compile_authoring(content, exercise.code)
    return AuthoringTransferPreview(
        content=content,
        source_sheets=source_sheets,
        starter_sheets=list(starter),
        solution_sheets=list(solution),
        locations=locations,
        compiled_ok=compiled.ok,
        issues=[issue.to_dict() for issue in compiled.issues],
    )
