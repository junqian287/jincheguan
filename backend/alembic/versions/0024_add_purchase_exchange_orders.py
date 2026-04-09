"""add purchase exchange orders

Revision ID: 0024_purchase_exchange_orders
Revises: 0023_add_sales_return_orders
Create Date: 2026-04-09
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0024_purchase_exchange_orders"
down_revision = "0023_add_sales_return_orders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "purchase_exchange_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_no", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="草稿"),
        sa.Column("exchange_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("supplier_name", sa.String(length=100), nullable=True),
        sa.Column("handler_name", sa.String(length=50), nullable=True),
        sa.Column("warehouse_name", sa.String(length=50), nullable=False, server_default="主仓库"),
        sa.Column("remark", sa.String(length=500), nullable=True),
        sa.Column("total_items", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_difference_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('草稿', '已完成', '已作废')", name="ck_purchase_exchange_orders_status"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index(op.f("ix_purchase_exchange_orders_owner_user_id"), "purchase_exchange_orders", ["owner_user_id"])
    op.create_index(op.f("ix_purchase_exchange_orders_order_no"), "purchase_exchange_orders", ["order_no"], unique=True)
    op.create_index(op.f("ix_purchase_exchange_orders_status"), "purchase_exchange_orders", ["status"])
    op.create_index(op.f("ix_purchase_exchange_orders_exchange_at"), "purchase_exchange_orders", ["exchange_at"])
    op.create_index(op.f("ix_purchase_exchange_orders_supplier_name"), "purchase_exchange_orders", ["supplier_name"])

    op.create_table(
        "purchase_exchange_order_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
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
        sa.Column("remark", sa.String(length=200), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["order_id"], ["purchase_exchange_orders.id"], ondelete="CASCADE"),
    )
    op.create_index(op.f("ix_purchase_exchange_order_items_order_id"), "purchase_exchange_order_items", ["order_id"])
    op.create_index(op.f("ix_purchase_exchange_order_items_from_vehicle_id"), "purchase_exchange_order_items", ["from_vehicle_id"])
    op.create_index(op.f("ix_purchase_exchange_order_items_from_sku_id"), "purchase_exchange_order_items", ["from_sku_id"])
    op.create_index(op.f("ix_purchase_exchange_order_items_to_vehicle_id"), "purchase_exchange_order_items", ["to_vehicle_id"])
    op.create_index(op.f("ix_purchase_exchange_order_items_to_sku_id"), "purchase_exchange_order_items", ["to_sku_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_purchase_exchange_order_items_to_sku_id"), table_name="purchase_exchange_order_items")
    op.drop_index(op.f("ix_purchase_exchange_order_items_to_vehicle_id"), table_name="purchase_exchange_order_items")
    op.drop_index(op.f("ix_purchase_exchange_order_items_from_sku_id"), table_name="purchase_exchange_order_items")
    op.drop_index(op.f("ix_purchase_exchange_order_items_from_vehicle_id"), table_name="purchase_exchange_order_items")
    op.drop_index(op.f("ix_purchase_exchange_order_items_order_id"), table_name="purchase_exchange_order_items")
    op.drop_table("purchase_exchange_order_items")
    op.drop_index(op.f("ix_purchase_exchange_orders_supplier_name"), table_name="purchase_exchange_orders")
    op.drop_index(op.f("ix_purchase_exchange_orders_exchange_at"), table_name="purchase_exchange_orders")
    op.drop_index(op.f("ix_purchase_exchange_orders_status"), table_name="purchase_exchange_orders")
    op.drop_index(op.f("ix_purchase_exchange_orders_order_no"), table_name="purchase_exchange_orders")
    op.drop_index(op.f("ix_purchase_exchange_orders_owner_user_id"), table_name="purchase_exchange_orders")
    op.drop_table("purchase_exchange_orders")
