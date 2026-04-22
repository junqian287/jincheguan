"""add financial reference amount

Revision ID: 0032
Revises: 0031
Create Date: 2026-04-13 16:30:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("financial_records", sa.Column("reference_amount", sa.Numeric(12, 2), nullable=True))
    op.execute(
        """
        UPDATE financial_records
        SET reference_amount = amount
        WHERE related_order_type = '采购下单' AND reference_amount IS NULL
        """
    )


def downgrade() -> None:
    op.drop_column("financial_records", "reference_amount")
