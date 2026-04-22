"""add purchase order inbound status

Revision ID: 0031
Revises: 0030
Create Date: 2026-04-13 11:10:00.000000
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("purchase_orders", sa.Column("inbound_at", sa.DateTime(timezone=True), nullable=True))
    op.drop_constraint("ck_purchase_orders_status", "purchase_orders", type_="check")
    op.create_check_constraint(
        "ck_purchase_orders_status",
        "purchase_orders",
        "status IN ('草稿', '已下单', '已入库', '已作废')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_purchase_orders_status", "purchase_orders", type_="check")
    op.create_check_constraint(
        "ck_purchase_orders_status",
        "purchase_orders",
        "status IN ('草稿', '已下单', '已作废')",
    )
    op.drop_column("purchase_orders", "inbound_at")
