"""Soạn bước bằng AI từ đề và đáp án (T5.5, GĐ3): lập dàn ý theo câu đề rồi viết lời.

Pha đọc file đề/đáp án chạy trong `@workbook_job` để giữ giới hạn bộ nhớ, rồi giải phóng khóa trước khi gọi
mạng sang dịch vụ AI (không chặn các yêu cầu đọc workbook khác trong lúc chờ AI trả lời).
"""

import logging

from excel_core.diff import Change
from tutor_backend.ai.composer import Composition, PreparedLesson, prepare_lesson, run_composition
from tutor_backend.ai.llm_client import LLMClient, LLMError, LLMOutputError, LLMQuotaError
from tutor_backend.core.errors import TooManyRequestsError, UnavailableError, UpstreamError
from tutor_backend.models import Exercise
from tutor_backend.schemas.script_authoring import (
    AiSourceLine,
    AiStepSuggestion,
    AiStepSuggestions,
    AiWriting,
    SkippedChange,
    SuggestedChange,
)
from tutor_backend.services.storage import FileStore
from tutor_backend.services.workbook_job import workbook_job

logger = logging.getLogger(__name__)


def _change_out(change: Change) -> dict[str, object]:
    return {
        "sheet": change.sheet,
        "kind": change.kind,
        "range": change.range,
        "before": change.before[:250],
        "after": change.after[:250],
    }


@workbook_job
def _prepare(store: FileStore, exercise: Exercise) -> PreparedLesson:
    return prepare_lesson(
        exercise.title,
        exercise.prompt_text,
        exercise.sheet_name,
        store.path(exercise.starter_file_path),
        store.path(exercise.solution_file_path),
    )


def ai_step_suggestions(store: FileStore, exercise: Exercise, client: LLMClient | None) -> AiStepSuggestions:
    if client is None:
        raise UnavailableError(
            "Chưa bật dịch vụ AI: quản trị viên nhập khóa ở trang Cài đặt AI",
            code="ai_unavailable",
        )
    prepared = _prepare(store, exercise)
    composition = _compose(client, prepared)
    logger.info(
        "AI soạn bài %s: %d/%d bước, %d lần gọi, %d ms",
        exercise.code,
        composition.writing.report.written,
        len(composition.steps),
        composition.calls,
        composition.duration_ms,
    )
    return AiStepSuggestions(
        ordered=True,
        total_changes=composition.plan_result.total_changes,
        steps=[
            AiStepSuggestion(
                sheet=written.sheet,
                task=planned.task,
                title=written.step["title"],
                changes=[SuggestedChange(**_change_out(change)) for change in planned.changes],
                step=written.step,
                sources=[AiSourceLine(id=line.id, sheet=line.sheet, text=line.text) for line in meta.sources],
                doubts=list(meta.doubts),
            )
            for written, planned, meta in zip(
                composition.steps, composition.plan_result.steps, composition.per_step, strict=True
            )
        ],
        skipped=[
            SkippedChange(**_change_out(item.change), reason=item.reason)
            for item in composition.plan_result.skipped
        ],
        global_checks=list(composition.plan_result.global_checks),
        ai=AiWriting(
            model=client.model,
            written=composition.writing.report.written,
            notes=[*composition.outline.notes, *composition.writing.report.notes],
            calls=composition.calls,
            duration_ms=composition.duration_ms,
            prompt_tokens=composition.prompt_tokens,
            completion_tokens=composition.completion_tokens,
        ),
    )


def _compose(client: LLMClient, prepared: PreparedLesson) -> Composition:
    try:
        return run_composition(client, prepared)
    except LLMOutputError as exc:
        raise UpstreamError(f"AI trả lời không dùng được: {exc}", code="ai_failed") from exc
    except LLMQuotaError as exc:
        raise TooManyRequestsError(str(exc), code="ai_quota_exceeded") from exc
    except LLMError as exc:
        raise UpstreamError(str(exc), code="ai_failed") from exc
