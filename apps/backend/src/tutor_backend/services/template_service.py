"""Mẫu kịch bản dùng lại giữa các bài (GĐ9 bước 9.1).

Mẫu là tài liệu soạn `authoring/1`: Backend chỉ kiểm cấu trúc (lược đồ authoring) và kích thước, không biên
dịch, vì mẫu tách khỏi bài gốc nên trang tính, vùng ô có thể chưa khớp bài sẽ dùng; bộ biên dịch báo lỗi
khi mẫu đã được áp dụng vào bản đang soạn. Áp dụng mẫu làm trên Web (chèn bản sao với mã mới) nên mẫu gốc
không đổi.

Giảng viên nào cũng thấy và dùng được mọi mẫu; chỉ người tạo hoặc quản trị viên sửa, lưu trữ được.
"""

import json
import uuid
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from excel_core.authoring import FORMAT, authoring_schema_issues
from tutor_backend.core.errors import ForbiddenError, InvalidError, NotFoundError
from tutor_backend.db.base import utcnow
from tutor_backend.models import ScriptTemplate, User
from tutor_backend.models.enums import Role, TemplateKind
from tutor_backend.schemas.script_template import ScriptTemplateCreate, ScriptTemplateUpdate

MAX_TEMPLATE_BYTES = 1024 * 1024


def _step_count(doc: dict[str, Any]) -> int:
    return sum(len(group.get("steps", [])) for group in doc.get("groups", []))


def _check(kind: TemplateKind, doc: dict[str, Any]) -> int:
    try:
        size = len(json.dumps(doc, ensure_ascii=False, allow_nan=False).encode("utf-8"))
    except (ValueError, RecursionError) as exc:
        raise InvalidError("Nội dung mẫu không hợp lệ", code="template_invalid") from exc
    if size > MAX_TEMPLATE_BYTES:
        raise InvalidError("Mẫu vượt quá 1 MB", code="template_too_large")
    if doc.get("format") != FORMAT:
        errors = [{"path": "/authoring/format", "message": f"phải là {FORMAT}"}]
        raise InvalidError("Mẫu phải là tài liệu soạn", code="template_invalid", errors=errors)
    issues = authoring_schema_issues(doc)
    if issues:
        errors = [{"path": f"/authoring{issue.path}", "message": issue.message} for issue in issues[:20]]
        raise InvalidError("Mẫu sai cấu trúc tài liệu soạn", code="template_invalid", errors=errors)
    steps = _step_count(doc)
    if kind == TemplateKind.STEPS and steps == 0:
        errors = [{"path": "/authoring/groups", "message": "mẫu bước cần ít nhất một bước"}]
        raise InvalidError("Mẫu bước chưa có bước nào", code="template_invalid", errors=errors)
    return steps


def create_template(db: Session, user: User, body: ScriptTemplateCreate) -> ScriptTemplate:
    steps = _check(body.kind, body.authoring)
    template = ScriptTemplate(
        kind=body.kind,
        title=body.title.strip(),
        description=(body.description or "").strip() or None,
        skills=list(dict.fromkeys(body.skills)),
        authoring=body.authoring,
        step_count=steps,
        created_by=user.id,
    )
    db.add(template)
    db.commit()
    return template


def list_templates(
    db: Session, kind: TemplateKind | None = None, q: str = "", include_archived: bool = False
) -> list[ScriptTemplate]:
    query = select(ScriptTemplate).order_by(ScriptTemplate.created_at.desc())
    if kind is not None:
        query = query.where(ScriptTemplate.kind == kind)
    if not include_archived:
        query = query.where(ScriptTemplate.archived_at.is_(None))
    if q.strip():
        pattern = f"%{q.strip()}%"
        query = query.where(
            or_(ScriptTemplate.title.ilike(pattern), ScriptTemplate.description.ilike(pattern))
        )
    return list(db.scalars(query))


def get_template(db: Session, template_id: uuid.UUID) -> ScriptTemplate:
    template = db.get(ScriptTemplate, template_id, populate_existing=True)
    if template is None:
        raise NotFoundError("Không tìm thấy mẫu", code="template_not_found")
    return template


def update_template(
    db: Session, user: User, template_id: uuid.UUID, body: ScriptTemplateUpdate
) -> ScriptTemplate:
    template = get_template(db, template_id)
    if user.role != Role.ADMIN and template.created_by != user.id:
        raise ForbiddenError("Chỉ người tạo mẫu hoặc quản trị viên sửa được mẫu", code="template_forbidden")
    if body.title is not None:
        template.title = body.title.strip()
    if "description" in body.model_fields_set:
        template.description = (body.description or "").strip() or None
    if body.skills is not None:
        template.skills = list(dict.fromkeys(body.skills))
    if body.archived is not None:
        template.archived_at = utcnow() if body.archived else None
    db.commit()
    return template
