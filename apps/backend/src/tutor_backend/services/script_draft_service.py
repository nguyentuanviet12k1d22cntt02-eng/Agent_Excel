"""Lưu dở kịch bản thủ công và chuyển thành revision nháp (docs/thiet-ke/soan-thu-cong.md mục 5–6).

Bản đang soạn có hai định dạng:
- `authoring/1`: tài liệu soạn của trình soạn mới. Mỗi lần lưu được biên dịch bằng `excel_core.authoring`;
  lỗi gắn khối trả về cho Web, kịch bản v1 biên dịch được lưu trong `compiled`.
- `tutor-script/1`: bản soạn kiểu cũ (kịch bản v1 cho phép còn trống), chỉ còn trong dữ liệu lưu trước
  bước 1.6: đọc được (`as_authoring` chuyển ngược), chốt được, không nhận lưu thêm.
"""

import json
import tempfile
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from excel_core.authoring import (
    FORMAT,
    authoring_schema_issues,
    compile_authoring,
    decompile_script,
    draft_self_check,
    draft_try_out,
)
from excel_core.script import schema_issues, validate_script
from tutor_backend.core.errors import ConflictError, InvalidError, NotFoundError
from tutor_backend.db.base import utcnow
from tutor_backend.models import Exercise, ScriptDraft, ScriptVersion, User
from tutor_backend.models.script_draft import LEGACY_FORMAT
from tutor_backend.schemas.script import ScriptDraftSave
from tutor_backend.services import script_service
from tutor_backend.services.storage import FileStore
from tutor_backend.services.uploads import require_type
from tutor_backend.services.workbook_job import workbook_job

MAX_DRAFT_BYTES = 1024 * 1024

type Json = dict[str, Any]


@dataclass(frozen=True)
class DraftView:
    """Bản đang soạn trả cho Web (có thể là bản chuyển ngược chưa lưu từ bản kiểu cũ)."""

    edit_token: uuid.UUID
    updated_at: datetime
    format: str
    content: Json
    base_version_id: uuid.UUID | None = None
    saved_count: int = 0
    compiled_ok: bool = False
    issues: list[Json] = field(default_factory=list)

    @classmethod
    def of(cls, draft: ScriptDraft) -> DraftView:
        return cls(
            edit_token=draft.edit_token,
            updated_at=draft.updated_at,
            format=draft.format,
            content=draft.content,
            base_version_id=draft.base_version_id,
            saved_count=draft.saved_count,
            compiled_ok=draft.compiled is not None,
            issues=list(draft.issues),
        )


@dataclass(frozen=True)
class _Prepared:
    format: str
    compiled: Json | None
    issues: list[Json]


def get_draft(db: Session, exercise_id: uuid.UUID, author_id: uuid.UUID) -> ScriptDraft | None:
    return db.get(ScriptDraft, (exercise_id, author_id), populate_existing=True)


def view_draft(
    db: Session, exercise: Exercise, user: User, *, as_authoring: bool = False
) -> DraftView | None:
    """Mở bản đang soạn. `as_authoring`: bản kiểu cũ đủ cấu trúc v1 được chuyển ngược (chưa ghi lại; lần lưu
    kế tiếp mới ghi dạng authoring/1). Bản kiểu cũ còn dở thì trả nguyên, `format` cho Web biết."""
    draft = get_draft(db, exercise.id, user.id)
    if draft is None:
        return None
    view = DraftView.of(draft)
    if not as_authoring or draft.format != LEGACY_FORMAT or not validate_script(draft.content).schema_ok:
        return view
    doc = decompile_script(draft.content)
    result = compile_authoring(doc, exercise.code)
    return DraftView(
        edit_token=view.edit_token,
        updated_at=view.updated_at,
        format=FORMAT,
        content=doc,
        base_version_id=view.base_version_id,
        saved_count=view.saved_count,
        compiled_ok=result.ok,
        issues=[issue.to_dict() for issue in result.issues],
    )


def _conflict() -> ConflictError:
    return ConflictError("Bản đang soạn đã thay đổi ở một cửa sổ khác.", code="script_draft_conflict")


def _same_content(draft: ScriptDraft, body: ScriptDraftSave) -> bool:
    # So sánh kiểu giá trị JSON vì Python coi True và 1 là bằng nhau.
    return json.dumps(draft.content, sort_keys=True) == json.dumps(body.content, sort_keys=True)


def _check_size(content: Json) -> None:
    try:
        size = len(json.dumps(content, ensure_ascii=False, allow_nan=False).encode("utf-8"))
    except (ValueError, RecursionError) as exc:
        raise InvalidError("Nội dung bản đang soạn không hợp lệ.", code="script_draft_invalid") from exc
    if size > MAX_DRAFT_BYTES:
        raise InvalidError("Bản đang soạn vượt quá 1 MB.", code="script_draft_too_large")


def _prepare(content: Json, exercise: Exercise) -> _Prepared:
    """Kiểm và biên dịch nội dung gửi lên theo định dạng của nó."""
    _check_size(content)
    if content.get("format") != FORMAT:
        # Trình soạn cũ (lưu kịch bản v1 còn dở) đã thay bằng tài liệu soạn từ bước 1.6; bản cũ trong CSDL vẫn
        # mở được (chuyển ngược) và chốt được, chỉ không nhận lưu thêm theo kiểu cũ.
        raise InvalidError(
            "Trình soạn chỉ nhận tài liệu soạn authoring/1. Tải lại trang để dùng trình soạn mới.",
            code="script_draft_format",
        )
    structure = authoring_schema_issues(content)
    if structure:
        raise InvalidError(
            "Cấu trúc tài liệu soạn không hợp lệ.",
            code="script_draft_invalid",
            errors=[{"path": issue.path, "message": issue.message} for issue in structure],
        )
    result = compile_authoring(content, exercise.code)
    return _Prepared(FORMAT, result.script, [issue.to_dict() for issue in result.issues])


def save_draft(db: Session, exercise: Exercise, user: User, body: ScriptDraftSave) -> ScriptDraft:
    exercise_id, author_id = exercise.id, user.id
    prepared = _prepare(body.content, exercise)
    identity = (exercise_id, author_id)
    current = get_draft(db, *identity)
    if current is not None and _same_content(current, body):
        # Yêu cầu gửi lại sau khi mất phản hồi không cần tạo mã lưu mới.
        return current
    if (current.edit_token if current else None) != body.expected_token:
        raise _conflict()

    token, saved_at = uuid.uuid4(), utcnow()
    values = {
        "edit_token": token,
        "format": prepared.format,
        "content": body.content,
        "compiled": prepared.compiled,
        "issues": prepared.issues,
        "updated_at": saved_at,
    }
    if current is None:
        saved = ScriptDraft(exercise_id=exercise_id, author_id=author_id, saved_count=1, **values)
        db.add(saved)
    else:
        saved = db.scalars(
            update(ScriptDraft)
            .where(
                ScriptDraft.exercise_id == exercise_id,
                ScriptDraft.author_id == author_id,
                ScriptDraft.edit_token == body.expected_token,
            )
            .values(saved_count=ScriptDraft.saved_count + 1, **values)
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


def open_from_version(
    db: Session, exercise: Exercise, user: User, version_id: uuid.UUID, *, replace: bool
) -> ScriptDraft:
    """Mở một phiên bản để sửa: tạo bản đang soạn có base_version_id (quyết định Q1 trong thiết kế)."""
    version = db.get(ScriptVersion, version_id)
    if version is None or version.exercise_id != exercise.id:
        raise NotFoundError("Không tìm thấy bản kịch bản của bài này", code="script_not_found")
    current = get_draft(db, exercise.id, user.id)
    if current is not None and not replace:
        raise ConflictError(
            "Bạn đang có một bản đang soạn khác cho bài này.",
            code="script_draft_exists",
            errors=[{"path": "/replace", "message": "gửi replace = true để thay bản đang soạn"}],
        )
    doc = version.authoring if version.authoring is not None else decompile_script(version.content)
    result = compile_authoring(doc, exercise.code)
    if current is not None:
        db.delete(current)
        db.flush()
    draft = ScriptDraft(
        exercise_id=exercise.id,
        author_id=user.id,
        edit_token=uuid.uuid4(),
        format=FORMAT,
        content=doc,
        base_version_id=version.id,
        compiled=result.script,
        issues=[issue.to_dict() for issue in result.issues],
        saved_count=0,
        updated_at=utcnow(),
    )
    db.add(draft)
    db.commit()
    return draft


def discard_draft(db: Session, exercise: Exercise, user: User) -> None:
    """Bỏ bản đang soạn (không ảnh hưởng các phiên bản đã lưu). Không có bản nào thì cũng coi là xong."""
    db.execute(
        delete(ScriptDraft).where(ScriptDraft.exercise_id == exercise.id, ScriptDraft.author_id == user.id)
    )
    db.commit()


def validate_draft_content(content: dict, exercise_code: str | None = None) -> None:
    """Bản soạn kiểu cũ (kịch bản v1): kiểm kích thước, hình dạng và mã bài khi đã gắn vào bài tập."""
    _check_size(content)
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
    # Xóa có điều kiện để chỉ tạo revision từ đúng bản đã lưu. Nếu biên dịch, kiểm hoặc lưu thất bại,
    # phiên CSDL đóng mà không commit nên giảng viên vẫn mở lại được bản đang soạn.
    row = db.execute(
        delete(ScriptDraft)
        .where(
            ScriptDraft.exercise_id == exercise_id,
            ScriptDraft.author_id == author_id,
            ScriptDraft.edit_token == token,
        )
        .returning(ScriptDraft.format, ScriptDraft.content, ScriptDraft.base_version_id)
    ).one_or_none()
    if row is None:
        if saved := _saved_revision(db, exercise_id, author_id, token):
            return saved
        raise _conflict()
    fmt, content, base_version_id = row
    if fmt != FORMAT:
        return script_service.save_revision(db, store, exercise, content, user, None, version_id=token)
    result = compile_authoring(content, exercise.code)
    if result.script is None:
        raise InvalidError(
            "Bản đang soạn còn lỗi, chưa lưu thành phiên bản được.",
            code="script_draft_invalid",
            errors=[issue.to_dict() for issue in result.errors],
        )
    if base_version_id is not None and db.get(ScriptVersion, base_version_id) is None:
        base_version_id = None
    return script_service.save_revision(
        db, store, exercise, result.script, user, base_version_id, version_id=token, authoring=content
    )


def _current_authoring(db: Session, exercise: Exercise, user: User, token: uuid.UUID) -> Json:
    """Tài liệu soạn đúng lần lưu `token` (409 khi đã đổi ở cửa sổ khác hoặc không còn bản đang soạn)."""
    draft = get_draft(db, exercise.id, user.id)
    if draft is None or draft.edit_token != token:
        raise _conflict()
    if draft.format != FORMAT:
        raise InvalidError(
            "Bản đang soạn kiểu cũ chưa kiểm được: mở lại trên trình soạn để chuyển sang sơ đồ mới.",
            code="script_draft_legacy",
        )
    return draft.content


@workbook_job
def self_check_draft(db: Session, store: FileStore, exercise: Exercise, user: User, token: uuid.UUID) -> Json:
    """Tự kiểm bản đang soạn trên file đề và đáp án (GĐ8 bước 8.1). Chỉ đọc: không lưu, không chặn lưu."""
    content = _current_authoring(db, exercise, user, token)
    report = draft_self_check(
        content,
        exercise.code,
        store.path(exercise.starter_file_path),
        store.path(exercise.solution_file_path),
    )
    return report.to_dict()


@workbook_job
def try_out_draft(
    db: Session, store: FileStore, exercise: Exercise, user: User, token: uuid.UUID, data: bytes
) -> Json:
    """Chấm thử file bài làm theo bản đang soạn (GĐ8 bước 8.2), như `/scripts/{id}/try-out`. Chỉ đọc."""
    content = _current_authoring(db, exercise, user, token)
    require_type(data, {"xlsx"}, "file")
    with tempfile.TemporaryDirectory(prefix="tutor-try-") as folder:
        current = Path(folder) / "bai-lam.xlsx"
        current.write_bytes(data)
        try:
            result = draft_try_out(
                content,
                exercise.code,
                current,
                store.path(exercise.starter_file_path),
                store.path(exercise.solution_file_path),
            )
        except (InvalidFileException, zipfile.BadZipFile, KeyError, ValueError) as exc:
            raise InvalidError(
                "Không đọc được file bài làm",
                code="file_invalid",
                errors=[{"path": "/file", "message": "không phải file .xlsx hợp lệ"}],
            ) from exc
    return result.to_dict()
