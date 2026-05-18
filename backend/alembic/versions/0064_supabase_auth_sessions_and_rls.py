"""use Supabase auth sessions and enable tenant RLS

Revision ID: 0064
Revises: 0063
Create Date: 2026-05-19 00:00:00.000000
"""

from __future__ import annotations

from alembic import op


revision = "0064"
down_revision = "0063"
branch_labels = None
depends_on = None


TENANT_TABLES = (
    "accounts",
    "account_transactions",
    "audit_logs",
    "color_groups",
    "company_settings",
    "counterparties",
    "counterparty_role_assignments",
    "financial_records",
    "idempotency_requests",
    "purchase_exchange_orders",
    "purchase_orders",
    "purchase_return_orders",
    "sales_exchange_orders",
    "sales_return_orders",
    "stock_in_orders",
    "stock_out_orders",
    "vehicle_inspection_tasks",
    "vehicles",
    "warehouses",
)

USER_OWNED_TABLES = (
    "navigation_item_orders",
    "vehicle_type_orders",
)

CHILD_TABLES = (
    ("color_group_colors", "color_groups", "group_id", "id"),
    ("vehicle_skus", "vehicles", "vehicle_id", "id"),
    ("stock_in_order_items", "stock_in_orders", "order_id", "id"),
    ("stock_movements", "stock_in_orders", "order_id", "id"),
    ("vehicle_units", "stock_in_orders", "order_id", "id"),
    ("purchase_order_items", "purchase_orders", "order_id", "id"),
    ("purchase_return_order_items", "purchase_return_orders", "order_id", "id"),
    ("purchase_exchange_order_items", "purchase_exchange_orders", "order_id", "id"),
    ("stock_out_order_items", "stock_out_orders", "order_id", "id"),
    ("stock_out_movements", "stock_out_orders", "order_id", "id"),
    ("sales_return_order_items", "sales_return_orders", "order_id", "id"),
    ("sales_exchange_order_items", "sales_exchange_orders", "order_id", "id"),
    ("vehicle_inspection_task_items", "vehicle_inspection_tasks", "task_id", "id"),
)

GLOBAL_AUTHENTICATED_TABLES = ("document_sequences",)


def _create_context_functions() -> None:
    for statement in (
        """
        CREATE OR REPLACE FUNCTION app_rls_user_id()
        RETURNS uuid
        LANGUAGE sql
        STABLE
        AS $$
            SELECT NULLIF(current_setting('app.current_user_id', true), '')::uuid
        $$
        """,
        """
        CREATE OR REPLACE FUNCTION app_rls_tenant_id()
        RETURNS uuid
        LANGUAGE sql
        STABLE
        AS $$
            SELECT NULLIF(current_setting('app.current_tenant_id', true), '')::uuid
        $$
        """,
        """
        CREATE OR REPLACE FUNCTION app_rls_auth_user_id()
        RETURNS uuid
        LANGUAGE sql
        STABLE
        AS $$
            SELECT NULLIF(current_setting('app.auth_user_id', true), '')::uuid
        $$
        """,
        """
        CREATE OR REPLACE FUNCTION app_rls_bypass()
        RETURNS boolean
        LANGUAGE sql
        STABLE
        AS $$
            SELECT current_setting('app.bypass_rls', true) = 'on'
        $$
        """,
    ):
        op.execute(statement)


def _force_rls(table_name: str) -> None:
    op.execute(f'ALTER TABLE "{table_name}" ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{table_name}" FORCE ROW LEVEL SECURITY')


def _drop_policy(table_name: str, policy_name: str) -> None:
    op.execute(f'DROP POLICY IF EXISTS "{policy_name}" ON "{table_name}"')


def _create_all_policy(table_name: str, policy_name: str, expression: str) -> None:
    _force_rls(table_name)
    _drop_policy(table_name, policy_name)
    op.execute(
        f"""
        CREATE POLICY "{policy_name}"
        ON "{table_name}"
        FOR ALL
        USING ({expression})
        WITH CHECK ({expression})
        """
    )


def upgrade() -> None:
    op.alter_column("users", "password_hash", nullable=True)
    _create_context_functions()

    _create_all_policy(
        "users",
        "users_tenant_or_auth_user",
        """
        (SELECT app_rls_bypass())
        OR auth_user_id = (SELECT app_rls_auth_user_id())
        OR tenant_id = (SELECT app_rls_tenant_id())
        OR id = (SELECT app_rls_tenant_id())
        """,
    )

    for table_name in TENANT_TABLES:
        _create_all_policy(
            table_name,
            f"{table_name}_tenant_isolation",
            "(SELECT app_rls_bypass()) OR owner_user_id = (SELECT app_rls_tenant_id())",
        )

    for table_name in USER_OWNED_TABLES:
        _create_all_policy(
            table_name,
            f"{table_name}_user_isolation",
            "(SELECT app_rls_bypass()) OR owner_user_id = (SELECT app_rls_user_id())",
        )

    for table_name, parent_table, child_column, parent_column in CHILD_TABLES:
        _create_all_policy(
            table_name,
            f"{table_name}_parent_tenant_isolation",
            f"""
            (SELECT app_rls_bypass())
            OR EXISTS (
                SELECT 1
                FROM "{parent_table}" parent_row
                WHERE parent_row."{parent_column}" = "{table_name}"."{child_column}"
                  AND parent_row.owner_user_id = (SELECT app_rls_tenant_id())
            )
            """,
        )

    for table_name in GLOBAL_AUTHENTICATED_TABLES:
        _create_all_policy(
            table_name,
            f"{table_name}_authenticated",
            "(SELECT app_rls_bypass()) OR (SELECT app_rls_user_id()) IS NOT NULL",
        )


def downgrade() -> None:
    for table_name in (
        "users",
        *TENANT_TABLES,
        *USER_OWNED_TABLES,
        *(table for table, _, _, _ in CHILD_TABLES),
        *GLOBAL_AUTHENTICATED_TABLES,
    ):
        op.execute(f'ALTER TABLE "{table_name}" NO FORCE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table_name}" DISABLE ROW LEVEL SECURITY')

    op.execute("DROP FUNCTION IF EXISTS app_rls_bypass()")
    op.execute("DROP FUNCTION IF EXISTS app_rls_auth_user_id()")
    op.execute("DROP FUNCTION IF EXISTS app_rls_tenant_id()")
    op.execute("DROP FUNCTION IF EXISTS app_rls_user_id()")

    op.execute("UPDATE users SET password_hash = '' WHERE password_hash IS NULL")
    op.alter_column("users", "password_hash", nullable=False)
