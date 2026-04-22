"""add company settings and extended roles

Revision ID: 0045
Revises: 0044
Create Date: 2026-04-16 14:20:00.000000
"""

from __future__ import annotations

from typing import Sequence

from alembic import op
import sqlalchemy as sa


revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "company_settings",
        sa.Column("owner_user_id", sa.UUID(), nullable=False),
        sa.Column("default_stock_warning", sa.Integer(), nullable=False, server_default="10"),
        sa.Column(
            "finance_income_categories",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'::json"),
        ),
        sa.Column(
            "finance_expense_categories",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'::json"),
        ),
        sa.Column(
            "finance_payment_methods",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'::json"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("owner_user_id"),
    )

    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_role")
    op.execute("UPDATE users SET role = '店长' WHERE role = '用户'")
    op.create_check_constraint(
        "ck_users_role",
        "users",
        "role IN ('超级管理员', '店长', '销售', '财务', '仓管')",
    )
    op.alter_column("users", "role", server_default="店长")


def downgrade() -> None:
    op.alter_column("users", "role", server_default="用户")
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_role")
    op.create_check_constraint(
        "ck_users_role",
        "users",
        "role IN ('超级管理员', '用户')",
    )
    op.execute("UPDATE users SET role = '用户' WHERE role IN ('店长', '销售', '财务', '仓管')")
    op.drop_table("company_settings")
