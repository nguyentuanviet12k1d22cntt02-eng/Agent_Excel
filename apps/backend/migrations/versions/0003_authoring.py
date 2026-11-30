"""Tài liệu soạn authoring/1 cho trình soạn thủ công (bước 1.4, docs/thiet-ke/soan-thu-cong.md mục 5).

Chỉ thêm cột, không chuyển dữ liệu: hàng cũ của script_drafts đánh dấu format = tutor-script/1 và được
chuyển ngược khi đọc (migration không import excel_core).
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    with op.batch_alter_table("script_drafts") as batch:
        batch.add_column(
            sa.Column("format", sa.String(length=20), server_default="tutor-script/1", nullable=False)
        )
        batch.add_column(sa.Column("base_version_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("compiled", JSON_TYPE, nullable=True))
        batch.add_column(sa.Column("issues", JSON_TYPE, server_default=sa.text("'[]'"), nullable=False))
        batch.add_column(sa.Column("saved_count", sa.Integer(), server_default="0", nullable=False))
        batch.create_foreign_key(
            op.f("fk_script_drafts_base_version_id_script_versions"),
            "script_versions",
            ["base_version_id"],
            ["id"],
            ondelete="SET NULL",
        )
    with op.batch_alter_table("script_versions") as batch:
        batch.add_column(sa.Column("authoring", JSON_TYPE, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("script_versions") as batch:
        batch.drop_column("authoring")
    with op.batch_alter_table("script_drafts") as batch:
        batch.drop_constraint(op.f("fk_script_drafts_base_version_id_script_versions"), type_="foreignkey")
        batch.drop_column("saved_count")
        batch.drop_column("issues")
        batch.drop_column("compiled")
        batch.drop_column("base_version_id")
        batch.drop_column("format")
