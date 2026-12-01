"""Dữ liệu xem trước chênh lệch workbook và nhập hoặc sao chép kịch bản."""

from typing import Any, Literal

from pydantic import BaseModel, Field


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
