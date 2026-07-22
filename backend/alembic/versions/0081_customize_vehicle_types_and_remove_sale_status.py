"""customize vehicle types and remove catalog sale status

Revision ID: 0081
Revises: 0080
Create Date: 2026-07-18 00:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0081"
down_revision = "0080"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SELECT set_config('app.bypass_rls', 'on', true)")
    op.create_table(
        "vehicle_type_definitions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("owner_user_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=20), nullable=False),
        sa.Column("name_normalized", sa.String(length=20), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "owner_user_id",
            "name_normalized",
            name="uq_vehicle_type_definitions_owner_name_normalized",
        ),
    )
    op.create_index(
        op.f("ix_vehicle_type_definitions_owner_user_id"),
        "vehicle_type_definitions",
        ["owner_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_vehicle_type_definitions_sort_order"),
        "vehicle_type_definitions",
        ["sort_order"],
        unique=False,
    )

    op.execute(
        """
        WITH source_types AS (
            SELECT DISTINCT
                owner_user_id,
                btrim(vehicle_type) AS name,
                lower(regexp_replace(btrim(vehicle_type), '\\s+', ' ', 'g')) AS name_normalized
            FROM vehicles
            WHERE vehicle_type IS NOT NULL AND btrim(vehicle_type) <> ''
        ),
        deduped AS (
            SELECT owner_user_id, name_normalized, min(name) AS name
            FROM source_types
            GROUP BY owner_user_id, name_normalized
        ),
        ranked AS (
            SELECT
                owner_user_id,
                name,
                name_normalized,
                row_number() OVER (
                    PARTITION BY owner_user_id
                    ORDER BY
                        CASE name
                            WHEN '三开' THEN 0
                            WHEN '休闲' THEN 1
                            WHEN '半棚' THEN 2
                            WHEN '全棚' THEN 3
                            ELSE 4
                        END,
                        name
                ) - 1 AS sort_order
            FROM deduped
        )
        INSERT INTO vehicle_type_definitions (
            id, owner_user_id, name, name_normalized, sort_order
        )
        SELECT gen_random_uuid(), owner_user_id, name, name_normalized, sort_order
        FROM ranked
        """
    )

    op.execute('ALTER TABLE "vehicle_type_definitions" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "vehicle_type_definitions" FORCE ROW LEVEL SECURITY')
    op.execute(
        """
        CREATE POLICY "vehicle_type_definitions_tenant_isolation"
        ON "vehicle_type_definitions"
        FOR ALL
        USING ((SELECT app_rls_bypass()) OR owner_user_id = (SELECT app_rls_tenant_id()))
        WITH CHECK ((SELECT app_rls_bypass()) OR owner_user_id = (SELECT app_rls_tenant_id()))
        """
    )

    op.drop_constraint("ck_vehicles_vehicle_type", "vehicles", type_="check")
    op.drop_constraint("ck_vehicles_status", "vehicles", type_="check")
    op.drop_column("vehicles", "status")
    op.drop_table("vehicle_type_orders")


def downgrade() -> None:
    op.execute("SELECT set_config('app.bypass_rls', 'on', true)")
    op.create_table(
        "vehicle_type_orders",
        sa.Column("owner_user_id", sa.UUID(), nullable=False),
        sa.Column("key", sa.String(length=20), nullable=False),
        sa.Column("label", sa.String(length=20), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("owner_user_id", "key"),
    )
    op.create_index(
        op.f("ix_vehicle_type_orders_owner_user_id"),
        "vehicle_type_orders",
        ["owner_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_vehicle_type_orders_sort_order"),
        "vehicle_type_orders",
        ["sort_order"],
        unique=False,
    )
    op.execute(
        """
        INSERT INTO vehicle_type_orders (owner_user_id, key, label, sort_order)
        SELECT owner_user_id, name, name, sort_order
        FROM vehicle_type_definitions
        """
    )
    op.execute('ALTER TABLE "vehicle_type_orders" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "vehicle_type_orders" FORCE ROW LEVEL SECURITY')
    op.execute(
        """
        CREATE POLICY "vehicle_type_orders_user_isolation"
        ON "vehicle_type_orders"
        FOR ALL
        USING ((SELECT app_rls_bypass()) OR owner_user_id = (SELECT app_rls_user_id()))
        WITH CHECK ((SELECT app_rls_bypass()) OR owner_user_id = (SELECT app_rls_user_id()))
        """
    )

    op.add_column(
        "vehicles",
        sa.Column("status", sa.String(length=10), server_default="在售", nullable=False),
    )
    op.create_check_constraint(
        "ck_vehicles_status",
        "vehicles",
        "status IN ('在售', '停售')",
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM vehicles
                WHERE vehicle_type IS NOT NULL
                  AND vehicle_type NOT IN ('休闲', '三开', '半棚', '全棚')
            ) THEN
                RAISE EXCEPTION '无法降级：已有车辆使用自定义车型分类';
            END IF;
        END
        $$
        """
    )
    op.create_check_constraint(
        "ck_vehicles_vehicle_type",
        "vehicles",
        "vehicle_type IN ('休闲', '三开', '半棚', '全棚') OR vehicle_type IS NULL",
    )

    op.execute(
        'DROP POLICY IF EXISTS "vehicle_type_definitions_tenant_isolation" '
        'ON "vehicle_type_definitions"'
    )
    op.drop_index(
        op.f("ix_vehicle_type_definitions_sort_order"),
        table_name="vehicle_type_definitions",
    )
    op.drop_index(
        op.f("ix_vehicle_type_definitions_owner_user_id"),
        table_name="vehicle_type_definitions",
    )
    op.drop_table("vehicle_type_definitions")
