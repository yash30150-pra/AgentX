"""Add sandbox approval expiration.

Revision ID: 20261203_03
Revises: 20261203_02
"""
from alembic import op
import sqlalchemy as sa

revision="20261203_03"
down_revision="20261203_02"
branch_labels=None
depends_on=None


def upgrade():
    op.add_column("sandbox_workflows",sa.Column("approval_expires_at",sa.DateTime(timezone=True),nullable=True))


def downgrade():
    op.drop_column("sandbox_workflows","approval_expires_at")
