"""expand financial related order types

Revision ID: 0060
Revises: 0059
Create Date: 2026-05-16 00:00:00.000000
"""

from __future__ import annotations

from alembic import op


revision = "0060"
down_revision = "0059"
branch_labels = None
depends_on = None


NEW_TYPES = (
    "'无'",
    "'入库单'",
    "'出库单'",
    "'采购下单'",
    "'采购退货'",
    "'采购换货'",
    "'销售退货'",
    "'销售换货'",
)
OLD_TYPES = ("'无'", "'入库单'", "'出库单'", "'采购下单'")


def upgrade() -> None:
    op.drop_constraint(
        "ck_financial_records_related_order_type",
        "financial_records",
        type_="check",
    )
    op.create_check_constraint(
        "ck_financial_records_related_order_type",
        "financial_records",
        f"related_order_type IN ({', '.join(NEW_TYPES)})",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_financial_records_related_order_type",
        "financial_records",
        type_="check",
    )
    op.create_check_constraint(
        "ck_financial_records_related_order_type",
        "financial_records",
        f"related_order_type IN ({', '.join(OLD_TYPES)})",
    )
