"""Keep synchronization keys across retries and request removal."""

from alembic import op
import sqlalchemy as sa

revision = "b11000000001"
down_revision = "f6545ba7ac7f"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("sync_receipts",
        sa.Column("client_id", sa.String(36), primary_key=True),
        sa.Column("payload_digest", sa.String(64), nullable=False),
        sa.Column("request_id", sa.Integer(), sa.ForeignKey("emergency_requests.id", ondelete="SET NULL"), unique=True))


def downgrade():
    op.drop_table("sync_receipts")
