"""Kết quả chạy thử trên Excel của từng phiên bản (GĐ8 bước 8.3).

Desktop gửi theo kịch bản chạy (bước, điều kiện theo vị trí); khi đọc, Backend biên dịch lại tài liệu soạn của
phiên bản để gắn mỗi điều kiện vào khối sinh ra nó (cùng bảng nguồn với tự kiểm, chấm thử ở 8.1–8.2).
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from excel_core.authoring import compile_authoring
from excel_core.authoring.compile import block_at
from tutor_backend.core.errors import InvalidError
from tutor_backend.models import Exercise, ScriptPreviewRun, ScriptVersion, User
from tutor_backend.schemas.script import PreviewRunCreate
from tutor_backend.services import script_service

type Json = dict[str, Any]

MAX_RUNS = 50  # mỗi phiên bản giữ tối đa bấy nhiêu lần chạy gần nhất khi đọc


def record_run(db: Session, version: ScriptVersion, user: User, body: PreviewRunCreate) -> ScriptPreviewRun:
    steps = {step["id"]: step for step in version.content.get("steps", [])}
    for i, result in enumerate(body.results.steps):
        step = steps.get(result.step_id)
        if step is None:
            raise InvalidError(
                "Kết quả chạy thử không khớp phiên bản",
                code="preview_run_mismatch",
                errors=[
                    {"path": f"/results/steps/{i}/step_id", "message": f"không có bước {result.step_id}"}
                ],
            )
        for check in result.checks:
            if check.index >= len(step["checks"]):
                raise InvalidError(
                    "Kết quả chạy thử không khớp phiên bản",
                    code="preview_run_mismatch",
                    errors=[
                        {
                            "path": f"/results/steps/{i}/checks",
                            "message": f"bước {result.step_id} thiếu điều kiện {check.index}",
                        }
                    ],
                )
    if body.finished_at < body.started_at:
        raise InvalidError(
            "Thời điểm kết thúc trước lúc bắt đầu",
            code="preview_run_invalid",
            errors=[{"path": "/finished_at", "message": "trước started_at"}],
        )
    run = ScriptPreviewRun(
        version_id=version.id,
        user_id=user.id,
        started_at=body.started_at,
        finished_at=body.finished_at,
        excel_build=body.excel_build,
        ui_language=body.ui_language,
        results=body.results.model_dump(mode="json", exclude_none=True),
    )
    db.add(run)
    db.commit()
    return run


def locator(db: Session, version: ScriptVersion) -> tuple[Any, Any]:
    """Hàm đổi vị trí trong kịch bản chạy sang tài liệu soạn ("" khi không biên dịch được), kèm tài liệu."""
    doc = script_service.authoring_of(version)
    exercise = db.get(Exercise, version.exercise_id)
    compiled = compile_authoring(doc, exercise.code) if doc is not None and exercise is not None else None
    if compiled is None or compiled.script is None:
        return (lambda _: ""), doc
    return compiled.authoring_path, doc


def list_runs(db: Session, version: ScriptVersion) -> list[Json]:
    """Các lần chạy thử, mới nhất trước; mỗi điều kiện có thêm `path`, `block_id` trong tài liệu soạn."""
    runs = db.scalars(
        select(ScriptPreviewRun)
        .where(ScriptPreviewRun.version_id == version.id)
        .order_by(ScriptPreviewRun.finished_at.desc())
        .limit(MAX_RUNS)
    ).all()
    locate, doc = locator(db, version)
    index = {step["id"]: s for s, step in enumerate(version.content.get("steps", []))}

    def located(check: Json, v1: str) -> Json:
        path = locate(v1)
        return {**check, "path": path, "block_id": block_at(doc, path) if path else None}

    out = []
    for run in runs:
        results = dict(run.results)
        steps = []
        for step in results.get("steps", []):
            s = index.get(step["step_id"])
            if s is None:
                steps.append(step)
                continue
            steps.append(
                {
                    **step,
                    "path": locate(f"/steps/{s}"),
                    "checks": [located(c, f"/steps/{s}/checks/{c['index']}") for c in step.get("checks", [])],
                }
            )
        results["steps"] = steps
        results["global_checks"] = [
            located(c, f"/global_checks/{c['index']}") for c in results.get("global_checks", [])
        ]
        out.append(
            {
                "id": run.id,
                "version_id": run.version_id,
                "user_id": run.user_id,
                "started_at": run.started_at,
                "finished_at": run.finished_at,
                "excel_build": run.excel_build,
                "ui_language": run.ui_language,
                "results": results,
            }
        )
    return out


def get_version_runs(db: Session, version_id: uuid.UUID) -> list[Json]:
    return list_runs(db, script_service.get_version(db, version_id))


_RANK = {"passed": 2, "failed": 1, "not_evaluable": 1}


def excel_statuses(db: Session, version: ScriptVersion) -> dict[str, str]:
    """Kết quả trên Excel của từng điều kiện qua mọi lần chạy thử phiên bản, theo vị trí trong kịch bản chạy
    (`/steps/<i>/checks/<j>`, `/global_checks/<j>`): `passed` nếu đạt ở một lần bất kỳ, `failed` nếu đã chấm
    tới mà chưa lần nào đạt. Điều kiện chưa chấm tới không có trong kết quả."""
    index = {step["id"]: s for s, step in enumerate(version.content.get("steps", []))}
    out: dict[str, str] = {}

    def note(path: str, status: str) -> None:
        if _RANK.get(status, 0) > _RANK.get(out.get(path, ""), 0):
            out[path] = "passed" if status == "passed" else "failed"

    for results in db.scalars(
        select(ScriptPreviewRun.results).where(ScriptPreviewRun.version_id == version.id)
    ):
        for check in results.get("global_checks", []):
            note(f"/global_checks/{check['index']}", check["status"])
        for step in results.get("steps", []):
            s = index.get(step["step_id"])
            if s is not None:
                for check in step.get("checks", []):
                    note(f"/steps/{s}/checks/{check['index']}", check["status"])
    return out
