"""add purchase exchange frame ledger support

Revision ID: 0072
Revises: 0071
Create Date: 2026-06-04 00:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0072"
down_revision = "0071"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "purchase_exchange_order_items",
        sa.Column("frame_numbers", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "purchase_exchange_order_items",
        sa.Column("to_frame_numbers", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.alter_column("purchase_exchange_order_items", "frame_numbers", server_default=None)
    op.alter_column("purchase_exchange_order_items", "to_frame_numbers", server_default=None)

    op.add_column(
        "vehicle_units",
        sa.Column("source_order_type", sa.String(length=30), nullable=False, server_default="stock_in"),
    )
    op.add_column("vehicle_units", sa.Column("source_order_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("vehicle_units", sa.Column("source_order_no", sa.String(length=30), nullable=True))
    op.create_index(op.f("ix_vehicle_units_source_order_type"), "vehicle_units", ["source_order_type"], unique=False)
    op.create_index(op.f("ix_vehicle_units_source_order_id"), "vehicle_units", ["source_order_id"], unique=False)
    op.create_index(op.f("ix_vehicle_units_source_order_no"), "vehicle_units", ["source_order_no"], unique=False)
    op.execute(
        """
        UPDATE vehicle_units
        SET source_order_id = order_id,
            source_order_no = order_no
        WHERE source_order_id IS NULL
        """
    )
    op.alter_column(
        "vehicle_units",
        "order_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=True,
    )


def downgrade() -> None:
    op.execute("DELETE FROM vehicle_units WHERE order_id IS NULL")
    op.alter_column(
        "vehicle_units",
        "order_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=False,
    )
    op.drop_index(op.f("ix_vehicle_units_source_order_no"), table_name="vehicle_units")
    op.drop_index(op.f("ix_vehicle_units_source_order_id"), table_name="vehicle_units")
    op.drop_index(op.f("ix_vehicle_units_source_order_type"), table_name="vehicle_units")
    op.drop_column("vehicle_units", "source_order_no")
    op.drop_column("vehicle_units", "source_order_id")
    op.drop_column("vehicle_units", "source_order_type")
    op.drop_column("purchase_exchange_order_items", "to_frame_numbers")
    op.drop_column("purchase_exchange_order_items", "frame_numbers")
