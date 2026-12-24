"""Luồng soạn bài bằng AI trọn gói dùng chung cho Web và bộ đo (GĐ3 khâu 1–3).

Tách hai pha để Backend giải phóng khóa đọc workbook (`@workbook_job`) trước khi chờ mạng AI:
1. `prepare_lesson`: đọc file đề/đáp án thành `SuggestionPlan` và gom câu đề (`assignment_lines`).
2. `run_composition`: AI lập dàn ý (`outline_lesson`) → code dựng bước và điều kiện (`plan.arrange`) →
   AI viết lời (`write_lesson`) bám theo câu đề của từng bước.
`compose_lesson` nối liền hai pha cho bộ đo và các nơi chạy độc lập.
"""

import copy
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from excel_core.authoring.assignment_text import AssignmentLine, assignment_lines
from excel_core.authoring.suggest import (
    StepSuggestions,
    SuggestionPlan,
    plan_suggestions_from_files,
)
from excel_core.diff import Change
from excel_core.script.hint_text import mentioned_addresses
from tutor_backend.ai.llm_client import LLMClient, LLMOutputError
from tutor_backend.ai.outline import OutlineReport, outline_lesson
from tutor_backend.ai.step_writer import (
    MAX_TITLE,
    DraftStep,
    LessonWriting,
    WriteReport,
    write_lesson,
)

type Json = dict[str, Any]
type ProgressCallback = Callable[[str, int, int], None]

OUTLINE_FALLBACK_NOTE = "AI chưa chia được bước theo đề, dùng thứ tự gợi ý."


@dataclass(frozen=True)
class PreparedLesson:
    """Dữ liệu đã đọc từ file đề và file đáp án, không còn giữ workbook openpyxl trong bộ nhớ."""

    title: str
    prompt_text: str | None
    sheet: str
    plan: SuggestionPlan
    lines: tuple[AssignmentLine, ...]


@dataclass(frozen=True)
class StepMeta:
    """Thông tin bổ sung cho từng bước sau khâu lập dàn ý: câu đề làm căn cứ và điểm cần xem."""

    sources: tuple[AssignmentLine, ...] = ()
    doubts: tuple[str, ...] = ()


@dataclass
class Composition:
    """Kết quả soạn bài bằng AI gồm khung bước, lời đã viết, báo cáo hai khâu và nguồn từng bước."""

    plan_result: StepSuggestions
    steps: list[DraftStep]
    outline: OutlineReport
    writing: LessonWriting
    per_step: list[StepMeta]

    @property
    def calls(self) -> int:
        return self.outline.calls + self.writing.calls

    @property
    def duration_ms(self) -> int:
        return self.outline.duration_ms + self.writing.duration_ms

    @property
    def prompt_tokens(self) -> int:
        return self.outline.prompt_tokens + self.writing.prompt_tokens

    @property
    def completion_tokens(self) -> int:
        return self.outline.completion_tokens + self.writing.completion_tokens


def prepare_lesson(
    title: str,
    prompt_text: str | None,
    sheet: str,
    starter_path: Path,
    solution_path: Path,
) -> PreparedLesson:
    """Khâu 1 (`read`): gom thay đổi giữa đề/đáp án và trích danh sách câu đề từ file đề."""
    plan = plan_suggestions_from_files(starter_path, solution_path)
    lines = assignment_lines(starter_path, prompt_text)
    return PreparedLesson(
        title=title,
        prompt_text=prompt_text,
        sheet=sheet,
        plan=plan,
        lines=lines,
    )


def run_composition(
    client: LLMClient,
    prepared: PreparedLesson,
    progress: ProgressCallback | None = None,
) -> Composition:
    """Khâu 2–3 (`outline` → `write`): lập dàn ý theo câu đề, dựng bước tất định rồi viết lời."""
    plan = prepared.plan
    if not plan.items:
        return Composition(
            plan_result=plan.default(),
            steps=[],
            outline=OutlineReport(),
            writing=LessonWriting([], WriteReport()),
            per_step=[],
        )

    plan_result, outline_report, per_step, draft_items = _outline_and_arrange(client, prepared, progress)

    def on_chunk(done: int, total: int) -> None:
        if progress is not None:
            progress("write", done, total)

    writing = (
        write_lesson(
            client,
            prepared.title,
            prepared.prompt_text,
            prepared.sheet,
            draft_items,
            on_chunk=on_chunk,
        )
        if draft_items
        else LessonWriting([], WriteReport())
    )
    return Composition(
        plan_result=plan_result,
        steps=writing.steps,
        outline=outline_report,
        writing=writing,
        per_step=per_step,
    )


def compose_lesson(
    client: LLMClient,
    title: str,
    prompt_text: str | None,
    sheet: str,
    starter_path: Path,
    solution_path: Path,
    progress: ProgressCallback | None = None,
) -> Composition:
    """Soạn bài trọn gói: đọc file (`read`) → lập dàn ý (`outline`) → viết lời (`write`)."""
    if progress is not None:
        progress("read", 0, 1)
    prepared = prepare_lesson(title, prompt_text, sheet, starter_path, solution_path)
    return run_composition(client, prepared, progress=progress)


def _outline_and_arrange(
    client: LLMClient,
    prepared: PreparedLesson,
    progress: ProgressCallback | None,
) -> tuple[StepSuggestions, OutlineReport, list[StepMeta], list[DraftStep]]:
    plan = prepared.plan
    if prepared.lines and progress is not None:
        progress("outline", 0, 1)
    try:
        outline_steps, outline_report = outline_lesson(
            client, prepared.title, prepared.sheet, plan, prepared.lines
        )
    except LLMOutputError as exc:
        outline_report = OutlineReport(
            notes=[OUTLINE_FALLBACK_NOTE],
            calls=2,
            duration_ms=exc.duration_ms,
            prompt_tokens=exc.prompt_tokens,
            completion_tokens=exc.completion_tokens,
        )
        plan_result = plan.default()
        per_step = [StepMeta() for _ in plan_result.steps]
        draft_items = [
            DraftStep(s.sheet, s.task.value, copy.deepcopy(s.step), [_change_dict(c) for c in s.changes])
            for s in plan_result.steps
        ]
        return plan_result, outline_report, per_step, draft_items

    arranged = plan.arrange([list(step.items) for step in outline_steps])
    plan_result = arranged.suggestions
    group_counts = Counter(arranged.group_of)
    line_by_id = {line.id: line for line in prepared.lines}

    per_step: list[StepMeta] = []
    draft_items: list[DraftStep] = []
    for suggestion, group_idx in zip(plan_result.steps, arranged.group_of, strict=True):
        outline_step = outline_steps[group_idx]
        step_sources = tuple(line_by_id[src] for src in outline_step.sources if src in line_by_id)
        step_doubts = tuple(outline_report.doubts.get(group_idx, ()))
        meta = StepMeta(sources=step_sources, doubts=step_doubts)
        per_step.append(meta)

        step_dict = copy.deepcopy(suggestion.step)
        # Tên có địa chỉ ô thì bỏ: khâu viết lời giữ tên này khi tên AI viết không dùng được
        named = outline_step.title.strip() and not mentioned_addresses(outline_step.title)
        if group_counts[group_idx] == 1 and named:
            step_dict["title"] = outline_step.title.strip()[:MAX_TITLE]
        draft_items.append(
            DraftStep(
                sheet=suggestion.sheet,
                task=suggestion.task.value,
                step=step_dict,
                changes=[_change_dict(c) for c in suggestion.changes],
                sources=tuple(line.text for line in step_sources),
            )
        )
    return plan_result, outline_report, per_step, draft_items


def _change_dict(change: Change) -> Json:
    return {
        "sheet": change.sheet,
        "kind": change.kind.value,
        "range": change.range,
        "before": change.before,
        "after": change.after,
    }
