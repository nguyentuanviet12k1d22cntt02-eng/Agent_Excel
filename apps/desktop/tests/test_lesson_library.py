"""Thư viện bài không đăng nhập: đọc catalog.json, tải file của bài (kiểm SHA-256), dùng bản lưu khi
mất mạng."""

import hashlib
import json
from pathlib import Path

import httpx
import pytest

from tutor_desktop.lesson_library import (
    LIBRARY_URL_ENV,
    TUTOR_MODE,
    LessonLibrary,
    LibraryError,
    fold,
    library_source,
    parse_catalog,
    prepare_lesson,
    search,
)
from tutor_desktop.server import SERVER_URL_ENV
from tutor_desktop.storage.learner_workspace import LearnerWorkspace

STARTER = b"PK-de-b22"
SCRIPT = {"version_id": "v1", "content": {"exercise": {"id": "b22"}, "steps": []}, "references": {}}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _publish(folder: Path, *, revision: int = 1, starter: bytes = STARTER) -> dict:
    """Thư mục thư viện như lệnh Backend export-lessons ghi ra (cùng nội dung API /library)."""
    folder.mkdir(parents=True, exist_ok=True)
    script = json.dumps(SCRIPT).encode("utf-8")
    names = {"starter_file": f"b22-ban-{revision}.xlsx", "script_file": f"b22-ban-{revision}.json"}
    (folder / names["starter_file"]).write_bytes(starter)
    (folder / names["script_file"]).write_bytes(script)
    lesson = {
        "code": "b22",
        "title": "Hàm tính tổng SUM",
        "summary": "Tính Tổng tiền bằng SUM.",
        "skills": ["function_math_stat"],
        "revision": revision,
        "steps": ["Tổng tiền ngày đầu tiên", "Dòng TỔNG CỘNG"],
        **names,
        "starter_sha256": _sha(starter),
        "script_sha256": _sha(script),
    }
    catalog = {"format": 1, "generated_at": "2026-12-21T00:00:00", "lessons": [lesson]}
    (folder / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
    return catalog


@pytest.fixture
def workspace(tmp_path: Path) -> LearnerWorkspace:
    return LearnerWorkspace(tmp_path / "Documents", tmp_path / "data" / "hoc-vien")


def test_open_lesson_from_folder_source(tmp_path: Path, workspace: LearnerWorkspace) -> None:
    _publish(tmp_path / "nguon")
    library = LessonLibrary(str(tmp_path / "nguon"), tmp_path / "data" / "thu-vien")

    catalog = library.catalog()
    (lesson,) = catalog.lessons
    exercise = prepare_lesson(library, workspace, lesson)

    assert not catalog.offline
    assert (lesson.title, lesson.steps[1], lesson.skills) == (
        "Hàm tính tổng SUM",
        "Dòng TỔNG CỘNG",
        ("function_math_stat",),
    )
    assert exercise.mode == TUTOR_MODE and exercise.tutored
    assert exercise.script["content"] == SCRIPT["content"]
    assert exercise.work_file.read_bytes() == STARTER
    assert exercise.original_file == workspace.original_file("b22", 1)
    assert workspace.in_progress("b22")


def test_catalog_falls_back_to_saved_copy_when_offline(tmp_path: Path, workspace: LearnerWorkspace) -> None:
    source = tmp_path / "nguon"
    _publish(source)
    cache = tmp_path / "data" / "thu-vien"
    lesson = LessonLibrary(str(source), cache).catalog().lessons[0]
    prepare_lesson(LessonLibrary(str(source), cache), workspace, lesson)

    offline = LessonLibrary(str(tmp_path / "khong-co"), cache)
    catalog = offline.catalog()
    exercise = prepare_lesson(offline, workspace, catalog.lessons[0])  # file đã tải lần trước

    assert catalog.offline
    assert exercise.work_file.read_bytes() == STARTER


def test_first_start_without_network_explains(tmp_path: Path) -> None:
    with pytest.raises(LibraryError, match="Chưa tải được danh sách bài"):
        LessonLibrary(str(tmp_path / "khong-co"), tmp_path / "cache").catalog()


def test_download_with_wrong_checksum_is_rejected(tmp_path: Path, workspace: LearnerWorkspace) -> None:
    source = tmp_path / "nguon"
    _publish(source)
    (source / "b22-ban-1.xlsx").write_bytes(b"file bi sua")
    library = LessonLibrary(str(source), tmp_path / "cache")

    with pytest.raises(LibraryError, match="không khớp mã kiểm tra"):
        prepare_lesson(library, workspace, library.catalog().lessons[0])
    assert not workspace.original_file("b22", 1).exists()
    assert not workspace.in_progress("b22")


def test_new_revision_sets_old_work_aside(tmp_path: Path, workspace: LearnerWorkspace) -> None:
    source, cache = tmp_path / "nguon", tmp_path / "cache"
    _publish(source)
    library = LessonLibrary(str(source), cache)
    prepare_lesson(library, workspace, library.catalog().lessons[0])

    _publish(source, revision=2, starter=b"PK-de-b22-ban-2")
    again = prepare_lesson(library, workspace, library.catalog().lessons[0])

    assert again.revision == 2
    assert again.work_file.read_bytes() == b"PK-de-b22-ban-2"
    assert again.set_aside is not None and again.set_aside.read_bytes() == STARTER


def test_http_source_follows_github_redirect(tmp_path: Path) -> None:
    folder = tmp_path / "nguon"
    _publish(folder)
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if request.url.host == "github.com":
            return httpx.Response(302, headers={"Location": f"https://objects.example/{request.url.path}"})
        name = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, content=(folder / name).read_bytes())

    source = "https://github.com/to-chuc/repo/releases/download/thu-vien-bai/"
    library = LessonLibrary(source, tmp_path / "cache", transport=httpx.MockTransport(handler))

    assert library.catalog().lessons[0].code == "b22"
    assert seen[0] == source + "catalog.json"


def test_http_error_uses_saved_catalog(tmp_path: Path) -> None:
    source = tmp_path / "nguon"
    _publish(source)
    cache = tmp_path / "cache"
    LessonLibrary(str(source), cache).catalog()
    broken = httpx.MockTransport(lambda request: httpx.Response(503))

    catalog = LessonLibrary("https://example.test/thu-vien/", cache, transport=broken).catalog()

    assert catalog.offline and catalog.lessons[0].code == "b22"


@pytest.mark.parametrize(
    "catalog",
    [
        {"format": 2, "lessons": []},
        {"format": 1, "lessons": [{"code": "b22"}]},
        {"format": 1, "lessons": "không phải danh sách"},
        [],
    ],
)
def test_bad_catalog_is_rejected(catalog: dict) -> None:
    with pytest.raises(LibraryError):
        parse_catalog(catalog)


def test_file_names_cannot_leave_the_library_folder(tmp_path: Path) -> None:
    catalog = _publish(tmp_path / "nguon")
    catalog["lessons"][0]["script_file"] = "..\\..\\evil.json"

    with pytest.raises(LibraryError):
        parse_catalog(catalog)


def test_search_ignores_accents_and_case(tmp_path: Path) -> None:
    lessons = parse_catalog(_publish(tmp_path / "nguon"))

    assert fold("Hàm TỔNG Đơn") == "ham tong don"
    assert search(lessons, "ham tong") == list(lessons)
    assert search(lessons, "  ") == list(lessons)
    assert search(lessons, "dòng tổng cộng") == list(lessons)  # tìm cả trong tên bước
    assert search(lessons, "biểu đồ") == []


def test_library_source_can_be_overridden() -> None:
    assert library_source({}) == "https://agent-excel.onrender.com/api/v1/library/"
    assert (
        library_source({SERVER_URL_ENV: "http://127.0.0.1:8000/"}) == "http://127.0.0.1:8000/api/v1/library/"
    )
    assert library_source({LIBRARY_URL_ENV: r"\\phong-may\thu-vien"}) == r"\\phong-may\thu-vien"
