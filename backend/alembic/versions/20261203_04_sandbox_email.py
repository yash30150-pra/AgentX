"""Add owner-scoped sandbox email drafts and outbox.

Revision ID: 20261203_04
Revises: 20261203_03
"""
from alembic import op
import sqlalchemy as sa

revision="20261203_04"
down_revision="20261203_03"
branch_labels=None
depends_on=None


def common():
    return [sa.Column("id",sa.Uuid(),primary_key=True),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False),sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False),sa.Column("user_id",sa.Uuid(),sa.ForeignKey("users.id",ondelete="CASCADE"),nullable=False),sa.Column("workflow_id",sa.Uuid(),sa.ForeignKey("sandbox_workflows.id",ondelete="CASCADE"),nullable=False,unique=True)]


def upgrade():
    op.create_table("sandbox_email_drafts",*common(),sa.Column("lead_id",sa.Uuid(),sa.ForeignKey("sandbox_leads.id",ondelete="CASCADE"),nullable=False),sa.Column("recipient",sa.String(320),nullable=False),sa.Column("subject",sa.String(250),nullable=False),sa.Column("body",sa.Text(),nullable=False))
    op.create_index("ix_sandbox_email_drafts_user_id","sandbox_email_drafts",["user_id"])
    op.create_index("ix_sandbox_email_drafts_lead_id","sandbox_email_drafts",["lead_id"])
    op.create_table("sandbox_email_outbox",*common(),sa.Column("draft_id",sa.Uuid(),sa.ForeignKey("sandbox_email_drafts.id",ondelete="CASCADE"),nullable=False,unique=True),sa.Column("recipient",sa.String(320),nullable=False),sa.Column("subject",sa.String(250),nullable=False),sa.Column("body",sa.Text(),nullable=False))
    op.create_index("ix_sandbox_email_outbox_user_id","sandbox_email_outbox",["user_id"])


def downgrade():
    op.drop_table("sandbox_email_outbox")
    op.drop_table("sandbox_email_drafts")
