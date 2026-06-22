"""fix vehicle units source order rls

Revision ID: 0075
Revises: 0074
Create Date: 2026-06-11 00:00:00.000000
"""

from __future__ import annotations

from alembic import op


revision = "0075"
down_revision = "0074"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute('DROP POLICY IF EXISTS "vehicle_units_parent_tenant_isolation" ON "vehicle_units"')
    op.execute('ALTER TABLE "vehicle_units" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "vehicle_units" FORCE ROW LEVEL SECURITY')
    op.execute(
        """
        CREATE POLICY "vehicle_units_parent_tenant_isolation"
        ON "vehicle_units"
        FOR ALL
        USING (
            (SELECT app_rls_bypass())
            OR EXISTS (
                SELECT 1
                FROM "stock_in_orders" parent_row
                WHERE parent_row."id" = "vehicle_units"."order_id"
                  AND parent_row.owner_user_id = (SELECT app_rls_tenant_id())
            )
            OR EXISTS (
                SELECT 1
                FROM "purchase_exchange_orders" parent_row
                WHERE parent_row."id" = "vehicle_units"."source_order_id"
                  AND "vehicle_units"."source_order_type" = 'purchase_exchange'
                  AND parent_row.owner_user_id = (SELECT app_rls_tenant_id())
            )
        )
        WITH CHECK (
            (SELECT app_rls_bypass())
            OR EXISTS (
                SELECT 1
                FROM "stock_in_orders" parent_row
                WHERE parent_row."id" = "vehicle_units"."order_id"
                  AND parent_row.owner_user_id = (SELECT app_rls_tenant_id())
            )
            OR EXISTS (
                SELECT 1
                FROM "purchase_exchange_orders" parent_row
                WHERE parent_row."id" = "vehicle_units"."source_order_id"
                  AND "vehicle_units"."source_order_type" = 'purchase_exchange'
                  AND parent_row.owner_user_id = (SELECT app_rls_tenant_id())
            )
        )
        """
    )


def downgrade() -> None:
    op.execute('DROP POLICY IF EXISTS "vehicle_units_parent_tenant_isolation" ON "vehicle_units"')
    op.execute(
        """
        CREATE POLICY "vehicle_units_parent_tenant_isolation"
        ON "vehicle_units"
        FOR ALL
        USING (
            (SELECT app_rls_bypass())
            OR EXISTS (
                SELECT 1
                FROM "stock_in_orders" parent_row
                WHERE parent_row."id" = "vehicle_units"."order_id"
                  AND parent_row.owner_user_id = (SELECT app_rls_tenant_id())
            )
        )
        WITH CHECK (
            (SELECT app_rls_bypass())
            OR EXISTS (
                SELECT 1
                FROM "stock_in_orders" parent_row
                WHERE parent_row."id" = "vehicle_units"."order_id"
                  AND parent_row.owner_user_id = (SELECT app_rls_tenant_id())
            )
        )
        """
    )
