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
