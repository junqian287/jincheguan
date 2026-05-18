"""add company access state

Revision ID: 0065
Revises: 0064
Create Date: 2026-05-19 10:30:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0065"
down_revision = "0064"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "company_access",
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="试用", nullable=False),
        sa.Column("trial_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("trial_ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('试用', '正式', '停用')", name="ck_company_access_status"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("owner_user_id"),
    )
    op.create_index(op.f("ix_company_access_status"), "company_access", ["status"], unique=False)
    op.execute(
        """
        INSERT INTO company_access (
            owner_user_id,
            status,
            trial_started_at,
            trial_ends_at,
            activated_at,
            suspended_at,
            created_at,
            updated_at
        )
        SELECT
            id,
            CASE
                WHEN status = '停用' THEN '停用'
                WHEN trial_ends_at IS NOT NULL THEN '试用'
                ELSE '正式'
            END,
            trial_started_at,
            trial_ends_at,
            CASE
                WHEN status <> '停用' AND trial_ends_at IS NULL THEN now()
                ELSE NULL
            END,
            CASE
                WHEN status = '停用' THEN now()
                ELSE NULL
            END,
            now(),
            now()
        FROM users
        WHERE tenant_id IS NULL OR tenant_id = id
        ON CONFLICT (owner_user_id) DO NOTHING
        """
    )
    op.execute('ALTER TABLE "company_access" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "company_access" FORCE ROW LEVEL SECURITY')
    op.execute(
        """
        CREATE POLICY "company_access_tenant_isolation"
        ON "company_access"
        FOR ALL
        USING ((SELECT app_rls_bypass()) OR owner_user_id = (SELECT app_rls_tenant_id()))
        WITH CHECK ((SELECT app_rls_bypass()) OR owner_user_id = (SELECT app_rls_tenant_id()))
        """
    )


def downgrade() -> None:
    op.execute('DROP POLICY IF EXISTS "company_access_tenant_isolation" ON "company_access"')
    op.execute('ALTER TABLE "company_access" NO FORCE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "company_access" DISABLE ROW LEVEL SECURITY')
    op.drop_index(op.f("ix_company_access_status"), table_name="company_access")
    op.drop_table("company_access")
