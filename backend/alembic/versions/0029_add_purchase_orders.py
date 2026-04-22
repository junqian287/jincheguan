"""add purchase orders

Revision ID: 0029
Revises: 0028
Create Date: 2026-04-12
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0029"
down_revision: Union[str, None] = "0028"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "purchase_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_no", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="草稿"),
        sa.Column("ordered_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("supplier_name", sa.String(length=100), nullable=True),
        sa.Column("handler_name", sa.String(length=50), nullable=True),
        sa.Column("remark", sa.String(length=500), nullable=True),
        sa.Column("total_vehicle_types", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_no"),
        sa.CheckConstraint("status IN ('草稿', '已下单', '已作废')", name="ck_purchase_orders_status"),
    )
    op.create_index(op.f("ix_purchase_orders_owner_user_id"), "purchase_orders", ["owner_user_id"], unique=False)
    op.create_index(op.f("ix_purchase_orders_order_no"), "purchase_orders", ["order_no"], unique=False)
    op.create_index(op.f("ix_purchase_orders_ordered_at"), "purchase_orders", ["ordered_at"], unique=False)
    op.create_index(op.f("ix_purchase_orders_status"), "purchase_orders", ["status"], unique=False)
    op.create_index(op.f("ix_purchase_orders_supplier_name"), "purchase_orders", ["supplier_name"], unique=False)

    op.create_table(
        "purchase_order_items",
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
        sa.ForeignKeyConstraint(["order_id"], ["purchase_orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_purchase_order_items_order_id"), "purchase_order_items", ["order_id"], unique=False)
    op.create_index(op.f("ix_purchase_order_items_vehicle_id"), "purchase_order_items", ["vehicle_id"], unique=False)
    op.create_index(op.f("ix_purchase_order_items_sku_id"), "purchase_order_items", ["sku_id"], unique=False)

    op.drop_constraint("ck_financial_records_related_order_type", "financial_records", type_="check")
    op.create_check_constraint(
        "ck_financial_records_related_order_type",
        "financial_records",
        "related_order_type IN ('无', '入库单', '出库单', '采购下单')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_financial_records_related_order_type", "financial_records", type_="check")
    op.create_check_constraint(
        "ck_financial_records_related_order_type",
        "financial_records",
        "related_order_type IN ('无', '入库单', '出库单')",
    )

    op.drop_index(op.f("ix_purchase_order_items_sku_id"), table_name="purchase_order_items")
    op.drop_index(op.f("ix_purchase_order_items_vehicle_id"), table_name="purchase_order_items")
    op.drop_index(op.f("ix_purchase_order_items_order_id"), table_name="purchase_order_items")
    op.drop_table("purchase_order_items")

    op.drop_index(op.f("ix_purchase_orders_supplier_name"), table_name="purchase_orders")
    op.drop_index(op.f("ix_purchase_orders_status"), table_name="purchase_orders")
    op.drop_index(op.f("ix_purchase_orders_ordered_at"), table_name="purchase_orders")
    op.drop_index(op.f("ix_purchase_orders_order_no"), table_name="purchase_orders")
    op.drop_index(op.f("ix_purchase_orders_owner_user_id"), table_name="purchase_orders")
    op.drop_table("purchase_orders")
