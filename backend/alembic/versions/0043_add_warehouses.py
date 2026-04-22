"""add warehouses

Revision ID: 0043
Revises: 0042
Create Date: 2026-04-16 10:20:00.000000
"""

from __future__ import annotations

import uuid

from alembic import op
import sqlalchemy as sa


revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "warehouses",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("owner_user_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("contact_name", sa.String(length=50), nullable=True),
        sa.Column("contact_phone", sa.String(length=30), nullable=True),
        sa.Column("address", sa.String(length=200), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="启用"),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("remark", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_user_id", "name", name="uq_warehouses_owner_name"),
    )
    op.create_index(op.f("ix_warehouses_owner_user_id"), "warehouses", ["owner_user_id"], unique=False)
    op.create_index(op.f("ix_warehouses_status"), "warehouses", ["status"], unique=False)
    op.create_index(op.f("ix_warehouses_is_default"), "warehouses", ["is_default"], unique=False)

    connection = op.get_bind()
    scope_rows = connection.execute(
        sa.text(
            """
            SELECT DISTINCT COALESCE(tenant_id, id) AS owner_user_id
            FROM users
            WHERE COALESCE(tenant_id, id) IS NOT NULL
            """
        )
    ).mappings()

    warehouse_table = sa.table(
        "warehouses",
        sa.column("id", sa.UUID()),
        sa.column("owner_user_id", sa.UUID()),
        sa.column("name", sa.String(length=50)),
        sa.column("status", sa.String(length=20)),
        sa.column("is_default", sa.Boolean()),
    )
    payload = [
        {
            "id": uuid.uuid4(),
            "owner_user_id": row["owner_user_id"],
            "name": "主仓库",
            "status": "启用",
            "is_default": True,
        }
        for row in scope_rows
    ]
    if payload:
        connection.execute(sa.insert(warehouse_table), payload)


def downgrade() -> None:
    op.drop_index(op.f("ix_warehouses_is_default"), table_name="warehouses")
    op.drop_index(op.f("ix_warehouses_status"), table_name="warehouses")
    op.drop_index(op.f("ix_warehouses_owner_user_id"), table_name="warehouses")
    op.drop_table("warehouses")
