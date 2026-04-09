"""add source stock out fields to sales return orders

Revision ID: 0025_sales_return_source
Revises: 0024_purchase_exchange_orders
Create Date: 2026-04-09
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0025_sales_return_source"
down_revision = "0024_purchase_exchange_orders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "sales_return_orders",
        sa.Column("source_stock_out_order_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "sales_return_orders",
        sa.Column("source_stock_out_order_no", sa.String(length=30), nullable=True),
    )
    op.create_index(
        op.f("ix_sales_return_orders_source_stock_out_order_id"),
        "sales_return_orders",
        ["source_stock_out_order_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_sales_return_orders_source_stock_out_order_no"),
        "sales_return_orders",
        ["source_stock_out_order_no"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_sales_return_orders_source_stock_out_order_id",
        "sales_return_orders",
        "stock_out_orders",
        ["source_stock_out_order_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_sales_return_orders_source_stock_out_order_id",
        "sales_return_orders",
        type_="foreignkey",
    )
    op.drop_index(
        op.f("ix_sales_return_orders_source_stock_out_order_no"),
        table_name="sales_return_orders",
    )
    op.drop_index(
        op.f("ix_sales_return_orders_source_stock_out_order_id"),
        table_name="sales_return_orders",
    )
    op.drop_column("sales_return_orders", "source_stock_out_order_no")
    op.drop_column("sales_return_orders", "source_stock_out_order_id")
