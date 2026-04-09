"""add stock out orders

Revision ID: 0010_add_stock_out_orders
Revises: 0009
Create Date: 2026-04-08 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0010_add_stock_out_orders"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stock_out_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_no", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="草稿", nullable=False),
        sa.Column("outbound_type", sa.String(length=20), server_default="批发", nullable=False),
        sa.Column("outbound_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("customer_name", sa.String(length=100), nullable=True),
        sa.Column("handler_name", sa.String(length=50), nullable=True),
        sa.Column("warehouse_name", sa.String(length=50), server_default="主仓库", nullable=False),
        sa.Column("remark", sa.String(length=500), nullable=True),
        sa.Column("total_vehicle_types", sa.Integer(), server_default="0", nullable=False),
        sa.Column("total_quantity", sa.Integer(), server_default="0", nullable=False),
        sa.Column("total_amount", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('草稿', '已出库', '已作废')", name="ck_stock_out_orders_status"),
        sa.CheckConstraint("outbound_type IN ('批发', '零售', '其他')", name="ck_stock_out_orders_type"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_stock_out_orders_customer_name"), "stock_out_orders", ["customer_name"], unique=False)
    op.create_index(op.f("ix_stock_out_orders_order_no"), "stock_out_orders", ["order_no"], unique=True)
    op.create_index(op.f("ix_stock_out_orders_outbound_at"), "stock_out_orders", ["outbound_at"], unique=False)
    op.create_index(op.f("ix_stock_out_orders_outbound_type"), "stock_out_orders", ["outbound_type"], unique=False)
    op.create_index(op.f("ix_stock_out_orders_status"), "stock_out_orders", ["status"], unique=False)

    op.create_table(
        "stock_out_order_items",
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
        sa.Column("unit_price", sa.Numeric(10, 2), server_default="0", nullable=False),
        sa.Column("line_total", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("frame_numbers", sa.JSON(), nullable=False),
        sa.Column("remark", sa.String(length=200), nullable=True),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["order_id"], ["stock_out_orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_stock_out_order_items_order_id"), "stock_out_order_items", ["order_id"], unique=False)
    op.create_index(op.f("ix_stock_out_order_items_sku_id"), "stock_out_order_items", ["sku_id"], unique=False)
    op.create_index(op.f("ix_stock_out_order_items_vehicle_id"), "stock_out_order_items", ["vehicle_id"], unique=False)

    op.create_table(
        "stock_out_movements",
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
        sa.Column("unit_price", sa.Numeric(10, 2), server_default="0", nullable=False),
        sa.Column("customer_name", sa.String(length=100), nullable=True),
        sa.Column("handler_name", sa.String(length=50), nullable=True),
        sa.Column("outbound_type", sa.String(length=20), nullable=False),
        sa.Column("remark", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("movement_type IN ('出库确认', '出库作废')", name="ck_stock_out_movements_type"),
        sa.ForeignKeyConstraint(["order_id"], ["stock_out_orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_stock_out_movements_created_at"), "stock_out_movements", ["created_at"], unique=False)
    op.create_index(op.f("ix_stock_out_movements_order_id"), "stock_out_movements", ["order_id"], unique=False)
    op.create_index(op.f("ix_stock_out_movements_order_no"), "stock_out_movements", ["order_no"], unique=False)
    op.create_index(op.f("ix_stock_out_movements_sku_id"), "stock_out_movements", ["sku_id"], unique=False)
    op.create_index(op.f("ix_stock_out_movements_vehicle_id"), "stock_out_movements", ["vehicle_id"], unique=False)

    op.add_column("vehicle_units", sa.Column("outbound_order_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("vehicle_units", sa.Column("outbound_order_no", sa.String(length=30), nullable=True))
    op.add_column("vehicle_units", sa.Column("outbound_type", sa.String(length=20), nullable=True))
    op.add_column("vehicle_units", sa.Column("customer_name", sa.String(length=100), nullable=True))
    op.add_column("vehicle_units", sa.Column("outbound_at", sa.DateTime(timezone=True), nullable=True))
    op.drop_constraint("ck_vehicle_units_status", "vehicle_units", type_="check")
    op.create_check_constraint(
        "ck_vehicle_units_status",
        "vehicle_units",
        "status IN ('in_stock', 'out_stock', 'voided')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_vehicle_units_status", "vehicle_units", type_="check")
    op.create_check_constraint(
        "ck_vehicle_units_status",
        "vehicle_units",
        "status IN ('in_stock', 'voided')",
    )
    op.drop_column("vehicle_units", "outbound_at")
    op.drop_column("vehicle_units", "customer_name")
    op.drop_column("vehicle_units", "outbound_type")
    op.drop_column("vehicle_units", "outbound_order_no")
    op.drop_column("vehicle_units", "outbound_order_id")

    op.drop_index(op.f("ix_stock_out_movements_vehicle_id"), table_name="stock_out_movements")
    op.drop_index(op.f("ix_stock_out_movements_sku_id"), table_name="stock_out_movements")
    op.drop_index(op.f("ix_stock_out_movements_order_no"), table_name="stock_out_movements")
    op.drop_index(op.f("ix_stock_out_movements_order_id"), table_name="stock_out_movements")
    op.drop_index(op.f("ix_stock_out_movements_created_at"), table_name="stock_out_movements")
    op.drop_table("stock_out_movements")

    op.drop_index(op.f("ix_stock_out_order_items_vehicle_id"), table_name="stock_out_order_items")
    op.drop_index(op.f("ix_stock_out_order_items_sku_id"), table_name="stock_out_order_items")
    op.drop_index(op.f("ix_stock_out_order_items_order_id"), table_name="stock_out_order_items")
    op.drop_table("stock_out_order_items")

    op.drop_index(op.f("ix_stock_out_orders_status"), table_name="stock_out_orders")
    op.drop_index(op.f("ix_stock_out_orders_outbound_type"), table_name="stock_out_orders")
    op.drop_index(op.f("ix_stock_out_orders_outbound_at"), table_name="stock_out_orders")
    op.drop_index(op.f("ix_stock_out_orders_order_no"), table_name="stock_out_orders")
    op.drop_index(op.f("ix_stock_out_orders_customer_name"), table_name="stock_out_orders")
    op.drop_table("stock_out_orders")
