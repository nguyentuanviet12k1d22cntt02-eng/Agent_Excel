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


def test_invalid_criteria_are_reported_together_with_other_errors():
    """Bước trước còn khối thiếu, bước sau có điều kiện chưa điền: báo cả hai trong một lần."""
    doc = json.loads((V1 / "examples" / "hai-trang-tinh.json").read_text(encoding="utf-8"))
    steps = doc["groups"][0]["steps"]
    steps[0]["blocks"].append({"id": "bzzzzz1", "kind": "ribbon", "control": ""})
    steps[-1]["blocks"].append({"id": "bzzzzz2", "kind": "verify", "criteria": [{"type": "sorted"}]})
    errors = compile_authoring(doc, "bai-thu").errors
    assert {"bzzzzz1", "bzzzzz2"} <= {issue.block_id for issue in errors}
    assert len({(issue.path, issue.message) for issue in errors}) == len(errors)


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


def bai_07_workbooks(folder):
    """Cặp đề/đáp án kiểu bài 07 (số liệu giả): Bai_1 gộp B2:F2; Bai_2 bỏ gộp A1:D1, ô Tổng cộng ở C5."""
    import openpyxl

    paths = {}
    for name, solution in (("de", False), ("dap-an", True)):
        wb = openpyxl.Workbook()
        first = wb.active
        first.title = "Bai_1"
        first["B2"] = "BẢNG GIÁ (số liệu giả)"
        second = wb.create_sheet("Bai_2")
        second["A1"] = "DANH SÁCH"
        second["B5"], second["C5"] = "Tổng cộng", 42
        if solution:
            first.merge_cells("B2:F2")
        else:
            second.merge_cells("A1:D1")
        path = folder / f"{name}.xlsx"
        wb.save(path)
        paths[name] = path
    return paths["de"], paths["dap-an"]


def test_bai_07_example_compiles_and_passes_self_check_on_its_workbooks(tmp_path):
    from excel_core.script import self_check_files

    doc = json.loads((V1 / "examples" / "bai-07-hai-trang.json").read_text(encoding="utf-8"))
    result = compile_authoring(doc, "bai-07-thu")
    assert result.errors == ()
    script = result.script
    assert [g["sheet"] for g in script["sheet_groups"]] == ["Bai_1", "Bai_2"]
    second = script["steps"][1]
    assert [g["action"] for g in second["guide"]] == ["select_sheet", "select_cells", "click", "click"]
    assert second["checkpoints"] == [{"after": 4, "checks": ["b07b006_1"], "pass_message": "Đã bỏ gộp."}]
    assert second["targets"]["ui"] == [
        {"tab": "TabHome", "control": "UnmergeCells", "label": "Unmerge Cells"}
    ]
    report = self_check_files(script, *bai_07_workbooks(tmp_path))
    assert report.ok, report.errors


def test_bai_06_built_only_from_blocks_passes_self_check_on_the_procedure_workbooks():
    # GĐ4 bước 4.2: bài quy trình soạn chỉ bằng khối (chọn cột, nút, thao tác cấu trúc, Red Flag đề xuất)
    from pathlib import Path

    from excel_core.script import self_check_files

    doc = json.loads((V1 / "examples" / "bai-06-quy-trinh.json").read_text(encoding="utf-8"))
    kinds = {block["kind"] for group in doc["groups"] for step in group["steps"] for block in step["blocks"]}
    assert kinds == {"task", "range", "lines", "ribbon", "operation", "checkpoint"}
    result = compile_authoring(doc, "bai-06-thu")
    assert result.issues == ()
    script = result.script
    assert [step["operation"]["action"] for step in script["steps"]] == [
        "unhide",
        "insert",
        "hide",
        "resize",
        "unhide",
        "delete",
    ]
    assert script["steps"][5]["guide"][0] == {
        "action": "select",
        "axis": "cols",
        "lines": ["D", "E", "H"],
        "text": "Chọn tiêu đề cột D → E, giữ Ctrl rồi chọn thêm cột H",
    }
    folder = Path(__file__).resolve().parents[1] / "fixtures" / "quy-trinh" / "b01"
    report = self_check_files(script, folder / "de.xlsx", folder / "dap-an.xlsx")
    assert report.ok, report.errors


@pytest.mark.parametrize(
    ("name", "folder"),
    [("b22-cong-thuc", "b22"), ("bang-luong-cong-thuc", "authoring/cong-thuc")],
)
def test_formula_blocks_examples_pass_self_check(name: str, folder: str):
    # GĐ5 bước 5.6: b22 và bài VLOOKUP/IF soạn chỉ bằng khối Nhập công thức, Sao chép công thức, Red Flag
    from pathlib import Path

    from excel_core.script import self_check_files

    doc = json.loads((V1 / "examples" / f"{name}.json").read_text(encoding="utf-8"))
    kinds = {block["kind"] for group in doc["groups"] for step in group["steps"] for block in step["blocks"]}
    assert kinds == {"task", "formula", "fill", "checkpoint"}
    result = compile_authoring(doc, name)
    assert result.errors == ()
    actions = [item["action"] for step in result.script["steps"] for item in step["guide"]]
    assert set(actions) == {"enter_formula", "fill"}
    fixtures = Path(__file__).resolve().parents[1] / "fixtures" / folder
    report = self_check_files(result.script, fixtures / "de.xlsx", fixtures / "dap-an.xlsx")
    assert report.ok, report.errors
    assert report.diff_coverage == 1.0


def test_nested_if_and_example_passes_self_check():
    # GĐ5 bước 5.8: bài IF lồng AND soạn bằng khối Nhập công thức có hàm con, Red Flag kiểm hàm con
    from pathlib import Path

    from excel_core.script import self_check_files

    doc = json.loads((V1 / "examples" / "ket-qua-if-and.json").read_text(encoding="utf-8"))
    result = compile_authoring(doc, "ket-qua-if-and")
    assert result.errors == ()
    first = result.script["steps"][0]
    assert first["guide"][0]["formula"] == '=IF(AND(B2>=5,C2>=5),"Đạt","Chưa đạt")'
    assert first["hints"][3]["actions"][1] == "Gõ hàm con AND(B2>=5,C2>=5) rồi gõ dấu ngăn cách tham số."
    assert "Dùng hàm AND" in first["hints"][1]["text"]
    fixtures = Path(__file__).resolve().parents[1] / "fixtures" / "ham-long"
    report = self_check_files(result.script, fixtures / "de.xlsx", fixtures / "dap-an.xlsx")
    assert report.ok, report.errors
    assert report.diff_coverage == 1.0
    nested = [c for c in report.checks if c.type == "formula_arguments"]
    assert nested and all(c.passes_on_solution and c.fails_on_starter for c in nested)


def test_dialog_blocks_example_guides_number_format_through_format_cells():
    # GĐ6 bước 6.3: bước định dạng số soạn bằng khối Trong hộp thoại (Format Cells → Number → Currency → OK)
    from pathlib import Path

    from excel_core.script import self_check_files

    doc = json.loads((V1 / "examples" / "dinh-dang-hop-thoai.json").read_text(encoding="utf-8"))
    result = compile_authoring(doc, "dinh-dang-hop-thoai")
    assert result.issues == ()
    guide = result.script["steps"][0]["guide"]
    assert [item["action"] for item in guide] == ["select_cells", "click", "dialog", "dialog", "dialog"]
    assert guide[2] == {
        "action": "dialog",
        "dialog": "FormatCells",
        "control": "category_currency",
        "text": "Trong hộp thoại Format Cells, tab Number: chọn Currency.",
    }
    fixtures = Path(__file__).resolve().parents[1] / "fixtures" / "b09"
    report = self_check_files(result.script, fixtures / "de.xlsx", fixtures / "dap-an.xlsx")
    assert report.ok, report.errors
    assert all(c.passes_on_solution and c.fails_on_starter for c in report.checks)


def test_print_step_without_cells_compiles_with_its_guide():
    """Bước in dựng từ mẫu trên Web (printStep.ts): không có vùng ô, chỉ thao tác trên trang in."""
    blocks = [
        {"id": "b000001", "kind": "task", "text": "In trang tính ra file PDF: trang 1, 2 bản."},
        {"id": "b000002", "kind": "dialog", "dialog": "Print", "control": "copies", "instruction": "Nhập 2."},
        {"id": "b000003", "kind": "dialog", "dialog": "Print", "control": "ok"},
        {
            "id": "b000004",
            "kind": "verify",
            "criteria": [{"type": "printed_to_pdf", "from_page": 1, "to_page": 1, "copies": 2}],
        },
    ]
    step = {
        "id": "s1",
        "title": "In trang 1 ra PDF",
        "blocks": blocks,
        "hints": {"1": {"text": "a"}, "2": {"text": "b"}},
        "feedback": [{"code": "wrong_copies", "message": "Sai số bản."}],
    }
    doc = {
        "format": "authoring/1",
        "exercise": {"title": "In ấn", "sheet": "S"},
        "groups": [{"id": "g1", "sheet": "S", "steps": [step]}],
    }
    result = compile_authoring(doc, "bai-in")
    assert result.ok, result.issues
    (compiled,) = result.script["steps"]
    assert compiled["targets"] == {"cells": [], "sheet": "S"}
    assert [item["text"] for item in compiled["guide"]] == ["Nhập 2.", "Trong trang Print: bấm Print."]
    step["blocks"][3]["criteria"] = [{"type": "printed_to_pdf", "from_page": 3, "to_page": 1}]
    assert not compile_authoring(doc, "bai-in").ok


def test_saved_script_names_the_button_that_is_on_the_ribbon():
    """Chọn "Chèn" trong bộ chọn nút của Web (InsertCellstMenu): kịch bản lưu mã mũi tên thật trên Excel."""
    doc = json.loads((V1 / "examples" / "hai-trang-tinh.json").read_text(encoding="utf-8"))
    blocks = doc["groups"][0]["steps"][0]["blocks"]
    blocks.append({"id": "bzzzzz1", "kind": "ribbon", "tab": "TabHome", "control": "InsertCellstMenu"})
    result = compile_authoring(doc, "bai-thu")
    assert result.script is not None, result.errors
    text = json.dumps(result.script)
    assert '"InsertCellstMenu_Dropdown"' in text and '"InsertCellstMenu"' not in text
