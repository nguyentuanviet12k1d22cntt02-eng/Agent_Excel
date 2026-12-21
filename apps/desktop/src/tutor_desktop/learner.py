"""Chuẩn bị một bài được giao để học viên làm (T7.4): kịch bản đang phát hành, file đề gốc, file bài làm."""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tutor_desktop.api_client.client import ApiClient, ApiError
from tutor_desktop.storage.learner_workspace import CachedScript, LearnerWorkspace

logger = logging.getLogger(__name__)

CONTROL_MODE = "control"  # nhóm đối chứng: làm bài trên Excel, không có gia sư (FR-D15)


@dataclass(frozen=True)
class LearnerExercise:
    code: str
    title: str
    revision: int
    mode: str
    script: Mapping[str, Any]  # version_id, mode, content, references
    work_file: Path
    original_file: Path
    set_aside: Path | None  # bài làm cũ đã cất (làm lại, hoặc giảng viên phát hành bản mới)
    offline: bool  # mất mạng, đang dùng kịch bản đã lưu trên máy

    @property
    def tutored(self) -> bool:
        return self.mode != CONTROL_MODE

    def bundle(self) -> dict[str, Any]:
        """Thông tin bài cho cửa sổ gia sư (cùng khóa với gói chạy thử của giảng viên)."""
        return {"exercise_title": self.title, "exercise_code": self.code, "revision": self.revision}


def prepare_exercise(
    client: ApiClient, workspace: LearnerWorkspace, assignment: Mapping[str, Any], *, fresh: bool = False
) -> LearnerExercise:
    """Tải những gì còn thiếu rồi trả về bài sẵn sàng mở. Lỗi mạng mà máy chưa có bản lưu thì ApiError."""
    code, revision = str(assignment["exercise_code"]), int(assignment["revision"])
    script, offline = _load_script(client, workspace, code)
    original = workspace.original_file(code, revision)
    if not original.is_file():
        partial = original.with_suffix(".part")
        client.download(str(assignment["starter_file_url"]), partial)
        partial.replace(original)
    work, set_aside = workspace.start_work(code, revision, fresh=fresh)
    return LearnerExercise(
        code=code,
        title=str(assignment["title"]),
        revision=revision,
        mode=str(assignment.get("mode") or script.get("mode") or ""),
        script=script,
        work_file=work,
        original_file=original,
        set_aside=set_aside,
        offline=offline,
    )


def _load_script(client: ApiClient, workspace: LearnerWorkspace, code: str) -> tuple[Mapping[str, Any], bool]:
    """Kịch bản đang phát hành; máy đã có đúng bản đó (304) hoặc mất mạng thì dùng bản đã lưu."""
    cached = workspace.cached_script(code)
    try:
        result = client.published_script(code, cached.etag if cached else None)
    except ApiError as exc:
        if exc.code == "network" and cached is not None:
            logger.warning("Mất kết nối, dùng kịch bản đã lưu của bài %s", code)
            return cached.payload, True
        raise
    if result is None:
        if cached is None:
            raise ApiError(0, "script_cache_missing", "Không đọc được kịch bản đã lưu, thử lại sau.")
        return cached.payload, False
    payload, etag = result
    workspace.save_script(code, CachedScript(dict(payload), etag))
    return payload, False
