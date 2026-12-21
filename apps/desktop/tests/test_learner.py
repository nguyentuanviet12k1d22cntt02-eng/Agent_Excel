"""Chuẩn bị bài cho học viên (T7.4): tải đề và kịch bản, giữ bài làm dở, cất bài cũ, dùng bản lưu khi
mất mạng."""

from pathlib import Path
from typing import Any

import pytest

from tutor_desktop.api_client.client import ApiError
from tutor_desktop.learner import prepare_exercise
from tutor_desktop.storage.learner_workspace import LearnerWorkspace, WorkspaceError

SCRIPT = {"version_id": "v2", "mode": "tutor", "content": {"steps": []}, "references": {}}


def _assignment(revision: int = 2, mode: str = "tutor") -> dict[str, Any]:
    return {
        "exercise_code": "b22",
        "title": "Hàm SUM",
        "revision": revision,
        "due_at": None,
        "starter_file_url": "/api/v1/exercises/e1/starter-file",
        "mode": mode,
    }


class FakeClient:
    """Thay ApiClient: đếm số lần tải, giả lập 304 và mất mạng."""

    def __init__(self) -> None:
        self.offline = False
        self.downloads = 0
        self.etags_sent: list[str | None] = []

    def published_script(self, code: str, etag: str | None = None) -> tuple[dict, str] | None:
        if self.offline:
            raise ApiError(0, "network", "Không kết nối được máy chủ")
        self.etags_sent.append(etag)
        return None if etag == '"v2"' else (SCRIPT, '"v2"')

    def download(self, path: str, target: Path) -> Path:
        if self.offline:
            raise ApiError(0, "network", "Không kết nối được máy chủ")
        self.downloads += 1
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(f"de-{self.downloads}".encode())
        return target


@pytest.fixture
def workspace(tmp_path: Path) -> LearnerWorkspace:
    return LearnerWorkspace(tmp_path / "Documents" / "Gia sư Excel", tmp_path / "AppData")


def test_first_start_downloads_starter_and_copies_it_to_the_work_file(workspace: LearnerWorkspace) -> None:
    client = FakeClient()

    exercise = prepare_exercise(client, workspace, _assignment())  # type: ignore[arg-type]

    assert exercise.work_file == workspace.work_dir / "b22.xlsx"
    assert exercise.work_file.read_bytes() == b"de-1"
    assert exercise.original_file.read_bytes() == b"de-1"
    assert exercise.script == SCRIPT
    assert exercise.tutored and not exercise.offline and exercise.set_aside is None
    assert exercise.bundle() == {"exercise_title": "Hàm SUM", "exercise_code": "b22", "revision": 2}
    assert workspace.in_progress("b22")


def test_second_start_keeps_unfinished_work_and_reuses_cached_script(workspace: LearnerWorkspace) -> None:
    client = FakeClient()
    first = prepare_exercise(client, workspace, _assignment())  # type: ignore[arg-type]
    first.work_file.write_bytes(b"dang-lam-do")

    again = prepare_exercise(client, workspace, _assignment())  # type: ignore[arg-type]

    assert again.work_file.read_bytes() == b"dang-lam-do"
    assert client.downloads == 1
    assert client.etags_sent == [None, '"v2"']  # lần hai hỏi bằng ETag, máy chủ trả 304
    assert again.script == SCRIPT


def test_restart_sets_old_work_aside_and_starts_from_the_original(workspace: LearnerWorkspace) -> None:
    client = FakeClient()
    first = prepare_exercise(client, workspace, _assignment())  # type: ignore[arg-type]
    first.work_file.write_bytes(b"lam-sai")

    fresh = prepare_exercise(client, workspace, _assignment(), fresh=True)  # type: ignore[arg-type]

    assert fresh.work_file.read_bytes() == b"de-1"
    assert fresh.set_aside is not None and fresh.set_aside.read_bytes() == b"lam-sai"
    assert fresh.set_aside.name.startswith("b22-cu-")


def test_new_published_revision_replaces_old_work(workspace: LearnerWorkspace) -> None:
    client = FakeClient()
    prepare_exercise(client, workspace, _assignment(revision=2)).work_file.write_bytes(b"ban-2")  # type: ignore[arg-type]

    newer = prepare_exercise(client, workspace, _assignment(revision=3))  # type: ignore[arg-type]

    assert newer.work_file.read_bytes() == b"de-2"
    assert newer.set_aside is not None and newer.set_aside.read_bytes() == b"ban-2"
    assert workspace.work_revision("b22") == 3


def test_offline_uses_saved_script_and_files(workspace: LearnerWorkspace) -> None:
    client = FakeClient()
    prepare_exercise(client, workspace, _assignment())  # type: ignore[arg-type]
    client.offline = True

    exercise = prepare_exercise(client, workspace, _assignment())  # type: ignore[arg-type]

    assert exercise.offline
    assert exercise.script == SCRIPT


def test_offline_without_saved_copy_reports_the_network_error(workspace: LearnerWorkspace) -> None:
    client = FakeClient()
    client.offline = True

    with pytest.raises(ApiError, match="Không kết nối"):
        prepare_exercise(client, workspace, _assignment())  # type: ignore[arg-type]


def test_control_group_is_not_tutored(workspace: LearnerWorkspace) -> None:
    exercise = prepare_exercise(FakeClient(), workspace, _assignment(mode="control"))  # type: ignore[arg-type]

    assert not exercise.tutored


def test_corrupt_saved_script_is_ignored(workspace: LearnerWorkspace) -> None:
    path = workspace.data_dir / "kich-ban" / "b22.json"
    path.parent.mkdir(parents=True)
    path.write_text("{hỏng", encoding="utf-8")

    assert workspace.cached_script("b22") is None


def test_work_file_open_in_excel_asks_to_close_it(
    workspace: LearnerWorkspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    prepare_exercise(FakeClient(), workspace, _assignment())  # type: ignore[arg-type]

    def locked(self: Path, target: Path) -> Path:
        raise PermissionError("file đang mở")

    monkeypatch.setattr(Path, "rename", locked)

    with pytest.raises(WorkspaceError, match="Đóng file b22.xlsx"):
        workspace.start_work("b22", 2, fresh=True)
