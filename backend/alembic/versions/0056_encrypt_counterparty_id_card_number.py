"""widen id_card_number and encrypt legacy plaintext

Revision ID: 0056
Revises: 0055
Create Date: 2026-05-09 00:00:00.000000
"""

from __future__ import annotations

import os

import sqlalchemy as sa
from alembic import op

revision = "0056"
down_revision = "0055"
branch_labels = None
depends_on = None

_ID_CARD_CIPHER_PREFIX = "cfe1$"


def upgrade() -> None:
    op.alter_column(
        "counterparties",
        "id_card_number",
        existing_type=sa.String(length=30),
        type_=sa.String(length=500),
        existing_nullable=True,
    )

    keys_csv = (os.environ.get("PII_FERNET_KEYS") or "").strip()
    if not keys_csv:
        return

    from cryptography.fernet import Fernet

    primary = Fernet(keys_csv.split(",")[0].strip().encode("ascii"))
    conn = op.get_bind()
    rows = conn.execute(
        sa.text(
            "SELECT id, id_card_number FROM counterparties "
            "WHERE id_card_number IS NOT NULL AND id_card_number != ''"
        )
    )
    for row in rows:
        rid = row[0]
        raw = row[1]
        if raw.startswith(_ID_CARD_CIPHER_PREFIX):
            continue
        token = primary.encrypt(raw.encode("utf-8")).decode("ascii")
        new_val = f"{_ID_CARD_CIPHER_PREFIX}{token}"
        conn.execute(
            sa.text("UPDATE counterparties SET id_card_number = :v WHERE id = :id"),
            {"v": new_val, "id": rid},
        )


def downgrade() -> None:
    keys_csv = (os.environ.get("PII_FERNET_KEYS") or "").strip()
    if keys_csv:
        from cryptography.fernet import Fernet, InvalidToken

        ferns = [Fernet(p.strip().encode("ascii")) for p in keys_csv.split(",") if p.strip()]
        conn = op.get_bind()
        rows = conn.execute(
            sa.text(
                "SELECT id, id_card_number FROM counterparties "
                "WHERE id_card_number IS NOT NULL AND TRIM(id_card_number) != ''"
            )
        )
        for row in rows:
            rid = row[0]
            raw = row[1]
            if not raw.startswith(_ID_CARD_CIPHER_PREFIX):
                continue
            blob = raw[len(_ID_CARD_CIPHER_PREFIX) :].encode("ascii")
            plain: str | None = None
            for f in ferns:
                try:
                    plain = f.decrypt(blob).decode("utf-8")
                    break
                except InvalidToken:
                    continue
            if plain is None:
                raise RuntimeError(
                    f"Cannot downgrade id_card_number for counterparty {rid}: decrypt failed"
                )
            if len(plain) > 30:
                raise RuntimeError(
                    f"Cannot downgrade id_card_number for counterparty {rid}: plaintext too long"
                )
            conn.execute(
                sa.text("UPDATE counterparties SET id_card_number = :v WHERE id = :id"),
                {"v": plain, "id": rid},
            )

    op.alter_column(
        "counterparties",
        "id_card_number",
        existing_type=sa.String(length=500),
        type_=sa.String(length=30),
        existing_nullable=True,
    )
