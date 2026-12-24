"""Chấm chất lượng AI soạn bài trên một bộ bài có sẵn đề và lời giải (T5.8, kế hoạch AI soạn quy trình GĐ2).

Bài được dựng đúng như khi giảng viên bấm Soạn bằng AI: khung từ `excel_core.authoring.suggest`, lời từ
`ai.step_writer.write_lesson`. Không cần CSDL. Lệnh chạy: `scripts/evaluate_ai_authoring.py`.

Phần khung (không phụ thuộc AI viết lời) so với bản soạn tay nếu bài có:

- bước đúng: bước soạn tay có một bước của bản AI cùng vùng ô (Jaccard từ 0,5);
- điều kiện trùng: điều kiện soạn tay mà bản AI cũng kiểm (cùng loại, phủ vùng).

Phần lời: mỗi bước được soát sáu lỗi (`Flaw`). **Bước sạch** là bước không có lỗi nào. Máy không chấm được lời
có dễ hiểu hay không, nên kết quả kèm nguyên văn lời để người đọc xem lại.
"""

import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from excel_core.address import parse_range
from excel_core.authoring import compile_authoring, draft_self_check
from excel_core.authoring.suggest import StepSuggestions, suggest_steps_from_files
from excel_core.function_catalog import function_catalog
from excel_core.script.hint_text import mentioned_addresses
from tutor_backend.ai.composer import Composition, compose_lesson
from tutor_backend.ai.llm_client import LLMClient
from tutor_backend.ai.step_writer import DraftStep, LessonWriting, WriteReport, block_formula, write_lesson

Json = dict[str, Any]
Cells = set[tuple[str, str]]

JACCARD = 0.5
NUMBER_ISSUE = "số liệu không có trong file"
_TOOL = re.compile(r"\b(Ctrl|thẻ|nút|hộp thoại|Ribbon)\b", re.IGNORECASE)
_WORD = re.compile(r"[A-Z][A-Z0-9.]+")


class Flaw(StrEnum):
    """Lỗi máy soát được trong lời của một bước."""

    KEPT = "Giữ lời gợi ý"  # AI bỏ trống, quá dài hoặc nhắc ô ngoài bước
    ADDRESS = "Ghi địa chỉ ô"
    NUMBER = "Số liệu lạ"
    ANSWER = "Lộ công thức"
    TOOL = "Gợi ý 1 nêu công cụ"
    TITLE = "Trùng tên bước"


@dataclass(frozen=True)
class Lesson:
    """Một bài trong bộ đo. `held_out`: bài giữ kín, không dùng khi chỉnh lời nhắc."""

    id: str
    title: str
    sheet: str
    starter: Path
    solution: Path
    held_out: bool
    script: Path | None = None  # kịch bản soạn tay (v1)
    checks: tuple[Json, ...] = ()  # điều kiện soạn tay khi không có cả kịch bản
    prompt_text: str | None = None


@dataclass
class RunResult:
    """Kết quả một lần soạn một bài."""

    lesson: str
    held_out: bool
    steps: int
    clean_steps: int
    valid: bool
    coverage: float | None
    steps_right: float | None
    checks_shared: float | None
    order: float | None = None
    doubts: int = 0
    not_asked: int = 0
    flaws: dict[str, int] = field(default_factory=dict)
    calls: int = 0
    duration_ms: int = 0
    tokens: int = 0
    details: list[Json] = field(default_factory=list)  # lời của từng bước và lỗi, để người đọc


def load_lessons(manifest: Path) -> list[Lesson]:
    """Đọc bộ bài. Đường dẫn trong tệp tính từ `root` của tệp (tính từ thư mục chứa tệp)."""
    data = json.loads(manifest.read_text(encoding="utf-8"))
    root = (manifest.parent / data.get("root", ".")).resolve()
    lessons = []
    for item in data["lessons"]:
        checks: Iterable[Json] = ()
        if source := item.get("checks"):
            groups = json.loads((root / source["file"]).read_text(encoding="utf-8"))["groups"]
            checks = next(group["checks"] for group in groups if group["id"] == source["group"])
        lessons.append(
            Lesson(
                id=item["id"],
                title=item["title"],
                sheet=item["sheet"],
                starter=root / item["starter"],
                solution=root / item["solution"],
                held_out=item["held_out"],
                script=root / item["script"] if item.get("script") else None,
                checks=tuple(checks),
                prompt_text=item.get("prompt_text"),
            )
        )
    return lessons


def evaluate_lesson(lesson: Lesson, client: LLMClient | None, *, words_only: bool = False) -> RunResult:
    """Soạn một bài rồi chấm.

    - `client` None: chỉ lấy lời của phần gợi ý, làm mốc so sánh.
    - `words_only=True`: không lập dàn ý, chỉ viết lời trên khung mặc định (như GĐ2) để so trước/sau.
    """
    if client is not None and not words_only:
        composition = compose_lesson(
            client, lesson.title, lesson.prompt_text, lesson.sheet, lesson.starter, lesson.solution
        )
        return score(lesson, composition.plan_result, composition.writing, composition=composition)

    base = suggest_steps_from_files(lesson.starter, lesson.solution)
    items = [
        DraftStep(s.sheet, s.task, s.step, [_change(change) for change in s.changes]) for s in base.steps
    ]
    writing = (
        LessonWriting(items, WriteReport())
        if client is None
        else write_lesson(client, lesson.title, lesson.prompt_text, lesson.sheet, items)
    )
    return score(lesson, base, writing)


def score(
    lesson: Lesson,
    base: StepSuggestions,
    writing: LessonWriting,
    *,
    composition: Composition | None = None,
) -> RunResult:
    doc = _document(lesson, base, writing.steps)
    report = draft_self_check(doc, "bo-do", lesson.starter, lesson.solution)
    compiled = compile_authoring(doc, "bo-do")
    states = {item.state.value for item in report.results}
    valid = (
        compiled.script is not None
        and all(finding.level != "error" for finding in report.findings)
        and states <= {"passed", "needs_excel"}
    )
    steps_right, checks_shared, order = _against_hand(lesson, compiled.script)
    numbers = {f.path: f.message for f in report.findings if NUMBER_ISSUE in f.message.casefold()}
    flaws = _flaws(writing, numbers, doc)
    counts: dict[str, int] = {}
    for found in flaws:
        for flaw in found:
            counts[flaw.value] = counts.get(flaw.value, 0) + 1
    calls = composition.calls if composition is not None else writing.calls
    duration_ms = composition.duration_ms if composition is not None else writing.duration_ms
    tokens = (
        composition.prompt_tokens + composition.completion_tokens
        if composition is not None
        else writing.prompt_tokens + writing.completion_tokens
    )
    doubts = sum(bool(meta.doubts) for meta in composition.per_step) if composition is not None else 0
    not_asked = len(composition.outline.not_asked) if composition is not None else 0
    notes = (
        [*composition.outline.notes, *writing.report.notes]
        if composition is not None
        else writing.report.notes
    )
    return RunResult(
        lesson=lesson.id,
        held_out=lesson.held_out,
        steps=len(writing.steps),
        clean_steps=sum(not found for found in flaws),
        valid=valid,
        coverage=report.diff_coverage,
        steps_right=steps_right,
        checks_shared=checks_shared,
        order=order,
        doubts=doubts,
        not_asked=not_asked,
        flaws=counts,
        calls=calls,
        duration_ms=duration_ms,
        tokens=tokens,
        details=[
            {**step_words(item.step), "flaws": sorted(flaw.value for flaw in found)}
            for item, found in zip(writing.steps, flaws, strict=True)
        ]
        + [{"note": note} for note in notes],
    )


def step_words(step: Json) -> Json:
    """Lời AI viết của một bước: tên, yêu cầu, gợi ý cấp 1–2."""
    task = next((block["text"] for block in step.get("blocks", []) if block.get("kind") == "task"), "")
    hints = step.get("hints", {})
    return {
        "title": step.get("title", ""),
        "task": task,
        "hint1": hints.get("1", {}).get("text", ""),
        "hint2": hints.get("2", {}).get("text", ""),
    }


def _flaws(writing: LessonWriting, numbers: dict[str, str], doc: Json) -> list[set[Flaw]]:
    words = [step_words(item.step) for item in writing.steps]
    titles = [_plain(w["title"]) for w in words]
    paths = {
        step["id"]: f"/groups/{g}/steps/{s}"
        for g, group in enumerate(doc["groups"])
        for s, step in enumerate(group["steps"])
    }
    functions = function_catalog()
    out = []
    for item, text, title in zip(writing.steps, words, titles, strict=True):
        found: set[Flaw] = set()
        everything = " ".join(text.values())
        if item.step["id"] in writing.report.kept:
            found.add(Flaw.KEPT)
        if mentioned_addresses(everything):
            found.add(Flaw.ADDRESS)
        path = paths[item.step["id"]]
        # Nhận xét gồm cả chữ tự sinh của thao tác: chỉ tính số nằm trong lời của AI
        if any(token in everything for token in _tokens(numbers.get(path, ""))):
            found.add(Flaw.NUMBER)
        formulas = [
            _plain(block_formula(block)).removeprefix("=")
            for block in item.step.get("blocks", [])
            if block.get("kind") == "formula"
        ]
        if any(formula and formula in _plain(everything) for formula in formulas):
            found.add(Flaw.ANSWER)
        if _TOOL.search(text["hint1"]) or any(word in functions for word in _WORD.findall(text["hint1"])):
            found.add(Flaw.TOOL)
        if titles.count(title) > 1:
            found.add(Flaw.TITLE)
        out.append(found)
    return out


def _tokens(message: str) -> list[str]:
    """Các số trong ngoặc cuối nhận xét: "Số liệu không có trong file đề/đáp án (987, 1.250)"."""
    inside = message.rpartition("(")[2].removesuffix(")")
    return [token for token in inside.split(", ") if token]


def _plain(text: str) -> str:
    return re.sub(r"\s+", "", text).casefold()


def _change(change: Any) -> Json:
    return {
        "kind": change.kind.value,
        "range": change.range,
        "before": change.before,
        "after": change.after,
    }


def _document(lesson: Lesson, base: StepSuggestions, steps: Sequence[DraftStep]) -> Json:
    """Tài liệu soạn như `StepSuggestions.doc(keep_order=True)`, thay bước bằng bản đã có lời AI."""
    doc = base.doc(lesson.title, lesson.sheet, keep_order=True)
    written = {item.step["id"]: item.step for item in steps}
    for group in doc["groups"]:
        group["steps"] = [written[step["id"]] for step in group["steps"]]
    return doc


def _against_hand(lesson: Lesson, made: Json | None) -> tuple[float | None, float | None, float | None]:
    if made is None:
        return (
            0.0 if lesson.script else None,
            0.0 if lesson.script or lesson.checks else None,
            None,
        )
    if lesson.script is not None:
        return compare_scripts(made, json.loads(lesson.script.read_text(encoding="utf-8")))
    return None, _covered(_all_checks(made), _checks(lesson.checks, lesson.sheet)), None


def _match_steps(made_targets: Sequence[Cells], hand_targets: Sequence[Cells]) -> list[tuple[int, int]]:
    """Ghép một-một bước soạn tay với bước AI theo Jaccard cao nhất trước (ngưỡng `JACCARD`)."""
    candidates: list[tuple[float, int, int]] = []
    for h_idx, h in enumerate(hand_targets):
        for m_idx, m in enumerate(made_targets):
            union = h | m
            if not union:
                continue
            ratio = len(h & m) / len(union)
            if ratio >= JACCARD:
                candidates.append((ratio, h_idx, m_idx))
    candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
    used_hand: set[int] = set()
    used_made: set[int] = set()
    matched: list[tuple[int, int]] = []
    for _, h_idx, m_idx in candidates:
        if h_idx not in used_hand and m_idx not in used_made:
            used_hand.add(h_idx)
            used_made.add(m_idx)
            matched.append((h_idx, m_idx))
    matched.sort(key=lambda pair: pair[0])
    return matched


def compare_scripts(made: Json, hand: Json) -> tuple[float | None, float | None, float | None]:
    """(bước đúng, điều kiện trùng, đúng thứ tự) của kịch bản `made` so với kịch bản soạn tay `hand`."""
    made_targets = [_targets(step, _sheet(made)) for step in made["steps"]]
    hand_targets = [_targets(step, _sheet(hand)) for step in hand["steps"]]
    if not hand_targets:
        return None, _covered(_all_checks(made), _all_checks(hand)), None
    matched = _match_steps(made_targets, hand_targets)
    order: float | None = None
    if len(matched) >= 2:
        total_pairs = len(matched) * (len(matched) - 1) // 2
        in_order = sum(
            1
            for i in range(len(matched))
            for j in range(i + 1, len(matched))
            if matched[i][1] < matched[j][1]
        )
        order = in_order / total_pairs
    return len(matched) / len(hand_targets), _covered(_all_checks(made), _all_checks(hand)), order


def _all_checks(script: Json) -> list[tuple[str, Cells]]:
    return [check for step in script["steps"] for check in _checks(step["checks"], _sheet(script))]


def _covered(made: Sequence[tuple[str, Cells]], hand: Sequence[tuple[str, Cells]]) -> float | None:
    if not hand:
        return None
    return sum(any(kind == k and area <= a for k, a in made) for kind, area in hand) / len(hand)


def _sheet(script: Json) -> str:
    return str(script["exercise"]["sheet"])


def _cells(sheet: str, address: str | None) -> Cells:
    return {(sheet, cell) for cell in parse_range(address).cells()} if address else set()


def _targets(step: Json, sheet: str) -> Cells:
    return {
        cell
        for item in step["targets"]["cells"]
        if item.get("role", "target") == "target"
        for cell in _cells(item.get("sheet") or sheet, item["range"])
    }


def _checks(checks: Iterable[Json], sheet: str) -> list[tuple[str, Cells]]:
    return [(c["type"], _cells(c.get("sheet") or sheet, c.get("range"))) for c in checks]
