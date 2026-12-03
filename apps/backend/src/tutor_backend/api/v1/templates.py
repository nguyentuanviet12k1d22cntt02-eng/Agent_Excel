"""Mẫu kịch bản dùng lại giữa các bài (GĐ9 bước 9.1)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from tutor_backend.api.deps import DbSession, Staff
from tutor_backend.models.enums import TemplateKind
from tutor_backend.schemas.script_template import (
    ScriptTemplateCreate,
    ScriptTemplateOut,
    ScriptTemplateSummary,
    ScriptTemplateUpdate,
)
from tutor_backend.services import template_service

router = APIRouter(tags=["scripts"])


@router.get("/script-templates", summary="Danh sách mẫu kịch bản (không kèm nội dung), mới nhất trước")
def list_templates(
    db: DbSession,
    _: Staff,
    kind: TemplateKind | None = None,
    q: Annotated[str, Query(max_length=200, description="Tìm trong tên và mô tả")] = "",
    include_archived: bool = False,
) -> list[ScriptTemplateSummary]:
    templates = template_service.list_templates(db, kind, q, include_archived)
    return [ScriptTemplateSummary.model_validate(t) for t in templates]


@router.post(
    "/script-templates",
    status_code=status.HTTP_201_CREATED,
    summary="Lưu một hay vài bước, hoặc cả bài, thành mẫu",
)
def create_template(body: ScriptTemplateCreate, db: DbSession, user: Staff) -> ScriptTemplateOut:
    return ScriptTemplateOut.model_validate(template_service.create_template(db, user, body))


@router.get("/script-templates/{template_id}", summary="Một mẫu, kèm tài liệu soạn")
def get_template(template_id: uuid.UUID, db: DbSession, _: Staff) -> ScriptTemplateOut:
    return ScriptTemplateOut.model_validate(template_service.get_template(db, template_id))


@router.patch(
    "/script-templates/{template_id}",
    summary="Đổi tên, mô tả, kỹ năng; lưu trữ hoặc dùng lại (người tạo hoặc quản trị viên)",
)
def update_template(
    template_id: uuid.UUID, body: ScriptTemplateUpdate, db: DbSession, user: Staff
) -> ScriptTemplateOut:
    return ScriptTemplateOut.model_validate(template_service.update_template(db, user, template_id, body))
