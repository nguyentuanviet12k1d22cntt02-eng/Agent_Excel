"""Lệnh `export-lessons`: xuất bài đang phát hành thành thư viện bài cho Desktop không đăng nhập."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event

from excel_core.readers import read_workbook
from excel_core.script import validate_script
from tutor_backend.__main__ import main
from tutor_backend.core.config import Settings
from tutor_backend.models import User
from tutor_backend.services import desktop_service, lesson_library_service, storage

EXAMPLE = (
    Path(__file__).resolve().parents[4]
    / "schemas"
    / "tutor-script"
    / "v1"
    / "examples"
    / "b22-ham-tinh-tong.json"
)
CODE = "b22-ham-tinh-tong"


@pytest.fixture
def staff(make_user: Callable[..., User], auth) -> dict[str, str]:
    return auth(make_user("teacher"))


def _exercise(client: TestClient, staff: dict, exercise_files, code: str, *, publish: bool) -> dict:
    data = {"code": code, "title": f"Bài {code}", "sheet_name": "Bài 01"}
    exercise = client.post("/api/v1/exercises", data=data, files=exercise_files("b22"), headers=staff).json()
    content = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    content["exercise"]["id"] = code
    version = client.post(
        f"/api/v1/exercises/{exercise['id']}/scripts", json={"content": content}, headers=staff
    ).json()
    for action in ("submit", "approve", "publish") if publish else ("submit",):
        assert client.post(f"/api/v1/scripts/{version['id']}/{action}", headers=staff).status_code == 200
    return exercise


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_export_writes_published_lessons_only(
    client: TestClient, staff: dict, exercise_files, settings: Settings, tmp_path: Path
):
    _exercise(client, staff, exercise_files, CODE, publish=True)
    _exercise(client, staff, exercise_files, "b22-chua-phat-hanh", publish=False)
    out = tmp_path / "thu-vien"

    assert main(["export-lessons", "--out", str(out)], settings) == 0

    catalog = json.loads((out / "catalog.json").read_text(encoding="utf-8"))
    assert catalog["format"] == 1
    (lesson,) = catalog["lessons"]
    assert (lesson["code"], lesson["title"], lesson["revision"]) == (CODE, f"Bài {CODE}", 1)
    assert lesson["summary"].startswith("Tính Tổng tiền")
    assert lesson["skills"] == ["formula_basics", "function_math_stat"]
    assert lesson["steps"][0] == "Tổng tiền ngày đầu tiên"
    starter, script = out / lesson["starter_file"], out / lesson["script_file"]
    assert starter.name == f"{CODE}-ban-1.xlsx"
    assert (_sha256(starter), _sha256(script)) == (lesson["starter_sha256"], lesson["script_sha256"])
    assert read_workbook(starter).exercise_id == CODE  # file đề đã nhúng mã bài như khi học viên tải
    payload = json.loads(script.read_text(encoding="utf-8"))
    assert validate_script(payload["content"]).ok
    assert set(payload["references"]) == {"starter", "solution"}


def test_export_selected_codes_and_unknown_code(
    client: TestClient, staff: dict, exercise_files, settings: Settings, tmp_path: Path
):
    _exercise(client, staff, exercise_files, CODE, publish=True)
    _exercise(client, staff, exercise_files, "b22-ban-hai", publish=True)

    assert main(["export-lessons", "--out", str(tmp_path / "a"), "--code", "b22-ban-hai"], settings) == 0
    catalog = json.loads((tmp_path / "a" / "catalog.json").read_text(encoding="utf-8"))
    assert [lesson["code"] for lesson in catalog["lessons"]] == ["b22-ban-hai"]

    assert main(["export-lessons", "--out", str(tmp_path / "b"), "--code", "khong-co"], settings) == 1
    assert not (tmp_path / "b" / "catalog.json").exists()


def test_catalog_after_restart_does_not_read_excel_again(
    client: TestClient, staff: dict, exercise_files, monkeypatch: pytest.MonkeyPatch
):
    """Máy chủ gói Free ngủ rồi khởi động lại: gói đã lưu lúc phát hành phải dùng lại được ngay."""
    exercise = _exercise(client, staff, exercise_files, CODE, publish=False)
    (version,) = client.get(f"/api/v1/exercises/{exercise['id']}/scripts", headers=staff).json()
    # Chạy thử trước đã nạp gói vào bộ nhớ: phát hành vẫn phải lưu xuống kho
    url = f"/api/v1/scripts/{version['id']}"
    assert client.get(f"{url}/preview-bundle", headers=staff).status_code == 200
    for action in ("approve", "publish"):
        assert client.post(f"{url}/{action}", headers=staff).status_code == 200
    before = client.get("/api/v1/library/catalog.json").json()["lessons"]
    desktop_service._reference_cache.clear()

    def fail(*_: object) -> None:
        raise AssertionError("đọc lại file Excel")

    monkeypatch.setattr(desktop_service, "read_workbook", fail)
    after = client.get("/api/v1/library/catalog.json").json()["lessons"]
    assert after == before  # cả SHA-256 của gói kịch bản


def test_catalog_on_empty_disk_uses_few_queries(
    client: TestClient, staff: dict, exercise_files, app: FastAPI, settings: Settings, tmp_path: Path
):
    """Render gói Free khởi động lại là mất ổ đĩa: số lượt hỏi CSDL không được tăng theo số bài."""
    engine = app.state.engine
    codes = [CODE, "b22-ban-hai", "b22-ban-ba"]
    for code in codes:
        _exercise(client, staff, exercise_files, code, publish=True)
    before = client.get("/api/v1/library/catalog.json").json()["lessons"]
    source = storage.FileStore(settings.files_dir, engine)
    for relative in source.local_files():
        source.persist(relative)
    empty = storage.FileStore(tmp_path / "may-moi", engine)
    statements: list[str] = []

    def record(_c: object, _cur: object, statement: str, *_: object) -> None:
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        with app.state.session_factory() as db:
            after = lesson_library_service.catalog(db, empty)["lessons"]
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert after == before
    assert len([s for s in statements if s.startswith("SELECT")]) == 2
    with app.state.session_factory() as db:
        for lesson in after:
            for kind in ("starter", "script"):
                _, path = lesson_library_service.lesson_file(db, empty, lesson[f"{kind}_file"])
                assert _sha256(path) == lesson[f"{kind}_sha256"]


def test_exercise_list_query_count_does_not_grow_with_exercises(
    client: TestClient, staff: dict, exercise_files, app: FastAPI
):
    """CSDL ở xa: hỏi riêng từng bài và tải cả nội dung kịch bản thì danh sách 60 bài mất 50 giây."""
    statements: list[str] = []

    def record(_c: object, _cur: object, statement: str, *_: object) -> None:
        statements.append(statement)

    def listed() -> tuple[int, list[dict]]:
        statements.clear()
        event.listen(app.state.engine, "before_cursor_execute", record)
        try:
            body = client.get("/api/v1/exercises", headers=staff).json()
        finally:
            event.remove(app.state.engine, "before_cursor_execute", record)
        assert not any("script_versions.content" in s or "script_versions.authoring" in s for s in statements)
        return len(statements), body

    first = _exercise(client, staff, exercise_files, CODE, publish=True)
    one, _ = listed()
    _exercise(client, staff, exercise_files, "b22-ban-hai", publish=True)
    _exercise(client, staff, exercise_files, "b22-ban-ba", publish=False)
    three, body = listed()
    assert three == one
    assert len(body) == 3
    by_code = {item["code"]: item for item in body}
    assert by_code[CODE] == client.get(f"/api/v1/exercises/{first['id']}", headers=staff).json()
    assert by_code[CODE]["published_version"] == by_code[CODE]["latest_version"]
    assert by_code["b22-ban-ba"]["published_version"] is None


def test_lesson_published_before_saved_files_is_rebuilt(
    client: TestClient, staff: dict, exercise_files, settings: Settings
):
    exercise = _exercise(client, staff, exercise_files, CODE, publish=True)
    before = client.get("/api/v1/library/catalog.json").json()["lessons"]
    saved = list((settings.files_dir / "exercises" / exercise["id"]).glob("thu-vien-*"))
    assert len(saved) == 2
    for path in saved:
        path.unlink()
    script = client.get(f"/api/v1/library/{before[0]['script_file']}")
    assert hashlib.sha256(script.content).hexdigest() == before[0]["script_sha256"]
    assert client.get("/api/v1/library/catalog.json").json()["lessons"] == before


def test_renamed_exercise_shows_new_title(client: TestClient, staff: dict, exercise_files):
    exercise = _exercise(client, staff, exercise_files, CODE, publish=True)
    client.patch(f"/api/v1/exercises/{exercise['id']}", json={"title": "Tên mới"}, headers=staff)
    (lesson,) = client.get("/api/v1/library/catalog.json").json()["lessons"]
    assert lesson["title"] == "Tên mới"
