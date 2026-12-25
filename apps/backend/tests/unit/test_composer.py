"""Kiểm thử luồng soạn bài trọn gói (`ai/composer.py`): thứ tự theo đề, gộp bước, dự phòng và tiến độ."""

import json
import re
import zipfile
from pathlib import Path
from typing import Any

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

from excel_core.authoring import CheckState, DraftSelfCheck, StepProbe, WrongAnswer, draft_self_check
from tutor_backend.ai.composer import OUTLINE_FALLBACK_NOTE, compose_lesson
from tutor_backend.ai.llm_client import LLMError, LLMOutputError, LLMQuotaError, LLMResponse
from tutor_backend.ai.outline import NO_SOURCE_DOUBT
from tutor_backend.ai.review import (
    KEPT_DOUBT,
    NO_SOURCE_LESSON_DOUBT,
    PROBE_ERROR_DOUBT,
    REPAIR_ERROR_NOTE,
    summarize_doubts,
)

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
                "task": "Bạn thực hiện yêu cầu. Từ 10 triệu trở lên ghi Cao, còn lại ghi Thường.",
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

    assert events == [("read", 0, 1), ("outline", 0, 1), ("write", 0, 3), ("check", 0, 2)]
    assert (result.calls, result.duration_ms, result.prompt_tokens, result.completion_tokens) == (
        2,
        50,
        320,
        140,
    )
    # Tên bước dàn ý được đưa làm ten_hien_tai cho step_writer. Đề hỏi tổng trước nhưng tổng cộng cả phụ cấp:
    # bước tra phụ cấp được kéo lên, câu đề làm căn cứ đi theo đúng bước của nó
    briefs = ai.write_prompts[0]["buoc_can_viet"]
    assert [b["ten_hien_tai"] for b in briefs] == ["Tra Phụ cấp", "Tính Tổng trước", "Xếp loại"]
    assert briefs[0]["cau_de"] == ["Câu 2: Tính phụ cấp."]
    assert briefs[1]["cau_de"] == ["Câu 1: Tính tổng."]
    assert "cau_de" not in briefs[2]
    assert [line.id for line in result.per_step[0].sources] == ["d2"]
    assert result.per_step[0].doubts == ()
    assert result.per_step[0].reviewed is True
    assert result.per_step[2].doubts == (NO_SOURCE_DOUBT,)
    assert result.per_step[2].reviewed is False


def test_lesson_without_any_prompt_line_warns_once_instead_of_on_every_step():
    result = compose_lesson(
        FakeComposerAI(None),
        "Bảng lương",
        None,
        "Bang_luong",
        CONG_THUC / "de.xlsx",
        CONG_THUC / "dap-an.xlsx",
    )

    assert len(result.per_step) == 3
    assert all(NO_SOURCE_DOUBT not in meta.doubts for meta in result.per_step)
    assert result.lesson_doubts.count(NO_SOURCE_LESSON_DOUBT) == 1


def test_missing_prompt_lines_are_gathered_only_when_most_steps_lack_them():
    doc = {"groups": []}
    few, _ = summarize_doubts(doc, ["a", "b", "c"], [[], [NO_SOURCE_DOUBT], [NO_SOURCE_DOUBT]], None, {}, {})
    assert [review.doubts for review in few] == [(), (), ()]
    half = [[], [NO_SOURCE_DOUBT]]
    reviews, lesson = summarize_doubts(doc, ["a", "b"], half, None, {}, {})
    assert reviews[1].doubts == (NO_SOURCE_DOUBT,) and lesson == ()
    _, lesson = summarize_doubts(doc, ["a", "b", "c"], [[], *half[1:] * 2], None, {}, {})
    assert "1/3 bước" in lesson[0]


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


class RepairClient:
    """Client giả trả từng phản hồi `step_writing` theo lượt để kiểm vòng tự sửa lời."""

    model = "gia"

    def __init__(self, write_replies: list[Any], outline_answer: dict[str, Any] | None = None) -> None:
        self._replies = list(write_replies)
        self._outline = outline_answer
        self.write_payloads: list[dict[str, Any]] = []

    def complete_json(self, system: str, user: str, schema: dict[str, Any], schema_name: str) -> LLMResponse:
        payload = json.loads(user.split("\n", 1)[1])
        if schema_name == "outline":
            if self._outline is not None:
                return LLMResponse(self._outline, 100, 40, 10)
            steps = [
                {"title": f"Bước {i}", "items": [item["ma"]], "sources": ["d1"]}
                for i, item in enumerate(payload["viec"], start=1)
            ]
            return LLMResponse({"steps": steps, "not_asked": [], "no_trace": []}, 100, 40, 10)
        self.write_payloads.append(payload)
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        steps = reply(payload["buoc_can_viet"]) if callable(reply) else reply
        return LLMResponse({"steps": steps}, 150, 60, 20)


def _clean_step(step: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    return {
        "id": step["id"],
        "title": f"Sạch: {step['ten_hien_tai']}"[:80],
        "task": "Bạn thực hiện yêu cầu. Từ 10 triệu trở lên ghi Cao, còn lại ghi Thường.",
        "hint1": "Đọc kỹ yêu cầu của đề bài.",
        "hint2": "Dùng công cụ tương ứng trên Excel.",
        "arguments": [],
        **overrides,
    }


def test_repair_round_one_fixes_only_faulty_step_and_marks_all_reviewed():
    def initial(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = [_clean_step(item) for item in items]
        out[0]["hint1"] = "Dùng hàm VLOOKUP để tra phụ cấp."  # lỗi TOOL ở duy nhất bước 1
        return out

    def fix_round_1(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [_clean_step(item, hint1="Nghĩ xem phụ cấp lấy từ bảng nào.") for item in items]

    ai = RepairClient([initial, fix_round_1])
    events: list[tuple[str, int, int]] = []
    result = compose_lesson(
        ai,
        "Bảng lương",
        "Câu 1: Tính bảng lương.",
        "Bang_luong",
        CONG_THUC / "de.xlsx",
        CONG_THUC / "dap-an.xlsx",
        progress=lambda stage, done, total: events.append((stage, done, total)),
    )

    assert len(ai.write_payloads) == 2
    # Chỉ bước lỗi được gửi lại ở vòng sửa, kèm loi_can_sua
    resent = ai.write_payloads[1]["buoc_can_viet"]
    assert len(resent) == 1
    assert resent[0]["id"] == result.steps[0].step["id"]
    assert any("Gợi ý cấp 1" in msg for msg in resent[0]["loi_can_sua"])
    assert ("check", 0, 2) in events and ("check", 1, 2) in events and ("check", 2, 2) not in events
    assert all(meta.reviewed for meta in result.per_step)
    assert all(meta.doubts == () for meta in result.per_step)
    assert result.calls == 3


def test_repair_stops_after_two_rounds_and_rejects_worse_revision():
    def initial(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = [_clean_step(item) for item in items]
        out[0]["hint1"] = "Mở thẻ Formulas."  # 1 lỗi TOOL
        return out

    def worse(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        # 2 lỗi (TOOL + NUMBER): tệ hơn bản cũ nên không được nhận
        return [
            _clean_step(
                item,
                task="Hệ số là 987654.",
                hint1="Mở thẻ Formulas.",
            )
            for item in items
        ]

    ai = RepairClient([initial, worse, worse])
    result = compose_lesson(
        ai,
        "Bảng lương",
        "Câu 1: Tính bảng lương.",
        "Bang_luong",
        CONG_THUC / "de.xlsx",
        CONG_THUC / "dap-an.xlsx",
    )

    assert len(ai.write_payloads) == 3  # 1 viết + tối đa 2 vòng sửa
    # Bản cũ được giữ nguyên, không bị ghi đè bằng bản có số 987654
    task_text = result.steps[0].step["blocks"][0]["text"]
    assert "987654" not in task_text
    assert result.per_step[0].reviewed is False
    assert any("Gợi ý cấp 1" in doubt for doubt in result.per_step[0].doubts)
    assert result.per_step[1].reviewed is True


def test_llm_error_during_repair_keeps_previous_writing():
    def initial(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = [_clean_step(item) for item in items]
        out[0]["hint1"] = "Mở thẻ Home."
        return out

    ai = RepairClient([initial, LLMError("mất mạng giữa vòng sửa")])
    result = compose_lesson(
        ai,
        "Bảng lương",
        "Câu 1: Tính bảng lương.",
        "Bang_luong",
        CONG_THUC / "de.xlsx",
        CONG_THUC / "dap-an.xlsx",
    )

    assert len(result.steps) == 3
    assert REPAIR_ERROR_NOTE in result.writing.report.notes
    assert result.per_step[0].reviewed is False
    assert result.per_step[1].reviewed is True


def test_loose_probe_adds_doubt_and_probe_exception_marks_all_unreviewed():
    ai = RepairClient([lambda items: [_clean_step(item) for item in items]])

    def loose_probe(doc: dict[str, Any], changes: Any) -> tuple[DraftSelfCheck, dict[str, StepProbe]]:
        first_id = doc["groups"][0]["steps"][0]["id"]
        probes = {
            first_id: StepProbe(
                tried=3,
                missed=(WrongAnswer("formula_hardcoded", "gõ số thay cho công thức", 0),),
            )
        }
        return DraftSelfCheck(compiled=True), probes

    loose = compose_lesson(
        ai,
        "Bảng lương",
        "Câu 1: Tính bảng lương.",
        "Bang_luong",
        CONG_THUC / "de.xlsx",
        CONG_THUC / "dap-an.xlsx",
        probe=loose_probe,
    )
    assert loose.per_step[0].reviewed is False
    assert "Điều kiện chấm chưa bắt được: gõ số thay cho công thức" in loose.per_step[0].doubts
    assert loose.per_step[1].reviewed is True

    ai2 = RepairClient([lambda items: [_clean_step(item) for item in items]])

    def broken_probe(*_: Any) -> tuple[DraftSelfCheck, dict[str, StepProbe]]:
        raise RuntimeError("lỗi bất ngờ trong probe")

    broken = compose_lesson(
        ai2,
        "Bảng lương",
        "Câu 1: Tính bảng lương.",
        "Bang_luong",
        CONG_THUC / "de.xlsx",
        CONG_THUC / "dap-an.xlsx",
        probe=broken_probe,
    )
    assert PROBE_ERROR_DOUBT in broken.lesson_doubts
    assert all(not meta.reviewed for meta in broken.per_step)


def test_compose_propagates_not_asked_reason_and_uncovered_lines(tmp_path: Path):
    starter, solution = tmp_path / "de.xlsx", tmp_path / "dap-an.xlsx"
    book = Workbook()
    ws = book.active
    assert ws is not None
    ws.title = "S"
    ws["A1"] = "Tên"
    book.save(starter)
    ws["A2"] = "An"
    ws["A1"].font = Font(bold=True)
    book.save(solution)

    ai = RepairClient(
        [lambda items: [_clean_step(item) for item in items]],
        outline_answer={
            "steps": [{"title": "Nhập tên", "items": ["c1"], "sources": ["d1"]}],
            "not_asked": [{"item": "c2", "reason": "đề không bảo in đậm"}],
            "no_trace": [{"source": "d2", "reason": "in thử không đổi file"}],
        },
    )
    result = compose_lesson(ai, "Thử", "Câu 1: Nhập tên.\nCâu 2: In thử bảng.", "S", starter, solution)

    assert any(skip.reason == "Đề không yêu cầu: đề không bảo in đậm" for skip in result.plan_result.skipped)
    assert [(line.id, reason) for line, reason in result.uncovered] == [("d2", "in thử không đổi file")]
    assert len(result.optional) == 1
    assert result.optional[0].reason == "đề không bảo in đậm"
    assert result.optional[0].suggestion.step["blocks"]


def test_lesson_that_does_not_compile_is_never_marked_checked():
    ai = RepairClient([lambda items: [_clean_step(item) for item in items]])
    result = compose_lesson(
        ai,
        "Bảng lương",
        "Câu 1: Tính bảng lương.",
        "Bang_luong",
        CONG_THUC / "de.xlsx",
        CONG_THUC / "dap-an.xlsx",
        probe=lambda doc, changes: (DraftSelfCheck(compiled=False), {}),
    )
    assert not any(meta.reviewed for meta in result.per_step)


def test_step_the_ai_did_not_write_needs_review():
    ai = RepairClient([lambda items: [_clean_step(item) for item in items[1:]]] + [lambda items: []] * 2)
    result = compose_lesson(
        ai,
        "Bảng lương",
        "Câu 1: Tính bảng lương.",
        "Bang_luong",
        CONG_THUC / "de.xlsx",
        CONG_THUC / "dap-an.xlsx",
    )
    assert KEPT_DOUBT in result.per_step[0].doubts
    assert [meta.reviewed for meta in result.per_step] == [False, True, True]
