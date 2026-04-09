"""add target frame numbers to sales exchange items

Revision ID: 0027_sales_exg_frames
Revises: 0026_add_sales_exchange_orders
Create Date: 2026-04-10
"""

from alembic import op
import sqlalchemy as sa


revision = "0027_sales_exg_frames"
down_revision = "0026_add_sales_exchange_orders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "sales_exchange_order_items",
        sa.Column("to_frame_numbers", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.alter_column("sales_exchange_order_items", "to_frame_numbers", server_default=None)


def downgrade() -> None:
    op.drop_column("sales_exchange_order_items", "to_frame_numbers")
