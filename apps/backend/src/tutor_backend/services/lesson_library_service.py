"""Thư viện bài cho Desktop không đăng nhập: mọi bài đang phát hành, mỗi bài một file đề và một gói kịch bản.

Desktop đọc thư viện qua API công khai `GET /api/v1/library/catalog.json` và `GET /api/v1/library/<tên file>`
(`api/v1/library.py`): giảng viên phát hành trên Web là học viên thấy bài ở lần mở app sau. Lệnh
`export-lessons` ghi cùng các file đó ra một thư mục (phòng máy không ra Internet, bản sao trên ổ mạng).

    catalog.json              danh sách bài: tên, mô tả, kỹ năng, các bước, tên file, SHA-256
    <mã bài>-ban-<bản>.xlsx   file đề đã nhúng mã bài (như học viên tải ở chế độ đăng nhập)
    <mã bài>-ban-<bản>.json   {version_id, content, references}: như `GET /desktop/exercises/{mã}/script`

Tên file có số bản phát hành: phát hành bản mới thì là file mới, Desktop biết bài làm cũ thuộc bản cũ.
"""

import hashlib
import json
import re
import shutil
import uuid
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from tutor_backend.core.errors import NotFoundError
from tutor_backend.db.base import utcnow
from tutor_backend.models import Exercise, ScriptVersion
from tutor_backend.models.enums import ScriptStatus
from tutor_backend.services.desktop_service import REFERENCE_FILE_FORMAT, published_references
from tutor_backend.services.storage import FileStore

LIBRARY_FORMAT = 1
CATALOG_FILE = "catalog.json"
FILE_NAME = re.compile(r"^(?P<code>[a-z0-9][a-z0-9-]{2,63})-ban-(?P<revision>\d+)\.(?P<kind>xlsx|json)$")
# Tăng khi đổi dạng của mục danh sách hoặc gói kịch bản: file đã lưu theo số cũ bị bỏ qua và dựng lại
SAVED_FORMAT = 1


@dataclass(frozen=True)
class PublishedLesson:
    """Một bài đang phát hành, không kèm nội dung kịch bản (danh sách bài không cần đọc cột đó)."""

    exercise_id: uuid.UUID
    code: str
    title: str
    version_id: uuid.UUID
    revision: int
    starter_path: str

    @property
    def entry_path(self) -> str:
        return _saved_path(self.exercise_id, self.revision, "muc")

    @property
    def script_path(self) -> str:
        return _saved_path(self.exercise_id, self.revision, "goi")


def _saved_path(exercise_id: uuid.UUID, revision: int, kind: str) -> str:
    return f"exercises/{exercise_id}/thu-vien-{kind}-v{SAVED_FORMAT}.{REFERENCE_FILE_FORMAT}-r{revision}.json"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _published(db: Session, codes: Collection[str] | None = None) -> list[PublishedLesson]:
    query = (
        select(
            Exercise.id,
            Exercise.code,
            Exercise.title,
            ScriptVersion.id,
            ScriptVersion.revision,
            ScriptVersion.published_file_path,
        )
        .join(ScriptVersion, ScriptVersion.exercise_id == Exercise.id)
        .where(ScriptVersion.status == ScriptStatus.PUBLISHED, ScriptVersion.published_file_path.is_not(None))
        .order_by(Exercise.code)
    )
    if codes is not None:
        query = query.where(Exercise.code.in_(codes))
    lessons = [PublishedLesson(*row) for row in db.execute(query)]
    if missing := sorted(set(codes or ()) - {lesson.code for lesson in lessons}):
        raise NotFoundError(
            f"Bài chưa phát hành hoặc không có: {', '.join(missing)}", code="lesson_not_found"
        )
    return lessons


def save_lesson(
    store: FileStore, exercise: Exercise, version: ScriptVersion, starter_path: str
) -> dict[str, Any]:
    """Dựng và lưu gói kịch bản cùng mục danh sách của một bản phát hành; trả về mục danh sách.

    Gọi lúc phát hành, để máy chủ vừa khởi động chỉ việc đọc lại. Tên bài không lưu vì còn đổi được.
    """
    payload = {
        "version_id": str(version.id),
        "content": version.content,
        "references": published_references(store, exercise, version),
    }
    script = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    stem = f"{exercise.code}-ban-{version.revision}"
    meta = version.content.get("exercise", {})
    entry = {
        "summary": meta.get("summary", ""),
        "skills": meta.get("skills", []),
        "steps": [step.get("title", "") for step in version.content.get("steps", [])],
        "starter_file": f"{stem}.xlsx",
        "starter_sha256": _sha256(store.path(starter_path).read_bytes()),
        "script_file": f"{stem}.json",
        "script_sha256": _sha256(script),
    }
    # Gói trước, mục danh sách sau: đã có mục thì chắc chắn có gói
    store.save(_saved_path(exercise.id, version.revision, "goi"), script)
    store.save(
        _saved_path(exercise.id, version.revision, "muc"),
        json.dumps(entry, ensure_ascii=False).encode("utf-8"),
    )
    return entry


def _rebuild(db: Session, store: FileStore, lesson: PublishedLesson) -> dict[str, Any]:
    """Bài phát hành trước khi có file lưu sẵn: dựng một lần rồi lưu."""
    exercise, version = db.get(Exercise, lesson.exercise_id), db.get(ScriptVersion, lesson.version_id)
    if exercise is None or version is None:
        raise NotFoundError("Bài vừa bị xóa", code="lesson_not_found")
    return save_lesson(store, exercise, version, lesson.starter_path)


def _entries(db: Session, store: FileStore, lessons: list[PublishedLesson]) -> list[dict[str, Any]]:
    saved = store.read_many([lesson.entry_path for lesson in lessons])
    result = []
    for lesson in lessons:
        data = saved.get(lesson.entry_path)
        entry = json.loads(data) if data is not None else _rebuild(db, store, lesson)
        result.append({"code": lesson.code, "title": lesson.title, "revision": lesson.revision, **entry})
    return result


def catalog(db: Session, store: FileStore, codes: Collection[str] | None = None) -> dict[str, Any]:
    lessons = _entries(db, store, _published(db, codes))
    return {"format": LIBRARY_FORMAT, "generated_at": utcnow().isoformat(), "lessons": lessons}


def _lesson_path(db: Session, store: FileStore, lesson: PublishedLesson, kind: str) -> Path:
    if kind == "xlsx":
        return store.path(lesson.starter_path)
    path = store.path(lesson.script_path)
    if not path.is_file():
        _rebuild(db, store, lesson)
    return path


def lesson_file(db: Session, store: FileStore, name: str) -> tuple[str, Path]:
    """File đề hoặc gói kịch bản theo tên trong catalog.json."""
    match = FILE_NAME.match(name)
    if match is not None:
        for lesson in _published(db, [match["code"]]):
            if lesson.revision == int(match["revision"]):
                return match["kind"], _lesson_path(db, store, lesson, match["kind"])
    raise NotFoundError("Bài không có trong thư viện hoặc đã có bản phát hành mới", code="lesson_not_found")


def export_library(
    db: Session, store: FileStore, out_dir: Path, codes: Collection[str] | None = None
) -> dict[str, Any]:
    """Ghi file của các bài đang phát hành (tất cả, hoặc chỉ các mã `codes`) và catalog.json vào `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    result = catalog(db, store, codes)
    for lesson, entry in zip(_published(db, codes), result["lessons"], strict=True):
        shutil.copyfile(_lesson_path(db, store, lesson, "xlsx"), out_dir / entry["starter_file"])
        shutil.copyfile(_lesson_path(db, store, lesson, "json"), out_dir / entry["script_file"])
    (out_dir / CATALOG_FILE).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
