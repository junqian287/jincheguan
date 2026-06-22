"""scope assistant task contexts by creating user

Revision ID: 0074
Revises: 0073
Create Date: 2026-06-10 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0074"
down_revision = "0073"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "assistant_task_contexts",
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_assistant_task_contexts_created_by_user_id_users",
        "assistant_task_contexts",
        "users",
        ["created_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        op.f("ix_assistant_task_contexts_created_by_user_id"),
        "assistant_task_contexts",
        ["created_by_user_id"],
        unique=False,
    )
    op.drop_constraint(
        "uq_assistant_task_contexts_owner_conversation",
        "assistant_task_contexts",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_assistant_task_contexts_owner_user_conversation",
        "assistant_task_contexts",
        ["owner_user_id", "created_by_user_id", "conversation_id"],
    )
    op.create_index(
        "ix_assistant_task_contexts_owner_created_by_conversation",
        "assistant_task_contexts",
        ["owner_user_id", "created_by_user_id", "conversation_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_assistant_task_contexts_owner_created_by_conversation",
        table_name="assistant_task_contexts",
    )
    op.drop_constraint(
        "uq_assistant_task_contexts_owner_user_conversation",
        "assistant_task_contexts",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_assistant_task_contexts_owner_conversation",
        "assistant_task_contexts",
        ["owner_user_id", "conversation_id"],
    )
    op.drop_index(
        op.f("ix_assistant_task_contexts_created_by_user_id"),
        table_name="assistant_task_contexts",
    )
    op.drop_constraint(
        "fk_assistant_task_contexts_created_by_user_id_users",
        "assistant_task_contexts",
        type_="foreignkey",
    )
    op.drop_column("assistant_task_contexts", "created_by_user_id")
