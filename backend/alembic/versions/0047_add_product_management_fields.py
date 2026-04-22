"""add product management fields

Revision ID: 0047
Revises: 0046
Create Date: 2026-04-16 22:30:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0047"
down_revision = "0046"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "vehicles",
        sa.Column("product_type", sa.String(length=10), nullable=False, server_default="整车"),
    )
    op.add_column(
        "vehicles",
        sa.Column("compatible_model", sa.String(length=100), nullable=True),
    )
    op.alter_column("vehicles", "vehicle_category", existing_type=sa.String(length=10), nullable=True)

    op.drop_constraint("ck_vehicles_vehicle_category", "vehicles", type_="check")
    op.drop_constraint("ck_vehicles_vehicle_type", "vehicles", type_="check")
    op.create_check_constraint(
        "ck_vehicles_product_type",
        "vehicles",
        "product_type IN ('整车', '电池', '配件')",
    )
    op.create_check_constraint(
        "ck_vehicles_vehicle_category",
        "vehicles",
        "vehicle_category IN ('两轮车', '三轮车') OR vehicle_category IS NULL",
    )
    op.create_check_constraint(
        "ck_vehicles_vehicle_type",
        "vehicles",
        "vehicle_type IN ('休闲', '三开', '半棚', '全棚') OR vehicle_type IS NULL",
    )
    op.create_index(op.f("ix_vehicles_product_type"), "vehicles", ["product_type"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_vehicles_product_type"), table_name="vehicles")
    op.drop_constraint("ck_vehicles_product_type", "vehicles", type_="check")
    op.drop_constraint("ck_vehicles_vehicle_category", "vehicles", type_="check")
    op.drop_constraint("ck_vehicles_vehicle_type", "vehicles", type_="check")

    op.execute(
        """
        UPDATE vehicles
        SET vehicle_category = COALESCE(vehicle_category, '三轮车')
        WHERE vehicle_category IS NULL
        """
    )
    op.alter_column("vehicles", "vehicle_category", existing_type=sa.String(length=10), nullable=False)

    op.create_check_constraint(
        "ck_vehicles_vehicle_category",
        "vehicles",
        "vehicle_category IN ('两轮车', '三轮车')",
    )
    op.create_check_constraint(
        "ck_vehicles_vehicle_type",
        "vehicles",
        "vehicle_type IN ('休闲', '三开', '半棚', '全棚') OR vehicle_type IS NULL",
    )

    op.drop_column("vehicles", "compatible_model")
    op.drop_column("vehicles", "product_type")
