"""Lệnh `export-lessons`: xuất bài đang phát hành thành thư viện bài cho Desktop không đăng nhập."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from excel_core.readers import read_workbook
from excel_core.script import validate_script
from tutor_backend.__main__ import main
from tutor_backend.core.config import Settings
from tutor_backend.models import User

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
