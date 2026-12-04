"""Hàm dựng chữ của cửa sổ chạy thử: thuần Python, không cần Qt."""

from types import SimpleNamespace
from typing import Any

from excel_core.checks import CheckStatus
from tutor_desktop.monitor.watcher import MarkRect
from tutor_desktop.ui import preview_text as pt


def test_revision_text_before_and_after_opening_file() -> None:
    bundle = {"status": "published", "revision": 3}
    assert pt.revision_text(bundle) == "Bản 3 (đang phát hành) · đang mở file trong Excel…"
    assert pt.revision_text(bundle, "a<b>.xlsx") == "Bản 3 (đang phát hành) · file <b>a&lt;b&gt;.xlsx</b>"


def test_format_failure_names_expected_category_and_cells() -> None:
    state: Any = SimpleNamespace(
        result=SimpleNamespace(code="wrong_category", cells=["B2", "B3"], status=CheckStatus.FAILED),
        check={"range": "B2:B9", "categories": ["accounting"]},
    )
    assert pt.format_failure(state) == "Chọn đúng loại định dạng (Kế toán) ở B2, B3."


def test_format_failure_names_every_category_and_marks_more_cells() -> None:
    """Bài 08: ngày ghi bằng tên tiếng Việt; vùng 5 ô liệt kê 4 ô kèm số ô còn lại."""
    state: Any = SimpleNamespace(
        result=SimpleNamespace(
            code="wrong_category", cells=["G11", "G12", "G13", "G14", "G15"], status=CheckStatus.FAILED
        ),
        check={"range": "G11:G15", "categories": ["date"]},
    )
    assert (
        pt.format_failure(state) == "Chọn đúng loại định dạng (Ngày (Date)) ở G11, G12, G13, G14 và 1 ô khác."
    )
    assert set(pt.FORMAT_NAMES) >= {"general", "number", "date", "time", "text", "percent", "currency"}


def test_value_failure_names_wrong_cells_without_the_answer() -> None:
    state: Any = SimpleNamespace(
        result=SimpleNamespace(code="wrong_value", cells=["F7", "F8"], status=CheckStatus.FAILED),
        check={"type": "value_equals", "range": "F7:F10"},
    )
    assert pt.value_failure(state) == "Giá trị chưa đúng ở F7, F8."


def test_format_failure_falls_back_to_check_range_without_cells() -> None:
    state: Any = SimpleNamespace(
        result=SimpleNamespace(code="khong_biet", cells=[], status=CheckStatus.FAILED),
        check={"range": "C1:C5"},
    )
    assert pt.format_failure(state) == "Kiểm tra lại định dạng ở C1:C5."


def test_mascot_order_puts_flag_before_target_and_source_last() -> None:
    def mark(role: str, label: str = "") -> MarkRect:
        return MarkRect((0, 0, 1, 1), label, role)  # type: ignore[arg-type]

    roles = ["source", "target", "flag"]
    ordered = sorted(roles, key=lambda role: pt.mascot_order(mark(role)))
    assert ordered == ["flag", "target", "source"]


def test_violation_and_feedback_are_none_without_evaluation() -> None:
    assert pt.violation_html(None) is None
    assert pt.feedback_html(None) is None
    assert pt.checks_html(None) == ""


def test_hint_button_text_names_next_level_until_the_last() -> None:
    assert pt.hint_button_text(0) == "Xin gợi ý (cấp 1)"
    assert pt.hint_button_text(4) == "Đang hướng dẫn cấp 4"


def test_status_lists_wrong_value_cells_but_not_empty_cells() -> None:
    """Bài 08: gõ SĐT khi ô chưa định dạng Text thì mất số 0 đầu, gia sư nêu ô sai; ô chưa gõ không bị kể."""
    session: Any = SimpleNamespace(finished=False, question=None, gate=None, changes_in_step=1)
    wrong: Any = SimpleNamespace(
        result=SimpleNamespace(code="wrong_value", cells=["F7", "F8"], status=CheckStatus.FAILED),
        check={"type": "value_equals", "range": "F7:F10"},
        status=CheckStatus.FAILED,
    )
    empty: Any = SimpleNamespace(
        result=SimpleNamespace(code="empty", cells=["H7"], status=CheckStatus.FAILED),
        check={"type": "value_equals", "range": "H7:H10"},
        status=CheckStatus.FAILED,
    )
    evaluation: Any = SimpleNamespace(advanced=False, status=CheckStatus.FAILED, checks=[wrong, empty])
    html = pt.status_html(session, evaluation, "", confirm_shown=False)
    assert html == "Chưa đạt: gia sư chờ bạn làm tiếp.<br>Giá trị chưa đúng ở F7, F8."
    # Vừa sang bước, chưa sửa ô nào: ô đề có sẵn chữ mẫu không bị báo sai
    session.changes_in_step = 0
    assert (
        pt.status_html(session, evaluation, "", confirm_shown=False) == "Chưa đạt: gia sư chờ bạn làm tiếp."
    )


def test_violation_without_description_names_error_and_cells_in_vietnamese() -> None:
    """Điều kiện toàn bài soạn trên Web không bắt buộc mô tả: không được hiện tên loại "data_unchanged"."""

    def violation(check: dict[str, Any], code: str, cells: list[str]) -> Any:
        return SimpleNamespace(
            check=check, result=SimpleNamespace(code=code, cells=cells, status=CheckStatus.FAILED)
        )

    plain = violation({"type": "data_unchanged", "range": "A4:B7"}, "source_modified", ["B5"])
    evaluation: Any = SimpleNamespace(global_violations=(plain,), deviation=())
    assert pt.violation_html(evaluation) == (
        "⚠ Gia sư nhắc ngay: Dữ liệu gốc của đề bị sửa ở B5. Bấm Ctrl+Z để hoàn tác."
    )
    described = violation(
        {"type": "data_unchanged", "range": "A4:B7", "description": "Giữ bảng số liệu."},
        "source_modified",
        [],
    )
    evaluation = SimpleNamespace(global_violations=(described,), deviation=())
    assert pt.violation_html(evaluation) == "⚠ Gia sư nhắc ngay: Giữ bảng số liệu. Bấm Ctrl+Z để hoàn tác."
