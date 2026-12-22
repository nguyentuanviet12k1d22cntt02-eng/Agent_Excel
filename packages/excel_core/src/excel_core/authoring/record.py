"""Soạn bước bằng cách làm mẫu trên Excel (T6.13): Desktop ghi từng thao tác của giảng viên trên file đề, khi
giảng viên bấm "Ghi nhận bước" thì dựng thành một bước của tài liệu soạn (authoring/1).

Phần ở đây là logic thuần, không cần Excel:

- `add_action` gộp thao tác mới vào danh sách đang ghi theo cách người xem hiểu: bôi vùng nhiều lần chỉ giữ
  vùng cuối; ô tự nhảy sau Enter khi đang nhập không thành thao tác chọn; nhập liền nhiều ô gộp một vùng;
  bấm Cancel trong hộp thoại thì bỏ các thao tác trong hộp thoại đó.
- `build_steps` dựng bước: thao tác → khối (chọn vùng, nút Ribbon, hộp thoại, trang tính); công thức lấy từ
  trạng thái sau bước (nhập ở ô đầu, sao chép khi cả vùng cùng công thức R1C1) như phần gợi ý từ đề/đáp án;
  điều kiện chấm và phản hồi theo mã lỗi lấy từ `suggest_steps(trước bước, sau bước)` — đạt trên trạng thái
  sau bước, chưa đạt trên trạng thái trước; giữa hai vùng có Red Flag kiểm vùng trước.
"""

import json
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field, replace
from enum import StrEnum
from typing import Any

from excel_core.address import AddressError, CellRange, parse_range
from excel_core.authoring.compile import MAX_CHECKPOINTS, call_text
from excel_core.authoring.suggest import StepSuggestions, _column_label, suggest_steps
from excel_core.checks import codes_for
from excel_core.checks.border import STYLE_FAMILIES, border_edges
from excel_core.dialog_catalog import dialog_catalog, dialog_instruction
from excel_core.ribbon_catalog import COMMANDS
from excel_core.script.cross_reference import COMMAND_ONLY_CHECKS
from excel_core.snapshot import SheetSnapshot, WorkbookSnapshot

type Json = dict[str, Any]

MAX_CRITERIA = 40
CHECK_BLOCKS = {"verify", "checkpoint"}
# Khối bắt đầu bằng việc chọn vùng, ô mới: trước nó là Red Flag kiểm vùng làm trước đó
NEW_AREA_BLOCKS = {"range", "formula"}
CLICK_BLOCKS = {"ribbon", "dialog"}
ACTIONS_DONE = "actions_done"
TYPED = "_typed"  # khối Chọn vùng của vùng vừa gõ dữ liệu (dấu tạm khi dựng, bỏ trước khi trả về)
# Điều kiện do gõ dữ liệu, công thức làm ra (còn lại là định dạng, cấu trúc: do bấm công cụ)
TYPED_CHECKS = frozenset(
    {
        "value_equals",
        "value_type",
        "is_formula",
        "formula_uses_function",
        "formula_consistent",
        "formula_matches_r1c1",
        "formula_arguments",
    }
)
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
            return f"Điểm kiểm tra: kiểm {len(block.get('criteria', []))} điều kiện của vùng vừa làm"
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


def build_steps(
    actions: Iterable[Action],
    before: WorkbookSnapshot,
    after: WorkbookSnapshot,
    *,
    new_step_id: Callable[[], str],
    new_id: Callable[[], str],
    default_sheet: str,
) -> list[RecordedStep]:
    """Dựng bước từ thao tác đã ghi và trạng thái file trước, sau lần ghi nhận. Thêm trang tính rồi làm trên
    trang mới thành hai bước (như phần gợi ý): bước thêm trang thuộc nhóm trang mặc định, bước sau thuộc nhóm
    trang mới — nhóm của bước phải là trang tính của vùng làm bài."""
    suggestions = suggest_steps(before, after)
    added = [s for s in after.sheets if s not in before.sheets]
    actions = _normalized([_renamed(a, after, added) for a in actions])
    pair = _Pair(before, after)
    formulas = _formulas(suggestions, new_id)
    parts = [_Part(chunk) for chunk in _split(actions)] or [_Part([])]
    for part in parts:
        part.sheet = part.target_sheet() or default_sheet
        part.blocks, part.notes = _blocks(part, formulas, pair, new_id)
    # Công thức có trong thay đổi nhưng không thấy sự kiện nhập (dán bằng cách khác): vẫn dẫn ở cuối
    parts[-1].blocks += [b for f in formulas if not f.used for b in f.blocks]
    for part in parts:
        part.segments = _segments(part.blocks)
    # Điều kiện của phần gợi ý nằm ở Kiểm chứng và ở Red Flag giữa các vùng của nó
    checked = [b for item in suggestions.steps for b in item.step["blocks"] if b["kind"] in CHECK_BLOCKS]
    criteria = _dedupe(c for block in checked for c in block["criteria"])
    segments = [segment for part in parts for segment in part.segments]
    for criterion in criteria:
        owner = _owner(criterion, segments)
        (owner or parts[-1].tail()).criteria.append(criterion)
    for part in parts:
        # Bấm ra một ô sau khi làm xong (không làm gì trên đó): không dẫn học viên chọn ô đó
        while len(part.segments) > 1 and _idle(part.segments[-1]):
            part.segments.pop()
    skipped = tuple(f"{item.change}: {item.reason}" for item in suggestions.skipped)
    out: list[RecordedStep] = []
    for part in parts:
        own = _OwnCriteria(after, part.sheet)
        for segment in part.segments:
            segment.criteria = own.detach(segment.criteria)
        blocks, verify, notes = _gate(part.segments, new_id)
        if not any(b["kind"] in NEW_AREA_BLOCKS for b in blocks):
            # Bước chỉ thêm trang tính: như phần gợi ý, A1 chỉ là vùng mục tiêu bắt buộc, không vào luồng dẫn
            blocks.insert(0, {"id": new_id(), "kind": "range", "range": "A1", "in_guide": False})
        blocks = [{k: v for k, v in b.items() if k != TYPED} for b in blocks]
        mine = [c for b in blocks if b["kind"] in CHECK_BLOCKS for c in b["criteria"]] + verify
        related = [item.step for item in suggestions.steps if _shares(item.step, own.originals)]
        title, text = _texts(related, part.actions)
        text = text.replace(" như đáp án", "")  # điều kiện theo trạng thái làm mẫu, không theo file đáp án
        step: Json = {
            "id": new_step_id(),
            "title": title,
            "blocks": [
                {"id": new_id(), "kind": "task", "text": text},
                *blocks,
                *([{"id": new_id(), "kind": "verify", "criteria": verify[:MAX_CRITERIA]}] if verify else []),
            ],
        }
        # Phản hồi theo mã lỗi chỉ cho điều kiện còn giữ (điều kiện định dạng đã thay bằng "làm đủ chuỗi")
        codes = {code for c in mine for code in codes_for(c["type"])}
        feedback = {
            f["code"]: f for step_json in related for f in step_json.get("feedback", []) if f["code"] in codes
        }
        if feedback:
            step["feedback"] = list(feedback.values())
        last = part is parts[-1]
        out.append(
            RecordedStep(
                step,
                part.sheet,
                skipped if last else (),
                tuple(part.notes + notes + own.notes),
                min(len(mine), MAX_CRITERIA),
            )
        )
    return out


def _idle(segment: _Segment) -> bool:
    return not segment.criteria and all(b["kind"] == "range" for b in segment.blocks)


LITERAL_CELLS = 12  # vùng giá trị khác nhau: ghi sẵn từng ô tới chừng này ô
LITERAL_TYPES = (str, bool, int, float)


class _OwnCriteria:
    """Điều kiện so với file đáp án của bài (viền giống đáp án, giá trị lấy từ đáp án) → điều kiện ghi sẵn
    theo trạng thái vừa làm mẫu. Phần gợi ý coi trạng thái sau bước là đáp án, nhưng khi chấm, gia sư so với
    file đáp án đã tải lên của bài; file đó có thể không có phần giảng viên vừa làm mẫu (trang mới, bảng mới),
    và giảng viên không phải làm giống hệt file đáp án."""

    def __init__(self, after: WorkbookSnapshot, sheet: str) -> None:
        self.after, self.sheet = after, sheet
        self.notes: list[str] = []
        self.originals: list[Json] = []

    def detach(self, criteria: list[Json]) -> list[Json]:
        self.originals += criteria
        return _dedupe(c for criterion in criteria for c in self._one(criterion))

    def _one(self, criterion: Json) -> list[Json]:
        sheet = self.after.sheets.get(criterion.get("sheet") or self.sheet)
        area = _area(criterion.get("range"))
        if sheet is None or area is None:
            return [criterion]
        if criterion.get("type") == "border" and criterion.get("match_solution"):
            return self._border(criterion, sheet, area)
        expected = criterion.get("expected")
        if (
            criterion.get("type") == "value_equals"
            and isinstance(expected, dict)
            and expected["from"] == "solution"
        ):
            return self._values(criterion, sheet, area)
        return [criterion]

    def _border(self, criterion: Json, sheet: SheetSnapshot, area: CellRange) -> list[Json]:
        base = {k: v for k, v in criterion.items() if k not in {"match_solution", "sides", "style"}}
        found: dict[str, str] = {}  # cạnh → kiểu nét ("any" khi lẫn nhiều kiểu)
        partial: list[str] = []
        for side, parts in SIDE_PARTS.items():
            styles = list(border_edges(sheet, area, [side]).values())
            if not styles or all(style is None for style in styles):
                continue
            if all(style is not None for style in styles):
                found[side] = _family(styles)
                continue
            # Chỉ có một phần (viền đôi cạnh dưới dòng tiêu đề, đường kẻ ngang giữa các dòng): đặt điều kiện
            # cho từng cạnh có đủ nét, không bỏ cả viền
            for part in parts:
                part_styles = list(border_edges(sheet, area, [part]).values())
                if part_styles and all(style is not None for style in part_styles):
                    found[part] = _family(part_styles)
                elif any(style is not None for style in part_styles):
                    partial.append(SIDE_NAMES[part])
        if partial:
            self.notes.append(
                f"Viền {area}: {', '.join(partial)} chỉ có ở một phần cạnh nên chưa đặt điều kiện cho phần đó"
                " (soạn tay trên Web nếu cần)."
            )
        if len(set(found.values())) == 1:
            style = next(iter(found.values()))
            return [{**base, "sides": list(found), **({"style": style} if style != "any" else {})}]
        return [
            {**base, "sides": [side], **({"style": style} if style != "any" else {})}
            for side, style in found.items()
        ]

    def _values(self, criterion: Json, sheet: SheetSnapshot, area: CellRange) -> list[Json]:
        cells = [(address, sheet.cell(address).value) for address in area.cells()]
        values = [value for _, value in cells]
        literal = all(isinstance(value, LITERAL_TYPES) for value in values)
        if literal and len({json.dumps(value) for value in values}) == 1:
            return [{**criterion, "expected": {"from": "literal", "value": values[0]}}]
        filled = [(address, value) for address, value in cells if value is not None]
        if all(isinstance(value, LITERAL_TYPES) for _, value in filled) and 0 < len(filled) <= LITERAL_CELLS:
            return [
                {**criterion, "range": address, "expected": {"from": "literal", "value": value}}
                for address, value in filled
            ]
        if filled:
            self.notes.append(
                f"Giá trị vùng {area}: nhiều ô khác nhau nên chưa kiểm giá trị từng ô (công thức vẫn được"
                " kiểm); soạn tay trên Web nếu cần."
            )
        return []


SIDE_PARTS = {
    "outline": ("top", "bottom", "left", "right"),
    "inside": ("inside_horizontal", "inside_vertical"),
}
SIDE_NAMES = {
    "top": "cạnh trên",
    "bottom": "cạnh dưới",
    "left": "cạnh trái",
    "right": "cạnh phải",
    "inside_horizontal": "đường kẻ ngang bên trong",
    "inside_vertical": "đường kẻ dọc bên trong",
}


def _family(styles: list[str | None]) -> str:
    """Kiểu nét chung của các cạnh ("any" khi lẫn nhiều kiểu)."""
    families = {_style_family(style) for style in styles if style}
    return families.pop() if len(families) == 1 else "any"


def _style_family(style: str) -> str:
    return next((family for family, members in STYLE_FAMILIES.items() if style in members), "any")


def _renamed(action: Action, after: WorkbookSnapshot, added: list[str]) -> Action:
    """Trang vừa thêm mang tên tạm (Sheet1) tới khi đổi tên: thao tác trên tên tạm là trên trang mới."""
    if action.sheet and action.sheet not in after.sheets and len(added) == 1:
        return replace(action, sheet=added[0])
    return action


def _normalized(actions: list[Action]) -> list[Action]:
    """Sau khi đổi tên tạm: bỏ lần mở trang đang ở sẵn (đổi tên trang phát lại sự kiện mở trang) rồi gộp lại
    như lúc ghi, để ô A1 Excel tự chọn trên trang mới không thành một vùng phải dẫn."""
    out: list[Action] = []
    current: str | None = None
    for action in actions:
        if action.kind == ActionKind.SHEET and action.sheet == current:
            continue
        current = action.sheet or current
        out = add_action(out, action)
    return out


WORK_KINDS = {ActionKind.RIBBON, ActionKind.DIALOG, ActionKind.EDIT}


def _split(actions: list[Action]) -> list[list[Action]]:
    """Tách ở mỗi lần thêm trang tính; đoạn chỉ có chọn vùng, chuyển trang (không làm gì) thì bỏ."""
    parts: list[list[Action]] = []
    current: list[Action] = []
    for action in actions:
        if action.kind == ActionKind.ADD_SHEET:
            if any(a.kind in WORK_KINDS for a in current):
                parts.append(current)
            parts.append([action])
            current = []
        else:
            current.append(action)
    if current and (not parts or any(a.kind in WORK_KINDS or a.kind == ActionKind.SELECT for a in current)):
        parts.append(current)
    return parts


@dataclass
class _Segment:
    """Một đoạn của luồng: bắt đầu bằng chọn vùng (hoặc mở trang tính), các thao tác làm trên vùng đó."""

    blocks: list[Json] = field(default_factory=list)
    criteria: list[Json] = field(default_factory=list)

    def areas(self) -> list[tuple[str | None, CellRange]]:
        return [area for block in self.blocks for area in _block_areas(block)]

    def added(self) -> set[str]:
        return {b["sheet"] for b in self.blocks if b["kind"] == "sheet" and b.get("add")}

    def acts(self) -> bool:
        """Có thao tác dẫn ngoài chọn vùng (bấm nút, hộp thoại, nhập công thức, thêm trang)."""
        return any(b["kind"] not in {"range"} for b in self.blocks)

    def clicks(self) -> bool:
        """Có bấm công cụ (nút Ribbon, mục menu, điều khiển hộp thoại): đoạn đạt khi làm đủ chuỗi thao tác."""
        return any(b["kind"] in CLICK_BLOCKS for b in self.blocks)

    def typed(self) -> bool:
        """Có gõ dữ liệu hoặc công thức (làm ra điều kiện giá trị, công thức)."""
        return any(b.get(TYPED) or b["kind"] in {"formula", "fill"} for b in self.blocks)


@dataclass
class _Part:
    actions: list[Action]
    sheet: str = ""
    blocks: list[Json] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    segments: list[_Segment] = field(default_factory=list)

    def target_sheet(self) -> str | None:
        return next((a.sheet for a in self.actions if a.kind in {ActionKind.SELECT, ActionKind.EDIT}), None)

    def tail(self) -> _Segment:
        if not self.segments:
            self.segments.append(_Segment())
        return self.segments[-1]


def _blocks(
    part: _Part, formulas: list[_Formula], pair: _Pair, new_id: Callable[[], str]
) -> tuple[list[Json], list[str]]:
    actions = part.actions
    blocks: list[Json] = []
    notes: list[str] = []
    added = [s for s in pair.after.sheets if s not in pair.before.sheets]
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
                if not blocks and action.sheet == part.sheet:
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
    return blocks, notes


def _segments(blocks: list[Json]) -> list[_Segment]:
    """Đoạn mới ở mỗi lần chọn vùng, ô công thức, mở trang tính; chọn vùng ngay sau mở trang tính thì cùng
    đoạn (gia sư mở trang rồi chọn vùng trên trang đó)."""
    segments: list[_Segment] = []
    for block in blocks:
        current = segments[-1] if segments else None
        opened_sheet = current is not None and all(
            b["kind"] == "sheet" and not b.get("add") for b in current.blocks
        )
        starts = (
            block["kind"] == "sheet"
            and not block.get("add")
            or (block["kind"] in NEW_AREA_BLOCKS and not opened_sheet)
        )
        if current is None or (starts and current.blocks):
            segments.append(_Segment())
        segments[-1].blocks.append(block)
    return segments


def _owner(criterion: Json, segments: list[_Segment]) -> _Segment | None:
    """Đoạn làm ra điều kiện: đoạn cuối có vùng chứa trọn vùng của điều kiện, không có thì đoạn cuối có vùng
    giao với nó; điều kiện trang tính tồn tại thuộc đoạn thêm trang đó."""
    if criterion.get("type") == "sheet_exists":
        return next((s for s in reversed(segments) if criterion.get("sheet") in s.added()), None)
    area = _area(criterion.get("range"))
    if area is None:
        return None
    sheet = criterion.get("sheet")

    def covers(segment: _Segment, test: Callable[[CellRange], bool]) -> bool:
        return any(s in (None, sheet) and test(a) for s, a in segment.areas())

    # Điều kiện giá trị, công thức do đoạn gõ làm ra; điều kiện định dạng do đoạn bấm công cụ làm ra (chọn lại
    # cùng vùng để căn lề sau khi tô nền không làm điều kiện nền rơi sang đoạn căn lề)
    makers = [s for s in segments if (s.typed() if criterion.get("type") in TYPED_CHECKS else s.clicks())]
    for pool in (makers, segments):
        contains = [s for s in pool if covers(s, lambda a: a.contains(area))]
        if contains:
            return contains[-1]
        meets = [s for s in pool if covers(s, lambda a: a.intersects(area))]
        if meets:
            return meets[-1]
    return None


def _gate(segments: list[_Segment], new_id: Callable[[], str]) -> tuple[list[Json], list[Json], list[str]]:
    """Red Flag trước mỗi đoạn mới (gia sư chỉ dẫn vùng mới khi đoạn trước đã xong):

    - đoạn có bấm công cụ: cờ "đã làm đủ chuỗi thao tác" — học viên chọn đúng vùng, bấm đúng công cụ theo đúng
      thứ tự đã ghi là đạt, không so kết quả định dạng với file (giữ điều kiện giá trị nếu đoạn có gõ);
    - đoạn chỉ gõ dữ liệu, công thức: cờ kiểm giá trị, công thức vừa gõ;
    - đoạn không làm gì kiểm được (chỉ chọn vùng, chèn hình): từ đó trở đi chỉ khoanh vùng, không dẫn.

    Cuối bước: Kiểm chứng "đã làm đủ cả chuỗi" (bước có bấm công cụ) và điều kiện còn lại của đoạn cuối."""
    out: list[Json] = []
    verify: list[Json] = []
    notes: list[str] = []
    guided = True
    flags = 0
    for index, segment in enumerate(segments):
        if index and guided:
            previous = segments[index - 1]
            criteria = _segment_checks(previous)
            gate = criteria and flags < MAX_CHECKPOINTS and (previous.clicks() or _can_gate(previous))
            if gate:
                names = ", ".join(str(area) for _, area in previous.areas()) or "vừa làm"
                out.append(
                    {
                        "id": new_id(),
                        "kind": "checkpoint",
                        "criteria": criteria[:MAX_CRITERIA],
                        "pass_message": f"Xong {names if names == 'vừa làm' else 'vùng ' + names}.",
                    }
                )
                flags += 1
            else:
                guided = False
                verify += previous.criteria
                where = next((b["range"] for b in segment.blocks if b["kind"] == "range"), "")
                notes.append(
                    f"Từ {('vùng ' + where) if where else 'đây'} trở đi chỉ khoanh vùng, không dẫn: thao tác"
                    " ngay trước đó không đổi gì trên file nên không đặt được Điểm kiểm tra. Muốn dẫn thì ghi"
                    " phần đó thành bước riêng."
                )
        elif index:
            verify += segments[index - 1].criteria
        out += segment.blocks if guided else _unguided(segment.blocks)
    if segments:
        last = segments[-1]
        verify += [c for c in _segment_checks(last) if c["type"] != ACTIONS_DONE] if guided else last.criteria
    if any(segment.clicks() for segment in segments) and any(
        b["kind"] in CLICK_BLOCKS and b.get("in_guide", True) for b in out
    ):
        verify.append({"type": ACTIONS_DONE})
    return out, _dedupe(verify), notes


def _segment_checks(segment: _Segment) -> list[Json]:
    """Điều kiện cờ của đoạn: đoạn bấm công cụ thì "đã làm đủ chuỗi" thay cho điều kiện định dạng."""
    if not segment.clicks():
        return segment.criteria
    return [{"type": ACTIONS_DONE}, *(c for c in segment.criteria if c["type"] in TYPED_CHECKS)]


def _can_gate(segment: _Segment) -> bool:
    """Cờ đặt ngay sau chọn vùng chỉ kiểm được điều kiện không cần bấm lệnh (gộp ô, căn lề, viền, nền)."""
    return segment.acts() or not any(c["type"] in COMMAND_ONLY_CHECKS for c in segment.criteria)


def _unguided(blocks: list[Json]) -> list[Json]:
    """Khối của đoạn không dẫn được: vùng, nút chỉ vào vùng mục tiêu; hộp thoại, mở trang tính thì bỏ."""
    out: list[Json] = []
    for block in blocks:
        if block["kind"] in {"range", "ribbon"}:
            out.append({**block, "in_guide": False})
        elif block["kind"] in {"formula", "fill"}:
            out.append(block)
    return out


def _shares(step: Json, criteria: list[Json]) -> bool:
    keys = {json.dumps(c, sort_keys=True, ensure_ascii=False) for c in criteria}
    return any(
        json.dumps(c, sort_keys=True, ensure_ascii=False) in keys
        for b in step["blocks"]
        if b["kind"] in CHECK_BLOCKS
        for c in b["criteria"]
    )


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
    merged = _merged_area(pair.after, action.sheet, area)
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
        if selected is not None and not selected.contains(merged):
            # Chọn ô đầu rồi nhập liền các ô kế tiếp: dẫn chọn cả vùng nhập
            blocks[-1] = _range_block(last["id"], action.sheet, str(selected.union(merged)), pair)
        blocks[-1][TYPED] = True
        return
    block = _range_block(new_id(), action.sheet, str(merged), pair)
    if merged != area:
        # Gõ vào ô đã gộp (gộp xong gõ luôn, không bấm lại ô): Excel chỉ báo ô đầu (B6), nhưng bấm vào ô gộp
        # thì vùng chọn là cả vùng gộp (B6:H6) — dẫn chọn đúng ô gộp, không dẫn chọn B6
        block["instruction"] = f"Chọn ô đã gộp {merged}."
    blocks.append({**block, TYPED: True})


def _merged_area(after: WorkbookSnapshot, sheet: str | None, area: CellRange) -> CellRange:
    """Vùng `area` nới ra phủ trọn các ô gộp nó chạm tới (trạng thái sau bước), như Excel nới vùng chọn."""
    snapshot = after.sheets.get(sheet or "")
    if snapshot is None:
        return area
    for address in snapshot.merged:
        merge = _area(address)
        if merge is not None and merge.intersects(area):
            area = area.union(merge)
    return area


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


def _texts(steps: list[Json], actions: list[Action]) -> tuple[str, str]:
    """Tên bước và lời yêu cầu: theo phần gợi ý từ thay đổi của bước (giảng viên sửa lại trên cửa sổ ghi)."""
    if not steps:
        guided = [describe(a) for a in actions if a.kind != ActionKind.OTHER]
        return DEFAULT_TITLE, (". ".join(guided) + ".") if guided else DEFAULT_TITLE + "."
    title = "; ".join(dict.fromkeys(step["title"] for step in steps))
    texts = [b["text"] for step in steps for b in step["blocks"] if b["kind"] == "task" and b.get("text")]
    return title[:120], " ".join(dict.fromkeys(texts)) or title
