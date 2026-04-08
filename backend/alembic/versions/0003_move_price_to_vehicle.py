"""move price fields from vehicle_skus to vehicles

Revision ID: 0003
Revises: 0002
Create Date: 2026-03-26
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # vehicles 表增加价格字段
    op.add_column("vehicles", sa.Column("cost_price", sa.Numeric(10, 2), nullable=True))
    op.add_column("vehicles", sa.Column("sale_price", sa.Numeric(10, 2), nullable=True))
    op.add_column("vehicles", sa.Column("wholesale_price", sa.Numeric(10, 2), nullable=True))

    # 将 SKU 中第一条价格数据回填到 vehicles
    op.execute("""
        UPDATE vehicles v
        SET
            cost_price = s.cost_price,
            sale_price = s.sale_price,
            wholesale_price = s.wholesale_price
        FROM (
            SELECT DISTINCT ON (vehicle_id)
                vehicle_id, cost_price, sale_price, wholesale_price
            FROM vehicle_skus
            ORDER BY vehicle_id, created_at
        ) s
        WHERE v.id = s.vehicle_id
    """)

    # 删除 vehicle_skus 中的价格字段
    op.drop_column("vehicle_skus", "cost_price")
    op.drop_column("vehicle_skus", "sale_price")
    op.drop_column("vehicle_skus", "wholesale_price")


def downgrade() -> None:
    op.add_column("vehicle_skus", sa.Column("cost_price", sa.Numeric(10, 2), nullable=True))
    op.add_column("vehicle_skus", sa.Column("sale_price", sa.Numeric(10, 2), nullable=True))
    op.add_column("vehicle_skus", sa.Column("wholesale_price", sa.Numeric(10, 2), nullable=True))

    op.execute("""
        UPDATE vehicle_skus s
        SET
            cost_price = v.cost_price,
            sale_price = v.sale_price,
            wholesale_price = v.wholesale_price
        FROM vehicles v
        WHERE s.vehicle_id = v.id
    """)

    op.drop_column("vehicles", "cost_price")
    op.drop_column("vehicles", "sale_price")
    op.drop_column("vehicles", "wholesale_price")
