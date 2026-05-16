"""add inspection result reverted marker

Revision ID: 0062
Revises: 0061
Create Date: 2026-05-16 12:48:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0062"
down_revision = "0061"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "vehicle_inspection_task_items",
        sa.Column("result_reverted_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("vehicle_inspection_task_items", "result_reverted_at")
