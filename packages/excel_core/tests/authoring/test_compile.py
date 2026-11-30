"""Biên dịch tài liệu soạn → kịch bản v1 (bước 1.2): bộ ca dùng chung và tính tất định."""

import json
from typing import Any

import pytest

from excel_core.authoring import Level, compile_authoring, find_authoring_schema_file
from excel_core.script import validate_script

V1 = find_authoring_schema_file().parent
SUITE = json.loads((V1 / "conformance" / "compile.json").read_text(encoding="utf-8"))
CASES = SUITE["cases"]


def pointer(document: Any, path: str) -> Any:
    for part in path.split("/")[1:]:
        if isinstance(document, list):
            document = document[int(part)]
        elif part in document:
            document = document[part]
        else:
            return "<thiếu>"
    return document


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_conformance_case(case: dict):
    result = compile_authoring(case["doc"], SUITE["exercise_code"])
    expect = case["expect"]
    assert [[i.code.value, i.path] for i in result.errors] == expect["errors"]
    warnings = [[i.code.value, i.path] for i in result.issues if i.level == Level.WARNING]
    assert warnings == expect["warnings"]
    if expect["errors"]:
        assert result.script is None
        return
    assert validate_script(result.script).ok
    for path, value in expect.get("values", {}).items():
        assert pointer(result.script, path) == value, path


def test_case_names_are_unique():
    names = [case["name"] for case in CASES]
    assert len(names) == len(set(names))


@pytest.mark.parametrize("name", ["hai-trang-tinh.json", "dang-soan.json"])
def test_compiling_twice_gives_the_same_json(name: str):
    doc = json.loads((V1 / "examples" / name).read_text(encoding="utf-8"))
    first, second = compile_authoring(doc, "bai-thu"), compile_authoring(doc, "bai-thu")
    assert json.dumps(first.script, sort_keys=False) == json.dumps(second.script, sort_keys=False)
    assert first.issues == second.issues


def test_complete_example_compiles_into_a_valid_two_sheet_script():
    doc = json.loads((V1 / "examples" / "hai-trang-tinh.json").read_text(encoding="utf-8"))
    result = compile_authoring(doc, "thu-hai-trang", revision=3)
    assert result.ok and result.errors == ()
    script = result.script
    assert (script["exercise"]["id"], script["revision"]) == ("thu-hai-trang", 3)
    assert script["sheet_groups"] == [
        {"sheet": "Ban_hang", "step_ids": ["gop_tieu_de"]},
        {"sheet": "Danh_muc", "step_ids": ["nhap_chi_nhanh"]},
    ]
    first, second = script["steps"]
    assert first["checkpoints"][0]["after"] == 2  # sau Chọn vùng và Merge & Center
    assert [c["type"] for c in second["checks"]] == ["value_equals", "learner_answer"]
    assert second["guide"][0] == {
        "action": "select_sheet",
        "sheet": "Danh_muc",
        "text": "Bấm vào trang tính Danh_muc ở đáy cửa sổ Excel.",
    }


def test_unfinished_draft_reports_every_missing_field_at_its_block():
    doc = json.loads((V1 / "examples" / "dang-soan.json").read_text(encoding="utf-8"))
    result = compile_authoring(doc, "bai-thu")
    assert result.script is None
    by_block = {(i.block_id, i.path.rsplit("/", 1)[-1]) for i in result.errors if i.block_id}
    assert by_block >= {
        ("bk3m9qa", "text"),
        ("bk3m9qb", "range"),
        ("bk3m9qc", "control"),
        ("bk3m9qd", "pass_message"),
    }


def test_issue_serialises_for_the_api():
    doc = json.loads((V1 / "examples" / "dang-soan.json").read_text(encoding="utf-8"))
    issue = next(i for i in compile_authoring(doc, "bai-thu").errors if i.block_id == "bk3m9qb")
    assert issue.to_dict() == {
        "level": "error",
        "code": "field_missing",
        "path": "/groups/0/steps/0/blocks/1/range",
        "message": "Chưa nhập vùng ô.",
        "block_id": "bk3m9qb",
    }
