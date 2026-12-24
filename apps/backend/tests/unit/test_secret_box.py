"""Mã hóa bí mật lưu trong CSDL: giải mã lại đúng, đổi JWT_SECRET thì không đọc được."""

from pathlib import Path

import pytest

from tutor_backend.core.config import Settings
from tutor_backend.core.secret_box import SecretUnreadableError, decrypt_secret, encrypt_secret


def settings(folder: Path, secret: str) -> Settings:
    return Settings(_env_file=None, storage_dir=folder, jwt_secret=secret)


def test_round_trip_and_ciphertext_differs_each_time(tmp_path: Path):
    config = settings(tmp_path, "a" * 40)
    first, second = encrypt_secret("khoa-bi-mat", config), encrypt_secret("khoa-bi-mat", config)
    assert first != second
    assert "khoa-bi-mat" not in first
    assert decrypt_secret(first, config) == decrypt_secret(second, config) == "khoa-bi-mat"


@pytest.mark.parametrize("token", ["", "khong-phai-ma-hoa", "tiếng Việt"])
def test_damaged_value_is_unreadable(tmp_path: Path, token: str):
    with pytest.raises(SecretUnreadableError):
        decrypt_secret(token, settings(tmp_path, "a" * 40))


def test_changed_server_secret_makes_value_unreadable(tmp_path: Path):
    token = encrypt_secret("khoa-bi-mat", settings(tmp_path, "a" * 40))
    with pytest.raises(SecretUnreadableError):
        decrypt_secret(token, settings(tmp_path, "b" * 40))
