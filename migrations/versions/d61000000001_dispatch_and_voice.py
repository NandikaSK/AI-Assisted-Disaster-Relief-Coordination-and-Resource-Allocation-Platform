"""Keep voice messages and confirmed duplicate links; allow system dispatch events."""

from alembic import op
import sqlalchemy as sa

revision = "d61000000001"
down_revision = "9bf8609f5b29"
branch_labels = depends_on = None


def upgrade():
    op.add_column("emergency_requests", sa.Column("voice_filename", sa.String(48)))
    # SQLite supports adding a nullable column with an inline REFERENCES clause.
    if op.get_bind().dialect.name == "sqlite":
        op.execute("ALTER TABLE emergency_requests ADD COLUMN duplicate_of_id INTEGER REFERENCES emergency_requests(id)")
    else:
        op.add_column("emergency_requests", sa.Column("duplicate_of_id", sa.Integer(),
                      sa.ForeignKey("emergency_requests.id", name="fk_requests_duplicate_of")))
    op.create_index("ix_emergency_requests_duplicate_of_id", "emergency_requests", ["duplicate_of_id"])
    with op.batch_alter_table("assignment_events") as batch:
        batch.alter_column("actor_id", existing_type=sa.Integer(), nullable=True)


def downgrade():
    if op.get_bind().execute(sa.text("SELECT count(*) FROM assignment_events WHERE actor_id IS NULL")).scalar():
        raise RuntimeError("Downgrading would lose automatic assignment history.")
    with op.batch_alter_table("assignment_events") as batch:
        batch.alter_column("actor_id", existing_type=sa.Integer(), nullable=False)
    op.drop_index("ix_emergency_requests_duplicate_of_id", table_name="emergency_requests")
    if op.get_bind().dialect.name != "sqlite":
        op.drop_constraint("fk_requests_duplicate_of", "emergency_requests", type_="foreignkey")
    op.drop_column("emergency_requests", "duplicate_of_id")
    op.drop_column("emergency_requests", "voice_filename")
