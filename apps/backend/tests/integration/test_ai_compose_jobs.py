"""Công việc "Soạn bằng AI" chạy nền (GĐ3): tạo, chống trùng, xếp hàng 1 luồng, lỗi, gián đoạn, dọn cũ."""

import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from tutor_backend.ai.llm_client import LLMError, LLMOutputError, LLMResponse, OpenAICompatibleClient
from tutor_backend.api.deps import get_llm_client
from tutor_backend.core.config import Settings
from tutor_backend.core.jobs import InlineJobRunner, ThreadJobRunner
from tutor_backend.main import create_app
from tutor_backend.models import AiComposeJob, AiUsage
from tutor_backend.models.enums import AiComposeStatus
from tutor_backend.services import ai_settings_service, ai_writing_service

FIXTURES = Path(__file__).resolve().parents[4] / "packages/excel_core/tests/fixtures/authoring/cong-thuc"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class FakeAI:
    """Dịch vụ AI giả cho luồng hai khâu (outline + step_writing), có thể chặn hoặc ném lỗi."""

    model = "mo-hinh-thu"

    def __init__(
        self,
        *,
        error: Exception | None = None,
        on_start: threading.Event | None = None,
        release: threading.Event | None = None,
    ) -> None:
        self.error = error
        self.on_start = on_start
        self.release = release
        self._lock = threading.Lock()
        self.active = 0
        self.max_active = 0

    def complete_json(self, system: str, user: str, schema: dict[str, Any], schema_name: str) -> LLMResponse:
        with self._lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        try:
            if self.on_start is not None:
                self.on_start.set()
            if self.release is not None:
                self.release.wait(timeout=5)
            if self.error is not None:
                raise self.error
            payload = json.loads(user.split("\n", 1)[1])
            if schema_name == "outline":
                source_ids = [line["ma"] for line in payload["de_bai"][:1]]
                steps = [
                    {"title": "", "items": [item["ma"]], "sources": source_ids} for item in payload["viec"]
                ]
                return LLMResponse(
                    {"steps": steps, "not_asked": []}, prompt_tokens=100, completion_tokens=50, duration_ms=10
                )
            written = [
                {
                    "id": step["id"],
                    "title": f"AI: {step['ten_hien_tai']}"[:80],
                    "task": "Bạn làm theo yêu cầu ở vùng được khoanh.",
                    "hint1": "Nhớ lại mục đích của bảng tính.",
                    "hint2": "Dùng thẻ Home hoặc gõ công thức bắt đầu bằng dấu =.",
                    "arguments": [],
                }
                for step in payload["buoc_can_viet"]
            ]
            return LLMResponse({"steps": written}, prompt_tokens=100, completion_tokens=50, duration_ms=10)
        finally:
            with self._lock:
                self.active -= 1


def _create_exercise(client: TestClient, headers: dict[str, str], code: str = "ai-nen") -> str:
    files = {
        name: (f"{stem}.xlsx", (FIXTURES / f"{stem}.xlsx").read_bytes(), XLSX)
        for name, stem in (("starter_file", "de"), ("solution_file", "dap-an"))
    }
    data = {"code": code, "title": "Bảng lương", "sheet_name": "Bang_luong"}
    response = client.post("/api/v1/exercises", data=data, files=files, headers=headers)
    assert response.status_code == 201, response.json()
    return str(response.json()["id"])


def _use_ai(client: TestClient, ai: object) -> None:
    client.app.dependency_overrides[get_llm_client] = lambda: ai  # type: ignore[attr-defined]


class RecordingRunner:
    """Bộ chạy chỉ ghi nhận lệnh gửi tới mà chưa chạy: dùng kiểm chống tạo trùng."""

    def __init__(self) -> None:
        self.submitted: list[tuple[Any, tuple[Any, ...]]] = []

    def submit(self, fn: Any, *args: Any) -> None:
        self.submitted.append((fn, args))

    def shutdown(self) -> None:
        return None


def test_create_job_and_fetch_latest_and_by_id(client: TestClient, make_user, auth):
    teacher = auth(make_user("teacher"))
    exercise_id = _create_exercise(client, teacher)
    _use_ai(client, FakeAI())

    missing = client.get(f"/api/v1/exercises/{exercise_id}/ai-compose-jobs/latest", headers=teacher)
    assert (missing.status_code, missing.json()["code"]) == (404, "ai_compose_job_not_found")

    created = client.post(f"/api/v1/exercises/{exercise_id}/ai-compose-jobs", headers=teacher)
    assert created.status_code == 202, created.json()
    job = created.json()
    assert job["exercise_id"] == exercise_id
    assert job["status"] == "done"
    assert job["finished_at"] is not None
    assert job["done_calls"] == job["total_calls"]
    assert job["result"]["ordered"] is True
    assert len(job["result"]["steps"]) == 3
    assert job["result"]["ai"]["model"] == "mo-hinh-thu"

    latest = client.get(f"/api/v1/exercises/{exercise_id}/ai-compose-jobs/latest", headers=teacher)
    assert latest.status_code == 200 and latest.json()["id"] == job["id"]

    fetched = client.get(f"/api/v1/ai-compose-jobs/{job['id']}", headers=teacher)
    assert fetched.status_code == 200 and fetched.json() == job

    unknown = client.get(f"/api/v1/ai-compose-jobs/{uuid.uuid4()}", headers=teacher)
    assert unknown.status_code == 404


def test_unavailable_ai_fails_before_creating_job(client: TestClient, db: Session, make_user, auth):
    teacher = auth(make_user("teacher"))
    exercise_id = _create_exercise(client, teacher)
    _use_ai(client, None)

    response = client.post(f"/api/v1/exercises/{exercise_id}/ai-compose-jobs", headers=teacher)
    assert (response.status_code, response.json()["code"]) == (503, "ai_unavailable")
    assert db.scalars(select(AiComposeJob)).all() == []


@pytest.mark.parametrize("active_status", [AiComposeStatus.QUEUED, AiComposeStatus.RUNNING])
def test_does_not_create_duplicate_when_job_is_active(
    app: FastAPI, client: TestClient, db: Session, make_user, auth, active_status: AiComposeStatus
):
    teacher_user = make_user("teacher")
    teacher = auth(teacher_user)
    exercise_id = _create_exercise(client, teacher)
    _use_ai(client, FakeAI())

    existing = AiComposeJob(
        exercise_id=uuid.UUID(exercise_id),
        user_id=teacher_user.id,
        status=active_status,
        phase="write" if active_status == AiComposeStatus.RUNNING else None,
        done_calls=1,
        total_calls=3,
    )
    db.add(existing)
    db.commit()

    recorder = RecordingRunner()
    previous = app.state.ai_jobs
    app.state.ai_jobs = recorder
    try:
        response = client.post(f"/api/v1/exercises/{exercise_id}/ai-compose-jobs", headers=teacher)
    finally:
        app.state.ai_jobs = previous

    assert response.status_code == 202
    assert response.json()["id"] == str(existing.id)
    assert response.json()["status"] == active_status.value
    assert recorder.submitted == []
    assert len(db.scalars(select(AiComposeJob)).all()) == 1


def test_single_worker_queues_second_exercise_until_first_finishes(
    app: FastAPI, client: TestClient, make_user, auth
):
    teacher = auth(make_user("teacher"))
    ex1 = _create_exercise(client, teacher, code="ai-hang-1")
    ex2 = _create_exercise(client, teacher, code="ai-hang-2")

    started = threading.Event()
    release = threading.Event()
    ai = FakeAI(on_start=started, release=release)
    _use_ai(client, ai)

    runner = ThreadJobRunner(1)
    previous = app.state.ai_jobs
    app.state.ai_jobs = runner
    try:
        first = client.post(f"/api/v1/exercises/{ex1}/ai-compose-jobs", headers=teacher)
        assert first.status_code == 202
        job1_id = first.json()["id"]
        assert started.wait(timeout=5), "Công việc thứ nhất không bắt đầu đúng hạn"

        second = client.post(f"/api/v1/exercises/{ex2}/ai-compose-jobs", headers=teacher)
        assert second.status_code == 202
        job2 = second.json()
        assert job2["status"] == "queued"

        release.set()
        deadline = time.monotonic() + 5
        statuses: dict[str, dict[str, Any]] = {}
        while time.monotonic() < deadline:
            for job_id in (job1_id, job2["id"]):
                statuses[job_id] = client.get(f"/api/v1/ai-compose-jobs/{job_id}", headers=teacher).json()
            if all(item["status"] in ("done", "failed") for item in statuses.values()):
                break
            time.sleep(0.02)

        assert statuses[job1_id]["status"] == "done"
        assert statuses[job2["id"]]["status"] == "done"
        assert ai.max_active == 1
    finally:
        release.set()
        runner.shutdown()
        app.state.ai_jobs = previous


@pytest.mark.parametrize(
    ("error", "expected_code", "expected_fragment", "forbidden"),
    [
        (LLMError("Dịch vụ AI đang quá tải"), "ai_failed", "Dịch vụ AI đang quá tải", None),
        (LLMOutputError("JSON bị cắt"), "ai_failed", "AI trả lời không dùng được", None),
        (
            RuntimeError("bí mật /var/secret"),
            ai_writing_service.UNEXPECTED_ERROR_CODE,
            ai_writing_service.UNEXPECTED_ERROR_MESSAGE,
            "bí mật",
        ),
    ],
)
def test_ai_errors_and_unexpected_errors_are_stored_safely(
    client: TestClient,
    make_user,
    auth,
    error: Exception,
    expected_code: str,
    expected_fragment: str,
    forbidden: str | None,
):
    teacher = auth(make_user("teacher"))
    exercise_id = _create_exercise(client, teacher)
    _use_ai(client, FakeAI(error=error))

    response = client.post(f"/api/v1/exercises/{exercise_id}/ai-compose-jobs", headers=teacher)
    assert response.status_code == 202
    job = response.json()
    assert job["status"] == "failed"
    assert job["result"] is None
    assert job["finished_at"] is not None
    assert job["error_code"] == expected_code
    assert expected_fragment in job["error_message"]
    if forbidden is not None:
        assert forbidden not in job["error_message"]


def test_monthly_token_limit_marks_job_failed_with_quota_code(
    client: TestClient, db: Session, make_user, auth, monkeypatch: pytest.MonkeyPatch
):
    admin = auth(make_user("admin"))
    form = {
        "enabled": True,
        "base_url": "https://ai.test/v1",
        "model": "mo-hinh-thu",
        "api_key": "khoa-bi-mat-123456",
        "monthly_token_limit": 10_000,
    }
    assert client.put("/api/v1/ai/settings", json=form, headers=admin).status_code == 200
    monkeypatch.setattr(
        ai_settings_service,
        "OpenAICompatibleClient",
        lambda **options: OpenAICompatibleClient(
            **options, transport=httpx.MockTransport(lambda _: httpx.Response(500))
        ),
    )
    db.add(
        AiUsage(
            purpose="step_writing",
            model="mo-hinh-thu",
            prompt_tokens=9_500,
            completion_tokens=500,
            duration_ms=10,
            ok=True,
        )
    )
    db.commit()

    exercise_id = _create_exercise(client, admin)
    response = client.post(f"/api/v1/exercises/{exercise_id}/ai-compose-jobs", headers=admin)
    assert response.status_code == 202
    job = response.json()
    assert job["status"] == "failed"
    assert job["error_code"] == "ai_quota_exceeded"
    assert "10.000" in job["error_message"]


def test_startup_marks_active_jobs_interrupted_and_survives_missing_table(
    settings: Settings, client: TestClient, db: Session, make_user, auth, tmp_path: Path
):
    teacher_user = make_user("teacher")
    teacher = auth(teacher_user)
    exercise_id = uuid.UUID(_create_exercise(client, teacher))

    queued = AiComposeJob(exercise_id=exercise_id, user_id=teacher_user.id, status=AiComposeStatus.QUEUED)
    running = AiComposeJob(
        exercise_id=exercise_id,
        user_id=teacher_user.id,
        status=AiComposeStatus.RUNNING,
        phase="outline",
    )
    done = AiComposeJob(exercise_id=exercise_id, user_id=teacher_user.id, status=AiComposeStatus.DONE)
    db.add_all([queued, running, done])
    db.commit()

    restarted = create_app(settings, job_runner=InlineJobRunner())
    try:
        with TestClient(restarted):
            pass
    finally:
        restarted.state.engine.dispose()

    for job_id in (queued.id, running.id):
        refreshed = db.get(AiComposeJob, job_id, populate_existing=True)
        assert refreshed is not None
        assert refreshed.status == AiComposeStatus.FAILED
        assert refreshed.error_code == ai_writing_service.INTERRUPTED_CODE
        assert refreshed.error_message == ai_writing_service.INTERRUPTED_MESSAGE
        assert refreshed.finished_at is not None

    done_refreshed = db.get(AiComposeJob, done.id, populate_existing=True)
    assert done_refreshed is not None and done_refreshed.status == AiComposeStatus.DONE

    # CSDL trống chưa chạy migration: khởi động không được lỗi
    empty_engine = create_engine(f"sqlite:///{(tmp_path / 'empty.db').as_posix()}")
    try:
        assert ai_writing_service.mark_interrupted_jobs(sessionmaker(empty_engine)) == 0
    finally:
        empty_engine.dispose()


def test_permissions_allow_staff_and_forbid_student(client: TestClient, make_user, auth):
    teacher = auth(make_user("teacher"))
    admin = auth(make_user("admin"))
    student = auth(make_user("student"))
    exercise_id = _create_exercise(client, teacher)
    _use_ai(client, FakeAI())

    created = client.post(f"/api/v1/exercises/{exercise_id}/ai-compose-jobs", headers=admin)
    assert created.status_code == 202
    job_id = created.json()["id"]

    assert client.post(f"/api/v1/exercises/{exercise_id}/ai-compose-jobs", headers=student).status_code == 403
    assert (
        client.get(f"/api/v1/exercises/{exercise_id}/ai-compose-jobs/latest", headers=student).status_code
        == 403
    )
    assert client.get(f"/api/v1/ai-compose-jobs/{job_id}", headers=student).status_code == 403


def test_keeps_only_three_most_recent_jobs_per_exercise(client: TestClient, db: Session, make_user, auth):
    teacher = auth(make_user("teacher"))
    exercise_id = _create_exercise(client, teacher)
    _use_ai(client, FakeAI())

    created_ids: list[str] = []
    for _ in range(5):
        response = client.post(f"/api/v1/exercises/{exercise_id}/ai-compose-jobs", headers=teacher)
        assert response.status_code == 202
        created_ids.append(response.json()["id"])

    remaining = db.scalars(
        select(AiComposeJob.id).where(AiComposeJob.exercise_id == uuid.UUID(exercise_id))
    ).all()
    assert len(remaining) == ai_writing_service.MAX_JOBS_PER_EXERCISE
    assert {str(item) for item in remaining} == set(created_ids[-3:])


def test_handled_is_kept_only_for_finished_jobs(client: TestClient, db: Session, make_user, auth):
    teacher = auth(make_user("teacher"))
    exercise_id = _create_exercise(client, teacher)
    _use_ai(client, FakeAI())
    job = client.post(f"/api/v1/exercises/{exercise_id}/ai-compose-jobs", headers=teacher).json()
    assert job["handled_at"] is None
    latest = f"/api/v1/exercises/{exercise_id}/ai-compose-jobs/latest"
    assert client.post(f"/api/v1/ai-compose-jobs/{job['id']}/handled", headers=teacher).status_code == 204
    assert client.get(latest, headers=teacher).json()["handled_at"] is not None

    waiting = AiComposeJob(exercise_id=uuid.UUID(exercise_id), status=AiComposeStatus.RUNNING)
    db.add(waiting)
    db.commit()
    assert client.post(f"/api/v1/ai-compose-jobs/{waiting.id}/handled", headers=teacher).status_code == 204
    assert client.get(latest, headers=teacher).json()["handled_at"] is None
    assert client.post(f"/api/v1/ai-compose-jobs/{uuid.uuid4()}/handled", headers=teacher).status_code == 404


def test_missing_file_fails_the_job_instead_of_hanging(
    client: TestClient, make_user, auth, monkeypatch: pytest.MonkeyPatch
):
    teacher = auth(make_user("teacher"))
    exercise_id = _create_exercise(client, teacher)
    _use_ai(client, FakeAI())

    def broken(*_: object) -> None:
        raise FileNotFoundError("mất file")

    monkeypatch.setattr(ai_writing_service, "_exercise_input", broken)
    job = client.post(f"/api/v1/exercises/{exercise_id}/ai-compose-jobs", headers=teacher).json()
    assert (job["status"], job["error_code"]) == ("failed", "internal_error")
    assert "mất file" not in job["error_message"]


def test_legacy_stored_result_without_new_fields_still_reads(
    client: TestClient, db: Session, make_user, auth
):
    teacher_user = make_user("teacher")
    teacher = auth(teacher_user)
    exercise_id = uuid.UUID(_create_exercise(client, teacher))

    legacy_result = {
        "ordered": True,
        "total_changes": 1,
        "steps": [
            {
                "sheet": "Bang_luong",
                "task": "formula",
                "title": "Tính tổng",
                "changes": [],
                "step": {"id": "s1", "title": "Tính tổng", "blocks": []},
            }
        ],
        "skipped": [],
        "global_checks": [],
        "ai": {
            "model": "mo-hinh-cu",
            "written": 1,
            "notes": [],
            "calls": 2,
            "duration_ms": 100,
            "prompt_tokens": 50,
            "completion_tokens": 20,
        },
    }
    job = AiComposeJob(
        exercise_id=exercise_id,
        user_id=teacher_user.id,
        status=AiComposeStatus.DONE,
        phase="write",
        done_calls=1,
        total_calls=1,
        result=legacy_result,
    )
    db.add(job)
    db.commit()

    fetched = client.get(f"/api/v1/ai-compose-jobs/{job.id}", headers=teacher)
    assert fetched.status_code == 200, fetched.json()
    result = fetched.json()["result"]
    assert result["steps"][0]["status"] == "review"
    assert result["lesson_doubts"] == []
    assert result["uncovered"] == []
