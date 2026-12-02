"""Ghi kết quả một lần chạy thử để gửi Backend (GĐ8 bước 8.3, `POST /scripts/{id}/preview-runs`).

Mỗi lần phiên chấm (`PreviewSession.evaluate`) đưa kết quả vào đây. Một điều kiện của bước tính **đạt trên
Excel** khi đã đạt ít nhất một lần (học viên làm tiếp có thể đổi ô, không làm mất bằng chứng đã kiểm được);
chưa từng đạt thì giữ trạng thái lần chấm gần nhất; chưa chấm tới là `not_reached`. Điều kiện toàn bài lấy
theo lần chấm cuối (đang bị phá là chưa đạt). Chỉ là logic, không gọi COM hay giao diện.
"""

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

from excel_core.checks import CheckStatus
from tutor_desktop.agent.preview_session import Evaluation

# LanguageID giao diện Excel (msoLanguageIDUI) → thẻ ngôn ngữ
LANGUAGES = {1033: "en-US", 1066: "vi-VN"}


def language_tag(language_id: int) -> str:
    return LANGUAGES.get(language_id, str(language_id))


def _now() -> datetime:
    return datetime.now(UTC)


class RunRecorder:
    def __init__(self, script: Mapping[str, Any], clock: Callable[[], datetime] = _now) -> None:
        self._script = script
        self._clock = clock
        self.started_at = clock()
        self.excel_build: str | None = None
        self.ui_language: str | None = None
        self._checks: dict[tuple[int, int], str] = {}  # (bước, điều kiện) → trạng thái
        self._passed: set[int] = set()
        self._seen: set[int] = set()
        self._violated: frozenset[int] | None = None  # điều kiện toàn bài bị phá ở lần chấm cuối
        self.finished = False

    @property
    def evaluated(self) -> bool:
        """Đã chấm ít nhất một lần (chạy thử thật, không phải mở rồi đóng ngay)."""
        return self._violated is not None

    def set_excel(self, build: str, language_id: int | None) -> None:
        self.excel_build = build or None
        self.ui_language = language_tag(language_id) if language_id else None

    def note(self, evaluation: Evaluation) -> None:
        step = evaluation.step_index
        self._seen.add(step)
        for state in evaluation.checks:
            key = (step, state.index)
            if self._checks.get(key) != CheckStatus.PASSED.value:
                self._checks[key] = state.status.value
        if evaluation.advanced:
            self._passed.add(step)
        self._violated = frozenset(state.index for state in evaluation.global_violations)
        self.finished = self.finished or evaluation.finished

    def _step(self, index: int, step: Mapping[str, Any]) -> dict[str, Any]:
        status = "passed" if index in self._passed else "failed" if index in self._seen else "not_reached"
        checks = [
            {"index": i, "type": check["type"], "status": self._checks.get((index, i), "not_reached")}
            for i, check in enumerate(step["checks"])
        ]
        return {"step_id": step["id"], "status": status, "checks": checks}

    def payload(self) -> dict[str, Any]:
        """Thân của `POST /scripts/{version_id}/preview-runs`."""
        violated = self._violated
        global_checks = [
            {
                "index": i,
                "type": check["type"],
                "status": "not_reached" if violated is None else "failed" if i in violated else "passed",
            }
            for i, check in enumerate(self._script.get("global_checks", []))
        ]
        return {
            "started_at": self.started_at.isoformat(),
            "finished_at": self._clock().isoformat(),
            "excel_build": self.excel_build,
            "ui_language": self.ui_language,
            "results": {
                "finished": self.finished,
                "steps": [self._step(i, step) for i, step in enumerate(self._script["steps"])],
                "global_checks": global_checks,
            },
        }
