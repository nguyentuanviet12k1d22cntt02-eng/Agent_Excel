"""Gợi ý bước từ đề/đáp án, rồi AI viết lời (T5.5).

Khung (bước, vùng, khối, điều kiện) lấy nguyên từ `script_authoring_service.step_suggestions`, không gọi LLM.
AI chỉ viết tên bước, yêu cầu bước, gợi ý cấp 1–2 qua `ai.step_writer`; trường không đạt kiểm tra giữ
lời gợi ý.
"""

import logging

from tutor_backend.ai.llm_client import LLMClient, LLMError, LLMOutputError, LLMQuotaError
from tutor_backend.ai.step_writer import DraftStep, LessonWriting, write_lesson
from tutor_backend.core.errors import TooManyRequestsError, UnavailableError, UpstreamError
from tutor_backend.models import Exercise
from tutor_backend.schemas.script_authoring import AiStepSuggestions, AiWriting, StepSuggestion
from tutor_backend.services import script_authoring_service
from tutor_backend.services.storage import FileStore

logger = logging.getLogger(__name__)


def ai_step_suggestions(store: FileStore, exercise: Exercise, client: LLMClient | None) -> AiStepSuggestions:
    if client is None:
        raise UnavailableError(
            "Chưa bật dịch vụ AI: quản trị viên nhập khóa ở trang Cài đặt AI",
            code="ai_unavailable",
        )
    base = script_authoring_service.step_suggestions(store, exercise)
    items = [
        DraftStep(s.sheet, s.task, s.step, [change.model_dump() for change in s.changes]) for s in base.steps
    ]
    writing = _write(client, exercise, items)
    logger.info(
        "AI viết lời bài %s: %d/%d bước, %d lần gọi, %d ms",
        exercise.code,
        writing.report.written,
        len(items),
        writing.calls,
        writing.duration_ms,
    )
    return AiStepSuggestions(
        total_changes=base.total_changes,
        steps=[
            StepSuggestion(
                sheet=item.sheet, task=old.task, title=item.step["title"], changes=old.changes, step=item.step
            )
            for item, old in zip(writing.steps, base.steps, strict=True)
        ],
        skipped=base.skipped,
        global_checks=base.global_checks,
        ai=AiWriting(
            model=client.model,
            written=writing.report.written,
            notes=writing.report.notes,
            calls=writing.calls,
            duration_ms=writing.duration_ms,
            prompt_tokens=writing.prompt_tokens,
            completion_tokens=writing.completion_tokens,
        ),
    )


def _write(client: LLMClient, exercise: Exercise, items: list[DraftStep]) -> LessonWriting:
    try:
        return write_lesson(client, exercise.title, exercise.prompt_text, exercise.sheet_name, items)
    except LLMOutputError as exc:
        raise UpstreamError(f"AI trả lời không dùng được: {exc}", code="ai_failed") from exc
    except LLMQuotaError as exc:
        raise TooManyRequestsError(str(exc), code="ai_quota_exceeded") from exc
    except LLMError as exc:
        raise UpstreamError(str(exc), code="ai_failed") from exc
