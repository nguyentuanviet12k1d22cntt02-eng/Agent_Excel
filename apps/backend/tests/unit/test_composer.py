"""Kiểm thử luồng soạn bài trọn gói (`ai/composer.py`): thứ tự theo đề, gộp bước, dự phòng và tiến độ."""

import json
import re
import zipfile
from pathlib import Path
from typing import Any

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

from excel_core.authoring import CheckState, draft_self_check
from tutor_backend.ai.composer import OUTLINE_FALLBACK_NOTE, compose_lesson
from tutor_backend.ai.llm_client import LLMError, LLMOutputError, LLMQuotaError, LLMResponse
from tutor_backend.ai.outline import NO_SOURCE_DOUBT

FIXTURES = Path(__file__).resolve().parents[4] / "packages" / "excel_core" / "tests" / "fixtures"
CONG_THUC = FIXTURES / "authoring" / "cong-thuc"


def _cache_formulas(path: Path, values: dict[str, dict[str, float]]) -> Path:
    order = load_workbook(path).sheetnames
    with zipfile.ZipFile(path) as source:
        parts = {item: source.read(item) for item in source.namelist()}
    for sheet, cells in values.items():
        part = f"xl/worksheets/sheet{order.index(sheet) + 1}.xml"
        text = parts[part].decode("utf-8")
        for cell, value in cells.items():
            text = re.sub(
                rf'(<c r="{cell}"[^>]*><f>[^<]*</f>)<v ?/?>(</v>)?',
                rf"\g<1><v>{value}</v>",
                text,
            )
        parts[part] = text.encode("utf-8")
    with zipfile.ZipFile(path, "w") as target:
        for item, data in parts.items():
            target.writestr(item, data)
    return path


class FakeComposerAI:
    """Client giả hỗ trợ cả hai lược đồ `outline` và `step_writing`."""

    model = "gia"

    def __init__(self, outline_answer: Any = None) -> None:
        self.outline_answer = outline_answer
        self.write_prompts: list[dict[str, Any]] = []

    def complete_json(self, system: str, user: str, schema: dict[str, Any], schema_name: str) -> LLMResponse:
        payload = json.loads(user.split("\n", 1)[1])
        if schema_name == "outline":
            if isinstance(self.outline_answer, Exception):
                raise self.outline_answer
            if self.outline_answer is not None:
                return LLMResponse(self.outline_answer, 120, 60, 20)
            steps = [
                {"title": f"Dàn ý {item['ma']}", "items": [item["ma"]], "sources": []}
                for item in payload["viec"]
            ]
            return LLMResponse({"steps": steps, "not_asked": []}, 120, 60, 20)

        self.write_prompts.append(payload)
        written = [
            {
                "id": step["id"],
                "title": f"Viết: {step['ten_hien_tai']}"[:80],
                "task": "Bạn thực hiện yêu cầu tại vùng được khoanh.",
                "hint1": "Đọc kỹ yêu cầu của đề bài.",
                "hint2": "Dùng công cụ tương ứng trên Excel.",
                "arguments": [],
            }
            for step in payload["buoc_can_viet"]
        ]
        return LLMResponse({"steps": written}, 200, 80, 30)


def test_compose_follows_prompt_order_passes_sources_and_reports_progress():
    outline_answer = {
        "steps": [
            {"title": "Tính Tổng trước", "items": ["c2"], "sources": ["d1"]},
            {"title": "Tra Phụ cấp", "items": ["c1"], "sources": ["d2"]},
            {"title": "Xếp loại", "items": ["c3"], "sources": []},
        ],
        "not_asked": [],
    }
    ai = FakeComposerAI(outline_answer)
    events: list[tuple[str, int, int]] = []

    result = compose_lesson(
        ai,
        "Bảng lương",
        "Câu 1: Tính tổng.\nCâu 2: Tính phụ cấp.",
        "Bang_luong",
        CONG_THUC / "de.xlsx",
        CONG_THUC / "dap-an.xlsx",
        progress=lambda stage, done, total: events.append((stage, done, total)),
    )

    assert events == [("read", 0, 1), ("outline", 0, 1), ("write", 0, 3)]
    assert (result.calls, result.duration_ms, result.prompt_tokens, result.completion_tokens) == (
        2,
        50,
        320,
        140,
    )
    # Tên bước dàn ý được đưa làm ten_hien_tai cho step_writer
    briefs = ai.write_prompts[0]["buoc_can_viet"]
    assert [b["ten_hien_tai"] for b in briefs] == ["Tính Tổng trước", "Tra Phụ cấp", "Xếp loại"]
    assert briefs[0]["cau_de"] == ["Câu 1: Tính tổng."]
    assert briefs[1]["cau_de"] == ["Câu 2: Tính phụ cấp."]
    assert "cau_de" not in briefs[2]
    assert [line.id for line in result.per_step[0].sources] == ["d1"]
    assert result.per_step[0].doubts == ()
    assert result.per_step[2].doubts == (NO_SOURCE_DOUBT,)


def test_compose_merges_steps_on_same_sheet_and_passes_self_check(tmp_path: Path):
    def make_book(path: Path, *, solved: bool) -> Path:
        book = Workbook()
        ws = book.active
        assert ws is not None
        ws.title = "Ban_hang"
        ws.append(["Số lượng", "Đơn giá", "Thành tiền"])
        for row in range(2, 6):
            ws.cell(row, 1, row)
            ws.cell(row, 2, 100)
            if solved:
                cell = ws.cell(row, 3, f"=A{row}*B{row}")
                cell.font = Font(bold=True)
        book.save(path)
        if solved:
            _cache_formulas(path, {"Ban_hang": {f"C{r}": r * 100 for r in range(2, 6)}})
        return path

    starter = make_book(tmp_path / "de.xlsx", solved=False)
    solution = make_book(tmp_path / "dap-an.xlsx", solved=True)
    ai = FakeComposerAI(
        {
            "steps": [{"title": "Tính và in đậm Thành tiền", "items": ["c1", "c2"], "sources": ["d1"]}],
            "not_asked": [],
        }
    )

    result = compose_lesson(
        ai, "Bán hàng", "Câu 1: Tính Thành tiền rồi in đậm.", "Ban_hang", starter, solution
    )

    assert len(result.steps) == 1
    assert result.steps[0].step["title"] == "Viết: Tính và in đậm Thành tiền"
    doc = result.plan_result.doc("Bán hàng", "Ban_hang", keep_order=True)
    doc["groups"][0]["steps"] = [result.steps[0].step]
    report = draft_self_check(doc, "ban-hang", starter, solution)
    assert report.compiled and all(r.state == CheckState.PASSED for r in report.results)


def test_compose_falls_back_to_default_when_outline_output_fails():
    ai = FakeComposerAI(LLMOutputError("JSON bị cắt", prompt_tokens=30, completion_tokens=10, duration_ms=9))

    result = compose_lesson(
        ai,
        "Bảng lương",
        "Câu 1: Tính lương.",
        "Bang_luong",
        CONG_THUC / "de.xlsx",
        CONG_THUC / "dap-an.xlsx",
    )

    assert OUTLINE_FALLBACK_NOTE in result.outline.notes
    assert len(result.steps) == 3
    assert result.writing.calls == 1
    assert result.outline.calls == 2
    assert result.calls == 3
    assert result.prompt_tokens == 260


@pytest.mark.parametrize("error", [LLMQuotaError("hết token"), LLMError("lỗi mạng")])
def test_compose_propagates_quota_and_service_errors(error: Exception):
    ai = FakeComposerAI(error)
    with pytest.raises(type(error)):
        compose_lesson(
            ai,
            "Bảng lương",
            "Câu 1: Tính lương.",
            "Bang_luong",
            CONG_THUC / "de.xlsx",
            CONG_THUC / "dap-an.xlsx",
        )
