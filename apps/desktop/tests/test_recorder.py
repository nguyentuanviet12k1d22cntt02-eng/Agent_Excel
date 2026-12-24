"""Ghi thao tác để soạn bước (T6.13): nhận ra thứ vừa bấm trên cây UIA giả, chèn bước vào bản đang soạn,
cửa sổ ghi với luồng ghi và máy chủ giả (không cần Excel)."""

import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from openpyxl import load_workbook  # noqa: E402
from openpyxl.styles import Font  # noqa: E402
from PyQt6.QtCore import QObject, pyqtSignal  # noqa: E402
from PyQt6.QtWidgets import QApplication, QDialog  # noqa: E402

from excel_core.authoring import compile_authoring  # noqa: E402
from excel_core.authoring.record import Action, ActionKind  # noqa: E402
from excel_core.ribbon_catalog import SCREEN_IDS  # noqa: E402
from tutor_desktop.agent.record_draft import (  # noqa: E402
    append_step,
    block_id_maker,
    new_doc,
    next_step_id,
    step_id_maker,
)
from tutor_desktop.monitor.click_probe import classify  # noqa: E402
from tutor_desktop.ui import record_window  # noqa: E402
from tutor_desktop.ui.record_window import RecordWindow  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[3] / "packages/excel_core/tests/fixtures/authoring"


@dataclass
class Node:
    ControlTypeName: str  # noqa: N815 — tên theo uiautomation
    Name: str = ""  # noqa: N815
    AutomationId: str = ""  # noqa: N815
    ClassName: str = ""  # noqa: N815
    children: list[Node] = field(default_factory=list)

    def GetChildren(self) -> list[Node]:  # noqa: N802
        return self.children


def chain(*nodes: Node) -> list[Node]:
    return list(nodes)


EXCEL = Node("WindowControl", "Book1 - Excel", ClassName="XLMAIN")
RIBBON = Node("PaneControl", "Ribbon", ClassName="NetUIHWND")


# ------------------------------------------------------------ nhận ra thứ vừa bấm
def test_ribbon_button_is_found_from_the_text_inside_it():
    button = Node("ButtonControl", "Bold", AutomationId="Bold")
    text = Node("TextControl", "Bold")
    action = classify(chain(text, button, RIBBON, EXCEL))
    assert action == Action(ActionKind.RIBBON, control="Bold", tab="TabHome")


def test_ribbon_tabs_and_cells_are_not_actions():
    assert classify(chain(Node("TabItemControl", "Home", AutomationId="TabHome"), RIBBON, EXCEL)) is None
    grid = Node("DataItemControl", "B5", ClassName="")
    assert classify(chain(grid, Node("TableControl", "Grid"), EXCEL)) is None


def test_menu_item_prefers_the_menu_opened_by_the_previous_button():
    item = Node("MenuItemControl", "Merge Cells")
    action = classify(
        chain(item, Node("MenuControl", "Merge"), EXCEL), last_ribbon="MergeCenterMenu_Dropdown"
    )
    assert action == Action(ActionKind.RIBBON, control="MergeCells", tab="TabHome")


def test_borders_menu_item_is_recognised_by_its_name():
    # Lần thử đầu: bấm "All Borders" không được ghi vì danh mục thiếu tên UIA của các mục menu Viền
    item = Node("MenuItemControl", "All Borders")
    action = classify(
        chain(item, Node("MenuControl", "Borders"), EXCEL), last_ribbon="BordersGallery_Dropdown"
    )
    assert action == Action(ActionKind.RIBBON, control="BordersAll", tab="TabHome")


def test_line_style_in_the_borders_menu_is_recognised():
    # Ghi thử: bấm "Line Style" (chọn nét đôi để kẻ) bị báo "chưa có trong danh mục"
    item = Node("MenuItemControl", "Line Style")
    action = classify(
        chain(item, Node("MenuControl", "Borders"), EXCEL), last_ribbon="BordersGallery_Dropdown"
    )
    assert action == Action(ActionKind.RIBBON, control="BorderStyle", tab="TabHome")


@pytest.mark.parametrize(
    ("name", "opened", "control"),
    [
        ("Column Width...", "FormatCellsMenu", "ColumnWidth"),  # Excel ghi thêm dấu ba chấm
        ("Replace...", "SelectMenuExcel", "ReplaceDialog"),
        ("Insert Sheet Columns", "InsertCellstMenu_Dropdown", "SheetColumnsInsert"),
        ("Freeze Panes", "ViewFreezePanesGallery", "FreezePanes"),
    ],
)
def test_menu_items_are_recorded_as_the_command_the_guide_can_find(name: str, opened: str, control: str):
    action = classify(chain(Node("MenuItemControl", name), EXCEL), last_ribbon=opened)
    assert action is not None and (action.kind, action.control) == (ActionKind.RIBBON, control)


@pytest.mark.parametrize("arrow", sorted(SCREEN_IDS.values()))
def test_every_split_button_arrow_is_recorded(arrow: str):
    button = Node("MenuItemControl", "More Options", AutomationId=arrow)
    action = classify(chain(button, RIBBON, EXCEL))
    assert action is not None and (action.kind, action.control) == (ActionKind.RIBBON, arrow)


def test_unknown_button_is_kept_for_the_author_to_see():
    action = classify(chain(Node("ButtonControl", "Share  now"), RIBBON, EXCEL))
    assert action == Action(ActionKind.OTHER, name="Share now")


def format_cells(*body: Node) -> Node:
    tabs = [Node("TabItemControl", name) for name in ("Number", "Alignment", "Font")]
    return Node("WindowControl", "Format Cells", ClassName="bosa_sdm_XL9", children=[*tabs, *body])


def test_dialog_tab_and_controls_map_to_catalog_ids():
    merge = Node("CheckBoxControl", "Merge cells")
    ok = Node("ButtonControl", "OK")
    dialog = format_cells(merge, ok)
    assert classify(chain(dialog.children[1], dialog, EXCEL)) == Action(
        ActionKind.DIALOG, dialog="FormatCells", tab="alignment"
    )
    assert classify(chain(merge, dialog, EXCEL)) == Action(
        ActionKind.DIALOG, dialog="FormatCells", control="merge_cells"
    )
    assert classify(chain(ok, dialog, EXCEL)) == Action(ActionKind.DIALOG, dialog="FormatCells", control="ok")


def test_unknown_dialog_control_names_the_dialog():
    dialog = format_cells(Node("ButtonControl", "Lạ"))
    action = classify(chain(dialog.children[-1], dialog, EXCEL))
    assert action == Action(ActionKind.OTHER, name="Format Cells: Lạ")


# ------------------------------------------------------------ chèn vào bản đang soạn
def test_step_goes_to_the_end_of_its_sheet_group_with_fresh_ids():
    doc = new_doc("Bài", "Du_lieu")
    doc["groups"] = [
        {"id": "g1", "sheet": "Du_lieu", "steps": [{"id": "ghi_1", "blocks": [{"id": "b000001"}]}]}
    ]
    new_id = block_id_maker(doc)
    ids = {new_id() for _ in range(50)}
    assert len(ids) == 50 and "b000001" not in ids and all(re.fullmatch(r"b[a-z0-9]{6}", i) for i in ids)
    assert next_step_id(doc) == "ghi_2"
    new_step_id = step_id_maker(doc)
    assert [new_step_id(), new_step_id()] == ["ghi_2", "ghi_3"]
    out = append_step(doc, {"id": "ghi_2", "blocks": []}, "du_lieu")  # Excel không phân biệt hoa thường
    assert [s["id"] for s in out["groups"][0]["steps"]] == ["ghi_1", "ghi_2"]
    out = append_step(out, {"id": "ghi_3", "blocks": []}, "Tong_hop")
    assert [(g["id"], g["sheet"]) for g in out["groups"]] == [("g1", "Du_lieu"), ("g2", "Tong_hop")]
    assert len(doc["groups"][0]["steps"]) == 1  # tài liệu cũ không đổi
    out = append_step(out, {"id": "ghi_4", "blocks": []}, "Du_lieu")  # quay lại trang cũ: đúng thứ tự làm
    assert [(g["id"], g["sheet"]) for g in out["groups"]][-1] == ("g3", "Du_lieu")


# ------------------------------------------------------------ cửa sổ ghi
class FakeRecorder(QObject):
    opened = pyqtSignal(list)
    action = pyqtSignal(object)
    captured = pyqtSignal(str)
    capture_failed = pyqtSignal(str)
    closed = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, after: Path) -> None:
        super().__init__()
        self.after = after
        self.selection_requests = 0

    def request_selection(self) -> None:
        self.selection_requests += 1

    def request_capture(self, target: Path) -> None:
        shutil.copyfile(self.after, target)  # như SaveCopyAs của Excel
        self.captured.emit(str(target))

    def stop(self) -> None: ...

    def wait(self, _ms: int) -> bool:
        return True


class FakeClient:
    def __init__(self) -> None:
        self.draft: dict[str, Any] | None = None
        self.saves = 0

    def script_draft(self, exercise_id: str) -> dict[str, Any] | None:
        assert exercise_id == "e1"
        return self.draft

    def save_script_draft(self, exercise_id: str, token: str | None, content: dict) -> dict:
        assert token == (self.draft or {}).get("edit_token")
        self.saves += 1
        issues = [i.__dict__ for i in compile_authoring(content, "ghi-thu").issues]
        self.draft = {"edit_token": f"t{self.saves}", "content": content, "issues": issues}
        return self.draft


@pytest.fixture
def app() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_recording_a_formatting_step_saves_it_into_a_new_draft(app, tmp_path: Path, monkeypatch):
    starter = tmp_path / "de.xlsx"
    shutil.copyfile(FIXTURES / "nhap-lieu-dinh-dang/de.xlsx", starter)
    book = load_workbook(starter)
    sheet = book.worksheets[0]
    name = sheet.title
    for cell in sheet["A3:E3"][0]:
        cell.font = Font(bold=True)
    after = tmp_path / "sau.xlsx"
    book.save(after)

    recorder, client = FakeRecorder(after), FakeClient()
    window = RecordWindow(
        client, {"id": "e1", "title": "Bài thử", "code": "ghi-thu"}, starter, recorder, tmp_path
    )
    monkeypatch.setattr(record_window.StepPreviewDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    recorder.opened.emit([name])
    assert recorder.selection_requests == 1
    for action in (
        Action(ActionKind.SELECT, sheet=name, range="A1"),
        Action(ActionKind.SELECT, sheet=name, range="A3:E3"),
        Action(ActionKind.RIBBON, control="Bold", tab="TabHome"),
    ):
        recorder.action.emit(action)
    assert window.list.count() == 2
    window.record.click()
    assert window._builder is not None and window._builder.wait(30000)
    app.processEvents()

    content = client.draft["content"]
    (group,) = content["groups"]
    (step,) = group["steps"]
    assert group["sheet"] == name and step["id"] == "ghi_1"
    kinds = [b["kind"] for b in step["blocks"]]
    assert kinds == ["task", "range", "ribbon", "verify"]
    assert step["blocks"][-1]["criteria"] == [{"type": "actions_done"}]  # đạt khi làm đủ chuỗi thao tác
    assert not [i for i in client.draft["issues"] if i["level"] == "error"]
    # Bước sau so với trạng thái vừa lưu, danh sách thao tác bắt đầu lại
    assert window.before != starter and window.actions == [] and window.saved == 1
    assert recorder.selection_requests == 2
    window.close()


def test_adding_a_sheet_and_working_on_it_saves_two_steps_in_their_sheet_groups(
    app, tmp_path: Path, monkeypatch
):
    starter = tmp_path / "de.xlsx"
    shutil.copyfile(FIXTURES / "nhap-lieu-dinh-dang/de.xlsx", starter)
    book = load_workbook(starter)
    first = book.worksheets[0].title
    added = book.create_sheet("Bảng 1")
    added["A1"], added["B1"] = "Tên", "Tuổi"
    for cell in added["A1:B1"][0]:
        cell.font = Font(bold=True)
    after = tmp_path / "sau.xlsx"
    book.save(after)

    recorder, client = FakeRecorder(after), FakeClient()
    window = RecordWindow(
        client, {"id": "e1", "title": "Bài thử", "code": "ghi-thu"}, starter, recorder, tmp_path
    )
    titles: list[str] = []

    def accept(dialog) -> QDialog.DialogCode:
        titles.append(dialog.windowTitle())
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(record_window.StepPreviewDialog, "exec", accept)
    recorder.opened.emit([first])
    # Excel đặt tạm tên Sheet2 cho trang mới, giảng viên đổi tên rồi gõ và in đậm tiêu đề
    for action in (
        Action(ActionKind.ADD_SHEET, sheet="Sheet2"),
        Action(ActionKind.SELECT, sheet="Sheet2", range="A1"),
        Action(ActionKind.SHEET, sheet="Bảng 1"),
        Action(ActionKind.EDIT, sheet="Bảng 1", range="A1:B1"),
        Action(ActionKind.SELECT, sheet="Bảng 1", range="A1:B1"),
        Action(ActionKind.RIBBON, control="Bold", tab="TabHome"),
    ):
        recorder.action.emit(action)
    window.record.click()
    assert window._builder is not None and window._builder.wait(30000)
    app.processEvents()

    assert titles == ["Bước 1 vừa ghi (1/2)", "Bước 2 vừa ghi (2/2)"]
    assert client.saves == 1  # hai bước, một lần lưu
    groups = client.draft["content"]["groups"]
    assert [(g["sheet"], [s["id"] for s in g["steps"]]) for g in groups] == [
        (first, ["ghi_1"]),
        ("Bảng 1", ["ghi_2"]),
    ]
    assert not [i for i in client.draft["issues"] if i["level"] == "error"]
    assert window.saved == 2
    window.close()
