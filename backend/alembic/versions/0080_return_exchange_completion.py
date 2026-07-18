"""complete return exchange source and reversal fields

Revision ID: 0080
Revises: 0079
Create Date: 2026-07-01 22:30:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0080"
down_revision = "0079"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("purchase_return_orders", sa.Column("source_stock_in_order_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("purchase_return_orders", sa.Column("source_stock_in_order_no", sa.String(length=30), nullable=True))
    op.create_index(op.f("ix_purchase_return_orders_source_stock_in_order_id"), "purchase_return_orders", ["source_stock_in_order_id"])
    op.create_index(op.f("ix_purchase_return_orders_source_stock_in_order_no"), "purchase_return_orders", ["source_stock_in_order_no"])
    op.create_foreign_key(
        "fk_purchase_return_source_stock_in_order",
        "purchase_return_orders",
        "stock_in_orders",
        ["source_stock_in_order_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column("purchase_exchange_orders", sa.Column("source_stock_in_order_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("purchase_exchange_orders", sa.Column("source_stock_in_order_no", sa.String(length=30), nullable=True))
    op.create_index(op.f("ix_purchase_exchange_orders_source_stock_in_order_id"), "purchase_exchange_orders", ["source_stock_in_order_id"])
    op.create_index(op.f("ix_purchase_exchange_orders_source_stock_in_order_no"), "purchase_exchange_orders", ["source_stock_in_order_no"])
    op.create_foreign_key(
        "fk_purchase_exchange_source_stock_in_order",
        "purchase_exchange_orders",
        "stock_in_orders",
        ["source_stock_in_order_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column(
        "sales_return_orders",
        sa.Column("source_order_type", sa.String(length=30), server_default="stock_out", nullable=False),
    )
    op.add_column("sales_return_orders", sa.Column("source_order_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("sales_return_orders", sa.Column("source_order_no", sa.String(length=30), nullable=True))
    op.execute(
        """
        UPDATE sales_return_orders
        SET
            source_order_type = 'stock_out',
            source_order_id = source_stock_out_order_id,
            source_order_no = source_stock_out_order_no
        WHERE source_order_id IS NULL AND source_stock_out_order_id IS NOT NULL
        """
    )
    op.create_index(op.f("ix_sales_return_orders_source_order_type"), "sales_return_orders", ["source_order_type"])
    op.create_index(op.f("ix_sales_return_orders_source_order_id"), "sales_return_orders", ["source_order_id"])
    op.create_index(op.f("ix_sales_return_orders_source_order_no"), "sales_return_orders", ["source_order_no"])
    op.create_check_constraint(
        "ck_sales_return_orders_source_order_type",
        "sales_return_orders",
        "source_order_type IN ('stock_out', 'sales_exchange')",
    )

    op.execute("ALTER TABLE sales_exchange_orders DROP CONSTRAINT IF EXISTS ck_sales_exchange_orders_status")
    op.create_check_constraint(
        "ck_sales_exchange_orders_status",
        "sales_exchange_orders",
        "status IN ('草稿', '已完成', '已作废')",
    )
    op.add_column("sales_exchange_orders", sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column(
        "financial_records",
        sa.Column("reversal_status", sa.String(length=20), server_default="正常", nullable=False),
    )
    op.add_column("financial_records", sa.Column("reversal_of_record_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("financial_records", sa.Column("reversed_by_record_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("financial_records", sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f("ix_financial_records_reversal_status"), "financial_records", ["reversal_status"])
    op.create_index(op.f("ix_financial_records_reversal_of_record_id"), "financial_records", ["reversal_of_record_id"])
    op.create_index(op.f("ix_financial_records_reversed_by_record_id"), "financial_records", ["reversed_by_record_id"])
    op.create_check_constraint(
        "ck_financial_records_reversal_status",
        "financial_records",
        "reversal_status IN ('正常', '已冲销', '冲销记录')",
    )
    op.create_foreign_key(
        "fk_financial_records_reversal_of_record_id_financial_records",
        "financial_records",
        "financial_records",
        ["reversal_of_record_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_financial_records_reversed_by_record_id_financial_records",
        "financial_records",
        "financial_records",
        ["reversed_by_record_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_financial_records_reversed_by_record_id_financial_records", "financial_records", type_="foreignkey")
    op.drop_constraint("fk_financial_records_reversal_of_record_id_financial_records", "financial_records", type_="foreignkey")
    op.execute("ALTER TABLE financial_records DROP CONSTRAINT IF EXISTS ck_financial_records_reversal_status")
    op.drop_index(op.f("ix_financial_records_reversed_by_record_id"), table_name="financial_records")
    op.drop_index(op.f("ix_financial_records_reversal_of_record_id"), table_name="financial_records")
    op.drop_index(op.f("ix_financial_records_reversal_status"), table_name="financial_records")
    op.drop_column("financial_records", "reversed_at")
    op.drop_column("financial_records", "reversed_by_record_id")
    op.drop_column("financial_records", "reversal_of_record_id")
    op.drop_column("financial_records", "reversal_status")

    op.drop_column("sales_exchange_orders", "voided_at")
    op.execute("ALTER TABLE sales_exchange_orders DROP CONSTRAINT IF EXISTS ck_sales_exchange_orders_status")
    op.create_check_constraint(
        "ck_sales_exchange_orders_status",
        "sales_exchange_orders",
        "status IN ('草稿', '已完成')",
    )

    op.execute("ALTER TABLE sales_return_orders DROP CONSTRAINT IF EXISTS ck_sales_return_orders_source_order_type")
    op.drop_index(op.f("ix_sales_return_orders_source_order_no"), table_name="sales_return_orders")
    op.drop_index(op.f("ix_sales_return_orders_source_order_id"), table_name="sales_return_orders")
    op.drop_index(op.f("ix_sales_return_orders_source_order_type"), table_name="sales_return_orders")
    op.drop_column("sales_return_orders", "source_order_no")
    op.drop_column("sales_return_orders", "source_order_id")
    op.drop_column("sales_return_orders", "source_order_type")

    op.drop_constraint("fk_purchase_exchange_source_stock_in_order", "purchase_exchange_orders", type_="foreignkey")
    op.drop_index(op.f("ix_purchase_exchange_orders_source_stock_in_order_no"), table_name="purchase_exchange_orders")
    op.drop_index(op.f("ix_purchase_exchange_orders_source_stock_in_order_id"), table_name="purchase_exchange_orders")
    op.drop_column("purchase_exchange_orders", "source_stock_in_order_no")
    op.drop_column("purchase_exchange_orders", "source_stock_in_order_id")

    op.drop_constraint("fk_purchase_return_source_stock_in_order", "purchase_return_orders", type_="foreignkey")
    op.drop_index(op.f("ix_purchase_return_orders_source_stock_in_order_no"), table_name="purchase_return_orders")
    op.drop_index(op.f("ix_purchase_return_orders_source_stock_in_order_id"), table_name="purchase_return_orders")
    op.drop_column("purchase_return_orders", "source_stock_in_order_no")
    op.drop_column("purchase_return_orders", "source_stock_in_order_id")
