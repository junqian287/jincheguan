"""add plate selection site

Revision ID: 0061
Revises: 0060
Create Date: 2026-05-16 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0061"
down_revision = "0060"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "vehicle_units",
        sa.Column("plate_selection_site_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index(
        "ix_vehicle_units_plate_selection_site_id",
        "vehicle_units",
        ["plate_selection_site_id"],
    )
    op.create_foreign_key(
        "fk_vehicle_units_plate_selection_site_id_counterparties",
        "vehicle_units",
        "counterparties",
        ["plate_selection_site_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_vehicle_units_plate_selection_site_id_counterparties",
        "vehicle_units",
        type_="foreignkey",
    )
    op.drop_index("ix_vehicle_units_plate_selection_site_id", table_name="vehicle_units")
    op.drop_column("vehicle_units", "plate_selection_site_id")
