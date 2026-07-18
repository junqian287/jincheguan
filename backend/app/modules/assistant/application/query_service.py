from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assistant.application.business_overview_agent_service import BusinessOverviewAgentService
from app.modules.assistant.application.business_query_agent_service import BusinessQueryAgentService
from app.modules.assistant.application.finance_query_agent_service import FinanceQueryAgentService
from app.modules.assistant.application.inventory_query_agent_service import InventoryQueryAgentService
from app.modules.assistant.application.query_understanding_service import (
    AssistantQueryUnderstandingService,
    AssistantUnderstanding,
)
from app.modules.assistant.contracts.main_agent import (
    AssistantAgentTraceStep,
    AssistantMainMessageOut,
    AssistantPageContext,
)
from app.modules.audit.application.audit_log_service import log_audit_event
from app.modules.identity.domain.user import User


class AssistantQueryService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.query_understanding = AssistantQueryUnderstandingService(db, current_user)
        self.inventory_query = InventoryQueryAgentService(db, current_user)
        self.business_query = BusinessQueryAgentService(db, current_user)
        self.business_overview = BusinessOverviewAgentService(db, current_user)
        self.finance_query = FinanceQueryAgentService(db, current_user)

    async def dispatch_message(
        self,
        *,
        message: str | None,
        conversation_id: str | None = None,
        page_context: AssistantPageContext | None = None,
    ) -> AssistantMainMessageOut:
        normalized_message = _normalize_text(message)
        normalized_conversation_id = _normalize_conversation_id(conversation_id)

        if not normalized_message:
            decision = AssistantUnderstanding(
                intent="capability_help",
                tool_name=None,
                summary="empty_message_help",
            )
            answer = _capability_message()
            trace = _trace(decision=decision, status="completed", summary="返回当前阶段能力说明")
            await self._log_run(
                message=normalized_message,
                conversation_id=normalized_conversation_id,
                page_context=page_context,
                decision=decision,
                response=answer,
                trace=trace,
            )
            return AssistantMainMessageOut(
                intent=decision.intent,
                message=answer,
                conversation_id=normalized_conversation_id,
                agent_trace=trace,
            )

        decision = await self.query_understanding.understand(normalized_message)
        if decision.intent == "capability_help":
            answer = _capability_message()
        elif decision.intent == "general_chat":
            answer = "我在。当前 AI助手先做稳定的只读查询，可以问库存、商品信息、车辆状态、经营概况或财务概况。"
        elif decision.intent == "inventory_query":
            answer = await self.inventory_query.answer_lookup(
                query=normalized_message,
                scope="all" if _asks_for_all_inventory(normalized_message) else "filtered",
                include_available_frame_numbers=_asks_for_frame_numbers(normalized_message),
            )
        elif decision.intent == "product_query":
            answer = await self.business_query.answer_product_info(
                query=decision.query_text or normalized_message,
                product_type="全部",
            )
        elif decision.intent == "vehicle_status_query":
            answer = await self.business_query.answer_vehicle_status(query=decision.query_text or normalized_message)
        elif decision.intent == "business_overview":
            answer = await self.business_overview.answer()
        elif decision.intent == "finance_query":
            answer = await self.finance_query.answer(normalized_message)
        else:
            answer = (
                "我现在只支持只读查询。"
                "可以直接问：某个车型还有几台、某个商品多少钱、某台车现在到哪个状态。"
            )

        trace = _trace(decision=decision, status="completed", summary="完成只读查询")
        await self._log_run(
            message=normalized_message,
            conversation_id=normalized_conversation_id,
            page_context=page_context,
            decision=decision,
            response=answer,
            trace=trace,
        )
        if decision.tool_name:
            await self._log_tool(
                conversation_id=normalized_conversation_id,
                decision=decision,
                message=normalized_message,
                response=answer,
            )
        return AssistantMainMessageOut(
            intent=decision.intent,
            message=answer,
            conversation_id=normalized_conversation_id,
            agent_trace=trace,
        )

    async def _log_run(
        self,
        *,
        message: str,
        conversation_id: str,
        page_context: AssistantPageContext | None,
        decision: AssistantUnderstanding,
        response: str,
        trace: list[AssistantAgentTraceStep],
    ) -> None:
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="assistant.query",
            resource_type="assistant_run",
            summary=_summary(response),
            detail={
                "request": {
                    "message": message,
                    "conversation_id": conversation_id,
                },
                "context": page_context.model_dump(mode="json") if page_context else {},
                "decision": {
                    "intent": decision.intent,
                    "tool_name": decision.tool_name,
                    "model": decision.model,
                    "summary": decision.summary,
                    "query_text": decision.query_text,
                    "source": decision.source,
                },
                "model_call": {
                    "provider": decision.provider,
                    "model": decision.model,
                    "prompt_chars": len(message),
                },
                "graph": {
                    "trace": [
                        {
                            "node": item.agent,
                            "action": item.action,
                            "status": item.status,
                            "summary": item.summary,
                            "tool": item.tool,
                            "model": item.model,
                        }
                        for item in trace
                    ],
                    "tool_result": {"message": _summary(response, limit=400)},
                },
            },
        )

    async def _log_tool(
        self,
        *,
        conversation_id: str,
        decision: AssistantUnderstanding,
        message: str,
        response: str,
    ) -> None:
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="assistant.query_tool",
            resource_type="assistant_tool",
            summary=f"只读查询：{decision.tool_name}",
            detail={
                "conversation_id": conversation_id,
                "tool_name": decision.tool_name,
                "module": "assistant",
                "intent": decision.intent,
                "risk_level": "low",
                "write": False,
                "confirmation_mode": "none",
                "requires_confirmation": False,
                "service_method": decision.tool_name,
                "ai_auto_execute": True,
                "tenant_scope_required": True,
                "arguments": {"message": message},
                "raw_arguments": {"message": message},
                "normalized_arguments": {"message": message, "query_text": decision.query_text},
                "final_arguments": {"message": decision.query_text or message},
                "normalization_applied": bool(decision.query_text and decision.query_text != message),
                "status": "completed",
                "result": {"message": _summary(response, limit=400)},
            },
        )


def _normalize_text(value: str | None) -> str:
    return (value or "").strip()


def _normalize_conversation_id(value: str | None) -> str:
    normalized = (value or "").strip()
    return normalized or f"asst_{uuid.uuid4().hex[:16]}"


def _capability_message() -> str:
    return (
        "AI助手当前只支持查询，不会替你写入或修改业务数据。"
        "你可以问库存、商品信息、车辆状态、经营概况和财务概况。"
        "例如：红果PRO红色还有几台？金彭某车型多少钱？这台车现在上牌到哪一步？"
    )


def _trace(
    *,
    decision: AssistantUnderstanding,
    status: str,
    summary: str,
) -> list[AssistantAgentTraceStep]:
    return [
        AssistantAgentTraceStep(
            agent="assistant_query",
            action=decision.summary,
            status=status,
            summary=summary,
            tool=decision.tool_name,
            model=decision.model,
        )
    ]


def _summary(value: str, *, limit: int = 180) -> str:
    compact = " ".join(value.split())
    if len(compact) <= limit:
        return compact
    return f"{compact[: limit - 1]}…"


def _asks_for_frame_numbers(message: str) -> bool:
    upper = message.upper()
    return "车架号" in message or "车架" in message or "VIN" in upper


def _asks_for_all_inventory(message: str) -> bool:
    normalized = message.replace(" ", "")
    direct_terms = (
        "都有什么车型",
        "有什么车型",
        "有哪些车型",
        "哪些车型",
        "所有车型",
        "全部车型",
        "库存车型",
        "在库车型",
    )
    if any(term in normalized for term in direct_terms):
        return True
    if not any(term in normalized for term in ("库里", "库房", "仓库", "库存", "在库", "店里", "门店")):
        return False
    return "车型" in normalized and any(term in normalized for term in ("什么", "哪些", "所有", "全部", "都"))
