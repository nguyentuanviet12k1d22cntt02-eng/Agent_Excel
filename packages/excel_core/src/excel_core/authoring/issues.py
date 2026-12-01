"""Lỗi và cảnh báo của tài liệu soạn (docs/thiet-ke/soan-thu-cong.md mục 3.3).

Web chỉ dựa vào `code` và `path` (JSON pointer trong tài liệu soạn), không phân tích `message`.
"""

from dataclasses import dataclass
from enum import StrEnum


class Level(StrEnum):
    ERROR = "error"  # chặn lưu thành phiên bản, không chặn lưu dở
    WARNING = "warning"  # chỉ nhắc


class Code(StrEnum):
    SCHEMA_INVALID = "schema_invalid"  # tài liệu soạn sai cấu trúc
    NO_STEPS = "no_steps"
    FIELD_MISSING = "field_missing"
    RANGE_INVALID = "range_invalid"
    CONTROL_INVALID = "control_invalid"
    STEP_ID_DUPLICATE = "step_id_duplicate"
    BLOCK_ID_DUPLICATE = "block_id_duplicate"
    GROUP_SHEET_MISSING = "group_sheet_missing"
    GROUP_SHEET_DUPLICATE = "group_sheet_duplicate"
    GROUP_EMPTY = "group_empty"  # cảnh báo
    TASK_MISSING = "task_missing"
    TASK_DUPLICATE = "task_duplicate"
    TARGET_MISSING = "target_missing"
    TOO_MANY_NOTICES = "too_many_notices"
    TOO_MANY_GUIDE_ITEMS = "too_many_guide_items"
    TOO_MANY_CHECKPOINTS = "too_many_checkpoints"
    CHECKPOINT_EMPTY = "checkpoint_empty"
    OPERATION_DUPLICATE = "operation_duplicate"
    BLOCK_UNUSED = "block_unused"  # cảnh báo: khối không vào vùng mục tiêu, cũng không vào luồng
    VERIFY_EMPTY = "verify_empty"  # cảnh báo
    NO_AUTO_CHECK = "no_auto_check"  # cảnh báo: bước chỉ dựa vào nút Đã xong
    HINT_DEFAULT_TEXT = "hint_default_text"  # cảnh báo: gợi ý còn trống, dùng câu mặc định
    HINT_ACTIONS_TRUNCATED = "hint_actions_truncated"  # cảnh báo: cấp 4 chỉ lấy 10 thao tác đầu
    FUNCTION_UNKNOWN = "function_unknown"  # cảnh báo: hàm ngoài danh mục hàm của môn học
    SCRIPT_SCHEMA = "script_schema"  # kịch bản biên dịch ra sai lược đồ v1 (tầng 1)
    SCRIPT_CROSS_REFERENCE = "script_cross_reference"  # sai tham chiếu chéo (tầng 2)


@dataclass(frozen=True)
class AuthoringIssue:
    level: Level
    code: Code
    path: str  # JSON pointer trong tài liệu soạn, "" là cả tài liệu
    message: str
    block_id: str | None = None

    def to_dict(self) -> dict[str, str]:
        data = {
            "level": self.level.value,
            "code": self.code.value,
            "path": self.path,
            "message": self.message,
        }
        if self.block_id:
            data["block_id"] = self.block_id
        return data

    def __str__(self) -> str:
        return f"[{self.level.value}] {self.path or '/'}: {self.message} ({self.code.value})"
