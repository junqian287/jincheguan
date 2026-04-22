"""add stock out account link

Revision ID: 0034
Revises: 0033
Create Date: 2026-04-13 21:30:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("stock_out_orders", sa.Column("account_id", sa.UUID(), nullable=True))
    op.add_column("stock_out_orders", sa.Column("account_name", sa.String(length=50), nullable=True))
    op.create_index(op.f("ix_stock_out_orders_account_id"), "stock_out_orders", ["account_id"], unique=False)
    op.create_index(op.f("ix_stock_out_orders_account_name"), "stock_out_orders", ["account_name"], unique=False)
    op.create_foreign_key(
        "fk_stock_out_orders_account_id_accounts",
        "stock_out_orders",
        "accounts",
        ["account_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_stock_out_orders_account_id_accounts", "stock_out_orders", type_="foreignkey")
    op.drop_index(op.f("ix_stock_out_orders_account_name"), table_name="stock_out_orders")
    op.drop_index(op.f("ix_stock_out_orders_account_id"), table_name="stock_out_orders")
    op.drop_column("stock_out_orders", "account_name")
    op.drop_column("stock_out_orders", "account_id")
