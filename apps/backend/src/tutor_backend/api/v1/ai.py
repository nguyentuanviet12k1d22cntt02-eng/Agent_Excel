"""/ai: trạng thái và cấu hình dịch vụ AI. Khóa API chỉ nhận vào, không API nào trả ra."""

from fastapi import APIRouter

from tutor_backend.api.deps import Admin, AppSettings, DbSession, Llm, SessionFactory, Staff
from tutor_backend.schemas.ai import AiSettingsOut, AiSettingsUpdate, AiStatus, AiTestResult
from tutor_backend.services import ai_settings_service

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/status", summary="Máy chủ đã bật dịch vụ AI viết lời chưa")
def ai_status(llm: Llm, _: Staff) -> AiStatus:
    return AiStatus(available=llm is not None, model=llm.model if llm is not None else None)


@router.get("/settings", summary="Cấu hình dịch vụ AI và số token đã dùng trong tháng")
def get_ai_settings(db: DbSession, settings: AppSettings, _: Admin) -> AiSettingsOut:
    return ai_settings_service.settings_out(db, settings)


@router.put("/settings", summary="Lưu cấu hình dịch vụ AI (không gửi khóa thì giữ khóa cũ)")
def put_ai_settings(
    body: AiSettingsUpdate, db: DbSession, settings: AppSettings, user: Admin
) -> AiSettingsOut:
    return ai_settings_service.save_settings(db, settings, body, user)


@router.delete("/settings/key", summary="Xóa khóa API đã lưu và tắt AI")
def delete_ai_key(db: DbSession, settings: AppSettings, user: Admin) -> AiSettingsOut:
    return ai_settings_service.delete_key(db, settings, user)


@router.post("/settings/test", summary="Gọi thử dịch vụ AI bằng cấu hình đã lưu")
def test_ai_settings(
    db: DbSession, settings: AppSettings, sessions: SessionFactory, user: Admin
) -> AiTestResult:
    return ai_settings_service.try_connection(db, settings, sessions, user)
