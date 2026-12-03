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


class ScriptDraftSelfCheck(BaseModel):
    edit_token: uuid.UUID = Field(description="Mã lần lưu vừa gửi: tự kiểm đúng bản giảng viên đang thấy.")


class DraftCheckResultOut(BaseModel):
    """Kết quả tự kiểm một điều kiện, gắn vào vị trí trong tài liệu soạn (GĐ8 bước 8.1)."""

    path: str = Field(
        description="JSON pointer trong tài liệu soạn (tiêu chí của khối, hoặc /global_checks/i)"
    )
    block_id: str | None = None
    step_id: str | None = Field(None, description="null = điều kiện toàn bài")
    type: str
    state: Literal["passed", "failed", "needs_excel", "no_data"] = Field(
        description="Đạt / Chưa đạt / Cần kiểm trên Excel / Không đủ dữ liệu"
    )
    message: str


class DraftFindingOut(BaseModel):
    level: Literal["error", "warning"]
    path: str = Field(description="Bước trong tài liệu soạn, rỗng là cả bài")
    message: str


class DraftSelfCheckOut(BaseModel):
    compiled: bool = Field(description="false: bản đang soạn còn lỗi biên dịch (xem issues), chưa tự kiểm")
    issues: list[AuthoringIssueOut] = []
    results: list[DraftCheckResultOut] = []
    findings: list[DraftFindingOut] = []
    diff_coverage: float | None = None
    counts: dict[str, int] = Field(default_factory=dict, description="Số điều kiện theo trạng thái")


class PreviewCheckResult(BaseModel):
    index: int = Field(ge=0)
    type: str = Field(max_length=40)
    status: Literal["passed", "failed", "not_evaluable", "not_reached"] = Field(
        description="passed: đã đạt trên Excel ít nhất một lần; not_reached: chưa chấm tới"
    )
    path: str | None = Field(None, description="Chỉ khi đọc: vị trí trong tài liệu soạn của phiên bản")
    block_id: str | None = Field(None, description="Chỉ khi đọc: khối sinh ra điều kiện")


class PreviewStepResult(BaseModel):
    step_id: str = Field(max_length=40)
    status: Literal["passed", "failed", "not_reached"]
    checks: list[PreviewCheckResult] = Field(default_factory=list, max_length=100)
    path: str | None = Field(None, description="Chỉ khi đọc: vị trí bước trong tài liệu soạn")


class PreviewRunResults(BaseModel):
    finished: bool = Field(description="Đã làm hết các bước")
    steps: list[PreviewStepResult] = Field(max_length=60)
    global_checks: list[PreviewCheckResult] = Field(default_factory=list, max_length=40)


class PreviewRunCreate(BaseModel):
    started_at: datetime
    finished_at: datetime
    excel_build: str | None = Field(None, max_length=40)
    ui_language: str | None = Field(None, max_length=20)
    results: PreviewRunResults


class PreviewRunOut(ApiModel):
    id: uuid.UUID
    version_id: uuid.UUID
    user_id: uuid.UUID | None = None
    started_at: datetime
    finished_at: datetime
    excel_build: str | None = None
    ui_language: str | None = None
    results: PreviewRunResults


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


class Waiver(BaseModel):
    key: str = Field(
        min_length=1, max_length=600, description="Khóa của mục cần miễn trừ (SubmissionItem.key)"
    )
    note: str = Field(max_length=1000, description="Lý do vẫn gửi duyệt dù chưa đạt; rỗng là không miễn trừ")


class SubmitRequest(BaseModel):
    waivers: list[Waiver] = Field(default_factory=list, max_length=300)

    def waiver_map(self) -> dict[str, str]:
        return {w.key: w.note.strip() for w in self.waivers if w.note.strip()}


class SubmissionItemOut(BaseModel):
    key: str = Field(description="Vị trí trong kịch bản chạy (/steps/0/checks/1), hoặc finding:<lời báo>")
    kind: Literal["check", "finding"]
    path: str = Field(description="Vị trí trong tài liệu soạn; rỗng nếu không gắn được")
    block_id: str | None = None
    step_id: str | None = None
    type: str | None = None
    self_check: Literal["passed", "failed", "needs_excel", "no_data"] | None = None
    excel: Literal["passed", "failed", "not_run"]
    requirement: Literal["ok", "waived", "needs_waiver", "needs_preview"]
    message: str
    waiver: str | None = None


class SubmissionCheckOut(BaseModel):
    version_id: uuid.UUID
    ready: bool = Field(description="Đủ điều kiện gửi duyệt với các ghi chú miễn trừ đã lưu")
    schema_ok: bool
    blocking: list[str] = Field(
        description="Lỗi tầng 1–2 (lược đồ, tham chiếu chéo): phải sửa, không miễn trừ"
    )
    items: list[SubmissionItemOut]
    warnings: list[str] = Field(description="Nhận xét tầng 3 không chặn (độ phủ diff, chữ gợi ý…)")
    preview_runs: int = Field(description="Số lần đã chạy thử phiên bản này trên Excel")
    submission: dict[str, Any] | None = Field(
        None, description="Lần gửi duyệt gần nhất: submitted_at, waivers (khóa → ghi chú)"
    )
