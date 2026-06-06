"""add warehouse stock balances

Revision ID: 0071
Revises: 0070
Create Date: 2026-06-04 00:00:00.000000
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0071"
down_revision = "0070"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "warehouse_stock_balances",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sku_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("warehouse_name", sa.String(length=50), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("quantity >= 0", name="ck_warehouse_stock_balances_quantity_nonnegative"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "owner_user_id",
            "sku_id",
            "warehouse_name",
            name="uq_warehouse_stock_balances_owner_sku_warehouse",
        ),
    )
    op.create_index(
        op.f("ix_warehouse_stock_balances_owner_user_id"),
        "warehouse_stock_balances",
        ["owner_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_warehouse_stock_balances_sku_id"),
        "warehouse_stock_balances",
        ["sku_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_warehouse_stock_balances_warehouse_name"),
        "warehouse_stock_balances",
        ["warehouse_name"],
        unique=False,
    )

    _backfill_warehouse_stock_balances(op.get_bind())
    _enable_rls()


def downgrade() -> None:
    op.execute('DROP POLICY IF EXISTS "warehouse_stock_balances_tenant_isolation" ON "warehouse_stock_balances"')
    op.execute('ALTER TABLE "warehouse_stock_balances" NO FORCE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "warehouse_stock_balances" DISABLE ROW LEVEL SECURITY')
    op.drop_index(op.f("ix_warehouse_stock_balances_warehouse_name"), table_name="warehouse_stock_balances")
    op.drop_index(op.f("ix_warehouse_stock_balances_sku_id"), table_name="warehouse_stock_balances")
    op.drop_index(op.f("ix_warehouse_stock_balances_owner_user_id"), table_name="warehouse_stock_balances")
    op.drop_table("warehouse_stock_balances")


def _enable_rls() -> None:
    op.execute('ALTER TABLE "warehouse_stock_balances" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "warehouse_stock_balances" FORCE ROW LEVEL SECURITY')
    op.execute(
        """
        CREATE POLICY "warehouse_stock_balances_tenant_isolation"
        ON "warehouse_stock_balances"
        FOR ALL
        USING ((SELECT app_rls_bypass()) OR owner_user_id = (SELECT app_rls_tenant_id()))
        WITH CHECK ((SELECT app_rls_bypass()) OR owner_user_id = (SELECT app_rls_tenant_id()))
        """
    )


def _backfill_warehouse_stock_balances(connection) -> None:
    default_warehouse_by_owner = _load_default_warehouses(connection)
    balances: dict[tuple[Any, Any, str], int] = defaultdict(int)
    tracked_by_sku: dict[tuple[Any, Any], int] = defaultdict(int)

    for row in _rows(
        connection,
        """
        SELECT
            v.owner_user_id AS owner_user_id,
            vu.sku_id AS sku_id,
            COALESCE(vu.warehouse_name, '') AS warehouse_name,
            COUNT(*) AS quantity
        FROM vehicle_units vu
        JOIN vehicles v ON v.id = vu.vehicle_id
        WHERE vu.status = 'in_stock'
        GROUP BY v.owner_user_id, vu.sku_id, vu.warehouse_name
        """,
    ):
        owner_user_id = row["owner_user_id"]
        sku_id = row["sku_id"]
        warehouse_name = row["warehouse_name"] or default_warehouse_by_owner.get(owner_user_id) or "主仓库"
        quantity = int(row["quantity"] or 0)
        balances[(owner_user_id, sku_id, warehouse_name)] += quantity
        tracked_by_sku[(owner_user_id, sku_id)] += quantity

    for row in _rows(
        connection,
        """
        SELECT
            v.owner_user_id AS owner_user_id,
            vs.id AS sku_id,
            COALESCE(vs.stock, 0) AS stock
        FROM vehicle_skus vs
        JOIN vehicles v ON v.id = vs.vehicle_id
        """,
    ):
        owner_user_id = row["owner_user_id"]
        sku_id = row["sku_id"]
        stock = int(row["stock"] or 0)
        untracked_quantity = max(stock - tracked_by_sku.get((owner_user_id, sku_id), 0), 0)
        if untracked_quantity <= 0:
            continue
        warehouse_name = default_warehouse_by_owner.get(owner_user_id) or "主仓库"
        balances[(owner_user_id, sku_id, warehouse_name)] += untracked_quantity

    payload = [
        {
            "id": uuid.uuid4(),
            "owner_user_id": owner_user_id,
            "sku_id": sku_id,
            "warehouse_name": warehouse_name,
            "quantity": quantity,
        }
        for (owner_user_id, sku_id, warehouse_name), quantity in balances.items()
        if quantity > 0
    ]
    if not payload:
        return

    table = sa.table(
        "warehouse_stock_balances",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("owner_user_id", postgresql.UUID(as_uuid=True)),
        sa.column("sku_id", postgresql.UUID(as_uuid=True)),
        sa.column("warehouse_name", sa.String(length=50)),
        sa.column("quantity", sa.Integer()),
    )
    connection.execute(sa.insert(table), payload)


def _load_default_warehouses(connection) -> dict[Any, str]:
    rows = _rows(
        connection,
        """
        SELECT DISTINCT ON (owner_user_id)
            owner_user_id,
            name
        FROM warehouses
        ORDER BY owner_user_id, is_default DESC, created_at ASC, name ASC
        """,
    )
    return {row["owner_user_id"]: row["name"] for row in rows}


def _rows(connection, sql: str) -> list[dict[str, Any]]:
    return [dict(row._mapping) for row in connection.execute(sa.text(sql))]
