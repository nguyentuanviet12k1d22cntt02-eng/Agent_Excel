"""Ghi kết quả chạy thử để gửi Backend (GĐ8 bước 8.3): phiên chạy thử thật trên bài b22."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from excel_core.checks import reference_requests
from excel_core.readers import full_request, read_workbook
from excel_core.script import find_schema_file
from excel_core.snapshot import snapshot_to_dict
from tutor_desktop.agent.preview_record import RunRecorder, language_tag
from tutor_desktop.agent.preview_session import PreviewSession

B22 = Path(__file__).resolve().parents[3] / "packages" / "excel_core" / "tests" / "fixtures" / "b22"
SCRIPT = json.loads((find_schema_file().parent / "examples" / "b22-ham-tinh-tong.json").read_text("utf-8"))
START = datetime(2026, 12, 2, 8, 0, tzinfo=UTC)


def session() -> PreviewSession:
    checks = [*SCRIPT["global_checks"], *(c for s in SCRIPT["steps"] for c in s["checks"])]
    files = {"starter": B22 / "de.xlsx", "solution": B22 / "dap-an.xlsx"}
    references = {
        source: snapshot_to_dict(read_workbook(files[source], request))
        for source, request in reference_requests(checks, SCRIPT["exercise"]["sheet"]).items()
    }
    return PreviewSession(SCRIPT, references)


def snapshot(name: str):
    return read_workbook(B22 / name, full_request(B22 / name))


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        now, self.now = self.now, self.now + timedelta(minutes=5)
        return now


def test_nothing_evaluated_means_every_step_not_reached():
    recorder = RunRecorder(SCRIPT, Clock())
    assert not recorder.evaluated
    payload = recorder.payload()
    assert payload["started_at"] == "2026-12-02T08:00:00+00:00"
    assert payload["finished_at"] == "2026-12-02T08:05:00+00:00"
    assert {s["status"] for s in payload["results"]["steps"]} == {"not_reached"}
    assert payload["results"]["global_checks"] == [
        {"index": 0, "type": "data_unchanged", "status": "not_reached"}
    ]


def test_run_records_failed_then_passed_step_and_untouched_steps():
    preview, recorder = session(), RunRecorder(SCRIPT, Clock())
    recorder.set_excel("16.0.20326", 1066)
    recorder.note(preview.evaluate(snapshot("de.xlsx")))  # chưa làm gì: bước 1 chưa đạt
    first = recorder.payload()["results"]["steps"][0]
    assert first["status"] == "failed"
    assert {c["status"] for c in first["checks"]} == {"failed"}

    recorder.note(preview.evaluate(snapshot("dap-an.xlsx")))  # làm xong bước 1, phiên sang bước 2
    payload = recorder.payload()
    assert (payload["excel_build"], payload["ui_language"]) == ("16.0.20326", "vi-VN")
    steps = payload["results"]["steps"]
    assert [s["status"] for s in steps] == ["passed", "not_reached", "not_reached"]
    assert [c["status"] for c in steps[0]["checks"]] == ["passed"] * len(SCRIPT["steps"][0]["checks"])
    assert [c["type"] for c in steps[0]["checks"]] == [c["type"] for c in SCRIPT["steps"][0]["checks"]]
    assert payload["results"]["global_checks"][0]["status"] == "passed"
    assert payload["results"]["finished"] is False

    # Đã đạt một lần thì giữ: quay lại file đề (xóa kết quả) không làm mất bằng chứng của bước 1
    recorder.note(preview.evaluate(snapshot("de.xlsx")))
    assert recorder.payload()["results"]["steps"][0]["checks"][0]["status"] == "passed"


def test_language_tag_keeps_unknown_ids():
    assert (language_tag(1033), language_tag(1066), language_tag(1031)) == ("en-US", "vi-VN", "1031")
