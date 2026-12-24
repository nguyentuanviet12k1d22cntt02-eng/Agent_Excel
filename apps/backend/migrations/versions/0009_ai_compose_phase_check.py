"""Mở rộng ràng buộc CHECK cột `phase` của `ai_compose_jobs` thêm khâu `check` (GĐ4)."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"

_CONSTRAINT = "ck_ai_compose_jobs_phase"
_OLD_CONDITION = "phase IS NULL OR phase IN ('read', 'outline', 'write')"
_NEW_CONDITION = "phase IS NULL OR phase IN ('read', 'outline', 'write', 'check')"


def upgrade() -> None:
    with op.batch_alter_table("ai_compose_jobs") as batch_op:
        batch_op.drop_constraint(op.f(_CONSTRAINT), type_="check")
        batch_op.create_check_constraint(op.f(_CONSTRAINT), _NEW_CONDITION)


def downgrade() -> None:
    op.execute(sa.text("UPDATE ai_compose_jobs SET phase = 'write' WHERE phase = 'check'"))
    with op.batch_alter_table("ai_compose_jobs") as batch_op:
        batch_op.drop_constraint(op.f(_CONSTRAINT), type_="check")
        batch_op.create_check_constraint(op.f(_CONSTRAINT), _OLD_CONDITION)
