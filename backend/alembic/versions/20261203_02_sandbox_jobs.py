"""Add durable sandbox execution jobs.

Revision ID: 20261203_02
Revises: 20261203_01
"""
from alembic import op
import sqlalchemy as sa

revision = "20261203_02"
down_revision = "20261203_01"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("sandbox_execution_jobs",
        sa.Column("id",sa.Uuid(),primary_key=True),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False), sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("user_id",sa.Uuid(),sa.ForeignKey("users.id",ondelete="CASCADE"),nullable=False),
        sa.Column("workflow_id",sa.Uuid(),sa.ForeignKey("sandbox_workflows.id",ondelete="CASCADE"),nullable=False,unique=True),
        sa.Column("status",sa.String(32),nullable=False), sa.Column("attempts",sa.Integer(),nullable=False,server_default="0"),
        sa.Column("lease_token",sa.Uuid(),nullable=True), sa.Column("lease_expires_at",sa.DateTime(timezone=True),nullable=True),
        sa.Column("next_attempt_at",sa.DateTime(timezone=True),nullable=True), sa.Column("error_code",sa.String(64),nullable=True))
    op.create_index("ix_sandbox_execution_jobs_user_id","sandbox_execution_jobs",["user_id"])
    op.create_index("ix_sandbox_execution_jobs_status","sandbox_execution_jobs",["status"])


def downgrade():
    op.drop_table("sandbox_execution_jobs")
