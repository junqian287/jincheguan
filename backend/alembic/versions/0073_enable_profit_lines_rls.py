"""enable profit lines rls

Revision ID: 0073
Revises: 0072
Create Date: 2026-06-10 00:00:00.000000
"""

from __future__ import annotations

from alembic import op


revision = "0073"
down_revision = "0072"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute('DROP POLICY IF EXISTS "profit_lines_tenant_isolation" ON "profit_lines"')
    op.execute('ALTER TABLE "profit_lines" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "profit_lines" FORCE ROW LEVEL SECURITY')
    op.execute(
        """
        CREATE POLICY "profit_lines_tenant_isolation"
        ON "profit_lines"
        FOR ALL
        USING ((SELECT app_rls_bypass()) OR owner_user_id = (SELECT app_rls_tenant_id()))
        WITH CHECK ((SELECT app_rls_bypass()) OR owner_user_id = (SELECT app_rls_tenant_id()))
        """
    )


def downgrade() -> None:
    op.execute('DROP POLICY IF EXISTS "profit_lines_tenant_isolation" ON "profit_lines"')
    op.execute('ALTER TABLE "profit_lines" NO FORCE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "profit_lines" DISABLE ROW LEVEL SECURITY')
