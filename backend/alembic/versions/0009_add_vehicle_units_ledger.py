"""add vehicle units ledger

Revision ID: 0009
Revises: 0008
Create Date: 2026-04-08
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "vehicle_units",
        sa.Column("frame_number", sa.String(length=30), nullable=False),
        sa.Column("vehicle_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sku_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_no", sa.String(length=30), nullable=False),
        sa.Column("vehicle_name", sa.String(length=100), nullable=False),
        sa.Column("sku_color", sa.String(length=50), nullable=True),
        sa.Column("supplier_name", sa.String(length=100), nullable=True),
        sa.Column("handler_name", sa.String(length=50), nullable=True),
        sa.Column("warehouse_name", sa.String(length=50), nullable=False),
        sa.Column("inbound_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="in_stock"),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('in_stock', 'voided')", name="ck_vehicle_units_status"),
        sa.ForeignKeyConstraint(["order_id"], ["stock_in_orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("frame_number"),
    )
    op.create_index(op.f("ix_vehicle_units_vehicle_id"), "vehicle_units", ["vehicle_id"], unique=False)
    op.create_index(op.f("ix_vehicle_units_sku_id"), "vehicle_units", ["sku_id"], unique=False)
    op.create_index(op.f("ix_vehicle_units_order_id"), "vehicle_units", ["order_id"], unique=False)
    op.create_index(op.f("ix_vehicle_units_order_no"), "vehicle_units", ["order_no"], unique=False)
    op.create_index(op.f("ix_vehicle_units_inbound_at"), "vehicle_units", ["inbound_at"], unique=False)
    op.create_index(op.f("ix_vehicle_units_status"), "vehicle_units", ["status"], unique=False)

    op.execute(
        """
        INSERT INTO vehicle_units (
            frame_number,
            vehicle_id,
            sku_id,
            order_id,
            order_no,
            vehicle_name,
            sku_color,
            supplier_name,
            handler_name,
            warehouse_name,
            inbound_at,
            status,
            created_at,
            updated_at
        )
        SELECT DISTINCT
            elem.value AS frame_number,
            item.vehicle_id,
            item.sku_id,
            item.order_id,
            ord.order_no,
            item.vehicle_name,
            item.sku_color,
            ord.supplier_name,
            ord.handler_name,
            ord.warehouse_name,
            ord.inbound_at,
            'in_stock' AS status,
            COALESCE(ord.confirmed_at, ord.inbound_at, NOW()) AS created_at,
            NOW() AS updated_at
        FROM stock_in_order_items AS item
        JOIN stock_in_orders AS ord ON ord.id = item.order_id
        CROSS JOIN LATERAL jsonb_array_elements_text(item.frame_numbers::jsonb) AS elem(value)
        WHERE ord.status = '已入库'
        ON CONFLICT (frame_number) DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_vehicle_units_status"), table_name="vehicle_units")
    op.drop_index(op.f("ix_vehicle_units_inbound_at"), table_name="vehicle_units")
    op.drop_index(op.f("ix_vehicle_units_order_id"), table_name="vehicle_units")
    op.drop_index(op.f("ix_vehicle_units_order_no"), table_name="vehicle_units")
    op.drop_index(op.f("ix_vehicle_units_sku_id"), table_name="vehicle_units")
    op.drop_index(op.f("ix_vehicle_units_vehicle_id"), table_name="vehicle_units")
    op.drop_table("vehicle_units")
