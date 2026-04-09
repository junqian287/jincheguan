"""add purchase return orders

Revision ID: 0022_add_purchase_return_orders
Revises: 0021_isolate_navigation_and_vehicle_type_orders
Create Date: 2026-04-09 22:10:00
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0022_add_purchase_return_orders"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "purchase_return_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_no", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="草稿"),
        sa.Column("return_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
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
        sa.CheckConstraint("status IN ('草稿', '已退货', '已作废')", name="ck_purchase_return_orders_status"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_purchase_return_orders_order_no"), "purchase_return_orders", ["order_no"], unique=True)
    op.create_index(op.f("ix_purchase_return_orders_owner_user_id"), "purchase_return_orders", ["owner_user_id"], unique=False)
    op.create_index(op.f("ix_purchase_return_orders_status"), "purchase_return_orders", ["status"], unique=False)
    op.create_index(op.f("ix_purchase_return_orders_return_at"), "purchase_return_orders", ["return_at"], unique=False)
    op.create_index(op.f("ix_purchase_return_orders_supplier_name"), "purchase_return_orders", ["supplier_name"], unique=False)

    op.create_table(
        "purchase_return_order_items",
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
        sa.Column("frame_numbers", sa.JSON(), nullable=False),
        sa.Column("remark", sa.String(length=200), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["order_id"], ["purchase_return_orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_purchase_return_order_items_order_id"), "purchase_return_order_items", ["order_id"], unique=False)
    op.create_index(op.f("ix_purchase_return_order_items_vehicle_id"), "purchase_return_order_items", ["vehicle_id"], unique=False)
    op.create_index(op.f("ix_purchase_return_order_items_sku_id"), "purchase_return_order_items", ["sku_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_purchase_return_order_items_sku_id"), table_name="purchase_return_order_items")
    op.drop_index(op.f("ix_purchase_return_order_items_vehicle_id"), table_name="purchase_return_order_items")
    op.drop_index(op.f("ix_purchase_return_order_items_order_id"), table_name="purchase_return_order_items")
    op.drop_table("purchase_return_order_items")
    op.drop_index(op.f("ix_purchase_return_orders_supplier_name"), table_name="purchase_return_orders")
    op.drop_index(op.f("ix_purchase_return_orders_return_at"), table_name="purchase_return_orders")
    op.drop_index(op.f("ix_purchase_return_orders_status"), table_name="purchase_return_orders")
    op.drop_index(op.f("ix_purchase_return_orders_owner_user_id"), table_name="purchase_return_orders")
    op.drop_index(op.f("ix_purchase_return_orders_order_no"), table_name="purchase_return_orders")
    op.drop_table("purchase_return_orders")
