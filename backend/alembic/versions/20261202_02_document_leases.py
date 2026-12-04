"""Track document processing leases without altering existing records.

Revision ID: 20261202_02
Revises: 20261202_01
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261202_02"
down_revision = "20261202_01"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("documents", sa.Column("processing_token", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("documents", sa.Column("processing_attempts", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("documents", sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("documents", sa.Column("processing_lease_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("documents", sa.Column("processing_completed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("documents", "processing_completed_at")
    op.drop_column("documents", "processing_lease_expires_at")
    op.drop_column("documents", "processing_started_at")
    op.drop_column("documents", "processing_attempts")
    op.drop_column("documents", "processing_token")
