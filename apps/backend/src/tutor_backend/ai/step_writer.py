"""AI viết lời cho quy trình gợi ý từ đề/đáp án (T5.5): tên bước, yêu cầu bước, gợi ý cấp 1–2.

Khung quy trình do phần gợi ý tất định dựng (`excel_core.authoring.suggest`): bước, vùng, khối thao tác và
điều kiện kiểm chứng đã thử đạt trên đáp án, chưa đạt trên đề. AI chỉ viết chữ: không thêm, bớt, đổi thứ tự
bước hay điều kiện, nên không bịa được nội dung chấm. Lời AI viết được kiểm trước khi dùng: đủ trường, không
quá dài, chỉ nhắc tới ô nằm trong vùng của bước. Trường không đạt thì giữ lời của phần gợi ý, ghi chú lý do.
"""

import copy
import json
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any

from excel_core.address import AddressError, parse_range

Json = dict[str, Any]

MAX_TITLE = 120  # steps[].title của lược đồ v1
MAX_TEXT = 600  # message và text của tài liệu soạn
STEPS_PER_CALL = 15  # mỗi lần gọi AI viết tối đa 15 bước (bài dài chia nhiều lần, kèm dàn ý cả bài)
MAX_PROMPT_TEXT = 3000  # đề bài giảng viên nhập
MAX_CRITERIA = 8  # số điều kiện tóm tắt cho AI mỗi bước
MAX_VALUE = 80  # độ dài giá trị trích trong tóm tắt điều kiện
MAX_CHANGES = 10  # số thay đổi đề → đáp án tóm tắt cho AI mỗi bước

TASK_NAMES = {
    "sheet": "thêm trang tính",
    "type": "định dạng kiểu dữ liệu",
    "data": "nhập dữ liệu",
    "formula": "nhập công thức",
    "sort": "sắp xếp",
    "format": "định dạng",
    "layout": "dòng/cột",
    "filter": "lọc",
    "chart": "biểu đồ",
    "page": "trang in",
}

# Địa chỉ ô (A1, $B$7, AA10) đứng riêng: không dính chữ/số trước sau
_ADDRESS = re.compile(r"(?<![A-Za-z0-9_À-ỹ])\$?([A-Z]{1,3})\$?([0-9]{1,7})(?![A-Za-z0-9_À-ỹ])")
_SPACES = re.compile(r"\s+")
_R1C1_NOTE = re.compile(r"\s*\(R1C1 .*\)$")  # phần chú thích R1C1 diff thêm sau công thức
_PAPER_SIZES = {"A3", "A4", "A5", "B4", "B5"}
_PAPER_WORDS = re.compile(r"(giấy|khổ)", re.IGNORECASE)

SYSTEM_PROMPT = "\n".join(
    [
        "Bạn là giảng viên tin học văn phòng, viết lời hướng dẫn thực hành Excel bằng tiếng Việt cho người"
        " học trưởng thành. Hệ thống đã dựng sẵn quy trình: mỗi bước có vùng ô, các thao tác và điều kiện"
        " chấm tự động. Bạn chỉ viết lại chữ cho từng bước, không đổi nội dung chấm.",
        "",
        "Với mỗi bước, trả về:",
        "- title: tên bước ngắn (tối đa 80 ký tự), nói rõ việc cần làm và đối tượng (vùng, phần của bảng),"
        " không đánh số, không trùng tên bước khác trong dan_y.",
        "- task: yêu cầu bước gửi cho học viên (1–3 câu): làm gì, ở vùng nào, cần đạt kết quả gì. Chỉ yêu cầu"
        " đúng những gì điều kiện chấm kiểm tra.",
        "- hint1: gợi ý cấp 1, gợi mở: nhắc mục đích hoặc khái niệm liên quan, chưa nói cách làm.",
        "- hint2: gợi ý cấp 2: chỉ ra công cụ cần dùng (thẻ Ribbon, nút, hộp thoại, tên hàm) nhưng không đưa"
        " đáp án cụ thể. Bước công thức: dựa vào công thức trong thay_doi để nói đúng cách tính (lấy ô nào,"
        " phép tính hay hàm gì), không chép nguyên công thức.",
        "",
        "Quy tắc:",
        "- Giữ nguyên id của từng bước, trả đủ mọi bước được giao, đúng thứ tự.",
        "- Chỉ nhắc tới ô, vùng có trong dữ liệu của bước đó (thao_tac, dieu_kien_cham, thay_doi); không bịa"
        " số liệu, tên trang tính hay yêu cầu mới.",
        "- thay_doi là các ô khác nhau giữa file đề và file đáp án của bước (trước → sau): dùng để hiểu học"
        " viên phải làm gì cụ thể.",
        "- Tên trang tính, tên cột, công thức, giá trị: chép đúng như dữ liệu.",
        '- Văn phong ngắn gọn, xưng "bạn", không dùng emoji, không dùng markdown.',
    ]
)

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
                "required": ["id", "title", "task", "hint1", "hint2"],
                "properties": {
                    "id": {"type": "string"},
                    "title": {"type": "string"},
                    "task": {"type": "string"},
                    "hint1": {"type": "string"},
                    "hint2": {"type": "string"},
                },
            },
        }
    },
}


@dataclass(frozen=True)
class DraftStep:
    """Một bước gợi ý từ đề/đáp án: trang tính (None = trang mặc định), loại việc, bước authoring/1, các thay
    đổi đề → đáp án mà bước phủ (`kind`, `range`, `before`, `after`)."""

    sheet: str | None
    task: str
    step: Json
    changes: Sequence[Json] = ()


@dataclass
class WriteReport:
    """Kết quả áp dụng lời AI: số bước đã viết lại, ghi chú (trường giữ lời cũ và lý do)."""

    written: int = 0
    notes: list[str] = field(default_factory=list)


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
            actions.append(f"nhập công thức {block.get('formula', '')} vào {block.get('range')}")
        elif kind == "fill":
            actions.append(f"sao chép công thức từ {block.get('from')} tới {block.get('range')}")
        elif kind == "ribbon":
            actions.append(f"bấm {block.get('label') or block.get('control')}")
        elif kind == "dialog":
            actions.append(
                f"trong hộp thoại {block.get('dialog')}: {block.get('control') or block.get('tab')}"
            )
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
    }


def _change(change: Json) -> str:
    """Một thay đổi đề → đáp án dạng chữ: "công thức B13:B15: trống → =B12+1" (bỏ chú thích R1C1)."""
    after = _R1C1_NOTE.sub("", str(change.get("after", "")))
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
                continue
            _put(step, key, text)
            changed = True
        report.written += changed
        out.append(DraftStep(item.sheet, item.task, step, item.changes))
    for step_id in written:
        report.notes.append(f"AI trả về bước {step_id} không có trong quy trình, bỏ qua.")
    return out, report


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
