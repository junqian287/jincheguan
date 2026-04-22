"""add stock out manual total amount

Revision ID: 0035
Revises: 0034
Create Date: 2026-04-13 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("stock_out_orders", sa.Column("manual_total_amount", sa.Numeric(12, 2), nullable=True))


def downgrade() -> None:
    op.drop_column("stock_out_orders", "manual_total_amount")
