"""/library: thư viện bài công khai cho Desktop không đăng nhập (mọi bài đang phát hành)."""

from typing import Annotated

from fastapi import APIRouter, Path
from fastapi.responses import FileResponse, JSONResponse, Response

from tutor_backend.api.deps import DbSession, Store
from tutor_backend.services import lesson_library_service

router = APIRouter(prefix="/library", tags=["library"])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
# Desktop hỏi lại danh sách mỗi lần mở app; file của bài có số bản trong tên nên giữ lâu được
NO_CACHE = {"Cache-Control": "no-cache"}


@router.get("/catalog.json", summary="Danh sách bài đang phát hành (không cần đăng nhập)")
def catalog(db: DbSession, store: Store) -> JSONResponse:
    return JSONResponse(lesson_library_service.catalog(db, store), headers=NO_CACHE)


@router.get("/{file_name}", summary="File đề hoặc gói kịch bản của một bài trong thư viện")
def lesson_file(
    file_name: Annotated[str, Path(pattern=lesson_library_service.FILE_NAME.pattern)],
    db: DbSession,
    store: Store,
) -> Response:
    kind, content = lesson_library_service.lesson_file(db, store, file_name)
    if kind == "xlsx":
        return FileResponse(content, media_type=XLSX, filename=file_name)  # type: ignore[arg-type]
    return Response(content, media_type="application/json")
