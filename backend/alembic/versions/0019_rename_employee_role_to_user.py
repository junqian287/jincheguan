"""rename employee role to user

Revision ID: 0019
Revises: 0018
Create Date: 2026-04-09 10:45:00.000000
"""

from alembic import op


revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_role")
    op.execute("UPDATE users SET role = '用户' WHERE role = '员工'")
    op.execute("ALTER TABLE users ALTER COLUMN role SET DEFAULT '用户'")
    op.create_check_constraint("ck_users_role", "users", "role IN ('超级管理员', '用户')")


def downgrade() -> None:
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_role")
    op.execute("UPDATE users SET role = '员工' WHERE role = '用户'")
    op.execute("ALTER TABLE users ALTER COLUMN role SET DEFAULT '员工'")
    op.create_check_constraint("ck_users_role", "users", "role IN ('超级管理员', '员工')")
