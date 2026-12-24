"""Mã hóa bí mật lưu trong CSDL (khóa API của dịch vụ AI).

Khóa mã hóa suy ra từ `JWT_SECRET`, chỉ có ở biến môi trường của máy chủ: đọc được CSDL thôi thì không giải mã
được. Đổi `JWT_SECRET` thì bí mật cũ không đọc được nữa, phải nhập lại.
"""

import base64

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from tutor_backend.core.config import Settings

_KEY_BYTES = 32
_PURPOSE = b"tutor-backend/stored-secret/v1"  # tách khỏi việc ký JWT dùng cùng JWT_SECRET


class SecretUnreadableError(ValueError):
    """Bí mật đã lưu không giải mã được (JWT_SECRET đã đổi hoặc dữ liệu hỏng)."""


def encrypt_secret(plain: str, settings: Settings) -> str:
    return _box(settings).encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str, settings: Settings) -> str:
    try:
        return _box(settings).decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken, UnicodeError:
        raise SecretUnreadableError("Không giải mã được bí mật đã lưu") from None


def _box(settings: Settings) -> Fernet:
    if settings.jwt_secret is None:  # Settings luôn điền khóa tạm; tới đây là lỗi cấu hình
        raise RuntimeError("Chưa có JWT_SECRET")
    derived = HKDF(algorithm=SHA256(), length=_KEY_BYTES, salt=None, info=_PURPOSE).derive(
        settings.jwt_secret.get_secret_value().encode("utf-8")
    )
    return Fernet(base64.urlsafe_b64encode(derived))
