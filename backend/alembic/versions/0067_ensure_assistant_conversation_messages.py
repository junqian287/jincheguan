"""ensure assistant conversation messages table

Revision ID: 0067
Revises: 0066
Create Date: 2026-05-23 00:00:00.000000
"""

from __future__ import annotations

from alembic import op


revision = "0067"
down_revision = "0066"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Some development databases applied an early 0066 before conversation
    # history was added. Keep this idempotent so fresh databases and those
    # early databases both converge to the same schema.
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS assistant_conversation_messages (
            id UUID PRIMARY KEY,
            owner_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            conversation_id VARCHAR(80) NOT NULL,
            role VARCHAR(20) NOT NULL,
            content VARCHAR(4000) NOT NULL,
            intent VARCHAR(60),
            tool_name VARCHAR(80),
            message_metadata JSON DEFAULT '{}' NOT NULL,
            created_by_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT ck_assistant_conversation_messages_role CHECK (role IN ('user', 'assistant'))
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_assistant_conversation_messages_owner_user_id
        ON assistant_conversation_messages (owner_user_id)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_assistant_conversation_messages_conversation_id
        ON assistant_conversation_messages (conversation_id)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_assistant_conversation_messages_owner_conversation_created
        ON assistant_conversation_messages (owner_user_id, conversation_id, created_at)
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_assistant_conversation_messages_owner_created
        ON assistant_conversation_messages (owner_user_id, created_at)
        """
    )
    op.execute('ALTER TABLE "assistant_conversation_messages" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "assistant_conversation_messages" FORCE ROW LEVEL SECURITY')
    op.execute(
        'DROP POLICY IF EXISTS "assistant_conversation_messages_tenant_isolation" '
        'ON "assistant_conversation_messages"'
    )
    op.execute(
        """
        CREATE POLICY "assistant_conversation_messages_tenant_isolation"
        ON "assistant_conversation_messages"
        FOR ALL
        USING ((SELECT app_rls_bypass()) OR owner_user_id = (SELECT app_rls_tenant_id()))
        WITH CHECK ((SELECT app_rls_bypass()) OR owner_user_id = (SELECT app_rls_tenant_id()))
        """
    )


def downgrade() -> None:
    # 0066 owns this table in fresh databases. Leave downgrade as a no-op so
    # reverting from 0067 to 0066 does not remove a table that 0066 expects.
    pass
