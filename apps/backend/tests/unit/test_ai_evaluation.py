"""Bộ đo AI soạn hướng dẫn (T5.8): chấm đúng từng loại lỗi trong lời, không gọi dịch vụ AI thật."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from openpyxl import load_workbook

from tutor_backend.ai.evaluation import Flaw, Lesson, evaluate_lesson, load_lessons
from tutor_backend.ai.llm_client import LLMError, LLMResponse

ROOT = Path(__file__).resolve().parents[4]
MANIFEST = ROOT / "scripts" / "data" / "ai_eval_set.json"
GOOD = {
    "task": "Hãy tính cột này theo yêu cầu của đề.",
    "hint1": "Nghĩ xem kết quả cần lấy từ những cột nào.",
    "hint2": "Nhập công thức ở dòng đầu rồi sao chép xuống.",
}


class FakeClient:
    """Trả lời mọi bước bằng `GOOD`, ghi đè một vài trường của bước đầu tiên."""

    model = "gia"

    def __init__(self, first: dict[str, Any] | None = None) -> None:
        self.first = first or {}

    def complete_json(self, system: str, user: str, schema: dict[str, Any], schema_name: str) -> LLMResponse:
        ids = [step["id"] for step in json.loads(user.split("\n", 1)[1])["buoc_can_viet"]]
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
    assert (result.calls, result.tokens, result.duration_ms) == (1, 150, 1000)
    assert result.details[0]["task"] == GOOD["task"]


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
    row = {
        "held_out": True, "steps": 10, "valid": True, "steps_right": None, "checks_shared": 1.0,
        "coverage": 1.0, "flaws": {}, "duration_ms": 2000, "tokens": 300,
    }  # fmt: skip
    rows = [
        {**row, "run": 1, "clean_steps": 10},
        {**row, "run": 2, "clean_steps": 6},
        {"run": 3, "held_out": True, "error": "mất mạng"},
    ]
    points = script.summary(rows)
    assert (points["clean"], points["clean_min"]) == (0.8, 0.6)
    assert (points["errors"], points["runs"]) == (1, 3)
    text = script.table([{"model": "m", "results": rows}])
    assert "| m | 80% (60%) | 100% | — | 100% | 100% | 2,0 | 300 | 1/3 |" in text
    assert "Bài để chỉnh lời nhắc" not in text


def test_service_error_does_not_stop_the_run(script: ModuleType, lessons: dict[str, Lesson]) -> None:
    class Broken(FakeClient):
        def complete_json(self, *args: Any) -> LLMResponse:
            raise LLMError("giới hạn lượt gọi")

    row = script.attempt(lessons["b16"], Broken(), 2, wait=0)
    assert row["error"] == "giới hạn lượt gọi"
