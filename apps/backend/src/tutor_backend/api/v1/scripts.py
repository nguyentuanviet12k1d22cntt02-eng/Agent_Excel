"""Kịch bản: revision, tự kiểm, duyệt, phát hành, tải file đề đã nhúng mã bài (T5.6)."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Form, Query, Response, UploadFile, status
from fastapi.responses import FileResponse

from tutor_backend.api.deps import AiJobs, AnyRole, AppSettings, DbSession, Llm, SessionFactory, Staff, Store
from tutor_backend.models import ScriptVersion
from tutor_backend.schemas.script import (
    DraftSelfCheckOut,
    PreviewBundle,
    PreviewRunCreate,
    PreviewRunOut,
    RejectRequest,
    ScriptCreate,
    ScriptDraftFinalize,
    ScriptDraftFromVersion,
    ScriptDraftOut,
    ScriptDraftSave,
    ScriptDraftSelfCheck,
    ScriptVersionOut,
    ScriptVersionSummary,
    SubmissionCheckOut,
    SubmitRequest,
)
from tutor_backend.schemas.script_authoring import (
    AiComposeJobOut,
    AiComposeReview,
    AiRewriteStepOut,
    AiRewriteStepRequest,
    AiStepSuggestions,
    AuthoringTransferPreview,
    AuthoringTransferRequest,
    OperationPreviewOut,
    OperationPreviewRequest,
    ScriptTransferPreview,
    ScriptTransferRequest,
    StepSuggestions,
    WorkbookSuggestions,
)
from tutor_backend.services import (
    ai_writing_service,
    preview_run_service,
    publish_service,
    script_authoring_service,
    script_draft_service,
    script_service,
    submission_service,
)
from tutor_backend.services.exercise_service import get_exercise
from tutor_backend.services.uploads import read_limited

router = APIRouter(tags=["scripts"])


def _version_out(version: ScriptVersion) -> ScriptVersionOut:
    """Phiên bản kèm tài liệu soạn để Web vẽ sơ đồ (bản cũ được chuyển ngược khi đọc)."""
    out = ScriptVersionOut.model_validate(version)
    return out.model_copy(update={"authoring": script_service.authoring_of(version)})


XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/exercises/{exercise_id}/script-suggestions", summary="Gợi ý bước từ chênh lệch đề và đáp án")
def script_suggestions(
    exercise_id: uuid.UUID,
    db: DbSession,
    store: Store,
    _: Staff,
    sheet: Annotated[str | None, Query(max_length=31)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    cell_range: Annotated[
        str | None,
        Query(
            alias="range",
            max_length=30,
            pattern=r"^\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6}(:\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6})?$",
            description="Chỉ lấy thay đổi chạm vùng này (A1, không tên sheet).",
        ),
    ] = None,
) -> WorkbookSuggestions:
    return script_authoring_service.workbook_suggestions(
        store, get_exercise(db, exercise_id), sheet=sheet, offset=offset, cell_range=cell_range
    )


@router.get(
    "/exercises/{exercise_id}/step-suggestions",
    summary="Gợi ý bước của tài liệu soạn từ chênh lệch đề và đáp án (không gọi LLM)",
)
def step_suggestions(exercise_id: uuid.UUID, db: DbSession, store: Store, _: Staff) -> StepSuggestions:
    return script_authoring_service.step_suggestions(store, get_exercise(db, exercise_id))


@router.post(
    "/exercises/{exercise_id}/step-suggestions/ai",
    summary="Gợi ý bước từ đề và đáp án, AI viết tên bước, yêu cầu và gợi ý cấp 1–2",
)
def ai_step_suggestions(
    exercise_id: uuid.UUID, db: DbSession, store: Store, llm: Llm, _: Staff
) -> AiStepSuggestions:
    return ai_writing_service.ai_step_suggestions(store, get_exercise(db, exercise_id), llm)


@router.post(
    "/exercises/{exercise_id}/ai-compose-jobs",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Tạo việc soạn quy trình bằng AI chạy nền (đang có việc thì trả lại chính việc đó)",
)
def start_ai_compose_job(
    exercise_id: uuid.UUID,
    db: DbSession,
    store: Store,
    session_factory: SessionFactory,
    ai_jobs: AiJobs,
    llm: Llm,
    user: Staff,
) -> AiComposeJobOut:
    return ai_writing_service.start_compose_job(
        db, store, session_factory, ai_jobs, get_exercise(db, exercise_id), user, llm
    )


@router.get(
    "/exercises/{exercise_id}/ai-compose-jobs/latest",
    summary="Công việc soạn bằng AI mới nhất của bài tập",
)
def latest_ai_compose_job(exercise_id: uuid.UUID, db: DbSession, _: Staff) -> AiComposeJobOut:
    exercise = get_exercise(db, exercise_id)
    return ai_writing_service.latest_compose_job(db, exercise.id)


@router.get(
    "/ai-compose-jobs/{job_id}",
    summary="Trạng thái, tiến độ và kết quả một công việc soạn bằng AI",
)
def get_ai_compose_job(job_id: uuid.UUID, db: DbSession, _: Staff) -> AiComposeJobOut:
    return ai_writing_service.get_compose_job(db, job_id)


@router.post(
    "/ai-compose-jobs/{job_id}/handled",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Đánh dấu kết quả đã được thêm vào bản soạn hoặc đã đóng",
)
def mark_ai_compose_job_handled(job_id: uuid.UUID, db: DbSession, _: Staff) -> None:
    ai_writing_service.mark_compose_job_handled(db, job_id)


@router.put(
    "/ai-compose-jobs/{job_id}/review",
    summary="Lưu ánh xạ bước đã thêm vào bản soạn và trạng thái đã xem của giảng viên",
)
def update_ai_compose_job_review(
    job_id: uuid.UUID, body: AiComposeReview, db: DbSession, _: Staff
) -> AiComposeJobOut:
    return ai_writing_service.update_compose_job_review(db, job_id, body)


@router.post(
    "/exercises/{exercise_id}/ai-rewrite-step",
    summary="Nhờ AI viết lại lời một bước trong bản soạn kèm yêu cầu của giảng viên",
)
def ai_rewrite_step(
    exercise_id: uuid.UUID,
    body: AiRewriteStepRequest,
    db: DbSession,
    store: Store,
    llm: Llm,
    _: Staff,
) -> AiRewriteStepOut:
    return ai_writing_service.ai_rewrite_step(store, get_exercise(db, exercise_id), body, llm)


@router.post(
    "/exercises/{exercise_id}/operation-preview",
    summary="Xem trước thao tác cấu trúc: trạng thái sau thao tác và điều kiện đề xuất",
)
def operation_preview(
    exercise_id: uuid.UUID, body: OperationPreviewRequest, db: DbSession, store: Store, _: Staff
) -> OperationPreviewOut:
    return script_authoring_service.operation_preview(store, get_exercise(db, exercise_id), body)


@router.post(
    "/exercises/{exercise_id}/authoring-transfer-preview",
    summary="Rà tài liệu soạn của bài khác (sao chép, nhập JSON) trên workbook của bài này",
)
def authoring_transfer_preview(
    exercise_id: uuid.UUID, body: AuthoringTransferRequest, db: DbSession, store: Store, _: Staff
) -> AuthoringTransferPreview:
    return script_authoring_service.preview_authoring_transfer(store, get_exercise(db, exercise_id), body)


@router.post("/exercises/{exercise_id}/script-transfer-preview", summary="Kiểm ánh xạ kịch bản vào bài đích")
def transfer_preview(
    exercise_id: uuid.UUID, body: ScriptTransferRequest, db: DbSession, store: Store, _: Staff
) -> ScriptTransferPreview:
    return script_authoring_service.preview_transfer(store, get_exercise(db, exercise_id), body)


@router.get("/exercises/{exercise_id}/scripts", summary="Các revision kịch bản của bài (không kèm nội dung)")
def list_scripts(exercise_id: uuid.UUID, db: DbSession, _: Staff) -> list[ScriptVersionSummary]:
    get_exercise(db, exercise_id)
    return [ScriptVersionSummary.model_validate(v) for v in script_service.list_versions(db, exercise_id)]


@router.post(
    "/exercises/{exercise_id}/scripts",
    status_code=status.HTTP_201_CREATED,
    summary="Lưu một revision mới (giảng viên tạo hoặc sửa)",
)
def save_script(
    exercise_id: uuid.UUID, body: ScriptCreate, db: DbSession, store: Store, user: Staff
) -> ScriptVersionOut:
    exercise = get_exercise(db, exercise_id)
    version = script_service.save_revision(db, store, exercise, body.content, user, body.parent_version_id)
    return _version_out(version)


@router.get("/exercises/{exercise_id}/script-draft", summary="Mở bản kịch bản đang soạn")
def get_draft(
    exercise_id: uuid.UUID,
    db: DbSession,
    user: Staff,
    as_authoring: Annotated[
        bool,
        Query(description="Chuyển ngược bản soạn kiểu cũ sang tài liệu soạn authoring/1 (chưa ghi lại)."),
    ] = False,
) -> ScriptDraftOut | None:
    view = script_draft_service.view_draft(db, get_exercise(db, exercise_id), user, as_authoring=as_authoring)
    return ScriptDraftOut.model_validate(view) if view is not None else None


@router.put("/exercises/{exercise_id}/script-draft", summary="Lưu dở kịch bản thủ công")
def save_draft(exercise_id: uuid.UUID, body: ScriptDraftSave, db: DbSession, user: Staff) -> ScriptDraftOut:
    draft = script_draft_service.save_draft(db, get_exercise(db, exercise_id), user, body)
    return ScriptDraftOut.model_validate(script_draft_service.DraftView.of(draft))


@router.delete(
    "/exercises/{exercise_id}/script-draft",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Bỏ bản đang soạn (các phiên bản đã lưu không đổi)",
)
def discard_draft(exercise_id: uuid.UUID, db: DbSession, user: Staff) -> Response:
    script_draft_service.discard_draft(db, get_exercise(db, exercise_id), user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/exercises/{exercise_id}/script-draft/from-version/{version_id}",
    summary="Mở một phiên bản để sửa thành bản đang soạn",
)
def draft_from_version(
    exercise_id: uuid.UUID,
    version_id: uuid.UUID,
    body: ScriptDraftFromVersion,
    db: DbSession,
    user: Staff,
) -> ScriptDraftOut:
    draft = script_draft_service.open_from_version(
        db, get_exercise(db, exercise_id), user, version_id, replace=body.replace
    )
    return ScriptDraftOut.model_validate(script_draft_service.DraftView.of(draft))


@router.post(
    "/exercises/{exercise_id}/script-draft/finalize",
    status_code=status.HTTP_201_CREATED,
    summary="Lưu bản đang soạn thành revision nháp",
)
def finalize_draft(
    exercise_id: uuid.UUID, body: ScriptDraftFinalize, db: DbSession, store: Store, user: Staff
) -> ScriptVersionOut:
    version = script_draft_service.finalize_draft(
        db, store, get_exercise(db, exercise_id), user, body.edit_token
    )
    return _version_out(version)


@router.post(
    "/exercises/{exercise_id}/script-draft/self-check",
    summary="Tự kiểm bản đang soạn trên file đề và đáp án (không lưu phiên bản)",
)
def self_check_draft(
    exercise_id: uuid.UUID, body: ScriptDraftSelfCheck, db: DbSession, store: Store, user: Staff
) -> DraftSelfCheckOut:
    report = script_draft_service.self_check_draft(
        db, store, get_exercise(db, exercise_id), user, body.edit_token
    )
    return DraftSelfCheckOut.model_validate(report)


@router.post(
    "/exercises/{exercise_id}/script-draft/try-out",
    summary="Chấm thử một file bài làm theo bản đang soạn, như Desktop sẽ chấm (không lưu phiên bản)",
)
def try_out_draft(
    exercise_id: uuid.UUID,
    edit_token: Annotated[uuid.UUID, Form()],
    file: UploadFile,
    db: DbSession,
    store: Store,
    settings: AppSettings,
    user: Staff,
) -> dict[str, Any]:
    data = read_limited(file.file, settings.max_upload_bytes, "file")
    exercise = get_exercise(db, exercise_id)
    return script_draft_service.try_out_draft(db, store, exercise, user, edit_token, data)


@router.get("/scripts/{version_id}", summary="Một revision, kèm nội dung và báo cáo tự kiểm")
def get_script(version_id: uuid.UUID, db: DbSession, _: Staff) -> ScriptVersionOut:
    return _version_out(script_service.get_version(db, version_id))


@router.delete(
    "/scripts/{version_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Xóa một bản kịch bản (khi chưa phát hành và chưa có phiên thực hành)",
)
def delete_script(version_id: uuid.UUID, db: DbSession, _: Staff) -> Response:
    script_service.delete_version(db, version_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/scripts/{version_id}/preview-bundle",
    summary="Kịch bản kèm snapshot tham chiếu để chạy thử trên Desktop (mọi trạng thái, kể cả nháp)",
)
def preview_bundle(version_id: uuid.UUID, db: DbSession, store: Store, _: Staff) -> PreviewBundle:
    return script_service.preview_bundle(db, store, script_service.get_version(db, version_id))


@router.post(
    "/scripts/{version_id}/preview-runs",
    status_code=status.HTTP_201_CREATED,
    summary="Desktop ghi kết quả một lần chạy thử phiên bản này trên Excel",
)
def record_preview_run(
    version_id: uuid.UUID, body: PreviewRunCreate, db: DbSession, user: Staff
) -> PreviewRunOut:
    version = script_service.get_version(db, version_id)
    return PreviewRunOut.model_validate(preview_run_service.record_run(db, version, user, body))


@router.get(
    "/scripts/{version_id}/preview-runs",
    summary="Các lần chạy thử phiên bản này trên Excel (mới nhất trước), gắn vào khối của tài liệu soạn",
)
def list_preview_runs(version_id: uuid.UUID, db: DbSession, _: Staff) -> list[PreviewRunOut]:
    return [PreviewRunOut.model_validate(run) for run in preview_run_service.get_version_runs(db, version_id)]


@router.get(
    "/exercises/{exercise_id}/original-starter-file",
    summary="Tải file đề gốc (chưa nhúng mã bài) để giảng viên chạy thử",
    response_class=FileResponse,
)
def original_starter_file(exercise_id: uuid.UUID, db: DbSession, store: Store, _: Staff) -> FileResponse:
    exercise = get_exercise(db, exercise_id)
    return FileResponse(
        store.path(exercise.starter_file_path),
        media_type=XLSX_MEDIA_TYPE,
        filename=f"{exercise.code}-de.xlsx",
    )


@router.post("/scripts/{version_id}/self-check", summary="Chạy lại tự kiểm tầng 3 trên file đề và đáp án")
def self_check(version_id: uuid.UUID, db: DbSession, store: Store, _: Staff) -> dict[str, Any]:
    return script_service.refresh_report(db, store, script_service.get_version(db, version_id))


@router.post(
    "/scripts/{version_id}/try-out",
    summary="Chấm thử một file bài làm theo revision này, như Desktop sẽ chấm",
)
def try_out(
    version_id: uuid.UUID, file: UploadFile, db: DbSession, store: Store, settings: AppSettings, _: Staff
) -> dict[str, Any]:
    data = read_limited(file.file, settings.max_upload_bytes, "file")
    return script_service.try_out(db, store, script_service.get_version(db, version_id), data)


@router.get(
    "/scripts/{version_id}/submission-check",
    summary="Điều kiện gửi duyệt và bằng chứng: tầng 1–3, kết quả chạy thử trên Excel, ghi chú miễn trừ",
)
def submission_check(version_id: uuid.UUID, db: DbSession, store: Store, _: Staff) -> SubmissionCheckOut:
    version = script_service.get_version(db, version_id)
    return SubmissionCheckOut.model_validate(submission_service.submission_check(db, store, version))


@router.post(
    "/scripts/{version_id}/submit", summary="Gửi duyệt (draft → pending_review), kèm ghi chú miễn trừ"
)
def submit(
    version_id: uuid.UUID, db: DbSession, store: Store, _: Staff, body: SubmitRequest | None = None
) -> ScriptVersionSummary:
    waivers = body.waiver_map() if body is not None else None
    version = submission_service.submit(db, store, script_service.get_version(db, version_id), waivers)
    return ScriptVersionSummary.model_validate(version)


@router.post("/scripts/{version_id}/approve", summary="Duyệt (pending_review → approved)")
def approve(version_id: uuid.UUID, db: DbSession, user: Staff) -> ScriptVersionSummary:
    version = script_service.review(db, script_service.get_version(db, version_id), user, approve=True)
    return ScriptVersionSummary.model_validate(version)


@router.post("/scripts/{version_id}/reject", summary="Từ chối kèm góp ý (pending_review → draft)")
def reject(version_id: uuid.UUID, body: RejectRequest, db: DbSession, user: Staff) -> ScriptVersionSummary:
    version = script_service.get_version(db, version_id)
    return ScriptVersionSummary.model_validate(
        script_service.review(db, version, user, approve=False, note=body.note)
    )


@router.post(
    "/scripts/{version_id}/publish",
    summary="Phát hành (approved → published); nhúng mã bài vào file đề; bản phát hành cũ → archived",
)
def publish(version_id: uuid.UUID, db: DbSession, store: Store, _: Staff) -> ScriptVersionSummary:
    version = publish_service.publish(db, store, script_service.get_version(db, version_id))
    return ScriptVersionSummary.model_validate(version)


@router.get(
    "/exercises/{exercise_id}/starter-file",
    summary="Tải file đề ĐÃ NHÚNG mã bài (chỉ có khi đã phát hành) để phát cho học viên",
    response_class=FileResponse,
)
def starter_file(exercise_id: uuid.UUID, db: DbSession, store: Store, user: AnyRole) -> FileResponse:
    path, filename = publish_service.starter_file(db, store, exercise_id, user)
    return FileResponse(path, media_type=XLSX_MEDIA_TYPE, filename=filename)
