"""Thêm cột `review` (JSON) vào `ai_compose_jobs` để lưu ánh xạ bước và trạng thái đã xem (GĐ5)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0010"
down_revision = "0009"

_JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    with op.batch_alter_table("ai_compose_jobs") as batch_op:
        batch_op.add_column(sa.Column("review", _JSON, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("ai_compose_jobs") as batch_op:
        batch_op.drop_column("review")
