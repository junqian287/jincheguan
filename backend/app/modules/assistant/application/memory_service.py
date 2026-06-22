from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import set_committed_value

from app.modules.assistant.application.security import (
    protect_task_context_payload,
    redact_sensitive_data,
    redact_sensitive_text,
    reveal_task_context_payload,
)
from app.modules.assistant.contracts.stock_in_agent import AssistantStockInPrepareOut
from app.modules.assistant.domain.memory import AssistantConversationMessage, AssistantMemory, AssistantTaskContext
from app.modules.identity.domain.user import User


TASK_CONTEXT_TTL_HOURS = 24
CONVERSATION_HISTORY_LIMIT = 8
CONVERSATION_MESSAGE_MAX_CHARS = 4000


@dataclass(frozen=True)
class AssistantConversationTurn:
    role: str
    content: str
    intent: str | None
    tool_name: str | None
    created_at: datetime


class AssistantMemoryService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def get_memory(self, memory_type: str, memory_key: str) -> dict[str, Any] | None:
        result = await self.db.execute(
            select(AssistantMemory).where(
                AssistantMemory.owner_user_id == self.owner_user_id,
                AssistantMemory.memory_type == memory_type,
                AssistantMemory.memory_key == memory_key,
            )
        )
        row = result.scalar_one_or_none()
        return dict(row.value) if row is not None else None

    async def get_memories(self, memory_type: str, memory_keys: list[str]) -> dict[str, dict[str, Any]]:
        if not memory_keys:
            return {}
        result = await self.db.execute(
            select(AssistantMemory).where(
                AssistantMemory.owner_user_id == self.owner_user_id,
                AssistantMemory.memory_type == memory_type,
                AssistantMemory.memory_key.in_(memory_keys),
            )
        )
        return {row.memory_key: dict(row.value) for row in result.scalars().all()}

    async def list_memories(self, memory_type: str, *, limit: int = 100) -> dict[str, dict[str, Any]]:
        safe_limit = max(1, min(limit, 500))
        result = await self.db.execute(
            select(AssistantMemory)
            .where(
                AssistantMemory.owner_user_id == self.owner_user_id,
                AssistantMemory.memory_type == memory_type,
            )
            .order_by(AssistantMemory.updated_at.desc(), AssistantMemory.created_at.desc())
            .limit(safe_limit)
        )
        return {row.memory_key: dict(row.value) for row in result.scalars().all()}

    async def upsert_memory(
        self,
        *,
        memory_type: str,
        memory_key: str,
        value: dict[str, Any],
        source: str = "system",
        confidence: str | None = None,
    ) -> None:
        result = await self.db.execute(
            select(AssistantMemory).where(
                AssistantMemory.owner_user_id == self.owner_user_id,
                AssistantMemory.memory_type == memory_type,
                AssistantMemory.memory_key == memory_key,
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            row = AssistantMemory(
                owner_user_id=self.owner_user_id,
                memory_type=memory_type,
                memory_key=memory_key,
                value=value,
                source=source,
                confidence=confidence,
                created_by_user_id=self.current_user.id,
            )
            self.db.add(row)
            return
        row.value = value
        row.source = source
        row.confidence = confidence
        row.updated_at = datetime.now(timezone.utc)

    async def delete_memory(self, *, memory_type: str, memory_key: str) -> bool:
        result = await self.db.execute(
            select(AssistantMemory).where(
                AssistantMemory.owner_user_id == self.owner_user_id,
                AssistantMemory.memory_type == memory_type,
                AssistantMemory.memory_key == memory_key,
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            return False
        await self.db.delete(row)
        await self.db.flush()
        return True

    async def load_task_context(self, conversation_id: str | None) -> AssistantTaskContext | None:
        normalized_conversation_id = _normalize_conversation_id(conversation_id)
        if normalized_conversation_id is None:
            return None
        result = await self.db.execute(
            select(AssistantTaskContext).where(
                AssistantTaskContext.owner_user_id == self.owner_user_id,
                AssistantTaskContext.created_by_user_id == self.current_user.id,
                AssistantTaskContext.conversation_id == normalized_conversation_id,
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            return None
        if row.expires_at is not None and _as_utc(row.expires_at) < datetime.now(timezone.utc):
            await self.db.delete(row)
            await self.db.flush()
            return None
        set_committed_value(row, "payload", reveal_task_context_payload(row.payload))
        return row

    async def save_stock_in_context(
        self,
        *,
        conversation_id: str | None,
        status: str,
        prepared: AssistantStockInPrepareOut,
        extra_payload: dict[str, Any] | None = None,
    ) -> None:
        normalized_conversation_id = _normalize_conversation_id(conversation_id)
        if normalized_conversation_id is None:
            return
        row = await self.load_task_context(normalized_conversation_id)
        current_payload = row.payload if row is not None and isinstance(row.payload, dict) else {}
        try:
            next_version = int(current_payload.get("draft_version") or 0) + 1
        except Exception:
            next_version = 1
        payload = {
            "action_type": "stock_in_auto",
            "company_id": str(self.current_user.company_id),
            "owner_user_id": str(self.owner_user_id),
            "created_by_user_id": str(self.current_user.id),
            "draft_version": next_version,
            "prepared": prepared.model_dump(mode="json"),
        }
        if extra_payload:
            payload.update({key: value for key, value in extra_payload.items() if key != "draft_version"})
        expires_at = datetime.now(timezone.utc) + timedelta(hours=TASK_CONTEXT_TTL_HOURS)
        if row is None:
            row = AssistantTaskContext(
                owner_user_id=self.owner_user_id,
                created_by_user_id=self.current_user.id,
                conversation_id=normalized_conversation_id,
                task_type="stock_in",
                status=status,
                payload=protect_task_context_payload(payload),
                expires_at=expires_at,
            )
            self.db.add(row)
            return
        row.task_type = "stock_in"
        row.status = status
        row.payload = protect_task_context_payload(payload)
        row.expires_at = expires_at
        row.updated_at = datetime.now(timezone.utc)

    async def save_task_context(
        self,
        *,
        conversation_id: str | None,
        task_type: str,
        status: str,
        payload: dict[str, Any],
        ttl_hours: int = TASK_CONTEXT_TTL_HOURS,
    ) -> None:
        normalized_conversation_id = _normalize_conversation_id(conversation_id)
        if normalized_conversation_id is None:
            return
        expires_at = datetime.now(timezone.utc) + timedelta(hours=max(1, ttl_hours))
        row = await self.load_task_context(normalized_conversation_id)
        if row is None:
            row = AssistantTaskContext(
                owner_user_id=self.owner_user_id,
                created_by_user_id=self.current_user.id,
                conversation_id=normalized_conversation_id,
                task_type=task_type,
                status=status,
                payload=protect_task_context_payload(payload),
                expires_at=expires_at,
            )
            self.db.add(row)
            return
        row.task_type = task_type
        row.status = status
        row.payload = protect_task_context_payload(payload)
        row.expires_at = expires_at
        row.updated_at = datetime.now(timezone.utc)

    async def clear_task_context(self, conversation_id: str | None) -> None:
        row = await self.load_task_context(conversation_id)
        if row is None:
            return
        await self.db.delete(row)
        await self.db.flush()

    async def finish_stock_in_context(
        self,
        *,
        conversation_id: str | None,
        status: str,
        summary: dict[str, Any],
    ) -> None:
        normalized_conversation_id = _normalize_conversation_id(conversation_id)
        if normalized_conversation_id is None:
            return
        row = await self.load_task_context(normalized_conversation_id)
        if row is None:
            return
        row.status = status
        row.payload = redact_sensitive_data({"summary": summary})
        row.expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
        row.updated_at = datetime.now(timezone.utc)

    async def list_recent_conversation_messages(
        self,
        conversation_id: str | None,
        *,
        limit: int = CONVERSATION_HISTORY_LIMIT,
    ) -> list[AssistantConversationTurn]:
        normalized_conversation_id = _normalize_conversation_id(conversation_id)
        if normalized_conversation_id is None:
            return []
        safe_limit = max(1, min(limit, 20))
        result = await self.db.execute(
            select(AssistantConversationMessage)
            .where(
                AssistantConversationMessage.owner_user_id == self.owner_user_id,
                AssistantConversationMessage.created_by_user_id == self.current_user.id,
                AssistantConversationMessage.conversation_id == normalized_conversation_id,
            )
            .order_by(AssistantConversationMessage.created_at.desc(), AssistantConversationMessage.id.desc())
            .limit(safe_limit)
        )
        rows = list(result.scalars().all())
        rows.reverse()
        return [
            AssistantConversationTurn(
                role=row.role,
                content=row.content,
                intent=row.intent,
                tool_name=row.tool_name,
                created_at=row.created_at,
            )
            for row in rows
        ]

    async def append_conversation_message(
        self,
        *,
        conversation_id: str | None,
        role: str,
        content: str,
        intent: str | None = None,
        tool_name: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        normalized_conversation_id = _normalize_conversation_id(conversation_id)
        if normalized_conversation_id is None:
            return
        normalized_role = role if role in {"user", "assistant"} else "assistant"
        normalized_content = redact_sensitive_text(_normalize_message_content(content))
        if not normalized_content:
            return
        self.db.add(
            AssistantConversationMessage(
                owner_user_id=self.owner_user_id,
                conversation_id=normalized_conversation_id,
                role=normalized_role,
                content=normalized_content,
                intent=(intent or None),
                tool_name=(tool_name or None),
                message_metadata=redact_sensitive_data(metadata or {}),
                created_by_user_id=self.current_user.id,
            )
        )
        await self.db.flush()


def _normalize_conversation_id(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    if not normalized:
        return None
    return normalized[:80]


def _normalize_message_content(value: str) -> str:
    normalized = value.strip()
    if not normalized:
        return ""
    return normalized[:CONVERSATION_MESSAGE_MAX_CHARS]


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
