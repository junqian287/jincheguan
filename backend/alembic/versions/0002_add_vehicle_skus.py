"""add vehicle_skus table and remove sku fields from vehicles

Revision ID: 0002
Revises: 0001
Create Date: 2026-03-26
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 新增 vehicle_skus 表
    op.create_table(
        "vehicle_skus",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "vehicle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("vehicles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("color", sa.String(50), nullable=True),
        sa.Column("stock", sa.Integer, nullable=False, server_default="0"),
        sa.Column("cost_price", sa.Numeric(10, 2), nullable=True),
        sa.Column("sale_price", sa.Numeric(10, 2), nullable=True),
        sa.Column("wholesale_price", sa.Numeric(10, 2), nullable=True),
        sa.Column("image_url", sa.String(500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_vehicle_skus_vehicle_id", "vehicle_skus", ["vehicle_id"])

    # 将 vehicles 表现有 SKU 数据迁移到 vehicle_skus（每辆车生成一条默认 SKU）
    op.execute("""
        INSERT INTO vehicle_skus (id, vehicle_id, color, stock, cost_price, sale_price, wholesale_price, image_url)
        SELECT
            gen_random_uuid(),
            id,
            color,
            COALESCE(stock, 0),
            cost_price,
            sale_price,
            wholesale_price,
            image_url
        FROM vehicles
    """)

    # 从 vehicles 表删除已迁移到 SKU 的字段
    op.drop_column("vehicles", "color")
    op.drop_column("vehicles", "stock")
    op.drop_column("vehicles", "cost_price")
    op.drop_column("vehicles", "sale_price")
    op.drop_column("vehicles", "wholesale_price")


def downgrade() -> None:
    # 恢复 vehicles 表字段
    op.add_column("vehicles", sa.Column("color", sa.String(50), nullable=True))
    op.add_column("vehicles", sa.Column("stock", sa.Integer, nullable=False, server_default="0"))
    op.add_column("vehicles", sa.Column("cost_price", sa.Numeric(10, 2), nullable=True))
    op.add_column("vehicles", sa.Column("sale_price", sa.Numeric(10, 2), nullable=True))
    op.add_column("vehicles", sa.Column("wholesale_price", sa.Numeric(10, 2), nullable=True))

    # 将第一条 SKU 数据写回 vehicles
    op.execute("""
        UPDATE vehicles v
        SET
            color = s.color,
            stock = s.stock,
            cost_price = s.cost_price,
            sale_price = s.sale_price,
            wholesale_price = s.wholesale_price
        FROM (
            SELECT DISTINCT ON (vehicle_id)
                vehicle_id, color, stock, cost_price, sale_price, wholesale_price
            FROM vehicle_skus
            ORDER BY vehicle_id, created_at
        ) s
        WHERE v.id = s.vehicle_id
    """)

    op.drop_index("ix_vehicle_skus_vehicle_id", table_name="vehicle_skus")
    op.drop_table("vehicle_skus")
