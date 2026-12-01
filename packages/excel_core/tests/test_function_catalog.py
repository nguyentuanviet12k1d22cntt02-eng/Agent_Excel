"""Danh mục hàm (GĐ5 bước 5.4): mọi hàm dùng trong đáp án, kịch bản mẫu đều có; dữ liệu nhất quán."""

import json
import re
from pathlib import Path

import openpyxl
import pytest

from excel_core.formula import all_calls
from excel_core.function_catalog import PARAMETER_TYPES, function_catalog, function_groups
from excel_core.script import find_schema_file

FIXTURES = Path(__file__).parent / "fixtures"
SCHEMA = find_schema_file()
EXAMPLES = sorted(SCHEMA.parent.glob("examples/*.json"))
HAND_WRITTEN = sorted((Path(__file__).resolve().parents[3] / "docs" / "kich-ban-tay").glob("*.md"))


def solution_functions() -> set[str]:
    """Hàm trong mọi công thức của các file đáp án công khai."""
    found: set[str] = set()
    for path in FIXTURES.rglob("dap-an.xlsx"):
        for sheet in openpyxl.load_workbook(path).worksheets:
            for row in sheet.iter_rows():
                for cell in row:
                    if isinstance(cell.value, str) and cell.value.startswith("="):
                        found |= {call.name for call in all_calls(cell.value)}
    return found


def script_functions() -> set[str]:
    """Hàm mà kịch bản mẫu yêu cầu (functions, function) hoặc ghi trong lời dẫn (=TÊN( ...)."""
    found: set[str] = set()
    for path in EXAMPLES:
        text = path.read_text(encoding="utf-8")
        script = json.loads(text)
        for step in script["steps"]:
            for check in step["checks"]:
                found |= set(check.get("functions", []))
                if "function" in check:
                    found.add(check["function"])
        found |= set(re.findall(r"=([A-Z][A-Z0-9.]*)\(", text))
    for path in HAND_WRITTEN:
        found |= set(re.findall(r"=([A-Z][A-Z0-9.]*)\(", path.read_text(encoding="utf-8")))
    return found


def test_every_function_used_in_solutions_and_scripts_is_in_the_catalog():
    used = solution_functions() | script_functions()
    assert {"SUM", "VLOOKUP", "IF"} <= used
    missing = sorted(
        used - set(function_catalog()) - {"SERIES"}
    )  # SERIES: chuỗi dữ liệu biểu đồ, không phải hàm ô
    assert missing == []


def test_groups_are_the_function_skills_of_the_script_schema():
    skills = set(re.findall(r'"(function_[a-z_]+)"', SCHEMA.read_text(encoding="utf-8")))
    assert set(function_groups()) == skills
    assert {info.group for info in function_catalog().values()} == set(function_groups())


@pytest.mark.parametrize("name", sorted(function_catalog()))
def test_each_entry_is_consistent(name: str):
    info = function_catalog()[name]
    assert re.fullmatch(r"[A-Z][A-Z0-9.]*", name)
    assert info.description.strip() and info.description.endswith(".")
    assert info.syntax.startswith(f"{name}(")
    for parameter in info.parameters:
        assert parameter.type in PARAMETER_TYPES, parameter
        assert parameter.description.strip()
    # tham số bắt buộc đứng trước tham số tùy chọn
    flags = [parameter.optional for parameter in info.parameters]
    assert flags == sorted(flags), name
