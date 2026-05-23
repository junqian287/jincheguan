"""add assistant memory and task contexts

Revision ID: 0066
Revises: 0065
Create Date: 2026-05-22 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0066"
down_revision = "0065"
branch_labels = None
depends_on = None


def _enable_tenant_rls(table_name: str) -> None:
    op.execute(f'ALTER TABLE "{table_name}" ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{table_name}" FORCE ROW LEVEL SECURITY')
    op.execute(
        f"""
        CREATE POLICY "{table_name}_tenant_isolation"
        ON "{table_name}"
        FOR ALL
        USING ((SELECT app_rls_bypass()) OR owner_user_id = (SELECT app_rls_tenant_id()))
        WITH CHECK ((SELECT app_rls_bypass()) OR owner_user_id = (SELECT app_rls_tenant_id()))
        """
    )


def upgrade() -> None:
    op.create_table(
        "assistant_memories",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("memory_type", sa.String(length=50), nullable=False),
        sa.Column("memory_key", sa.String(length=160), nullable=False),
        sa.Column("value", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("source", sa.String(length=40), server_default="system", nullable=False),
        sa.Column("confidence", sa.String(length=20), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_user_id", "memory_type", "memory_key", name="uq_assistant_memories_owner_type_key"),
    )
    op.create_index(op.f("ix_assistant_memories_owner_user_id"), "assistant_memories", ["owner_user_id"], unique=False)
    op.create_index("ix_assistant_memories_owner_type", "assistant_memories", ["owner_user_id", "memory_type"], unique=False)

    op.create_table(
        "assistant_task_contexts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", sa.String(length=80), nullable=False),
        sa.Column("task_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("payload", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_user_id", "conversation_id", name="uq_assistant_task_contexts_owner_conversation"),
    )
    op.create_index(op.f("ix_assistant_task_contexts_owner_user_id"), "assistant_task_contexts", ["owner_user_id"], unique=False)
    op.create_index(op.f("ix_assistant_task_contexts_status"), "assistant_task_contexts", ["status"], unique=False)
    op.create_index(op.f("ix_assistant_task_contexts_expires_at"), "assistant_task_contexts", ["expires_at"], unique=False)
    op.create_index("ix_assistant_task_contexts_owner_status", "assistant_task_contexts", ["owner_user_id", "status"], unique=False)

    op.create_table(
        "assistant_conversation_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", sa.String(length=80), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.String(length=4000), nullable=False),
        sa.Column("intent", sa.String(length=60), nullable=True),
        sa.Column("tool_name", sa.String(length=80), nullable=True),
        sa.Column("message_metadata", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_assistant_conversation_messages_role"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_assistant_conversation_messages_owner_user_id"),
        "assistant_conversation_messages",
        ["owner_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_assistant_conversation_messages_conversation_id"),
        "assistant_conversation_messages",
        ["conversation_id"],
        unique=False,
    )
    op.create_index(
        "ix_assistant_conversation_messages_owner_conversation_created",
        "assistant_conversation_messages",
        ["owner_user_id", "conversation_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_assistant_conversation_messages_owner_created",
        "assistant_conversation_messages",
        ["owner_user_id", "created_at"],
        unique=False,
    )

    _enable_tenant_rls("assistant_memories")
    _enable_tenant_rls("assistant_task_contexts")
    _enable_tenant_rls("assistant_conversation_messages")


def downgrade() -> None:
    for table_name in ("assistant_conversation_messages", "assistant_task_contexts", "assistant_memories"):
        op.execute(f'DROP POLICY IF EXISTS "{table_name}_tenant_isolation" ON "{table_name}"')
        op.execute(f'ALTER TABLE "{table_name}" NO FORCE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table_name}" DISABLE ROW LEVEL SECURITY')

    op.drop_index("ix_assistant_conversation_messages_owner_created", table_name="assistant_conversation_messages")
    op.drop_index(
        "ix_assistant_conversation_messages_owner_conversation_created",
        table_name="assistant_conversation_messages",
    )
    op.drop_index(
        op.f("ix_assistant_conversation_messages_conversation_id"),
        table_name="assistant_conversation_messages",
    )
    op.drop_index(
        op.f("ix_assistant_conversation_messages_owner_user_id"),
        table_name="assistant_conversation_messages",
    )
    op.drop_table("assistant_conversation_messages")

    op.drop_index("ix_assistant_task_contexts_owner_status", table_name="assistant_task_contexts")
    op.drop_index(op.f("ix_assistant_task_contexts_expires_at"), table_name="assistant_task_contexts")
    op.drop_index(op.f("ix_assistant_task_contexts_status"), table_name="assistant_task_contexts")
    op.drop_index(op.f("ix_assistant_task_contexts_owner_user_id"), table_name="assistant_task_contexts")
    op.drop_table("assistant_task_contexts")

    op.drop_index("ix_assistant_memories_owner_type", table_name="assistant_memories")
    op.drop_index(op.f("ix_assistant_memories_owner_user_id"), table_name="assistant_memories")
    op.drop_table("assistant_memories")
