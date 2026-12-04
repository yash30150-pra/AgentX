"""Add isolated sandbox workflow and lead records.

Revision ID: 20261203_01
Revises: 20261202_03
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261203_01"
down_revision = "20261202_03"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("sandbox_workflows",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("approval_id", sa.Uuid(), sa.ForeignKey("approvals.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("objective", sa.Text(), nullable=False), sa.Column("status", sa.String(32), nullable=False),
        sa.Column("plan", postgresql.JSONB(), nullable=False), sa.Column("action_hash", sa.String(64), nullable=False))
    op.create_index("ix_sandbox_workflows_user_id", "sandbox_workflows", ["user_id"])
    op.create_index("ix_sandbox_workflows_status", "sandbox_workflows", ["status"])
    op.create_table("sandbox_leads",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workflow_id", sa.Uuid(), sa.ForeignKey("sandbox_workflows.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("company", sa.String(200), nullable=False), sa.Column("notes", sa.Text(), nullable=False))
    op.create_index("ix_sandbox_leads_user_id", "sandbox_leads", ["user_id"])


def downgrade():
    op.drop_table("sandbox_leads")
    op.drop_table("sandbox_workflows")
