"""Preserve review decisions independently of deleted requests."""

from alembic import op
import sqlalchemy as sa

revision = "e62000000001"
down_revision = "d61000000001"
branch_labels = depends_on = None


def upgrade():
    with op.batch_alter_table("duplicate_flags") as batch:
        batch.alter_column("request_id", existing_type=sa.Integer(), nullable=True)
        batch.alter_column("possible_duplicate_id", existing_type=sa.Integer(), nullable=True)
        batch.add_column(sa.Column("removed_request_code", sa.String(32)))
        batch.add_column(sa.Column("removed_earlier_code", sa.String(32)))
        batch.add_column(sa.Column("files_to_remove", sa.JSON()))
    if op.get_bind().dialect.name == "sqlite":
        # A stale volunteer action URL must never point to a freshly assigned task.
        # Rebuilding the parent triggers CASCADE on events and SET NULL on notifications.
        op.execute("CREATE TEMP TABLE saved_events AS SELECT * FROM assignment_events")
        op.execute("CREATE TEMP TABLE saved_assignment_links AS SELECT id, assignment_id FROM notifications "
                   "WHERE assignment_id IS NOT NULL")
        with op.batch_alter_table("volunteer_assignments", recreate="always",
                                  table_kwargs={"sqlite_autoincrement": True}):
            pass
        op.execute("INSERT INTO assignment_events SELECT e.* FROM saved_events e "
                   "WHERE NOT EXISTS (SELECT 1 FROM assignment_events a WHERE a.id=e.id)")
        op.execute("UPDATE notifications SET assignment_id=(SELECT s.assignment_id FROM saved_assignment_links s "
                   "WHERE s.id=notifications.id) WHERE id IN (SELECT id FROM saved_assignment_links)")
        op.execute("DROP TABLE saved_events")
        op.execute("DROP TABLE saved_assignment_links")


def downgrade():
    missing = op.get_bind().execute(sa.text(
        "SELECT count(*) FROM duplicate_flags WHERE request_id IS NULL OR possible_duplicate_id IS NULL"))
    if missing.scalar():
        raise RuntimeError("Deleted reports cannot be restored by a schema downgrade.")
    with op.batch_alter_table("duplicate_flags") as batch:
        for name in ("removed_request_code", "removed_earlier_code", "files_to_remove"):
            batch.drop_column(name)
        batch.alter_column("request_id", existing_type=sa.Integer(), nullable=False)
        batch.alter_column("possible_duplicate_id", existing_type=sa.Integer(), nullable=False)
