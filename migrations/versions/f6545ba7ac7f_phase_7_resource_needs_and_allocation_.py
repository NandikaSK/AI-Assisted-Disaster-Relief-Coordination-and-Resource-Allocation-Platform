"""phase_7_resource_needs_and_allocation_audit

Revision ID: f6545ba7ac7f
Revises: a70100000001
Create Date: 2026-12-26 14:32:48.241272

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'f6545ba7ac7f'
down_revision = 'a70100000001'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('resource_needs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('request_id', sa.Integer(), nullable=False),
    sa.Column('resource_type', sa.String(length=40), nullable=False),
    sa.Column('specification', sa.String(length=160), nullable=False),
    sa.Column('quantity', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('updated_by_id', sa.Integer(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("resource_type IN ('food', 'drinking_water', 'medicines', 'blankets', 'clothes', 'rescue_equipment', 'shelter_materials', 'transportation')", name='ck_need_type'),
    sa.CheckConstraint('quantity >= 0', name='ck_need_quantity'),
    sa.ForeignKeyConstraint(['request_id'], ['emergency_requests.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('request_id', 'resource_type', 'specification', name='uq_resource_need')
    )
    with op.batch_alter_table('resource_needs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_resource_needs_request_id'), ['request_id'], unique=False)

    op.create_table('allocation_events',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('request_code', sa.String(length=32), nullable=False),
    sa.Column('resource_id', sa.Integer(), nullable=False),
    sa.Column('actor_id', sa.Integer(), nullable=False),
    sa.Column('action', sa.String(length=24), nullable=False),
    sa.Column('quantity', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('balance_after', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('operation_key', sa.String(length=32), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("action IN ('confirmed', 'released')", name='ck_event_action'),
    sa.CheckConstraint('quantity > 0 AND balance_after >= 0', name='ck_event_stock'),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['resource_id'], ['resources.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('operation_key')
    )
    with op.batch_alter_table('allocation_events', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_allocation_events_request_code'), ['request_code'], unique=False)
        batch_op.create_index(batch_op.f('ix_allocation_events_resource_id'), ['resource_id'], unique=False)

    with op.batch_alter_table('resources', schema=None) as batch_op:
        batch_op.add_column(sa.Column('specification', sa.String(length=160), server_default='', nullable=False))
        batch_op.add_column(sa.Column('low_stock_threshold', sa.Numeric(precision=12, scale=2),
                            sa.CheckConstraint('low_stock_threshold >= 0', name='ck_resources_threshold'),
                            server_default='5', nullable=False))
        batch_op.add_column(sa.Column('version', sa.Integer(), server_default='1', nullable=False))



def downgrade():
    bind = op.get_bind()
    if any(bind.execute(sa.text(f"SELECT 1 FROM {table} LIMIT 1")).first()
           for table in ("allocation_events", "resource_needs")):
        raise RuntimeError("Resource needs and allocation history require the Phase 7 schema.")
    for column in ('version', 'low_stock_threshold', 'specification'):
        op.drop_column('resources', column)

    with op.batch_alter_table('allocation_events', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_allocation_events_resource_id'))
        batch_op.drop_index(batch_op.f('ix_allocation_events_request_code'))

    op.drop_table('allocation_events')
    with op.batch_alter_table('resource_needs', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_resource_needs_request_id'))

    op.drop_table('resource_needs')
