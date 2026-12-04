"""Lược đồ tài liệu soạn authoring/1 (bước 1.1 của kế hoạch xây dựng lại trình soạn)."""

import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from excel_core.authoring import authoring_schema_issues, find_authoring_schema_file

EXAMPLES = find_authoring_schema_file().parent / "examples"


def load(name: str) -> dict:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def test_schema_is_a_valid_draft_2020_12_schema_with_vietnamese_descriptions():
    schema = json.loads(find_authoring_schema_file().read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    missing = [name for name, d in schema["$defs"].items() if "$ref" not in d and "description" not in d]
    assert set(missing) <= {"sheet_name"}, missing


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.json")), ids=lambda p: p.name)
def test_examples_are_valid(path: Path):
    assert authoring_schema_issues(json.loads(path.read_text(encoding="utf-8"))) == []


def test_unfinished_blocks_are_still_valid_while_drafting():
    doc = load("dang-soan.json")
    blocks = doc["groups"][0]["steps"][0]["blocks"]
    assert {"range", "control"}.isdisjoint(blocks[1]) and "control" not in blocks[2]
    assert authoring_schema_issues(doc) == []


@pytest.mark.parametrize(
    ("change", "where"),
    [
        (lambda d: d.update(format="authoring/2"), "/format"),
        (
            lambda d: d["groups"][0]["steps"][0]["blocks"].append({"id": "b000001", "kind": "teleport"}),
            "/groups/0/steps/0/blocks/4/kind",
        ),
        (lambda d: d["groups"][0]["steps"][0]["blocks"][0].update(id="B-1"), "/groups/0/steps/0/blocks/0/id"),
        (lambda d: d["groups"][0]["steps"][0].update(id="Step 1"), "/groups/0/steps/0/id"),
        (
            lambda d: d["groups"][0]["steps"][0]["blocks"][1].update(colour="red"),
            "/groups/0/steps/0/blocks/1",
        ),
        (lambda d: d["exercise"].update(skills=["juggling"]), "/exercise/skills/0"),
        (lambda d: d["groups"][0]["steps"][0].update(hints={"5": {"text": "x"}}), "/groups/0/steps/0/hints"),
    ],
)
def test_structural_mistakes_are_reported_at_their_place(change, where):
    doc = copy.deepcopy(load("dang-soan.json"))
    change(doc)
    assert where in {issue.path for issue in authoring_schema_issues(doc)}


def test_a_sheet_group_holds_up_to_60_steps():
    """Một trang tính có thể có nhiều bước (bài tạo bảng): một nhóm tối đa 60 bước, như kịch bản v1."""
    doc = load("b22-cong-thuc.json")
    group = doc["groups"][0]
    step = group["steps"][0]

    def steps(count: int) -> list[dict]:
        out = []
        for n in range(count):
            copied = copy.deepcopy(step)
            copied["id"] = f"s{n}"
            for i, block in enumerate(copied["blocks"]):
                block["id"] = f"b{n:03d}{i:03d}"
            out.append(copied)
        return out

    group["steps"] = steps(60)
    assert not [i for i in authoring_schema_issues(doc) if "/steps" in i.path]
    group["steps"] = steps(61)
    assert any("/steps" in i.path for i in authoring_schema_issues(doc))
