"""add sales exchange orders

Revision ID: 0026_add_sales_exchange_orders
Revises: 0025_sales_return_source
Create Date: 2026-04-10
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0026_add_sales_exchange_orders"
down_revision = "0025_sales_return_source"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sales_exchange_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_no", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="草稿"),
        sa.Column("exchange_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("source_stock_out_order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source_stock_out_order_no", sa.String(length=30), nullable=True),
        sa.Column("customer_name", sa.String(length=100), nullable=True),
        sa.Column("handler_name", sa.String(length=50), nullable=True),
        sa.Column("warehouse_name", sa.String(length=50), nullable=False, server_default="主仓库"),
        sa.Column("remark", sa.String(length=500), nullable=True),
        sa.Column("total_items", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_difference_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('草稿', '已完成')", name="ck_sales_exchange_orders_status"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_stock_out_order_id"], ["stock_out_orders.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_sales_exchange_orders_owner_user_id"), "sales_exchange_orders", ["owner_user_id"], unique=False)
    op.create_index(op.f("ix_sales_exchange_orders_order_no"), "sales_exchange_orders", ["order_no"], unique=True)
    op.create_index(op.f("ix_sales_exchange_orders_status"), "sales_exchange_orders", ["status"], unique=False)
    op.create_index(op.f("ix_sales_exchange_orders_exchange_at"), "sales_exchange_orders", ["exchange_at"], unique=False)
    op.create_index(op.f("ix_sales_exchange_orders_customer_name"), "sales_exchange_orders", ["customer_name"], unique=False)
    op.create_index(op.f("ix_sales_exchange_orders_source_stock_out_order_id"), "sales_exchange_orders", ["source_stock_out_order_id"], unique=False)
    op.create_index(op.f("ix_sales_exchange_orders_source_stock_out_order_no"), "sales_exchange_orders", ["source_stock_out_order_no"], unique=False)

    op.create_table(
        "sales_exchange_order_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_vehicle_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_sku_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_vehicle_name", sa.String(length=100), nullable=False),
        sa.Column("from_sku_color", sa.String(length=50), nullable=True),
        sa.Column("to_vehicle_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("to_sku_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("to_vehicle_name", sa.String(length=100), nullable=False),
        sa.Column("to_sku_color", sa.String(length=50), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("difference_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("frame_numbers", sa.JSON(), nullable=False),
        sa.Column("remark", sa.String(length=200), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["order_id"], ["sales_exchange_orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_sales_exchange_order_items_order_id"), "sales_exchange_order_items", ["order_id"], unique=False)
    op.create_index(op.f("ix_sales_exchange_order_items_from_vehicle_id"), "sales_exchange_order_items", ["from_vehicle_id"], unique=False)
    op.create_index(op.f("ix_sales_exchange_order_items_from_sku_id"), "sales_exchange_order_items", ["from_sku_id"], unique=False)
    op.create_index(op.f("ix_sales_exchange_order_items_to_vehicle_id"), "sales_exchange_order_items", ["to_vehicle_id"], unique=False)
    op.create_index(op.f("ix_sales_exchange_order_items_to_sku_id"), "sales_exchange_order_items", ["to_sku_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_sales_exchange_order_items_to_sku_id"), table_name="sales_exchange_order_items")
    op.drop_index(op.f("ix_sales_exchange_order_items_to_vehicle_id"), table_name="sales_exchange_order_items")
    op.drop_index(op.f("ix_sales_exchange_order_items_from_sku_id"), table_name="sales_exchange_order_items")
    op.drop_index(op.f("ix_sales_exchange_order_items_from_vehicle_id"), table_name="sales_exchange_order_items")
    op.drop_index(op.f("ix_sales_exchange_order_items_order_id"), table_name="sales_exchange_order_items")
    op.drop_table("sales_exchange_order_items")
    op.drop_index(op.f("ix_sales_exchange_orders_source_stock_out_order_no"), table_name="sales_exchange_orders")
    op.drop_index(op.f("ix_sales_exchange_orders_source_stock_out_order_id"), table_name="sales_exchange_orders")
    op.drop_index(op.f("ix_sales_exchange_orders_customer_name"), table_name="sales_exchange_orders")
    op.drop_index(op.f("ix_sales_exchange_orders_exchange_at"), table_name="sales_exchange_orders")
    op.drop_index(op.f("ix_sales_exchange_orders_status"), table_name="sales_exchange_orders")
    op.drop_index(op.f("ix_sales_exchange_orders_order_no"), table_name="sales_exchange_orders")
    op.drop_index(op.f("ix_sales_exchange_orders_owner_user_id"), table_name="sales_exchange_orders")
    op.drop_table("sales_exchange_orders")
