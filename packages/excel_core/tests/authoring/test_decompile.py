"""Chuyển ngược kịch bản v1 → tài liệu soạn (bước 1.3): không mất dữ liệu khi biên dịch lại."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from excel_core.authoring import authoring_schema_issues, compile_authoring, decompile_script
from excel_core.script import find_schema_file, validate_script

AUTHORING = Path(__file__).resolve().parents[4] / "schemas" / "authoring" / "v1"
V1_SCRIPTS = sorted(find_schema_file().parent.glob("examples/*.json")) + sorted(
    (AUTHORING / "conformance" / "decompile").glob("*.json")
)
COMPILE_SUITE = json.loads((AUTHORING / "conformance" / "compile.json").read_text(encoding="utf-8"))


def canonical(script: dict[str, Any]) -> dict[str, Any]:
    """Bỏ danh sách tùy chọn rỗng (notices, targets.ui): có hay không đều cùng nghĩa với Desktop."""
    script = copy.deepcopy(script)
    for step in script["steps"]:
        if step.get("notices") == []:
            del step["notices"]
        if step["targets"].get("ui") == []:
            del step["targets"]["ui"]
    return script


def roundtrip(script: dict[str, Any]) -> dict[str, Any]:
    doc = decompile_script(script)
    assert authoring_schema_issues(doc) == []
    result = compile_authoring(doc, script["exercise"]["id"], script["revision"])
    assert result.errors == ()
    return result.script


@pytest.mark.parametrize("path", V1_SCRIPTS, ids=lambda p: p.name)
def test_v1_script_survives_decompile_and_compile(path: Path):
    script = json.loads(path.read_text(encoding="utf-8"))
    assert validate_script(script).ok
    assert roundtrip(script) == canonical(script)


@pytest.mark.parametrize(
    "case",
    [case for case in COMPILE_SUITE["cases"] if not case["expect"]["errors"]],
    ids=lambda case: case["name"],
)
def test_compiled_conformance_scripts_survive_a_second_round(case: dict):
    script = compile_authoring(case["doc"], COMPILE_SUITE["exercise_code"]).script
    assert roundtrip(script) == canonical(script)


def b22() -> dict[str, Any]:
    return json.loads(
        (find_schema_file().parent / "examples" / "b22-ham-tinh-tong.json").read_text(encoding="utf-8")
    )


def test_b22_becomes_editable_blocks_not_raw():
    doc = decompile_script(b22())
    first = doc["groups"][0]["steps"][0]
    kinds = [block["kind"] for block in first["blocks"]]
    assert kinds == ["task", "range", "range", "ribbon", "verify"]
    assert first["blocks"][-1]["criteria"][1] == {
        "type": "formula_uses_function",
        "range": "F9",
        "functions": ["SUM"],
    }
    assert first["hints"]["3"]["auto"] is False and first["hints"]["4"]["auto"] is False
    assert doc["emit_sheet_groups"] is False  # b22 cũ chưa có sheet_groups


def test_procedure_script_becomes_editable_blocks_without_raw():
    # GĐ4 bước 4.1–4.2: chọn cột/dòng (kể cả D, E, H không liền nhau) và thao tác cấu trúc là khối sửa được
    script = json.loads(
        (AUTHORING / "conformance" / "decompile" / "quy-trinh-b01.json").read_text(encoding="utf-8")
    )
    steps = [step for group in decompile_script(script)["groups"] for step in group["steps"]]
    assert not [block for step in steps for block in step["blocks"] if block["kind"] == "raw"]
    operations = [block for step in steps for block in step["blocks"] if block["kind"] == "operation"]
    assert [(block["action"], block["lines"]) for block in operations] == [
        ("unhide", ["E"]),
        ("insert", ["H"]),
        ("hide", ["H"]),
        ("resize", ["I", "J"]),
        ("unhide", ["H"]),
        ("delete", ["D", "E", "H"]),
    ]
    assert operations[3]["sizes"] == {"I": 14.92, "J": 14.92}
    last = [block for block in steps[-1]["blocks"] if block["kind"] == "lines"]
    assert last == [
        {
            "id": last[0]["id"],
            "kind": "lines",
            "axis": "cols",
            "lines": ["D", "E", "H"],
            "instruction": "Chọn tiêu đề cột D → E, giữ Ctrl rồi chọn thêm cột H",
        }
    ]
    assert roundtrip(script) == canonical(script)


def test_observe_becomes_a_ribbon_block_that_only_shows_the_button():
    script = b22()
    step = script["steps"][0]
    step["guide"] = [
        {"action": "select_cells", "range": "F9", "text": "Chọn F9."},
        {"action": "observe", "control": "AutoSum", "tab": "TabHome", "text": "Nhìn nút AutoSum."},
    ]
    assert validate_script(script).ok
    blocks = decompile_script(script)["groups"][0]["steps"][0]["blocks"]
    ribbon = next(block for block in blocks if block["kind"] == "ribbon")
    assert ribbon["observe"] is True and ribbon["instruction"] == "Nhìn nút AutoSum."
    assert not [block for block in blocks if block["kind"] == "raw"]
    assert roundtrip(script) == canonical(script)


def test_checkpoint_between_actions_lands_at_its_position():
    script = b22()
    step = script["steps"][0]
    step["guide"] = [
        {"action": "select_cells", "range": "F9", "text": "Chọn F9."},
        {"action": "click", "control": "AutoSum", "tab": "TabHome", "text": "Bấm AutoSum."},
    ]
    step["checks"][0]["id"] = "co_cong_thuc"
    step["checkpoints"] = [{"after": 1, "checks": ["co_cong_thuc"], "pass_message": "Đã chọn đúng ô."}]
    assert validate_script(script).ok
    blocks = decompile_script(script)["groups"][0]["steps"][0]["blocks"]
    assert [b["kind"] for b in blocks][:5] == ["task", "range", "checkpoint", "ribbon", "range"]
    assert blocks[2]["uses"] == ["co_cong_thuc"]
    assert roundtrip(script) == canonical(script)


def test_decompile_gives_stable_unique_block_ids():
    doc = decompile_script(b22())
    ids = [b["id"] for g in doc["groups"] for s in g["steps"] for b in s["blocks"]]
    assert len(ids) == len(set(ids)) and ids[0] == "b000001"
    assert decompile_script(b22()) == doc


def test_roundtripped_b22_passes_the_same_self_check_on_the_real_files(b22_files):
    from excel_core.script import self_check_files

    original = b22()
    starter, solution = b22_files
    before = self_check_files(original, starter, solution)
    after = self_check_files(roundtrip(original), starter, solution)
    assert after.ok and after.to_dict() == before.to_dict()


def test_b22_example_document_matches_decompile_output():
    """examples/b22-chuyen-nguoc.json là tài liệu soạn mà Web dùng trong test: phải đúng như decompile ra."""
    example = json.loads((AUTHORING / "examples" / "b22-chuyen-nguoc.json").read_text(encoding="utf-8"))
    assert decompile_script(b22()) == example


def test_dialog_actions_become_dialog_blocks_not_raw():
    """Thao tác trong hộp thoại (GĐ6 bước 6.3) thành khối Trong hộp thoại sửa được trên Web."""
    path = find_schema_file().parent / "examples" / "b09-dinh-dang-hop-thoai.json"
    script = json.loads(path.read_text(encoding="utf-8"))
    blocks = decompile_script(script)["groups"][0]["steps"][0]["blocks"]
    dialogs = [block for block in blocks if block["kind"] == "dialog"]
    assert [(b["dialog"], b.get("tab"), b["control"]) for b in dialogs] == [
        ("FormatCells", None, "category_currency"),
        ("FormatCells", None, "decimal_places"),
        ("FormatCells", None, "ok"),
    ]
    assert not [block for block in blocks if block["kind"] == "raw"]
    assert roundtrip(script) == canonical(script)


def test_stepwise_switch_and_argument_notes_survive_the_roundtrip():
    # T7.7: mặc định Desktop dẫn từng bước nhỏ lúc gõ; tắt thì guide ghi stepwise=false, chuyển ngược giữ.
    # Ý nghĩa tham số (AI hay giảng viên viết) đi vào guide notes, lời trống bị bỏ
    doc = json.loads((AUTHORING / "examples" / "b22-cong-thuc.json").read_text(encoding="utf-8"))
    blocks = [block for group in doc["groups"] for step in group["steps"] for block in step["blocks"]]
    formula = next(block for block in blocks if block["kind"] == "formula")
    default = compile_authoring(doc, "b22", 1).script
    items = [item for step in default["steps"] for item in step.get("guide", [])]
    assert all("stepwise" not in item for item in items if item["action"] == "enter_formula")

    formula["stepwise"] = False
    formula["argument_notes"] = {"C9:E9": "Số lượng tới Phí của dòng 9", "C9": " "}
    assert authoring_schema_issues(doc) == []
    script = compile_authoring(doc, "b22", 1).script
    assert validate_script(script).ok
    items = [item for step in script["steps"] for item in step.get("guide", [])]
    item = next(item for item in items if item["action"] == "enter_formula")
    assert item["stepwise"] is False and item["notes"] == {"C9:E9": "Số lượng tới Phí của dòng 9"}
    back = decompile_script(script)
    blocks = [block for group in back["groups"] for step in group["steps"] for block in step["blocks"]]
    block = next(block for block in blocks if block["kind"] == "formula")
    assert block["stepwise"] is False and block["argument_notes"] == item["notes"]
