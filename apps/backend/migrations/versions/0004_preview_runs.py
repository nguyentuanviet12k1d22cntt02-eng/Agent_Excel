"""Kết quả chạy thử trên Excel của từng phiên bản (GĐ8 bước 8.3, docs/thiet-ke/soan-thu-cong.md)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "script_preview_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("excel_build", sa.String(length=40), nullable=True),
        sa.Column("ui_language", sa.String(length=20), nullable=True),
        sa.Column("results", JSON_TYPE, nullable=False),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["script_versions.id"],
            name=op.f("fk_script_preview_runs_version_id_script_versions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_script_preview_runs_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_script_preview_runs")),
    )
    op.create_index("ix_script_preview_runs_version_id", "script_preview_runs", ["version_id", "finished_at"])


def downgrade() -> None:
    op.drop_index("ix_script_preview_runs_version_id", table_name="script_preview_runs")
    op.drop_table("script_preview_runs")
