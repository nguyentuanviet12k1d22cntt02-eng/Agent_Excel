"""Tác tử sinh kịch bản (T5.5): phân tích bài → LLM chia bước, viết lời → dựng kịch bản → tự kiểm 3 tầng →
còn lỗi thì gửi lỗi cho LLM sửa, tối đa `max_attempts` lần (kien-truc.md mục 5).

Kết quả không đạt sau số lần cho phép vẫn được trả về (lưu bản nháp kèm báo cáo) để giảng viên sửa tiếp:
NFR-13 chặn ở bước gửi duyệt/phát hành, không chặn ở bước sinh.
"""

import json
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from itertools import batched
from pathlib import Path
from typing import Any

from excel_core.script import self_check_files, validate_script
from tutor_backend.ai.exercise_analysis import ChangeItem, ExerciseAnalysis
from tutor_backend.ai.llm_client import LLMClient, LLMError, LLMOutputError
from tutor_backend.ai.plan import MAX_STEPS, Plan, PlanFormatError, parse_plan, plan_issues, plan_schema
from tutor_backend.ai.procedure import extract_procedure, wants_procedure
from tutor_backend.ai.prompts import render
from tutor_backend.ai.rag import Passage
from tutor_backend.ai.ribbon_catalog import catalog_text
from tutor_backend.ai.script_builder import ExerciseInfo, build_script

logger = logging.getLogger(__name__)

MAX_PASSAGE_CHARS = 700
PLAN_SCHEMA_NAME = "tutor_script_plan"
MAX_CHANGES = 80  # số mục thay đổi tối đa của một bài
MAX_BATCH_CHANGES = 8
MAX_PREVIOUS_PLAN_CHARS = 12000


@dataclass
class GenerationOutcome:
    script: dict[str, Any] | None
    report: dict[str, Any] | None  # SelfCheckReport (openapi.yaml) + phần "generation"
    attempts: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    llm_ms: int = 0
    remaining_issues: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.script is not None and not self.remaining_issues


@dataclass
class PlanningBatch:
    sheet: str
    schema: dict[str, Any]
    request: str
    user: str
    previous: Any = None
    plan: Plan | None = None

    def retry(self, issues: list[str]) -> None:
        self.user = _repair_request(self.previous, issues, self.request)
        self.plan = None


def _passage_ids(passages: Sequence[Passage]) -> dict[str, Passage]:
    return {f"ref_{i}": p for i, p in enumerate(passages, start=1)}


def _change_lines(analysis: ExerciseAnalysis) -> str:
    lines = []
    for change in analysis.changes:
        sources = "; ".join(label for _, label in change.sources) or "-"
        codes = change.codes()
        where = change.label if change.sheet == analysis.sheet else f"{change.label} (sheet {change.sheet})"
        if change.context:
            where += f" ({change.context})"
        lines.append(f"{change.id} | {where} | {change.description} | {sources} | {', '.join(codes)}")
    return "\n".join(lines)


def build_request(analysis: ExerciseAnalysis, info: ExerciseInfo, passages: dict[str, Passage]) -> str:
    passage_text = "\n".join(
        f"[{ref}] {p.heading}: {' '.join(p.content.split())[:MAX_PASSAGE_CHARS]}"
        for ref, p in passages.items()
    )
    return render(
        "generate_script_user",
        title=info.title,
        sheet=info.sheet,
        prompt_text=info.prompt_text or "(không có, xem chữ trong file đề)",
        workbook_text="\n".join(analysis.workbook_text) or "(không có)",
        instructions=info.instructions or "(không có)",
        changes=_change_lines(analysis),
        preserved="\n".join(f"- {p}" for p in analysis.preserved) or "(không có)",
        passages=passage_text or "(không có đoạn giáo trình nào)",
        ribbon=catalog_text(),
    )


def _self_check_issues(
    script: dict[str, Any], starter: Path, solution: Path
) -> tuple[list[str], dict[str, Any]]:
    """Lỗi cần LLM sửa (chặn) và báo cáo tự kiểm để lưu."""
    validation = validate_script(script)
    report: dict[str, Any] = {
        "schema_ok": validation.schema_ok,
        "cross_reference_errors": [str(i) for i in validation.cross_reference_issues],
    }
    issues = [f"Lược đồ: {i}" for i in validation.schema_issues]
    issues += [f"Tham chiếu chéo: {i}" for i in validation.cross_reference_issues]
    if validation.schema_ok:
        self_check = self_check_files(script, starter, solution)
        report |= self_check.to_dict()
        issues += [f"Tự kiểm: {e}" for e in self_check.errors]
        issues += [
            f'Bước {i["step_id"]}: bỏ "{i["text"]}" khỏi câu chữ ({i["issue"]})'
            for i in self_check.hint_text_issues
        ]
    return issues, report


def _repair_request(previous: Any, issues: list[str], request: str) -> str:
    """Yêu cầu sửa. Kế hoạch trước không phải đối tượng JSON (AI lạc đề) thì không gửi lại, bảo viết lại."""
    if isinstance(previous, dict):
        previous_plan = json.dumps(previous, ensure_ascii=False)[:MAX_PREVIOUS_PLAN_CHARS]
    else:
        previous_plan = "(không dùng được: không đúng dạng kế hoạch; viết lại từ đầu theo đúng lược đồ JSON)"
    return render(
        "repair_script_user",
        previous_plan=previous_plan,
        issues="\n".join(f"- {i}" for i in issues),
        original_request=request,
    )


def _planning_batches(
    analysis: ExerciseAnalysis, info: ExerciseInfo, refs: dict[str, Passage]
) -> list[PlanningBatch]:
    by_sheet: dict[str, list[ChangeItem]] = {analysis.sheet: []}
    for change in analysis.changes:
        by_sheet.setdefault(change.sheet, []).append(change)
    groups = [
        (sheet, group)
        for sheet, changes in by_sheet.items()
        for group in batched(changes, MAX_BATCH_CHANGES, strict=False)
    ]
    limits = _step_limits([group for _, group in groups])
    batches = []
    for (sheet, group), limit in zip(groups, limits, strict=True):
        text = tuple(
            line for line in analysis.workbook_text if line.startswith((f"[{sheet}]", f"[{sheet}, khối chữ"))
        )
        local = replace(
            analysis,
            sheet=sheet,
            changes=group,
            workbook_text=text,
            preserved=analysis.preserved if sheet == analysis.sheet else (),
        )
        request = build_request(local, replace(info, sheet=sheet), refs)
        schema = plan_schema(local, list(refs))
        if limit < len(group):
            schema["properties"]["steps"]["maxItems"] = limit
            request += f"\nDùng tối đa {limit} bước cho nhóm này; gộp việc cùng thao tác."
        batches.append(PlanningBatch(sheet, schema, request, request))
    return batches


def _step_limits(groups: Sequence[Sequence[ChangeItem]]) -> list[int]:
    """Chia số bước còn lại theo số mục, giữ đủ một bước cho mỗi thao tác theo quy trình."""
    sizes = [len(group) for group in groups]
    if sum(sizes) <= MAX_STEPS:
        return sizes
    minimums = [
        sum(change.operation is not None for change in group)
        + int(any(change.operation is None for change in group))
        for group in groups
    ]
    available = MAX_STEPS - sum(minimums)
    if available < 0:
        raise PlanFormatError(f"Bài cần hơn {MAX_STEPS} bước riêng; hãy tách thành các bài nhỏ.")
    requested = sum(sizes) - sum(minimums)
    limits = []
    seen = used = 0
    for size, minimum in zip(sizes, minimums, strict=True):
        seen += size - minimum
        allotted = seen * available // requested
        limits.append(minimum + allotted - used)
        used = allotted
    return limits


def _collect_plan(batches: Sequence[PlanningBatch], title: str) -> Plan:
    plans = [batch.plan for batch in batches if batch.plan is not None]
    if len(plans) == 1:
        return plans[0]
    return Plan(
        summary=f"Thực hành {title} theo các bước của từng trang tính.",
        skills=tuple(dict.fromkeys(skill for plan in plans for skill in plan.skills)),
        completion_message="Bạn đã hoàn thành bài tập!",
        steps=tuple(step for plan in plans for step in plan.steps),
    )


def _plan_batch(batch: PlanningBatch, llm: LLMClient, system: str, outcome: GenerationOutcome) -> str | None:
    outcome.attempts += 1
    try:
        response = llm.complete_json(system, batch.user, batch.schema, PLAN_SCHEMA_NAME)
    except LLMOutputError as exc:
        outcome.prompt_tokens += exc.prompt_tokens
        outcome.completion_tokens += exc.completion_tokens
        outcome.llm_ms += exc.duration_ms
        batch.previous = None
        return str(exc)
    outcome.prompt_tokens += response.prompt_tokens
    outcome.completion_tokens += response.completion_tokens
    outcome.llm_ms += response.duration_ms
    batch.previous = response.data
    try:
        batch.plan = parse_plan(response.data, batch.schema)
    except PlanFormatError as exc:
        return str(exc)
    return None


def generate_script(
    analysis: ExerciseAnalysis,
    info: ExerciseInfo,
    passages: Sequence[Passage],
    llm: LLMClient,
    files: tuple[Path, Path],
    max_attempts: int,
    on_stage: Callable[[str], None] | None = None,
) -> GenerationOutcome:
    """Sinh kịch bản cho một bài; `files` = (file đề, file đáp án) để tự kiểm tầng 3."""
    notify = on_stage or (lambda _: None)
    procedure = None
    if wants_procedure(analysis, info.prompt_text):
        notify("procedure")
        procedure = extract_procedure(
            analysis, info.title, info.prompt_text, info.instructions, llm, max_attempts
        )
        analysis = procedure.analysis or analysis
    if len(analysis.changes) > MAX_CHANGES:
        # Quá nhiều mục thì AI chia bước không nổi (đã gặp: bố cục lệch làm diff ra hơn 100 mục): báo sớm,
        # không tốn token
        return GenerationOutcome(
            script=None,
            report=None,
            remaining_issues=[
                f"Bài có {len(analysis.changes)} thay đổi từ file đề sang file đáp án, quá nhiều để AI "
                f"chia bước (tối đa {MAX_CHANGES}). Kiểm tra file đáp án có đúng là file đề đã làm xong "
                "không, hoặc tách thành nhiều bài nhỏ."
            ],
        )
    refs = _passage_ids(passages)
    try:
        batches = _planning_batches(analysis, info, refs)
    except PlanFormatError as exc:
        return GenerationOutcome(script=None, report=None, remaining_issues=[str(exc)])
    system = render("generate_script_system")
    outcome = GenerationOutcome(script=None, report=None)
    if procedure is not None:
        outcome.prompt_tokens += procedure.prompt_tokens
        outcome.completion_tokens += procedure.completion_tokens
        outcome.llm_ms += procedure.llm_ms
    for _ in range(max_attempts):
        notify("llm")
        issues: list[str] = []
        for batch in batches:
            if batch.plan is None and (error := _plan_batch(batch, llm, system, outcome)):
                batch.retry([error])
                issues.append(f"{batch.sheet}: {error}" if len(batches) > 1 else error)
        if issues:
            outcome.remaining_issues = issues
            logger.info("Sinh kịch bản %s sau %d lần gọi: %s", info.code, outcome.attempts, issues)
            continue
        plan = _collect_plan(batches, info.title)
        notify("self_check")
        issues = plan_issues(plan, analysis)
        outcome.script = build_script(analysis, plan, info, refs, llm.model)
        check_issues, outcome.report = _self_check_issues(outcome.script, *files)
        issues += check_issues
        outcome.remaining_issues = issues
        logger.info("Sinh kịch bản %s sau %d lần gọi: %d lỗi", info.code, outcome.attempts, len(issues))
        if not issues:
            break
        for batch in batches:
            batch.retry(issues)
    if outcome.report is not None:
        outcome.report["generation"] = {
            "attempts": outcome.attempts,
            "remaining_issues": outcome.remaining_issues,
            "model": llm.model,
        }
        if procedure is not None:
            outcome.report["generation"]["procedure"] = {
                "operations": procedure.operations,
                "attempts": procedure.attempts,
                "issues": procedure.issues,
            }
            if procedure.analysis is None and procedure.issues:
                outcome.report.setdefault("warnings", []).append(
                    "Đề có quy trình thao tác nhưng chưa dựng được ("
                    + "; ".join(procedure.issues)
                    + "): kịch bản dựng theo khác biệt file đề/đáp án."
                )
    return outcome


__all__ = ["ExerciseInfo", "GenerationOutcome", "LLMError", "Plan", "build_request", "generate_script"]
