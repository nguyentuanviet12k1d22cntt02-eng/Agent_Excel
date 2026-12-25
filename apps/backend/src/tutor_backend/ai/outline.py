"""AI đọc câu đề và danh sách thay đổi có mã để lập dàn ý các bước thực hành (GĐ3 khâu 2).

AI chỉ được chọn trong danh sách mã `c1`, `c2`… của `SuggestionPlan` và trích mã câu đề `d1`, `d2`… của
`assignment_lines`. Câu trả lời có lỗi (mã lạ, trùng, bỏ sót, bước rỗng) được gọi lại tối đa một lần kèm
danh sách lỗi; phần còn lệch do code tự sửa để kết quả cuối luôn đưa được vào `plan.arrange`.
"""

import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from excel_core.address import AddressError, cell_address, parse_range
from excel_core.authoring.assignment_text import AssignmentLine
from excel_core.authoring.suggest_plan import PlanItem, SuggestionPlan, Task
from excel_core.authoring.table_header import header_row
from excel_core.diff import Change
from excel_core.snapshot import WorkbookSnapshot
from tutor_backend.ai.llm_client import LLMClient, LLMOutputError
from tutor_backend.ai.prompts import load_prompt
from tutor_backend.ai.step_writer import TASK_NAMES, strip_r1c1

type Json = dict[str, Any]

logger = logging.getLogger(__name__)

SCHEMA_NAME = "outline"
MAX_VALUE = 80
MAX_ITEM_CHANGES = 5
MAX_COLUMN_HEADER = 40
MAX_TITLE = 80

# Chỉ những loại việc phụ này mới cho phép AI loại vào `not_asked`
SKIPPABLE_TASKS = frozenset({Task.TYPE, Task.FORMAT, Task.LAYOUT, Task.PAGE, Task.FREEZE, Task.FILTER})
NO_SOURCE_DOUBT = "Không thấy câu đề nào yêu cầu bước này."
MISSING_ITEM_DOUBT = "AI bỏ sót mục này khi chia bước, hệ thống đã tự thêm lại."

SYSTEM_PROMPT = load_prompt("outline")

RESPONSE_SCHEMA: Json = {
    "type": "object",
    "additionalProperties": False,
    "required": ["steps", "not_asked", "no_trace"],
    "properties": {
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["title", "items", "sources"],
                "properties": {
                    "title": {"type": "string"},
                    "items": {"type": "array", "items": {"type": "string"}},
                    "sources": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "not_asked": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["item", "reason"],
                "properties": {
                    "item": {"type": "string"},
                    "reason": {"type": "string"},
                },
            },
        },
        "no_trace": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["source", "reason"],
                "properties": {
                    "source": {"type": "string"},
                    "reason": {"type": "string"},
                },
            },
        },
    },
}


@dataclass(frozen=True)
class OutlineStep:
    """Một bước trong dàn ý: tên bước, mã các mục công việc (`c…`) và mã câu đề làm căn cứ (`d…`)."""

    title: str
    items: tuple[str, ...]
    sources: tuple[str, ...] = ()


@dataclass
class OutlineReport:
    """Báo cáo khâu lập dàn ý: ghi chú sửa lỗi, chỗ cần xem, mục bỏ qua, câu chưa có dấu vết và số đo AI."""

    notes: list[str] = field(default_factory=list)
    doubts: dict[int, list[str]] = field(default_factory=dict)
    not_asked: dict[str, str] = field(default_factory=dict)
    no_trace: dict[str, str] = field(default_factory=dict)
    groups: tuple[tuple[str, ...], ...] = ()  # mã mục của từng bước trong dàn ý đã sửa
    calls: int = 0
    duration_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0


def outline_lesson(
    client: LLMClient,
    title: str,
    default_sheet: str,
    plan: SuggestionPlan,
    lines: Sequence[AssignmentLine],
) -> tuple[list[OutlineStep], OutlineReport]:
    """Nhờ AI chia bước theo câu đề `lines` từ `plan`; kết quả cuối luôn hợp lệ với `plan.arrange`.

    - `lines` rỗng: không gọi AI, trả thứ tự mặc định của `plan.default()`.
    - Câu trả lời có lỗi cấu trúc/mã hoặc `LLMOutputError` ở lần đầu: thử lại đúng một lần.
    - Lỗi `LLMError` khác (mạng, khóa, hạn mức): ném lên ngay.
    """
    report = OutlineReport()
    if not plan.items:
        return [], report
    if not lines:
        return _default_outline(plan), report

    prompt = outline_prompt(title, default_sheet, plan, lines)
    valid_ids = {item.id for item in plan.items}
    answer = _ask_with_retry(client, prompt, valid_ids, report)
    steps = _repair(answer, plan, lines, report)
    report.groups = tuple(step.items for step in steps)
    return steps, report


def _default_outline(plan: SuggestionPlan) -> list[OutlineStep]:
    """Dàn ý mặc định ứng với từng bước của `plan.default()`, dùng khi đề không có câu chữ nào."""
    default_titles = [step.step.get("title", "") for step in plan.default().steps]
    groups = plan.default_groups()
    return [
        OutlineStep(
            title=default_titles[idx] if idx < len(default_titles) else "",
            items=group,
            sources=(),
        )
        for idx, group in enumerate(groups)
    ]


def outline_prompt(
    title: str, default_sheet: str, plan: SuggestionPlan, lines: Sequence[AssignmentLine]
) -> str:
    """Tạo chuỗi nhắc JSON (khóa tiếng Việt) gồm câu đề và danh sách mục thay đổi theo thứ tự mặc định."""
    payload = {
        "bai": title,
        "de_bai": [{"ma": line.id, "trang": line.sheet, "chu": line.text} for line in lines],
        "viec": [_item_brief(item, default_sheet, plan) for item in plan.items],
    }
    return "Hãy lập dàn ý các bước thực hành dựa vào de_bai và viec dưới đây:\n" + json.dumps(
        payload, ensure_ascii=False, indent=1
    )


def _item_brief(item: PlanItem, default_sheet: str, plan: SuggestionPlan) -> Json:
    sheet = item.sheet or default_sheet
    if item.replacement is not None:
        rep = item.replacement
        base: Json = {
            "ma": item.id,
            "trang": sheet,
            "loai": "tìm và thay thế",
            "vung": rep.area,
            "thay_the": f"{rep.old} → {rep.new}",
        }
    else:
        base = {
            "ma": item.id,
            "trang": sheet,
            "loai": TASK_NAMES.get(item.task.value, item.task.value),
        }
        if len(item.changes) == 1:
            change = item.changes[0]
            base["vung"] = change.range or ""
            base["truoc"] = _clip_value(strip_r1c1(change.before))
            base["sau"] = _clip_value(strip_r1c1(change.after))
        elif item.changes:
            ranges = list(dict.fromkeys(c.range for c in item.changes if c.range))
            base["vung"] = ", ".join(ranges[:MAX_ITEM_CHANGES])
            if item.task == Task.FORMULA:  # cùng một công thức ở nhiều vùng: chỉ cần một ví dụ
                base["sau"] = _clip_value(strip_r1c1(item.changes[0].after))
            else:
                base["thay_doi"] = [_change_brief(c) for c in item.changes[:MAX_ITEM_CHANGES]]
            base["so_thay_doi"] = len(item.changes)
        else:
            base["vung"] = ""
    column = _column_name(item, plan.starter) or _column_name(item, plan.solution)
    if column:
        base["cot"] = column
    return base


def _change_brief(change: Change) -> Json:
    return {
        "vung": change.range or "",
        "truoc": _clip_value(strip_r1c1(change.before)),
        "sau": _clip_value(strip_r1c1(change.after)),
    }


def _clip_value(text: str) -> str:
    return text if len(text) <= MAX_VALUE else text[:MAX_VALUE] + "…"


def _column_name(item: PlanItem, workbook: WorkbookSnapshot) -> str:
    """Lấy tiêu đề cột của mục từ snapshot (nếu đọc được gọn gàng), kể cả khi vùng nằm giữa bảng."""
    if not item.sheet or item.sheet not in workbook.sheets or not item.changes:
        return ""
    address = item.replacement.area if item.replacement is not None else item.changes[0].range
    if not address:
        return ""
    try:
        area = parse_range(address)
    except AddressError:
        return ""
    if area.min_row < 2:
        return ""
    sheet = workbook.sheets[item.sheet]
    names: list[str] = []
    row = header_row(sheet, area)
    for col in range(area.min_col, area.max_col + 1):
        value = sheet.cell(cell_address(col, row)).value
        if not isinstance(value, str) or not value.strip():
            return ""
        header = " ".join(value.strip().splitlines()[0].split()).rstrip(":").strip()
        if not header or len(header) > MAX_COLUMN_HEADER:
            return ""
        names.append(header)
    return ", ".join(dict.fromkeys(names))


def _ask_once(client: LLMClient, prompt: str, report: OutlineReport) -> Any:
    report.calls += 1
    try:
        response = client.complete_json(SYSTEM_PROMPT, prompt, RESPONSE_SCHEMA, SCHEMA_NAME)
    except LLMOutputError as exc:
        report.duration_ms += exc.duration_ms
        report.prompt_tokens += exc.prompt_tokens
        report.completion_tokens += exc.completion_tokens
        raise
    report.duration_ms += response.duration_ms
    report.prompt_tokens += response.prompt_tokens
    report.completion_tokens += response.completion_tokens
    return response.data


def _ask_with_retry(client: LLMClient, prompt: str, valid_ids: set[str], report: OutlineReport) -> Any:
    """Gọi AI lần 1; nếu hỏng định dạng hoặc có lỗi kiểm tra thì gọi lại đúng một lần."""
    try:
        first = _ask_once(client, prompt, report)
    except LLMOutputError as exc:
        logger.warning("AI lập dàn ý trả lời hỏng (lần 1): %s", exc)
        try:
            return _ask_once(client, prompt, report)
        except LLMOutputError as second_exc:
            raise LLMOutputError(
                str(second_exc),
                prompt_tokens=report.prompt_tokens,
                completion_tokens=report.completion_tokens,
                duration_ms=report.duration_ms,
            ) from second_exc

    first_errors = _validate_answer(first, valid_ids)
    if not first_errors:
        return first

    retry_prompt = _retry_prompt(prompt, first, first_errors)
    try:
        second = _ask_once(client, retry_prompt, report)
    except LLMOutputError as exc:
        logger.warning("AI lập dàn ý trả lời hỏng ở lần sửa lại: %s", exc)
        return first

    second_errors = _validate_answer(second, valid_ids)
    return second if len(second_errors) <= len(first_errors) else first


def _retry_prompt(original_prompt: str, previous_answer: Any, errors: list[str]) -> str:
    bullet_errors = "\n".join(f"- {err}" for err in errors)
    previous = json.dumps(previous_answer, ensure_ascii=False, indent=1)
    return (
        f"{original_prompt}\n\n"
        f"Câu trả lời trước của bạn còn lỗi, hãy sửa lại toàn bộ JSON:\n{bullet_errors}\n\n"
        f"Câu trả lời trước:\n{previous}"
    )


def _validate_answer(answer: Any, valid_ids: set[str]) -> list[str]:
    """Kiểm mã lạ, mã trùng, mã bị bỏ sót và bước rỗng; trả danh sách lỗi cụ thể."""
    if not isinstance(answer, dict):
        return ["Câu trả lời phải là một đối tượng JSON."]
    steps = answer.get("steps")
    not_asked = answer.get("not_asked")
    if not isinstance(steps, list) or not isinstance(not_asked, list):
        return ["Thiếu danh sách steps hoặc not_asked."]

    errors: list[str] = []
    seen_in_steps: set[str] = set()
    seen_all: set[str] = set()

    for idx, step in enumerate(steps, start=1):
        if not isinstance(step, dict) or not isinstance(step.get("items"), list):
            errors.append(f"Bước {idx} sai cấu trúc hoặc thiếu danh sách items.")
            continue
        items = step["items"]
        if not items:
            errors.append(f"Bước {idx} đang rỗng (không có mã mục nào).")
            continue
        for item_id in items:
            if not isinstance(item_id, str) or item_id not in valid_ids:
                errors.append(f"Bước {idx} chứa mã lạ {item_id!r}.")
            elif item_id in seen_all:
                errors.append(f"Mã {item_id!r} bị dùng trùng ở bước {idx}.")
            else:
                seen_in_steps.add(item_id)
                seen_all.add(item_id)

    for entry in not_asked:
        if not isinstance(entry, dict) or not isinstance(entry.get("item"), str):
            errors.append("Một phần tử trong not_asked thiếu mã item.")
            continue
        item_id = entry["item"]
        if item_id not in valid_ids:
            errors.append(f"not_asked chứa mã lạ {item_id!r}.")
        elif item_id in seen_in_steps:
            errors.append(f"Mã {item_id!r} vừa nằm trong steps vừa nằm trong not_asked.")
        elif item_id in seen_all:
            errors.append(f"Mã {item_id!r} xuất hiện trùng trong not_asked.")
        else:
            seen_all.add(item_id)

    missing = sorted(valid_ids - seen_all)
    if missing:
        errors.append(f"Còn bỏ sót mã mục: {', '.join(missing)}.")
    return errors


@dataclass
class _DraftGroup:
    title: str
    items: list[str]
    sources: list[str]
    doubts: list[str] = field(default_factory=list)


def _default_item_titles(plan: SuggestionPlan) -> dict[str, str]:
    """Ánh xạ mỗi mã mục sang tên bước mặc định của nó (dùng khi code phải chèn lại mục bị sót)."""
    by_change: dict[Change, str] = {}
    for step in plan.default().steps:
        title = str(step.step.get("title") or "")
        for change in step.changes:
            by_change.setdefault(change, title)
    out: dict[str, str] = {}
    for item in plan.items:
        fallback = TASK_NAMES.get(item.task.value, item.task.value).capitalize()
        out[item.id] = next((by_change[c] for c in item.changes if c in by_change), fallback)
    return out


def _repair(
    answer: Any, plan: SuggestionPlan, lines: Sequence[AssignmentLine], report: OutlineReport
) -> list[OutlineStep]:
    """Sửa lỗi còn sót của AI, áp chốt chặn `not_asked` và ghi `doubts` cho các bước cần xem."""
    by_id = {item.id: item for item in plan.items}
    valid_lines = {line.id for line in lines}
    raw_steps = answer.get("steps") if isinstance(answer, dict) else []
    raw_not_asked = answer.get("not_asked") if isinstance(answer, dict) else []
    if not isinstance(raw_steps, list):
        raw_steps = []
    if not isinstance(raw_not_asked, list):
        raw_not_asked = []

    groups: list[_DraftGroup] = []
    seen: set[str] = set()
    unknown_count = 0
    duplicate_count = 0

    for raw in raw_steps:
        if not isinstance(raw, dict):
            continue
        cleaned_items: list[str] = []
        for item_id in raw.get("items") if isinstance(raw.get("items"), list) else ():
            if not isinstance(item_id, str) or item_id not in by_id:
                unknown_count += 1
                continue
            if item_id in seen:
                duplicate_count += 1
                continue
            seen.add(item_id)
            cleaned_items.append(item_id)
        if not cleaned_items:
            continue
        raw_sources = raw.get("sources") if isinstance(raw.get("sources"), list) else ()
        cleaned_sources = list(
            dict.fromkeys(src for src in raw_sources if isinstance(src, str) and src in valid_lines)
        )
        title = " ".join(str(raw.get("title") or "").split())[:MAX_TITLE]
        groups.append(_DraftGroup(title=title, items=cleaned_items, sources=cleaned_sources))

    blocked_reasons: dict[str, str] = {}
    for entry in raw_not_asked:
        if not isinstance(entry, dict) or not isinstance(entry.get("item"), str):
            continue
        item_id = entry["item"]
        if item_id not in by_id:
            unknown_count += 1
            continue
        if item_id in seen:
            duplicate_count += 1
            continue
        seen.add(item_id)
        reason = " ".join(str(entry.get("reason") or "").split()) or "Đề không yêu cầu"
        if by_id[item_id].task in SKIPPABLE_TASKS:
            report.not_asked[item_id] = reason
        else:
            blocked_reasons[item_id] = reason

    if unknown_count:
        report.notes.append(f"Đã bỏ {unknown_count} mã mục lạ do AI sinh ra.")
    if duplicate_count:
        report.notes.append(f"Đã bỏ {duplicate_count} mã mục bị AI lặp lại.")

    # Khôi phục mục bị sót và mục bị chặn không cho bỏ vào đúng vị trí tương đối theo thứ tự mặc định
    default_titles = _default_item_titles(plan)
    ordered_ids = [item.id for item in plan.items]
    restored = 0
    for idx, item_id in enumerate(ordered_ids):
        if item_id in report.not_asked or any(item_id in group.items for group in groups):
            continue
        restored += 1
        doubt = (
            f"AI cho rằng đề không yêu cầu việc này: {blocked_reasons[item_id]}"
            if item_id in blocked_reasons
            else MISSING_ITEM_DOUBT
        )
        insert_at = _insertion_index(groups, ordered_ids[:idx])
        groups.insert(
            insert_at,
            _DraftGroup(title=default_titles[item_id], items=[item_id], sources=[], doubts=[doubt]),
        )

    if restored:
        report.notes.append(f"Đã tự thêm lại {restored} mục bị bỏ sót hoặc không được phép bỏ.")

    out: list[OutlineStep] = []
    used_sources: set[str] = set()
    for idx, group in enumerate(groups):
        if lines and not group.sources:
            group.doubts.append(NO_SOURCE_DOUBT)
        if group.doubts:
            report.doubts[idx] = list(dict.fromkeys(group.doubts))
        used_sources.update(group.sources)
        out.append(OutlineStep(title=group.title, items=tuple(group.items), sources=tuple(group.sources)))

    raw_no_trace = answer.get("no_trace") if isinstance(answer, dict) else []
    if isinstance(raw_no_trace, list):
        for entry in raw_no_trace:
            if not isinstance(entry, dict) or not isinstance(entry.get("source"), str):
                continue
            source_id = entry["source"]
            if source_id not in valid_lines or source_id in used_sources or source_id in report.no_trace:
                continue
            reason = (
                " ".join(str(entry.get("reason") or "").split())
                or "Không thấy thay đổi tương ứng giữa đề và lời giải"
            )
            report.no_trace[source_id] = reason
    return out


def _insertion_index(groups: list[_DraftGroup], preceding_ids: list[str]) -> int:
    """Vị trí ngay sau bước chứa mục liền trước theo thứ tự mặc định (0 nếu chưa có mục nào đứng trước)."""
    for prev_id in reversed(preceding_ids):
        for pos, group in enumerate(groups):
            if prev_id in group.items:
                return pos + 1
    return 0
