"""add document sequences

Revision ID: 0036
Revises: 0035
Create Date: 2026-04-15
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0036"
down_revision: Union[str, None] = "0035"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "document_sequences",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("namespace", sa.String(length=50), nullable=False),
        sa.Column("prefix", sa.String(length=30), nullable=False),
        sa.Column("last_value", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("namespace", "prefix", name="uq_document_sequences_namespace_prefix"),
    )
    op.create_index(
        op.f("ix_document_sequences_namespace"),
        "document_sequences",
        ["namespace"],
        unique=False,
    )
    op.create_index(
        op.f("ix_document_sequences_prefix"),
        "document_sequences",
        ["prefix"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_document_sequences_prefix"), table_name="document_sequences")
    op.drop_index(op.f("ix_document_sequences_namespace"), table_name="document_sequences")
    op.drop_table("document_sequences")
