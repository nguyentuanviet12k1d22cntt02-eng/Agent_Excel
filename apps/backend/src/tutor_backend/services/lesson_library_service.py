"""Xuất thư viện bài cho Desktop không cần đăng nhập: mỗi bài đang phát hành thành file đề và gói kịch bản.

Thư mục xuất ra (đưa lên GitHub Releases bằng `scripts/publish_lessons.ps1`):

    catalog.json              danh sách bài: tên, mô tả, kỹ năng, các bước, tên file, SHA-256
    <mã bài>-ban-<bản>.xlsx   file đề đã nhúng mã bài (như học viên tải ở chế độ đăng nhập)
    <mã bài>-ban-<bản>.json   {version_id, content, references}: như `GET /desktop/exercises/{mã}/script`

Tên file có số bản phát hành: phát hành bản mới thì là file mới, Desktop biết bài làm cũ thuộc bản cũ.
"""

import hashlib
import json
import shutil
from collections.abc import Collection
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from tutor_backend.core.errors import NotFoundError
from tutor_backend.db.base import utcnow
from tutor_backend.models import Exercise, ScriptVersion
from tutor_backend.models.enums import ScriptStatus
from tutor_backend.services.desktop_service import reference_snapshots
from tutor_backend.services.storage import FileStore

LIBRARY_FORMAT = 1
CATALOG_FILE = "catalog.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _published(db: Session, codes: Collection[str] | None) -> list[tuple[Exercise, ScriptVersion]]:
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


def _export_lesson(
    store: FileStore, exercise: Exercise, version: ScriptVersion, out_dir: Path
) -> dict[str, Any]:
    stem = f"{exercise.code}-ban-{version.revision}"
    starter = out_dir / f"{stem}.xlsx"
    shutil.copyfile(store.path(str(version.published_file_path)), starter)
    script = out_dir / f"{stem}.json"
    payload = {
        "version_id": str(version.id),
        "content": version.content,
        "references": reference_snapshots(store, exercise, version),
    }
    script.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    meta = version.content.get("exercise", {})
    return {
        "code": exercise.code,
        "title": exercise.title,
        "summary": meta.get("summary", ""),
        "skills": meta.get("skills", []),
        "revision": version.revision,
        "steps": [step.get("title", "") for step in version.content.get("steps", [])],
        "starter_file": starter.name,
        "starter_sha256": _sha256(starter),
        "script_file": script.name,
        "script_sha256": _sha256(script),
    }


def export_library(
    db: Session, store: FileStore, out_dir: Path, codes: Collection[str] | None = None
) -> dict[str, Any]:
    """Ghi file của các bài đang phát hành (tất cả, hoặc chỉ các mã `codes`) và catalog.json vào `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    lessons = [
        _export_lesson(store, exercise, version, out_dir) for exercise, version in _published(db, codes)
    ]
    catalog = {"format": LIBRARY_FORMAT, "generated_at": utcnow().isoformat(), "lessons": lessons}
    (out_dir / CATALOG_FILE).write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    return catalog
