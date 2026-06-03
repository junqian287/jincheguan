"""add company settings assistant api key

Revision ID: 0068
Revises: 0067
Create Date: 2026-06-02 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0068"
down_revision = "0067"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "company_settings",
        sa.Column("assistant_api_key_cipher", sa.String(length=1000), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("company_settings", "assistant_api_key_cipher")
