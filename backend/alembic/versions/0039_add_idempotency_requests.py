"""add idempotency requests

Revision ID: 0039
Revises: 0038
Create Date: 2026-04-15
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0039"
down_revision: Union[str, None] = "0038"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "idempotency_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("operation", sa.String(length=120), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "owner_user_id",
            "operation",
            "idempotency_key",
            name="uq_idempotency_requests_owner_operation_key",
        ),
    )
    op.create_index(
        op.f("ix_idempotency_requests_owner_user_id"),
        "idempotency_requests",
        ["owner_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_idempotency_requests_operation"),
        "idempotency_requests",
        ["operation"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_idempotency_requests_operation"), table_name="idempotency_requests")
    op.drop_index(op.f("ix_idempotency_requests_owner_user_id"), table_name="idempotency_requests")
    op.drop_table("idempotency_requests")
