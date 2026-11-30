"""Bản đang soạn kịch bản thủ công (T6.8)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.create_table(
        "script_drafts",
        sa.Column("exercise_id", sa.Uuid(), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column("edit_token", sa.Uuid(), nullable=False),
        sa.Column("content", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["exercise_id"],
            ["exercises.id"],
            name=op.f("fk_script_drafts_exercise_id_exercises"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.id"],
            name=op.f("fk_script_drafts_author_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("exercise_id", "author_id", name=op.f("pk_script_drafts")),
    )


def downgrade() -> None:
    op.drop_table("script_drafts")
