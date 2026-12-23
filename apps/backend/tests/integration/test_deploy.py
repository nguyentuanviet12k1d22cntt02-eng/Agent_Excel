"""Triển khai trên máy chủ không có ổ đĩa lâu dài (T8.2): kho file trong CSDL, thư viện bài công khai,
chuyển dữ liệu từ dev.db sang CSDL khác."""

import hashlib
import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select

from excel_core.readers import read_workbook
from tutor_backend.db.migrate import upgrade_database
from tutor_backend.models import Exercise, StoredFile, User
from tutor_backend.services import data_transfer
from tutor_backend.services.storage import FileStore

EXAMPLE = (
    Path(__file__).resolve().parents[4]
    / "schemas"
    / "tutor-script"
    / "v1"
    / "examples"
    / "b22-ham-tinh-tong.json"
)
CODE = "b22-ham-tinh-tong"


def _publish(client: TestClient, staff: dict, exercise_files) -> dict:
    data = {"code": CODE, "title": "Hàm tính tổng SUM", "sheet_name": "Bài 01"}
    exercise = client.post("/api/v1/exercises", data=data, files=exercise_files("b22"), headers=staff).json()
    content = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    version = client.post(
        f"/api/v1/exercises/{exercise['id']}/scripts", json={"content": content}, headers=staff
    ).json()
    for action in ("submit", "approve", "publish"):
        assert client.post(f"/api/v1/scripts/{version['id']}/{action}", headers=staff).status_code == 200
    return exercise


@pytest.fixture
def staff(make_user: Callable[..., User], auth) -> dict[str, str]:
    return auth(make_user("teacher"))


def test_database_store_survives_an_empty_disk(app, tmp_path: Path):
    """Render gói Free: khởi động lại là thư mục kho trống, file phải đọc lại được từ CSDL."""
    engine = app.state.engine
    first = FileStore(tmp_path / "may-1", engine)
    first.save("exercises/x/de.xlsx", b"PK-de")
    (tmp_path / "may-1" / "exercises" / "x" / "ban-ghi-thang.xlsx").write_bytes(b"PK-phat-hanh")
    first.persist("exercises/x/ban-ghi-thang.xlsx")

    restarted = FileStore(tmp_path / "may-2", engine)
    assert restarted.path("exercises/x/de.xlsx").read_bytes() == b"PK-de"
    assert restarted.path("exercises/x/ban-ghi-thang.xlsx").read_bytes() == b"PK-phat-hanh"
    assert not restarted.path("exercises/x/chua-co.xlsx").exists()

    restarted.save("exercises/x/de.xlsx", b"PK-de-moi")  # ghi đè
    assert FileStore(tmp_path / "may-3", engine).path("exercises/x/de.xlsx").read_bytes() == b"PK-de-moi"
    restarted.delete("exercises/x/de.xlsx")
    restarted.delete_dir("exercises/x")
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(StoredFile)) == 0


def test_two_requests_can_save_the_same_new_file(app, tmp_path: Path):
    """Hai yêu cầu cùng dựng một file chưa có: PostgreSQL từng báo trùng khóa và API trả 500."""
    engine, workers = app.state.engine, 4
    barrier = Barrier(workers)

    def save(worker: int) -> None:
        store = FileStore(tmp_path / f"may-{worker}", engine)
        for number in range(10):
            barrier.wait(timeout=30)
            store.save(f"exercises/x/{number}.json", b"{}")

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(save, range(workers)))
    with engine.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(StoredFile)) == 10


def test_library_api_is_public_and_matches_checksums(
    client: TestClient, staff: dict, exercise_files, tmp_path
):
    _publish(client, staff, exercise_files)

    response = client.get("/api/v1/library/catalog.json")  # không gửi token
    assert response.status_code == 200
    (lesson,) = response.json()["lessons"]
    assert (lesson["code"], lesson["revision"], len(lesson["steps"])) == (CODE, 1, 3)

    starter = client.get(f"/api/v1/library/{lesson['starter_file']}")
    script = client.get(f"/api/v1/library/{lesson['script_file']}")
    assert hashlib.sha256(starter.content).hexdigest() == lesson["starter_sha256"]
    assert hashlib.sha256(script.content).hexdigest() == lesson["script_sha256"]
    saved = tmp_path / "de.xlsx"
    saved.write_bytes(starter.content)
    assert read_workbook(saved).exercise_id == CODE
    assert set(script.json()["references"]) == {"starter", "solution"}

    assert client.get(f"/api/v1/library/{CODE}-ban-9.xlsx").status_code == 404
    assert client.get("/api/v1/library/..%2Fdev.db").status_code in (404, 422)


def test_transfer_copies_rows_and_files(
    client: TestClient, staff: dict, exercise_files, app, settings, tmp_path
):
    _publish(client, staff, exercise_files)
    target_url = f"sqlite:///{(tmp_path / 'dich.db').as_posix()}"
    upgrade_database(target_url, configure_logger=False)
    target = create_engine(target_url)
    target_store = FileStore(tmp_path / "bo-dem", target)
    try:
        source_store = FileStore(
            settings.files_dir, app.state.engine if settings.store_files_in_database else None
        )
        report = data_transfer.transfer(app.state.engine, target, settings.files_dir, target_store)
        assert report.rows["exercises"] == 1 and report.rows["users"] >= 1
        assert report.files >= 3  # đề, đáp án, file đề đã phát hành
        with target.connect() as connection:
            assert connection.scalar(select(Exercise.code)) == CODE
            stored = set(connection.scalars(select(StoredFile.path)))
        assert {relative for relative in source_store.local_files()} <= stored

        with pytest.raises(data_transfer.ConflictError):  # đích đã có dữ liệu
            data_transfer.transfer(app.state.engine, target, None, target_store)
        again = data_transfer.transfer(app.state.engine, target, None, target_store, replace=True)
        assert again.rows["exercises"] == 1
    finally:
        target.dispose()
