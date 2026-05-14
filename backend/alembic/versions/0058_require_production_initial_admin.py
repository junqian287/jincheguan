"""require production initial admin

Revision ID: 0058
Revises: 0057
Create Date: 2026-05-14 00:30:00.000000
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
import re

from alembic import op
import sqlalchemy as sa


revision = "0058"
down_revision = "0057"
branch_labels = None
depends_on = None

_PASSWORD_HASH_SCHEME = "pbkdf2-sha256"
_PASSWORD_HASH_ROUNDS = 390_000
_PASSWORD_SALT_BYTES = 16
_DEFAULT_ADMIN_ID = "4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100"
_LOCAL_ADMIN_USERNAME = "admin"
_LOCAL_ADMIN_PASSWORD = "admin123"


def upgrade() -> None:
    if not _is_production():
        return

    connection = op.get_bind()
    admin = connection.execute(
        sa.text(
            """
            SELECT id, username, password_hash
            FROM users
            WHERE id = CAST(:default_admin_id AS uuid) OR username = :local_admin_username
            ORDER BY CASE WHEN id = CAST(:default_admin_id AS uuid) THEN 0 ELSE 1 END
            LIMIT 1
            """
        ),
        {
            "default_admin_id": _DEFAULT_ADMIN_ID,
            "local_admin_username": _LOCAL_ADMIN_USERNAME,
        },
    ).mappings().first()
    if admin is None:
        return

    if not _verify_password(_LOCAL_ADMIN_PASSWORD, str(admin["password_hash"])):
        return

    username = _production_initial_admin_username()
    password = _production_initial_admin_password(username)
    existing = connection.execute(
        sa.text("SELECT id FROM users WHERE username = :username AND id <> :id LIMIT 1"),
        {"username": username, "id": admin["id"]},
    ).first()
    if existing is not None:
        raise RuntimeError(
            "INITIAL_ADMIN_USERNAME already exists; choose another production admin username"
        )

    connection.execute(
        sa.text(
            """
            UPDATE users
            SET username = :username,
                password_hash = :password_hash,
                auth_version = auth_version + 1,
                updated_at = now()
            WHERE id = :id
            """
        ),
        {
            "id": admin["id"],
            "username": username,
            "password_hash": _get_password_hash(password),
        },
    )


def downgrade() -> None:
    return


def _is_production() -> bool:
    return os.environ.get("ENVIRONMENT", "development").strip().lower() == "production"


def _is_placeholder(value: str) -> bool:
    return "{{" in value or "}}" in value


def _production_initial_admin_username() -> str:
    username = os.environ.get("INITIAL_ADMIN_USERNAME", "").strip()
    if not username:
        raise RuntimeError(
            "Production database still has the local default admin password; "
            "set INITIAL_ADMIN_USERNAME and INITIAL_ADMIN_PASSWORD before running migrations"
        )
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


def _production_initial_admin_password(username: str) -> str:
    password = os.environ.get("INITIAL_ADMIN_PASSWORD", "")
    if not password:
        raise RuntimeError(
            "Production database still has the local default admin password; "
            "set INITIAL_ADMIN_PASSWORD before running migrations"
        )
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


def _verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        parts = hashed_password.split("$")
        if len(parts) != 5 or parts[0] != "":
            return False
        _, scheme, rounds_text, salt_text, digest_text = parts
        if scheme != _PASSWORD_HASH_SCHEME:
            return False
        rounds = int(rounds_text)
        if rounds <= 0:
            return False
    except (ValueError, binascii.Error):
        return False

    for decoder in (_decode_b64, _decode_passlib_ab64):
        try:
            salt = decoder(salt_text)
            expected_digest = decoder(digest_text)
            if not salt or not expected_digest:
                continue
            actual_digest = hashlib.pbkdf2_hmac(
                "sha256",
                plain_password.encode("utf-8"),
                salt,
                rounds,
                dklen=len(expected_digest),
            )
            if hmac.compare_digest(actual_digest, expected_digest):
                return True
        except binascii.Error:
            continue
    return False


def _encode_b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii").rstrip("=")


def _decode_b64(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.b64decode(value + padding, validate=True)


def _decode_passlib_ab64(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.b64decode(value.replace(".", "+") + padding, validate=True)
