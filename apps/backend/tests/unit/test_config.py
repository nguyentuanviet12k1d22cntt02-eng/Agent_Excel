from pathlib import Path

from tutor_backend.core.config import Settings


def test_blank_values_from_env_file_fall_back_to_defaults(tmp_path: Path):
    # .env.example để trống DATABASE_URL, JWT_SECRET: không được hiểu là chuỗi rỗng
    settings = Settings(_env_file=None, database_url="", storage_dir=tmp_path, jwt_secret="")
    assert settings.database_url == f"sqlite:///{(tmp_path / 'dev.db').as_posix()}"
    assert settings.is_sqlite
    assert settings.jwt_secret is not None  # khóa tạm khi chưa đặt
    assert settings.files_dir == tmp_path / "files"


def test_postgres_url_is_kept(tmp_path: Path):
    url = "postgresql+psycopg://tutor:matkhau@localhost:5432/tutor"
    settings = Settings(_env_file=None, database_url=url, storage_dir=tmp_path, jwt_secret="x" * 32)
    assert settings.database_url == url
    assert not settings.is_sqlite


def test_secrets_are_not_printed(tmp_path: Path):
    settings = Settings(
        _env_file=None, storage_dir=tmp_path, jwt_secret="khoa-thu-nghiem-dai-it-nhat-32-ky-tu"
    )
    assert "khoa-thu-nghiem-dai-it-nhat-32-ky-tu" not in repr(settings)


def test_blank_storage_dir_uses_default():
    from tutor_backend.core.config import DEFAULT_STORAGE_DIR

    settings = Settings(_env_file=None, storage_dir="", jwt_secret="x" * 32)
    assert settings.storage_dir == DEFAULT_STORAGE_DIR


def test_supabase_style_postgres_url_gets_psycopg_driver(tmp_path: Path):
    for url in ("postgresql://u:p@pooler.supabase.com:5432/postgres", "postgres://u:p@host:5432/db"):
        settings = Settings(_env_file=None, database_url=url, storage_dir=tmp_path, jwt_secret="x" * 32)
        assert settings.database_url.startswith("postgresql+psycopg://u:p@")
        assert settings.store_files_in_database  # PostgreSQL: file lưu trong CSDL


def test_files_in_database_can_be_forced(tmp_path: Path):
    settings = Settings(_env_file=None, storage_dir=tmp_path, jwt_secret="x" * 32)
    assert not settings.store_files_in_database  # SQLite: file trên ổ đĩa
    forced = Settings(_env_file=None, storage_dir=tmp_path, jwt_secret="x" * 32, files_in_database=True)
    assert forced.store_files_in_database
