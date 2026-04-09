"""add navigation item orders

Revision ID: 0013
Revises: 0012
Create Date: 2026-04-08 00:00:01.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0013"
down_revision: Union[str, None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "navigation_item_orders",
        sa.Column("key", sa.String(length=50), nullable=False),
        sa.Column("label", sa.String(length=50), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )
    op.create_index(
        op.f("ix_navigation_item_orders_sort_order"),
        "navigation_item_orders",
        ["sort_order"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_navigation_item_orders_sort_order"), table_name="navigation_item_orders")
    op.drop_table("navigation_item_orders")
