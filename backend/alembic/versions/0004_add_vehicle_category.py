"""add vehicle_category to vehicles

Revision ID: 0004
Revises: 0003
Create Date: 2026-03-26
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 新增大类字段，存量数据默认归为三轮车
    op.add_column(
        "vehicles",
        sa.Column(
            "vehicle_category",
            sa.String(10),
            nullable=False,
            server_default="三轮车",
        ),
    )
    op.create_check_constraint(
        "ck_vehicles_vehicle_category",
        "vehicles",
        "vehicle_category IN ('两轮车', '三轮车')",
    )

    # vehicle_type 改为可空（两轮车不需要子类型）
    op.alter_column("vehicles", "vehicle_type", nullable=True)

    # 原有的 NOT NULL 约束需要先删再重建（允许 NULL）
    op.drop_constraint("ck_vehicles_vehicle_type", "vehicles", type_="check")
    op.create_check_constraint(
        "ck_vehicles_vehicle_type",
        "vehicles",
        "vehicle_type IN ('休闲', '三开', '半棚', '全棚') OR vehicle_type IS NULL",
    )


def downgrade() -> None:
    op.drop_constraint("ck_vehicles_vehicle_type", "vehicles", type_="check")
    op.create_check_constraint(
        "ck_vehicles_vehicle_type",
        "vehicles",
        "vehicle_type IN ('休闲', '三开', '半棚', '全棚')",
    )
    op.alter_column("vehicles", "vehicle_type", nullable=False)
    op.drop_constraint("ck_vehicles_vehicle_category", "vehicles", type_="check")
    op.drop_column("vehicles", "vehicle_category")
