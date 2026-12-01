"""Danh mục hàm Excel trong phạm vi môn học (GĐ5 bước 5.4), dùng chung với Web qua `data/functions.json`.

Trình soạn khối Nhập công thức chọn hàm, tham số từ đây; "Lấy từ đáp án" (5.5) dùng để đặt tên tham số. Nhóm
hàm trùng kỹ năng `function_*` của lược đồ kịch bản v1.
"""

import json
from dataclasses import dataclass
from functools import cache
from importlib.resources import files

PARAMETER_TYPES = frozenset({"number", "range", "text", "logical", "criteria", "any"})


@dataclass(frozen=True)
class FunctionParameter:
    name: str
    type: str
    description: str
    optional: bool = False
    repeat: bool = False  # number1, number2, ...: lặp lại được


@dataclass(frozen=True)
class FunctionInfo:
    name: str
    group: str
    description: str
    syntax: str
    parameters: tuple[FunctionParameter, ...]


@cache
def _data() -> dict:
    return json.loads(files("excel_core").joinpath("data", "functions.json").read_text(encoding="utf-8"))


@cache
def function_groups() -> dict[str, str]:
    """Mã nhóm (kỹ năng của lược đồ v1) → tên tiếng Việt."""
    return {group["id"]: group["label"] for group in _data()["groups"]}


@cache
def function_catalog() -> dict[str, FunctionInfo]:
    """Tên hàm (chữ hoa) → thông tin hàm."""
    return {
        item["name"]: FunctionInfo(
            item["name"],
            item["group"],
            item["description"],
            item["syntax"],
            tuple(FunctionParameter(**parameter) for parameter in item["parameters"]),
        )
        for item in _data()["functions"]
    }
