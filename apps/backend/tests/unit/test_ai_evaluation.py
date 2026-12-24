"""Bộ đo AI soạn hướng dẫn (T5.8): chấm đúng từng loại lỗi trong lời, không gọi dịch vụ AI thật."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from openpyxl import load_workbook

from tutor_backend.ai.evaluation import Flaw, Lesson, compare_scripts, evaluate_lesson, load_lessons
from tutor_backend.ai.llm_client import LLMError, LLMResponse

ROOT = Path(__file__).resolve().parents[4]
MANIFEST = ROOT / "scripts" / "data" / "ai_eval_set.json"
GOOD = {
    "task": "Hãy tính cột này theo đề. Từ 10 triệu trở lên ghi Cao, còn lại ghi Thường.",
    "hint1": "Nghĩ xem kết quả cần lấy từ những cột nào.",
    "hint2": "Nhập công thức ở dòng đầu rồi sao chép xuống.",
}


class FakeClient:
    """Trả lời cả dàn ý (`outline`) lẫn viết lời (`step_writing`), ghi đè một vài trường của bước đầu."""

    model = "gia"

    def __init__(self, first: dict[str, Any] | None = None, *, reverse_outline: bool = False) -> None:
        self.first = first or {}
        self.reverse_outline = reverse_outline

    def complete_json(self, system: str, user: str, schema: dict[str, Any], schema_name: str) -> LLMResponse:
        payload = json.loads(user.split("\n", 1)[1])
        if schema_name == "outline":
            items = list(reversed(payload["viec"])) if self.reverse_outline else payload["viec"]
            source_ids = [line["ma"] for line in payload["de_bai"][:1]]
            steps = [{"title": "", "items": [item["ma"]], "sources": source_ids} for item in items]
            return LLMResponse({"steps": steps, "not_asked": []}, 100, 50, 1000)
        ids = [step["id"] for step in payload["buoc_can_viet"]]
        steps = [{"id": i, "title": f"Việc {n}", "arguments": [], **GOOD} for n, i in enumerate(ids, 1)]
        steps[0] |= self.first
        return LLMResponse({"steps": steps}, 100, 50, 1000)


@pytest.fixture(scope="module")
def lessons() -> dict[str, Lesson]:
    return {lesson.id: lesson for lesson in load_lessons(MANIFEST)}


@pytest.fixture(scope="module")
def script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("evaluate", ROOT / "scripts" / "evaluate_ai_authoring.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_set_has_files_and_both_parts(lessons: dict[str, Lesson]) -> None:
    for lesson in lessons.values():
        assert lesson.starter.is_file()
        assert lesson.solution.is_file()
        assert lesson.script is None or lesson.script.is_file()
    assert {lesson.held_out for lesson in lessons.values()} == {True, False}


def test_clean_writing(lessons: dict[str, Lesson]) -> None:
    result = evaluate_lesson(lessons["bang-luong"], FakeClient())
    assert (result.steps, result.clean_steps, result.flaws) == (3, 3, {})
    assert result.valid
    assert result.steps_right == 1.0
    assert result.order == 1.0
    assert (result.doubts, result.not_asked) == (0, 0)
    assert (result.calls, result.tokens, result.duration_ms) == (2, 300, 2000)
    assert result.details[0]["task"] == GOOD["task"]

    words_only = evaluate_lesson(lessons["bang-luong"], FakeClient(), words_only=True)
    assert (words_only.calls, words_only.tokens, words_only.order) == (1, 150, 1.0)

    reversed_run = evaluate_lesson(lessons["bang-luong"], FakeClient(reverse_outline=True))
    # Ba công thức dùng kết quả của nhau: dàn ý ngược vẫn được kéo về thứ tự làm được
    assert (reversed_run.steps_right, reversed_run.order) == (1.0, 1.0)


def test_compare_scripts_matches_one_to_one_and_scores_order() -> None:
    def script_with(ranges: list[str]) -> dict[str, Any]:
        return {
            "exercise": {"sheet": "S"},
            "steps": [{"targets": {"cells": [{"range": r, "role": "target"}]}, "checks": []} for r in ranges],
        }

    # Hai bước tay cùng trỏ A1:A4 nhưng bản AI chỉ có 1 bước A1:A4 → chỉ tính 1/2
    right, _, order = compare_scripts(script_with(["A1:A4"]), script_with(["A1:A4", "A1:A4"]))
    assert right == 0.5 and order is None
    # Đổi chỗ 2 bước cuối trong 3 bước: 2/3 cặp đúng thứ tự
    right2, _, order2 = compare_scripts(
        script_with(["A1:A2", "C1:C2", "B1:B2"]),
        script_with(["A1:A2", "B1:B2", "C1:C2"]),
    )
    assert right2 == 1.0 and order2 == pytest.approx(2 / 3)


@pytest.mark.parametrize(
    ("written", "flaw"),
    [
        ({"task": ""}, Flaw.KEPT),
        ({"task": "Tính phụ cấp ở ô E5."}, Flaw.ADDRESS),
        ({"task": "Phụ cấp của trưởng phòng là 987654 đồng."}, Flaw.NUMBER),
        ({"hint1": "Dùng hàm VLOOKUP để tra."}, Flaw.TOOL),
        ({"hint1": "Mở thẻ Formulas."}, Flaw.TOOL),
        ({"title": "Việc 2"}, Flaw.TITLE),
    ],
)
def test_flaws(lessons: dict[str, Lesson], written: dict[str, str], flaw: Flaw) -> None:
    result = evaluate_lesson(lessons["bang-luong"], FakeClient(written))
    assert flaw.value in result.details[0]["flaws"]
    assert result.clean_steps < result.steps


def test_answer_leak(lessons: dict[str, Lesson]) -> None:
    lesson = lessons["bang-luong"]
    formula = load_workbook(lesson.solution)[lesson.sheet]["E4"].value
    result = evaluate_lesson(lesson, FakeClient({"hint2": f"Gõ {formula} rồi Enter."}))
    assert Flaw.ANSWER.value in result.details[0]["flaws"]


def test_summary_reports_lowest_run_and_errors(script: ModuleType) -> None:
    # Hàng kết quả cũ (thiếu reviewed_steps, leaked, missing_criteria) vẫn đọc và in bảng được
    row = {
        "held_out": True, "steps": 10, "valid": True, "steps_right": None, "order": 0.75,
        "checks_shared": 1.0, "coverage": 1.0, "doubts": 2, "flaws": {}, "duration_ms": 2000, "tokens": 300,
    }  # fmt: skip
    rows = [
        {**row, "run": 1, "clean_steps": 10},
        {**row, "run": 2, "clean_steps": 6},
        {"run": 3, "held_out": True, "error": "mất mạng"},
    ]
    points = script.summary(rows)
    assert (points["clean"], points["clean_min"]) == (0.8, 0.6)
    assert (points["errors"], points["runs"]) == (1, 3)
    assert (points["reviewed"], points["leaked"], points["missing_criteria"]) == (None, None, None)
    text = script.table([{"model": "m", "results": rows}])
    assert "| m | 80% (60%) | 100% | — | 75% | 100% | 100% | — | 2,0 | — | — | 2,0 | 300 | 1/3 |" in text
    assert "Bài để chỉnh lời nhắc" not in text

    # Hàng kết quả mới có đủ cột Đã kiểm, Lọt, Thiếu mốc
    modern = [{**row, "run": 1, "clean_steps": 9, "reviewed_steps": 8, "leaked": 1, "missing_criteria": 2}]
    modern_text = script.table([{"model": "m2", "results": modern}])
    expected_modern = (
        "| m2 | 90% (90%) | 100% | — | 75% | 100% | 100% | 80% | 2,0 | 1 | 2 | 2,0 | 300 | 0/1 |"
    )
    assert expected_modern in modern_text


def test_service_error_does_not_stop_the_run(script: ModuleType, lessons: dict[str, Lesson]) -> None:
    class Broken(FakeClient):
        def complete_json(self, *args: Any) -> LLMResponse:
            raise LLMError("giới hạn lượt gọi")

    row = script.attempt(lessons["b16"], Broken(), 2, wait=0)
    assert row["error"] == "giới hạn lượt gọi"


def test_compare_scripts_matches_steps_without_target_cells() -> None:
    """Đổi cỡ dòng/cột và xuất PDF không có ô đích: ghép theo dòng, cột, bản in của điều kiện."""

    def script(*steps: tuple[list[str], dict[str, object]]) -> dict[str, object]:
        return {
            "exercise": {"sheet": "S"},
            "steps": [
                {"targets": {"cells": [{"range": a} for a in cells]}, "checks": [check]}
                for cells, check in steps
            ],
        }

    rows = {"type": "row_col_size", "rows": "9:20", "equals": 25}
    cols = {"type": "row_col_size", "cols": "F:H", "equals": 10}
    hand = script(([], rows), ([], cols), ([], {"type": "printed_to_pdf"}))

    # Bước máy dựng có ô để bấm chọn (A9:A20), bản soạn tay thì không: vẫn là một việc
    assert compare_scripts(script((["A9:A20"], rows), (["F1:H1"], cols)), hand) == (2 / 3, 2 / 3, 1.0)
    other = script((["A1:A3"], {"type": "row_col_size", "rows": "1:3", "equals": 25}))
    assert compare_scripts(other, hand)[:2] == (0.0, 0.0)
