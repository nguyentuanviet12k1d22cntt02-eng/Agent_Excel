"""Revision kịch bản và vòng đời duyệt (csdl.md 2.3, luoc-do-kich-ban.md mục 4.2, T5.6).

- Mỗi lần lưu là một revision mới, không sửa đè; nội dung bản đã duyệt/phát hành không bao giờ đổi.
- Trạng thái: draft → pending_review → approved → published → archived; từ chối: pending_review → draft.
- Lưu chỉ cần qua tầng 1–2 (lược đồ, tham chiếu chéo); tự kiểm trên file (tầng 3) không chạy khi lưu.
- Gửi duyệt (GĐ8 bước 8.4) cần thêm tầng 3 đạt hoặc có ghi chú miễn trừ, và điều kiện chỉ chấm được trên
  Desktop đã đạt khi chạy thử trên Excel: xem `submission_service`.
"""

import tempfile
import uuid
import zipfile
from pathlib import Path
from typing import Any

from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, load_only

from excel_core.authoring import decompile_script
from excel_core.script import self_check_files, validate_script
from excel_core.script.grade import grade_files
from tutor_backend.core.errors import ConflictError, InvalidError, NotFoundError
from tutor_backend.db.base import utcnow
from tutor_backend.models import Exercise, PracticeSession, ScriptVersion, User
from tutor_backend.models.enums import ScriptOrigin, ScriptStatus
from tutor_backend.schemas.script import PreviewBundle
from tutor_backend.services.exercise_service import SUMMARY_COLUMNS
from tutor_backend.services.storage import FileStore
from tutor_backend.services.uploads import require_type
from tutor_backend.services.workbook_job import workbook_job

TRANSITIONS: dict[str, tuple[frozenset[ScriptStatus], ScriptStatus]] = {
    "submit": (frozenset({ScriptStatus.DRAFT}), ScriptStatus.PENDING_REVIEW),
    "approve": (frozenset({ScriptStatus.PENDING_REVIEW}), ScriptStatus.APPROVED),
    "reject": (frozenset({ScriptStatus.PENDING_REVIEW}), ScriptStatus.DRAFT),
    "publish": (frozenset({ScriptStatus.APPROVED}), ScriptStatus.PUBLISHED),
}
_ACTION_NAMES = {"submit": "gửi duyệt", "approve": "duyệt", "reject": "từ chối", "publish": "phát hành"}


def next_revision(db: Session, exercise_id: uuid.UUID) -> int:
    current = db.scalar(
        select(func.max(ScriptVersion.revision)).where(ScriptVersion.exercise_id == exercise_id)
    )
    return (current or 0) + 1


def create_version(
    db: Session,
    exercise: Exercise,
    content: dict[str, Any],
    *,
    origin: ScriptOrigin,
    created_by: uuid.UUID | None,
    report: dict[str, Any] | None = None,
    parent_version_id: uuid.UUID | None = None,
    version_id: uuid.UUID | None = None,
    authoring: dict[str, Any] | None = None,
) -> ScriptVersion:
    """Lưu một revision nháp mới; `revision` trong nội dung khớp số revision trong CSDL."""
    revision = next_revision(db, exercise.id)
    content = {**content, "revision": revision}
    version = ScriptVersion(
        id=version_id or uuid.uuid4(),
        exercise_id=exercise.id,
        revision=revision,
        schema_version=str(content.get("schema_version", "1")),
        status=ScriptStatus.DRAFT,
        origin=origin,
        content=content,
        self_check_report=report,
        parent_version_id=parent_version_id,
        created_by=created_by,
        authoring=authoring,
    )
    db.add(version)
    db.flush()
    return version


def get_version(db: Session, version_id: uuid.UUID) -> ScriptVersion:
    version = db.get(ScriptVersion, version_id, populate_existing=True)
    if version is None:
        raise NotFoundError("Không tìm thấy revision kịch bản", code="script_not_found")
    return version


def list_versions(db: Session, exercise_id: uuid.UUID) -> list[ScriptVersion]:
    """Các bản của một bài, chỉ có cột tóm tắt (đọc `content` sẽ báo lỗi)."""
    query = (
        select(ScriptVersion)
        .options(load_only(*SUMMARY_COLUMNS, raiseload=True))
        .where(ScriptVersion.exercise_id == exercise_id)
        .order_by(ScriptVersion.revision.desc())
    )
    return list(db.scalars(query))


def validation_report(content: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Báo cáo tầng 1–2 (lược đồ, tham chiếu chéo) và danh sách lỗi chặn gửi duyệt.

    Web chỉ soạn quy trình nên lưu và gửi duyệt không mở file đề/đáp án; việc chấm trên file
    do Desktop làm khi chạy thử.
    """
    validation = validate_script(content)
    report: dict[str, Any] = {
        "schema_ok": validation.schema_ok,
        "cross_reference_errors": [str(i) for i in validation.cross_reference_issues],
    }
    return report, [str(i) for i in validation.schema_issues + validation.cross_reference_issues]


@workbook_job
def full_report(content: dict[str, Any], starter: Path, solution: Path) -> tuple[dict[str, Any], list[str]]:
    """Báo cáo đủ 3 tầng (SelfCheckReport trong openapi.yaml), chỉ chạy khi gọi tay `/self-check`."""
    report, blocking = validation_report(content)
    if report["schema_ok"]:
        self_check = self_check_files(content, starter, solution)
        report |= self_check.to_dict()
        blocking += list(self_check.errors)
    return report, blocking


def exercise_files(store: FileStore, exercise: Exercise) -> tuple[Path, Path]:
    return store.path(exercise.starter_file_path), store.path(exercise.solution_file_path)


def save_revision(
    db: Session,
    store: FileStore,
    exercise: Exercise,
    content: dict[str, Any],
    user: User,
    parent_version_id: uuid.UUID | None,
    *,
    version_id: uuid.UUID | None = None,
    authoring: dict[str, Any] | None = None,
) -> ScriptVersion:
    """Giảng viên lưu bản mới (tạo hoặc sửa). Chỉ kiểm tầng 1–2, không chấm trên file.

    `authoring`: tài liệu soạn sinh ra `content` (trình soạn thủ công), lưu kèm để mở lại đúng như trên sơ đồ.
    """
    if content.get("exercise", {}).get("id") != exercise.code:
        errors = [{"path": "/exercise/id", "message": f"phải là mã bài {exercise.code}"}]
        raise InvalidError("Kịch bản không thuộc bài tập này", code="exercise_mismatch", errors=errors)
    validation = validate_script(content)
    if not validation.ok:
        errors = [
            {"path": i.path, "message": i.message}
            for i in validation.schema_issues + validation.cross_reference_issues
        ]
        raise InvalidError("Kịch bản không hợp lệ", code="script_invalid", errors=errors)
    origin = ScriptOrigin.TEACHER
    if parent_version_id is not None:
        parent = get_version(db, parent_version_id)
        if parent.exercise_id != exercise.id:
            raise InvalidError("Revision gốc thuộc bài khác", code="parent_mismatch")
        if parent.origin in (ScriptOrigin.AI, ScriptOrigin.AI_EDITED):
            origin = ScriptOrigin.AI_EDITED  # giữ nguồn gốc của bản nháp AI đã lưu
    report, _ = validation_report(content)
    # Đồng bộ cấp số revision giữa các giảng viên soạn cùng một bài trên PostgreSQL.
    db.execute(select(Exercise.id).where(Exercise.id == exercise.id).with_for_update())
    version = create_version(
        db,
        exercise,
        content,
        origin=origin,
        created_by=user.id,
        report=report,
        parent_version_id=parent_version_id,
        version_id=version_id,
        authoring=authoring,
    )
    db.commit()
    return version


@workbook_job
def try_out(db: Session, store: FileStore, version: ScriptVersion, data: bytes) -> dict[str, Any]:
    """Chấm thử một file bài làm theo revision này, như Desktop sẽ chấm (thử trước khi phát hành)."""
    require_type(data, {"xlsx"}, "file")
    exercise = db.get(Exercise, version.exercise_id)
    if exercise is None:
        raise NotFoundError("Không tìm thấy bài tập", code="exercise_not_found")
    with tempfile.TemporaryDirectory(prefix="tutor-try-") as folder:
        current = Path(folder) / "bai-lam.xlsx"
        current.write_bytes(data)
        try:
            report = grade_files(version.content, current, *exercise_files(store, exercise))
        except (InvalidFileException, zipfile.BadZipFile, KeyError, ValueError) as exc:
            raise InvalidError(
                "Không đọc được file bài làm",
                code="file_invalid",
                errors=[{"path": "/file", "message": "không phải file .xlsx hợp lệ"}],
            ) from exc
    return report.to_dict()


def preview_bundle(db: Session, store: FileStore, version: ScriptVersion) -> PreviewBundle:
    """Kịch bản, snapshot tham chiếu cho chế độ chạy thử của Desktop (như gói học viên nhận khi phát hành)."""
    from tutor_backend.services.desktop_service import reference_snapshots  # noqa: PLC0415 — tránh vòng import

    exercise = db.get(Exercise, version.exercise_id)
    if exercise is None:
        raise NotFoundError("Không tìm thấy bài tập", code="exercise_not_found")
    return PreviewBundle(
        version_id=version.id,
        exercise_id=exercise.id,
        exercise_code=exercise.code,
        exercise_title=exercise.title,
        revision=version.revision,
        status=ScriptStatus(version.status),
        content=version.content,
        references=reference_snapshots(store, exercise, version),
    )


def refresh_report(db: Session, store: FileStore, version: ScriptVersion) -> dict[str, Any]:
    exercise = db.get(Exercise, version.exercise_id)
    if exercise is None:
        raise NotFoundError("Không tìm thấy bài tập", code="exercise_not_found")
    report, _ = full_report(version.content, *exercise_files(store, exercise))
    submission = (version.self_check_report or {}).get("submission")
    if submission is not None:
        report["submission"] = submission  # giữ ghi chú miễn trừ của lần gửi duyệt
    version.self_check_report = report
    db.commit()
    return report


def transition(version: ScriptVersion, action: str) -> ScriptStatus:
    allowed, target = TRANSITIONS[action]
    if version.status not in allowed:
        raise ConflictError(
            f"Không {_ACTION_NAMES[action]} được bản đang ở trạng thái {version.status}",
            code="invalid_transition",
        )
    return target


def review(
    db: Session, version: ScriptVersion, user: User, *, approve: bool, note: str | None = None
) -> ScriptVersion:
    version.status = transition(version, "approve" if approve else "reject")
    version.reviewed_by, version.reviewed_at, version.review_note = user.id, utcnow(), note
    db.commit()
    db.expire(version, ["reviewer"])  # quan hệ chỉ đọc: nạp lại theo người duyệt mới
    return version


def delete_version(db: Session, version_id: uuid.UUID) -> None:
    """Xóa một revision kịch bản nếu chưa phát hành và chưa có học viên làm."""
    version = get_version(db, version_id)
    if version.status == ScriptStatus.PUBLISHED:
        raise ConflictError("Không xóa được bản kịch bản đang phát hành", code="script_published")
    sessions = db.scalar(select(func.count()).where(PracticeSession.script_version_id == version.id)) or 0
    if sessions:
        raise ConflictError(
            f"Bản kịch bản đã có {sessions} phiên thực hành, không xóa được", code="script_in_use"
        )
    db.execute(
        update(ScriptVersion)
        .where(ScriptVersion.parent_version_id == version.id)
        .values(parent_version_id=None)
    )
    db.delete(version)
    db.commit()


def authoring_of(version: ScriptVersion) -> dict[str, Any] | None:
    """Tài liệu soạn để mở bản này trên sơ đồ: bản soạn bằng trình soạn mới có sẵn; bản cũ hoặc bản AI thì
    chuyển ngược từ kịch bản (không ghi lại). Kịch bản sai lược đồ v1 thì không chuyển được (None)."""
    if version.authoring is not None:
        return version.authoring
    if not validate_script(version.content).schema_ok:
        return None
    return decompile_script(version.content)
