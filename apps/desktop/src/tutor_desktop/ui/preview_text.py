"""Dựng chữ (HTML) cho cửa sổ chạy thử từ trạng thái phiên: hàm thuần, không dùng Qt nên test được trực tiếp.

`PreviewWindow` chỉ gọi các hàm này rồi đặt kết quả lên nhãn; mọi câu chữ hiển thị cho giảng viên nằm ở đây.
"""

from collections.abc import Mapping, Sequence
from html import escape
from typing import Any

from excel_core.checks import CheckStatus, code_descriptions
from tutor_desktop.agent.preview_session import (
    LOCATION_LEVEL,
    MAX_HINT_LEVEL,
    CheckState,
    Evaluation,
    PreviewSession,
)
from tutor_desktop.monitor.watcher import MarkRect

LEVEL_NAMES = ("Định hướng", "Gợi ý công cụ", "Chỉ vị trí", "Hướng dẫn chi tiết")
STATUS_NAMES = {
    "draft": "nháp",
    "pending_review": "chờ duyệt",
    "approved": "đã duyệt",
    "published": "đang phát hành",
}
MARKS = {CheckStatus.PASSED: "✓", CheckStatus.FAILED: "✗", CheckStatus.NOT_EVALUABLE: "?"}
FORMAT_REQUIREMENTS = {
    "wrong_category": "Chọn đúng loại định dạng",
    "missing_separator": "Bật dấu phân cách hàng nghìn",
    "unexpected_separator": "Bỏ dấu phân cách hàng nghìn",
    "wrong_decimals": "Chỉnh số chữ số thập phân",
    "wrong_date_pattern": "Chỉnh mẫu ngày",
    "wrong_unit": "Thêm hoặc sửa ký hiệu tiền, chữ đơn vị cho giống mẫu",
    "wrong_format_color": "Chỉnh màu chữ trong mã định dạng cho giống mẫu",
}
FORMAT_NAMES = {
    "general": "Chung (General)",
    "number": "Số (Number)",
    "currency": "Tiền tệ (Currency)",
    "accounting": "Kế toán",
    "percent": "Phần trăm (Percentage)",
    "date": "Ngày (Date)",
    "time": "Giờ (Time)",
    "text": "Văn bản (Text)",
    "scientific": "Khoa học (Scientific)",
    "fraction": "Phân số (Fraction)",
}
SHOWN_CELLS = 4  # liệt kê tối đa từng này ô chưa đạt, còn lại ghi "và N ô khác"
# Lỗi giá trị nêu ô sai (không nêu đáp án). Ô còn trống không liệt kê: đó là việc chưa làm, không phải lỗi
VALUE_FAILURES = {
    "wrong_value": "Giá trị chưa đúng",
    "stored_as_text": "Số hoặc ngày đang lưu dạng chữ (nằm bên trái ô)",
    "wrong_type": "Kiểu dữ liệu chưa đúng",
}
VALUE_CHECKS = frozenset({"value_equals", "value_type"})


def mascot_order(mark: MarkRect) -> int:
    """Gia sư đứng cạnh vị trí Thẻ yêu cầu trước, rồi vùng cần làm; thông báo khác và vùng nguồn sau cùng."""
    if mark.role == "flag":
        return 0
    if mark.role == "notice":
        return 0 if not mark.label else 2
    return 3 if mark.role == "source" else 1


def format_failure(state: CheckState) -> str:
    """Câu yêu cầu chỉnh định dạng số cho một điều kiện `number_format` chưa đạt."""
    requirement = FORMAT_REQUIREMENTS.get(state.result.code or "", "Kiểm tra lại định dạng")
    if state.result.code == "wrong_category":
        expected = ", ".join(FORMAT_NAMES.get(kind, kind) for kind in state.check.get("categories", ()))
        # Mã tùy chỉnh có đơn vị ("#,##0 VNĐ"): nêu tên loại sẽ khiến học viên chọn nhầm Currency
        custom = state.check.get("match_solution") and "accounting" not in state.check.get("categories", ())
        if expected and not custom:
            requirement = f"{requirement} ({expected})"
    return f"{requirement} ở {_cells(state)}."


def value_failure(state: CheckState) -> str:
    """Câu báo ô có giá trị sai cho một điều kiện giá trị chưa đạt."""
    return f"{VALUE_FAILURES[state.result.code or '']} ở {_cells(state)}."


def _violation_text(state: CheckState) -> str:
    """Điều kiện toàn bài không có mô tả: nói mã lỗi bằng tiếng Việt và ô bị đổi, không lộ tên loại."""
    text = code_descriptions().get(state.result.code or "", "Dữ liệu cần giữ nguyên đã bị thay đổi")
    return f"{text} ở {_cells(state)}" if state.result.cells else text


def _cells(state: CheckState) -> str:
    shown = list(state.result.cells[:SHOWN_CELLS])
    rest = len(state.result.cells) - len(shown)
    more = f" và {rest} ô khác" if rest > 0 else ""
    return ", ".join(shown) + more if shown else state.check["range"]


def revision_text(bundle: Mapping[str, Any], file_name: str | None = None) -> str:
    """Dòng phụ dưới tiêu đề: bản kịch bản, trạng thái, và tên file khi đã mở."""
    status = STATUS_NAMES.get(str(bundle["status"]), str(bundle["status"]))
    head = f"Bản {bundle['revision']} ({status})"
    if file_name is None:
        return f"{head} · đang mở file trong Excel…"
    return f"{head} · file <b>{escape(file_name)}</b>"


def subheader_text(bundle: Mapping[str, Any], file_name: str | None = None, *, learner: bool = False) -> str:
    """Dòng phụ dưới tiêu đề. Học viên thấy mã bài thay vì bản kịch bản và trạng thái duyệt."""
    if not learner:
        return revision_text(bundle, file_name)
    head = f"Mã bài {escape(str(bundle.get('exercise_code', '')))}"
    if file_name is None:
        return f"{head} · đang mở file trong Excel…"
    return f"{head} · file <b>{escape(file_name)}</b>"


def task_html(session: PreviewSession) -> tuple[str, str, str]:
    """(tiêu đề bước, nội dung yêu cầu, câu xác nhận) của bước hiện tại, hoặc lời chúc khi đã xong bài."""
    step = session.current_step
    if step is None:
        completion = session.script.get("completion", {})
        criteria = "".join(f"<li>{escape(c['text'])}</li>" for c in completion.get("criteria", []))
        task = escape(completion.get("message", "Bạn đã làm xong mọi bước.")) + (
            f"<ul>{criteria}</ul>" if criteria else ""
        )
        return "🎉 Hoàn thành bài", task, ""
    title = f"Bước {session.index + 1}/{len(session.steps)}: {escape(step['title'])}"
    sheets = dict.fromkeys(cell.get("sheet") or session.sheet for cell in step["targets"]["cells"])
    sheets = sheets or {session.current_sheet: None}
    notices = "".join(f"<br>📌 {escape(text)}" for text in session.notices)
    task = f"<b>Trang tính {escape(', '.join(sheets))}</b><br>{escape(step['task'])}{notices}"
    check = session.confirmation
    return title, task, check["confirm_text"] if check else ""


def status_html(
    session: PreviewSession, evaluation: Evaluation | None, message: str, *, confirm_shown: bool
) -> str:
    """Khối trạng thái: kết quả chấm gần nhất, việc cần làm tiếp và các lỗi cụ thể của điều kiện."""
    lines = [message] if message else []
    if session.finished:
        lines.append("Đã xong cả bài.")
    elif session.question is not None:
        lines.append("Đã trả lời đúng." if session.answer_correct else "Chờ bạn gửi câu trả lời.")
    elif confirm_shown:
        if session.ready_to_confirm and session.entry_guide_index is not None:
            lines.append("Định dạng đúng. Nhập dữ liệu vào vùng được khoanh rồi bấm Đã xong.")
        elif session.ready_to_confirm:
            lines.append("Đã đạt yêu cầu. Bấm Đã xong để sang bước tiếp theo.")
        else:
            lines.append("Hoàn thành điều kiện của bước để bật nút Đã xong.")
    elif session.gate is not None:
        lines.append(f"🚩 Điểm kiểm tra: {session.gate.message}")
    elif evaluation is None or evaluation.advanced:
        lines.append("Đang chờ chấm…")
    elif evaluation.status == CheckStatus.FAILED:
        lines.append("Chưa đạt: gia sư chờ bạn làm tiếp.")
    elif evaluation.status == CheckStatus.NOT_EVALUABLE:
        lines.append("Có điều kiện không chấm được trên Excel đang mở (xem chi tiết).")
    if evaluation and not evaluation.advanced:
        failed = [state for state in evaluation.checks if state.status == CheckStatus.FAILED]
        lines.extend(
            f"Chọn đúng toàn bộ vùng {state.check.get('sheet') or session.sheet}!"
            f"{state.check['range']} để hoàn thành bước."
            for state in failed
            if state.check["type"] == "range_selected"
        )
        lines.extend(format_failure(state) for state in failed if state.check["type"] == "number_format")
        # Chỉ khi học viên đã sửa ô trong bước: ô đề có sẵn chữ mẫu (khác đáp án) chưa phải lỗi của học viên
        if session.changes_in_step > 0:
            lines.extend(
                value_failure(state)
                for state in failed
                if state.check["type"] in VALUE_CHECKS and state.result.code in VALUE_FAILURES
            )
    return "<br>".join(escape(line) for line in lines)


def violation_html(evaluation: Evaluation | None) -> str | None:
    """Cảnh báo thao tác lệch hướng dẫn hoặc vi phạm toàn cục; None khi không có gì để nhắc."""
    violations = evaluation.global_violations if evaluation else ()
    off = evaluation.deviation if evaluation else ()
    if off:
        return (
            f"⚠ Thao tác vừa rồi làm khác hướng dẫn: {escape('; '.join(off))}. "
            "Bấm Ctrl+Z (Undo) để hoàn tác rồi làm lại theo từng thao tác bên dưới."
        )
    if violations:
        text = "; ".join(v.check.get("description") or _violation_text(v) for v in violations).rstrip(".")
        return f"⚠ Gia sư nhắc ngay: {escape(text)}. Bấm Ctrl+Z để hoàn tác."
    return None


def feedback_html(evaluation: Evaluation | None) -> str | None:
    """Lời nhắn của gia sư khi bài làm khớp một phản hồi trong kịch bản."""
    feedback = evaluation.feedback if evaluation and not evaluation.advanced else None
    return f"💬 Gia sư: “{escape(feedback['message'])}”" if feedback else None


def shows_single_action(session: PreviewSession) -> bool:
    """Cấp gợi ý hiện đang chỉ cho xem từng thao tác một (cấp 4, hoặc cấp 3 khi đã có hướng dẫn)."""
    level = session.hint_level
    return level == MAX_HINT_LEVEL or level == LOCATION_LEVEL and bool(session.guide())


def hints_html(session: PreviewSession) -> str:
    """Các gợi ý đã mở theo từng cấp; ẩn khi đang xem từng thao tác một."""
    if shows_single_action(session):
        return ""
    parts = []
    for number in range(1, session.hint_level + 1):
        hint = session.hint(number)
        if hint is not None:
            parts.append(f"<b>Cấp {number} — {LEVEL_NAMES[number - 1]}:</b> {escape(hint['text'])}")
    return "<br><br>".join(parts)


def hint_button_text(level: int) -> str:
    return "Đang hướng dẫn cấp 4" if level == MAX_HINT_LEVEL else f"Xin gợi ý (cấp {level + 1})"


def checks_html(evaluation: Evaluation | None) -> str:
    """Chi tiết từng điều kiện kiểm của bước (dành cho giảng viên soát kịch bản)."""
    if evaluation is None:
        return ""
    rows = []
    for state in evaluation.checks:
        result = state.result
        cells = ", ".join(result.cells[:6])
        extra = f" — {escape(result.code or '')}{(' ở ' + cells) if cells else ''}" if result.code else ""
        rows.append(f"{MARKS[result.status]} {escape(state.check['type'])}{extra}")
    return "<br>".join(rows)


def guide_html(
    session: PreviewSession,
    lines: Sequence[str],
    guide_index: int,
    *,
    manual: bool,
    parts: Sequence[str] = (),
    part_index: int = -1,
) -> tuple[str, int]:
    """Nội dung khối hướng dẫn thao tác và chỉ số thao tác đang hiện (dùng để bật/tắt nút Trước/Tiếp).
    `parts`: các bước nhỏ của thao tác đang dẫn (gõ công thức từng bước, T7.7), `part_index` bước nhỏ đang
    làm; hiện thụt vào dưới thao tác đó."""
    if shows_single_action(session):
        index = min(guide_index, len(lines) - 1)
        text = (
            f"<b>Gợi ý cấp {session.hint_level} · Thao tác {index + 1}/{len(lines)}</b><br>"
            f"{escape(lines[index])}"
        )
        hint = session.hint(MAX_HINT_LEVEL)
        if manual and index == len(lines) - 1 and hint and hint.get("alternative"):
            text += f"<br><i>Cách khác: {escape(hint['alternative'])}</i>"
        return text, index
    rows = []
    for number, line in enumerate(lines):
        if number < guide_index:
            rows.append(f"<span style='color:#1d6f42'>✓ {escape(line)}</span>")
        elif number == guide_index:
            rows.append(f"<b style='color:#e8590c'>▶ {escape(line)}</b>")
            rows += _part_rows(parts, part_index)
        else:
            rows.append(f"<span style='color:#5d6a63'>• {escape(line)}</span>")
    return "<b>Làm theo từng thao tác trên Excel:</b><br>" + "<br>".join(rows), guide_index


def _part_rows(parts: Sequence[str], current: int) -> list[str]:
    rows = []
    for number, text in enumerate(parts):
        label = f"{number + 1}. {escape(text)}"
        if number < current:
            rows.append(f"&nbsp;&nbsp;&nbsp;&nbsp;<span style='color:#1d6f42'>✓ {label}</span>")
        elif number == current:
            rows.append(f"&nbsp;&nbsp;&nbsp;&nbsp;<b style='color:#e8590c'>▶ {label}</b>")
        else:
            rows.append(f"&nbsp;&nbsp;&nbsp;&nbsp;<span style='color:#5d6a63'>• {label}</span>")
    return rows


def mascot_instruction(
    session: PreviewSession,
    evaluation: Evaluation | None,
    lines: Sequence[str],
    guide_index: int,
    notice: str,
) -> tuple[str, int | None]:
    """Câu mascot nói ở bước hiện tại và chỉ số thao tác đang hướng dẫn (None nếu không có)."""
    step = session.current_step
    assert step is not None
    item = guide_index if 0 <= guide_index < len(lines) else None
    hint = session.hint(session.hint_level)
    instruction = hint["text"] if hint else step["task"]
    at_entry = item is not None and item == session.entry_guide_index
    if at_entry:
        instruction = lines[item]
        if session.ready_to_confirm:
            instruction += " Sau khi nhập, bấm Đã xong."
    elif session.ready_to_confirm:
        instruction = "Đã đạt yêu cầu. Bấm Đã xong trong cửa sổ gia sư."
    elif item is not None:
        instruction = lines[item]
    gate = session.gate
    if evaluation is not None and not evaluation.advanced and evaluation.rewound_to is None:
        if evaluation.deviation or evaluation.global_violations:
            instruction = "Bấm Ctrl+Z để hoàn tác rồi thực hiện lại theo hướng dẫn."
        elif gate is not None:
            instruction = gate.message
        elif evaluation.feedback and not at_entry and (item is None or not shows_single_action(session)):
            instruction = evaluation.feedback["message"]
    return notice or instruction, item
