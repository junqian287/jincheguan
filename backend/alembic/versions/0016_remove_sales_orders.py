"""remove sales orders

Revision ID: 0016
Revises: 0015
Create Date: 2026-04-08 20:20:00.000000
"""

from alembic import op


revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "fk_stock_out_orders_sales_order_id_sales_orders",
        "stock_out_orders",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_stock_out_orders_sales_order_id"), table_name="stock_out_orders")
    op.drop_column("stock_out_orders", "sales_order_id")

    op.drop_index(op.f("ix_sales_order_items_sku_id"), table_name="sales_order_items")
    op.drop_index(op.f("ix_sales_order_items_vehicle_id"), table_name="sales_order_items")
    op.drop_index(op.f("ix_sales_order_items_order_id"), table_name="sales_order_items")
    op.drop_table("sales_order_items")

    op.drop_index(op.f("ix_sales_orders_counterparty_name"), table_name="sales_orders")
    op.drop_index(op.f("ix_sales_orders_counterparty_id"), table_name="sales_orders")
    op.drop_index(op.f("ix_sales_orders_ordered_at"), table_name="sales_orders")
    op.drop_index(op.f("ix_sales_orders_order_type"), table_name="sales_orders")
    op.drop_index(op.f("ix_sales_orders_status"), table_name="sales_orders")
    op.drop_index(op.f("ix_sales_orders_order_no"), table_name="sales_orders")
    op.drop_table("sales_orders")


def downgrade() -> None:
    raise NotImplementedError("订单管理模块已废弃，不支持回滚恢复")
