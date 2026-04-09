"""add sales orders

Revision ID: 0014
Revises: 0013
Create Date: 2026-04-08 16:20:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sales_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_no", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="草稿"),
        sa.Column("order_type", sa.String(length=20), nullable=False, server_default="零售"),
        sa.Column("ordered_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("counterparty_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("counterparty_name", sa.String(length=100), nullable=True),
        sa.Column("handler_name", sa.String(length=50), nullable=True),
        sa.Column("remark", sa.String(length=500), nullable=True),
        sa.Column("total_vehicle_types", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("shipped_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('草稿', '待出库', '部分出库', '已完成', '已取消')",
            name="ck_sales_orders_status",
        ),
        sa.CheckConstraint("order_type IN ('零售', '批发')", name="ck_sales_orders_type"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_sales_orders_order_no"), "sales_orders", ["order_no"], unique=True)
    op.create_index(op.f("ix_sales_orders_status"), "sales_orders", ["status"], unique=False)
    op.create_index(op.f("ix_sales_orders_order_type"), "sales_orders", ["order_type"], unique=False)
    op.create_index(op.f("ix_sales_orders_ordered_at"), "sales_orders", ["ordered_at"], unique=False)
    op.create_index(
        op.f("ix_sales_orders_counterparty_id"), "sales_orders", ["counterparty_id"], unique=False
    )
    op.create_index(
        op.f("ix_sales_orders_counterparty_name"), "sales_orders", ["counterparty_name"], unique=False
    )

    op.create_table(
        "sales_order_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("vehicle_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sku_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("vehicle_name", sa.String(length=100), nullable=False),
        sa.Column("brand", sa.String(length=50), nullable=False),
        sa.Column("vehicle_category", sa.String(length=10), nullable=False),
        sa.Column("vehicle_type", sa.String(length=20), nullable=True),
        sa.Column("battery_spec", sa.String(length=50), nullable=True),
        sa.Column("sku_color", sa.String(length=50), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(10, 2), nullable=False, server_default="0"),
        sa.Column("line_total", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("remark", sa.String(length=200), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["order_id"], ["sales_orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_sales_order_items_order_id"), "sales_order_items", ["order_id"], unique=False)
    op.create_index(op.f("ix_sales_order_items_vehicle_id"), "sales_order_items", ["vehicle_id"], unique=False)
    op.create_index(op.f("ix_sales_order_items_sku_id"), "sales_order_items", ["sku_id"], unique=False)

    op.add_column(
        "stock_out_orders",
        sa.Column("sales_order_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index(
        op.f("ix_stock_out_orders_sales_order_id"),
        "stock_out_orders",
        ["sales_order_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_stock_out_orders_sales_order_id_sales_orders",
        "stock_out_orders",
        "sales_orders",
        ["sales_order_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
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
