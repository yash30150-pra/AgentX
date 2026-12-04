"""Owner-scoped request keys for sandbox workflow submissions.

Revision ID: 20261204_01
Revises: 20261203_06
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '20261204_01'
down_revision = '20261203_06'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('sandbox_workflows', sa.Column('idempotency_key', postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column('sandbox_workflows', sa.Column('request_hash', sa.String(64), nullable=True))
    op.create_unique_constraint('uq_sandbox_workflow_owner_request', 'sandbox_workflows', ['user_id', 'idempotency_key'])

def downgrade():
    op.drop_constraint('uq_sandbox_workflow_owner_request', 'sandbox_workflows', type_='unique')
    op.drop_column('sandbox_workflows', 'request_hash')
    op.drop_column('sandbox_workflows', 'idempotency_key')
