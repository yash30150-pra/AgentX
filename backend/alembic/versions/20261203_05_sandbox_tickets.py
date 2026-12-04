"""Add owner-scoped sandbox support tickets.

Revision ID: 20261203_05
Revises: 20261203_04
"""
from alembic import op
import sqlalchemy as sa

revision="20261203_05"
down_revision="20261203_04"
branch_labels=None
depends_on=None


def upgrade():
    op.create_table("sandbox_tickets",sa.Column("id",sa.Uuid(),primary_key=True),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False),sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("user_id",sa.Uuid(),sa.ForeignKey("users.id",ondelete="CASCADE"),nullable=False),
        sa.Column("title",sa.String(250),nullable=False),sa.Column("description",sa.Text(),nullable=False),
        sa.Column("category",sa.String(80),nullable=False),sa.Column("priority",sa.String(32),nullable=False),
        sa.Column("status",sa.String(32),nullable=False),sa.Column("response",sa.Text(),nullable=True))
    op.create_index("ix_sandbox_tickets_user_id","sandbox_tickets",["user_id"])
    op.create_index("ix_sandbox_tickets_status","sandbox_tickets",["status"])


def downgrade():
    op.drop_table("sandbox_tickets")
