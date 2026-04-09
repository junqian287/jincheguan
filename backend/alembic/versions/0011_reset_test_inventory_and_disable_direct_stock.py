"""reset test inventory and disable direct stock

Revision ID: 0011
Revises: 0010_add_stock_out_orders
Create Date: 2026-04-08 00:30:00.000000
"""

from alembic import op


revision = "0011"
down_revision = "0010_add_stock_out_orders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DELETE FROM stock_out_movements")
    op.execute("DELETE FROM stock_out_order_items")
    op.execute("DELETE FROM stock_out_orders")
    op.execute("DELETE FROM vehicle_units")
    op.execute("DELETE FROM stock_movements")
    op.execute("DELETE FROM stock_in_order_items")
    op.execute("DELETE FROM stock_in_orders")
    op.execute("UPDATE vehicle_skus SET stock = 0")


def downgrade() -> None:
    raise RuntimeError("0011 is irreversible")
