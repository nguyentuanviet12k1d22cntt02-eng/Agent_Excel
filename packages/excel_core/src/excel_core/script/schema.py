"""Tầng 1: kiểm kịch bản theo lược đồ JSON (schemas/tutor-script/v1/, luoc-do-kich-ban.md mục 3)."""

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, validators

from excel_core.script.schema_messages import describe, flatten

SCHEMA_FILE = Path("schemas") / "tutor-script" / "v1" / "tutor-script.schema.json"


def _allow_unfinished_list(validator, minimum, instance, schema):
    if minimum > 1:
        yield from Draft202012Validator.VALIDATORS["minItems"](validator, minimum, instance, schema)


# Giữ hình dạng và kiểu dữ liệu mà trình soạn cần, cho phép ô nhập và danh sách còn trống.
_DraftValidator = validators.extend(
    Draft202012Validator,
    {"minLength": lambda *_: (), "pattern": lambda *_: (), "minItems": _allow_unfinished_list},
)


@dataclass(frozen=True)
class ScriptIssue:
    """Một lỗi của kịch bản, có vị trí dạng JSON pointer (ví dụ "/steps/0/hints/2")."""

    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.path or '/'}: {self.message}"


def find_schema_file() -> Path:
    """Tìm lược đồ v1 từ thư mục chứa package đi lên.

    Khi phát triển là thư mục gốc repo; khi đóng gói Desktop (T7.x) phải kèm thư mục schemas/.
    """
    for parent in Path(__file__).resolve().parents:
        candidate = parent / SCHEMA_FILE
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"Không tìm thấy {SCHEMA_FILE.as_posix()} ở các thư mục cha của excel_core")


@cache
def _validator(path: Path, allow_incomplete: bool) -> Draft202012Validator:
    schema = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = _DraftValidator if allow_incomplete else Draft202012Validator
    return validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)


def schema_issues(
    script: Any, schema_file: Path | None = None, *, allow_incomplete: bool = False
) -> list[ScriptIssue]:
    """Mọi chỗ kịch bản không khớp lược đồ, sắp theo vị trí."""
    validator = _validator(schema_file or find_schema_file(), allow_incomplete)
    issues = [
        ScriptIssue("/" + "/".join(str(p) for p in error.absolute_path), describe(error))
        for found in validator.iter_errors(script)
        for error in flatten(found)
    ]
    return sorted(dict.fromkeys(issues), key=lambda issue: issue.path)


@cache
def _step_check_validator() -> Draft202012Validator:
    validator = _validator(find_schema_file(), False)
    return validator.evolve(schema={"$ref": "#/$defs/check"})


def valid_step_check(check: Any) -> bool:
    """Kiểm một điều kiện sinh từ dữ liệu trước khi đưa vào kịch bản."""
    return _step_check_validator().is_valid(check)
