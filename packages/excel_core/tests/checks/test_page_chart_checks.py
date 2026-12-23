"""page_setup, header_footer, chart, printed_to_pdf, observation_only."""

import pytest

from excel_core.checks import CheckStatus
from excel_core.snapshot import ChartInfo, ChartSeriesInfo, FrozenPanes, PageSetupInfo


def page(**changes) -> PageSetupInfo:
    values = {
        "orientation": "portrait",
        "paper_size": "A4",
        "margins_cm": (1.91, 1.91, 1.78, 1.78),
        "fit_to_pages": (None, None),
        "center_horizontally": False,
        "print_area": None,
        "header_footer": {},
    }
    return PageSetupInfo(**{**values, **changes})


# ---------------------------------------------------------------- page_setup
@pytest.mark.parametrize(
    ("setup", "code"),
    [
        (page(orientation="landscape", fit_to_pages=(1, None)), None),
        (page(fit_to_pages=(1, None)), "wrong_orientation"),
        (page(orientation="landscape", paper_size="letter"), "wrong_paper_size"),
        (page(orientation="landscape"), "wrong_fit"),
    ],
)
def test_page_setup(kit, setup: PageSetupInfo, code: str | None):
    check = {"type": "page_setup", "orientation": "landscape", "paper_size": "A4", "fit_to_pages_wide": 1}
    assert kit.run(check, kit.book(kit.sheet(page_setup=setup))).code == code


def test_page_setup_margins_and_print_area(kit):
    check = {"type": "page_setup", "margins_cm": {"left": 1.8, "right": 1.8}, "print_area": "B2:I22"}
    assert kit.run(check, kit.book(kit.sheet(page_setup=page(print_area="B2:I22")))).passed
    assert kit.run(check, kit.book(kit.sheet(page_setup=page()))).code == "wrong_print_area"
    wide = page(margins_cm=(1.91, 1.91, 2.5, 2.5), print_area="B2:I22")
    assert kit.run(check, kit.book(kit.sheet(page_setup=wide))).code == "wrong_margins"


@pytest.mark.parametrize(
    ("setup", "check", "code"),
    [
        (page(print_area="B:I"), {"print_area": "B:I"}, None),
        (page(print_area="B:J"), {"print_area": "B:I"}, "wrong_print_area"),
        (page(print_area="B7:I20"), {"print_area": "B:I"}, "wrong_print_area"),
        (page(), {"print_area_cleared": True}, None),
        (page(print_area="B7:I20"), {"print_area_cleared": True}, "print_area_not_cleared"),
        (page(title_rows="11:11"), {"title_rows": "11"}, None),
        (page(title_rows="10:11"), {"title_rows": "11:11"}, "wrong_print_titles"),
        (page(), {"title_rows": "11"}, "missing_print_titles"),
        (page(title_cols="A:B"), {"title_cols": "A:B"}, None),
        (page(title_cols="A:A"), {"title_cols": "B"}, "wrong_print_titles"),
    ],
)
def test_page_setup_print_titles_and_whole_columns(kit, setup: PageSetupInfo, check: dict, code: str | None):
    assert kit.run({"type": "page_setup", **check}, kit.book(kit.sheet(page_setup=setup))).code == code


# ---------------------------------------------------------------- header_footer
@pytest.mark.parametrize(
    ("parts", "code"),
    [
        ({"footer_center": "Trang &P / &N"}, None),
        ({"footer_right": "&P"}, "wrong_position"),
        ({}, "missing_page_number"),
    ],
)
def test_header_footer_page_number(kit, parts: dict[str, str], code: str | None):
    check = {"type": "header_footer", "position": "footer_center", "contains": "&P"}
    assert kit.run(check, kit.book(kit.sheet(page_setup=page(header_footer=parts)))).code == code


def test_header_footer_text(kit):
    check = {"type": "header_footer", "position": "header_left", "contains": "Bảng kê"}
    assert kit.run(check, kit.book(kit.sheet(page_setup=page()))).code == "missing_header_footer"


@pytest.mark.parametrize(
    ("parts", "code"),
    [
        ({}, None),
        ({"footer_right": " "}, None),
        ({"footer_center": "&P"}, None),
        ({"footer_right": "&P", "footer_center": "&P"}, "header_footer_not_empty"),
    ],
)
def test_header_footer_empty(kit, parts: dict[str, str], code: str | None):
    check = {"type": "header_footer_empty", "position": "footer_right"}
    assert kit.run(check, kit.book(kit.sheet(page_setup=page(header_footer=parts)))).code == code


# ---------------------------------------------------------------- chart
def chart(kind: str = "column", title: str | None = "Số lượng bán", values: str = "S!F10:F14") -> ChartInfo:
    return ChartInfo(kind, title, (ChartSeriesInfo("S!F9", "S!D10:D14", values),))


@pytest.mark.parametrize(
    ("data_range", "passes"),
    [("F10:F14", True), ("F9:F14", True), ("D9:F14", True), ("D10:F14", True), ("F10:F13", False)],
)
def test_chart_data_range_variants(kit, data_range: str, passes: bool):
    check = {"type": "chart", "data_range": data_range}
    assert kit.run(check, kit.book(kit.sheet(charts=(chart(),)))).passed is passes


def test_chart_type_and_title(kit):
    check = {
        "type": "chart",
        "chart_types": ["column", "bar"],
        "has_title": True,
        "title_contains": "số lượng",
    }
    assert kit.run(check, kit.book(kit.sheet(charts=(chart(),)))).passed
    assert kit.run(check, kit.book(kit.sheet(charts=(chart("pie"),)))).code == "wrong_chart_type"
    assert kit.run(check, kit.book(kit.sheet(charts=(chart(title=None),)))).code == "missing_title"
    assert kit.run(check, kit.book(kit.sheet())).code == "missing_chart"


def test_chart_best_of_several(kit):
    check = {"type": "chart", "chart_types": ["line"]}
    assert kit.run(check, kit.book(kit.sheet(charts=(chart("pie"), chart("line"))))).passed


# ---------------------------------------------------------------- printed_to_pdf, observation_only
def test_printed_to_pdf_needs_live_event(kit):
    check = {"type": "printed_to_pdf"}
    assert kit.run(check, kit.book()).status == CheckStatus.NOT_EVALUABLE
    assert kit.run(check, kit.book(), printed_to_pdf=True).passed
    assert kit.run(check, kit.book(), printed_to_pdf=False).code == "not_printed"


def test_observation_only_needs_learner_confirmation(kit):
    check = {"type": "observation_only", "confirm_text": "Bạn đã xem kết quả lọc chưa?"}
    assert kit.run(check, kit.book()).status == CheckStatus.NOT_EVALUABLE
    assert kit.run(check, kit.book(), learner_confirmed=True).passed
    assert kit.run(check, kit.book(), learner_confirmed=False).code == "not_confirmed"


def test_learner_answer_is_checked_only_in_a_live_session(kit):
    check = {"type": "learner_answer", "answer": "B7"}
    assert kit.run(check, kit.book()).status == CheckStatus.NOT_EVALUABLE
    assert kit.run(check, kit.book(), learner_answer="  ").code == "answer_required"
    assert kit.run(check, kit.book(), learner_answer="1988").code == "wrong_answer"
    assert kit.run(check, kit.book(), learner_answer=" b7 ").passed


def test_printed_pages_and_copies(kit):
    from excel_core.checks import PrintJob

    check = {"type": "printed_to_pdf", "from_page": 1, "to_page": 2, "copies": 3}

    def run(job):
        return kit.run(check, kit.book(), printed_to_pdf=True, print_job=job)

    assert run(PrintJob(copies=3, from_page=1, to_page=2)).passed
    assert run(PrintJob(copies=3)).code == "wrong_print_pages"  # để trống: in hết
    assert run(PrintJob(copies=3, from_page=1, to_page=1)).code == "wrong_print_pages"
    assert run(PrintJob(copies=1, from_page=1, to_page=2)).code == "wrong_copies"
    assert run(None).passed  # không đọc được trang in: chỉ xét đã in


def test_dialog_opened(kit):
    check = {"type": "dialog_opened", "dialog": "InsertFunction"}
    assert kit.run(check, kit.book()).status == CheckStatus.NOT_EVALUABLE
    assert kit.run(check, kit.book(), opened_dialogs=frozenset({"InsertFunction"})).passed
    assert kit.run(check, kit.book(), opened_dialogs=frozenset({"Sort"})).code == "dialog_not_opened"


# ---------------------------------------------------------------- freeze_panes
def test_freeze_panes(kit):
    check = {"type": "freeze_panes", "frozen_rows": 5, "frozen_cols": 2}

    def code(frozen: FrozenPanes | None) -> str | None:
        return kit.run(check, kit.book(kit.sheet(frozen=frozen))).code

    assert kit.run(check, kit.book(kit.sheet(frozen=FrozenPanes(5, 2)))).passed
    assert code(None) == "not_frozen"
    assert code(FrozenPanes(4, 2)) == "wrong_frozen_rows"
    assert code(FrozenPanes(5, 0)) == "wrong_frozen_cols"


def test_unfrozen_is_asked_with_zeros(kit):
    check = {"type": "freeze_panes", "frozen_rows": 0, "frozen_cols": 0}
    assert kit.run(check, kit.book(kit.sheet())).passed
    assert kit.run(check, kit.book(kit.sheet(frozen=FrozenPanes(1, 0)))).code == "wrong_frozen_rows"
