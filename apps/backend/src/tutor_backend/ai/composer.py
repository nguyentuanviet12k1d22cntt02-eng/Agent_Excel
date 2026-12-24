"""Luồng soạn bài bằng AI trọn gói dùng chung cho Web và bộ đo (GĐ3–GĐ4).

Tách hai pha để Backend giải phóng khóa đọc workbook (`@workbook_job`) trước khi chờ mạng AI:
1. `prepare_lesson`: đọc file đề/đáp án thành `SuggestionPlan` và gom câu đề (`assignment_lines`).
2. `run_composition`: AI lập dàn ý (`outline_lesson`) → code dựng bước và điều kiện (`plan.arrange`) →
   AI viết lời (`write_lesson`) → tự kiểm và tự sửa lời (`review_and_repair`).
`compose_lesson` nối liền hai pha kèm `draft_probe` cho bộ đo và các nơi chạy độc lập.
"""

import copy
import logging
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from excel_core.authoring import DraftSelfCheck, StepProbe, draft_probe
from excel_core.authoring.assignment_text import AssignmentLine, assignment_lines
from excel_core.authoring.suggest import (
    StepSuggestion,
    StepSuggestions,
    SuggestionPlan,
    plan_suggestions_from_files,
)
from excel_core.diff import Change
from excel_core.script.hint_text import mentioned_addresses
from tutor_backend.ai.llm_client import LLMClient, LLMOutputError
from tutor_backend.ai.outline import OutlineReport, outline_lesson
from tutor_backend.ai.review import ProbeFn, ProgressCallback, review_and_repair
from tutor_backend.ai.step_writer import (
    MAX_TITLE,
    DraftStep,
    LessonWriting,
    WriteReport,
    write_lesson,
)
from tutor_backend.ai.word_check import WordIssue, size_mismatch_doubt

type Json = dict[str, Any]

logger = logging.getLogger(__name__)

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
    """Thông tin bổ sung cho từng bước: câu đề căn cứ, điểm cần xem và cờ đã qua tự kiểm."""

    sources: tuple[AssignmentLine, ...] = ()
    doubts: tuple[str, ...] = ()
    reviewed: bool = False


@dataclass(frozen=True)
class OptionalStep:
    """Bước dựng sẵn cho mục AI cho là đề không yêu cầu, kèm lý do để giảng viên thêm lại."""

    suggestion: StepSuggestion
    reason: str


@dataclass
class Composition:
    """Kết quả soạn bài bằng AI gồm khung bước, lời đã viết, tự kiểm, nguồn và điểm cần xem."""

    plan_result: StepSuggestions
    steps: list[DraftStep]
    outline: OutlineReport
    writing: LessonWriting
    per_step: list[StepMeta]
    lesson_doubts: tuple[str, ...] = ()
    uncovered: tuple[tuple[AssignmentLine, str], ...] = ()
    optional: tuple[OptionalStep, ...] = ()
    self_check: DraftSelfCheck | None = None
    probes: dict[str, StepProbe] = field(default_factory=dict)
    word_issues: dict[str, tuple[WordIssue, ...]] = field(default_factory=dict)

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
    *,
    probe: ProbeFn | None = None,
) -> Composition:
    """Khâu 2–4 (`outline` → `write` → `check`): lập dàn ý, dựng bước, viết lời, tự kiểm và sửa lời."""
    plan = prepared.plan
    if not plan.items:
        return Composition(
            plan_result=plan.default(),
            steps=[],
            outline=OutlineReport(),
            writing=LessonWriting([], WriteReport()),
            per_step=[],
        )

    plan_result, outline_report, step_sources, outline_doubts, draft_items = _outline_and_arrange(
        client, prepared, progress
    )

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

    reviewed = review_and_repair(
        client,
        prepared.title,
        prepared.prompt_text,
        prepared.sheet,
        plan_result,
        writing,
        outline_doubts,
        plan.starter,
        plan.solution,
        probe=probe,
        progress=progress,
    )

    per_step = [
        StepMeta(sources=sources, doubts=review.doubts, reviewed=review.reviewed)
        for sources, review in zip(step_sources, reviewed.step_reviews, strict=True)
    ]
    line_by_id = {line.id: line for line in prepared.lines}
    uncovered = tuple(
        (line_by_id[src_id], reason)
        for src_id, reason in outline_report.no_trace.items()
        if src_id in line_by_id
    )
    optional = _build_optional_steps(plan, outline_report.not_asked)
    return Composition(
        plan_result=plan_result,
        steps=reviewed.steps,
        outline=outline_report,
        writing=writing,
        per_step=per_step,
        lesson_doubts=reviewed.lesson_doubts,
        uncovered=uncovered,
        optional=optional,
        self_check=reviewed.self_check,
        probes=reviewed.probes,
        word_issues=reviewed.word_issues,
    )


def compose_lesson(
    client: LLMClient,
    title: str,
    prompt_text: str | None,
    sheet: str,
    starter_path: Path,
    solution_path: Path,
    progress: ProgressCallback | None = None,
    *,
    exercise_code: str = "bai-soan",
    probe: ProbeFn | None = None,
) -> Composition:
    """Soạn bài trọn gói: đọc file (`read`), dàn ý (`outline`), viết lời (`write`), tự kiểm (`check`)."""
    if progress is not None:
        progress("read", 0, 1)
    prepared = prepare_lesson(title, prompt_text, sheet, starter_path, solution_path)
    effective_probe = probe or (
        lambda doc, changes: draft_probe(doc, exercise_code, changes, starter_path, solution_path)
    )
    return run_composition(
        client,
        prepared,
        progress=progress,
        probe=effective_probe,
    )


def _outline_and_arrange(
    client: LLMClient,
    prepared: PreparedLesson,
    progress: ProgressCallback | None,
) -> tuple[
    StepSuggestions,
    OutlineReport,
    list[tuple[AssignmentLine, ...]],
    list[tuple[str, ...]],
    list[DraftStep],
]:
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
        step_sources = [() for _ in plan_result.steps]
        outline_doubts = [() for _ in plan_result.steps]
        draft_items = [
            DraftStep(s.sheet, s.task.value, copy.deepcopy(s.step), [_change_dict(c) for c in s.changes])
            for s in plan_result.steps
        ]
        return plan_result, outline_report, step_sources, outline_doubts, draft_items

    skip_reasons = {
        item_id: f"Đề không yêu cầu: {reason}" for item_id, reason in outline_report.not_asked.items()
    }
    arranged = plan.arrange([list(step.items) for step in outline_steps], skip_reasons=skip_reasons)
    plan_result = arranged.suggestions
    group_counts = Counter(arranged.group_of)
    line_by_id = {line.id: line for line in prepared.lines}

    step_sources: list[tuple[AssignmentLine, ...]] = []
    outline_doubts: list[tuple[str, ...]] = []
    draft_items: list[DraftStep] = []
    for suggestion, group_idx in zip(plan_result.steps, arranged.group_of, strict=True):
        outline_step = outline_steps[group_idx]
        sources = tuple(line_by_id[src] for src in outline_step.sources if src in line_by_id)
        doubts = tuple(outline_report.doubts.get(group_idx, ()))
        step_sources.append(sources)

        step_dict = copy.deepcopy(suggestion.step)
        # Tên có địa chỉ ô thì bỏ: khâu viết lời giữ tên này khi tên AI viết không dùng được
        named = outline_step.title.strip() and not mentioned_addresses(outline_step.title)
        if group_counts[group_idx] == 1 and named:
            step_dict["title"] = outline_step.title.strip()[:MAX_TITLE]
        item = DraftStep(
            sheet=suggestion.sheet,
            task=suggestion.task.value,
            step=step_dict,
            changes=[_change_dict(c) for c in suggestion.changes],
            sources=tuple(line.text for line in sources),
        )
        size_doubt = size_mismatch_doubt(item)
        outline_doubts.append((*doubts, size_doubt) if size_doubt else doubts)
        draft_items.append(item)
    return plan_result, outline_report, step_sources, outline_doubts, draft_items


def _build_optional_steps(plan: SuggestionPlan, not_asked: Mapping[str, str]) -> tuple[OptionalStep, ...]:
    """Dựng bước gợi ý cho từng mục trong `not_asked` (không gọi AI); lỗi thì bỏ qua và ghi log."""
    out: list[OptionalStep] = []
    for item_id, reason in not_asked.items():
        try:
            arranged = plan.arrange([[item_id]])
        except Exception:
            logger.exception("Không dựng được bước tùy chọn cho mục %s", item_id)
            continue
        for built in arranged.suggestions.steps:
            out.append(OptionalStep(suggestion=built, reason=reason))
    return tuple(out)


def _change_dict(change: Change) -> Json:
    return {
        "sheet": change.sheet,
        "kind": change.kind.value,
        "range": change.range,
        "before": change.before,
        "after": change.after,
    }
