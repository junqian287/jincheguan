"""backfill document sequences

Revision ID: 0041
Revises: 0040
Create Date: 2026-04-15
"""

from __future__ import annotations

import re
import uuid
from collections import defaultdict
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0041"
down_revision: Union[str, None] = "0040"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DOCUMENT_SOURCES = [
    ("account", "accounts", "account_no", re.compile(r"^(ACC\d{8})(\d{3,})$")),
    ("account_transaction", "account_transactions", "transaction_no", re.compile(r"^(ACJY\d{8})(\d{3,})$")),
    ("financial_record", "financial_records", "record_no", re.compile(r"^(JY\d{8})(\d{3,})$")),
    ("purchase_order", "purchase_orders", "order_no", re.compile(r"^(CGXD\d{8})(\d{3,})$")),
    ("stock_in_order", "stock_in_orders", "order_no", re.compile(r"^(RK\d{8})(\d{3,})$")),
    ("stock_out_order", "stock_out_orders", "order_no", re.compile(r"^(CK\d{8})(\d{3,})$")),
    ("purchase_return_order", "purchase_return_orders", "order_no", re.compile(r"^(CGTH\d{8})(\d{3,})$")),
    ("purchase_exchange_order", "purchase_exchange_orders", "order_no", re.compile(r"^(CGHH\d{8})(\d{3,})$")),
    ("sales_return_order", "sales_return_orders", "order_no", re.compile(r"^(XSTH\d{8})(\d{3,})$")),
    ("sales_exchange_order", "sales_exchange_orders", "order_no", re.compile(r"^(XSHH\d{8})(\d{3,})$")),
]


def _parse_sequence_value(namespace: str, pattern: re.Pattern[str], value: object) -> tuple[str, int] | None:
    match = pattern.fullmatch(str(value))
    if match is None:
        return None
    prefix, suffix = match.groups()
    return prefix, int(suffix)


def upgrade() -> None:
    connection = op.get_bind()
    insert_sql = sa.text(
        """
        INSERT INTO document_sequences (id, namespace, prefix, last_value)
        VALUES (:id, :namespace, :prefix, :last_value)
        ON CONFLICT (namespace, prefix) DO UPDATE
        SET last_value = GREATEST(document_sequences.last_value, EXCLUDED.last_value),
            updated_at = CURRENT_TIMESTAMP
        """
    )

    for namespace, table_name, column_name, pattern in DOCUMENT_SOURCES:
        rows = connection.execute(
            sa.text(
                f"SELECT {column_name} FROM {table_name} "
                f"WHERE {column_name} IS NOT NULL AND {column_name} <> ''"
            )
        ).scalars()

        grouped_max_values: dict[str, int] = defaultdict(int)
        for value in rows:
            parsed = _parse_sequence_value(namespace, pattern, value)
            if parsed is None:
                continue
            prefix, suffix = parsed
            grouped_max_values[prefix] = max(grouped_max_values[prefix], suffix)

        for prefix, last_value in grouped_max_values.items():
            connection.execute(
                insert_sql,
                {
                    "id": str(uuid.uuid4()),
                    "namespace": namespace,
                    "prefix": prefix,
                    "last_value": last_value,
                },
            )


def downgrade() -> None:
    connection = op.get_bind()
    for namespace, _, _, _ in DOCUMENT_SOURCES:
        connection.execute(
            sa.text("DELETE FROM document_sequences WHERE namespace = :namespace"),
            {"namespace": namespace},
        )
