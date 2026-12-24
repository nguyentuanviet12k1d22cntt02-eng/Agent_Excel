"""Tự kiểm kịch bản AI soạn và vòng tự sửa lời viết (GĐ4).

Sau khi `step_writer` viết lời, module này:
1. Dựng tài liệu soạn authoring/1 giữ nguyên thứ tự bước (`build_authoring_doc`).
2. Gọi hàm `probe` (tự kiểm 3 tầng + thử bài cố ý làm sai) đúng một lần, không giữ khóa workbook lúc gọi AI.
3. Soát lời bằng `word_issues`; chỉ gửi lại các bước có lỗi kèm `loi_can_sua` cho AI sửa (tối đa 2 vòng, dừng
   sớm khi hết lỗi), chỉ nhận bản sửa khi ít lỗi hơn, lỗi dịch vụ AI thì giữ bản đang có.
4. Gom nghi ngờ của từng bước theo đúng thứ tự ưu tiên để gán `reviewed` và `lesson_doubts`.
"""

import logging
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from excel_core.authoring import CheckState, DraftSelfCheck, StepProbe
from excel_core.authoring.suggest import StepSuggestions
from excel_core.diff import Change
from excel_core.script.hint_text import workbook_numbers
from excel_core.snapshot import WorkbookSnapshot
from tutor_backend.ai.llm_client import LLMClient, LLMError, LLMOutputError
from tutor_backend.ai.step_writer import DraftStep, LessonWriting, write_lesson
from tutor_backend.ai.word_check import WordIssue, word_issues

type Json = dict[str, Any]
type ProgressCallback = Callable[[str, int, int], None]
type ProbeFn = Callable[
    [Json, Mapping[str, Sequence[Change]]],
    tuple[DraftSelfCheck, dict[str, StepProbe]],
]

logger = logging.getLogger(__name__)

MAX_REPAIR_ROUNDS = 2
PROBE_ERROR_DOUBT = "Chưa tự kiểm được bài này."
NEEDS_EXCEL_DOUBT = "Chỉ kiểm được khi chạy thử trên Desktop"
KEPT_DOUBT = "AI chưa viết được trọn lời bước này, còn dùng lời gợi ý của phần mềm."
REPAIR_ERROR_NOTE = "Không tự sửa được lời do lỗi dịch vụ AI, giữ bản đã viết."


@dataclass(frozen=True)
class StepReview:
    """Kết quả tự kiểm của một bước: danh sách điểm cần giảng viên xem và cờ đã kiểm sạch."""

    doubts: tuple[str, ...] = ()
    reviewed: bool = False


@dataclass
class ReviewOutcome:
    """Kết quả trọn vẹn của khâu tự kiểm và tự sửa lời."""

    steps: list[DraftStep]
    step_reviews: list[StepReview]
    lesson_doubts: tuple[str, ...] = ()
    self_check: DraftSelfCheck | None = None
    probes: dict[str, StepProbe] = field(default_factory=dict)
    word_issues: dict[str, tuple[WordIssue, ...]] = field(default_factory=dict)


def build_authoring_doc(title: str, sheet: str, base: StepSuggestions, steps: Sequence[DraftStep]) -> Json:
    """Dựng tài liệu soạn như `StepSuggestions.doc(keep_order=True)`, thay bước bằng bản đã có lời AI."""
    doc = base.doc(title, sheet, keep_order=True)
    written = {item.step["id"]: item.step for item in steps}
    for group in doc["groups"]:
        group["steps"] = [written[step["id"]] for step in group["steps"]]
    return doc


def summarize_doubts(
    doc: Json,
    step_ids: Sequence[str],
    outline_doubts: Sequence[Sequence[str]],
    self_check_report: DraftSelfCheck | None,
    probes: Mapping[str, StepProbe],
    issues_by_step: Mapping[str, Sequence[WordIssue]],
    *,
    kept: Collection[str] = (),
    probe_failed: bool = False,
) -> tuple[list[StepReview], tuple[str, ...]]:
    """Gom nghi ngờ cho từng bước theo thứ tự chuẩn và các nhận xét chung của cả bài."""
    path_to_step = {
        f"/groups/{g}/steps/{s}": str(step["id"])
        for g, group in enumerate(doc.get("groups", ()))
        for s, step in enumerate(group.get("steps", ()))
    }

    lesson_doubts: list[str] = []
    if probe_failed:
        lesson_doubts.append(PROBE_ERROR_DOUBT)
    if self_check_report is not None:
        if not self_check_report.compiled:
            lesson_doubts.extend(issue.message for issue in self_check_report.issues)
        for res in self_check_report.results:
            if res.step_id is None and res.state in (CheckState.FAILED, CheckState.NO_DATA):
                lesson_doubts.append(res.message)
        for finding in self_check_report.findings:
            if not finding.path or finding.path not in path_to_step:
                lesson_doubts.append(finding.message)

    reviews: list[StepReview] = []
    for idx, step_id in enumerate(step_ids):
        doubts: list[str] = []
        # 1. Nghi ngờ của khâu lập dàn ý
        if idx < len(outline_doubts):
            doubts.extend(outline_doubts[idx])
        # 2. Lỗi tự kiểm của bước (results failed/no_data, findings mức error của bước)
        needs_excel = False
        if self_check_report is not None:
            for res in self_check_report.results:
                if res.step_id != step_id:
                    continue
                if res.state in (CheckState.FAILED, CheckState.NO_DATA):
                    doubts.append(res.message)
                elif res.state == CheckState.NEEDS_EXCEL:
                    needs_excel = True
            for finding in self_check_report.findings:
                if path_to_step.get(finding.path) == step_id and finding.level == "error":
                    doubts.append(finding.message)
        # 3. Bản sai bị lọt
        if step_probe := probes.get(step_id):
            for missed in step_probe.missed:
                doubts.append(f"Điều kiện chấm chưa bắt được: {missed.label}")
        # 4. Lỗi lời còn lại
        for issue in issues_by_step.get(step_id, ()):
            doubts.append(issue.message)
        if step_id in kept:
            doubts.append(KEPT_DOUBT)
        # 5. Điều kiện chỉ kiểm được trên Desktop
        if needs_excel:
            doubts.append(NEEDS_EXCEL_DOUBT)

        unique_doubts = tuple(dict.fromkeys(doubts))
        reviewed = not unique_doubts and self_check_report is not None and self_check_report.compiled
        reviews.append(StepReview(doubts=unique_doubts, reviewed=reviewed))

    return reviews, tuple(dict.fromkeys(lesson_doubts))


def review_and_repair(
    client: LLMClient,
    title: str,
    prompt_text: str | None,
    sheet: str,
    plan_result: StepSuggestions,
    writing: LessonWriting,
    outline_doubts: Sequence[Sequence[str]],
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
    *,
    probe: ProbeFn | None = None,
    progress: ProgressCallback | None = None,
) -> ReviewOutcome:
    """Chạy tự kiểm một lần rồi sửa lời các bước còn `WordIssue` (tối đa 2 vòng)."""
    current_steps = list(writing.steps)
    if not current_steps:
        return ReviewOutcome(steps=[], step_reviews=[])

    doc = build_authoring_doc(title, sheet, plan_result, current_steps)
    changes_by_step = {item.step["id"]: item.changes for item in plan_result.steps}

    self_check_report: DraftSelfCheck | None = None
    probes: dict[str, StepProbe] = {}
    probe_failed = False
    if progress is not None:
        progress("check", 0, MAX_REPAIR_ROUNDS)
    if probe is not None:
        try:
            self_check_report, probes = probe(doc, changes_by_step)
        except Exception:
            logger.exception("Lỗi không lường trước khi tự kiểm bài %s", title)
            probe_failed = True

    pool = workbook_numbers(starter, solution)
    issues_by_step = word_issues(current_steps, pool)

    for round_num in range(1, MAX_REPAIR_ROUNDS + 1):
        bad_indices = [idx for idx, item in enumerate(current_steps) if issues_by_step.get(item.step["id"])]
        if not bad_indices:
            break
        if progress is not None:
            progress("check", round_num, MAX_REPAIR_ROUNDS)
        to_fix = [
            DraftStep(
                sheet=current_steps[idx].sheet,
                task=current_steps[idx].task,
                step=current_steps[idx].step,
                changes=current_steps[idx].changes,
                sources=current_steps[idx].sources,
                issues=tuple(issue.message for issue in issues_by_step[current_steps[idx].step["id"]]),
            )
            for idx in bad_indices
        ]
        try:
            repaired = write_lesson(client, title, prompt_text, sheet, to_fix, full_outline=current_steps)
        except LLMError as exc:
            logger.warning("Vòng sửa lời %d gặp lỗi dịch vụ AI: %s", round_num, exc)
            if isinstance(exc, LLMOutputError):
                writing.duration_ms += exc.duration_ms
                writing.prompt_tokens += exc.prompt_tokens
                writing.completion_tokens += exc.completion_tokens
            writing.report.notes.append(REPAIR_ERROR_NOTE)
            break

        writing.calls += repaired.calls
        writing.duration_ms += repaired.duration_ms
        writing.prompt_tokens += repaired.prompt_tokens
        writing.completion_tokens += repaired.completion_tokens

        before_round = list(current_steps)
        trial = list(current_steps)
        for idx, new_item in zip(bad_indices, repaired.steps, strict=True):
            trial[idx] = new_item
        trial_issues = word_issues(trial, pool)

        accepted: list[int] = []
        for idx in bad_indices:
            step_id = current_steps[idx].step["id"]
            if len(trial_issues.get(step_id, ())) < len(issues_by_step.get(step_id, ())):
                current_steps[idx] = trial[idx]
                accepted.append(idx)
                if step_id not in repaired.report.kept:
                    writing.report.kept.discard(step_id)

        if accepted and len(accepted) < len(bad_indices):
            rechecked = word_issues(current_steps, pool)
            for idx in accepted:
                step_id = current_steps[idx].step["id"]
                if len(rechecked.get(step_id, ())) >= len(issues_by_step.get(step_id, ())):
                    current_steps[idx] = before_round[idx]

        issues_by_step = word_issues(current_steps, pool)

    writing.steps = current_steps
    final_doc = build_authoring_doc(title, sheet, plan_result, current_steps)
    step_reviews, lesson_doubts = summarize_doubts(
        final_doc,
        [item.step["id"] for item in current_steps],
        outline_doubts,
        self_check_report,
        probes,
        issues_by_step,
        kept=writing.report.kept,
        probe_failed=probe_failed,
    )
    return ReviewOutcome(
        steps=current_steps,
        step_reviews=step_reviews,
        lesson_doubts=lesson_doubts,
        self_check=self_check_report,
        probes=probes,
        word_issues=issues_by_step,
    )
