"""Gom chữ của file đề bài thành danh sách câu có mã ổn định (`d1`, `d2`…) để AI lập dàn ý.

Chỉ đọc file đề (không bao giờ đọc file lời giải): lấy lời đề dạng chữ do giảng viên nhập trước, sau đó theo
từng trang tính trong file trộn chữ trong hình vẽ (`shape_texts`) và chữ trong ô theo vị trí `(row, col)`.
Ô dữ liệu (cột tên hàng, địa chỉ dài) được lọc bỏ để không làm nhiễu ngữ cảnh của AI.
"""

import contextlib
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import openpyxl
from openpyxl.worksheet.worksheet import Worksheet

from excel_core.readers.shapes import ShapeText, shape_texts

type LineSource = Literal["prompt", "shape", "cell"]

MAX_LINE_LENGTH = 400
MAX_LINES = 150
MIN_SENTENCE_WORDS = 4
MIN_DATA_COLUMN_RUN = 4

# Dấu hiệu mở đầu câu yêu cầu: "Câu", "Yêu cầu", "Bài", số thứ tự "1.", "2)", "a)", dấu gạch đầu dòng
_PROMPT_PREFIX_RE = re.compile(
    r"^(?:"
    r"(?:câu|yêu\s+cầu|bài)(?=\s|[:.\-)]|$)"
    r"|\d+[.)](?=\s|[^\d])"
    r"|[a-zA-Z]\)"
    r"|[-–—•](?=\s|[^\d\-–—•])"
    r")",
    re.IGNORECASE,
)

# Từ chỉ hành động trong câu yêu cầu (so chữ thường, đúng cả từ)
_ACTION_WORDS = (
    "hãy",
    "tính",
    "điền",
    "định dạng",
    "sắp xếp",
    "lọc",
    "tạo",
    "chèn",
    "xóa",
    "xoá",
    "đổi",
    "in",
    "vẽ",
    "dùng",
    "sử dụng",
    "nhập",
    "đặt",
    "tô",
    "kẻ",
    "gộp",
    "ẩn",
    "lập",
    "thống kê",
)
_ACTION_RE = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(word) for word in _ACTION_WORDS) + r")(?!\w)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class AssignmentLine:
    """Một dòng chữ trích từ đề bài, gắn mã `d1`, `d2`… và nguồn xuất xứ."""

    id: str
    text: str
    source: LineSource
    sheet: str | None
    row: int
    col: int


@dataclass(frozen=True)
class _Candidate:
    row: int
    col: int
    source: LineSource
    text: str


def _normalize_text(raw: str) -> str:
    """Chuẩn hóa Unicode NFC và gom khoảng trắng thừa thành một dấu cách."""
    return " ".join(unicodedata.normalize("NFC", raw).split())


def _clip(text: str) -> str:
    """Cắt dòng về tối đa `MAX_LINE_LENGTH` ký tự."""
    return text[:MAX_LINE_LENGTH].rstrip() if len(text) > MAX_LINE_LENGTH else text


def _has_prompt_prefix(text: str) -> bool:
    return _PROMPT_PREFIX_RE.match(text) is not None


def _has_action_word(text: str) -> bool:
    return _ACTION_RE.search(text.lower()) is not None


def _is_sentence_cell(text: str) -> bool:
    return len(text.split()) >= MIN_SENTENCE_WORDS or _has_prompt_prefix(text)


def _split_runs(column_cells: list[tuple[int, str]]) -> list[list[tuple[int, str]]]:
    """Chia danh sách `(row, text)` đã sắp theo dòng thành các đoạn có số dòng liền nhau."""
    runs: list[list[tuple[int, str]]] = []
    for row, text in column_cells:
        if runs and row == runs[-1][-1][0] + 1:
            runs[-1].append((row, text))
        else:
            runs.append([(row, text)])
    return runs


def _is_data_column_run(run: list[tuple[int, str]]) -> bool:
    """Đoạn từ 4 ô chuỗi liền nhau trong cùng cột không có dấu hiệu câu đề hay từ yêu cầu là cột dữ liệu."""
    return len(run) >= MIN_DATA_COLUMN_RUN and not any(
        _has_prompt_prefix(text) or _has_action_word(text) for _, text in run
    )


def _cell_candidates(worksheet: Worksheet) -> list[_Candidate]:
    """Lọc các ô chuỗi có vẻ là câu đề của một trang tính, bỏ ô công thức và cột dữ liệu."""
    by_col: dict[int, list[tuple[int, str]]] = {}
    for (row, col), cell in worksheet._cells.items():  # noqa: SLF001 — duyệt ô đã lưu, không tạo ô mới
        if cell.data_type == "f" or not isinstance(cell.value, str):
            continue
        text = _normalize_text(cell.value)
        if text:
            by_col.setdefault(col, []).append((row, text))

    kept: list[_Candidate] = []
    for col, entries in by_col.items():
        entries.sort(key=lambda item: item[0])
        for run in _split_runs(entries):
            if _is_data_column_run(run):
                continue
            for row, text in run:
                if _is_sentence_cell(text):
                    kept.append(_Candidate(row, col, "cell", _clip(text)))
    return kept


def _shape_candidates(shapes: list[ShapeText]) -> list[_Candidate]:
    """Chuyển các dòng chữ trong hình vẽ của một trang tính thành ứng viên có tọa độ `(row, col)`."""
    out: list[_Candidate] = []
    for shape in shapes:
        for line in shape.lines:
            text = _clip(_normalize_text(line))
            if text:
                out.append(_Candidate(shape.row, shape.col, "shape", text))
    return out


def _prompt_candidates(prompt_text: str | None) -> list[_Candidate]:
    if not prompt_text:
        return []
    out: list[_Candidate] = []
    for raw in prompt_text.splitlines():
        text = _clip(_normalize_text(raw))
        if text:
            out.append(_Candidate(0, 0, "prompt", text))
    return out


def assignment_lines(starter_path: Path | str, prompt_text: str | None = None) -> tuple[AssignmentLine, ...]:
    """Gom mọi câu chữ của đề bài theo thứ tự `prompt_text` trước, rồi từng trang tính theo `(row, col)`.

    Bỏ dòng trùng y hệt trên cùng một trang tính, mỗi dòng tối đa `MAX_LINE_LENGTH` ký tự, cả bài tối đa
    `MAX_LINES` dòng. Chỉ đọc file đề `starter_path`.
    """
    path = Path(starter_path)
    lines: list[AssignmentLine] = []

    def append_unique(sheet: str | None, items: list[_Candidate]) -> bool:
        seen: set[str] = set()
        for item in items:
            if item.text in seen:
                continue
            seen.add(item.text)
            lines.append(
                AssignmentLine(f"d{len(lines) + 1}", item.text, item.source, sheet, item.row, item.col)
            )
            if len(lines) >= MAX_LINES:
                return True
        return False

    if append_unique(None, _prompt_candidates(prompt_text)):
        return tuple(lines)

    shapes_by_sheet: dict[str, list[ShapeText]] = {}
    for shape in shape_texts(path):
        shapes_by_sheet.setdefault(shape.sheet, []).append(shape)

    with contextlib.closing(openpyxl.load_workbook(path, data_only=False)) as workbook:
        for worksheet in workbook.worksheets:
            merged = [
                *_shape_candidates(shapes_by_sheet.get(worksheet.title, [])),
                *_cell_candidates(worksheet),
            ]
            # Python sort ổn định: khi cùng (row, col), chữ hình vẽ đứng trước chữ ô, thứ tự dòng giữ nguyên
            merged.sort(key=lambda item: (item.row, item.col))
            if append_unique(worksheet.title, merged):
                break

    return tuple(lines)
