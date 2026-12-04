"""Track safe document retry eligibility.

Revision ID: 20261202_03
Revises: 20261202_02
"""
from alembic import op
import sqlalchemy as sa

revision = "20261202_03"
down_revision = "20261202_02"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("documents", sa.Column("processing_retryable", sa.Boolean(), nullable=True))
    op.add_column("documents", sa.Column("processing_next_retry_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("documents", "processing_next_retry_at")
    op.drop_column("documents", "processing_retryable")
