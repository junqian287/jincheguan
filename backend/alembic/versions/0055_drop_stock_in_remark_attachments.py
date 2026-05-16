"""drop stock-in remark and attachment columns

Revision ID: 0055
Revises: 0054
Create Date: 2026-05-04 00:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0055"
down_revision = "0054"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("stock_in_orders", "attachments")
    op.drop_column("stock_in_orders", "remark")
    op.drop_column("stock_in_order_items", "remark")


def downgrade() -> None:
    op.add_column(
        "stock_in_order_items",
        sa.Column("remark", sa.String(length=200), nullable=True),
    )
    op.add_column(
        "stock_in_orders",
        sa.Column("remark", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "stock_in_orders",
        sa.Column(
            "attachments",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'::json"),
        ),
    )
