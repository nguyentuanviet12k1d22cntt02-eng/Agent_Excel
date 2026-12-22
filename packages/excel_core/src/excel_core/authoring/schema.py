"""Kiểm tài liệu soạn theo lược đồ schemas/authoring/v1/ (thiết kế: docs/thiet-ke/soan-thu-cong.md mục 2)."""

import json
from functools import cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from excel_core.script.schema import ScriptIssue
from excel_core.script.schema_messages import describe, flatten

SCHEMA_FILE = Path("schemas") / "authoring" / "v1" / "authoring.schema.json"
FORMAT = "authoring/1"


def find_authoring_schema_file() -> Path:
    """Tìm lược đồ tài liệu soạn từ thư mục chứa package đi lên (giống lược đồ kịch bản v1)."""
    for parent in Path(__file__).resolve().parents:
        candidate = parent / SCHEMA_FILE
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"Không tìm thấy {SCHEMA_FILE.as_posix()} ở các thư mục cha của excel_core")


@cache
def _validator(path: Path) -> Draft202012Validator:
    schema = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def authoring_schema_issues(doc: Any, schema_file: Path | None = None) -> list[ScriptIssue]:
    """Mọi chỗ tài liệu soạn sai cấu trúc, sắp theo vị trí. Trường còn trống không phải lỗi ở đây."""
    validator = _validator(schema_file or find_authoring_schema_file())
    issues = [
        ScriptIssue("/" + "/".join(str(p) for p in error.absolute_path), describe(error))
        for found in validator.iter_errors(doc)
        for error in flatten(found)
    ]
    return sorted(dict.fromkeys(issues), key=lambda issue: issue.path)
