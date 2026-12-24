"""Migration Alembic tạo đủ bảng theo ERD và khớp với model (T5.1)."""

from pathlib import Path

from alembic import command
from sqlalchemy import create_engine, inspect

import tutor_backend.models  # noqa: F401 — nạp đủ bảng
from tutor_backend.db.migrate import alembic_config, downgrade_database, upgrade_database

ERD_TABLES = {
    "ai_compose_jobs",
    "ai_settings",
    "ai_usage",
    "users",
    "classes",
    "class_members",
    "class_exercises",
    "textbooks",
    "textbook_chunks",
    "exercise_textbooks",
    "exercises",
    "generation_jobs",
    "script_versions",
    "script_drafts",
    "script_preview_runs",
    "script_templates",
    "stored_files",
    "practice_sessions",
    "step_progress",
    "event_logs",
    "skill_states",
    "survey_responses",
}


def test_migration_creates_every_erd_table(database_url: str):
    engine = create_engine(database_url)
    try:
        tables = set(inspect(engine).get_table_names()) - {"alembic_version"}
    finally:
        engine.dispose()
    assert tables == ERD_TABLES


def test_migration_matches_models(database_url: str):
    # Dùng cùng cấu hình autogenerate với CLI, kể cả phần loại trừ dữ liệu lịch sử.
    command.check(alembic_config(database_url, configure_logger=False))


def test_downgrade_then_upgrade_again(tmp_path: Path):
    url = f"sqlite:///{(tmp_path / 'roundtrip.db').as_posix()}"
    upgrade_database(url, configure_logger=False)
    downgrade_database(url)
    engine = create_engine(url)
    try:
        assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    finally:
        engine.dispose()
    upgrade_database(url, configure_logger=False)


def test_only_one_published_version_per_exercise_is_enforced(database_url: str):
    # Chỉ mục duy nhất có điều kiện (csdl.md 2.3) phải có trong CSDL thật, không chỉ trong model
    engine = create_engine(database_url)
    try:
        indexes = {ix["name"]: ix for ix in inspect(engine).get_indexes("script_versions")}
    finally:
        engine.dispose()
    assert indexes["uq_script_versions_one_published"]["unique"]


def test_0003_marks_existing_drafts_as_legacy_and_downgrades_cleanly(tmp_path: Path):
    """Bản nháp lưu trước 0003 là kịch bản v1: giữ nội dung, đánh dấu tutor-script/1 (soan-thu-cong 5.1)."""
    import json
    import uuid

    from sqlalchemy import text

    url = f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}"
    upgrade_database(url, "0002", configure_logger=False)
    content = {"schema_version": "1", "steps": []}
    engine = create_engine(url)  # SQLite chưa bật PRAGMA foreign_keys: chèn thẳng một hàng bản nháp cũ
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO script_drafts (exercise_id, author_id, edit_token, content, updated_at)"
                    " VALUES (:e, :u, :t, :c, '2026-11-28 00:00:00')"
                ),
                {
                    "e": uuid.uuid4().hex,
                    "u": uuid.uuid4().hex,
                    "t": uuid.uuid4().hex,
                    "c": json.dumps(content),
                },
            )
    finally:
        engine.dispose()
    upgrade_database(url, configure_logger=False)
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            query = "SELECT format, content, issues, saved_count, base_version_id FROM script_drafts"
            fmt, stored, issues, count, base = conn.execute(text(query)).one()
        assert (fmt, json.loads(stored), json.loads(issues), count, base) == (
            "tutor-script/1",
            content,
            [],
            0,
            None,
        )
        assert "authoring" in {c["name"] for c in inspect(engine).get_columns("script_versions")}
    finally:
        engine.dispose()
    downgrade_database(url, "0002")
    engine = create_engine(url)
    try:
        assert "format" not in {c["name"] for c in inspect(engine).get_columns("script_drafts")}
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM script_drafts")).scalar_one() == 1
    finally:
        engine.dispose()


def test_0009_allows_check_phase_and_downgrades_cleanly(tmp_path: Path):
    """Migration 0009 mở rộng CHECK của `ai_compose_jobs.phase` thêm `check` và hạ xuống 0008 được."""
    import uuid

    import pytest
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    url = f"sqlite:///{(tmp_path / 'phase_check.db').as_posix()}"
    upgrade_database(url, "0008", configure_logger=False)
    upgrade_database(url, "0009", configure_logger=False)

    insert_sql = text(
        "INSERT INTO ai_compose_jobs "
        "(id, exercise_id, status, phase, done_calls, total_calls, created_at, updated_at) "
        "VALUES (:id, :e, 'running', :phase, 1, 2, '2026-12-24 00:00:00', '2026-12-24 00:00:00')"
    )
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            conn.execute(insert_sql, {"id": uuid.uuid4().hex, "e": uuid.uuid4().hex, "phase": "check"})
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(insert_sql, {"id": uuid.uuid4().hex, "e": uuid.uuid4().hex, "phase": "invalid"})
    finally:
        engine.dispose()

    downgrade_database(url, "0008")
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            assert conn.execute(text("SELECT phase FROM ai_compose_jobs")).scalar_one() == "write"
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(insert_sql, {"id": uuid.uuid4().hex, "e": uuid.uuid4().hex, "phase": "check"})
    finally:
        engine.dispose()


def test_0010_adds_review_column_and_downgrades_cleanly(tmp_path: Path):
    """Migration 0010 thêm cột `review` vào `ai_compose_jobs` và hạ xuống 0009 được."""
    import json
    import uuid

    from sqlalchemy import text

    url = f"sqlite:///{(tmp_path / 'review_col.db').as_posix()}"
    upgrade_database(url, "0009", configure_logger=False)
    upgrade_database(url, "0010", configure_logger=False)

    engine = create_engine(url)
    try:
        assert "review" in {c["name"] for c in inspect(engine).get_columns("ai_compose_jobs")}
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO ai_compose_jobs "
                    "(id, exercise_id, status, done_calls, total_calls, review, created_at, updated_at) "
                    "VALUES (:id, :e, 'done', 1, 1, :r, '2026-12-24 00:00:00', '2026-12-24 00:00:00')"
                ),
                {
                    "id": uuid.uuid4().hex,
                    "e": uuid.uuid4().hex,
                    "r": json.dumps({"steps": {"s1": {"suggestion": 0, "seen": True}}}),
                },
            )
    finally:
        engine.dispose()

    downgrade_database(url, "0009")
    engine = create_engine(url)
    try:
        assert "review" not in {c["name"] for c in inspect(engine).get_columns("ai_compose_jobs")}
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM ai_compose_jobs")).scalar_one() == 1
    finally:
        engine.dispose()
