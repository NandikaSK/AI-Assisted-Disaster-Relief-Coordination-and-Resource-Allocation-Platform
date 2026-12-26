"""Allow a report and its intake history to have a guest reporter."""

from alembic import op
import sqlalchemy as sa

revision = "f63000000001"
down_revision = "e62000000001"
branch_labels = depends_on = None


def change_attribution(nullable):
    columns = (("emergency_requests", "submitted_by_id"), ("request_status_history", "changed_by_id"))
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        for table, column in columns:
            op.alter_column(table, column, existing_type=sa.Integer(), nullable=nullable)
        return
    # SQLite rebuilds the parent table. Keep dependent reports, assignments and
    # audit rows intact, then check every foreign key before committing the rebuild.
    with op.get_context().autocommit_block():
        bind.exec_driver_sql("PRAGMA foreign_keys=OFF")
        try:
            bind.exec_driver_sql("BEGIN IMMEDIATE")
            for table, column in columns:
                with op.batch_alter_table(table) as batch:
                    batch.alter_column(column, existing_type=sa.Integer(), nullable=nullable)
            if bind.exec_driver_sql("PRAGMA foreign_key_check").first():
                raise RuntimeError("Public intake migration found a broken foreign key.")
            bind.exec_driver_sql("COMMIT")
        except Exception:
            bind.exec_driver_sql("ROLLBACK")
            raise
        finally:
            bind.exec_driver_sql("PRAGMA foreign_keys=ON")


def upgrade():
    change_attribution(True)


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM emergency_requests WHERE submitted_by_id IS NULL LIMIT 1")).first():
        raise RuntimeError("Guest reports require nullable reporter IDs.")
    change_attribution(False)
