"""add stock movement source order fields

Revision ID: 0076
Revises: 0075
Create Date: 2026-06-11 02:25:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0076"
down_revision = "0075"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "stock_movements",
        sa.Column("source_order_type", sa.String(length=30), nullable=False, server_default="stock_in"),
    )
    op.add_column(
        "stock_movements",
        sa.Column("source_order_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "stock_movements",
        sa.Column("source_order_no", sa.String(length=30), nullable=True),
    )
    op.create_index(
        op.f("ix_stock_movements_source_order_type"),
        "stock_movements",
        ["source_order_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_stock_movements_source_order_id"),
        "stock_movements",
        ["source_order_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_stock_movements_source_order_no"),
        "stock_movements",
        ["source_order_no"],
        unique=False,
    )
    op.execute(
        """
        UPDATE stock_movements
        SET source_order_id = order_id,
            source_order_no = order_no
        WHERE source_order_id IS NULL
        """
    )
    op.alter_column(
        "stock_movements",
        "order_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "stock_movements",
        "order_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=False,
    )
    op.drop_index(op.f("ix_stock_movements_source_order_no"), table_name="stock_movements")
    op.drop_index(op.f("ix_stock_movements_source_order_id"), table_name="stock_movements")
    op.drop_index(op.f("ix_stock_movements_source_order_type"), table_name="stock_movements")
    op.drop_column("stock_movements", "source_order_no")
    op.drop_column("stock_movements", "source_order_id")
    op.drop_column("stock_movements", "source_order_type")
