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
from collections import OrderedDict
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
from tutor_backend.services.desktop_service import published_references
from tutor_backend.services.storage import FileStore

LIBRARY_FORMAT = 1
CATALOG_FILE = "catalog.json"
FILE_NAME = re.compile(r"^(?P<code>[a-z0-9][a-z0-9-]{2,63})-ban-(?P<revision>\d+)\.(?P<kind>xlsx|json)$")
CACHE_SIZE = 64


@dataclass(frozen=True)
class LessonFiles:
    entry: dict[str, Any]  # một mục của catalog.json
    starter: Path
    script: bytes


# Gói kịch bản dựng một lần cho mỗi bản phát hành (đọc file đề, đáp án để lấy snapshot tham chiếu)
_cache: OrderedDict[uuid.UUID, LessonFiles] = OrderedDict()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _published(db: Session, codes: Collection[str] | None = None) -> list[tuple[Exercise, ScriptVersion]]:
    query = (
        select(Exercise, ScriptVersion)
        .join(ScriptVersion, ScriptVersion.exercise_id == Exercise.id)
        .where(ScriptVersion.status == ScriptStatus.PUBLISHED, ScriptVersion.published_file_path.is_not(None))
        .order_by(Exercise.code)
    )
    rows = [(row[0], row[1]) for row in db.execute(query)]
    if codes is None:
        return rows
    found = {exercise.code for exercise, _ in rows}
    if missing := sorted(set(codes) - found):
        raise NotFoundError(
            f"Bài chưa phát hành hoặc không có: {', '.join(missing)}", code="lesson_not_found"
        )
    return [(exercise, version) for exercise, version in rows if exercise.code in codes]


def lesson_files(store: FileStore, exercise: Exercise, version: ScriptVersion) -> LessonFiles:
    cached = _cache.get(version.id)
    if cached is not None and cached.starter.is_file():
        _cache.move_to_end(version.id)
        return cached
    stem = f"{exercise.code}-ban-{version.revision}"
    starter = store.path(str(version.published_file_path))
    payload = {
        "version_id": str(version.id),
        "content": version.content,
        "references": published_references(store, exercise, version),
    }
    script = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    meta = version.content.get("exercise", {})
    entry = {
        "code": exercise.code,
        "title": exercise.title,
        "summary": meta.get("summary", ""),
        "skills": meta.get("skills", []),
        "revision": version.revision,
        "steps": [step.get("title", "") for step in version.content.get("steps", [])],
        "starter_file": f"{stem}.xlsx",
        "starter_sha256": _sha256(starter.read_bytes()),
        "script_file": f"{stem}.json",
        "script_sha256": _sha256(script),
    }
    files = LessonFiles(entry, starter, script)
    _cache[version.id] = files
    if len(_cache) > CACHE_SIZE:
        _cache.popitem(last=False)
    return files


def catalog(db: Session, store: FileStore, codes: Collection[str] | None = None) -> dict[str, Any]:
    lessons = [lesson_files(store, exercise, version).entry for exercise, version in _published(db, codes)]
    return {"format": LIBRARY_FORMAT, "generated_at": utcnow().isoformat(), "lessons": lessons}


def lesson_file(db: Session, store: FileStore, name: str) -> tuple[str, Path | bytes]:
    """File đề (đường dẫn) hoặc gói kịch bản (nội dung) theo tên trong catalog.json."""
    match = FILE_NAME.match(name)
    if match is not None:
        code, revision, kind = match["code"], int(match["revision"]), match["kind"]
        for exercise, version in _published(db):
            if exercise.code == code and version.revision == revision:
                files = lesson_files(store, exercise, version)
                return kind, files.starter if kind == "xlsx" else files.script
    raise NotFoundError("Bài không có trong thư viện hoặc đã có bản phát hành mới", code="lesson_not_found")


def export_library(
    db: Session, store: FileStore, out_dir: Path, codes: Collection[str] | None = None
) -> dict[str, Any]:
    """Ghi file của các bài đang phát hành (tất cả, hoặc chỉ các mã `codes`) và catalog.json vào `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    result = catalog(db, store, codes)
    for exercise, version in _published(db, codes):
        files = lesson_files(store, exercise, version)
        shutil.copyfile(files.starter, out_dir / files.entry["starter_file"])
        (out_dir / files.entry["script_file"]).write_bytes(files.script)
    (out_dir / CATALOG_FILE).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
