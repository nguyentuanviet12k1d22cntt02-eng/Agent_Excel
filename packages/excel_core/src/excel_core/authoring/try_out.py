"""Chấm thử một file bài làm theo bản đang soạn (GĐ8 bước 8.2), như Desktop sẽ chấm, không cần lưu phiên bản.

Biên dịch tài liệu soạn rồi chấm bằng `excel_core.script.grade` (cùng hàm của `/scripts/{id}/try-out`).
Mỗi điều kiện gắn vào khối sinh ra nó: trạng thái, mã lỗi, các ô sai, phản hồi gia sư sẽ nói.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from excel_core.authoring.compile import block_at, compile_authoring
from excel_core.authoring.issues import AuthoringIssue
from excel_core.script.grade import CheckGrade, grade_files


@dataclass(frozen=True)
class DraftTryOut:
    compiled: bool
    issues: tuple[AuthoringIssue, ...] = ()
    report: Mapping[str, Any] | None = None  # như TryOutReport, mỗi điều kiện thêm path và block_id

    def to_dict(self) -> dict[str, Any]:
        return {
            "compiled": self.compiled,
            "issues": [issue.to_dict() for issue in self.issues],
            "report": self.report,
        }


def draft_try_out(
    doc: Any, exercise_code: str, current: Path | str, starter: Path | str, solution: Path | str
) -> DraftTryOut:
    """Chấm file bài làm `current` theo tài liệu soạn `doc` (đề `starter`, đáp án `solution`)."""
    compiled = compile_authoring(doc, exercise_code)
    if compiled.script is None:
        return DraftTryOut(False, issues=compiled.errors)
    grades = grade_files(compiled.script, current, starter, solution)

    def located(grade: CheckGrade, v1: str) -> dict[str, Any]:
        path = compiled.authoring_path(v1)
        return {**grade.to_dict(), "path": path, "block_id": block_at(doc, path)}

    report = grades.to_dict()
    report["global_checks"] = [located(g, f"/global_checks/{g.index}") for g in grades.global_checks]
    report["steps"] = [
        {
            **step.to_dict(),
            "path": compiled.authoring_path(f"/steps/{s}"),
            "checks": [located(g, f"/steps/{s}/checks/{g.index}") for g in step.checks],
        }
        for s, step in enumerate(grades.steps)
    ]
    return DraftTryOut(True, report=report)
