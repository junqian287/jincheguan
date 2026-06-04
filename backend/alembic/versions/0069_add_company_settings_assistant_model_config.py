"""add company settings assistant model config

Revision ID: 0069
Revises: 0068
Create Date: 2026-06-04 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0069"
down_revision = "0068"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "company_settings",
        sa.Column("assistant_provider", sa.String(length=40), nullable=True),
    )
    op.add_column(
        "company_settings",
        sa.Column("assistant_base_url", sa.String(length=300), nullable=True),
    )
    op.add_column(
        "company_settings",
        sa.Column("assistant_model", sa.String(length=120), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("company_settings", "assistant_model")
    op.drop_column("company_settings", "assistant_base_url")
    op.drop_column("company_settings", "assistant_provider")
