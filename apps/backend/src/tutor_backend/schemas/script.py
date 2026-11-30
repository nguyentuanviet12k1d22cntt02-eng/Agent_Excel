"""Schema revision kịch bản (openapi.yaml: ScriptVersionSummary, ScriptVersion)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from tutor_backend.models.enums import ScriptOrigin, ScriptStatus
from tutor_backend.schemas.common import ApiModel


class ScriptVersionSummary(ApiModel):
    id: uuid.UUID
    exercise_id: uuid.UUID
    revision: int
    status: ScriptStatus
    origin: ScriptOrigin
    parent_version_id: uuid.UUID | None = None
    created_at: datetime
    created_by: uuid.UUID | None = None
    created_by_name: str | None = None
    reviewed_by: uuid.UUID | None = None
    reviewed_by_name: str | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None
    published_at: datetime | None = None


class ScriptVersionOut(ScriptVersionSummary):
    content: dict[str, Any]
    self_check_report: dict[str, Any] | None = None
    authoring: dict[str, Any] | None = Field(
        None,
        description="Tài liệu soạn để vẽ sơ đồ (bản cũ chuyển ngược khi đọc); null nếu sai lược đồ.",
    )


class ScriptCreate(BaseModel):
    """Lưu revision mới; nội dung kiểm theo lược đồ v1 ở service (lỗi trả về kèm đường dẫn JSON)."""

    parent_version_id: uuid.UUID | None = None
    content: dict[str, Any]


class AuthoringIssueOut(BaseModel):
    """Lỗi hoặc cảnh báo của tài liệu soạn, gắn vị trí trong tài liệu (soan-thu-cong.md mục 3.3)."""

    level: Literal["error", "warning"]
    code: str
    path: str
    message: str
    block_id: str | None = None


class ScriptDraftOut(ApiModel):
    edit_token: uuid.UUID
    updated_at: datetime
    format: Literal["authoring/1", "tutor-script/1"] = Field(
        description="authoring/1: tài liệu soạn; tutor-script/1: bản soạn kiểu cũ (kịch bản v1 còn dở)."
    )
    content: dict[str, Any]
    base_version_id: uuid.UUID | None = Field(None, description="Phiên bản đang được sửa; null là soạn mới.")
    saved_count: int = 0
    compiled_ok: bool = Field(False, description="Biên dịch được thành kịch bản v1 (không còn lỗi).")
    issues: list[AuthoringIssueOut] = []


class ScriptDraftFromVersion(BaseModel):
    replace: bool = Field(False, description="Thay bản đang soạn hiện có (nếu có) bằng bản mở từ phiên bản.")


class ScriptDraftSave(BaseModel):
    expected_token: uuid.UUID | None
    content: dict[str, Any]


class ScriptDraftFinalize(BaseModel):
    edit_token: uuid.UUID


class PreviewBundle(BaseModel):
    """Một revision bất kỳ (kể cả nháp) kèm snapshot tham chiếu, để giảng viên chạy thử trên Desktop."""

    version_id: uuid.UUID
    exercise_id: uuid.UUID
    exercise_code: str
    exercise_title: str
    revision: int
    status: ScriptStatus
    content: dict[str, Any]
    references: dict[str, Any]  # như DesktopScript.references (snapshot.md mục 7)


class RejectRequest(BaseModel):
    note: str = Field(min_length=1, max_length=2000)
