"""add stock out received amount

Revision ID: 0050_stock_out_received_amount
Revises: 0049
Create Date: 2026-04-20 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0050_stock_out_received_amount"
down_revision = "0049"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("stock_out_orders", sa.Column("received_amount", sa.Numeric(12, 2), nullable=True))


def downgrade() -> None:
    op.drop_column("stock_out_orders", "received_amount")
