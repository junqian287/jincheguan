"""isolate navigation and vehicle type orders

Revision ID: 0021
Revises: 0020
Create Date: 2026-04-09 15:10:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0021"
down_revision = "0020"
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
    for table in ("navigation_item_orders", "vehicle_type_orders"):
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

    op.drop_constraint("navigation_item_orders_pkey", "navigation_item_orders", type_="primary")
    op.create_primary_key(
        "navigation_item_orders_pkey",
        "navigation_item_orders",
        ["owner_user_id", "key"],
    )

    op.drop_constraint("vehicle_type_orders_pkey", "vehicle_type_orders", type_="primary")
    op.create_primary_key(
        "vehicle_type_orders_pkey",
        "vehicle_type_orders",
        ["owner_user_id", "key"],
    )


def downgrade() -> None:
    op.drop_constraint("vehicle_type_orders_pkey", "vehicle_type_orders", type_="primary")
    op.create_primary_key("vehicle_type_orders_pkey", "vehicle_type_orders", ["key"])

    op.drop_constraint("navigation_item_orders_pkey", "navigation_item_orders", type_="primary")
    op.create_primary_key("navigation_item_orders_pkey", "navigation_item_orders", ["key"])

    for table in ("vehicle_type_orders", "navigation_item_orders"):
        op.drop_constraint(f"fk_{table}_owner_user_id_users", table, type_="foreignkey")
        op.drop_index(op.f(f"ix_{table}_owner_user_id"), table_name=table)
        op.drop_column(table, "owner_user_id")
