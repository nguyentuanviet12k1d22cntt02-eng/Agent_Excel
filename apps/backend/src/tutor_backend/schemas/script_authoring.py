"""Dữ liệu xem trước chênh lệch workbook và nhập hoặc sao chép kịch bản."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from excel_core.authoring.suggest import Task
from tutor_backend.models.enums import AiComposePhase, AiComposeStatus


class WorkbookChange(BaseModel):
    index: int
    sheet: str
    kind: str
    range: str | None
    target_range: str
    before: str
    after: str
    checks: list[dict[str, Any]]


class WorkbookSuggestions(BaseModel):
    total: int
    sheets: list[str]
    next_offset: int | None
    changes: list[WorkbookChange]


class SuggestedChange(BaseModel):
    sheet: str
    kind: str
    range: str | None
    before: str
    after: str


class StepSuggestion(BaseModel):
    """Một bước gợi ý từ chỗ khác nhau giữa đề và đáp án (GĐ9 bước 9.3)."""

    sheet: str | None = Field(description="Trang tính của bước; null = trang tính mặc định của bài")
    task: Task
    title: str
    changes: list[SuggestedChange]
    step: dict[str, Any] = Field(description="Bước của tài liệu soạn authoring/1")


class SkippedChange(SuggestedChange):
    reason: str


class StepSuggestions(BaseModel):
    total_changes: int
    steps: list[StepSuggestion]
    skipped: list[SkippedChange]
    global_checks: list[dict[str, Any]] = Field(
        description="Điều kiện toàn bài đề xuất: dữ liệu gốc của đề không bị sửa"
    )


class AiSourceLine(BaseModel):
    """Một câu trong đề bài mà AI dùng làm căn cứ cho bước."""

    id: str
    sheet: str | None = None
    text: str


class AiUncoveredLine(BaseModel):
    """Một câu đề bài yêu cầu thao tác nhưng không có thay đổi tương ứng giữa đề và lời giải."""

    id: str
    sheet: str | None = None
    text: str
    reason: str


class AiStepSuggestion(StepSuggestion):
    """Một bước gợi ý sau khi AI lập dàn ý, viết lời và tự kiểm."""

    status: Literal["checked", "review"] = "review"
    sources: list[AiSourceLine] = Field(default_factory=list)
    doubts: list[str] = Field(default_factory=list)


class AiOptionalStep(AiStepSuggestion):
    """Bước ứng với mục AI cho là đề không yêu cầu, kèm lý do để giảng viên thêm lại nếu cần."""

    reason: str


class AiWriting(BaseModel):
    """AI soạn quy trình và viết lời (T5.5): mô hình, số bước đã viết, ghi chú và số đo các lần gọi."""

    model: str
    written: int = Field(description="Số bước có ít nhất một trường do AI viết")
    notes: list[str] = Field(description="Ghi chú giữ lời gợi ý hoặc tự sửa dàn ý")
    calls: int
    duration_ms: int
    prompt_tokens: int
    completion_tokens: int


class AiStepSuggestions(StepSuggestions):
    ordered: bool = True
    steps: list[AiStepSuggestion]
    ai: AiWriting
    lesson_doubts: list[str] = Field(default_factory=list)
    uncovered: list[AiUncoveredLine] = Field(default_factory=list)
    optional: list[AiOptionalStep] = Field(default_factory=list)


class AiComposeReviewStep(BaseModel):
    """Ánh xạ một bước trong bản soạn tới chỉ số trong `result.steps` và cờ giảng viên đã xem."""

    suggestion: int = Field(ge=0)
    seen: bool = False


class AiComposeReview(BaseModel):
    """Trạng thái duyệt các bước AI đã thêm vào bản soạn (tối đa 200 bước, mã bước 1–64 ký tự)."""

    steps: dict[str, AiComposeReviewStep] = Field(default_factory=dict)

    @field_validator("steps")
    @classmethod
    def _validate_steps(cls, value: dict[str, AiComposeReviewStep]) -> dict[str, AiComposeReviewStep]:
        if len(value) > 200:
            raise ValueError("Tối đa 200 bước trong trạng thái duyệt")
        for step_id in value:
            if not (1 <= len(step_id) <= 64):
                raise ValueError("Mã bước phải dài từ 1 đến 64 ký tự")
        return value


class AiComposeJobOut(BaseModel):
    """Trạng thái và kết quả công việc soạn bằng AI chạy nền (GĐ3–GĐ5)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    exercise_id: uuid.UUID
    user_id: uuid.UUID | None = None
    status: AiComposeStatus
    phase: AiComposePhase | None = None
    done_calls: int = 0
    total_calls: int = 0
    result: AiStepSuggestions | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime
    finished_at: datetime | None = None
    handled_at: datetime | None = None
    review: AiComposeReview | None = None


class AiRewriteOutlineItem(BaseModel):
    """Tên một bước khác trong bài để AI không đặt trùng tên khi viết lại một bước."""

    id: str = Field(min_length=1, max_length=64)
    title: str = Field(default="", max_length=200)


class AiRewriteStepRequest(BaseModel):
    """Yêu cầu AI viết lại lời một bước authoring/1 kèm chỉ dẫn tùy chọn của giảng viên (GĐ5)."""

    step: dict[str, Any]
    sheet: str | None = Field(default=None, max_length=31)
    request: str = Field(default="", max_length=500)
    task: Task | None = None
    changes: list[SuggestedChange] = Field(default_factory=list, max_length=50)
    sources: list[str] = Field(default_factory=list, max_length=20)
    outline: list[AiRewriteOutlineItem] = Field(default_factory=list, max_length=200)

    @field_validator("sources")
    @classmethod
    def _validate_sources(cls, value: list[str]) -> list[str]:
        for line in value:
            if len(line) > 1000:
                raise ValueError("Mỗi câu đề tối đa 1000 ký tự")
        return value


class AiRewriteStepOut(BaseModel):
    """Kết quả AI viết lại một bước: bước đã đổi lời, lỗi lời còn lại và thống kê gọi AI."""

    step: dict[str, Any]
    issues: list[str]
    notes: list[str]
    model: str
    duration_ms: int


class OperationInput(BaseModel):
    sheet: str = Field(min_length=1, max_length=31)
    operation: dict[str, Any]


class OperationPreviewRequest(BaseModel):
    """Mọi thao tác cấu trúc của bài theo thứ tự trên sơ đồ; xem trước thao tác thứ `index`."""

    operations: list[OperationInput] = Field(min_length=1, max_length=100)
    index: int = Field(ge=0)


class OperationChange(BaseModel):
    kind: str
    range: str | None
    before: str
    after: str


class OperationPreviewOut(BaseModel):
    sheet: str
    operation: dict[str, Any] = Field(description="Thao tác đã điền kích thước còn thiếu theo đáp án.")
    changes: list[OperationChange] = Field(description="Trạng thái trước → sau thao tác trên trang tính đó.")
    checks: list[dict[str, Any]] = Field(description="Điều kiện đề xuất cho Red Flag: đạt sau, trượt trước.")


class ScriptTransferRequest(BaseModel):
    content: dict[str, Any]
    sheet_map: dict[str, str] = Field(default_factory=dict, max_length=1000)
    range_map: dict[str, str] = Field(default_factory=dict, max_length=5000)


class WorkbookLocation(BaseModel):
    path: str
    sheet: str
    range: str | None = None
    level: Literal["error", "warning"] | None = None
    message: str | None = None


class ScriptTransferPreview(BaseModel):
    content: dict[str, Any]
    source_code: str
    source_sheets: list[str]
    starter_sheets: list[str]
    solution_sheets: list[str]
    locations: list[WorkbookLocation]
    reference_errors: list[dict[str, str]]


class AuthoringTransferRequest(BaseModel):
    """Đưa tài liệu soạn của bài khác (sao chép phiên bản, nhập file JSON) vào bài này (GĐ9 bước 9.2)."""

    content: dict[str, Any] = Field(description="Tài liệu soạn authoring/1 của bài nguồn")
    sheet_map: dict[str, str] = Field(
        default_factory=dict, max_length=200, description="Trang tính của bài nguồn → trang tính của bài này"
    )
    range_map: dict[str, str] = Field(
        default_factory=dict,
        max_length=2000,
        description="Sửa từng chỗ: vị trí trong tài liệu soạn (JSON pointer) → địa chỉ mới",
    )


class TransferLocation(BaseModel):
    path: str = Field(description="Vị trí trường trong tài liệu soạn (sửa bằng range_map nếu là địa chỉ)")
    block_id: str | None = None
    sheet: str
    range: str | None = None
    level: Literal["error", "warning"]
    message: str


class AuthoringTransferPreview(BaseModel):
    content: dict[str, Any] = Field(
        description="Tài liệu soạn đã đổi trang tính, vùng ô, tên bài theo bài này"
    )
    source_sheets: list[str]
    starter_sheets: list[str]
    solution_sheets: list[str]
    locations: list[TransferLocation] = Field(description="Chỗ lệch với workbook của bài này")
    compiled_ok: bool
    issues: list[dict[str, Any]] = Field(
        description="Lỗi, cảnh báo khi biên dịch cho bài này (AuthoringIssue)"
    )
