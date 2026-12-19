"""Bước soạn bằng cách làm mẫu (T6.13): đạt khi làm đủ chuỗi thao tác đã ghi, đúng thứ tự, không gãy."""

from datetime import datetime

from excel_core.authoring import compile_authoring
from excel_core.authoring.record import Action, ActionKind
from excel_core.authoring.schema import FORMAT
from excel_core.snapshot import WorkbookSnapshot
from tutor_desktop.agent.action_chain import ActionChain
from tutor_desktop.agent.guide import GuideItem
from tutor_desktop.agent.preview_session import PreviewSession

SHEET = "bài 1"


def select(address: str) -> GuideItem:
    return GuideItem("select_cells", f"Chọn vùng {address}.", range=address)


def click(control: str) -> GuideItem:
    return GuideItem("click", f"Bấm {control}.", control=control, tab="TabHome")


def ribbon(control: str) -> Action:
    return Action(ActionKind.RIBBON, control=control, tab="TabHome")


ITEMS = (
    select("D7:G11"),
    click("BordersGallery_Dropdown"),
    click("BordersAll"),
    select("D7:G7"),
    click("CellFillColorPicker_Dropdown"),
    click("CellFillColorPicker"),
)


def test_selecting_then_clicking_the_recorded_tools_in_order_completes_the_chain():
    chain = ActionChain(ITEMS, SHEET)
    assert chain.note_selection(SHEET, "D7:G11") and chain.progress == 1
    assert chain.note_click(ribbon("BordersGallery_Dropdown")) and chain.progress == 2
    assert not chain.note_click(ribbon("BordersGallery_Dropdown"))  # mở lại menu: không gãy
    assert chain.note_click(ribbon("BordersAll")) and chain.progress == 3
    chain.note_selection(SHEET, "D7:G7")
    chain.note_click(ribbon("CellFillColorPicker_Dropdown"))
    chain.note_click(ribbon("CellFillColorPicker"))
    assert chain.complete


def test_wrong_range_or_sheet_does_not_start_the_chain():
    chain = ActionChain(ITEMS, SHEET)
    assert not chain.note_selection(SHEET, "D7:G10")
    assert not chain.note_selection("Sheet1", "D7:G11")
    assert chain.progress == 0


def test_another_tool_in_the_middle_breaks_the_chain_back_to_the_segment_start():
    chain = ActionChain(ITEMS, SHEET)
    chain.note_selection(SHEET, "D7:G11")
    chain.note_click(ribbon("BordersGallery_Dropdown"))
    assert chain.note_click(ribbon("Bold"))
    # Vùng vẫn đang chọn đúng: chỉ cần bấm lại từ công cụ đầu của đoạn
    assert chain.progress == 1
    chain.note_click(ribbon("BordersGallery_Dropdown"))
    chain.note_click(ribbon("BordersAll"))
    assert chain.progress == 3


def test_selecting_elsewhere_while_waiting_for_a_tool_means_selecting_again():
    chain = ActionChain(ITEMS, SHEET)
    chain.note_selection(SHEET, "D7:G11")
    chain.note_click(ribbon("BordersGallery_Dropdown"))
    assert chain.note_selection(SHEET, "A1") and chain.progress == 0
    chain.note_selection(SHEET, "D7:G11")
    assert chain.progress == 1


def test_range_already_selected_before_the_step_counts_when_the_tool_is_clicked():
    chain = ActionChain(ITEMS, SHEET)
    chain._selection = (SHEET, "D7:G11")  # vùng đã chọn từ trước khi tới bước (không có sự kiện đổi)
    assert chain.note_click(ribbon("BordersGallery_Dropdown"))
    assert chain.progress == 2


def test_clicks_inside_a_dialog_that_are_not_awaited_do_not_break_the_chain():
    items = (
        select("A1"),
        GuideItem("dialog", "Mở tab Alignment.", dialog="FormatCells", dialog_tab="alignment"),
    )
    chain = ActionChain(items, SHEET)
    chain.note_selection(SHEET, "A1")
    assert not chain.note_click(Action(ActionKind.DIALOG, dialog="FormatCells", control="ok"))
    assert chain.note_click(Action(ActionKind.DIALOG, dialog="FormatCells", tab="alignment"))
    assert chain.complete


def _script() -> dict:
    """Bước như bản ghi làm mẫu: kẻ viền D7:G11, Red Flag "đã làm đủ chuỗi", tô nền D7:G7, Kiểm chứng cuối."""
    blocks = [
        {"id": "b000001", "kind": "task", "text": "Kẻ viền rồi tô nền tiêu đề."},
        {"id": "b000002", "kind": "range", "sheet": SHEET, "range": "D7:G11"},
        {"id": "b000003", "kind": "ribbon", "control": "BordersGallery_Dropdown", "tab": "TabHome"},
        {"id": "b000004", "kind": "ribbon", "control": "BordersAll", "tab": "TabHome"},
        {
            "id": "b000005",
            "kind": "checkpoint",
            "criteria": [{"type": "actions_done"}],
            "pass_message": "Xong.",
        },
        {"id": "b000006", "kind": "range", "sheet": SHEET, "range": "D7:G7"},
        {"id": "b000007", "kind": "ribbon", "control": "CellFillColorPicker", "tab": "TabHome"},
        {"id": "b000008", "kind": "verify", "criteria": [{"type": "actions_done"}]},
    ]
    doc = {
        "format": FORMAT,
        "exercise": {"title": "Ghi", "sheet": SHEET},
        "groups": [
            {"id": "g1", "sheet": SHEET, "steps": [{"id": "ghi_1", "title": "Bảng", "blocks": blocks}]}
        ],
    }
    result = compile_authoring(doc, "ghi-thu")
    assert not [issue for issue in result.issues if issue.level == "error"]
    return result.script


def test_session_passes_the_step_once_the_chain_is_done_without_comparing_the_file():
    session = PreviewSession(_script(), {})
    current = WorkbookSnapshot("com", datetime(2026, 12, 5), None, (SHEET,), SHEET, {})
    assert session.chain is not None and session.guide_active_index == 0
    assert not session.evaluate(current).advanced
    session.note_chain_selection(SHEET, "D7:G11")
    session.note_click(ribbon("BordersGallery_Dropdown"))
    assert session.guide_active_index == 2  # đang chờ bấm "Tất cả đường viền"
    session.note_click(ribbon("BordersAll"))
    evaluation = session.evaluate(current)
    assert not evaluation.advanced and session.guide_start == 3  # Red Flag giữa luồng đạt: dẫn đoạn sau
    session.note_chain_selection(SHEET, "D7:G7")
    session.note_click(ribbon("CellFillColorPicker"))
    evaluation = session.evaluate(current)
    assert evaluation.advanced and evaluation.finished


def test_a_passed_red_flag_of_a_typing_segment_moves_the_chain_on():
    # Đoạn gõ: học viên bấm D7 rồi gõ (không bôi cả D7:F7); cờ kiểm giá trị đạt thì tính xong lần chọn vùng
    items = (select("D7:F7"), select("D7:G7"), click("AlignCenter"))
    chain = ActionChain(items, SHEET)
    chain.note_selection(SHEET, "D7")
    assert chain.progress == 0
    assert chain.reach(1) and chain.progress == 1
    chain.note_selection(SHEET, "D7:G7")
    chain.note_click(ribbon("Bold"))  # bấm nhầm: làm lại đoạn, không lùi qua cờ đã đạt
    assert chain.progress == 2
    chain.note_selection(SHEET, "A1")
    assert chain.progress == 1
    chain.note_selection(SHEET, "D7:G7")
    chain.note_click(ribbon("AlignCenter"))
    assert chain.complete


def test_selection_already_on_the_range_after_a_red_flag_counts_for_the_trailing_select():
    # Ghi: chọn B4:E4, gộp và căn giữa, rồi chọn lại B4:E4. Gộp xong vùng chọn vẫn là B4:E4 và Excel không báo
    # đổi vùng chọn nữa: cờ đạt thì lần chọn cuối phải được tính luôn, không bắt học viên chọn lại.
    items = (
        select("B6:E9"),
        click("BordersGallery_Dropdown"),
        click("BordersAll"),
        select("B4:E4"),
        click("MergeCenter"),
        select("B4:E4"),
    )
    chain = ActionChain(items, SHEET)
    chain.note_selection(SHEET, "B6:E9")
    chain.note_click(ribbon("BordersGallery_Dropdown"))
    chain.note_click(ribbon("BordersAll"))
    chain.reach(3)
    chain.note_selection(SHEET, "B4:E4")
    chain.note_click(ribbon("MergeCenter"))
    assert chain.progress == 5 and not chain.complete
    assert chain.reach(5) and chain.complete
