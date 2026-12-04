"""Add an optional approval-decision retry key.

Revision ID: 20261204_02
Revises: 20261204_01
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '20261204_02'
down_revision = '20261204_01'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('approvals', sa.Column('decision_key', postgresql.UUID(as_uuid=True), nullable=True))

def downgrade():
    op.drop_column('approvals', 'decision_key')
