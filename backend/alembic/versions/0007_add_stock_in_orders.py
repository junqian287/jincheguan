"""add stock in orders

Revision ID: 0007
Revises: 0006
Create Date: 2026-04-02
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "stock_in_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_no", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="草稿"),
        sa.Column("inbound_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("supplier_name", sa.String(length=100), nullable=True),
        sa.Column("handler_name", sa.String(length=50), nullable=True),
        sa.Column("warehouse_name", sa.String(length=50), nullable=False, server_default="主仓库"),
        sa.Column("remark", sa.String(length=500), nullable=True),
        sa.Column("total_vehicle_types", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('草稿', '已入库', '已作废')", name="ck_stock_in_orders_status"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_stock_in_orders_order_no"), "stock_in_orders", ["order_no"], unique=True)
    op.create_index(op.f("ix_stock_in_orders_status"), "stock_in_orders", ["status"], unique=False)
    op.create_index(op.f("ix_stock_in_orders_inbound_at"), "stock_in_orders", ["inbound_at"], unique=False)
    op.create_index(op.f("ix_stock_in_orders_supplier_name"), "stock_in_orders", ["supplier_name"], unique=False)

    op.create_table(
        "stock_in_order_items",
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
        sa.Column("unit_cost", sa.Numeric(10, 2), nullable=False, server_default="0"),
        sa.Column("line_total", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("remark", sa.String(length=200), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["order_id"], ["stock_in_orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_stock_in_order_items_order_id"), "stock_in_order_items", ["order_id"], unique=False)
    op.create_index(op.f("ix_stock_in_order_items_vehicle_id"), "stock_in_order_items", ["vehicle_id"], unique=False)
    op.create_index(op.f("ix_stock_in_order_items_sku_id"), "stock_in_order_items", ["sku_id"], unique=False)

    op.create_table(
        "stock_movements",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_no", sa.String(length=30), nullable=False),
        sa.Column("movement_type", sa.String(length=20), nullable=False),
        sa.Column("vehicle_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sku_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("vehicle_name", sa.String(length=100), nullable=False),
        sa.Column("sku_color", sa.String(length=50), nullable=True),
        sa.Column("quantity_before", sa.Integer(), nullable=False),
        sa.Column("quantity_change", sa.Integer(), nullable=False),
        sa.Column("quantity_after", sa.Integer(), nullable=False),
        sa.Column("unit_cost", sa.Numeric(10, 2), nullable=False, server_default="0"),
        sa.Column("supplier_name", sa.String(length=100), nullable=True),
        sa.Column("handler_name", sa.String(length=50), nullable=True),
        sa.Column("remark", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("movement_type IN ('入库确认', '入库作废')", name="ck_stock_movements_type"),
        sa.ForeignKeyConstraint(["order_id"], ["stock_in_orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_stock_movements_order_id"), "stock_movements", ["order_id"], unique=False)
    op.create_index(op.f("ix_stock_movements_order_no"), "stock_movements", ["order_no"], unique=False)
    op.create_index(op.f("ix_stock_movements_vehicle_id"), "stock_movements", ["vehicle_id"], unique=False)
    op.create_index(op.f("ix_stock_movements_sku_id"), "stock_movements", ["sku_id"], unique=False)
    op.create_index(op.f("ix_stock_movements_created_at"), "stock_movements", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_stock_movements_created_at"), table_name="stock_movements")
    op.drop_index(op.f("ix_stock_movements_sku_id"), table_name="stock_movements")
    op.drop_index(op.f("ix_stock_movements_vehicle_id"), table_name="stock_movements")
    op.drop_index(op.f("ix_stock_movements_order_no"), table_name="stock_movements")
    op.drop_index(op.f("ix_stock_movements_order_id"), table_name="stock_movements")
    op.drop_table("stock_movements")

    op.drop_index(op.f("ix_stock_in_order_items_sku_id"), table_name="stock_in_order_items")
    op.drop_index(op.f("ix_stock_in_order_items_vehicle_id"), table_name="stock_in_order_items")
    op.drop_index(op.f("ix_stock_in_order_items_order_id"), table_name="stock_in_order_items")
    op.drop_table("stock_in_order_items")

    op.drop_index(op.f("ix_stock_in_orders_supplier_name"), table_name="stock_in_orders")
    op.drop_index(op.f("ix_stock_in_orders_inbound_at"), table_name="stock_in_orders")
    op.drop_index(op.f("ix_stock_in_orders_status"), table_name="stock_in_orders")
    op.drop_index(op.f("ix_stock_in_orders_order_no"), table_name="stock_in_orders")
    op.drop_table("stock_in_orders")
