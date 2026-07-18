"""remove trial status and add company service period

Revision ID: 0079
Revises: 0078
Create Date: 2026-07-01 20:30:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0079"
down_revision = "0078"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("company_access", sa.Column("service_started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("company_access", sa.Column("service_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        op.f("ix_company_access_service_expires_at"),
        "company_access",
        ["service_expires_at"],
        unique=False,
    )
    op.execute(
        """
        UPDATE company_access
        SET
            service_started_at = COALESCE(activated_at, trial_started_at, created_at, now()),
            service_expires_at = COALESCE(service_expires_at, trial_ends_at),
            activated_at = COALESCE(activated_at, trial_started_at, created_at, now()),
            status = '正式'
        WHERE status = '试用'
        """
    )
    op.execute("ALTER TABLE company_access ALTER COLUMN status SET DEFAULT '正式'")
    op.execute("ALTER TABLE company_access DROP CONSTRAINT IF EXISTS ck_company_access_status")
    op.create_check_constraint(
        "ck_company_access_status",
        "company_access",
        "status IN ('正式', '停用')",
    )


def downgrade() -> None:
    op.execute("ALTER TABLE company_access DROP CONSTRAINT IF EXISTS ck_company_access_status")
    op.create_check_constraint(
        "ck_company_access_status",
        "company_access",
        "status IN ('试用', '正式', '停用')",
    )
    op.execute("ALTER TABLE company_access ALTER COLUMN status SET DEFAULT '试用'")
    op.drop_index(op.f("ix_company_access_service_expires_at"), table_name="company_access")
    op.drop_column("company_access", "service_expires_at")
    op.drop_column("company_access", "service_started_at")
