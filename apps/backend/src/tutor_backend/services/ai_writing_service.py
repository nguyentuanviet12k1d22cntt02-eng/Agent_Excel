"""Gợi ý bước từ đề/đáp án, rồi AI viết lời (T5.5).

Khung (bước, vùng, khối, điều kiện) lấy nguyên từ `script_authoring_service.step_suggestions`, không gọi LLM.
AI chỉ viết tên bước, yêu cầu bước, gợi ý cấp 1–2 qua `ai.step_writer`; trường không đạt kiểm tra giữ
lời gợi ý.
"""

import logging

from tutor_backend.ai.llm_client import LLMClient, LLMError, LLMOutputError, LLMQuotaError
from tutor_backend.ai.step_writer import (
    RESPONSE_SCHEMA,
    SYSTEM_PROMPT,
    DraftStep,
    WriteReport,
    apply_writing,
    chunks,
    user_prompt,
)
from tutor_backend.core.errors import TooManyRequestsError, UnavailableError, UpstreamError
from tutor_backend.models import Exercise
from tutor_backend.schemas.script_authoring import AiStepSuggestions, AiWriting, StepSuggestion
from tutor_backend.services import script_authoring_service
from tutor_backend.services.storage import FileStore

logger = logging.getLogger(__name__)

ATTEMPTS = 2  # AI trả lời hỏng (không phải JSON, bị cắt) thì gọi lại một lần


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
    report = WriteReport()
    stats = {"calls": 0, "duration_ms": 0, "prompt_tokens": 0, "completion_tokens": 0}
    written: list[DraftStep] = []
    for part in chunks(items):
        # Dàn ý dùng tên AI đã viết ở các lần gọi trước để phần sau không đặt trùng tên
        outline = written + items[len(written) :]
        prompt = user_prompt(exercise.title, exercise.prompt_text, exercise.sheet_name, outline, part)
        answer = _ask(client, prompt, stats)
        steps, part_report = apply_writing(part, answer)
        written += steps
        report.written += part_report.written
        report.notes += part_report.notes
    logger.info(
        "AI viết lời bài %s: %d/%d bước, %d lần gọi, %d ms",
        exercise.code,
        report.written,
        len(items),
        stats["calls"],
        stats["duration_ms"],
    )
    return AiStepSuggestions(
        total_changes=base.total_changes,
        steps=[
            StepSuggestion(
                sheet=item.sheet, task=old.task, title=item.step["title"], changes=old.changes, step=item.step
            )
            for item, old in zip(written, base.steps, strict=True)
        ],
        skipped=base.skipped,
        global_checks=base.global_checks,
        ai=AiWriting(model=client.model, written=report.written, notes=report.notes, **stats),
    )


def _ask(client: LLMClient, prompt: str, stats: dict[str, int]) -> object:
    for attempt in range(1, ATTEMPTS + 1):
        stats["calls"] += 1
        try:
            response = client.complete_json(SYSTEM_PROMPT, prompt, RESPONSE_SCHEMA, "step_writing")
        except LLMOutputError as exc:
            logger.warning("AI trả lời hỏng (lần %d): %s", attempt, exc)
            if attempt == ATTEMPTS:
                raise UpstreamError(f"AI trả lời không dùng được: {exc}", code="ai_failed") from exc
            continue
        except LLMQuotaError as exc:
            raise TooManyRequestsError(str(exc), code="ai_quota_exceeded") from exc
        except LLMError as exc:
            raise UpstreamError(str(exc), code="ai_failed") from exc
        stats["duration_ms"] += response.duration_ms
        stats["prompt_tokens"] += response.prompt_tokens
        stats["completion_tokens"] += response.completion_tokens
        return response.data
    raise AssertionError("không tới được")  # pragma: no cover
