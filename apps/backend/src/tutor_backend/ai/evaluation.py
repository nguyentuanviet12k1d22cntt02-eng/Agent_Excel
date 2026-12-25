"""Chấm chất lượng AI soạn bài trên một bộ bài có sẵn đề và lời giải (T5.8, GĐ2–GĐ4).

Bài được dựng đúng như khi giảng viên bấm Soạn bằng AI: khung từ `excel_core.authoring.suggest`, lời từ
`ai.step_writer.write_lesson`, tự kiểm và sửa lời từ `ai.review`. Không cần CSDL.
Lệnh chạy: `scripts/evaluate_ai_authoring.py`.

Phần khung (không phụ thuộc AI viết lời) so với bản soạn tay nếu bài có:

- bước đúng: bước soạn tay có một bước của bản AI cùng vùng ô (Jaccard từ 0,5);
- điều kiện trùng: điều kiện soạn tay mà bản AI cũng kiểm (cùng loại, phủ vùng).

Phần lời: mỗi bước được soát các lỗi chung (`ai.word_check.word_issues`) và quy về sáu lỗi `Flaw`.
**Bước sạch** là bước không có lỗi `Flaw` nào (`MISSING_CRITERION` báo ở cột riêng để so được với lần đo cũ).
"""

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from excel_core.address import parse_range
from excel_core.authoring import (
    StepProbe,
    compile_authoring,
    draft_self_check,
    draft_self_check_snapshots,
    probe_steps,
)
from excel_core.authoring.self_check import read_self_check_snapshots
from excel_core.authoring.suggest import StepSuggestions, suggest_steps_from_files
from excel_core.script.hint_text import workbook_numbers
from tutor_backend.ai.composer import Composition, compose_lesson
from tutor_backend.ai.llm_client import LLMClient
from tutor_backend.ai.review import build_authoring_doc, summarize_doubts
from tutor_backend.ai.step_writer import DraftStep, LessonWriting, WriteReport, write_lesson
from tutor_backend.ai.word_check import WordCode, step_words, word_issues

Json = dict[str, Any]
Cells = set[tuple[str, str]]

JACCARD = 0.5
ANSWER_NOT_GRADED_TAG = "answer_not_graded"


class Flaw(StrEnum):
    """Lỗi máy soát được trong lời của một bước."""

    KEPT = "Giữ lời gợi ý"  # AI bỏ trống, quá dài hoặc nhắc ô ngoài bước
    ADDRESS = "Ghi địa chỉ ô"
    NUMBER = "Số liệu lạ"
    ANSWER = "Lộ công thức"
    TOOL = "Gợi ý 1 nêu công cụ"
    TITLE = "Trùng tên bước"


_CODE_TO_FLAW: dict[WordCode, Flaw] = {
    WordCode.ADDRESS: Flaw.ADDRESS,
    WordCode.NUMBER: Flaw.NUMBER,
    WordCode.ANSWER: Flaw.ANSWER,
    WordCode.TOOL: Flaw.TOOL,
    WordCode.TITLE: Flaw.TITLE,
}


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
    reviewed_steps: int = 0
    leaked: int = 0
    missing_criteria: int = 0
    flaws: dict[str, int] = field(default_factory=dict)
    calls: int = 0
    duration_ms: int = 0
    tokens: int = 0
    outline: list[list[str]] = field(
        default_factory=list
    )  # mã mục từng bước AI chia, để thử lại không cần AI
    not_asked_items: list[str] = field(default_factory=list)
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
            client,
            lesson.title,
            lesson.prompt_text,
            lesson.sheet,
            lesson.starter,
            lesson.solution,
            exercise_code="bo-do",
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
    doc = build_authoring_doc(lesson.title, lesson.sheet, base, writing.steps)
    compiled = compile_authoring(doc, "bo-do")
    probes: dict[str, StepProbe] = {}
    if composition is not None and composition.self_check is not None:
        report = composition.self_check
        probes = composition.probes
        issues_map = composition.word_issues
    elif compiled.script is not None:
        starter_snap, solution_snap = read_self_check_snapshots(
            compiled.script, lesson.starter, lesson.solution
        )
        report = draft_self_check_snapshots(doc, compiled, starter_snap, solution_snap)
        changes_by_step = {item.step["id"]: item.changes for item in base.steps}
        probes = probe_steps(compiled.script, changes_by_step, starter_snap, solution_snap)
        issues_map = word_issues(writing.steps, workbook_numbers(starter_snap, solution_snap))
    else:
        report = draft_self_check(doc, "bo-do", lesson.starter, lesson.solution)
        issues_map = word_issues(writing.steps, None)

    states = {item.state.value for item in report.results}
    valid = (
        compiled.script is not None
        and all(finding.level != "error" for finding in report.findings)
        and states <= {"passed", "needs_excel"}
    )
    steps_right, checks_shared, order = _against_hand(lesson, compiled.script)

    flaws: list[set[Flaw]] = []
    for item in writing.steps:
        step_id = item.step["id"]
        found: set[Flaw] = set()
        if step_id in writing.report.kept:
            found.add(Flaw.KEPT)
        for issue in issues_map.get(step_id, ()):
            if flaw := _CODE_TO_FLAW.get(issue.code):
                found.add(flaw)
        flaws.append(found)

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
    if composition is not None:
        reviewed_steps = sum(meta.reviewed for meta in composition.per_step)
    else:
        reviews, _ = summarize_doubts(
            doc,
            [item.step["id"] for item in writing.steps],
            (),
            report,
            probes,
            issues_map,
        )
        reviewed_steps = sum(review.reviewed for review in reviews)
    leaked = sum(
        1 for probe in probes.values() for missed in probe.missed if missed.tag != ANSWER_NOT_GRADED_TAG
    )
    missing_criteria = sum(
        1
        for issues in issues_map.values()
        if any(issue.code == WordCode.MISSING_CRITERION for issue in issues)
    )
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
        reviewed_steps=reviewed_steps,
        leaked=leaked,
        missing_criteria=missing_criteria,
        flaws=counts,
        calls=calls,
        duration_ms=duration_ms,
        tokens=tokens,
        outline=[list(group) for group in composition.outline.groups] if composition is not None else [],
        not_asked_items=list(composition.outline.not_asked) if composition is not None else [],
        details=[
            {**step_words(item.step), "flaws": sorted(flaw.value for flaw in found)}
            for item, found in zip(writing.steps, flaws, strict=True)
        ]
        + [{"note": note} for note in notes],
    )


def _change(change: Any) -> Json:
    return {
        "kind": change.kind.value,
        "range": change.range,
        "before": change.before,
        "after": change.after,
    }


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
    """Chỗ học viên phải làm của một bước, để ghép bước AI với bước soạn tay.

    Bước đổi cỡ dòng/cột luôn lấy dòng, cột ở điều kiện: ô đích của nó chỉ là ô để bấm chọn, bản soạn tay
    thường bỏ trống. Bước khác không có ô đích (xuất PDF, xóa dòng) thì lấy vùng của điều kiện.
    """
    checks = step["checks"]
    checked = {place for check in checks for place in _check_area(check, sheet)}
    if checks and all(check["type"] == "row_col_size" for check in checks):
        return checked
    cells = {
        cell
        for item in step["targets"]["cells"]
        if item.get("role", "target") == "target"
        for cell in _cells(item.get("sheet") or sheet, item["range"])
    }
    return cells or checked


def _check_area(check: Json, sheet: str) -> Cells:
    """Vùng một điều kiện kiểm tới: các ô, hoặc `dòng 8`, `cột B`, `bản in PDF` khi điều kiện không theo ô."""
    where = check.get("sheet") or sheet
    if check["type"] == "printed_to_pdf":
        return {(where, "bản in PDF")}
    if rows := check.get("rows"):
        first, _, last = str(rows).partition(":")
        return {(where, f"dòng {row}") for row in range(int(first), int(last or first) + 1)}
    if cols := check.get("cols"):
        first, _, last = str(cols).partition(":")
        area = parse_range(f"{first}1:{last or first}1")
        return {(where, f"cột {col}") for col in range(area.min_col, area.max_col + 1)}
    return _cells(where, check.get("range"))


def _checks(checks: Iterable[Json], sheet: str) -> list[tuple[str, Cells]]:
    return [(c["type"], _check_area(c, sheet)) for c in checks]
