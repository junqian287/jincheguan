from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assistant.contracts.main_agent import (
    AssistantReplayListResponse,
    AssistantReplayRunOut,
    AssistantReplayToolCallOut,
)
from app.modules.audit.domain.audit_log import AuditLog
from app.modules.identity.domain.user import User


class AssistantReplayService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def list_runs(
        self,
        *,
        conversation_id: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> AssistantReplayListResponse:
        normalized_conversation_id = _normalize_optional_text(conversation_id)
        runs = await self._load_recent_logs("assistant_run")
        tool_calls = await self._load_recent_logs("assistant_tool")
        tools_by_conversation = _group_tool_calls_by_conversation(tool_calls)

        items: list[AssistantReplayRunOut] = []
        for run in runs:
            detail = run.detail or {}
            run_conversation_id = _nested_str(detail, "request", "conversation_id")
            if normalized_conversation_id and run_conversation_id != normalized_conversation_id:
                continue
            decision = detail.get("decision") if isinstance(detail.get("decision"), dict) else {}
            request = detail.get("request") if isinstance(detail.get("request"), dict) else {}
            context = detail.get("context") if isinstance(detail.get("context"), dict) else {}
            model_call = detail.get("model_call") if isinstance(detail.get("model_call"), dict) else {}
            graph = detail.get("graph") if isinstance(detail.get("graph"), dict) else {}
            graph_trace = graph.get("trace") if isinstance(graph.get("trace"), list) else []
            tool_result = graph.get("tool_result") if isinstance(graph.get("tool_result"), dict) else None
            items.append(
                AssistantReplayRunOut(
                    id=run.id,
                    conversation_id=run_conversation_id,
                    actor_name=run.actor_name,
                    message=request.get("message"),
                    intent=decision.get("intent"),
                    tool_name=decision.get("tool_name"),
                    model=decision.get("model"),
                    decision_summary=decision.get("summary"),
                    response_summary=run.summary,
                    context=context,
                    model_call=model_call,
                    graph_trace=graph_trace,
                    tool_result=tool_result,
                    tool_calls=tools_by_conversation.get(run_conversation_id or "", []),
                    created_at=run.created_at,
                )
            )

        total = len(items)
        return AssistantReplayListResponse(total=total, items=items[skip : skip + limit])

    async def _load_recent_logs(self, resource_type: str) -> list[AuditLog]:
        result = await self.db.execute(
            select(AuditLog)
            .where(
                AuditLog.owner_user_id == self.owner_user_id,
                AuditLog.resource_type == resource_type,
            )
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(500)
        )
        return list(result.scalars().all())


def _group_tool_calls_by_conversation(rows: list[AuditLog]) -> dict[str, list[AssistantReplayToolCallOut]]:
    grouped: dict[str, list[AssistantReplayToolCallOut]] = defaultdict(list)
    for row in rows:
        detail = row.detail or {}
        conversation_id = _nested_str(detail, "conversation_id")
        if not conversation_id:
            continue
        grouped[conversation_id].append(
            AssistantReplayToolCallOut(
                id=row.id,
                tool_name=detail.get("tool_name"),
                module=detail.get("module"),
                intent=detail.get("intent"),
                risk_level=detail.get("risk_level"),
                write=detail.get("write"),
                confirmation_mode=detail.get("confirmation_mode"),
                requires_confirmation=detail.get("requires_confirmation"),
                input_schema=detail.get("input_schema"),
                output_schema=detail.get("output_schema"),
                service_method=detail.get("service_method"),
                ai_auto_execute=detail.get("ai_auto_execute"),
                tenant_scope_required=detail.get("tenant_scope_required"),
                audit_resource_type=detail.get("audit_resource_type"),
                arguments=detail.get("arguments") if isinstance(detail.get("arguments"), dict) else {},
                raw_arguments=detail.get("raw_arguments") if isinstance(detail.get("raw_arguments"), dict) else {},
                normalized_arguments=(
                    detail.get("normalized_arguments")
                    if isinstance(detail.get("normalized_arguments"), dict)
                    else {}
                ),
                final_arguments=detail.get("final_arguments") if isinstance(detail.get("final_arguments"), dict) else {},
                normalization_applied=detail.get("normalization_applied"),
                status=detail.get("status"),
                result=detail.get("result") if isinstance(detail.get("result"), dict) else {},
                summary=row.summary,
                created_at=row.created_at,
            )
        )
    return grouped


def _nested_str(payload: dict, *path: str) -> str | None:
    current = payload
    for key in path:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current if isinstance(current, str) and current else None


def _normalize_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None
