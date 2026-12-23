"""Điều kiện gửi duyệt một phiên bản (GĐ8 bước 8.4, kế hoạch xây dựng lại soạn thủ công).

Một phiên bản nháp chỉ gửi duyệt được khi:

1. qua tầng 1–2 (lược đồ, tham chiếu chéo);
2. tầng 3 trên file đề và đáp án đạt, hoặc mỗi chỗ chưa đạt có **ghi chú miễn trừ**: điều kiện không đạt
   (`failed`), điều kiện không chấm được trên file (`no_data`, trừ khi đã đạt trên Excel) và lỗi tầng 3 không
   thuộc riêng điều kiện nào (bước đạt sẵn trên đề, Red Flag, quy trình);
3. mỗi điều kiện chỉ chấm được trên Desktop (`needs_excel`) đã đạt trên Excel ở một lần chạy thử **đúng
   phiên bản này** (bảng `script_preview_runs`, bước 8.3). Điều kiện này không miễn trừ được.

Ghi chú miễn trừ lưu trong `self_check_report.submission` của phiên bản cùng lúc gửi duyệt. Người duyệt đọc
lại toàn bộ bằng chứng (tầng 1–3, kết quả trên Excel, ghi chú) qua `GET /scripts/{id}/submission-check`.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from excel_core.authoring import CheckState, check_state
from excel_core.authoring.compile import block_at
from excel_core.authoring.self_check import FILE_ERRORS, general_messages, step_of
from excel_core.script import self_check_files
from tutor_backend.core.errors import ConflictError, NotFoundError
from tutor_backend.db.base import utcnow
from tutor_backend.models import Exercise, ScriptPreviewRun, ScriptVersion
from tutor_backend.services import preview_run_service, script_service
from tutor_backend.services.storage import FileStore
from tutor_backend.services.workbook_job import workbook_job

type Json = dict[str, Any]

FINDING_PREFIX = "finding:"  # khóa của lỗi tầng 3 không thuộc riêng điều kiện nào: "finding:<lời báo lỗi>"


class Requirement(StrEnum):
    OK = "ok"  # đạt, không cần gì thêm
    WAIVED = "waived"  # chưa đạt nhưng có ghi chú miễn trừ
    NEEDS_WAIVER = "needs_waiver"  # chặn: cần sửa hoặc ghi chú miễn trừ
    NEEDS_PREVIEW = "needs_preview"  # chặn: cần một lần chạy thử đạt trên Excel ở phiên bản này


BLOCKING = frozenset({Requirement.NEEDS_WAIVER, Requirement.NEEDS_PREVIEW})


@dataclass(frozen=True)
class Item:
    """Một điều kiện của kịch bản, hoặc một lỗi tầng 3 không thuộc riêng điều kiện nào."""

    key: str  # vị trí trong kịch bản chạy (/steps/0/checks/1) hoặc "finding:<lời báo>"
    kind: str  # "check" | "finding"
    path: str  # vị trí trong tài liệu soạn ("" nếu không có)
    block_id: str | None
    step_id: str | None
    type: str | None
    self_check: str | None  # trạng thái tầng 3 (CheckState) của điều kiện
    excel: str  # "passed" | "failed" | "not_run": kết quả trên Excel qua các lần chạy thử
    requirement: Requirement
    message: str
    waiver: str | None

    def to_dict(self) -> Json:
        return {
            "key": self.key,
            "kind": self.kind,
            "path": self.path,
            "block_id": self.block_id,
            "step_id": self.step_id,
            "type": self.type,
            "self_check": self.self_check,
            "excel": self.excel,
            "requirement": self.requirement.value,
            "message": self.message,
            "waiver": self.waiver,
        }


def _requirement(state: CheckState, excel: str, waiver: str | None) -> Requirement:
    if state == CheckState.PASSED:
        return Requirement.OK
    if state == CheckState.NEEDS_EXCEL:
        return Requirement.OK if excel == "passed" else Requirement.NEEDS_PREVIEW
    if state == CheckState.NO_DATA and excel == "passed":
        return Requirement.OK
    return Requirement.WAIVED if waiver else Requirement.NEEDS_WAIVER


def stored_waivers(version: ScriptVersion) -> dict[str, str]:
    """Ghi chú miễn trừ đã lưu ở lần gửi duyệt gần nhất (bị từ chối thì dùng lại khi gửi lần sau)."""
    submission = (version.self_check_report or {}).get("submission") or {}
    return dict(submission.get("waivers") or {})


@workbook_job
def _evaluate(
    db: Session, store: FileStore, version: ScriptVersion, waivers: Mapping[str, str]
) -> tuple[Json, Json]:
    """(Kết quả kiểm điều kiện gửi duyệt, báo cáo tự kiểm 3 tầng để lưu vào phiên bản)."""
    report, blocking = script_service.validation_report(version.content)
    runs = db.scalar(select(func.count()).where(ScriptPreviewRun.version_id == version.id)) or 0
    check: Json = {
        "version_id": version.id,
        "ready": False,
        "schema_ok": report["schema_ok"],
        "blocking": blocking,
        "items": [],
        "warnings": [],
        "preview_runs": runs,
        "submission": (version.self_check_report or {}).get("submission"),
    }
    if not report["schema_ok"]:
        return check, report
    exercise = db.get(Exercise, version.exercise_id)
    if exercise is None:
        raise NotFoundError("Không tìm thấy bài tập", code="exercise_not_found")
    locate, doc = preview_run_service.locator(db, version)

    def located(v1: str) -> tuple[str, str | None]:
        path = locate(v1)
        return path, block_at(doc, path) if path else None

    items: list[Item] = []

    def finding(message: str, step_id: str | None, path: str) -> None:
        key = FINDING_PREFIX + message
        waiver = waivers.get(key)
        requirement = Requirement.WAIVED if waiver else Requirement.NEEDS_WAIVER
        block_id = block_at(doc, path) if path else None
        items.append(
            Item(key, "finding", path, block_id, step_id, None, None, "not_run", requirement, message, waiver)
        )

    try:
        self_check = self_check_files(version.content, *script_service.exercise_files(store, exercise))
    except FILE_ERRORS as exc:
        finding(f"Không đọc được file đề hoặc đáp án để tự kiểm: {exc}", None, "")
    else:
        report |= self_check.to_dict()
        excel = preview_run_service.excel_statuses(db, version)
        step_index = {step["id"]: i for i, step in enumerate(version.content["steps"])}
        for outcome in self_check.checks:
            if outcome.step_id is None:
                key = f"/global_checks/{outcome.check_index}"
            else:
                key = f"/steps/{step_index[outcome.step_id]}/checks/{outcome.check_index}"
            state, message = check_state(outcome)
            on_excel = excel.get(key, "not_run")
            waiver = waivers.get(key)
            requirement = _requirement(state, on_excel, waiver)
            path, block_id = located(key)
            items.append(
                Item(
                    key,
                    "check",
                    path,
                    block_id,
                    outcome.step_id,
                    outcome.type,
                    state.value,
                    on_excel,
                    requirement,
                    message,
                    waiver if requirement == Requirement.WAIVED else None,
                )
            )
        for message in general_messages(self_check.errors):
            step = step_of(message)
            finding(message, step, locate(f"/steps/{step_index[step]}") if step in step_index else "")
        check["warnings"] = general_messages(self_check.warnings)
    check["items"] = [item.to_dict() for item in items]
    check["ready"] = not blocking and all(item.requirement not in BLOCKING for item in items)
    return check, report


def submission_check(db: Session, store: FileStore, version: ScriptVersion) -> Json:
    """Kiểm điều kiện gửi duyệt (không đổi gì), dùng ghi chú miễn trừ đã lưu: giảng viên xem trước khi gửi,
    người duyệt xem bằng chứng."""
    return _evaluate(db, store, version, stored_waivers(version))[0]


def submit(
    db: Session, store: FileStore, version: ScriptVersion, waivers: Mapping[str, str] | None = None
) -> ScriptVersion:
    """Gửi duyệt (draft → pending_review) nếu đủ điều kiện; `waivers` (khóa → ghi chú) thay ghi chú đã lưu."""
    target = script_service.transition(version, "submit")
    previous = (version.self_check_report or {}).get("submission")
    check, report = _evaluate(db, store, version, stored_waivers(version) if waivers is None else waivers)
    if previous is not None:
        report["submission"] = previous
    version.self_check_report = report
    if check["blocking"]:
        db.commit()
        errors = [{"path": "/self_check", "message": message} for message in check["blocking"]]
        raise ConflictError(
            "Kịch bản chưa qua tự kiểm, sửa rồi gửi duyệt lại", code="self_check_failed", errors=errors
        )
    blocked = [item for item in check["items"] if item["requirement"] in BLOCKING]
    if blocked:
        db.commit()
        errors = [{"path": item["key"], "message": _blocked_message(item)} for item in blocked]
        raise ConflictError(
            f"Chưa đủ điều kiện gửi duyệt: còn {len(blocked)} chỗ cần chạy thử trên Excel"
            " hoặc ghi chú miễn trừ",
            code="submission_blocked",
            errors=errors,
        )
    report["submission"] = {
        "submitted_at": utcnow().isoformat(),
        "waivers": {
            item["key"]: item["waiver"] for item in check["items"] if item["requirement"] == "waived"
        },
    }
    version.self_check_report = report
    version.status = target
    db.commit()
    return version


def _blocked_message(item: Json) -> str:
    if item["requirement"] == Requirement.NEEDS_PREVIEW:
        return "chỉ chấm được trên Excel: cần một lần chạy thử đạt điều kiện này ở đúng phiên bản"
    return f"cần sửa hoặc ghi chú miễn trừ: {item['message']}"
