"""Mẫu kịch bản dùng lại giữa các bài (GĐ9 bước 9.1, docs/thiet-ke/soan-thu-cong.md)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "script_templates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("skills", JSON_TYPE, nullable=False),
        sa.Column("authoring", JSON_TYPE, nullable=False),
        sa.Column("step_count", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('steps', 'script')", name=op.f("ck_script_templates_kind")),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_script_templates_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_script_templates")),
    )
    op.create_index("ix_script_templates_kind", "script_templates", ["kind", "archived_at"])


def downgrade() -> None:
    op.drop_index("ix_script_templates_kind", table_name="script_templates")
    op.drop_table("script_templates")
