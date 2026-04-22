"""add user company scope

Revision ID: 0042
Revises: 0041
Create Date: 2026-04-16 01:05:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("company_name", sa.String(length=100), nullable=True))
    op.execute("UPDATE users SET tenant_id = id WHERE tenant_id IS NULL")


def downgrade() -> None:
    op.drop_column("users", "company_name")
