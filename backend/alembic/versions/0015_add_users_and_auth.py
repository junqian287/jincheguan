"""add users and auth

Revision ID: 0015
Revises: 0014
Create Date: 2026-04-08 18:30:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from passlib.context import CryptContext
import uuid


revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("username", sa.String(length=50), nullable=False),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("real_name", sa.String(length=50), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False, server_default="员工"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="启用"),
        sa.Column("avatar_url", sa.String(length=500), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("role IN ('超级管理员', '员工')", name="ck_users_role"),
        sa.CheckConstraint("status IN ('启用', '停用')", name="ck_users_status"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_tenant_id"), "users", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_users_username"), "users", ["username"], unique=True)
    op.create_index(op.f("ix_users_phone"), "users", ["phone"], unique=True)
    op.create_index(op.f("ix_users_role"), "users", ["role"], unique=False)
    op.create_index(op.f("ix_users_status"), "users", ["status"], unique=False)

    user_table = sa.table(
        "users",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("username", sa.String),
        sa.column("phone", sa.String),
        sa.column("password_hash", sa.String),
        sa.column("real_name", sa.String),
        sa.column("role", sa.String),
        sa.column("status", sa.String),
    )
    op.bulk_insert(
        user_table,
        [
            {
                "id": uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100"),
                "username": "admin",
                "phone": None,
                "password_hash": pwd_context.hash("admin123"),
                "real_name": "陈学文",
                "role": "超级管理员",
                "status": "启用",
            }
        ],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_users_status"), table_name="users")
    op.drop_index(op.f("ix_users_role"), table_name="users")
    op.drop_index(op.f("ix_users_phone"), table_name="users")
    op.drop_index(op.f("ix_users_username"), table_name="users")
    op.drop_index(op.f("ix_users_tenant_id"), table_name="users")
    op.drop_table("users")
