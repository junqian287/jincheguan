"""add user permission codes

Revision ID: 0057
Revises: 0056
Create Date: 2026-05-14 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0057"
down_revision = "0056"
branch_labels = None
depends_on = None


_SUPER_ADMIN_PERMISSIONS = (
    '["users.manage","warehouses.manage","business_settings.manage","audit.view",'
    '"inventory.manage","counterparties.manage","purchase.manage","sales.manage",'
    '"finance.manage","accounts.manage","inspection.manage"]'
)
_MANAGER_PERMISSIONS = (
    '["warehouses.manage","audit.view","inventory.manage","counterparties.manage",'
    '"purchase.manage","sales.manage","finance.manage","accounts.manage","inspection.manage"]'
)
_SALES_PERMISSIONS = '["counterparties.manage","sales.manage","inspection.manage"]'
_FINANCE_PERMISSIONS = '["finance.manage","accounts.manage"]'
_WAREHOUSE_PERMISSIONS = '["inventory.manage","purchase.manage"]'


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "permission_codes",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'::json"),
        ),
    )
    op.execute(
        sa.text(
            """
            UPDATE users
            SET permission_codes = CASE role
                WHEN '超级管理员' THEN CAST(:super_admin AS json)
                WHEN '店长' THEN CAST(:manager AS json)
                WHEN '销售' THEN CAST(:sales AS json)
                WHEN '财务' THEN CAST(:finance AS json)
                WHEN '仓管' THEN CAST(:warehouse AS json)
                ELSE CAST(:manager AS json)
            END
            """
        ).bindparams(
            super_admin=_SUPER_ADMIN_PERMISSIONS,
            manager=_MANAGER_PERMISSIONS,
            sales=_SALES_PERMISSIONS,
            finance=_FINANCE_PERMISSIONS,
            warehouse=_WAREHOUSE_PERMISSIONS,
        )
    )


def downgrade() -> None:
    op.drop_column("users", "permission_codes")
