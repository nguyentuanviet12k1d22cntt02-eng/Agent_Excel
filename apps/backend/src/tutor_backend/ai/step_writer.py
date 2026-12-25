"""AI viết lời cho quy trình gợi ý từ đề/đáp án (T5.5): tên bước, yêu cầu bước, gợi ý cấp 1–2 và ý nghĩa
từng tham số của công thức (T7.7).

Khung quy trình do phần gợi ý tất định dựng (`excel_core.authoring.suggest`): bước, vùng, khối thao tác và
điều kiện kiểm chứng đã thử đạt trên đáp án, chưa đạt trên đề. AI chỉ viết chữ: không thêm, bớt, đổi thứ tự
bước hay điều kiện, nên không bịa được nội dung chấm. Lời AI viết được kiểm trước khi dùng: đủ trường, không
quá dài, chỉ nhắc tới ô nằm trong vùng của bước. Trường không đạt thì giữ lời của phần gợi ý, ghi chú lý do.

Bước công thức: Desktop tự dẫn từng phím lúc gõ (gõ =SUM(, bôi vùng, dấu phân cách, đóng ngoặc, Enter;
`excel_core.formula_steps`). AI được xem đúng các bước gõ đó và mô tả tham số của hàm trong danh mục,
rồi viết ý nghĩa từng tham số trong bảng (`argument_notes` của khối công thức). Desktop ghép lời đó vào
bước nhỏ gõ tham số ("Bấm vào ô B2 — mã hàng cần tra"). Yêu cầu bước nói cần tính gì, không liệt kê phím.
"""

import copy
import json
import logging
import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any

from excel_core.address import AddressError, parse_range
from excel_core.authoring.compile import call_text
from excel_core.formula_steps import formula_arguments, formula_functions, formula_parts, same_argument
from excel_core.function_catalog import function_catalog
from tutor_backend.ai.llm_client import LLMClient, LLMOutputError, LLMTruncatedError
from tutor_backend.ai.prompts import load_prompt

Json = dict[str, Any]

logger = logging.getLogger(__name__)

ATTEMPTS = 2  # AI trả lời hỏng (không phải JSON, bị cắt) thì gọi lại một lần
MAX_TITLE = 120  # steps[].title của lược đồ v1
MAX_TEXT = 600  # message và text của tài liệu soạn
STEPS_PER_CALL = 15  # mỗi lần gọi AI viết tối đa 15 bước (bài dài chia nhiều lần, kèm dàn ý cả bài)
MAX_PROMPT_TEXT = 3000  # đề bài giảng viên nhập
MAX_CRITERIA = 8  # số điều kiện tóm tắt cho AI mỗi bước
MAX_VALUE = 80  # độ dài giá trị trích trong tóm tắt điều kiện
MAX_CHANGES = 10  # số thay đổi đề → đáp án tóm tắt cho AI mỗi bước
MAX_NOTE = 100  # ý nghĩa một tham số (argument_notes, lược đồ cho tới 120)

TASK_NAMES = {
    "sheet": "thêm trang tính",
    "structure": "chèn, xóa dòng/cột",
    "type": "định dạng kiểu dữ liệu",
    "data": "nhập dữ liệu",
    "formula": "nhập công thức",
    "sort": "sắp xếp",
    "format": "định dạng",
    "layout": "dòng/cột",
    "filter": "lọc",
    "chart": "biểu đồ",
    "page": "trang in",
    "freeze": "cố định khung",
    "table": "bảng Table",
    "pivot": "PivotTable",
    "name": "tên vùng",
}

# Địa chỉ ô (A1, $B$7, AA10) đứng riêng: không dính chữ/số trước sau
_ADDRESS = re.compile(r"(?<![A-Za-z0-9_À-ỹ])\$?([A-Z]{1,3})\$?([0-9]{1,7})(?![A-Za-z0-9_À-ỹ])")
_SPACES = re.compile(r"\s+")
_R1C1_NOTE = re.compile(r"\s*\(R1C1 .*\)$")  # phần chú thích R1C1 diff thêm sau công thức
_PAPER_SIZES = {"A3", "A4", "A5", "B4", "B5"}
_PAPER_WORDS = re.compile(r"(giấy|khổ)", re.IGNORECASE)

SYSTEM_PROMPT = load_prompt("step_writer")

RESPONSE_SCHEMA: Json = {
    "type": "object",
    "additionalProperties": False,
    "required": ["steps"],
    "properties": {
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "title", "task", "hint1", "hint2", "arguments"],
                "properties": {
                    "id": {"type": "string"},
                    "title": {"type": "string"},
                    "task": {"type": "string"},
                    "hint1": {"type": "string"},
                    "hint2": {"type": "string"},
                    "arguments": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["argument", "meaning"],
                            "properties": {"argument": {"type": "string"}, "meaning": {"type": "string"}},
                        },
                    },
                },
            },
        }
    },
}


@dataclass(frozen=True)
class DraftStep:
    """Một bước gợi ý từ đề/đáp án: trang tính (None = trang mặc định), loại việc, bước authoring/1, các thay
    đổi đề → đáp án mà bước phủ (`kind`, `range`, `before`, `after`), câu đề, lỗi cần sửa và yêu cầu riêng."""

    sheet: str | None
    task: str
    step: Json
    changes: Sequence[Json] = ()
    sources: Sequence[str] = ()
    issues: Sequence[str] = ()
    request: str = ""


@dataclass
class WriteReport:
    """Kết quả áp dụng lời AI: số bước đã viết lại, ghi chú (trường giữ lời cũ và lý do)."""

    written: int = 0
    notes: list[str] = field(default_factory=list)
    kept: set[str] = field(default_factory=set)  # mã bước còn trường giữ lời gợi ý


@dataclass
class LessonWriting:
    """Lời AI viết cho cả bài: các bước đã áp lời, báo cáo và số đo của các lần gọi."""

    steps: list[DraftStep]
    report: WriteReport
    calls: int = 0
    duration_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0


def write_lesson(
    client: LLMClient,
    title: str,
    prompt_text: str | None,
    default_sheet: str,
    items: Sequence[DraftStep],
    *,
    on_chunk: Callable[[int, int], None] | None = None,
    full_outline: Sequence[DraftStep] | None = None,
) -> LessonWriting:
    """AI viết lời cho mọi bước của bài, bài dài chia nhiều lần gọi. Lỗi dịch vụ ném `LLMError`.

    Dùng chung cho Web (`services/ai_writing_service.py`) và bộ đo (`ai/evaluation.py`)."""
    result = LessonWriting([], WriteReport())
    waiting = list(chunks(items))
    while waiting:
        part = waiting.pop(0)
        if on_chunk is not None:
            on_chunk(len(result.steps), len(items))
        # Dàn ý dùng tên AI đã viết ở các lần gọi trước để phần sau không đặt trùng tên
        if full_outline is not None:
            updated = {step.step["id"]: step for step in result.steps}
            outline = [updated.get(step.step["id"], step) for step in full_outline]
        else:
            outline = result.steps + list(items[len(result.steps) :])
        prompt = user_prompt(title, prompt_text, default_sheet, outline, part)
        try:
            answer = _ask(client, prompt, result, splittable=len(part) > 1)
        except LLMTruncatedError:
            if len(part) == 1:
                raise
            half = (len(part) + 1) // 2
            waiting[:0] = [part[:half], part[half:]]
            continue
        steps, report = apply_writing(part, answer)
        result.steps += steps
        result.report.written += report.written
        result.report.notes += report.notes
        result.report.kept |= report.kept
    return result


def _ask(client: LLMClient, prompt: str, stats: LessonWriting, *, splittable: bool) -> object:
    """Hỏi AI, hỏng thì hỏi lại; câu trả lời bị cắt mà phần việc còn chia được thì để nơi gọi chia đôi."""
    for attempt in range(1, ATTEMPTS + 1):
        stats.calls += 1
        try:
            response = client.complete_json(SYSTEM_PROMPT, prompt, RESPONSE_SCHEMA, "step_writing")
        except LLMOutputError as exc:
            logger.warning("AI trả lời hỏng (lần %d): %s", attempt, exc)
            stats.duration_ms += exc.duration_ms
            stats.prompt_tokens += exc.prompt_tokens
            stats.completion_tokens += exc.completion_tokens
            if attempt == ATTEMPTS or (splittable and isinstance(exc, LLMTruncatedError)):
                raise
            continue
        stats.duration_ms += response.duration_ms
        stats.prompt_tokens += response.prompt_tokens
        stats.completion_tokens += response.completion_tokens
        return response.data
    raise AssertionError("không tới được")  # pragma: no cover


def chunks[T](items: Sequence[T], size: int = STEPS_PER_CALL) -> Iterator[Sequence[T]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def user_prompt(
    title: str,
    prompt_text: str | None,
    default_sheet: str,
    outline: Sequence[DraftStep],
    part: Sequence[DraftStep],
) -> str:
    """Lời nhắc một lần gọi: bài, đề bài, dàn ý cả bài (để lời các phần ăn khớp), các bước giao viết."""
    brief = {
        "bai": title,
        "de_bai": (prompt_text or "").strip()[:MAX_PROMPT_TEXT] or None,
        "dan_y": [f"{item.step['id']}: {item.step.get('title', '')}" for item in outline],
        "buoc_can_viet": [_brief(item, default_sheet) for item in part],
    }
    return (
        "Viết lại lời cho các bước trong buoc_can_viet (dan_y chỉ để biết mạch cả bài). Dữ liệu bài:\n"
        + json.dumps(brief, ensure_ascii=False, indent=1)
    )


def _brief(item: DraftStep, default_sheet: str) -> Json:
    blocks = item.step.get("blocks", [])
    actions = []
    criteria: list[Json] = []
    formulas: list[Json] = []
    task_text = ""
    for block in blocks:
        kind = block.get("kind")
        if kind == "task":
            task_text = block.get("text", "")
        elif kind == "verify" or kind == "checkpoint":
            criteria += block.get("criteria", [])
        elif kind == "range":
            label = block.get("label")
            actions.append(f"chọn vùng {block.get('range')}" + (f" ({label})" if label else ""))
        elif kind == "sheet":
            verb = "thêm trang tính mới" if block.get("add") else "mở trang tính"
            actions.append(f"{verb} {block.get('sheet')}")
        elif kind == "formula":
            formula = block_formula(block)
            actions.append(f"nhập công thức {formula} vào {block.get('range')}")
            if formula:
                formulas.append(_formula_brief(block, formula))
        elif kind == "fill":
            actions.append(f"sao chép công thức từ {block.get('from')} tới {block.get('range')}")
        elif kind == "ribbon":
            actions.append(f"bấm {block.get('label') or block.get('control')}")
        elif kind == "dialog":
            actions.append(
                f"trong hộp thoại {block.get('dialog')}: {block.get('control') or block.get('tab')}"
            )
    request_text = item.request.strip()
    return {
        "id": item.step["id"],
        "trang_tinh": item.sheet or default_sheet,
        "loai_viec": TASK_NAMES.get(item.task, item.task),
        "ten_hien_tai": item.step.get("title", ""),
        "yeu_cau_hien_tai": task_text,
        "thao_tac": actions,
        "dieu_kien_cham": [_criterion(check) for check in criteria[:MAX_CRITERIA]],
        **({"so_dieu_kien_khac": len(criteria) - MAX_CRITERIA} if len(criteria) > MAX_CRITERIA else {}),
        "thay_doi": [_change(change) for change in item.changes[:MAX_CHANGES]],
        **({"so_thay_doi_khac": len(item.changes) - MAX_CHANGES} if len(item.changes) > MAX_CHANGES else {}),
        **({"cau_de": list(item.sources)} if item.sources else {}),
        **({"loi_can_sua": list(item.issues)} if item.issues else {}),
        **({"yeu_cau_giang_vien": request_text} if request_text else {}),
        **({"cong_thuc": formulas} if formulas else {}),
    }


def block_formula(block: Json) -> str:
    """Công thức của khối Nhập công thức (cú pháp tiếng Anh): nguyên văn `formula` hay dựng từ hàm."""
    if block.get("function"):
        call = call_text({"function": block["function"], "arguments": block.get("arguments", [])})
        return f"={call}" if call else ""
    raw = str(block.get("formula") or "")
    return raw if not raw or raw.startswith("=") else f"={raw}"


def _formula_brief(block: Json, formula: str) -> Json:
    """Công thức cho AI: mẫu, các bước gõ Desktop sẽ dẫn, mô tả hàm và tham số trong danh mục, các tham số
    cần giải thích kèm ý nghĩa hiện có (tên cột theo tiêu đề)."""
    catalog = function_catalog()
    functions = []
    for name in formula_functions(formula):
        info = catalog.get(name)
        if info is None:
            functions.append(name)
            continue
        parameters = "; ".join(
            f"{p.name}{' (không bắt buộc)' if p.optional else ''}: {p.description}" for p in info.parameters
        )
        functions.append(f"{info.syntax}: {info.description} Tham số: {parameters}")
    notes = block.get("argument_notes") or {}
    target = str(block.get("range") or "A1")
    return {
        "o_nhan": target,
        "mau": formula,
        "ham": functions,
        "cac_buoc_go": [part.text for part in formula_parts(formula, target)],
        "tham_so": [
            {"tham_so": argument, **({"y_nghia_hien_tai": notes[argument]} if argument in notes else {})}
            for argument in formula_arguments(formula)
        ],
    }


def strip_r1c1(text: str) -> str:
    """Bỏ phần chú thích R1C1 do diff thêm sau công thức."""
    return _R1C1_NOTE.sub("", text)


def _change(change: Json) -> str:
    """Một thay đổi đề → đáp án dạng chữ: "công thức B13:B15: trống → =B12+1" (bỏ chú thích R1C1)."""
    after = strip_r1c1(str(change.get("after", "")))
    before = str(change.get("before", ""))
    where = f" {change['range']}" if change.get("range") else ""
    return f"{change.get('kind')}{where}: {_cut(before)} → {_cut(after)}"


def _cut(text: str) -> str:
    return text if len(text) <= MAX_VALUE else text[:MAX_VALUE] + "…"


def _criterion(check: Json) -> Json:
    """Điều kiện rút gọn: loại và các tham số chính, giá trị dài thì cắt."""
    out: Json = {}
    for key, value in check.items():
        if key in {"id", "description"}:
            continue
        if isinstance(value, str) and len(value) > MAX_VALUE:
            value = value[:MAX_VALUE] + "…"
        out[key] = value
    return out


def apply_writing(items: Sequence[DraftStep], answer: Any) -> tuple[list[DraftStep], WriteReport]:
    """Áp lời AI vào bản sao các bước. Bước hay trường không dùng được thì giữ nguyên và ghi chú."""
    report = WriteReport()
    written = _answers(answer, report)
    out = []
    for item in items:
        step_id = item.step["id"]
        entry = written.pop(step_id, None)
        if entry is None:
            report.notes.append(f"{_name(item)}: AI không viết bước này, giữ lời gợi ý.")
            report.kept.add(step_id)
            out.append(item)
            continue
        step = copy.deepcopy(item.step)
        allowed = list(_areas([item.step, [_change(change) for change in item.changes]]))
        changed = False
        for key, limit in (
            ("title", MAX_TITLE),
            ("task", MAX_TEXT),
            ("hint1", MAX_TEXT),
            ("hint2", MAX_TEXT),
        ):
            text, problem = _checked(entry.get(key), limit, allowed)
            if problem:
                report.notes.append(f"{_name(item)}: {_FIELD_NAMES[key]} {problem}, giữ lời gợi ý.")
                report.kept.add(step_id)
                continue
            _put(step, key, text)
            changed = True
        changed |= _apply_notes(item, step, entry.get("arguments"), allowed, report)
        report.written += changed
        out.append(DraftStep(item.sheet, item.task, step, item.changes, item.sources))
    for step_id in written:
        report.notes.append(f"AI trả về bước {step_id} không có trong quy trình, bỏ qua.")
    return out, report


def _apply_notes(item: DraftStep, step: Json, answer: Any, allowed: list[Any], report: WriteReport) -> bool:
    """Ý nghĩa tham số AI viết vào `argument_notes` của khối công thức có tham số đó (khóa viết như trong công
    thức). Tham số không có trong công thức, lời trống, quá dài hay nhắc ô ngoài bước thì bỏ, ghi chú."""
    blocks = [
        (block, formula_arguments(block_formula(block)))
        for block in step.get("blocks", [])
        if block.get("kind") == "formula"
    ]
    changed = False
    for entry in answer if isinstance(answer, list) else []:
        argument = entry.get("argument") if isinstance(entry, dict) else None
        if not isinstance(argument, str) or not argument.strip():
            continue
        targets = [
            (block, found)
            for block, arguments in blocks
            for found in arguments
            if same_argument(found, argument)
        ]
        if not targets:
            report.notes.append(f"{_name(item)}: tham số {argument} không có trong công thức, bỏ qua.")
            continue
        text, problem = _checked(entry.get("meaning"), MAX_NOTE, allowed)
        if problem:
            report.notes.append(f"{_name(item)}: ý nghĩa tham số {argument} {problem}, giữ lời gợi ý.")
            continue
        for block, found in targets:
            block.setdefault("argument_notes", {})[found] = text
        changed = True
    return changed


_FIELD_NAMES = {"title": "tên bước", "task": "yêu cầu bước", "hint1": "gợi ý cấp 1", "hint2": "gợi ý cấp 2"}


def _name(item: DraftStep) -> str:
    return f"Bước “{item.step.get('title', item.step['id'])}”"


def _answers(answer: Any, report: WriteReport) -> dict[str, Json]:
    steps = answer.get("steps") if isinstance(answer, dict) else None
    if not isinstance(steps, list):
        report.notes.append("AI trả lời không có danh sách bước.")
        return {}
    found: dict[str, Json] = {}
    for entry in steps:
        if isinstance(entry, dict) and isinstance(entry.get("id"), str):
            found.setdefault(entry["id"], entry)
    return found


def _checked(value: Any, limit: int, allowed: list[Any]) -> tuple[str, str | None]:
    if not isinstance(value, str):
        return "", "thiếu"
    text = _SPACES.sub(" ", value).strip()
    if not text:
        return "", "trống"
    if len(text) > limit:
        return "", f"dài quá {limit} ký tự"
    outside = [match.group(0) for match in _ADDRESS.finditer(text) if not _inside(match, allowed)]
    if outside:
        return "", f"nhắc tới ô ngoài vùng của bước ({', '.join(dict.fromkeys(outside))})"
    return text, None


def _inside(match: re.Match[str], allowed: list[Any]) -> bool:
    if match.group(0) in _PAPER_SIZES and _PAPER_WORDS.search(
        match.string[max(0, match.start() - 12) : match.start()]
    ):
        return True  # "khổ giấy A4": tên khổ giấy, không phải ô
    try:
        cell = parse_range(f"{match.group(1)}{match.group(2)}")
    except AddressError:
        return True  # không phải địa chỉ ô (ví dụ chữ in hoa kèm số quá lớn)
    return any(
        area.min_col <= cell.min_col <= area.max_col and area.min_row <= cell.min_row <= area.max_row
        for area in allowed
    )


def _areas(value: Any) -> Iterable[Any]:
    """Mọi vùng ô nhắc tới trong bước (vùng làm bài, điều kiện, công thức): AI chỉ được nhắc tới các ô này."""
    if isinstance(value, dict):
        for child in value.values():
            yield from _areas(child)
    elif isinstance(value, list):
        for child in value:
            yield from _areas(child)
    elif isinstance(value, str):
        for piece in re.findall(r"\$?[A-Z]{1,3}\$?[0-9]{1,7}(?::\$?[A-Z]{1,3}\$?[0-9]{1,7})?", value):
            try:
                yield parse_range(piece.replace("$", ""))
            except AddressError:
                continue


def _put(step: Json, key: str, text: str) -> None:
    if key == "title":
        step["title"] = text
        return
    if key == "task":
        task = next((block for block in step.get("blocks", []) if block.get("kind") == "task"), None)
        if task is not None:
            task["text"] = text
        return
    level = "1" if key == "hint1" else "2"
    hints = step.setdefault("hints", {})
    hints[level] = {**hints.get(level, {}), "text": text}
