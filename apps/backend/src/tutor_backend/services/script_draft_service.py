"""Lưu dở kịch bản và chuyển thành revision nháp qua luồng kiểm tra hiện có."""

import json
import uuid

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from excel_core.script import schema_issues
from tutor_backend.core.errors import ConflictError, InvalidError
from tutor_backend.db.base import utcnow
from tutor_backend.models import Exercise, ScriptDraft, ScriptVersion, User
from tutor_backend.schemas.script import ScriptDraftSave
from tutor_backend.services import script_service
from tutor_backend.services.storage import FileStore

MAX_DRAFT_BYTES = 1024 * 1024


def get_draft(db: Session, exercise_id: uuid.UUID, author_id: uuid.UUID) -> ScriptDraft | None:
    return db.get(ScriptDraft, (exercise_id, author_id), populate_existing=True)


def _conflict() -> ConflictError:
    return ConflictError("Bản đang soạn đã thay đổi ở một cửa sổ khác.", code="script_draft_conflict")


def _same_content(draft: ScriptDraft, body: ScriptDraftSave) -> bool:
    # So sánh kiểu giá trị JSON vì Python coi True và 1 là bằng nhau.
    return json.dumps(draft.content, sort_keys=True) == json.dumps(body.content, sort_keys=True)


def save_draft(db: Session, exercise: Exercise, user: User, body: ScriptDraftSave) -> ScriptDraft:
    exercise_id, author_id = exercise.id, user.id
    validate_draft_content(body.content, exercise.code)
    identity = (exercise_id, author_id)
    current = get_draft(db, *identity)
    if current is not None and _same_content(current, body):
        # Yêu cầu gửi lại sau khi mất phản hồi không cần tạo mã lưu mới.
        return current
    if (current.edit_token if current else None) != body.expected_token:
        raise _conflict()

    token, saved_at = uuid.uuid4(), utcnow()
    if current is None:
        saved = ScriptDraft(
            exercise_id=exercise_id,
            author_id=author_id,
            edit_token=token,
            content=body.content,
            updated_at=saved_at,
        )
        db.add(saved)
    else:
        saved = db.scalars(
            update(ScriptDraft)
            .where(
                ScriptDraft.exercise_id == exercise_id,
                ScriptDraft.author_id == author_id,
                ScriptDraft.edit_token == body.expected_token,
            )
            .values(edit_token=token, content=body.content, updated_at=saved_at)
            .returning(ScriptDraft)
            .execution_options(populate_existing=True)
        ).one_or_none()
        if saved is None:
            db.rollback()
            latest = get_draft(db, *identity)
            if latest is not None and _same_content(latest, body):
                return latest
            raise _conflict()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # Hai tab có thể cùng tạo bản đầu tiên. Chỉ chấp nhận lại nếu nội dung trùng.
        saved = get_draft(db, *identity)
        if saved is not None and _same_content(saved, body):
            return saved
        if saved is not None:
            raise _conflict() from None
        raise
    return saved


def validate_draft_content(content: dict, exercise_code: str | None = None) -> None:
    """Kiểm kích thước, hình dạng bản soạn và mã bài khi đã gắn vào bài tập."""
    try:
        size = len(json.dumps(content, ensure_ascii=False, allow_nan=False).encode("utf-8"))
    except (ValueError, RecursionError) as exc:
        raise InvalidError("Nội dung bản đang soạn không hợp lệ.", code="script_draft_invalid") from exc
    if size > MAX_DRAFT_BYTES:
        raise InvalidError("Bản đang soạn vượt quá 1 MB.", code="script_draft_too_large")
    issues = schema_issues(content, allow_incomplete=True)
    if issues:
        raise InvalidError(
            "Cấu trúc bản đang soạn không hợp lệ.",
            code="script_draft_invalid",
            errors=[{"path": issue.path, "message": issue.message} for issue in issues],
        )
    if exercise_code is not None and content["exercise"]["id"] != exercise_code:
        raise InvalidError("Kịch bản không thuộc bài tập này", code="exercise_mismatch")


def _saved_revision(
    db: Session, exercise_id: uuid.UUID, author_id: uuid.UUID, token: uuid.UUID
) -> ScriptVersion | None:
    version = db.get(ScriptVersion, token)
    if version is not None and version.exercise_id == exercise_id and version.created_by == author_id:
        return version
    return None


def finalize_draft(
    db: Session, store: FileStore, exercise: Exercise, user: User, token: uuid.UUID
) -> ScriptVersion:
    exercise_id, author_id = exercise.id, user.id
    if saved := _saved_revision(db, exercise_id, author_id, token):
        return saved
    # Giữ cùng thứ tự khóa với luồng xóa bài và tạo revision từ trình soạn cũ.
    db.execute(select(Exercise.id).where(Exercise.id == exercise_id).with_for_update())
    # Xóa có điều kiện để chỉ tạo revision từ đúng bản đã lưu. Nếu tự kiểm hoặc lưu thất bại,
    # transaction được rollback và giảng viên vẫn mở lại được bản đang soạn.
    content = db.execute(
        delete(ScriptDraft)
        .where(
            ScriptDraft.exercise_id == exercise_id,
            ScriptDraft.author_id == author_id,
            ScriptDraft.edit_token == token,
        )
        .returning(ScriptDraft.content)
    ).scalar_one_or_none()
    if content is None:
        if saved := _saved_revision(db, exercise_id, author_id, token):
            return saved
        raise _conflict()
    return script_service.save_revision(db, store, exercise, content, user, None, version_id=token)
