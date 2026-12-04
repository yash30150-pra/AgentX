"""Add explicit Supabase identity mapping without changing legacy ownership.

Revision ID: 20261202_01
Revises: 20261111_01
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261202_01"
down_revision = "20261111_01"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("supabase_subject", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_unique_constraint("uq_users_supabase_subject", "users", ["supabase_subject"])


def downgrade():
    op.drop_constraint("uq_users_supabase_subject", "users", type_="unique")
    op.drop_column("users", "supabase_subject")
