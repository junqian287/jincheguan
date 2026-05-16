"""add users and auth

Revision ID: 0015
Revises: 0014
Create Date: 2026-04-08 18:30:00.000000
"""

import base64
import hashlib
import os
import re
import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

_PASSWORD_HASH_SCHEME = "pbkdf2-sha256"
_PASSWORD_HASH_ROUNDS = 390_000
_PASSWORD_SALT_BYTES = 16
_LOCAL_ADMIN_USERNAME = "admin"
_LOCAL_ADMIN_PASSWORD = "admin123"
_LOCAL_ADMIN_REAL_NAME = "陈学文"


def _encode_b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii").rstrip("=")


def _get_password_hash(password: str) -> str:
    salt = os.urandom(_PASSWORD_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _PASSWORD_HASH_ROUNDS,
        dklen=32,
    )
    return (
        f"${_PASSWORD_HASH_SCHEME}${_PASSWORD_HASH_ROUNDS}"
        f"${_encode_b64(salt)}${_encode_b64(digest)}"
    )


def _is_production() -> bool:
    return os.environ.get("ENVIRONMENT", "development").strip().lower() == "production"


def _is_placeholder(value: str) -> bool:
    return "{{" in value or "}}" in value


def _initial_admin_username() -> str:
    username = os.environ.get("INITIAL_ADMIN_USERNAME", "").strip()
    if not _is_production():
        return username or _LOCAL_ADMIN_USERNAME
    if not username:
        raise RuntimeError("INITIAL_ADMIN_USERNAME is required in production")
    if _is_placeholder(username):
        raise RuntimeError("INITIAL_ADMIN_USERNAME still contains a template placeholder")
    if username.lower() == _LOCAL_ADMIN_USERNAME:
        raise RuntimeError("INITIAL_ADMIN_USERNAME must not be the local default 'admin'")
    if not (3 <= len(username) <= 50):
        raise RuntimeError("INITIAL_ADMIN_USERNAME must be 3-50 characters")
    if not re.fullmatch(r"[A-Za-z0-9_.@-]+", username):
        raise RuntimeError(
            "INITIAL_ADMIN_USERNAME may only contain letters, numbers, dot, underscore, @, or hyphen"
        )
    return username


def _initial_admin_password(username: str) -> str:
    password = os.environ.get("INITIAL_ADMIN_PASSWORD", "")
    if not _is_production():
        return password or _LOCAL_ADMIN_PASSWORD
    if not password:
        raise RuntimeError("INITIAL_ADMIN_PASSWORD is required in production")
    if _is_placeholder(password):
        raise RuntimeError("INITIAL_ADMIN_PASSWORD still contains a template placeholder")
    if password == _LOCAL_ADMIN_PASSWORD:
        raise RuntimeError("INITIAL_ADMIN_PASSWORD must not be the local default password")
    if not (12 <= len(password) <= 64):
        raise RuntimeError("INITIAL_ADMIN_PASSWORD must be 12-64 characters")
    if password.lower() == username.lower():
        raise RuntimeError("INITIAL_ADMIN_PASSWORD must not equal INITIAL_ADMIN_USERNAME")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise RuntimeError("INITIAL_ADMIN_PASSWORD must contain letters and numbers")
    return password


def _initial_admin_real_name() -> str:
    real_name = os.environ.get("INITIAL_ADMIN_REAL_NAME", "").strip()
    if real_name:
        return real_name
    if _is_production():
        return "生产管理员"
    return _LOCAL_ADMIN_REAL_NAME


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
    username = _initial_admin_username()
    op.bulk_insert(
        user_table,
        [
            {
                "id": uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100"),
                "username": username,
                "phone": None,
                "password_hash": _get_password_hash(_initial_admin_password(username)),
                "real_name": _initial_admin_real_name(),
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
