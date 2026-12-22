"""Dẫn thao tác trong hộp thoại (`guide: dialog`, GĐ6 bước 6.2): đọc mục guide, chỗ đang dẫn, tìm điều khiển
theo danh mục trên cây giả, khung khoanh của luồng giám sát (không cần Excel).
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from excel_core.dialog_catalog import dialog_catalog  # noqa: E402
from tutor_desktop.agent.guide import UNSUPPORTED, Guide, dialog_group, parse_guide, position  # noqa: E402
from tutor_desktop.monitor.dialog_locator import DialogHit, find_control, is_done, locate  # noqa: E402
from tutor_desktop.monitor.excel_link import DialogState  # noqa: E402
from tutor_desktop.monitor.watcher import ExcelWatcher  # noqa: E402

SHEET = "2. Bang_Ke_Ban_Hang"
GUIDE = [
    {"action": "select_cells", "range": "H10:H14", "text": "Chọn vùng."},
    {"action": "click", "control": "FormatCellsNumberDialog", "tab": "TabHome", "text": "Mở Format Cells."},
    {"action": "dialog", "dialog": "FormatCells", "control": "category_currency", "text": "Chọn Currency."},
    {"action": "dialog", "dialog": "FormatCells", "control": "decimal_places", "text": "Đặt 2 chữ số."},
    {"action": "dialog", "dialog": "FormatCells", "control": "ok", "text": "Bấm OK."},
]
FORMAT_CELLS = dialog_catalog()["FormatCells"]


# ------------------------------------------------------------ đọc mục guide
def test_parse_dialog_items_take_the_tab_from_the_catalog():
    items = parse_guide({"guide": GUIDE})
    currency, decimals, ok = items[2:]
    assert (currency.action, currency.dialog, currency.dialog_tab, currency.control) == (
        "dialog",
        "FormatCells",
        "number",
        "category_currency",
    )
    assert currency.tab is None  # `tab` của GuideItem là thẻ Ribbon
    assert decimals.dialog_tab == "number"
    assert ok.dialog_tab is None  # OK hiện ở mọi tab


def test_parse_dialog_item_with_only_a_tab():
    (item,) = parse_guide(
        {"guide": [{"action": "dialog", "dialog": "FormatCells", "tab": "border", "text": "Mở"}]}
    )
    assert (item.dialog_tab, item.control) == ("border", None)


@pytest.mark.parametrize(
    "item",
    [
        {"dialog": "Khong", "control": "ok"},
        {"dialog": "FormatCells", "control": "khong_co"},
        {"dialog": "FormatCells", "tab": "khong_co"},
        {"dialog": "FormatCells", "tab": "border", "control": "category_currency"},
        {"dialog": "FormatCells"},
    ],
)
def test_dialog_items_not_in_the_catalog_become_unsupported(item: dict[str, Any]):
    (parsed,) = parse_guide({"guide": [{"action": "dialog", "text": "Làm gì đó", **item}]})
    assert parsed.action == UNSUPPORTED


# ------------------------------------------------------------ chỗ đang dẫn
def test_dialog_group_is_the_run_of_items_on_the_same_dialog():
    items = parse_guide({"guide": GUIDE})
    assert dialog_group(items, 3) == [2, 3, 4]


def test_position_inside_an_open_dialog_goes_to_the_first_unfinished_item():
    items = parse_guide({"guide": GUIDE})
    dialog = {2, 3, 4}
    # Hộp thoại chưa mở: nút mở đang hiện trên Ribbon
    assert position(items, True, lambda i: i == 1) == 1
    # Mở rồi: chọn Currency trước, rồi số chữ số thập phân, rồi OK
    assert position(items, True, lambda i: i in dialog | {1}, lambda i: False) == 2
    assert position(items, True, lambda i: i in dialog | {1}, lambda i: i == 2) == 3
    assert position(items, True, lambda i: i in dialog | {1}, lambda i: i in {2, 3}) == 4
    assert position(items, True, lambda i: i in dialog | {1}, lambda i: True) == 4
    # Đóng hộp thoại (Cancel): quay về nút mở
    assert position(items, True, lambda i: i == 1, lambda i: i in {2, 3}) == 1
    # Chưa chọn đúng vùng: về bước chọn dù hộp thoại đang mở
    assert position(items, False, lambda i: i in dialog | {1}) == 0


def test_position_without_an_opener_step_stays_on_the_first_dialog_item_while_closed():
    items = parse_guide({"guide": [GUIDE[0], *GUIDE[2:]]})
    assert position(items, True, lambda i: False) == 1


# ------------------------------------------------------------ tìm điều khiển trên cây giả
@dataclass
class FakeNode:
    ControlTypeName: str  # noqa: N815 — tên theo uiautomation
    Name: str  # noqa: N815
    children: list[FakeNode] = field(default_factory=list)
    selected: bool = False

    def GetChildren(self) -> list[FakeNode]:  # noqa: N802
        return self.children


def format_cells_tree(tab: str = "Number", currency_selected: bool = False) -> FakeNode:
    tabs = [FakeNode("TabItemControl", name, selected=name == tab) for name in ("Number", "Font", "Border")]
    body: list[FakeNode] = []
    if tab == "Number":
        items = [FakeNode("ListItemControl", n) for n in ("General", "Number")]
        items.append(FakeNode("ListItemControl", "Currency", selected=currency_selected))
        body = [FakeNode("TextControl", "Category:"), FakeNode("ListControl", "Category:", items)]
        if currency_selected:
            body.append(FakeNode("SpinnerControl", "Decimal places:"))
    if tab == "Font":
        # Danh sách tên phông: không được đi vào khi tìm nút màu chữ
        fonts = FakeNode("ListControl", "", [FakeNode("ButtonControl", "Color Fake")])
        body = [FakeNode("EditControl", "Font:"), fonts, FakeNode("ButtonControl", "Color Black")]
    return FakeNode(
        "WindowControl",
        "Format Cells",
        [FakeNode("TabControl", "Format Cells", tabs), *body, FakeNode("ButtonControl", "OK")],
    )


def selected(node: FakeNode) -> bool:
    return node.selected


def test_locate_points_to_the_tab_first_when_another_tab_is_open():
    hit = locate(format_cells_tree(tab="Border"), FORMAT_CELLS, None, "category_currency", selected)
    assert hit is not None and (hit.kind, hit.node.Name) == ("tab", "Number")


def test_locate_finds_the_list_item_inside_its_list():
    hit = locate(format_cells_tree(), FORMAT_CELLS, None, "category_currency", selected)
    assert hit is not None and (hit.kind, hit.node.ControlTypeName, hit.node.Name) == (
        "control",
        "ListItemControl",
        "Currency",
    )


def test_locate_points_to_the_item_to_choose_first_when_the_control_is_not_shown_yet():
    hit = locate(format_cells_tree(), FORMAT_CELLS, None, "decimal_places", selected)
    assert hit is not None and (hit.kind, hit.node.Name) == ("parent", "Currency")
    hit = locate(format_cells_tree(currency_selected=True), FORMAT_CELLS, None, "decimal_places", selected)
    assert hit is not None and (hit.kind, hit.node.Name) == ("control", "Decimal places:")


def test_locate_matches_type_and_name_prefix_and_skips_lists():
    tree = format_cells_tree(tab="Font")
    node = find_control(tree, FORMAT_CELLS, FORMAT_CELLS.control("font_color"))
    assert node is not None and node.Name == "Color Black"
    # Nhãn "Category:" (TextControl) không nhầm với danh sách cùng tên
    node = find_control(format_cells_tree(), FORMAT_CELLS, FORMAT_CELLS.control("category"))
    assert node is not None and node.ControlTypeName == "ListControl"


def test_locate_a_tab_only_item_and_a_control_shown_on_every_tab():
    hit = locate(format_cells_tree(tab="Number"), FORMAT_CELLS, "border", None, selected)
    assert hit is not None and (hit.kind, hit.node.Name) == ("control", "Border")
    hit = locate(format_cells_tree(tab="Font"), FORMAT_CELLS, None, "ok", selected)
    assert hit is not None and hit.node.Name == "OK"


def test_locate_returns_none_when_the_dialog_does_not_match_the_catalog():
    empty = FakeNode("WindowControl", "Format Cells", [])
    assert locate(empty, FORMAT_CELLS, None, "category_currency", selected) is None


def test_done_depends_on_the_kind_of_control():
    item = FakeNode("ListItemControl", "Currency")
    assert is_done(DialogHit(item, "control", None), selected=True, toggled=False, focused=False)
    assert not is_done(DialogHit(item, "parent", None), selected=True, toggled=False, focused=False)
    box = FakeNode("CheckBoxControl", "Wrap text")
    assert is_done(DialogHit(box, "control", None), selected=False, toggled=True, focused=False)
    spinner = FakeNode("SpinnerControl", "Decimal places:")
    assert is_done(DialogHit(spinner, "control", None), selected=False, toggled=False, focused=True)


# ------------------------------------------------------------ khung của luồng giám sát
class FakeDialogLink:
    """Excel giả: vùng chọn, nút mở hộp thoại trên Ribbon, hộp thoại đang mở và trạng thái từng điều khiển."""

    def __init__(self) -> None:
        self.address = "$H$10:$H$14"
        self.opened = False
        self.states: dict[str | None, DialogState] = {}
        self.ribbon_tab_open = True

    def selection(self, _sheet: str) -> str:
        return self.address

    def ui_target(self, control: str, _tab: str | None) -> tuple[tuple[int, int, int, int], str] | None:
        if control != "FormatCellsNumberDialog":
            return None
        return ((400, 10, 420, 30), "control") if self.ribbon_tab_open else ((50, 0, 90, 20), "tab")

    def ribbon_rect(self, control: str, tab: str | None) -> tuple[tuple[int, int, int, int], str] | None:
        assert (control, tab) == ("FormatCellsNumberDialog", "TabHome")
        return ((400, 10, 420, 30), "control") if self.ribbon_tab_open else ((50, 0, 90, 20), "tab")

    def dialog_open(self, dialog: str) -> bool:
        return self.opened and dialog == "FormatCells"

    def dialog_state(self, dialog: str, _tab: str | None, control: str | None) -> DialogState | None:
        return self.states.get(control) if self.dialog_open(dialog) else None


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])  # type: ignore[return-value]


def test_watcher_boxes_controls_in_the_dialog_and_goes_back_to_the_opener_when_closed(app: QApplication):
    watcher = ExcelWatcher(Path("b09.xlsx"))
    moves: list[int] = []
    watcher.guide_moved.connect(moves.append)
    link = FakeDialogLink()
    guide = Guide(parse_guide({"guide": GUIDE}), SHEET)

    (mark,) = watcher._guide_marks(link, guide, busy=False)  # type: ignore[arg-type]
    assert (mark.label, mark.rect) == ("2/5. Mở Format Cells.", (400, 10, 420, 30))

    link.opened = True
    link.states = {
        "category_currency": DialogState((10, 100, 130, 113), "control", done=False),
        "decimal_places": DialogState((10, 100, 130, 113), "parent", done=False),
        "ok": DialogState((370, 450, 446, 474), "control", done=False, by_focus=True),
    }
    (mark,) = watcher._guide_marks(link, guide, busy=True)  # type: ignore[arg-type]
    assert (mark.label, mark.rect, mark.role) == ("3/5. Chọn Currency.", (10, 100, 130, 113), "menu")

    link.states["category_currency"] = DialogState((10, 100, 130, 113), "control", done=True)
    link.states["decimal_places"] = DialogState((240, 128, 300, 148), "control", done=False, by_focus=True)
    (mark,) = watcher._guide_marks(link, guide, busy=True)  # type: ignore[arg-type]
    assert (mark.label, mark.rect) == ("4/5. Đặt 2 chữ số.", (240, 128, 300, 148))

    # Bấm vào ô số chữ số thập phân (tiêu điểm chuyển tới) → chỉ tiếp nút OK
    link.states["decimal_places"] = DialogState((240, 128, 300, 148), "control", True, True, by_focus=True)
    (mark,) = watcher._guide_marks(link, guide, busy=True)  # type: ignore[arg-type]
    assert mark.label == "5/5. Bấm OK."

    # Bấm Cancel: hộp thoại đóng → quay về nút mở hộp thoại
    link.opened = False
    (mark,) = watcher._guide_marks(link, guide, busy=False)  # type: ignore[arg-type]
    assert mark.label == "2/5. Mở Format Cells."
    assert moves == [1, 2, 3, 4, 1]


def test_focus_already_in_a_field_when_the_dialog_opens_does_not_count(app: QApplication):
    watcher = ExcelWatcher(Path("b09.xlsx"))
    link = FakeDialogLink()
    link.opened = True
    guide = Guide(parse_guide({"guide": [GUIDE[0], GUIDE[3], GUIDE[4]]}), SHEET)
    link.states = {
        "decimal_places": DialogState((240, 128, 300, 148), "control", True, True, by_focus=True),
        "ok": DialogState((370, 450, 446, 474), "control", False, by_focus=True),
    }
    (mark,) = watcher._guide_marks(link, guide, busy=False)  # type: ignore[arg-type]
    assert mark.label == "2/3. Đặt 2 chữ số."


def test_closed_dialog_without_opener_step_points_to_the_ribbon_button_or_its_tab(app: QApplication):
    watcher = ExcelWatcher(Path("b09.xlsx"))
    link = FakeDialogLink()
    guide = Guide(parse_guide({"guide": [GUIDE[0], GUIDE[2]]}), SHEET)
    (mark,) = watcher._guide_marks(link, guide, busy=False)  # type: ignore[arg-type]
    assert mark.label == "2/2. Mở hộp thoại Định dạng ô trước: Chọn Currency."
    link.ribbon_tab_open = False
    (mark,) = watcher._guide_marks(link, guide, busy=False)  # type: ignore[arg-type]
    assert (mark.role, mark.rect) == ("tab", (50, 0, 90, 20))


def test_dialog_open_but_controls_not_found_shows_no_box(app: QApplication):
    watcher = ExcelWatcher(Path("b09.xlsx"))
    link = FakeDialogLink()
    # Excel giao diện tiếng Việt: hộp thoại mở nhưng tên điều khiển khác danh mục
    link.opened = True
    guide = Guide(parse_guide({"guide": GUIDE}), SHEET)
    assert watcher._guide_marks(link, guide, busy=False) == []  # type: ignore[arg-type]
