"""add sales business type

Revision ID: 0048
Revises: 0047
Create Date: 2026-04-17 10:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0048"
down_revision = "0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "sales_return_orders",
        sa.Column("business_type", sa.String(length=20), nullable=False, server_default="零售"),
    )
    op.add_column(
        "sales_exchange_orders",
        sa.Column("business_type", sa.String(length=20), nullable=False, server_default="零售"),
    )

    op.execute(
        """
        UPDATE sales_return_orders
        SET business_type = COALESCE(
            (
                SELECT CASE
                    WHEN stock_out_orders.outbound_type IN ('零售', '批发') THEN stock_out_orders.outbound_type
                    ELSE '零售'
                END
                FROM stock_out_orders
                WHERE stock_out_orders.id = sales_return_orders.source_stock_out_order_id
            ),
            business_type
        )
        WHERE source_stock_out_order_id IS NOT NULL
        """
    )
    op.execute(
        """
        UPDATE sales_exchange_orders
        SET business_type = COALESCE(
            (
                SELECT CASE
                    WHEN stock_out_orders.outbound_type IN ('零售', '批发') THEN stock_out_orders.outbound_type
                    ELSE '零售'
                END
                FROM stock_out_orders
                WHERE stock_out_orders.id = sales_exchange_orders.source_stock_out_order_id
            ),
            business_type
        )
        WHERE source_stock_out_order_id IS NOT NULL
        """
    )

    op.create_check_constraint(
        "ck_sales_return_orders_business_type",
        "sales_return_orders",
        "business_type IN ('零售', '批发')",
    )
    op.create_check_constraint(
        "ck_sales_exchange_orders_business_type",
        "sales_exchange_orders",
        "business_type IN ('零售', '批发')",
    )
    op.create_index(
        op.f("ix_sales_return_orders_business_type"),
        "sales_return_orders",
        ["business_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_sales_exchange_orders_business_type"),
        "sales_exchange_orders",
        ["business_type"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_sales_exchange_orders_business_type"), table_name="sales_exchange_orders")
    op.drop_index(op.f("ix_sales_return_orders_business_type"), table_name="sales_return_orders")
    op.drop_constraint("ck_sales_exchange_orders_business_type", "sales_exchange_orders", type_="check")
    op.drop_constraint("ck_sales_return_orders_business_type", "sales_return_orders", type_="check")
    op.drop_column("sales_exchange_orders", "business_type")
    op.drop_column("sales_return_orders", "business_type")
