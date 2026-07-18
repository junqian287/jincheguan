"""add stock in approval fields

Revision ID: 0078
Revises: 0077
Create Date: 2026-07-01 17:40:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0078"
down_revision = "0077"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("stock_in_orders", sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("stock_in_orders", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("stock_in_orders", sa.Column("reviewer_name", sa.String(length=50), nullable=True))
    op.add_column("stock_in_orders", sa.Column("reject_reason", sa.String(length=200), nullable=True))

    op.execute("ALTER TABLE stock_in_orders DROP CONSTRAINT IF EXISTS ck_stock_in_orders_status")
    op.create_check_constraint(
        "ck_stock_in_orders_status",
        "stock_in_orders",
        "status IN ('草稿', '待审核', '已驳回', '已入库', '已作废')",
    )


def downgrade() -> None:
    op.execute("UPDATE stock_in_orders SET status = '草稿' WHERE status IN ('待审核', '已驳回')")
    op.execute("ALTER TABLE stock_in_orders DROP CONSTRAINT IF EXISTS ck_stock_in_orders_status")
    op.create_check_constraint(
        "ck_stock_in_orders_status",
        "stock_in_orders",
        "status IN ('草稿', '已入库', '已作废')",
    )

    op.drop_column("stock_in_orders", "reject_reason")
    op.drop_column("stock_in_orders", "reviewer_name")
    op.drop_column("stock_in_orders", "reviewed_at")
    op.drop_column("stock_in_orders", "submitted_at")
