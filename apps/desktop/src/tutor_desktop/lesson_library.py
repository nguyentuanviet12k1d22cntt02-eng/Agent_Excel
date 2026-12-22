r"""Thư viện bài không cần đăng nhập: mở app là thấy các bài có gia sư hướng dẫn.

Backend dựng thư viện từ mọi bài đang phát hành (`services/lesson_library_service.py`): `catalog.json` liệt kê
bài, mỗi bài có file đề và gói kịch bản, tên file kèm số bản phát hành và SHA-256.
App tải `catalog.json` mỗi lần mở, file của bài chỉ tải khi học viên mở bài đó lần đầu và giữ lại trên máy:
mất mạng thì vẫn làm được các bài đã mở trước đó.

Nguồn mặc định là API thư viện của Backend (`<máy chủ>/api/v1/library/`, xem tutor_desktop.server): giảng
viên phát hành bài trên Web là học viên thấy ở lần mở app sau. Đặt biến `TUTOR_LESSON_LIBRARY_URL` để dùng
nguồn khác: một địa chỉ web, hoặc một thư mục trên máy (thư mục `export-lessons`, bản sao trong phòng máy).
"""

import hashlib
import json
import logging
import os
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from tutor_desktop.learner import LearnerExercise
from tutor_desktop.server import server_url
from tutor_desktop.storage.learner_workspace import LearnerWorkspace

logger = logging.getLogger(__name__)

LIBRARY_URL_ENV = "TUTOR_LESSON_LIBRARY_URL"
LIBRARY_FORMAT = 1
CATALOG_FILE = "catalog.json"
# Render gói Free ngủ sau 15 phút không ai dùng, lần gọi đầu chờ máy chủ thức dậy tới khoảng 1 phút
FETCH_TIMEOUT_SECONDS = 90
TUTOR_MODE = "tutor"


class LibraryError(RuntimeError):
    """Không tải được thư viện bài; thông báo tiếng Việt để hiện cho học viên."""


@dataclass(frozen=True)
class Lesson:
    code: str
    title: str
    summary: str
    skills: tuple[str, ...]
    revision: int
    steps: tuple[str, ...]
    starter_file: str
    starter_sha256: str
    script_file: str
    script_sha256: str


@dataclass(frozen=True)
class LessonCatalog:
    lessons: tuple[Lesson, ...]
    offline: bool  # không tải được bản mới, đang dùng danh sách đã lưu trên máy


def parse_catalog(data: Any) -> tuple[Lesson, ...]:
    if not isinstance(data, dict) or data.get("format") != LIBRARY_FORMAT:
        raise LibraryError("Thư viện bài dùng định dạng mới hơn, cập nhật app rồi thử lại.")
    lessons = data.get("lessons")
    if not isinstance(lessons, list):
        raise LibraryError("Danh sách bài bị lỗi.")
    try:
        return tuple(
            Lesson(
                code=str(item["code"]),
                title=str(item["title"]),
                summary=str(item.get("summary") or ""),
                skills=tuple(str(skill) for skill in item.get("skills") or []),
                revision=int(item["revision"]),
                steps=tuple(str(step) for step in item.get("steps") or []),
                starter_file=_file_name(item["starter_file"]),
                starter_sha256=str(item["starter_sha256"]).lower(),
                script_file=_file_name(item["script_file"]),
                script_sha256=str(item["script_sha256"]).lower(),
            )
            for item in lessons
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise LibraryError("Danh sách bài bị lỗi.") from exc


def _file_name(value: Any) -> str:
    """Tên file trong thư viện: chỉ là tên, không có thư mục (không ghi ra ngoài thư mục của app)."""
    name = str(value)
    if not name or name != Path(name).name or name in {".", ".."}:
        raise ValueError(f"Tên file không hợp lệ: {name!r}")
    return name


def library_source(environ: Mapping[str, str] = os.environ) -> str:
    return environ.get(LIBRARY_URL_ENV) or f"{server_url(environ)}/api/v1/library/"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _matches(path: Path, sha256: str) -> bool:
    try:
        return _sha256(path.read_bytes()) == sha256
    except OSError:
        return False


class LessonLibrary:
    """Đọc thư viện bài từ `source` (địa chỉ web hoặc thư mục), lưu bản đã tải vào `cache_dir`."""

    def __init__(self, source: str, cache_dir: Path, *, transport: httpx.BaseTransport | None = None) -> None:
        self.source = source
        self.cache_dir = cache_dir
        self._transport = transport

    def _read(self, name: str) -> bytes:
        if not self.source.startswith(("https://", "http://")):
            try:
                return (Path(self.source) / name).read_bytes()
            except OSError as exc:
                raise LibraryError(f"Không đọc được {name} trong thư mục thư viện bài.") from exc
        url = self.source.rstrip("/") + "/" + name
        try:
            with httpx.Client(
                timeout=FETCH_TIMEOUT_SECONDS, follow_redirects=True, transport=self._transport
            ) as client:
                response = client.get(url)
                response.raise_for_status()
                return response.content
        except httpx.HTTPStatusError as exc:
            raise LibraryError(f"Máy chủ thư viện bài báo lỗi {exc.response.status_code}.") from exc
        except httpx.HTTPError as exc:
            raise LibraryError("Không kết nối được Internet.") from exc

    def catalog(self) -> LessonCatalog:
        """Danh sách bài mới nhất; mất mạng thì dùng danh sách lần trước."""
        cached = self.cache_dir / CATALOG_FILE
        try:
            data = self._read(CATALOG_FILE)
            lessons = parse_catalog(json.loads(data.decode("utf-8")))
        except (LibraryError, ValueError) as exc:
            if not cached.is_file():
                raise LibraryError(
                    f"Chưa tải được danh sách bài. {exc} Kiểm tra mạng rồi bấm Tải lại."
                ) from exc
            logger.warning("Dùng danh sách bài đã lưu: %s", exc)
            try:
                return LessonCatalog(parse_catalog(json.loads(cached.read_text(encoding="utf-8"))), True)
            except (OSError, ValueError) as broken:
                raise LibraryError(f"Chưa tải được danh sách bài. {exc}") from broken
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(data)
        return LessonCatalog(lessons, False)

    def fetch(self, name: str, sha256: str, target: Path) -> Path:
        """File `name` của thư viện ở `target`; đã có đúng file (khớp SHA-256) thì không tải lại."""
        if _matches(target, sha256):
            return target
        data = self._read(name)
        if _sha256(data) != sha256:
            raise LibraryError(f"File {name} tải về bị lỗi (không khớp mã kiểm tra), thử lại sau.")
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".part")
        partial.write_bytes(data)
        partial.replace(target)
        return target

    def script(self, lesson: Lesson) -> dict[str, Any]:
        path = self.fetch(
            lesson.script_file, lesson.script_sha256, self.cache_dir / "kich-ban" / lesson.script_file
        )
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or "content" not in payload or "references" not in payload:
            raise LibraryError(f"Kịch bản của bài {lesson.title} bị lỗi.")
        return payload


def prepare_lesson(
    library: LessonLibrary, workspace: LearnerWorkspace, lesson: Lesson, *, fresh: bool = False
) -> LearnerExercise:
    """Tải file đề và kịch bản của bài (nếu máy chưa có) rồi chuẩn bị file bài làm như bài được giao."""
    script = library.script(lesson)
    original = library.fetch(
        lesson.starter_file, lesson.starter_sha256, workspace.original_file(lesson.code, lesson.revision)
    )
    work, set_aside = workspace.start_work(lesson.code, lesson.revision, fresh=fresh)
    return LearnerExercise(
        code=lesson.code,
        title=lesson.title,
        revision=lesson.revision,
        mode=TUTOR_MODE,
        script=script,
        work_file=work,
        original_file=original,
        set_aside=set_aside,
        offline=False,
    )


def fold(text: str) -> str:
    """Bỏ dấu và hoa thường để tìm: "Hàm TỔNG" và "ham tong" là một."""
    decomposed = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def search(lessons: Sequence[Lesson], text: str) -> list[Lesson]:
    """Lọc bài theo tên, mã, mô tả hoặc tên bước; gõ không dấu cũng tìm được."""
    words = fold(text).split()
    if not words:
        return list(lessons)
    found = []
    for lesson in lessons:
        haystack = fold(" ".join((lesson.title, lesson.code, lesson.summary, *lesson.steps)))
        if all(word in haystack for word in words):
            found.append(lesson)
    return found
