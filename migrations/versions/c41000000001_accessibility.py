"""Record reported access conditions, including unknown for existing requests."""

import sqlalchemy as sa
from alembic import op

revision = "c41000000001"
down_revision = "b31000000001"
branch_labels = depends_on = None


def upgrade():
    op.add_column("emergency_requests", sa.Column("accessibility", sa.String(16),
                                                  nullable=False, server_default="Unknown"))
    op.create_table("priority_reviews",
                    sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("request_id", sa.Integer(), sa.ForeignKey("emergency_requests.id", ondelete="CASCADE"), nullable=False),
                    sa.Column("reviewer_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
                    sa.Column("priority", sa.String(20), nullable=False),
                    sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
                    sa.CheckConstraint("priority IN ('critical','high','medium','low')", name="ck_review_priority"))
    op.create_index("ix_priority_reviews_request_id", "priority_reviews", ["request_id"])


def downgrade():
    op.drop_table("priority_reviews")
    op.drop_column("emergency_requests", "accessibility")
