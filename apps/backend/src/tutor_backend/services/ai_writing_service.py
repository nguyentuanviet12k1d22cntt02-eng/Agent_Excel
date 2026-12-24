"""Soạn bước bằng AI từ đề và đáp án (T5.5, GĐ3): lập dàn ý theo câu đề rồi viết lời.

Cung cấp hai đường gọi dùng chung một hàm lõi `_compose_suggestions`:
- Đồng bộ (`ai_step_suggestions`): giữ cho API cũ và các bài kiểm thử.
- Chạy nền (`start_compose_job` / `run_compose_job`): xếp hàng trên bộ chạy riêng 1 luồng, cập nhật tiến độ
  (`phase`, `done_calls`, `total_calls`) bằng các phiên CSDL ngắn, không giữ phiên CSDL hay khóa
  `@workbook_job` trong lúc chờ mạng AI.
"""

import logging
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import delete, inspect, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from excel_core.authoring import (
    FORMAT,
    DraftSelfCheck,
    StepProbe,
    authoring_schema_issues,
    draft_probe,
)
from excel_core.diff import Change, pair_request
from excel_core.readers import read_workbook
from excel_core.script.hint_text import workbook_numbers
from tutor_backend.ai.composer import (
    Composition,
    PreparedLesson,
    ProgressCallback,
    prepare_lesson,
    run_composition,
)
from tutor_backend.ai.llm_client import LLMClient, LLMError, LLMOutputError, LLMQuotaError
from tutor_backend.ai.review import rewrite_step
from tutor_backend.ai.step_writer import DraftStep
from tutor_backend.core.errors import (
    ConflictError,
    InvalidError,
    NotFoundError,
    TooManyRequestsError,
    UnavailableError,
    UpstreamError,
)
from tutor_backend.core.jobs import JobRunner
from tutor_backend.db.base import utcnow
from tutor_backend.models import AiComposeJob, Exercise, User
from tutor_backend.models.enums import AiComposePhase, AiComposeStatus
from tutor_backend.schemas.script_authoring import (
    AiComposeJobOut,
    AiComposeReview,
    AiOptionalStep,
    AiRewriteStepOut,
    AiRewriteStepRequest,
    AiSourceLine,
    AiStepSuggestion,
    AiStepSuggestions,
    AiUncoveredLine,
    AiWriting,
    SkippedChange,
    SuggestedChange,
)
from tutor_backend.services.storage import FileStore
from tutor_backend.services.workbook_job import workbook_job

logger = logging.getLogger(__name__)

MAX_JOBS_PER_EXERCISE = 3
INTERRUPTED_CODE = "interrupted"
INTERRUPTED_MESSAGE = "Máy chủ khởi động lại giữa chừng: bấm Soạn lại."
UNEXPECTED_ERROR_CODE = "internal_error"
UNEXPECTED_ERROR_MESSAGE = "Có lỗi khi soạn bằng AI, thử lại sau."
UNAVAILABLE_MESSAGE = "Chưa bật dịch vụ AI: quản trị viên nhập khóa ở trang Cài đặt AI"


@dataclass(frozen=True)
class _ExerciseInput:
    """Thông tin thuần đọc từ `Exercise` trước khi đóng phiên CSDL để chạy nền an toàn."""

    code: str
    title: str
    prompt_text: str | None
    sheet_name: str
    starter_path: Path
    solution_path: Path


def _change_out(change: Change) -> dict[str, object]:
    return {
        "sheet": change.sheet,
        "kind": change.kind,
        "range": change.range,
        "before": change.before[:250],
        "after": change.after[:250],
    }


def _exercise_input(store: FileStore, exercise: Exercise) -> _ExerciseInput:
    return _ExerciseInput(
        code=exercise.code,
        title=exercise.title,
        prompt_text=exercise.prompt_text,
        sheet_name=exercise.sheet_name,
        starter_path=store.path(exercise.starter_file_path),
        solution_path=store.path(exercise.solution_file_path),
    )


@workbook_job
def _prepare(info: _ExerciseInput) -> PreparedLesson:
    return prepare_lesson(
        info.title,
        info.prompt_text,
        info.sheet_name,
        info.starter_path,
        info.solution_path,
    )


@workbook_job
def _probe(
    info: _ExerciseInput,
    doc: dict[str, Any],
    changes_by_step: Mapping[str, Sequence[Change]],
) -> tuple[DraftSelfCheck, dict[str, StepProbe]]:
    return draft_probe(doc, info.code, changes_by_step, info.starter_path, info.solution_path)


@workbook_job
def _read_numbers(info: _ExerciseInput) -> tuple[float, ...]:
    request = pair_request(info.starter_path, info.solution_path)
    starter = read_workbook(info.starter_path, request)
    solution = read_workbook(info.solution_path, request)
    return tuple(workbook_numbers(starter, solution))


def _to_suggestions(composition: Composition, model: str) -> AiStepSuggestions:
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
                status="checked" if meta.reviewed else "review",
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
        lesson_doubts=list(composition.lesson_doubts),
        uncovered=[
            AiUncoveredLine(id=line.id, sheet=line.sheet, text=line.text, reason=reason)
            for line, reason in composition.uncovered
        ],
        optional=[
            AiOptionalStep(
                sheet=opt.suggestion.sheet,
                task=opt.suggestion.task,
                title=opt.suggestion.step["title"],
                changes=[SuggestedChange(**_change_out(change)) for change in opt.suggestion.changes],
                step=opt.suggestion.step,
                status="review",
                sources=[],
                doubts=[],
                reason=opt.reason,
            )
            for opt in composition.optional
        ],
        ai=AiWriting(
            model=model,
            written=composition.writing.report.written,
            notes=[*composition.outline.notes, *composition.writing.report.notes],
            calls=composition.calls,
            duration_ms=composition.duration_ms,
            prompt_tokens=composition.prompt_tokens,
            completion_tokens=composition.completion_tokens,
        ),
    )


def _compose_suggestions(
    info: _ExerciseInput,
    client: LLMClient,
    *,
    progress: ProgressCallback | None = None,
) -> AiStepSuggestions:
    """Hàm lõi dùng chung cho API đồng bộ và công việc chạy nền."""
    if progress is not None:
        progress(AiComposePhase.READ, 0, 1)
    prepared = _prepare(info)
    composition = run_composition(
        client,
        prepared,
        progress=progress,
        probe=lambda doc, changes: _probe(info, doc, changes),
    )
    logger.info(
        "AI soạn bài %s: %d/%d bước, %d lần gọi, %d ms",
        info.code,
        composition.writing.report.written,
        len(composition.steps),
        composition.calls,
        composition.duration_ms,
    )
    return _to_suggestions(composition, client.model)


def ai_step_suggestions(store: FileStore, exercise: Exercise, client: LLMClient | None) -> AiStepSuggestions:
    """Soạn bước bằng AI đồng bộ (giữ cho API `POST /step-suggestions/ai` cũ)."""
    if client is None:
        raise UnavailableError(UNAVAILABLE_MESSAGE, code="ai_unavailable")
    try:
        return _compose_suggestions(_exercise_input(store, exercise), client)
    except LLMOutputError as exc:
        raise UpstreamError(f"AI trả lời không dùng được: {exc}", code="ai_failed") from exc
    except LLMQuotaError as exc:
        raise TooManyRequestsError(str(exc), code="ai_quota_exceeded") from exc
    except LLMError as exc:
        raise UpstreamError(str(exc), code="ai_failed") from exc


def start_compose_job(
    db: Session,
    store: FileStore,
    session_factory: sessionmaker[Session],
    ai_jobs: JobRunner,
    exercise: Exercise,
    user: User,
    client: LLMClient | None,
) -> AiComposeJobOut:
    """Tạo việc soạn AI chạy nền; bài đang có việc `queued`/`running` thì trả lại chính việc đó."""
    if client is None:
        raise UnavailableError(UNAVAILABLE_MESSAGE, code="ai_unavailable")
    active = db.scalar(
        select(AiComposeJob)
        .where(
            AiComposeJob.exercise_id == exercise.id,
            AiComposeJob.status.in_((AiComposeStatus.QUEUED, AiComposeStatus.RUNNING)),
        )
        .order_by(AiComposeJob.created_at.desc())
    )
    if active is not None:
        return AiComposeJobOut.model_validate(active)

    job = AiComposeJob(
        exercise_id=exercise.id,
        user_id=user.id,
        status=AiComposeStatus.QUEUED,
    )
    db.add(job)
    db.flush()
    _prune_old_jobs(db, exercise.id, job.id)
    db.commit()
    job_id = job.id
    ai_jobs.submit(run_compose_job, session_factory, store, job_id, client)
    return get_compose_job(db, job_id)


def latest_compose_job(db: Session, exercise_id: uuid.UUID) -> AiComposeJobOut:
    """Công việc soạn AI mới nhất của bài tập; 404 nếu bài chưa từng chạy."""
    job = db.scalar(
        select(AiComposeJob)
        .where(AiComposeJob.exercise_id == exercise_id)
        .order_by(AiComposeJob.created_at.desc(), AiComposeJob.id.desc())
        .execution_options(populate_existing=True)
    )
    if job is None:
        raise NotFoundError("Bài tập chưa có lượt soạn bằng AI nào", code="ai_compose_job_not_found")
    return AiComposeJobOut.model_validate(job)


def get_compose_job(db: Session, job_id: uuid.UUID) -> AiComposeJobOut:
    """Đọc trạng thái công việc theo mã (đọc mới từ CSDL vì luồng nền có thể vừa cập nhật)."""
    job = db.get(AiComposeJob, job_id, populate_existing=True)
    if job is None:
        raise NotFoundError("Không tìm thấy công việc soạn bằng AI", code="ai_compose_job_not_found")
    return AiComposeJobOut.model_validate(job)


def mark_compose_job_handled(db: Session, job_id: uuid.UUID) -> None:
    """Kết quả đã thêm vào bản soạn hoặc đã đóng. Việc chưa xong thì bỏ qua: kết quả sau này vẫn phải hiện."""
    job = db.get(AiComposeJob, job_id)
    if job is None:
        raise NotFoundError("Không tìm thấy công việc soạn bằng AI", code="ai_compose_job_not_found")
    if job.finished_at is not None and job.handled_at is None:
        job.handled_at = utcnow()
        db.commit()


def update_compose_job_review(db: Session, job_id: uuid.UUID, body: AiComposeReview) -> AiComposeJobOut:
    """Lưu ánh xạ bước trong bản soạn tới kết quả AI và trạng thái đã xem của giảng viên."""
    job = db.get(AiComposeJob, job_id, populate_existing=True)
    if job is None:
        raise NotFoundError("Không tìm thấy công việc soạn bằng AI", code="ai_compose_job_not_found")
    if job.status != AiComposeStatus.DONE or job.result is None:
        raise ConflictError(
            "Công việc soạn bằng AI chưa hoàn tất nên chưa thể lưu trạng thái duyệt",
            code="ai_compose_job_not_done",
        )
    result_steps = job.result.get("steps")
    step_count = len(result_steps) if isinstance(result_steps, list) else 0
    for step_id, entry in body.steps.items():
        if entry.suggestion >= step_count:
            raise InvalidError(
                f"Chỉ số bước gợi ý {entry.suggestion} của bước {step_id!r} nằm ngoài kết quả ({step_count})",
                code="invalid_review_step",
            )
    job.review = body.model_dump(mode="json")
    job.updated_at = utcnow()
    db.commit()
    return AiComposeJobOut.model_validate(job)


def ai_rewrite_step(
    store: FileStore,
    exercise: Exercise,
    body: AiRewriteStepRequest,
    client: LLMClient | None,
) -> AiRewriteStepOut:
    """Nhờ AI viết lại lời cho một bước authoring/1, soát bằng `word_issues` và sửa tối đa một vòng."""
    if client is None:
        raise UnavailableError(UNAVAILABLE_MESSAGE, code="ai_unavailable")
    sheet = body.sheet or exercise.sheet_name
    wrapper = {
        "format": FORMAT,
        "exercise": {"title": exercise.title or "Bài tập", "sheet": sheet},
        "groups": [{"id": "g1", "sheet": sheet, "steps": [body.step]}],
    }
    schema_issues = authoring_schema_issues(wrapper)
    if schema_issues:
        details = [{"path": issue.path, "message": issue.message} for issue in schema_issues]
        raise InvalidError(
            f"Bước gửi lên không đúng cấu trúc tài liệu soạn: {schema_issues[0].message}",
            code="invalid_authoring_step",
            errors=details,
        )

    info = _exercise_input(store, exercise)
    numbers = _read_numbers(info)
    target = DraftStep(
        sheet=body.sheet,
        task=body.task.value if body.task is not None else "data",
        step=body.step,
        changes=[change.model_dump(mode="json") for change in body.changes],
        sources=tuple(body.sources),
        request=body.request,
    )
    outline = [(item.id, item.title) for item in body.outline]
    try:
        outcome = rewrite_step(
            client,
            info.title,
            info.prompt_text,
            info.sheet_name,
            target,
            outline,
            numbers,
        )
    except LLMOutputError as exc:
        raise UpstreamError(f"AI trả lời không dùng được: {exc}", code="ai_failed") from exc
    except LLMQuotaError as exc:
        raise TooManyRequestsError(str(exc), code="ai_quota_exceeded") from exc
    except LLMError as exc:
        raise UpstreamError(str(exc), code="ai_failed") from exc

    return AiRewriteStepOut(
        step=outcome.step,
        issues=list(outcome.issues),
        notes=list(outcome.notes),
        model=client.model,
        duration_ms=outcome.duration_ms,
    )


def _prune_old_jobs(db: Session, exercise_id: uuid.UUID, keep_id: uuid.UUID) -> None:
    """Mỗi bài chỉ giữ tối đa `MAX_JOBS_PER_EXERCISE` việc gần nhất (luôn giữ `keep_id`)."""
    stale = list(
        db.scalars(
            select(AiComposeJob.id)
            .where(AiComposeJob.exercise_id == exercise_id, AiComposeJob.id != keep_id)
            .order_by(AiComposeJob.created_at.desc(), AiComposeJob.id.desc())
            .offset(MAX_JOBS_PER_EXERCISE - 1)
        )
    )
    if stale:
        db.execute(delete(AiComposeJob).where(AiComposeJob.id.in_(stale)))


def mark_interrupted_jobs(session_factory: sessionmaker[Session]) -> int:
    """Đánh dấu mọi việc đang xếp hàng/chạy là bị gián đoạn khi máy chủ khởi động lại.

    Nếu bảng chưa tồn tại (chưa chạy migration) thì bỏ qua nhẹ nhàng, không làm hỏng khởi động.
    """
    try:
        with session_factory() as db:
            bind = db.get_bind()
            if not inspect(bind).has_table(AiComposeJob.__tablename__):
                return 0
            now = utcnow()
            result = db.execute(
                update(AiComposeJob)
                .where(AiComposeJob.status.in_((AiComposeStatus.QUEUED, AiComposeStatus.RUNNING)))
                .values(
                    status=AiComposeStatus.FAILED,
                    error_code=INTERRUPTED_CODE,
                    error_message=INTERRUPTED_MESSAGE,
                    finished_at=now,
                    updated_at=now,
                )
            )
            db.commit()
            count = int(result.rowcount or 0)
            if count:
                logger.warning("Đánh dấu %d việc soạn AI bị gián đoạn do khởi động lại", count)
            return count
    except SQLAlchemyError:
        logger.warning("Không kiểm tra được bảng ai_compose_jobs lúc khởi động", exc_info=True)
        return 0


def _update_progress(
    session_factory: sessionmaker[Session], job_id: uuid.UUID, phase: str, done: int, total: int
) -> None:
    with session_factory() as db:
        job = db.get(AiComposeJob, job_id)
        if job is None:
            return
        job.status = AiComposeStatus.RUNNING
        job.phase = phase
        job.done_calls = done
        job.total_calls = total
        job.updated_at = utcnow()
        db.commit()


def _fail_job(session_factory: sessionmaker[Session], job_id: uuid.UUID, code: str, message: str) -> None:
    with session_factory() as db:
        job = db.get(AiComposeJob, job_id)
        if job is None:
            return
        now = utcnow()
        job.status = AiComposeStatus.FAILED
        job.error_code = code
        job.error_message = message
        job.finished_at = now
        job.updated_at = now
        db.commit()


def run_compose_job(
    session_factory: sessionmaker[Session],
    store: FileStore,
    job_id: uuid.UUID,
    client: LLMClient,
) -> None:
    """Tiến trình nền soạn AI: mở phiên CSDL ngắn ở mỗi mốc tiến độ, không giữ phiên khi chờ AI."""
    with session_factory() as db:
        job = db.get(AiComposeJob, job_id)
        if job is None:
            return
        exercise = db.get(Exercise, job.exercise_id)
        if exercise is None:
            return
        try:
            info = _exercise_input(store, exercise)
        except Exception:  # kho file lỗi: phải ghi lại, không thì việc treo ở "đang xếp hàng"
            logger.exception("Không lấy được file đề, đáp án cho công việc %s", job_id)
            _fail_job(session_factory, job_id, UNEXPECTED_ERROR_CODE, UNEXPECTED_ERROR_MESSAGE)
            return
        job.status = AiComposeStatus.RUNNING
        job.phase = AiComposePhase.READ
        job.done_calls = 0
        job.total_calls = 1
        job.error_code = None
        job.error_message = None
        job.updated_at = utcnow()
        db.commit()

    try:
        suggestions = _compose_suggestions(
            info,
            client,
            progress=lambda phase, done, total: _update_progress(session_factory, job_id, phase, done, total),
        )
    except LLMOutputError as exc:
        _fail_job(session_factory, job_id, "ai_failed", f"AI trả lời không dùng được: {exc}")
        return
    except LLMQuotaError as exc:
        _fail_job(session_factory, job_id, "ai_quota_exceeded", str(exc))
        return
    except LLMError as exc:
        _fail_job(session_factory, job_id, "ai_failed", str(exc))
        return
    except Exception:  # công việc nền phải ghi lỗi vào CSDL để Web dừng hỏi
        logger.exception("Lỗi không lường trước khi soạn AI công việc %s", job_id)
        _fail_job(session_factory, job_id, UNEXPECTED_ERROR_CODE, UNEXPECTED_ERROR_MESSAGE)
        return

    with session_factory() as db:
        job = db.get(AiComposeJob, job_id)
        if job is None:
            return
        now = utcnow()
        job.status = AiComposeStatus.DONE
        job.done_calls = job.total_calls
        job.result = suggestions.model_dump(mode="json")
        job.finished_at = now
        job.updated_at = now
        db.commit()
