"""Lỗi lược đồ hiện cho giảng viên phải là câu tiếng Việt, chỉ đúng ô thiếu."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from excel_core.script.schema import schema_issues

EXAMPLE = Path(__file__).resolve().parents[4] / "schemas/tutor-script/v1/examples/b22-ham-tinh-tong.json"


@pytest.mark.parametrize(
    ("check", "path", "message"),
    [
        (
            {"type": "sorted_by", "range": "B2:E9", "order": "asc"},
            "/steps/0/checks/0",
            "Chưa điền cột khóa.",
        ),
        (
            {"type": "sorted_by", "range": "B2:E9", "key_column": "Tên", "order": "tăng"},
            "/steps/0/checks/0/order",
            "Thứ tự sắp xếp có giá trị không được hỗ trợ.",
        ),
        (
            {"type": "font", "range": "không phải vùng", "bold": True},
            "/steps/0/checks/0/range",
            "Vùng ô chưa đúng dạng.",
        ),
    ],
)
def test_condition_errors_name_the_field(check: dict, path: str, message: str):
    script = deepcopy(json.loads(EXAMPLE.read_text(encoding="utf-8")))
    script["steps"][0]["checks"][0] = check

    assert (path, message) in [(issue.path, issue.message) for issue in schema_issues(script)]
    assert not any("is not valid" in issue.message for issue in schema_issues(script))
