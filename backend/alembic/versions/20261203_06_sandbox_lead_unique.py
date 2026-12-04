"""Enforce owner-scoped normalized sandbox company uniqueness.

Revision ID: 20261203_06
Revises: 20261203_05
"""
from alembic import op
import sqlalchemy as sa

revision="20261203_06"
down_revision="20261203_05"
branch_labels=None
depends_on=None


def upgrade():
    # Never merge or delete records. The index itself is the final race-safe
    # guard if concurrent inserts occur after this preflight.
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM sandbox_leads
                   GROUP BY user_id, lower(btrim(company)) HAVING count(*) > 1)
        THEN RAISE EXCEPTION 'Sandbox lead duplicates require manual review before migration';
        END IF;
    END $$""")
    op.create_index("uq_sandbox_leads_user_company_normalized","sandbox_leads",
                    ["user_id",sa.text("lower(btrim(company))")],unique=True)


def downgrade():
    op.drop_index("uq_sandbox_leads_user_company_normalized",table_name="sandbox_leads")
