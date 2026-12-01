"""Desktop chạy kịch bản biên dịch từ tài liệu soạn (bước 2.3 kế hoạch xây dựng lại trình soạn).

Bài kiểu bài 07 soạn bằng các khối của trình soạn (examples/bai-07-hai-trang.json): phiên chạy thử dẫn đúng
chuỗi thao tác của từng bước, cờ Red Flag đạt khi bài làm đúng, câu hỏi Hộp Tên chấm đúng/sai.
Không cần Excel: trạng thái bài làm lấy từ file đáp án đọc bằng openpyxl.
"""

import json
from pathlib import Path

import openpyxl

from excel_core.authoring import compile_authoring, find_authoring_schema_file
from excel_core.readers import full_request, read_workbook
from excel_core.snapshot import merge_requests, snapshot_to_dict
from tutor_desktop.agent.guide import parse_guide
from tutor_desktop.agent.preview_session import PreviewSession

EXAMPLE = find_authoring_schema_file().parent / "examples" / "bai-07-hai-trang.json"


def workbooks(folder: Path) -> tuple[Path, Path]:
    """Cặp đề/đáp án (số liệu giả): Bai_1 gộp B2:F2; Bai_2 bỏ gộp A1:D1, ô Tổng cộng ở C5."""
    paths = []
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
        paths.append(path)
    return paths[0], paths[1]


def compiled() -> dict:
    result = compile_authoring(json.loads(EXAMPLE.read_text(encoding="utf-8")), "bai-07-thu")
    assert result.errors == ()
    return result.script


def session(tmp_path: Path) -> tuple[PreviewSession, Path, Path]:
    starter, solution = workbooks(tmp_path)
    references = {
        name: snapshot_to_dict(read_workbook(path, full_request(path)))
        for name, path in (("starter", starter), ("solution", solution))
    }
    return PreviewSession(compiled(), references), starter, solution


def read_like_desktop(preview: PreviewSession, path: Path):
    """Đọc bài làm như luồng giám sát: vùng đang dùng cộng phần bước hiện tại cần (read_request)."""
    return read_workbook(path, merge_requests([full_request(path), preview.read_request()]))


def test_each_step_guides_the_actions_authored_as_blocks():
    script = compiled()
    actions = [
        [(item.action, item.control or item.range or item.sheet) for item in parse_guide(step)]
        for step in script["steps"]
    ]
    assert actions == [
        [("select_cells", "B2:F2"), ("click", "MergeCenter")],
        [
            ("select_sheet", "Bai_2"),
            ("select_cells", "A1:D1"),
            ("click", "MergeCenterMenu_Dropdown"),
            ("click", "UnmergeCells"),
        ],
        [("select_cells", "C5")],
    ]


def test_untouched_starter_stays_on_the_first_step(tmp_path):
    preview, starter, _ = session(tmp_path)
    evaluation = preview.evaluate(read_like_desktop(preview, starter))
    assert (evaluation.advanced, preview.index) == (False, 0)


def test_correct_work_goes_through_every_step_and_the_name_box_question(tmp_path):
    preview, _, solution = session(tmp_path)
    for _ in range(5):
        if preview.finished or preview.question is not None:
            break
        # Như luồng giám sát thật: có sự kiện sửa bài (SheetChange) trong bước rồi mới chấm
        preview.note_change()
        preview.evaluate(read_like_desktop(preview, solution))
    assert preview.index == 2 and preview.question is not None
    preview.submit_answer("B5")  # sai: chưa qua bước
    assert not preview.evaluate(read_like_desktop(preview, solution)).advanced
    preview.submit_answer("  c5 ")  # đúng (không phân biệt hoa thường, bỏ khoảng trắng)
    assert preview.answer_correct
    preview.confirm()  # học viên bấm Tiếp tục sau khi trả lời đúng
    preview.evaluate(read_like_desktop(preview, solution))
    assert preview.finished


def test_preview_shows_the_hints_written_in_the_hints_editor(tmp_path):
    # GĐ3 bước 3.2: chữ giảng viên viết ở cả 4 cấp, cấp 3 tự chọn chỉ khoanh nút, cấp 4 tự soạn thao tác
    doc = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    hints = doc["groups"][0]["steps"][0]["hints"]
    hints["3"] = {
        "text": "Nhìn nút được khoanh trên thẻ Home.",
        "auto": False,
        "highlight": [{"ui": {"tab": "TabHome", "control": "MergeCenter"}}],
    }
    hints["4"] = {
        "text": "Làm theo hai thao tác.",
        "auto": False,
        "actions": ["Kéo chọn B2:F2.", "Bấm Merge & Center."],
        "alternative": "Format Cells › Alignment › Merge cells.",
    }
    result = compile_authoring(doc, "bai-07-thu")
    assert result.errors == ()
    starter, _ = workbooks(tmp_path)
    reference = snapshot_to_dict(read_workbook(starter, full_request(starter)))
    preview = PreviewSession(result.script, {"starter": reference, "solution": reference})

    shown = [preview.next_hint() for _ in range(4)]
    assert [hint["text"] for hint in shown] == [
        "Tiêu đề nên nằm trên một ô lớn giữa bảng.",
        "Dùng nút Merge & Center ở thẻ Home.",
        "Nhìn nút được khoanh trên thẻ Home.",
        "Làm theo hai thao tác.",
    ]
    assert shown[3]["actions"] == ["Kéo chọn B2:F2.", "Bấm Merge & Center."]
    assert shown[3]["alternative"] == "Format Cells › Alignment › Merge cells."
    marked = [(h.control, h.range, h.role) for h in preview.highlights() if h.role == "hint"]
    assert marked == [("MergeCenter", None, "hint")]


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def signal_session(tmp_path: Path, signals: dict, feedback: list | None = None):
    """Phiên chạy thử bài 07 với tín hiệu đặt ở bước 1 (gộp B2:F2), đồng hồ giả."""
    doc = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    step = doc["groups"][0]["steps"][0]
    step["signals"] = signals
    if feedback is not None:
        step["feedback"] = feedback
    result = compile_authoring(doc, "bai-07-thu")
    assert result.errors == ()
    starter, solution = workbooks(tmp_path)
    references = {
        name: snapshot_to_dict(read_workbook(path, full_request(path)))
        for name, path in (("starter", starter), ("solution", solution))
    }
    clock = FakeClock()
    return PreviewSession(result.script, references, clock=clock), clock, starter


def test_preview_raises_hints_on_idle_up_to_max_auto_level(tmp_path):
    # GĐ3 bước 3.4: dừng quá idle_seconds thì tự lên cấp, không vượt max_auto_level
    preview, clock, _ = signal_session(tmp_path, {"idle_seconds": 20, "max_auto_level": 2})
    clock.now = 19
    assert preview.tick() is None
    clock.now = 20
    assert preview.tick()["text"] == "Tiêu đề nên nằm trên một ô lớn giữa bảng."
    clock.now = 50  # thao tác tiếp: đồng hồ đếm lại
    preview.note_change()
    clock.now = 94
    assert preview.tick() is None
    clock.now = 95
    assert preview.tick()["level"] == 2
    clock.now = 10_000
    assert preview.tick() is None
    assert preview.hint_level == 2
    assert preview.next_hint()["level"] == 3  # cấp cao hơn vẫn xin được bằng nút trợ giúp


def test_preview_resets_the_idle_clock_on_a_new_step(tmp_path):
    preview, clock, _ = signal_session(tmp_path, {"idle_seconds": 20})
    clock.now = 100
    preview.go_to(1)  # bước 2 không ghi signals: dùng mặc định 60 giây
    clock.now = 159
    assert preview.tick() is None
    clock.now = 160
    assert preview.tick()["level"] == 1


def test_preview_reports_immediate_codes_at_once(tmp_path):
    # Mã trong immediate_codes: phản hồi ngay, có lời giảng viên thì dùng, không thì mô tả của danh mục mã lỗi
    preview, _, starter = signal_session(tmp_path, {"immediate_codes": ["not_merged"]})
    preview.note_change()
    feedback = preview.evaluate(read_like_desktop(preview, starter)).feedback
    assert feedback == {
        "code": "not_merged",
        "message": "Vùng chưa được gộp ô. Bấm Ctrl+Z để hoàn tác nếu vừa làm nhầm.",
        "immediate": True,
    }
    written = [{"code": "not_merged", "message": "Tiêu đề phải là một ô gộp."}]
    preview, _, starter = signal_session(tmp_path, {"immediate_codes": ["not_merged"]}, written)
    preview.note_change()
    feedback = preview.evaluate(read_like_desktop(preview, starter)).feedback
    assert feedback == {**written[0], "immediate": True}
