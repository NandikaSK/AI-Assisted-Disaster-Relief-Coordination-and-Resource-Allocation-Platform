"""Store unknown structured details on reports submitted entirely by voice."""

from alembic import op
import sqlalchemy as sa

revision = "a70100000001"
down_revision = "f63000000001"
branch_labels = depends_on = None

fields = (
    "affected_person_name contact_number disaster_type description district location_description "
    "people_affected children_count elderly_count has_medical_emergency people_trapped reported_severity "
    "required_assistance food_required water_required medical_required shelter_required rescue_required"
).split()


def alter_table(up):
    with op.batch_alter_table("emergency_requests") as batch:
        if up:
            batch.add_column(sa.Column("voice_only", sa.Boolean(), nullable=False, server_default=sa.false()))
            batch.create_check_constraint("ck_requests_intake_details",
                "(voice_only AND voice_filename IS NOT NULL) OR (NOT voice_only AND "
                + " AND ".join(f"{field} IS NOT NULL" for field in fields) + ")")
        else:
            batch.drop_constraint("ck_requests_intake_details", type_="check")
            batch.drop_column("voice_only")
        for field in fields:
            batch.alter_column(field, nullable=up)


def migrate(up):
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        alter_table(up)
        return
    # Protect dependent assignments and audit rows during SQLite's parent-table rebuild.
    with op.get_context().autocommit_block():
        bind.exec_driver_sql("PRAGMA foreign_keys=OFF")
        try:
            bind.exec_driver_sql("BEGIN IMMEDIATE")
            alter_table(up)
            if bind.exec_driver_sql("PRAGMA foreign_key_check").first():
                raise RuntimeError("Voice intake migration found a broken foreign key.")
            bind.exec_driver_sql("COMMIT")
        except Exception:
            bind.exec_driver_sql("ROLLBACK")
            raise
        finally:
            bind.exec_driver_sql("PRAGMA foreign_keys=ON")


def upgrade():
    migrate(True)


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM emergency_requests WHERE voice_only LIMIT 1")).first():
        raise RuntimeError("Voice-only reports require the current schema.")
    migrate(False)
