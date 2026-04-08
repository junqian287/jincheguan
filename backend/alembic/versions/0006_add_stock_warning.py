"""add stock_warning to vehicles

Revision ID: 0005
Revises: 0004
Create Date: 2026-03-27
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "vehicles",
        sa.Column("stock_warning", sa.Integer, nullable=False, server_default="10"),
    )


def downgrade() -> None:
    op.drop_column("vehicles", "stock_warning")
