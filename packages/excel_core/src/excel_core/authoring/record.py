"""Soạn bước bằng cách làm mẫu trên Excel (T6.13): Desktop ghi từng thao tác của giảng viên trên file đề, khi
giảng viên bấm "Ghi nhận bước" thì dựng thành một bước của tài liệu soạn (authoring/1).

Phần ở đây là logic thuần, không cần Excel:

- `add_action` gộp thao tác mới vào danh sách đang ghi theo cách người xem hiểu: bôi vùng nhiều lần chỉ giữ
  vùng cuối; ô tự nhảy sau Enter khi đang nhập không thành thao tác chọn; nhập liền nhiều ô gộp một vùng;
  bấm Cancel trong hộp thoại thì bỏ các thao tác trong hộp thoại đó.
- `build_step` dựng bước: thao tác → khối (chọn vùng, nút Ribbon, hộp thoại, trang tính); công thức lấy từ
  trạng thái sau bước (nhập ở ô đầu, sao chép khi cả vùng cùng công thức R1C1) như phần gợi ý từ đề/đáp án;
  điều kiện chấm và phản hồi theo mã lỗi lấy từ `suggest_steps(trước bước, sau bước)` — đạt trên trạng thái
  sau bước, chưa đạt trên trạng thái trước; giữa hai vùng có Red Flag kiểm vùng trước.
"""

import json
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, replace
from enum import StrEnum
from typing import Any

from excel_core.address import AddressError, CellRange, parse_range
from excel_core.authoring.compile import MAX_CHECKPOINTS, call_text
from excel_core.authoring.suggest import StepSuggestions, _column_label, suggest_steps
from excel_core.dialog_catalog import dialog_catalog, dialog_instruction
from excel_core.ribbon_catalog import COMMANDS
from excel_core.snapshot import WorkbookSnapshot

type Json = dict[str, Any]

MAX_CRITERIA = 40
CHECK_BLOCKS = {"verify", "checkpoint"}
# Khối bắt đầu bằng việc chọn vùng, ô mới: trước nó là Red Flag kiểm vùng làm trước đó
NEW_AREA_BLOCKS = {"range", "formula"}
DEFAULT_TITLE = "Bước làm mẫu trên Excel"
UNNAMED_SHEET = "Thêm trang tính: không xác định được tên trang mới, thêm khối Trang tính bằng tay."


class ActionKind(StrEnum):
    SELECT = "select"  # bôi vùng
    RIBBON = "ribbon"  # bấm nút Ribbon, mục menu (kể cả menu chuột phải)
    DIALOG = "dialog"  # mở tab, chọn, đánh dấu, bấm trong hộp thoại
    SHEET = "sheet"  # chuyển trang tính
    ADD_SHEET = "add_sheet"  # thêm trang tính
    EDIT = "edit"  # nhập, sửa, sao chép vào ô (sự kiện SheetChange)
    OTHER = "other"  # bấm vào thứ chưa có trong danh mục: chỉ để giảng viên thấy, không vào luồng


@dataclass(frozen=True)
class Action:
    kind: ActionKind
    sheet: str | None = None
    range: str | None = None
    control: str | None = None  # mã nút Ribbon (idMso) hoặc mã điều khiển hộp thoại
    tab: str | None = None  # thẻ Ribbon hoặc tab hộp thoại
    dialog: str | None = None
    name: str = ""  # tên Excel hiện của thứ vừa bấm (thao tác chưa có trong danh mục)
    after_edit: bool = False  # ô được chọn ngay sau khi nhập (Excel tự nhảy ô sau Enter)

    def to_json(self) -> Json:
        return {key: value for key, value in asdict(self).items() if value not in (None, "", False)}

    @classmethod
    def from_json(cls, data: Json) -> Action:
        return cls(**{**data, "kind": ActionKind(data["kind"])})


def describe(action: Action) -> str:
    """Lời mô tả thao tác cho danh sách đang ghi."""
    where = f" (trang {action.sheet})" if action.sheet else ""
    match action.kind:
        case ActionKind.SELECT:
            return f"Chọn vùng {action.range}{where}"
        case ActionKind.RIBBON:
            command = COMMANDS.get(action.control or "")
            return f"Bấm {command.label if command else action.control}"
        case ActionKind.DIALOG:
            info = dialog_catalog().get(action.dialog or "")
            if info is None:
                return f"Thao tác trong hộp thoại {action.dialog}"
            return dialog_instruction(info, action.tab, action.control).rstrip(".")
        case ActionKind.SHEET:
            return f"Chuyển sang trang tính {action.sheet}"
        case ActionKind.ADD_SHEET:
            return f"Thêm trang tính {action.sheet}" if action.sheet else "Thêm trang tính mới"
        case ActionKind.EDIT:
            return f"Nhập, sửa ô {action.range}{where}"
        case _:
            return f"Bấm “{action.name}” (chưa có trong danh mục, không vào luồng dẫn)"


def describe_block(block: Json) -> str:
    """Lời mô tả khối của bước vừa dựng, cho giảng viên xem trước khi lưu."""
    where = block.get("label") or block.get("range")
    match block["kind"]:
        case "task":
            return f"Yêu cầu: {block.get('text', '')}"
        case "range":
            return f"Chọn vùng {where}"
        case "ribbon":
            return f"Bấm {block.get('label') or block.get('control')}"
        case "dialog":
            action = Action(
                ActionKind.DIALOG,
                dialog=block.get("dialog"),
                tab=block.get("tab"),
                control=block.get("control"),
            )
            return describe(action)
        case "formula":
            text = f"={call_text(block)}" if block.get("function") else block.get("formula", "")
            return f"Nhập công thức {text} ở ô {block.get('range')}"
        case "fill":
            return f"Sao chép công thức từ {block.get('from')} sang {block.get('range')}"
        case "sheet":
            name = block.get("sheet")
            return f"Thêm trang tính {name}" if block.get("add") else f"Mở trang tính {name}"
        case "checkpoint":
            return f"Red Flag: kiểm {len(block.get('criteria', []))} điều kiện của vùng vừa làm"
        case "verify":
            return f"Kiểm chứng: {len(block.get('criteria', []))} điều kiện"
        case kind:
            return str(kind)


def _area(address: str | None) -> CellRange | None:
    try:
        return parse_range(address) if address else None
    except AddressError:
        return None


def _same_area(first: Action, second: Action) -> bool:
    return first.sheet == second.sheet and _area(first.range) == _area(second.range) is not None


def _openers(dialog: str | None) -> set[str]:
    info = dialog_catalog().get(dialog or "")
    return {opener.control for opener in info.openers} if info else set()


def add_action(actions: list[Action], action: Action) -> list[Action]:
    """Danh sách mới sau khi thêm `action`, đã gộp các thao tác không cần dẫn riêng."""
    out = list(actions)
    last = out[-1] if out else None
    if last == action:
        return out
    match action.kind:
        case ActionKind.SELECT:
            if last is not None and last.kind == ActionKind.SELECT:
                out[-1] = action  # bôi lại vùng khác: giữ vùng cuối
                return out
            if last is not None and last.kind == ActionKind.EDIT and _same_area(last, action):
                return out  # vùng chọn sau khi sao chép là chính vùng vừa dán
            if last is not None and last.kind == ActionKind.EDIT:
                area = _area(action.range)
                action = replace(action, after_edit=area is not None and area.size == 1)
        case ActionKind.EDIT:
            if last is not None and last.kind == ActionKind.SELECT and last.after_edit:
                out.pop()  # ô tự nhảy sau Enter rồi nhập tiếp: không phải thao tác chọn
                last = out[-1] if out else None
            if last is not None and last.kind == ActionKind.EDIT and last.sheet == action.sheet:
                merged = _union(last.range, action.range)
                if merged is not None:
                    out[-1] = replace(last, range=merged)
                    return out
        case ActionKind.SHEET:
            if last is not None and last.kind == ActionKind.SHEET:
                out[-1] = action
                return out
            if last is not None and last.kind == ActionKind.ADD_SHEET and last.sheet == action.sheet:
                return out  # trang vừa thêm tự được mở
        case ActionKind.DIALOG:
            if action.control == "cancel":
                return _drop_dialog(out, action.dialog)
            if (
                last is not None
                and last.kind == ActionKind.DIALOG
                and last.dialog == action.dialog
                and last.control is None
                and (action.control is None or _control_tab(action) == last.tab)
            ):
                out[-1] = action  # mở tab rồi thao tác trong tab đó: lời dẫn điều khiển đã nêu tab
                return out
        case ActionKind.RIBBON | ActionKind.ADD_SHEET | ActionKind.OTHER:
            pass
    out.append(action)
    return out


def _control_tab(action: Action) -> str | None:
    info = dialog_catalog().get(action.dialog or "")
    control = info.control(action.control) if info and action.control else None
    return action.tab or (control.tab if control else None)


def _drop_dialog(actions: list[Action], dialog: str | None) -> list[Action]:
    """Bấm Cancel: bỏ các thao tác trong hộp thoại và nút đã mở nó."""
    out = list(actions)
    openers = _openers(dialog)
    while out and out[-1].kind == ActionKind.DIALOG and out[-1].dialog == dialog:
        out.pop()
    if out and out[-1].kind == ActionKind.RIBBON and out[-1].control in openers:
        out.pop()
    return out


def _union(first: str | None, second: str | None) -> str | None:
    a, b = _area(first), _area(second)
    return str(a.union(b)) if a is not None and b is not None else None


@dataclass(frozen=True)
class RecordedStep:
    step: Json  # bước authoring/1
    sheet: str  # trang tính của nhóm chứa bước
    skipped: tuple[str, ...]  # thay đổi chưa suy ra được điều kiện (giảng viên soạn tay nếu cần)
    notes: tuple[str, ...]  # thao tác không vào luồng dẫn
    criteria: int  # số điều kiện chấm (Red Flag + Kiểm chứng)


@dataclass(frozen=True)
class _Pair:
    before: WorkbookSnapshot
    after: WorkbookSnapshot


@dataclass
class _Formula:
    sheet: str
    area: CellRange
    blocks: list[Json]
    used: bool = False


def build_step(
    actions: Iterable[Action],
    before: WorkbookSnapshot,
    after: WorkbookSnapshot,
    *,
    step_id: str,
    new_id: Callable[[], str],
    default_sheet: str,
) -> RecordedStep:
    """Dựng bước từ thao tác đã ghi và trạng thái file trước, sau bước."""
    actions = list(actions)
    suggestions = suggest_steps(before, after)
    formulas = _formulas(suggestions, new_id)
    sheet = next((a.sheet for a in actions if a.sheet and a.kind != ActionKind.OTHER), None)
    sheet = sheet or default_sheet
    added = [s for s in after.sheets if s not in before.sheets]
    pair = _Pair(before, after)
    blocks: list[Json] = []
    notes: list[str] = []
    for index, action in enumerate(actions):
        match action.kind:
            case ActionKind.SELECT:
                following = actions[index + 1].kind if index + 1 < len(actions) else None
                if action.after_edit and following not in {ActionKind.RIBBON, ActionKind.DIALOG}:
                    continue  # ô Excel tự chọn sau Enter, không định dạng gì trên nó
                blocks.append(_range_block(new_id(), action.sheet, action.range or "", pair))
            case ActionKind.EDIT:
                _edit(blocks, action, formulas, pair, new_id)
            case ActionKind.RIBBON:
                command = COMMANDS.get(action.control or "")
                tab = action.tab or (command.tab if command else None)
                blocks.append(
                    {"id": new_id(), "kind": "ribbon", "control": action.control}
                    | ({"tab": tab} if tab else {})
                    | ({"label": command.label} if command and command.label != action.control else {})
                )
            case ActionKind.DIALOG:
                blocks.append(
                    {"id": new_id(), "kind": "dialog", "dialog": action.dialog}
                    | ({"tab": action.tab} if action.tab and not action.control else {})
                    | ({"control": action.control} if action.control else {})
                )
            case ActionKind.SHEET:
                if index == 0 and action.sheet == sheet:
                    continue  # Desktop tự nhắc mở trang tính của nhóm
                blocks.append({"id": new_id(), "kind": "sheet", "sheet": action.sheet})
            case ActionKind.ADD_SHEET:
                name = action.sheet if action.sheet in added else (added[0] if len(added) == 1 else None)
                if name is None:
                    notes.append(UNNAMED_SHEET)
                    continue
                blocks.append({"id": new_id(), "kind": "sheet", "sheet": name, "add": True})
            case _:
                notes.append(describe(action))
    # Công thức có trong thay đổi nhưng không thấy sự kiện nhập (dán bằng cách khác): vẫn dẫn ở cuối
    for formula in formulas:
        if not formula.used:
            blocks += formula.blocks
    # Điều kiện của phần gợi ý nằm ở Kiểm chứng và ở Red Flag giữa các vùng của nó
    checked = [b for item in suggestions.steps for b in item.step["blocks"] if b["kind"] in CHECK_BLOCKS]
    criteria = _dedupe(c for block in checked for c in block["criteria"])
    blocks, verify = _checkpoints(blocks, criteria, new_id)
    title, text = _texts(suggestions, actions)
    step: Json = {
        "id": step_id,
        "title": title,
        "blocks": [
            {"id": new_id(), "kind": "task", "text": text},
            *blocks,
            *([{"id": new_id(), "kind": "verify", "criteria": verify}] if verify else []),
        ],
    }
    feedback = {f["code"]: f for item in suggestions.steps for f in item.step.get("feedback", [])}
    if feedback:
        step["feedback"] = list(feedback.values())
    skipped = tuple(f"{item.change}: {item.reason}" for item in suggestions.skipped)
    return RecordedStep(step, sheet, skipped, tuple(notes), min(len(criteria), MAX_CRITERIA))


def _formulas(suggestions: StepSuggestions, new_id: Callable[[], str]) -> list[_Formula]:
    """Khối Nhập công thức (+ Sao chép) của phần gợi ý, theo vùng công thức trên trạng thái sau bước."""
    out: list[_Formula] = []
    for item in suggestions.steps:
        blocks = [b for b in item.step["blocks"] if b["kind"] in {"formula", "fill"}]
        formula = next((b for b in blocks if b["kind"] == "formula"), None)
        if formula is None:
            continue
        area = _area(formula["range"])
        fill = next((b for b in blocks if b["kind"] == "fill"), None)
        if area is None:
            continue
        if fill is not None and (rest := _area(fill["range"])) is not None:
            area = area.union(rest)
        out.append(_Formula(formula["sheet"], area, [{**b, "id": new_id()} for b in blocks]))
    return out


def _edit(
    blocks: list[Json], action: Action, formulas: list[_Formula], pair: _Pair, new_id: Callable[[], str]
) -> None:
    area = _area(action.range)
    if area is None:
        return
    formula = next((f for f in formulas if f.sheet == action.sheet and f.area.intersects(area)), None)
    last = blocks[-1] if blocks else None
    if formula is not None:
        # Chọn ô đầu, chọn vùng để kéo sao chép: khối công thức đã dẫn chọn đúng ô và vùng
        if last is not None and last["kind"] == "range" and _inside(last, formula.sheet, formula.area):
            blocks.pop()
        if not formula.used:
            blocks += formula.blocks
            formula.used = True
        return
    if last is not None and last["kind"] == "range" and last.get("sheet") == action.sheet:
        selected = _area(last["range"])
        if selected is not None and not selected.contains(area):
            # Chọn ô đầu rồi nhập liền các ô kế tiếp: dẫn chọn cả vùng nhập
            blocks[-1] = _range_block(last["id"], action.sheet, str(selected.union(area)), pair)
        return
    blocks.append(_range_block(new_id(), action.sheet, str(area), pair))


def _inside(block: Json, sheet: str, area: CellRange) -> bool:
    selected = _area(block["range"])
    return block.get("sheet") == sheet and selected is not None and area.contains(selected)


def _range_block(block_id: str, sheet: str | None, address: str, pair: _Pair) -> Json:
    area = _area(address)
    label = _column_label(pair.after, sheet, area, pair.before) if area is not None else ""
    return (
        {"id": block_id, "kind": "range"}
        | ({"sheet": sheet} if sheet else {})
        | {"range": address}
        | ({"label": label[:60]} if label else {})
    )


def _dedupe(checks: Iterable[Json]) -> list[Json]:
    seen: dict[str, Json] = {}
    for check in checks:
        seen.setdefault(json.dumps(check, sort_keys=True, ensure_ascii=False), check)
    return list(seen.values())


def _block_areas(block: Json) -> list[tuple[str | None, CellRange]]:
    if block["kind"] in {"range", "formula", "fill"}:
        area = _area(block.get("range"))
        return [(block.get("sheet"), area)] if area is not None else []
    return []


def _checkpoints(
    blocks: list[Json], criteria: list[Json], new_id: Callable[[], str]
) -> tuple[list[Json], list[Json]]:
    """Red Flag trước mỗi vùng chọn mới, kiểm các điều kiện nằm trên vùng làm trước đó (gia sư chỉ dẫn vùng
    sau khi vùng trước đã đạt); điều kiện còn lại vào khối Kiểm chứng."""
    pending = list(criteria)
    out: list[Json] = []
    areas: list[tuple[str | None, CellRange]] = []
    flags = 0
    for block in blocks:
        if block["kind"] in NEW_AREA_BLOCKS and areas and flags < MAX_CHECKPOINTS:
            done = [c for c in pending if _on(c, areas)]
            if done:
                pending = [c for c in pending if c not in done]
                names = ", ".join(str(area) for _, area in areas)
                out.append(
                    {
                        "id": new_id(),
                        "kind": "checkpoint",
                        "criteria": done[:MAX_CRITERIA],
                        "pass_message": f"Xong vùng {names}.",
                    }
                )
                flags += 1
                areas = []
        out.append(block)
        areas += _block_areas(block)
    return out, pending[:MAX_CRITERIA]


def _on(criterion: Json, areas: list[tuple[str | None, CellRange]]) -> bool:
    area = _area(criterion.get("range"))
    if area is None:
        return False
    return any(area.intersects(done) and (sheet in (None, criterion.get("sheet"))) for sheet, done in areas)


def _texts(suggestions: StepSuggestions, actions: list[Action]) -> tuple[str, str]:
    """Tên bước và lời yêu cầu: theo phần gợi ý từ thay đổi của bước (giảng viên sửa lại trên cửa sổ ghi)."""
    steps = [item.step for item in suggestions.steps]
    if not steps:
        guided = [describe(a) for a in actions if a.kind != ActionKind.OTHER]
        return DEFAULT_TITLE, (". ".join(guided) + ".") if guided else DEFAULT_TITLE + "."
    title = "; ".join(dict.fromkeys(step["title"] for step in steps))
    texts = [b["text"] for step in steps for b in step["blocks"] if b["kind"] == "task" and b.get("text")]
    return title[:120], " ".join(dict.fromkeys(texts)) or title
