"""add owner user isolation

Revision ID: 0020
Revises: 0019
Create Date: 2026-04-09 11:30:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def _seed_owner(table_name: str) -> None:
    op.execute(
        f"""
        UPDATE {table_name}
        SET owner_user_id = (
            SELECT id
            FROM users
            ORDER BY created_at ASC
            LIMIT 1
        )
        WHERE owner_user_id IS NULL
        """
    )


def upgrade() -> None:
    for table in ("vehicles", "counterparties", "stock_in_orders", "stock_out_orders", "financial_records"):
        op.add_column(table, sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=True))
        op.create_index(op.f(f"ix_{table}_owner_user_id"), table, ["owner_user_id"], unique=False)
        op.create_foreign_key(
            f"fk_{table}_owner_user_id_users",
            table,
            "users",
            ["owner_user_id"],
            ["id"],
            ondelete="CASCADE",
        )
        _seed_owner(table)
        op.alter_column(table, "owner_user_id", nullable=False)

    op.drop_constraint("uq_counterparties_name", "counterparties", type_="unique")
    op.create_unique_constraint(
        "uq_counterparties_owner_name", "counterparties", ["owner_user_id", "name"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_counterparties_owner_name", "counterparties", type_="unique")
    op.create_unique_constraint("uq_counterparties_name", "counterparties", ["name"])

    for table in ("financial_records", "stock_out_orders", "stock_in_orders", "counterparties", "vehicles"):
        op.drop_constraint(f"fk_{table}_owner_user_id_users", table, type_="foreignkey")
        op.drop_index(op.f(f"ix_{table}_owner_user_id"), table_name=table)
        op.drop_column(table, "owner_user_id")
