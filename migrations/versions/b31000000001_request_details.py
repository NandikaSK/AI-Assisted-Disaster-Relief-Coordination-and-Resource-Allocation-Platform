"""Capture exact counts and itemized assistance quantities for new reports."""

import sqlalchemy as sa
from alembic import op

revision = "b31000000001"
down_revision = "a7799ff3da9f"
branch_labels = depends_on = None


def upgrade():
    for column, constraint in (("trapped_count", "ck_trapped_count"),
                               ("other_vulnerable_count", "ck_other_vulnerable")):
        op.add_column("emergency_requests", sa.Column(
            column, sa.Integer(), sa.CheckConstraint(
                f"{column} BETWEEN 0 AND people_affected", name=constraint)))
    op.add_column("emergency_requests", sa.Column("assistance_quantities", sa.JSON()))


def downgrade():
    for column in ("assistance_quantities", "other_vulnerable_count", "trapped_count"):
        op.drop_column("emergency_requests", column)
