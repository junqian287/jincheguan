"""create vehicles table

Revision ID: 0001
Revises:
Create Date: 2026-03-25
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "vehicles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("brand", sa.String(50), nullable=False),
        sa.Column("model_name", sa.String(100), nullable=False),
        sa.Column(
            "vehicle_type",
            sa.String(20),
            sa.CheckConstraint(
                "vehicle_type IN ('休闲', '三开', '半棚', '全棚')",
                name="ck_vehicles_vehicle_type",
            ),
            nullable=False,
        ),
        sa.Column("color", sa.String(50), nullable=True),
        sa.Column("motor_power", sa.Integer, nullable=True),
        sa.Column("battery_spec", sa.String(50), nullable=True),
        sa.Column("cost_price", sa.Numeric(10, 2), nullable=True),
        sa.Column("sale_price", sa.Numeric(10, 2), nullable=True),
        sa.Column("wholesale_price", sa.Numeric(10, 2), nullable=True),
        sa.Column("image_url", sa.String(500), nullable=True),
        sa.Column(
            "status",
            sa.String(10),
            sa.CheckConstraint(
                "status IN ('在售', '停售')",
                name="ck_vehicles_status",
            ),
            nullable=False,
            server_default="在售",
        ),
        sa.Column("stock", sa.Integer, nullable=False, server_default="0"),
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
    op.create_index("ix_vehicles_brand", "vehicles", ["brand"])


def downgrade() -> None:
    op.drop_index("ix_vehicles_brand", table_name="vehicles")
    op.drop_table("vehicles")
