"""Kiểm thử lập dàn ý bằng AI (`ai/outline.py`): prompt, kiểm tra/thử lại, tự sửa và chốt chặn bỏ mục."""

import json
from pathlib import Path
from typing import Any

import pytest
from openpyxl import Workbook
from openpyxl.styles import Font

from excel_core.authoring.assignment_text import AssignmentLine
from excel_core.authoring.suggest import Task, plan_suggestions_from_files
from tutor_backend.ai.llm_client import LLMError, LLMOutputError, LLMQuotaError, LLMResponse
from tutor_backend.ai.outline import (
    MISSING_ITEM_DOUBT,
    NO_SOURCE_DOUBT,
    SCHEMA_NAME,
    OutlineStep,
    _item_brief,
    outline_lesson,
    outline_prompt,
)

FIXTURES = Path(__file__).resolve().parents[4] / "packages" / "excel_core" / "tests" / "fixtures"
CONG_THUC = FIXTURES / "authoring" / "cong-thuc"
LINES = (
    AssignmentLine("d1", "Câu 1: Tính cột Phụ cấp bằng hàm VLOOKUP.", "prompt", None, 0, 0),
    AssignmentLine("d2", "Câu 2: Tính cột Tổng lương.", "prompt", None, 0, 0),
    AssignmentLine("d3", "Câu 3: Xếp loại nhân viên.", "prompt", None, 0, 0),
)


class ScriptedClient:
    """Client giả trả lần lượt từng phản hồi hoặc ném lỗi theo danh sách định sẵn."""

    model = "gia"

    def __init__(self, responses: list[Any]) -> None:
        self._responses = list(responses)
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, system: str, user: str, schema: dict[str, Any], schema_name: str) -> LLMResponse:
        self.calls.append((schema_name, user))
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return LLMResponse(item, prompt_tokens=100, completion_tokens=40, duration_ms=15)


def _cong_thuc_plan():
    return plan_suggestions_from_files(CONG_THUC / "de.xlsx", CONG_THUC / "dap-an.xlsx")


def test_empty_lines_skips_ai_and_returns_default_groups():
    plan = _cong_thuc_plan()
    client = ScriptedClient([])

    steps, report = outline_lesson(client, "Bảng lương", "Bang_luong", plan, ())

    assert client.calls == []
    assert report.calls == 0
    assert [step.items for step in steps] == list(plan.default_groups())
    assert all(step.sources == () for step in steps)
    assert report.doubts == {}
    assert report.not_asked == {}


def test_prompt_uses_vietnamese_keys_strips_r1c1_adds_column_and_caps_multi_changes():
    plan = _cong_thuc_plan()
    prompt = outline_prompt("Bảng lương", "Bang_luong", plan, LINES)
    payload = json.loads(prompt.split("\n", 1)[1])

    assert payload["bai"] == "Bảng lương"
    assert payload["de_bai"][0] == {"ma": "d1", "trang": None, "chu": LINES[0].text}
    first = payload["viec"][0]
    assert first["ma"] == "c1"
    assert first["trang"] == "Bang_luong"
    assert first["loai"] == "nhập công thức"
    assert first["cot"] == "Phụ cấp"
    assert "(R1C1" not in first["sau"]

    # Mục nhiều thay đổi (trang in): gửi tối đa 5 thay đổi kèm so_thay_doi
    trang_in = FIXTURES / "authoring" / "trang-in"
    page_plan = plan_suggestions_from_files(trang_in / "de.xlsx", trang_in / "dap-an.xlsx")
    page_payload = json.loads(outline_prompt("Trang in", "Bao_cao", page_plan, LINES[:1]).split("\n", 1)[1])
    page_item = page_payload["viec"][0]
    assert page_item["so_thay_doi"] == 5
    assert len(page_item["thay_doi"]) <= 5


def test_valid_answer_keeps_order_sources_and_allows_skippable_not_asked(tmp_path: Path):
    # Tạo bài có 1 mục DATA và 1 mục FORMAT để kiểm `not_asked` hợp lệ với FORMAT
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

    plan = plan_suggestions_from_files(starter, solution)
    data_id = next(item.id for item in plan.items if item.task == Task.DATA)
    fmt_id = next(item.id for item in plan.items if item.task == Task.FORMAT)
    line = AssignmentLine("d1", "Nhập tên nhân viên.", "prompt", None, 0, 0)
    client = ScriptedClient(
        [
            {
                "steps": [{"title": "Nhập tên", "items": [data_id], "sources": ["d1"]}],
                "not_asked": [{"item": fmt_id, "reason": "Đề không yêu cầu in đậm tiêu đề"}],
            }
        ]
    )

    steps, report = outline_lesson(client, "Thử", "S", plan, (line,))

    assert client.calls[0][0] == SCHEMA_NAME
    assert steps == [OutlineStep("Nhập tên", (data_id,), ("d1",))]
    assert report.calls == 1
    assert report.not_asked == {fmt_id: "Đề không yêu cầu in đậm tiêu đề"}
    assert report.doubts == {}
    assert plan.arrange([list(s.items) for s in steps]).suggestions.steps


def test_validation_error_retries_once_and_keeps_answer_with_fewer_errors():
    plan = _cong_thuc_plan()
    bad_first = {
        "steps": [
            {"title": "Bước 1", "items": ["c1", "c99"], "sources": ["d1"]},
            {"title": "Rỗng", "items": [], "sources": []},
        ],
        "not_asked": [{"item": "c1", "reason": "trùng"}],
    }
    clean_second = {
        "steps": [
            {"title": "Tính Tổng", "items": ["c2"], "sources": ["d2"]},
            {"title": "Tính Phụ cấp", "items": ["c1"], "sources": ["d1"]},
            {"title": "Xếp loại", "items": ["c3"], "sources": ["d3"]},
        ],
        "not_asked": [],
    }
    client = ScriptedClient([bad_first, clean_second])

    steps, report = outline_lesson(client, "Bảng lương", "Bang_luong", plan, LINES)

    assert report.calls == 2
    assert "c99" in client.calls[1][1]
    assert [step.items for step in steps] == [("c2",), ("c1",), ("c3",)]
    assert report.doubts == {}


def test_repair_handles_unknown_duplicate_missing_and_blocks_non_skippable_not_asked():
    plan = _cong_thuc_plan()
    # Cả hai lần đều lỗi: lần 2 ít lỗi hơn nhưng bỏ sót c2 và cố bỏ c3 (FORMULA - không được bỏ)
    worse_first = {
        "steps": [{"title": "Bước 1", "items": ["c1", "c1", "c99", "c88"], "sources": ["d1"]}],
        "not_asked": [],
    }
    better_second = {
        "steps": [{"title": "Bước 1", "items": ["c1", "c1", "c99"], "sources": ["d1", "d99"]}],
        "not_asked": [{"item": "c3", "reason": "tưởng không cần"}],
    }
    client = ScriptedClient([worse_first, better_second])

    steps, report = outline_lesson(client, "Bảng lương", "Bang_luong", plan, LINES)

    assert report.calls == 2
    # c2 chèn ngay sau c1; c3 bị chặn không cho bỏ nên chèn ngay sau c2
    assert [step.items for step in steps] == [("c1",), ("c2",), ("c3",)]
    assert steps[0].sources == ("d1",)  # d99 bị lọc bỏ
    assert report.not_asked == {}
    assert MISSING_ITEM_DOUBT in report.doubts[1]
    assert NO_SOURCE_DOUBT in report.doubts[1]
    assert "AI cho rằng đề không yêu cầu việc này: tưởng không cần" in report.doubts[2]
    assert plan.arrange([list(s.items) for s in steps]).suggestions.steps


def test_step_without_sources_gets_doubt_when_prompt_has_lines():
    plan = _cong_thuc_plan()
    client = ScriptedClient(
        [
            {
                "steps": [
                    {"title": "Bước 1", "items": ["c1"], "sources": ["d1"]},
                    {"title": "Bước 2", "items": ["c2", "c3"], "sources": []},
                ],
                "not_asked": [],
            }
        ]
    )

    steps, report = outline_lesson(client, "Bảng lương", "Bang_luong", plan, LINES)

    assert len(steps) == 2
    assert 0 not in report.doubts
    assert report.doubts[1] == [NO_SOURCE_DOUBT]


def test_output_error_retries_once_and_other_llm_errors_propagate():
    plan = _cong_thuc_plan()
    good = {
        "steps": [
            {"title": "B1", "items": ["c1"], "sources": ["d1"]},
            {"title": "B2", "items": ["c2"], "sources": ["d2"]},
            {"title": "B3", "items": ["c3"], "sources": ["d3"]},
        ],
        "not_asked": [],
    }
    retried = ScriptedClient([LLMOutputError("rỗng", prompt_tokens=10, duration_ms=5), good])
    steps, report = outline_lesson(retried, "Bảng lương", "Bang_luong", plan, LINES)
    assert len(steps) == 3 and report.calls == 2 and report.prompt_tokens == 110

    both_broken = ScriptedClient(
        [
            LLMOutputError("lỗi 1", prompt_tokens=10, completion_tokens=5, duration_ms=7),
            LLMOutputError("lỗi 2", prompt_tokens=12, completion_tokens=3, duration_ms=8),
        ]
    )
    with pytest.raises(LLMOutputError) as exc_info:
        outline_lesson(both_broken, "Bảng lương", "Bang_luong", plan, LINES)
    assert (exc_info.value.prompt_tokens, exc_info.value.completion_tokens, exc_info.value.duration_ms) == (
        22,
        8,
        15,
    )

    for error in (LLMQuotaError("hết hạn mức"), LLMError("mất mạng")):
        client = ScriptedClient([error])
        with pytest.raises(type(error)):
            outline_lesson(client, "Bảng lương", "Bang_luong", plan, LINES)
        assert len(client.calls) == 1


def test_no_trace_keeps_uncovered_valid_sources_and_drops_unknown_or_used():
    plan = _cong_thuc_plan()
    lines = (
        *LINES,
        AssignmentLine("d4", "Câu 4: In thử trang đầu.", "prompt", None, 0, 0),
    )
    client = ScriptedClient(
        [
            {
                "steps": [
                    {"title": "Phụ cấp", "items": ["c1"], "sources": ["d1"]},
                    {"title": "Tổng", "items": ["c2"], "sources": ["d2"]},
                    {"title": "Tổng cộng", "items": ["c3"], "sources": ["d3"]},
                ],
                "not_asked": [],
                "no_trace": [
                    {"source": "d4", "reason": "Thao tác in thử không lưu vào file"},
                    {"source": "d1", "reason": "đã dùng ở bước 1 nên phải bỏ"},
                    {"source": "d99", "reason": "mã lạ phải bỏ"},
                ],
            }
        ]
    )

    _, report = outline_lesson(client, "Bảng lương", "Bang_luong", plan, lines)

    assert report.calls == 1
    assert report.no_trace == {"d4": "Thao tác in thử không lưu vào file"}


def test_malformed_or_missing_no_trace_does_not_trigger_retry():
    plan = _cong_thuc_plan()
    client = ScriptedClient(
        [
            {
                "steps": [
                    {"title": "Phụ cấp", "items": ["c1"], "sources": ["d1"]},
                    {"title": "Tổng", "items": ["c2"], "sources": ["d2"]},
                    {"title": "Tổng cộng", "items": ["c3"], "sources": ["d3"]},
                ],
                "not_asked": [],
                "no_trace": "sai-kieu",
            }
        ]
    )

    _, report = outline_lesson(client, "Bảng lương", "Bang_luong", plan, LINES)

    assert report.calls == 1
    assert report.no_trace == {}


def test_item_brief_formats_replacement_item(tmp_path: Path):
    starter, solution = tmp_path / "de.xlsx", tmp_path / "dap-an.xlsx"
    rows = [
        ("NV1", "Nam"),
        ("NV2", "Nữ"),
        ("NV3", "Nam"),
        ("NV4", "Nữ"),
        ("NV5", "Nam"),
    ]
    for path, replaced in ((starter, False), (solution, True)):
        book = Workbook()
        ws = book.active
        assert ws is not None
        ws.title = "Danh_sach"
        ws["A1"] = "Thay Nam thành Khác trong cột Giới tính."
        ws["A3"], ws["B3"] = "Mã", "Giới tính"
        ws["A3"].font = Font(bold=True)
        ws["B3"].font = Font(bold=True)
        for idx, (code, sex) in enumerate(rows, start=4):
            ws.cell(idx, 1, code)
            ws.cell(idx, 2, "Khác" if replaced and sex == "Nam" else sex)
        book.save(path)

    plan = plan_suggestions_from_files(starter, solution)
    assert len(plan.items) == 1
    brief = _item_brief(plan.items[0], "Danh_sach", plan)

    assert brief == {
        "ma": "c1",
        "trang": "Danh_sach",
        "loai": "tìm và thay thế",
        "vung": "B4:B8",
        "thay_the": "Nam → Khác",
        "cot": "Giới tính",
    }
    assert "truoc" not in brief and "sau" not in brief
