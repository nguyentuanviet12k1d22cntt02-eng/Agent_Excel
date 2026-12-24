"""Tự kiểm bản đang soạn trên file đề và đáp án (GĐ8 bước 8.1), không cần lưu thành phiên bản.

Biên dịch tài liệu soạn rồi chạy tầng 3 (`excel_core.script.self_check`). Mỗi điều kiện ra một trạng thái gắn
vào khối sinh ra nó (nhờ bảng nguồn của bộ biên dịch):

- `passed` — Đạt: đạt trên đáp án (điều kiện toàn bài: đạt cả trên đề);
- `failed` — Chưa đạt: không đạt trên đáp án, hoặc điều kiện toàn bài không đạt trên đề;
- `needs_excel` — Cần kiểm trên Excel: loại chỉ chấm được trong phiên Desktop (vùng chọn, câu trả lời,
  in PDF…);
- `no_data` — Không đủ dữ liệu: file không cho chấm được (giá trị công thức chưa được Excel lưu, thiếu
  trang tính).

Các nhận xét không thuộc riêng một điều kiện (bước đạt sẵn trên đề, Red Flag, quy trình, độ phủ diff,
chữ gợi ý) gắn vào bước nếu nêu được bước, còn lại gắn vào cả bài.
"""

import re
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException

from excel_core.authoring.compile import CompileResult, block_at, compile_authoring
from excel_core.authoring.issues import AuthoringIssue
from excel_core.checks import LIVE_ONLY_TYPES, CheckStatus, code_descriptions
from excel_core.readers import read_workbook
from excel_core.script.self_check import (
    CheckOutcome,
    SelfCheckReport,
    self_check,
    self_check_request,
)
from excel_core.snapshot import SheetNotFoundError, SnapshotMissingError, WorkbookSnapshot


class CheckState(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    NEEDS_EXCEL = "needs_excel"
    NO_DATA = "no_data"


@dataclass(frozen=True)
class CheckResultView:
    """Kết quả tự kiểm một điều kiện, gắn vào vị trí trong tài liệu soạn."""

    path: str
    block_id: str | None
    step_id: str | None  # None: điều kiện toàn bài
    type: str
    state: CheckState
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "block_id": self.block_id,
            "step_id": self.step_id,
            "type": self.type,
            "state": self.state.value,
            "message": self.message,
        }


@dataclass(frozen=True)
class Finding:
    """Nhận xét không thuộc riêng một điều kiện: lỗi (`error`) hoặc điểm nên xem lại (`warning`)."""

    level: str
    path: str  # bước trong tài liệu soạn, "" là cả bài
    message: str

    def to_dict(self) -> dict[str, str]:
        return {"level": self.level, "path": self.path, "message": self.message}


@dataclass(frozen=True)
class DraftSelfCheck:
    compiled: bool
    issues: tuple[AuthoringIssue, ...] = ()  # lỗi biên dịch khi chưa biên dịch được
    results: tuple[CheckResultView, ...] = ()
    findings: tuple[Finding, ...] = ()
    diff_coverage: float | None = None
    counts: Mapping[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "compiled": self.compiled,
            "issues": [issue.to_dict() for issue in self.issues],
            "results": [result.to_dict() for result in self.results],
            "findings": [finding.to_dict() for finding in self.findings],
            "diff_coverage": self.diff_coverage,
            "counts": {state.value: self.counts.get(state.value, 0) for state in CheckState},
        }


# Lỗi, cảnh báo của tầng 3 đã có trong kết quả từng điều kiện: "bước s1, điều kiện 0 (value_equals): …"
_PER_CHECK = re.compile(r"^(bước \S+|điều kiện toàn bài), điều kiện \d+ \(")
_STEP = re.compile(r"^bước (\S+?):")
FILE_ERRORS = (SheetNotFoundError, SnapshotMissingError, InvalidFileException, zipfile.BadZipFile, OSError)


def general_messages(messages: tuple[str, ...]) -> list[str]:
    """Lỗi, cảnh báo tầng 3 không thuộc riêng một điều kiện (bước đạt sẵn trên đề, Red Flag, quy trình…)."""
    return [message for message in messages if not _PER_CHECK.match(message)]


def step_of(message: str) -> str | None:
    """Mã bước mà một lỗi, cảnh báo tầng 3 nhắc tới ("bước s1: …"), None nếu nói về cả bài."""
    match = _STEP.match(message)
    return match.group(1) if match else None


def _reason(code: str | None) -> str:
    """Mô tả tiếng Việt của mã lỗi (chữ đầu viết thường để nối vào câu)."""
    text = code_descriptions().get(code or "", "chưa đúng yêu cầu")
    return text[0].lower() + text[1:]


def check_state(outcome: CheckOutcome) -> tuple[CheckState, str]:
    """Trạng thái tự kiểm một điều kiện kèm lời giải thích (dùng cả khi gửi duyệt, GĐ8 bước 8.4)."""
    solution, starter = outcome.on_solution, outcome.on_starter
    if outcome.type in LIVE_ONLY_TYPES:
        return CheckState.NEEDS_EXCEL, "Chỉ chấm được khi chạy thử trên Excel (Desktop)."
    if solution.status == CheckStatus.NOT_EVALUABLE:
        return CheckState.NO_DATA, f"Không chấm được trên file đáp án: {solution.detail or 'thiếu dữ liệu'}."
    if not outcome.passes_on_solution:
        cells = (solution.detail or "").removeprefix(solution.code or "").removeprefix(": ")
        detail = f" ({cells})" if cells else ""
        return CheckState.FAILED, f"Không đạt trên file đáp án: {_reason(solution.code)}{detail}."
    if outcome.step_id is None:
        if not starter.passed:
            return CheckState.FAILED, f"Điều kiện toàn bài không đạt trên file đề: {_reason(starter.code)}."
        return CheckState.PASSED, "Đạt trên cả file đề và file đáp án."
    if outcome.step_id is not None and starter.passed:
        return CheckState.PASSED, "Đạt trên đáp án; đạt sẵn cả trên file đề (điều kiện giữ?)."
    return CheckState.PASSED, "Đạt trên đáp án, chưa đạt trên file đề."


def _views(
    compiled: CompileResult, script: Mapping[str, Any], report: SelfCheckReport, doc: Any
) -> tuple[list[CheckResultView], list[Finding]]:
    step_index = {step["id"]: i for i, step in enumerate(script["steps"])}
    results = []
    for outcome in report.checks:
        v1 = (
            f"/global_checks/{outcome.check_index}"
            if outcome.step_id is None
            else f"/steps/{step_index[outcome.step_id]}/checks/{outcome.check_index}"
        )
        path = compiled.authoring_path(v1)
        state, message = check_state(outcome)
        results.append(
            CheckResultView(path, block_at(doc, path), outcome.step_id, outcome.type, state, message)
        )

    def step_path(message: str) -> str:
        step = step_of(message)
        return compiled.authoring_path(f"/steps/{step_index[step]}") if step in step_index else ""

    def plain(message: str) -> str:
        """Bỏ mã bước ở đầu câu khi đã có đường dẫn tới bước (Web tự ghi "Bước 2 “…”")."""
        step = step_of(message)
        text = message.removeprefix(f"bước {step}: ") if step in step_index else message
        return text[:1].upper() + text[1:]

    findings = [
        Finding(level, step_path(message), plain(message))
        for level, messages in (("error", report.errors), ("warning", report.warnings))
        for message in general_messages(messages)
    ]
    return results, findings


def read_self_check_snapshots(
    script: Mapping[str, Any], starter: Path | str, solution: Path | str
) -> tuple[WorkbookSnapshot, WorkbookSnapshot]:
    """Đọc hai file đề và đáp án một lần theo `self_check_request` để dùng chung cho tự kiểm và thăm dò."""
    starter_wb = openpyxl.load_workbook(starter)
    solution_wb = openpyxl.load_workbook(solution)
    request = self_check_request(script, starter_wb, solution_wb)
    return (
        read_workbook(starter, request, loaded=starter_wb),
        read_workbook(solution, request, loaded=solution_wb),
    )


def draft_self_check_snapshots(
    doc: Any,
    compiled: CompileResult,
    starter: WorkbookSnapshot,
    solution: WorkbookSnapshot,
) -> DraftSelfCheck:
    """Tự kiểm tài liệu soạn `doc` trên hai snapshot đã đọc sẵn."""
    if compiled.script is None:
        return DraftSelfCheck(False, issues=compiled.errors)
    report = self_check(compiled.script, starter, solution)
    results, findings = _views(compiled, compiled.script, report, doc)
    counts: dict[str, int] = {}
    for result in results:
        counts[result.state.value] = counts.get(result.state.value, 0) + 1
    return DraftSelfCheck(True, (), tuple(results), tuple(findings), report.diff_coverage, counts)


def draft_self_check(
    doc: Any, exercise_code: str, starter: Path | str, solution: Path | str
) -> DraftSelfCheck:
    """Tự kiểm tài liệu soạn `doc` trên file đề `starter` và file đáp án `solution`."""
    compiled = compile_authoring(doc, exercise_code)
    if compiled.script is None:
        return DraftSelfCheck(False, issues=compiled.errors)
    try:
        starter_snapshot, solution_snapshot = read_self_check_snapshots(compiled.script, starter, solution)
    except FILE_ERRORS as exc:
        finding = Finding("error", "", f"Không đọc được file đề hoặc đáp án để tự kiểm: {exc}")
        return DraftSelfCheck(True, findings=(finding,))
    return draft_self_check_snapshots(doc, compiled, starter_snapshot, solution_snapshot)
