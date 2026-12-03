"""Schema mẫu kịch bản (openapi.yaml: ScriptTemplate, ScriptTemplateSummary, ScriptTemplateCreate…)."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, Field

from tutor_backend.models.enums import TemplateKind
from tutor_backend.schemas.common import ApiModel

Skill = Annotated[str, Field(min_length=1, max_length=60)]


class ScriptTemplateCreate(BaseModel):
    kind: TemplateKind
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)
    skills: list[Skill] = Field(default_factory=list, max_length=20)
    authoring: dict[str, Any] = Field(description="Tài liệu soạn authoring/1 của mẫu")


class ScriptTemplateUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)
    skills: list[Skill] | None = Field(None, max_length=20)
    archived: bool | None = Field(None, description="true: lưu trữ (ẩn khỏi danh sách); false: dùng lại")


class ScriptTemplateSummary(ApiModel):
    id: uuid.UUID
    kind: TemplateKind
    title: str
    description: str | None = None
    skills: list[str]
    step_count: int
    created_by: uuid.UUID | None = None
    created_by_name: str | None = None
    created_at: datetime
    archived_at: datetime | None = None


class ScriptTemplateOut(ScriptTemplateSummary):
    authoring: dict[str, Any]
