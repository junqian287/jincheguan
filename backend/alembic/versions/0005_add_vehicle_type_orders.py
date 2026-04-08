"""add vehicle_type_orders table

Revision ID: 0005
Revises: 0004
Create Date: 2026-03-26
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "vehicle_type_orders",
        sa.Column("key", sa.String(length=20), nullable=False),
        sa.Column("label", sa.String(length=20), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )
    op.create_index(
        "ix_vehicle_type_orders_sort_order",
        "vehicle_type_orders",
        ["sort_order"],
        unique=False,
    )

    vehicle_types = ["三开", "休闲", "半棚", "全棚"]
    vehicle_type_orders = sa.table(
        "vehicle_type_orders",
        sa.column("key", sa.String),
        sa.column("label", sa.String),
        sa.column("sort_order", sa.Integer),
    )
    op.bulk_insert(
        vehicle_type_orders,
        [
            {"key": key, "label": key, "sort_order": index}
            for index, key in enumerate(vehicle_types)
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_vehicle_type_orders_sort_order", table_name="vehicle_type_orders")
    op.drop_table("vehicle_type_orders")
