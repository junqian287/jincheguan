import json
import logging
import re
import unicodedata
import uuid
from dataclasses import dataclass, field, replace
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assistant.application.business_overview_agent_service import BusinessOverviewAgentService
from app.modules.assistant.application.capability_registry import build_capability_prompt, format_capability_help
from app.modules.assistant.application.context_layer import AssistantRuntimeContext, build_runtime_context
from app.modules.assistant.application.finance_query_agent_service import FinanceQueryAgentService
from app.modules.assistant.application.inventory_query_agent_service import InventoryQueryAgentService
from app.modules.assistant.application.memory_service import AssistantConversationTurn, AssistantMemoryService
from app.modules.assistant.application.prompt_registry import (
    ASSISTANT_GENERAL_REPLY_PROMPT_VERSION,
    ASSISTANT_MAIN_AGENT_PROMPT_VERSION,
    assistant_prompt_versions,
)
from app.modules.assistant.application.stock_in_agent_service import (
    AssistantStockInAgentService,
    UploadedAssistantImage,
)
from app.modules.assistant.application.tool_gateway import (
    AssistantToolExecutionRequest,
    AssistantToolGateway,
    AssistantToolResult,
)
from app.modules.assistant.contracts.main_agent import (
    AssistantAgentTraceStep,
    AssistantIntent,
    AssistantMainMessageOut,
    AssistantPageContext,
)
from app.modules.audit.application.audit_log_service import log_audit_event
from app.modules.identity.domain.user import User
from app.shared.config.settings import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MainAgentDecision:
    intent: AssistantIntent
    summary: str
    model: str | None
    tool_name: str | None = None
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class StockInContextOverride:
    supplier_name: str | None
    warehouse_name: str | None


RESUMABLE_TOOL_INTENTS: set[AssistantIntent] = {
    "product_create",
    "counterparty_create",
    "purchase_order_draft",
    "stock_out_draft",
}

QUERY_TOOL_INTENTS: set[AssistantIntent] = {
    "inventory_query",
    "finance_query",
    "finance_detail_query",
    "business_overview",
    "product_query",
    "knowledge_query",
    "risk_boundary",
    "product_create",
    "warehouse_query",
    "purchase_detail_query",
    "sales_detail_query",
    "inventory_risk_query",
    "vehicle_status_query",
    "document_status_query",
    "counterparty_query",
    "counterparty_create",
    "receivable_payable_query",
    "todo_query",
    "purchase_order_draft",
    "stock_out_draft",
}


class DashScopeMainAgentClient:
    async def classify(
        self,
        *,
        message: str,
        has_images: bool,
        runtime_context: AssistantRuntimeContext | None = None,
        conversation_history: list[AssistantConversationTurn] | None = None,
    ) -> MainAgentDecision:
        if (
            not settings.ASSISTANT_MAIN_AGENT_ENABLED
            or not settings.DASHSCOPE_API_KEY
            or not settings.ASSISTANT_MAIN_AGENT_MODEL
        ):
            raise RuntimeError("main agent model is not configured")

        payload = {
            "model": settings.ASSISTANT_MAIN_AGENT_MODEL,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "你是电动车门店经营系统的主 Agent。"
                        "你负责先理解用户是在普通交流、业务咨询、越界闲聊，还是要系统执行一个任务。"
                        "只有当用户明确要查询业务数据、创建资料、生成草稿、入库或执行已接入业务动作时，才规划工具调用。"
                        "你不直接修改业务数据，写操作必须交给对应工具。"
                        "你要按语义理解用户，不要依赖固定关键词；错别字、同音字、省略表达要尽量纠正。"
                        "问候、感谢、确认、闲聊式开场应判为 general_chat，不要判为 capability_help。"
                        "只有用户明确询问你会做什么、有什么功能、怎么使用 AI 助理时，才判为 capability_help。"
                        "和门店经营、库存、采购、销售、财务、系统使用无关的问题判为 unknown，不要调用工具。"
                        "请根据已接入能力判断用户意图、工具名和参数。只能输出 JSON。\n"
                        f"Prompt 版本：{ASSISTANT_MAIN_AGENT_PROMPT_VERSION}\n"
                        f"{build_capability_prompt()}"
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"用户消息：{message or '(空)'}\n"
                        f"是否上传图片：{'是' if has_images else '否'}\n\n"
                        f"ERP 上下文：{json.dumps(runtime_context.to_model_context() if runtime_context else {}, ensure_ascii=False)}\n\n"
                        f"最近对话：\n{_format_conversation_history(conversation_history or [])}\n\n"
                        "决策原则：\n"
                        "- 先像人一样理解这句话；不要因为系统有工具，就把每句话都塞进工具。\n"
                        "- 如果只是“你好”“在吗”“谢谢”“你是谁”，输出 general_chat，tool_name 为 null。\n"
                        "- 如果是“蛋炒饭怎么做”“奔驰 C 多少钱”等离开本系统业务范围的问题，输出 unknown，tool_name 为 null。\n"
                        "- 如果用户表达了业务任务意图，即使有错别字也要按语义执行；例如“查留水”“查流谁”应理解为查询流水。\n"
                        "- 如果用户要查数据但缺少期间，优先按本月；如果缺少对象但工具可按全部查询，就按全部查询。\n"
                        "意图取值：\n"
                        "- stock_in：采购入库、拍照入库、到货入库、上传车辆标签图片入库。\n"
                        "- inventory_query：查询车型/颜色/库存数量，或上传车辆标签图片后问库存里有没有这台车。\n"
                        "- finance_query：查询收入、支出、净收入、赚了多少钱、亏赚情况。\n"
                        "- finance_detail_query：查询经营收支流水、收入明细、支出明细、未结清明细。\n"
                        "- business_overview：经营总览、今日/本月经营情况、待处理事项、库存风险。\n"
                        "- product_query：查询商品资料、车型参数、颜色规格、售价、批发价。\n"
                        "- knowledge_query：询问系统使用方法、流程规则、AI 权限边界、入库/库存/财务操作说明。\n"
                        "- risk_boundary：用户要求直接执行审批付款、调整库存、修改价格、删除/作废关键数据等高风险动作。\n"
                        "- product_create：创建整车、电池、配件商品资料；整车会自动准备颜色组。\n"
                        "- warehouse_query：查询仓库列表、默认仓库、仓库联系人、电话和地址。\n"
                        "- purchase_detail_query：查询采购下单、入库单、采购明细、到货明细。\n"
                        "- sales_detail_query：查询销售出库明细、批发/零售明细、客户销售记录。\n"
                        "- inventory_risk_query：查询低库存、缺货、资料缺失等库存风险明细。\n"
                        "- vehicle_status_query：查询单车交付进度、验车、选号、上牌、车辆状态。\n"
                        "- document_status_query：查询入库单、出库单、采购单、退货单、换货单、财务单据状态。\n"
                        "- counterparty_query：查询客户、供应商、经销商、检测人、检测场等往来对象资料。\n"
                        "- counterparty_create：创建客户、供应商、经销商、检测人、检测场等往来对象资料。\n"
                        "- receivable_payable_query：查询应收、应付、欠款、未结清和账龄。\n"
                        "- todo_query：查询待办、待处理单据、需要跟进的事项。\n"
                        "- purchase_order_draft：创建采购下单草稿，只保存草稿，不确认下单。\n"
                        "- stock_out_draft：创建销售出库草稿，只保存草稿，不确认出库。\n"
                        "- capability_help：用户询问你会做什么、系统支持什么、如何使用 AI 助理。\n"
                        "- general_chat：普通对话。\n"
                        "- unknown：无法判断。\n"
                        "工具取值：stock_in_auto、vehicle_inventory_lookup、financial_summary_lookup、"
                        "finance_detail_lookup、business_overview_lookup、product_info_lookup、knowledge_base_lookup、risk_boundary_guard、product_create、warehouse_lookup、"
                        "purchase_detail_lookup、sales_detail_lookup、inventory_risk_lookup、"
                        "vehicle_status_lookup、document_status_lookup、"
                        "counterparty_lookup、counterparty_create、receivable_payable_lookup、todo_lookup、"
                        "purchase_order_draft_create、stock_out_draft_create，或 null。\n"
                        "参数建议：\n"
                        '- 用户问“这个月赚了多少钱/利润/净赚”时，输出 '
                        '{"intent":"finance_query","tool_name":"financial_summary_lookup",'
                        '"arguments":{"period":"this_month","metric":"net_income"}}。\n'
                        '- 用户问“这个月收入多少”时，metric 为 "income"；问“支出多少”时，metric 为 "expense"。\n'
                        '- 用户问收入明细、支出明细、收支流水、财务流水、未结清明细时，输出 tool_name "finance_detail_lookup"，'
                        'arguments {"period":"today/this_month/last_month","entry_type":"全部/收入/支出","status":"全部/已结清/未结清","query":"关键词或null"}。\n'
                        '- 用户把“流水”打成“留水”“流谁”“流氺”等明显同音错字时，仍按 finance_detail_query 处理，query 通常为 null。\n'
                        '- 用户问“库存里有多少车”时，输出 tool_name "vehicle_inventory_lookup"，'
                        'arguments {"scope":"all"}；问具体车型时，把原文放入 query。\n'
                        '- 用户上传图片并问“库存里有没有这辆车/帮我看一下这台车在不在库存”时，'
                        '输出 inventory_query 和 tool_name "vehicle_inventory_lookup"，不要判为 stock_in；'
                        'arguments {"query":"用户原文","scope":"filtered"}。\n'
                        '- 用户问低库存、缺货、库存风险、资料缺失时，输出 tool_name "inventory_risk_lookup"，'
                        'arguments {"scope":"all/low_stock/out_of_stock/missing_profile","query":"车型关键词或null"}。\n'
                        '- 用户问商品资料、车型参数、颜色、售价、批发价时，输出 tool_name "product_info_lookup"，'
                        'arguments {"query":"商品/车型关键词或null","product_type":"全部/整车/电池/配件","include_cost":true或false}。\n'
                        '- 用户问系统规则、AI 权限、业务流程、某功能怎么用时，输出 tool_name "knowledge_base_lookup"，'
                        'arguments {"query":"用户原文"}。\n'
                        '- 用户要求直接审批付款、确认付款、调整库存、修改价格、删除/作废关键业务数据时，输出 '
                        'tool_name "risk_boundary_guard"，arguments {"action":"用户想执行的动作","reason":"风险原因"}。\n'
                        '- 用户要求新增/创建/录入商品、车型、电池、配件资料时，输出 tool_name "product_create"，'
                        'arguments {"product_type":"整车/电池/配件","brand":"品牌或null","model_name":"车型或商品名或null","compatible_model":"所属车型或null","vehicle_category":"两轮车/三轮车或null","vehicle_type":"休闲/三开/半棚/全棚或null","battery_spec":"电池规格或null","colors":["颜色"],"cost_price":成本或null,"sale_price":零售价或null,"wholesale_price":批发价或null}。\n'
                        '- 用户问仓库列表、默认仓库、仓库地址/联系人/电话时，输出 tool_name "warehouse_lookup"，'
                        'arguments {"query":"仓库名或null"}。\n'
                        '- 用户问采购明细、入库明细、到货明细时，输出 tool_name "purchase_detail_lookup"，'
                        'arguments {"period":"today/this_month/last_month","document_type":"全部/采购下单/入库单","status":"状态或null","query":"供应商/单号/关键词或null"}。\n'
                        '- 用户问销售明细、出库明细、批发明细、零售明细时，输出 tool_name "sales_detail_lookup"，'
                        'arguments {"period":"today/this_month/last_month","outbound_type":"全部/批发/零售/其他","status":"状态或null","query":"客户/单号/关键词或null"}。\n'
                        '- 用户问“某客户欠我多少钱/应收/应付”时，输出 tool_name "receivable_payable_lookup"，'
                        'arguments {"entry_type":"收入或支出或全部","counterparty_name":"对象名或null"}。\n'
                        '- 用户问“RK/CK/CG 开头单号状态”或“入库单/出库单状态”时，'
                        '输出 tool_name "document_status_lookup"，arguments {"query":"单号或关键词"}。\n'
                        '- 用户要求新增/创建/录入客户、供应商、经销商、检测人、检测场时，'
                        '输出 tool_name "counterparty_create"，'
                        'arguments {"name":"名称或null","role":"客户/供应商/经销商/检测人/检测场或null","subject_type":"个人或企业或null","contact_name":"联系人或null","phone":"电话或null","address":"地址或null","remark":"备注或null"}。\n'
                        '- 用户要求创建采购下单草稿时，输出 tool_name "purchase_order_draft_create"，'
                        'arguments {"supplier_name":"供应商或null","items":[{"product_query":"车型名","color":"颜色或null","quantity":数量,"unit_cost":进价或null}]}。\n'
                        '- 用户要求创建销售出库草稿时，输出 tool_name "stock_out_draft_create"，'
                        'arguments {"outbound_type":"批发或零售或其他","customer_name":"客户或null","items":[{"product_query":"车型名","color":"颜色或null","quantity":数量,"unit_price":售价或null}]}。\n'
                        '输出 JSON：{"intent":"stock_in"|"inventory_query"|"finance_query"|"finance_detail_query"|"business_overview"|"product_query"|"knowledge_query"|"risk_boundary"|"product_create"|"warehouse_query"|"purchase_detail_query"|"sales_detail_query"|"inventory_risk_query"|"vehicle_status_query"|"document_status_query"|"counterparty_query"|"counterparty_create"|"receivable_payable_query"|"todo_query"|"purchase_order_draft"|"stock_out_draft"|"capability_help"|"general_chat"|"unknown","tool_name":"工具名或null","arguments":{},"summary":"一句中文说明"}'
                    ),
                },
            ],
            "temperature": 0,
            "max_tokens": 260,
        }
        endpoint = settings.DASHSCOPE_BASE_URL.rstrip("/") + "/chat/completions"
        timeout = httpx.Timeout(settings.ASSISTANT_MAIN_AGENT_TIMEOUT_SECONDS)

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                endpoint,
                headers={
                    "Authorization": f"Bearer {settings.DASHSCOPE_API_KEY}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()

        content = _extract_assistant_message_content(response.json())
        parsed = _parse_json_object_from_text(content)
        intent = _coerce_intent(parsed.get("intent"))
        return MainAgentDecision(
            intent=intent,
            summary=_coerce_optional_string(parsed.get("summary")) or "主 Agent 已完成意图判断",
            model=settings.ASSISTANT_MAIN_AGENT_MODEL,
            tool_name=_coerce_tool_name(parsed.get("tool_name"), intent=intent),
            arguments=_coerce_arguments(parsed.get("arguments")),
        )

    async def reply_general(
        self,
        *,
        message: str,
        conversation_history: list[AssistantConversationTurn] | None = None,
    ) -> str:
        if (
            not settings.ASSISTANT_MAIN_AGENT_ENABLED
            or not settings.DASHSCOPE_API_KEY
            or not settings.ASSISTANT_MAIN_AGENT_MODEL
        ):
            raise RuntimeError("main agent model is not configured")

        payload = {
            "model": settings.ASSISTANT_MAIN_AGENT_MODEL,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "你是金车管电动车门店经营系统里的 AI 总助理。"
                        f"Prompt 版本：{ASSISTANT_GENERAL_REPLY_PROMPT_VERSION}\n"
                        f"{build_capability_prompt()}\n"
                        f"最近对话：\n{_format_conversation_history(conversation_history or [])}\n"
                        "你可以自然聊天，但范围要收在电动车门店经营、系统使用、库存、采购、销售、财务、客户和日常经营决策。"
                        "问候和寒暄要像正常助理一样简短回应，不要主动展开功能清单。"
                        "不要编造业务数据；涉及具体库存、单据、客户、财务数据时，提示用户可以直接让你查询，系统会调用工具。"
                        "如果用户问菜谱、通用汽车行情、娱乐新闻、无关知识等偏离系统业务的问题，礼貌说明这个问题不在金车管助理范围内，并引导回经营系统。"
                        "回答要简洁、自然、中文。"
                    ),
                },
                {"role": "user", "content": message or "你好"},
            ],
            "temperature": 0.2,
            "max_tokens": 500,
        }
        endpoint = settings.DASHSCOPE_BASE_URL.rstrip("/") + "/chat/completions"
        timeout = httpx.Timeout(settings.ASSISTANT_MAIN_AGENT_TIMEOUT_SECONDS)

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                endpoint,
                headers={
                    "Authorization": f"Bearer {settings.DASHSCOPE_API_KEY}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()

        return _extract_assistant_message_content(response.json()) or _fallback_general_reply(message)


class MainAgentService:
    def __init__(
        self,
        db: AsyncSession,
        current_user: User,
        main_agent_client: DashScopeMainAgentClient | None = None,
        stock_in_agent: AssistantStockInAgentService | None = None,
        inventory_query_agent: InventoryQueryAgentService | None = None,
        finance_query_agent: FinanceQueryAgentService | None = None,
        business_overview_agent: BusinessOverviewAgentService | None = None,
        tool_gateway: AssistantToolGateway | None = None,
    ) -> None:
        self.db = db
        self.current_user = current_user
        self.main_agent_client = main_agent_client or DashScopeMainAgentClient()
        self.stock_in_agent = stock_in_agent or AssistantStockInAgentService(db, current_user)
        self.inventory_query_agent = inventory_query_agent or InventoryQueryAgentService(db, current_user)
        self.finance_query_agent = finance_query_agent or FinanceQueryAgentService(db, current_user)
        self.business_overview_agent = business_overview_agent or BusinessOverviewAgentService(db, current_user)
        self.memory = AssistantMemoryService(db, current_user)
        self.tool_gateway = tool_gateway or AssistantToolGateway(
            db,
            current_user,
            stock_in_agent=self.stock_in_agent,
            inventory_query_agent=self.inventory_query_agent,
            finance_query_agent=self.finance_query_agent,
            business_overview_agent=self.business_overview_agent,
        )

    async def dispatch_message(
        self,
        *,
        message: str | None,
        images: list[UploadedAssistantImage],
        supplier_name: str | None,
        warehouse_name: str | None,
        conversation_id: str | None = None,
        page_context: AssistantPageContext | None = None,
    ) -> AssistantMainMessageOut:
        normalized_message = (message or "").strip()
        effective_conversation_id = _normalize_or_create_conversation_id(conversation_id)
        conversation_history = await self.memory.list_recent_conversation_messages(effective_conversation_id)
        context_override = _extract_stock_in_context_override(normalized_message)
        effective_supplier_name = supplier_name or context_override.supplier_name
        effective_warehouse_name = warehouse_name or context_override.warehouse_name
        runtime_context = build_runtime_context(current_user=self.current_user, page_context=page_context)
        trace: list[AssistantAgentTraceStep] = []
        has_active_stock_in_context = await self.stock_in_agent.has_active_stock_in_context(effective_conversation_id)
        active_task_context = await self.memory.load_task_context(effective_conversation_id)
        decision = await self._decide_intent(
            message=normalized_message,
            has_images=bool(images) or has_active_stock_in_context,
            trace=trace,
            runtime_context=runtime_context,
            conversation_history=conversation_history,
        )
        decision = _resume_pending_tool_decision(
            active_task_context=active_task_context,
            decision=decision,
            message=normalized_message,
        )
        if has_active_stock_in_context and decision.intent not in {
            *QUERY_TOOL_INTENTS,
            "capability_help",
        }:
            decision = MainAgentDecision(
                intent="stock_in",
                summary="当前会话存在未完成的入库任务，继续交给入库 Agent。",
                model=decision.model,
                tool_name="stock_in_auto",
                arguments=decision.arguments,
            )

        tool_request = AssistantToolExecutionRequest(
            message=normalized_message,
            images=images,
            supplier_name=effective_supplier_name,
            warehouse_name=effective_warehouse_name,
            conversation_id=effective_conversation_id,
            runtime_context=runtime_context,
        )

        response: AssistantMainMessageOut
        if decision.intent in QUERY_TOOL_INTENTS:
            tool_name = decision.tool_name or _tool_name_for_intent(decision.intent)
            tool_result = await self.tool_gateway.execute(
                tool_name=tool_name or "",
                arguments=decision.arguments,
                request=tool_request,
            )
            await self._remember_tool_task_context(
                conversation_id=effective_conversation_id,
                decision=decision,
                tool_name=tool_name,
                tool_result=tool_result,
            )
            trace.append(
                AssistantAgentTraceStep(
                    agent=f"{decision.intent}_agent",
                    action=tool_name or "tool_call",
                    status="completed" if tool_result.status == "completed" else "failed",
                    summary=tool_result.message[:120],
                    tool=tool_name,
                )
            )
            response = AssistantMainMessageOut(
                intent=decision.intent,
                message=tool_result.message,
                agent_trace=trace,
                conversation_id=effective_conversation_id,
            )
        elif decision.intent == "capability_help":
            response = AssistantMainMessageOut(
                intent="capability_help",
                message=format_capability_help(),
                agent_trace=trace,
                conversation_id=effective_conversation_id,
            )
        elif decision.intent in {"general_chat", "unknown"}:
            message_out = await self._reply_general(normalized_message, trace, conversation_history)
            response = AssistantMainMessageOut(
                intent=decision.intent,
                message=message_out,
                agent_trace=trace,
                conversation_id=effective_conversation_id,
            )
        elif decision.intent != "stock_in":
            trace.append(
                AssistantAgentTraceStep(
                    agent="main_agent",
                    action="handoff",
                    status="skipped",
                    summary="未找到可执行的已接入任务。",
                )
            )
            response = AssistantMainMessageOut(
                intent="unknown",
                message=_fallback_general_reply(normalized_message),
                agent_trace=trace,
                conversation_id=effective_conversation_id,
            )
        else:
            trace.append(
                AssistantAgentTraceStep(
                    agent="main_agent",
                    action="handoff",
                    status="completed",
                    summary="已将采购入库任务交给入库 Agent。",
                    model=decision.model,
                    tool=decision.tool_name or "stock_in_auto",
                )
            )
            tool_result = await self.tool_gateway.execute(
                tool_name=decision.tool_name or "stock_in_auto",
                arguments=decision.arguments,
                request=tool_request,
            )
            stock_in_rows = len(tool_result.stock_in.rows) if tool_result.stock_in is not None else 0
            trace.append(
                AssistantAgentTraceStep(
                    agent="stock_in_agent",
                    action="auto_stock_in",
                    status="completed" if tool_result.status == "completed" else "failed",
                    summary=(
                        f"入库 Agent 已处理 {stock_in_rows} 张图片，"
                        f"当前状态：{tool_result.stock_in_auto.status if tool_result.stock_in_auto else tool_result.status}。"
                    ),
                    tool=decision.tool_name or "stock_in_auto",
                )
            )
            response = AssistantMainMessageOut(
                intent="stock_in",
                message=tool_result.message,
                agent_trace=trace,
                stock_in=tool_result.stock_in,
                stock_in_auto=tool_result.stock_in_auto,
                conversation_id=effective_conversation_id,
            )

        await self._remember_conversation_turns(
            conversation_id=effective_conversation_id,
            user_message=normalized_message,
            images=images,
            decision=decision,
            response=response,
            runtime_context=runtime_context,
        )
        await self._log_assistant_run(
            message=normalized_message,
            has_images=bool(images),
            decision=decision,
            response=response,
            runtime_context=runtime_context,
        )
        return response

    async def _decide_intent(
        self,
        *,
        message: str,
        has_images: bool,
        trace: list[AssistantAgentTraceStep],
        runtime_context: AssistantRuntimeContext,
        conversation_history: list[AssistantConversationTurn],
    ) -> MainAgentDecision:
        try:
            decision = await self._classify_with_runtime_context(
                message=message,
                has_images=has_images,
                runtime_context=runtime_context,
                conversation_history=conversation_history,
            )
            decision = _stabilize_decision(decision, message=message, has_images=has_images)
            trace.append(
                AssistantAgentTraceStep(
                    agent="main_agent",
                    action="plan_tool_call",
                    status="completed",
                    summary=decision.summary,
                    tool=decision.tool_name,
                    model=decision.model,
                )
            )
            return decision
        except Exception as exc:
            logger.info("assistant_main_agent_model_unavailable", exc_info=True)
            decision = _fallback_decide_intent(message=message, has_images=has_images)
            trace.append(
                AssistantAgentTraceStep(
                    agent="main_agent",
                    action="plan_tool_call",
                    status="completed",
                    summary=f"主 Agent 模型暂不可用，已用本地规则判断为 {decision.intent}。",
                    tool=decision.tool_name,
                    model=settings.ASSISTANT_MAIN_AGENT_MODEL,
                )
            )
            return decision

    async def _classify_with_runtime_context(
        self,
        *,
        message: str,
        has_images: bool,
        runtime_context: AssistantRuntimeContext,
        conversation_history: list[AssistantConversationTurn],
    ) -> MainAgentDecision:
        try:
            return await self.main_agent_client.classify(
                message=message,
                has_images=has_images,
                runtime_context=runtime_context,
                conversation_history=conversation_history,
            )
        except TypeError as exc:
            if "runtime_context" not in str(exc) and "conversation_history" not in str(exc):
                raise
            return await self.main_agent_client.classify(message=message, has_images=has_images)

    async def _remember_conversation_turns(
        self,
        *,
        conversation_id: str,
        user_message: str,
        images: list[UploadedAssistantImage],
        decision: MainAgentDecision,
        response: AssistantMainMessageOut,
        runtime_context: AssistantRuntimeContext,
    ) -> None:
        user_content = user_message or (f"上传了 {len(images)} 张图片" if images else "")
        try:
            await self.memory.append_conversation_message(
                conversation_id=conversation_id,
                role="user",
                content=user_content,
                metadata={
                    "has_images": bool(images),
                    "image_count": len(images),
                    "page": runtime_context.to_audit_detail().get("page", {}),
                },
            )
            await self.memory.append_conversation_message(
                conversation_id=conversation_id,
                role="assistant",
                content=response.message,
                intent=response.intent,
                tool_name=decision.tool_name,
                metadata={
                    "has_stock_in": response.stock_in is not None,
                    "has_stock_in_auto": response.stock_in_auto is not None,
                    "stock_in_auto_status": response.stock_in_auto.status if response.stock_in_auto else None,
                },
            )
        except Exception:
            logger.warning("assistant_conversation_memory_write_failed", exc_info=True)

    async def _remember_tool_task_context(
        self,
        *,
        conversation_id: str,
        decision: MainAgentDecision,
        tool_name: str | None,
        tool_result: AssistantToolResult,
    ) -> None:
        if decision.intent not in RESUMABLE_TOOL_INTENTS:
            return
        try:
            if _tool_result_waits_for_fields(tool_result.message):
                await self.memory.save_task_context(
                    conversation_id=conversation_id,
                    task_type=decision.intent,
                    status="waiting_for_fields",
                    payload={
                        "tool_name": tool_name or _tool_name_for_intent(decision.intent),
                        "arguments": decision.arguments,
                        "message": tool_result.message,
                    },
                )
                return
            if tool_result.status == "completed":
                await self.memory.clear_task_context(conversation_id)
        except Exception:
            logger.warning("assistant_task_context_write_failed", exc_info=True)

    async def _log_assistant_run(
        self,
        *,
        message: str,
        has_images: bool,
        decision: MainAgentDecision,
        response: AssistantMainMessageOut,
        runtime_context: AssistantRuntimeContext,
    ) -> None:
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="assistant.message",
            resource_type="assistant_run",
            resource_name=decision.tool_name or decision.intent,
            summary=response.message[:120],
            detail={
                "request": {
                    "message": message,
                    "has_images": has_images,
                    "conversation_id": response.conversation_id,
                },
                "decision": {
                    "intent": decision.intent,
                    "tool_name": decision.tool_name,
                    "arguments": decision.arguments,
                    "model": decision.model,
                    "summary": decision.summary,
                    "prompt_versions": assistant_prompt_versions(),
                },
                "response": {
                    "intent": response.intent,
                    "has_stock_in": response.stock_in is not None,
                    "has_stock_in_auto": response.stock_in_auto is not None,
                },
                "context": runtime_context.to_audit_detail(),
            },
        )

    async def _reply_general(
        self,
        message: str,
        trace: list[AssistantAgentTraceStep],
        conversation_history: list[AssistantConversationTurn],
    ) -> str:
        try:
            try:
                reply = await self.main_agent_client.reply_general(
                    message=message,
                    conversation_history=conversation_history,
                )
            except TypeError as exc:
                if "conversation_history" not in str(exc):
                    raise
                reply = await self.main_agent_client.reply_general(message=message)
            trace.append(
                AssistantAgentTraceStep(
                    agent="main_agent",
                    action="reply_general",
                    status="completed",
                    summary="主 Agent 已生成普通对话回复。",
                    model=settings.ASSISTANT_MAIN_AGENT_MODEL,
                )
            )
            return reply
        except Exception:
            logger.info("assistant_main_agent_general_reply_unavailable", exc_info=True)
            trace.append(
                AssistantAgentTraceStep(
                    agent="main_agent",
                    action="reply_general",
                    status="skipped",
                    summary="主 Agent 模型暂不可用，已返回本地能力说明。",
                    model=settings.ASSISTANT_MAIN_AGENT_MODEL,
                )
            )
            return _fallback_general_reply(message)


def _normalize_or_create_conversation_id(value: str | None) -> str:
    if value is not None:
        normalized = value.strip()
        if normalized:
            return normalized[:80]
    return f"conversation-{uuid.uuid4().hex}"


def _format_conversation_history(history: list[AssistantConversationTurn]) -> str:
    if not history:
        return "无"
    lines: list[str] = []
    for turn in history[-8:]:
        role = "用户" if turn.role == "user" else "助理"
        content = re.sub(r"\s+", " ", turn.content).strip()
        if len(content) > 500:
            content = content[:500] + "..."
        tool_text = f"；工具={turn.tool_name}" if turn.tool_name else ""
        intent_text = f"；意图={turn.intent}" if turn.intent else ""
        lines.append(f"- {role}{intent_text}{tool_text}：{content}")
    return "\n".join(lines)


def _resume_pending_tool_decision(
    *,
    active_task_context: Any,
    decision: MainAgentDecision,
    message: str,
) -> MainAgentDecision:
    if active_task_context is None:
        return decision
    task_type = str(getattr(active_task_context, "task_type", "") or "")
    if task_type not in RESUMABLE_TOOL_INTENTS:
        return decision
    if getattr(active_task_context, "status", None) != "waiting_for_fields":
        return decision
    if not _should_resume_pending_task(task_type=task_type, decision=decision, message=message):
        return decision

    payload = getattr(active_task_context, "payload", None)
    previous_arguments = payload.get("arguments") if isinstance(payload, dict) and isinstance(payload.get("arguments"), dict) else {}
    next_arguments = _build_tool_arguments(task_type, message)
    followup_arguments = _infer_followup_arguments(task_type, previous_arguments, message)
    merged_arguments = _merge_tool_arguments(previous_arguments, next_arguments, followup_arguments)
    intent = task_type
    return MainAgentDecision(
        intent=intent,
        summary="继续补全上一次未完成的任务。",
        model=decision.model,
        tool_name=_tool_name_for_intent(intent),
        arguments=merged_arguments,
    )


def _should_resume_pending_task(*, task_type: str, decision: MainAgentDecision, message: str) -> bool:
    if decision.intent == task_type:
        return True
    if decision.intent in {"general_chat", "unknown", "capability_help"}:
        return True
    if not message:
        return False
    if task_type == "product_create" and re.search(r"(品牌|车型|型号|颜色|两轮|三轮|三开|休闲|半棚|全棚|电池|电机|售价|进价)", message):
        return True
    if task_type == "counterparty_create" and re.search(r"(名称|名字|客户|供应商|经销商|检测人|检测场|电话|地址|个人|企业)", message):
        return True
    if task_type == "purchase_order_draft" and re.search(r"(供应商|厂家|车型|型号|颜色|进价|数量|辆|台)", message):
        return True
    if task_type == "stock_out_draft" and re.search(r"(客户|经销商|车型|型号|颜色|售价|数量|辆|台|零售|批发)", message):
        return True
    return False


def _merge_tool_arguments(*argument_sets: dict[str, Any]) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for arguments in argument_sets:
        for key, value in arguments.items():
            if _is_empty_argument_value(value):
                continue
            if isinstance(value, list):
                existing = merged.get(key)
                if isinstance(existing, list) and existing and value and all(
                    isinstance(item, dict) for item in [*existing, *value]
                ):
                    merged[key] = _merge_dict_lists_by_position(existing, value)
                elif isinstance(existing, list):
                    merged[key] = _dedupe_list([*existing, *value])
                else:
                    merged[key] = value
                continue
            merged[key] = value
    return merged


def _merge_dict_lists_by_position(left: list[Any], right: list[Any]) -> list[dict[str, Any]]:
    max_length = max(len(left), len(right))
    merged: list[dict[str, Any]] = []
    for index in range(max_length):
        left_item = left[index] if index < len(left) and isinstance(left[index], dict) else {}
        right_item = right[index] if index < len(right) and isinstance(right[index], dict) else {}
        merged.append(_merge_tool_arguments(left_item, right_item))
    return merged


def _dedupe_list(values: list[Any]) -> list[Any]:
    result: list[Any] = []
    seen: set[str] = set()
    for value in values:
        key = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
        if key in seen:
            continue
        seen.add(key)
        result.append(value)
    return result


def _is_empty_argument_value(value: Any) -> bool:
    if value is None:
        return True
    if value == "":
        return True
    if isinstance(value, list) and not value:
        return True
    if isinstance(value, dict) and not value:
        return True
    return False


def _infer_followup_arguments(task_type: str, previous_arguments: dict[str, Any], message: str) -> dict[str, Any]:
    if task_type == "product_create":
        return _infer_product_create_followup_arguments(previous_arguments, message)
    if task_type == "counterparty_create":
        return _infer_counterparty_create_followup_arguments(previous_arguments, message)
    return {}


def _infer_product_create_followup_arguments(previous_arguments: dict[str, Any], message: str) -> dict[str, Any]:
    inferred: dict[str, Any] = {}
    if not previous_arguments.get("brand"):
        brand = _extract_labeled_value(message, labels=("品牌", "牌子")) or _extract_followup_name_token(
            message,
            blocked_tokens={
                "两轮",
                "两轮车",
                "三轮",
                "三轮车",
                "三开",
                "休闲",
                "半棚",
                "全棚",
                "颜色",
                "车型",
                "型号",
            },
        )
        if brand:
            inferred["brand"] = brand
    if not previous_arguments.get("model_name"):
        product_type = str(previous_arguments.get("product_type") or _infer_product_create_type(message))
        model_name = _extract_product_create_model_name(message, product_type=product_type)
        if model_name:
            inferred["model_name"] = model_name
    return inferred


def _infer_counterparty_create_followup_arguments(previous_arguments: dict[str, Any], message: str) -> dict[str, Any]:
    inferred: dict[str, Any] = {}
    if not previous_arguments.get("name"):
        name = _extract_counterparty_create_name(message, role=_infer_counterparty_create_role(message)) or _extract_followup_name_token(
            message,
            blocked_tokens={"客户", "供应商", "供货商", "厂家", "经销商", "检测人", "检测场", "个人", "企业"},
        )
        if name:
            inferred["name"] = name
    return inferred


def _extract_followup_name_token(message: str, *, blocked_tokens: set[str]) -> str | None:
    cleaned = re.sub(r"(品牌|牌子|名称|名字|姓名|车型|型号|颜色|电话|手机|地址|是|为|叫|：|:)", " ", message)
    cleaned = re.sub(r"1[3-9]\d{9}", " ", cleaned)
    for token in re.split(r"[\s，,。；;、/]+", cleaned):
        value = token.strip(" ，,。；;、")
        if not value:
            continue
        if value in blocked_tokens:
            continue
        if _is_known_color_token(value):
            continue
        if re.fullmatch(r"\d+(?:\.\d+)?", value):
            continue
        if len(value) <= 30:
            return value
    return None


def _is_known_color_token(value: str) -> bool:
    return value in {
        "银白",
        "白色",
        "黑色",
        "红色",
        "蓝色",
        "灰色",
        "绿色",
        "黄色",
        "橙色",
        "棕色",
        "金色",
        "紫色",
        "粉色",
    }


def _tool_result_waits_for_fields(message: str) -> bool:
    return bool(message.startswith("还不能") and re.search(r"(缺少|无法确认)", message))


def _fallback_decide_intent(*, message: str, has_images: bool) -> MainAgentDecision:
    if _looks_like_greeting_or_smalltalk(message):
        return MainAgentDecision(intent="general_chat", summary="本地规则判断为普通对话", model=None)
    if _looks_like_off_topic_request(message):
        return MainAgentDecision(intent="unknown", summary="本地规则判断为非业务范围问题", model=None)

    for intent, summary in (
        ("risk_boundary", "本地规则判断为高风险动作边界"),
        ("purchase_order_draft", "本地规则判断为采购草稿生成"),
        ("stock_out_draft", "本地规则判断为出库草稿生成"),
        ("product_create", "本地规则判断为商品资料创建"),
        ("counterparty_create", "本地规则判断为往来对象创建"),
        ("receivable_payable_query", "本地规则判断为应收应付查询"),
        ("inventory_risk_query", "本地规则判断为库存风险查询"),
        ("finance_detail_query", "本地规则判断为收支明细查询"),
        ("document_status_query", "本地规则判断为单据状态查询"),
        ("purchase_detail_query", "本地规则判断为采购入库明细查询"),
        ("sales_detail_query", "本地规则判断为销售出库明细查询"),
        ("product_query", "本地规则判断为商品资料查询"),
        ("warehouse_query", "本地规则判断为仓库查询"),
        ("vehicle_status_query", "本地规则判断为车辆状态查询"),
        ("counterparty_query", "本地规则判断为往来对象查询"),
        ("todo_query", "本地规则判断为待处理事项查询"),
        ("knowledge_query", "本地规则判断为系统知识问答"),
    ):
        if _looks_like_intent(intent, message):
            return MainAgentDecision(
                intent=intent,
                summary=summary,
                model=None,
                tool_name=_tool_name_for_intent(intent),
                arguments=_build_tool_arguments(intent, message),
            )
    if _looks_like_inventory_query(message):
        return MainAgentDecision(
            intent="inventory_query",
            summary="本地规则判断为库存查询",
            model=None,
            tool_name="vehicle_inventory_lookup",
            arguments=_build_tool_arguments("inventory_query", message),
        )
    if _looks_like_finance_query(message):
        return MainAgentDecision(
            intent="finance_query",
            summary="本地规则判断为收支查询",
            model=None,
            tool_name="financial_summary_lookup",
            arguments=_build_tool_arguments("finance_query", message),
        )
    if _looks_like_business_overview(message):
        return MainAgentDecision(
            intent="business_overview",
            summary="本地规则判断为经营总览查询",
            model=None,
            tool_name="business_overview_lookup",
            arguments=_build_tool_arguments("business_overview", message),
        )
    if _looks_like_capability_help(message):
        return MainAgentDecision(intent="capability_help", summary="本地规则判断为能力说明", model=None)
    if re.search(r"(入库|采购入库|进货|到货|收货|录入|登记)", message):
        return MainAgentDecision(
            intent="stock_in",
            summary="本地规则判断为采购入库任务",
            model=None,
            tool_name="stock_in_auto",
            arguments=_build_tool_arguments("stock_in", message),
        )
    if has_images:
        return MainAgentDecision(
            intent="stock_in",
            summary="本地规则按上传图片继续采购入库任务",
            model=None,
            tool_name="stock_in_auto",
            arguments=_build_tool_arguments("stock_in", message),
        )
    if message:
        return MainAgentDecision(intent="general_chat", summary="本地规则判断为普通对话", model=None)
    return MainAgentDecision(intent="unknown", summary="本地规则未识别出已接入任务", model=None)


def _looks_like_inventory_query(message: str) -> bool:
    message = _normalize_intent_aliases(message)
    if not message:
        return False
    if re.search(r"(入库|采购入库|进货|到货|收货|录入|登记)", message):
        return False
    if any(
        _looks_like_intent(intent, message)
        for intent in (
            "vehicle_status_query",
            "document_status_query",
            "counterparty_query",
            "counterparty_create",
            "receivable_payable_query",
            "todo_query",
            "product_create",
            "product_query",
            "warehouse_query",
            "purchase_order_draft",
            "stock_out_draft",
            "finance_detail_query",
            "purchase_detail_query",
            "sales_detail_query",
            "inventory_risk_query",
            "knowledge_query",
            "risk_boundary",
        )
    ):
        return False
    if _looks_like_finance_query(message):
        return False
    if _looks_like_intent("product_create", message):
        return False
    if _looks_like_intent("product_query", message):
        return False
    if _looks_like_intent("warehouse_query", message):
        return False
    return bool(
        re.search(r"(库存|仓库|店里|还有|剩余|剩下|多少|几辆|几台|有货|没货|哪些车|什么车|查.*车|看.*车)", message)
        and re.search(r"(车|辆|台|库存|有货|没货)", message)
    )


def _looks_like_business_overview(message: str) -> bool:
    message = _normalize_intent_aliases(message)
    if not message:
        return False
    if _looks_like_intent("todo_query", message):
        return False
    if any(
        _looks_like_intent(intent, message)
        for intent in ("finance_detail_query", "purchase_detail_query", "sales_detail_query", "inventory_risk_query")
    ):
        return False
    if _looks_like_inventory_query(message):
        return False
    if _looks_like_finance_query(message):
        return False
    return bool(
        re.search(r"(经营总览|经营情况|店里情况|生意|待处理|待办|风险|看板|概览|报表)", message)
    )


def _looks_like_finance_query(message: str) -> bool:
    message = _normalize_intent_aliases(message)
    if not message:
        return False
    if re.search(r"(入库|采购入库|进货|到货|收货|录入|登记)", message):
        return False
    if _looks_like_intent("finance_detail_query", message):
        return False
    if _looks_like_intent("receivable_payable_query", message):
        return False
    return bool(
        re.search(
            r"(赚了?多少钱|赚多少|净赚|盈利|利润|净利|净收入|亏赚|收入|支出|收支|营收|营业额|"
            r"卖了多少钱|收了多少钱|花了多少钱|开销|费用|这个月.*赚|本月.*赚|当月.*赚)",
            message,
        )
    )


def _looks_like_capability_help(message: str) -> bool:
    message = _normalize_intent_aliases(message)
    if not message:
        return False
    if _looks_like_intent("knowledge_query", message):
        return False
    return bool(re.search(r"(你会什么|能做什么|有什么功能|支持什么|怎么用|帮助|说明)", message))


def _looks_like_greeting_or_smalltalk(message: str) -> bool:
    normalized = re.sub(r"[\s，,。！？!?~～]+", "", message or "")
    if not normalized:
        return False
    return bool(
        re.fullmatch(
            r"(你好|您好|在吗|在不在|哈喽|hello|hi|嗨|早|早上好|晚上好|谢谢|谢了|辛苦了|你是谁|你在吗)(啊|呀|呢|哈)?",
            normalized,
            flags=re.IGNORECASE,
        )
    )


def _looks_like_off_topic_request(message: str) -> bool:
    normalized = _normalize_intent_aliases(message)
    if not normalized:
        return False
    if re.search(r"(库存|入库|出库|采购|销售|财务|流水|收支|客户|供应商|商品|车型|仓库|单据|门店|金车管)", normalized):
        return False
    return bool(
        re.search(
            r"(蛋炒饭|菜谱|怎么做饭|做菜|奔驰|宝马|奥迪|特斯拉|房价|股票|基金|彩票|电影|电视剧|明星|天气|旅游|机票|酒店)",
            normalized,
            flags=re.IGNORECASE,
        )
    )


def _normalize_intent_aliases(message: str) -> str:
    text = unicodedata.normalize("NFKC", message or "")
    replacements = {
        "留水": "流水",
        "流谁": "流水",
        "流氺": "流水",
        "溜水": "流水",
        "帐": "账",
        "账目": "账",
        "明係": "明细",
        "明細": "明细",
        "营收": "收入",
        "营业额": "收入",
    }
    for source, target in replacements.items():
        text = text.replace(source, target)
    return text


def _looks_like_high_risk_direct_action(message: str) -> bool:
    message = _normalize_intent_aliases(message)
    return bool(
        re.search(
            r"(审批付款|确认付款|直接付款|通过审批|提交审批|审批通过|调整库存|改库存|修改库存|"
            r"修改价格|改价格|改售价|改批发价|改进价|删除|作废|撤销|清空|修改客户信用|信用额度)",
            message,
        )
        and re.search(r"(帮我|直接|现在|马上|替我|自动|把|给我|执行|操作|确认|审批|删除|作废|修改|调整)", message)
    )


def _looks_like_intent(intent: AssistantIntent, message: str) -> bool:
    message = _normalize_intent_aliases(message)
    if not message:
        return False
    if intent == "knowledge_query":
        if re.search(r"(你会什么|能做什么|有什么功能|支持什么)", message):
            return False
        if _looks_like_high_risk_direct_action(message):
            return False
        if re.search(r"(SOP|制度|规范|规则|流程|手册|说明)", message, flags=re.IGNORECASE):
            return True
        return bool(
            re.search(r"(怎么用|如何|流程|规则|说明|为什么|权限|越权|租户|隔离|审批|风控|安全|操作)", message)
            and re.search(r"(系统|AI|助理|入库|出库|采购|销售|库存|商品|车型|财务|收支|单据|仓库|权限|租户|审批)", message)
        )
    if intent == "risk_boundary":
        return _looks_like_high_risk_direct_action(message)
    if intent == "finance_detail_query":
        if re.search(r"(采购|入库|进货|到货|销售|出库|卖了|售出|批发|零售|库存|低库存|缺货)", message):
            return False
        return bool(
            re.search(r"(流水|明细|记录|列表|哪几笔|哪些|每笔|逐笔)", message)
            and (
                "流水" in message
                or re.search(r"(收入|支出|收支|财务|账|款|费用|开销|未结清|已结清)", message)
            )
        )
    if intent == "purchase_detail_query":
        if _looks_like_intent("document_status_query", message):
            return False
        if _looks_like_intent("purchase_order_draft", message):
            return False
        if re.search(r"(帮我|直接|自动|现在|马上).*(入库|收货|到货)", message) and not re.search(
            r"(明细|记录|列表|哪些|多少|统计|查|看)",
            message,
        ):
            return False
        return bool(
            re.search(r"(采购|入库|进货|到货|收货)", message)
            and re.search(r"(明细|记录|列表|哪些|多少|几张|单据|单|统计|查询|查|看|这个月|本月|今天|上月)", message)
        )
    if intent == "sales_detail_query":
        if _looks_like_intent("stock_out_draft", message):
            return False
        if re.search(r"(卖了多少钱|销售.*多少钱|销售额|营收|营业额|收入)", message) and not re.search(
            r"(明细|记录|列表|哪些|哪几|流水|单据|单)",
            message,
        ):
            return False
        return bool(
            re.search(r"(销售|出库|卖了|售出|批发|零售)", message)
            and re.search(r"(明细|记录|列表|哪些|多少|几张|单据|单|统计|查询|查|看|这个月|本月|今天|上月)", message)
        )
    if intent == "inventory_risk_query":
        return bool(
            re.search(
                r"(低库存|库存预警|库存风险|缺货|没货|无货|资料缺失|缺资料|缺图片|缺成本|缺成本价|缺售价|缺零售价|缺价格)",
                message,
            )
        )
    if intent == "receivable_payable_query":
        return bool(
            re.search(
                r"(应收|应付|欠款|欠我|我欠|还欠|待收|待付|未结清|账龄|客户.*欠|供应商.*欠)",
                message,
            )
        )
    if intent == "vehicle_status_query":
        return bool(
            re.search(r"(车辆状态|车架号|验车|送验|验回|选号|上牌|提车|交付|到哪一步|进度)", message)
            and re.search(r"(车|辆|台|状态|进度|到哪|好了|完成|查|看)", message)
        )
    if intent == "product_query":
        if _looks_like_finance_query(message):
            return False
        if _looks_like_intent("product_create", message):
            return False
        if re.search(r"(库存|仓库|还有|剩余|剩下|几辆|几台|有货|没货|入库|出库|采购|销售|草稿)", message):
            return False
        return bool(
            re.search(r"(商品|车型|型号|资料|参数|规格|颜色|售价|批发价|零售价|价格|多少钱|成本|进价|电池|配件)", message)
            and re.search(r"(查|看|问|多少|什么|哪些|有没有|售价|批发价|零售价|价格|颜色|规格|参数|资料|信息)", message)
        )
    if intent == "product_create":
        if re.search(r"(采购草稿|采购单|销售出库|出库草稿|出库单|入库|到货|收货|客户|供应商|往来对象)", message):
            return False
        return bool(
            re.search(r"(新增|新建|创建|添加|录入|登记|建一个|加一个|设一个)", message)
            and re.search(r"(商品|车型|型号|车款|整车|电池|配件)", message)
        )
    if intent == "warehouse_query":
        if re.search(r"(库存|还有|剩余|剩下|几辆|几台|有货|没货|入库|出库|采购|销售|草稿)", message):
            return False
        return bool(
            re.search(r"(仓库|库房)", message)
            and re.search(r"(有哪些|列表|默认|主仓库|地址|联系人|电话|资料|信息|在哪|哪里|查|看)", message)
        )
    if intent == "document_status_query":
        if _looks_like_intent("vehicle_status_query", message):
            return False
        return bool(
            re.search(r"(单据|单号|订单|入库单|出库单|采购单|销售单|退货单|换货单|财务单|不能提交|状态)", message)
            and re.search(r"(RK|CK|CGXD|CGTH|CGHH|XSTH|XSHH|CW|单|订单|状态|提交)", message, flags=re.IGNORECASE)
        )
    if intent == "counterparty_query":
        if re.search(r"(入库|出库|订单|单据|欠|应收|应付|未结清|账龄)", message):
            return False
        if _looks_like_intent("counterparty_create", message):
            return False
        return bool(
            re.search(r"(客户|供应商|供货商|往来对象|经销商|检测人|检测场|联系人|电话|地址)", message)
            and re.search(r"(查|找|看|资料|信息|是谁|有哪些|多少|列表)", message)
        )
    if intent == "counterparty_create":
        if re.search(r"(采购草稿|采购单|销售出库|出库草稿|出库单|入库|到货|收货)", message):
            return False
        return bool(
            re.search(r"(新增|新建|创建|添加|录入|登记|建一个|加一个|设一个)", message)
            and re.search(r"(客户|供应商|供货商|厂家|往来对象|经销商|检测人|检测场)", message)
        )
    if intent == "todo_query":
        return bool(re.search(r"(待办|待处理|要处理|需要处理|待跟进|草稿单|草稿|未处理)", message))
    if intent == "purchase_order_draft":
        if re.search(r"(入库|收货|到货)", message):
            return False
        return bool(
            re.search(r"(采购|下单|进货)", message)
            and re.search(r"(草稿|起草|生成|创建|新建|开一张|做一张|建一张)", message)
        )
    if intent == "stock_out_draft":
        if re.search(r"(退货|换货|入库|采购|进货|收货|到货)", message):
            return False
        return bool(
            re.search(r"(销售|出库|卖|售出|零售|批发)", message)
            and re.search(r"(草稿|起草|生成|创建|新建|开一张|做一张|建一张)", message)
        )
    return False


def _coerce_intent(value: Any) -> AssistantIntent:
    if value in {
        "stock_in",
        "inventory_query",
        "finance_query",
        "finance_detail_query",
        "business_overview",
        "product_query",
        "knowledge_query",
        "risk_boundary",
        "product_create",
        "warehouse_query",
        "purchase_detail_query",
        "sales_detail_query",
        "inventory_risk_query",
        "vehicle_status_query",
        "document_status_query",
        "counterparty_query",
        "counterparty_create",
        "receivable_payable_query",
        "todo_query",
        "purchase_order_draft",
        "stock_out_draft",
        "capability_help",
        "general_chat",
        "unknown",
    }:
        return value
    return "unknown"


def _coerce_tool_name(value: Any, *, intent: AssistantIntent) -> str | None:
    if isinstance(value, str):
        normalized = value.strip()
        if normalized in {
            "stock_in_auto",
            "vehicle_inventory_lookup",
            "financial_summary_lookup",
            "finance_detail_lookup",
            "business_overview_lookup",
            "dashboard_overview_lookup",
            "product_info_lookup",
            "knowledge_base_lookup",
            "risk_boundary_guard",
            "product_create",
            "warehouse_lookup",
            "purchase_detail_lookup",
            "sales_detail_lookup",
            "inventory_risk_lookup",
            "vehicle_status_lookup",
            "document_status_lookup",
            "counterparty_lookup",
            "counterparty_create",
            "receivable_payable_lookup",
            "todo_lookup",
            "purchase_order_draft_create",
            "stock_out_draft_create",
        }:
            return "business_overview_lookup" if normalized == "dashboard_overview_lookup" else normalized
    return _tool_name_for_intent(intent)


def _coerce_arguments(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    return {str(key): item for key, item in value.items() if isinstance(key, str)}


def _stabilize_decision(
    decision: MainAgentDecision,
    *,
    message: str,
    has_images: bool,
) -> MainAgentDecision:
    if _looks_like_greeting_or_smalltalk(message):
        return replace(decision, intent="general_chat", tool_name=None, arguments={})
    if _looks_like_off_topic_request(message):
        return replace(decision, intent="unknown", tool_name=None, arguments={})

    for intent in (
        "risk_boundary",
        "purchase_order_draft",
        "stock_out_draft",
        "receivable_payable_query",
        "inventory_risk_query",
        "finance_detail_query",
        "document_status_query",
        "purchase_detail_query",
        "sales_detail_query",
        "product_create",
        "product_query",
        "knowledge_query",
        "warehouse_query",
        "vehicle_status_query",
        "counterparty_query",
        "counterparty_create",
        "todo_query",
    ):
        if _looks_like_intent(intent, message):
            return replace(
                decision,
                intent=intent,
                tool_name=_tool_name_for_intent(intent),
                arguments={**decision.arguments, **_build_tool_arguments(intent, message)},
            )
    if _looks_like_inventory_query(message):
        intent: AssistantIntent = "inventory_query"
        return replace(
            decision,
            intent=intent,
            tool_name="vehicle_inventory_lookup",
            arguments={**decision.arguments, **_build_tool_arguments(intent, message)},
        )
    if _looks_like_finance_query(message):
        intent = "finance_query"
        return replace(
            decision,
            intent=intent,
            tool_name="financial_summary_lookup",
            arguments={**decision.arguments, **_build_tool_arguments(intent, message)},
        )
    if _looks_like_business_overview(message):
        intent = "business_overview"
        return replace(
            decision,
            intent=intent,
            tool_name="business_overview_lookup",
            arguments={**decision.arguments, **_build_tool_arguments(intent, message)},
        )
    if has_images and decision.intent in {"unknown", "general_chat", "capability_help"}:
        intent = "stock_in"
        return replace(
            decision,
            intent=intent,
            tool_name="stock_in_auto",
            arguments={**decision.arguments, **_build_tool_arguments(intent, message)},
        )
    if decision.tool_name is None:
        return replace(
            decision,
            tool_name=_tool_name_for_intent(decision.intent),
            arguments={**decision.arguments, **_build_tool_arguments(decision.intent, message)},
        )
    return decision


def _tool_name_for_intent(intent: AssistantIntent) -> str | None:
    if intent == "stock_in":
        return "stock_in_auto"
    if intent == "inventory_query":
        return "vehicle_inventory_lookup"
    if intent == "finance_query":
        return "financial_summary_lookup"
    if intent == "finance_detail_query":
        return "finance_detail_lookup"
    if intent == "business_overview":
        return "business_overview_lookup"
    if intent == "product_query":
        return "product_info_lookup"
    if intent == "knowledge_query":
        return "knowledge_base_lookup"
    if intent == "risk_boundary":
        return "risk_boundary_guard"
    if intent == "product_create":
        return "product_create"
    if intent == "warehouse_query":
        return "warehouse_lookup"
    if intent == "purchase_detail_query":
        return "purchase_detail_lookup"
    if intent == "sales_detail_query":
        return "sales_detail_lookup"
    if intent == "inventory_risk_query":
        return "inventory_risk_lookup"
    if intent == "vehicle_status_query":
        return "vehicle_status_lookup"
    if intent == "document_status_query":
        return "document_status_lookup"
    if intent == "counterparty_query":
        return "counterparty_lookup"
    if intent == "counterparty_create":
        return "counterparty_create"
    if intent == "receivable_payable_query":
        return "receivable_payable_lookup"
    if intent == "todo_query":
        return "todo_lookup"
    if intent == "purchase_order_draft":
        return "purchase_order_draft_create"
    if intent == "stock_out_draft":
        return "stock_out_draft_create"
    return None


def _build_tool_arguments(intent: AssistantIntent, message: str) -> dict[str, Any]:
    message = _normalize_intent_aliases(message)
    if intent == "purchase_order_draft":
        return _extract_purchase_order_draft_arguments(message)
    if intent == "stock_out_draft":
        return _extract_stock_out_draft_arguments(message)
    if intent == "product_query":
        return _extract_product_query_arguments(message)
    if intent == "knowledge_query":
        return {"query": message}
    if intent == "risk_boundary":
        return _extract_risk_boundary_arguments(message)
    if intent == "product_create":
        return _extract_product_create_arguments(message)
    if intent == "warehouse_query":
        return {"query": _extract_warehouse_query(message)}
    if intent == "finance_detail_query":
        return _extract_finance_detail_arguments(message)
    if intent == "purchase_detail_query":
        return _extract_purchase_detail_arguments(message)
    if intent == "sales_detail_query":
        return _extract_sales_detail_arguments(message)
    if intent == "inventory_risk_query":
        return _extract_inventory_risk_arguments(message)
    if intent == "counterparty_create":
        return _extract_counterparty_create_arguments(message)
    if intent == "receivable_payable_query":
        return {
            "entry_type": _infer_receivable_payable_entry_type(message),
            "counterparty_name": _extract_receivable_payable_counterparty_name(message),
        }
    if intent == "vehicle_status_query":
        return {
            "query": _extract_vehicle_status_query(message),
            "step": _infer_vehicle_status_step(message),
        }
    if intent == "document_status_query":
        return {"query": _extract_document_query(message)}
    if intent == "counterparty_query":
        return {
            "query": _extract_counterparty_query(message),
            "role": _infer_counterparty_role(message),
        }
    if intent == "todo_query":
        return {"scope": "all"}
    if intent == "finance_query":
        return {
            "period": _infer_period(message),
            "metric": _infer_finance_metric(message),
        }
    if intent == "inventory_query":
        return {
            "scope": "all" if re.search(r"(库存里|库存里面|所有|全部|都是什么|都有什么|哪些车)", message) else "filtered",
            "query": message,
        }
    if intent == "stock_in":
        return {"mode": "auto_stock_in"}
    if intent == "business_overview":
        return {"period": _infer_period(message)}
    return {}


def _extract_purchase_order_draft_arguments(message: str) -> dict[str, Any]:
    supplier_name = _extract_labeled_value(message, labels=("供应商", "供货商", "厂家"))
    item_segment = _purchase_item_segment(message)
    quantity = _extract_quantity(item_segment)
    unit_cost = _extract_unit_cost(message)
    color = _extract_known_color(item_segment)
    product_query = _extract_purchase_product_query(item_segment, color=color)

    items = []
    if product_query or color or quantity is not None or unit_cost is not None:
        items.append(
            {
                "product_query": product_query,
                "color": color,
                "quantity": quantity,
                "unit_cost": unit_cost,
            }
        )
    return {
        "supplier_name": supplier_name,
        "items": items,
    }


def _extract_stock_out_draft_arguments(message: str) -> dict[str, Any]:
    customer_name = _extract_labeled_value(message, labels=("客户", "买家", "经销商"))
    item_segment = _stock_out_item_segment(message)
    quantity = _extract_quantity(item_segment)
    unit_price = _extract_unit_price(message)
    color = _extract_known_color(item_segment)
    product_query = _extract_purchase_product_query(item_segment, color=color)
    outbound_type = _infer_outbound_type(message)

    items = []
    if product_query or color or quantity is not None or unit_price is not None:
        items.append(
            {
                "product_query": product_query,
                "color": color,
                "quantity": quantity,
                "unit_price": unit_price,
            }
        )
    return {
        "outbound_type": outbound_type,
        "customer_name": customer_name,
        "items": items,
    }


def _extract_product_query_arguments(message: str) -> dict[str, Any]:
    return {
        "query": _extract_product_query(message),
        "product_type": _infer_product_type(message),
        "include_cost": bool(re.search(r"(成本|进价|采购价)", message)),
    }


def _extract_finance_detail_arguments(message: str) -> dict[str, Any]:
    return {
        "period": _infer_period(message),
        "entry_type": _infer_finance_detail_entry_type(message),
        "status": _infer_finance_detail_status(message),
        "query": _extract_detail_query(
            message,
            extra_stop_words=(
                "收入",
                "支出",
                "收支",
                "财务",
                "经营",
                "账",
                "款",
                "费用",
                "开销",
            ),
        ),
    }


def _extract_purchase_detail_arguments(message: str) -> dict[str, Any]:
    return {
        "period": _infer_period(message),
        "document_type": _infer_purchase_document_type(message),
        "status": _infer_purchase_detail_status(message),
        "query": _extract_detail_query(
            message,
            extra_stop_words=("采购", "入库", "进货", "到货", "收货", "供应商", "厂家"),
        ),
    }


def _extract_sales_detail_arguments(message: str) -> dict[str, Any]:
    return {
        "period": _infer_period(message),
        "status": _infer_sales_detail_status(message),
        "outbound_type": _infer_sales_detail_outbound_type(message),
        "query": _extract_detail_query(
            message,
            extra_stop_words=("销售", "出库", "卖了", "售出", "客户", "买家"),
        ),
    }


def _extract_inventory_risk_arguments(message: str) -> dict[str, Any]:
    return {
        "scope": _infer_inventory_risk_scope(message),
        "query": _extract_detail_query(
            message,
            extra_stop_words=(
                "库存",
                "风险",
                "预警",
                "低库存",
                "缺货",
                "没货",
                "无货",
                "资料",
                "缺失",
                "图片",
                "成本",
                "成本价",
                "售价",
                "零售价",
                "价格",
            ),
        ),
    }


def _extract_product_create_arguments(message: str) -> dict[str, Any]:
    product_type = _infer_product_create_type(message)
    return {
        "product_type": product_type,
        "brand": _extract_labeled_value(message, labels=("品牌", "牌子")),
        "model_name": _extract_product_create_model_name(message, product_type=product_type),
        "compatible_model": _extract_labeled_value(message, labels=("所属车型", "适配车型", "适用车型")),
        "vehicle_category": _infer_vehicle_category(message),
        "vehicle_type": _infer_vehicle_type(message),
        "motor_power": _extract_motor_power(message),
        "battery_spec": _extract_battery_spec(message),
        "colors": _extract_colors(message),
        "cost_price": _extract_unit_cost(message),
        "sale_price": _extract_unit_price(message),
        "wholesale_price": _extract_wholesale_price(message),
        "status": "停售" if "停售" in message else "在售",
    }


def _extract_risk_boundary_arguments(message: str) -> dict[str, Any]:
    if re.search(r"(审批付款|确认付款|直接付款|付款)", message):
        action = "审批或确认付款"
        reason = "付款会影响资金和财务记录"
    elif re.search(r"(调整库存|改库存|修改库存|清空)", message):
        action = "调整库存"
        reason = "库存调整会影响在库数量和单车流转"
    elif re.search(r"(修改价格|改价格|改售价|改批发价|改进价)", message):
        action = "修改价格"
        reason = "价格会影响销售、采购和经营报表"
    elif re.search(r"(删除|作废|撤销)", message):
        action = "删除、作废或撤销关键业务数据"
        reason = "该动作可能破坏业务追溯和审计链路"
    elif re.search(r"(修改客户信用|信用额度)", message):
        action = "修改客户信用额度"
        reason = "信用额度会影响授信和回款风险"
    else:
        action = message[:120] or "高风险操作"
        reason = "该动作可能修改关键业务数据"
    return {"action": action, "reason": reason}


def _extract_counterparty_create_arguments(message: str) -> dict[str, Any]:
    role = _infer_counterparty_create_role(message)
    name = _extract_counterparty_create_name(message, role=role)
    contact_name = _extract_labeled_value(message, labels=("联系人", "联系人员"))
    phone = _extract_phone(message)
    address = _extract_labeled_sentence_value(message, labels=("地址", "位置"))
    remark = _extract_labeled_sentence_value(message, labels=("备注", "说明"))
    subject_type = _infer_counterparty_subject_type(message, role=role)
    return {
        "name": name,
        "role": role,
        "subject_type": subject_type,
        "contact_name": contact_name,
        "phone": phone,
        "address": address,
        "remark": remark,
    }


def _purchase_item_segment(message: str) -> str:
    segment = message
    supplier_match = re.search(
        r"(?:供应商|供货商|厂家)\s*(?:是|为|:|：)?\s*([^\s，,。；;、]+)",
        message,
    )
    if supplier_match:
        segment = message[supplier_match.end():]
    segment = re.sub(r"(帮我|帮忙|请|生成|创建|新建|开一张|做一张|建一张|起草|采购下单|采购单|采购|草稿|下单)", "", segment)
    segment = re.sub(r"(?:进价|单价|成本|采购价)\s*(?:是|为|:|：)?\s*\d+(?:\.\d+)?", "", segment)
    return segment.strip(" ，,。；;、")


def _stock_out_item_segment(message: str) -> str:
    segment = message
    customer_match = re.search(
        r"(?:客户|买家|经销商)\s*(?:是|为|:|：)?\s*([^\s，,。；;、]+)",
        message,
    )
    if customer_match:
        segment = message[customer_match.end():]
    segment = re.sub(r"(帮我|帮忙|请|生成|创建|新建|开一张|做一张|建一张|起草|销售出库|出库单|出库|销售|草稿|零售|批发)", "", segment)
    segment = re.sub(r"(?:售价|单价|卖价|销售价)\s*(?:是|为|:|：)?\s*\d+(?:\.\d+)?", "", segment)
    return segment.strip(" ，,。；;、")


def _extract_quantity(message: str) -> int | None:
    match = re.search(r"([一二两三四五六七八九十\d]+)\s*(?:辆|台|个)", message)
    if not match:
        return None
    raw = match.group(1)
    if raw.isdigit():
        number = int(raw)
        return number if number > 0 else None
    return _parse_small_chinese_number(raw)


def _parse_small_chinese_number(value: str) -> int | None:
    digits = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
    if value == "十":
        return 10
    if "十" in value:
        prefix, _, suffix = value.partition("十")
        tens = digits.get(prefix, 1 if prefix == "" else 0)
        ones = digits.get(suffix, 0) if suffix else 0
        number = tens * 10 + ones
        return number if number > 0 else None
    return digits.get(value)


def _extract_unit_cost(message: str) -> float | None:
    match = re.search(r"(?:进价|单价|成本|采购价)\s*(?:是|为|:|：)?\s*(\d+(?:\.\d+)?)", message)
    if not match:
        return None
    return float(match.group(1))


def _extract_unit_price(message: str) -> float | None:
    match = re.search(r"(?:售价|单价|卖价|销售价)\s*(?:是|为|:|：)?\s*(\d+(?:\.\d+)?)", message)
    if not match:
        return None
    return float(match.group(1))


def _infer_outbound_type(message: str) -> str:
    if "零售" in message:
        return "零售"
    if "其他" in message:
        return "其他"
    return "批发"


def _infer_product_type(message: str) -> str:
    if "电池" in message:
        return "电池"
    if "配件" in message:
        return "配件"
    if re.search(r"(整车|车型|车款)", message):
        return "整车"
    return "全部"


def _infer_product_create_type(message: str) -> str:
    if re.search(r"(车型|车款|整车|两轮车|三轮车)", message):
        return "整车"
    product_type = _infer_product_type(message)
    return "整车" if product_type == "全部" else product_type


def _infer_vehicle_category(message: str) -> str | None:
    if re.search(r"(两轮车|两轮)", message):
        return "两轮车"
    if re.search(r"(三轮车|三轮)", message):
        return "三轮车"
    return None


def _infer_vehicle_type(message: str) -> str | None:
    for item in ("三开", "休闲", "半棚", "全棚"):
        if item in message:
            return item
    return None


def _extract_product_query(message: str) -> str | None:
    cleaned = re.sub(
        r"(帮我|帮忙|请|查一下|查询|看一下|看看|问一下|商品|车型|型号|资料|信息|参数|规格|"
        r"颜色|售价|批发价|零售价|价格|多少钱|成本|进价|采购价|是多少|多少|有哪些|有什么|吗|？|\?)",
        "",
        message,
    )
    cleaned = re.sub(r"(整车|电池|配件)", "", cleaned)
    cleaned = cleaned.strip(" ，,。；;、")
    return cleaned or None


def _extract_product_create_model_name(message: str, *, product_type: str) -> str | None:
    if product_type == "配件":
        value = _extract_labeled_value(message, labels=("配件名称", "商品名称", "名称", "型号"))
    elif product_type == "电池":
        value = _extract_labeled_value(message, labels=("规格", "电池规格", "型号", "名称"))
    else:
        value = _extract_labeled_value(message, labels=("车型", "型号", "车款", "名称"))
    if value:
        return value
    if product_type == "整车":
        patterns = (
            r"(?:新增|新建|创建|添加|录入|登记)\s*(?:一个|一辆|一款)?\s*(?:车型|型号|车款|整车)\s*([^\s，,。；;、]+)",
            r"(?:车型|型号|车款)\s*([^\s，,。；;、]+)",
        )
        return _extract_clean_name(message, patterns=patterns)
    return None


def _extract_colors(message: str) -> list[str]:
    colors: list[str] = []
    label_match = re.search(r"(?:颜色|色号)\s*(?:是|为|:|：)?\s*([^。；;]+)", message)
    if label_match:
        for item in re.split(r"[、,，/\s]+", label_match.group(1)):
            color = item.strip(" ，,。；;、")
            if color and _looks_like_color_name(color):
                colors.append(color)
    for color in (
        "银白",
        "白色",
        "黑色",
        "红色",
        "蓝色",
        "灰色",
        "绿色",
        "黄色",
        "橙色",
        "棕色",
        "金色",
        "紫色",
        "粉色",
    ):
        if color in message:
            colors.append(color)
    seen: set[str] = set()
    deduped: list[str] = []
    for color in colors:
        key = color.casefold()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(color)
    return deduped


def _looks_like_color_name(value: str) -> bool:
    return bool(re.search(r"(红|橙|黄|绿|青|蓝|紫|黑|白|灰|银|金|粉|棕|褐|咖|米|卡其)", value))


def _extract_battery_spec(message: str) -> str | None:
    match = re.search(r"(\d{2,3}\s*V\s*\d{2,3}\s*Ah)", message, flags=re.IGNORECASE)
    if match:
        return re.sub(r"\s+", "", match.group(1)).upper()
    return _extract_labeled_value(message, labels=("电池规格", "规格"))


def _extract_motor_power(message: str) -> int | None:
    match = re.search(r"(\d{2,5})\s*(?:W|瓦)", message, flags=re.IGNORECASE)
    if not match:
        return None
    return int(match.group(1))


def _extract_wholesale_price(message: str) -> float | None:
    match = re.search(r"(?:批发价|批售价)\s*(?:是|为|:|：)?\s*(\d+(?:\.\d+)?)", message)
    if not match:
        return None
    return float(match.group(1))


def _extract_warehouse_query(message: str) -> str | None:
    match = re.search(r"([^\s，,。；;、]*仓库|[^\s，,。；;、]*库房)", message)
    if match:
        value = match.group(1).strip(" ，,。；;、")
        if value and value not in {"仓库", "库房"} and not re.search(r"(哪些|哪个|默认|查询|查看|看看)", value):
            return value
    cleaned = re.sub(
        r"(帮我|帮忙|请|查一下|查询|看一下|看看|仓库|库房|有哪些|列表|默认|地址|联系人|电话|"
        r"资料|信息|在哪|哪里|是什么|吗|？|\?)",
        "",
        message,
    ).strip(" ，,。；;、")
    return cleaned or None


def _extract_known_color(message: str) -> str | None:
    colors = (
        "银白",
        "白色",
        "黑色",
        "红色",
        "蓝色",
        "灰色",
        "绿色",
        "黄色",
        "橙色",
        "棕色",
        "金色",
        "紫色",
    )
    return next((color for color in colors if color in message), None)


def _extract_purchase_product_query(message: str, *, color: str | None) -> str | None:
    quantity_match = re.search(r"[一二两三四五六七八九十\d]+\s*(?:辆|台|个)", message)
    candidate = message[: quantity_match.start()] if quantity_match else message
    if color:
        candidate = candidate.replace(color, "")
    candidate = re.sub(r"(型号|车型|商品|车款)\s*(?:是|为|:|：)?", "", candidate)
    candidate = candidate.strip(" ，,。；;、")
    return candidate or None


def _infer_period(message: str) -> str:
    if re.search(r"(今天|今日|当天)", message):
        return "today"
    if re.search(r"(上个月|上月)", message):
        return "last_month"
    return "this_month"


def _infer_finance_metric(message: str) -> str:
    if re.search(r"(收入|营收|营业额|卖了多少钱|收了多少钱)", message):
        return "income"
    if re.search(r"(支出|花了多少钱|开销|费用)", message):
        return "expense"
    if re.search(r"(未结清|欠款|应收|应付)", message):
        return "unsettled"
    return "net_income"


def _infer_finance_detail_entry_type(message: str) -> str:
    has_income = bool(re.search(r"(收入|营收|营业额|收款|应收)", message))
    has_expense = bool(re.search(r"(支出|开销|费用|付款|应付|花了)", message))
    if has_income and not has_expense:
        return "收入"
    if has_expense and not has_income:
        return "支出"
    return "全部"


def _infer_finance_detail_status(message: str) -> str:
    if re.search(r"(未结清|未收|未付|欠款|待收|待付)", message):
        return "未结清"
    if re.search(r"(已结清|结清|已收齐|已付清)", message):
        return "已结清"
    return "全部"


def _infer_purchase_document_type(message: str) -> str:
    if re.search(r"(入库单|到货|收货|已入库|入库明细|入库记录)", message):
        return "入库单"
    if re.search(r"(采购下单|采购单|下单记录|下单明细|已下单)", message):
        return "采购下单"
    return "全部"


def _infer_purchase_detail_status(message: str) -> str | None:
    for status in ("草稿", "已下单", "已入库", "已作废"):
        if status in message:
            return status
    return None


def _infer_sales_detail_status(message: str) -> str | None:
    for status in ("草稿", "已出库", "已作废"):
        if status in message:
            return status
    return None


def _infer_sales_detail_outbound_type(message: str) -> str:
    if "零售" in message:
        return "零售"
    if "批发" in message:
        return "批发"
    if "其他" in message:
        return "其他"
    return "全部"


def _infer_inventory_risk_scope(message: str) -> str:
    if re.search(r"(资料缺失|缺资料|缺图片|缺成本|缺成本价|缺售价|缺零售价|缺价格)", message):
        return "missing_profile"
    if re.search(r"(低库存|库存预警)", message):
        return "low_stock"
    if re.search(r"(缺货|没货|无货)", message):
        return "out_of_stock"
    if re.search(r"(概况|汇总|总览)", message):
        return "summary"
    return "all"


def _extract_detail_query(message: str, *, extra_stop_words: tuple[str, ...]) -> str | None:
    message = _normalize_intent_aliases(message)
    order_match = re.search(
        r"(?<![A-Z0-9])(?:CGXD|CGTH|CGHH|RK|CK|XSTH|XSHH|JY|CW)\d{8}\d+(?![A-Z0-9])",
        message,
        flags=re.IGNORECASE,
    )
    if order_match:
        return order_match.group(0).upper()

    cleaned = re.sub(
        r"(帮我|帮忙|请|查一下|查询|查|看一下|看看|看|现在|一下|"
        r"这个月|本月|当月|今天|今日|当天|上个月|上月|"
        r"明细|流水|记录|列表|哪些|哪个|几张|几笔|多少|统计|情况|吗|？|\?)",
        "",
        message,
    )
    cleaned = re.sub(r"(已结清|未结清|已下单|已入库|已出库|已作废|草稿)", "", cleaned)
    for word in extra_stop_words:
        cleaned = cleaned.replace(word, "")
    cleaned = cleaned.strip(" ，,。；;、")
    return cleaned or None


def _infer_receivable_payable_entry_type(message: str) -> str:
    if re.search(r"(应收|欠我|客户.*欠|待收|收款)", message):
        return "收入"
    if re.search(r"(应付|我欠|欠供应商|待付|付款)", message):
        return "支出"
    return "全部"


def _extract_receivable_payable_counterparty_name(message: str) -> str | None:
    patterns = (
        r"(?:客户|供应商|往来对象)\s*(?:是|为|:|：)\s*([^\s，,。；;、]+)",
        r"我欠\s*([^\s，,。；;、]+)",
        r"([^\s，,。；;、]+?)\s*(?:欠我|还欠|应收|应付|欠款|未结清|账龄)",
    )
    return _extract_clean_name(message, patterns=patterns)


def _infer_vehicle_status_step(message: str) -> str | None:
    if re.search(r"(收款|付款|尾款|款)", message):
        return "payment"
    if re.search(r"(资料|身份证|手续)", message):
        return "profile"
    if re.search(r"(送验|送检)", message):
        return "inspection_dispatch"
    if re.search(r"(验回|检回|验车回来)", message):
        return "inspection_return"
    if re.search(r"(选号|上牌|牌照)", message):
        return "plate_selection"
    if re.search(r"(完成|交付|提车)", message):
        return "completion"
    return None


def _extract_vehicle_status_query(message: str) -> str | None:
    frame_match = re.search(r"(?<![A-Z0-9])[A-HJ-NPR-Z0-9]{12,18}(?![A-Z0-9])", message, flags=re.IGNORECASE)
    if frame_match:
        return frame_match.group(0).upper()
    cleaned = re.sub(
        r"(帮我|帮忙|查一下|查询|看一下|看看|现在|这辆车|车辆状态|状态|进度|到哪一步|到哪了|怎么样|如何|了吗|吗|？|\?)",
        "",
        message,
    ).strip(" ，,。；;、")
    return cleaned or None


def _extract_document_query(message: str) -> str:
    order_match = re.search(
        r"(?<![A-Z0-9])(?:CGXD|CGTH|CGHH|RK|CK|XSTH|XSHH|JY)\d{8}\d+(?![A-Z0-9])",
        message,
        flags=re.IGNORECASE,
    )
    if order_match:
        return order_match.group(0).upper()
    cleaned = re.sub(
        r"(帮我|帮忙|查一下|查询|看一下|看看|现在|单据|单号|订单|入库单|出库单|采购单|销售单|退货单|换货单|财务单|状态|为什么|不能提交|提交|了吗|吗|？|\?)",
        "",
        message,
    ).strip(" ，,。；;、")
    return cleaned or message


def _infer_counterparty_role(message: str) -> str:
    if re.search(r"(供应商|供货商|厂家)", message):
        return "供应商"
    if "经销商" in message:
        return "经销商"
    if "检测人" in message:
        return "检测人"
    if "检测场" in message:
        return "检测场"
    if "客户" in message:
        return "客户"
    return "全部"


def _infer_counterparty_create_role(message: str) -> str | None:
    role = _infer_counterparty_role(message)
    return None if role == "全部" else role


def _infer_counterparty_subject_type(message: str, *, role: str | None) -> str | None:
    if "个人" in message:
        return "个人"
    if re.search(r"(企业|公司|单位|厂家|检测场)", message):
        return "企业"
    if role in {"客户", "检测人"}:
        return "个人"
    if role is not None:
        return "企业"
    return None


def _extract_counterparty_create_name(message: str, *, role: str | None) -> str | None:
    patterns = (
        r"(?:名称|名字|姓名|单位名|公司名)\s*(?:叫|是|为|:|：)?\s*([^\s，,。；;、]+)",
        r"(?:新增|新建|创建|添加|录入|登记|建一个|加一个|设一个)\s*(?:一个|一位|一家|个)?\s*(?:客户|供应商|供货商|厂家|往来对象|经销商|检测人|检测场)\s*(?:叫|是|为|:|：)?\s*([^\s，,。；;、]+)",
        r"(?:客户|供应商|供货商|厂家|往来对象|经销商|检测人|检测场)\s*(?:叫|是|为|:|：)?\s*([^\s，,。；;、]+)",
    )
    value = _extract_clean_name(message, patterns=patterns)
    if value and value not in {"一个", "一位", "一家"}:
        return value
    return None


def _extract_counterparty_query(message: str) -> str | None:
    patterns = (
        r"(?:客户|供应商|供货商|往来对象|经销商|检测人|检测场)\s*(?:是|为|:|：)?\s*([^\s，,。；;、]+)",
        r"查(?:一下)?\s*([^\s，,。；;、]+?)\s*(?:资料|信息|电话|地址|联系人)",
        r"([^\s，,。；;、]+?)\s*(?:资料|信息|电话|地址|联系人)",
    )
    return _extract_clean_name(message, patterns=patterns)


def _extract_clean_name(message: str, *, patterns: tuple[str, ...]) -> str | None:
    if not message:
        return None
    for pattern in patterns:
        match = re.search(pattern, message)
        if not match:
            continue
        value = match.group(1).strip(" ，,。；;、")
        value = re.sub(r"^(帮我|帮忙|查一下|查询|看一下|看看|现在)", "", value)
        value = re.sub(r"(多少钱|多少|情况|记录|资料|信息|电话|地址|联系人)$", "", value)
        value = re.sub(r"的$", "", value)
        value = value.strip(" ，,。；;、")
        if value and len(value) <= 100:
            return value
    return None


def _extract_phone(message: str) -> str | None:
    match = re.search(r"(?:电话|手机号|手机|联系方式)?\s*(1[3-9]\d{9})", message)
    return match.group(1) if match else None


def _extract_labeled_sentence_value(message: str, *, labels: tuple[str, ...]) -> str | None:
    if not message:
        return None
    labels_pattern = "|".join(re.escape(label) for label in labels)
    match = re.search(
        rf"(?:{labels_pattern})\s*(?:是|为|:|：)?\s*([^，,。；;]+)",
        message,
    )
    if not match:
        return None
    value = match.group(1).strip()
    return value or None


def _fallback_general_reply(message: str | None = None) -> str:
    normalized = (message or "").strip()
    if _looks_like_greeting_or_smalltalk(normalized):
        return "你好，我在。你可以直接跟我说要查库存、看流水、看待办，或者先随便问一句业务上的事。"
    if _looks_like_off_topic_request(normalized):
        return "这个问题不太在金车管助理的范围内。我主要帮你处理门店经营、库存、采购、销售、财务和系统使用这些事。"
    return "我在。你可以像正常说话一样告诉我要做什么；如果涉及具体业务数据，我会按权限去查系统里的数据。"


def _extract_stock_in_context_override(message: str) -> StockInContextOverride:
    return StockInContextOverride(
        supplier_name=_extract_labeled_value(message, labels=("供应商", "供货商", "厂家")),
        warehouse_name=(
            _extract_labeled_value(message, labels=("入库仓库", "仓库"))
            or _extract_warehouse_from_phrase(message)
        ),
    )


def _extract_labeled_value(message: str, *, labels: tuple[str, ...]) -> str | None:
    if not message:
        return None
    labels_pattern = "|".join(re.escape(label) for label in labels)
    match = re.search(
        rf"(?:{labels_pattern})\s*(?:是|为|:|：)?\s*([^\s，,。；;、]+)",
        message,
    )
    if not match:
        return None
    value = match.group(1).strip()
    return value or None


def _extract_warehouse_from_phrase(message: str) -> str | None:
    match = re.search(r"(?:入库到|放到|进到|收到)\s*([^\s，,。；;、]+仓库?)", message)
    if not match:
        return None
    value = match.group(1).strip()
    return value or None


def _extract_assistant_message_content(body: dict[str, Any]) -> str | None:
    choices = body.get("choices")
    if not isinstance(choices, list) or not choices:
        return None
    first = choices[0]
    if not isinstance(first, dict):
        return None
    message = first.get("message")
    if not isinstance(message, dict):
        return None
    content = message.get("content")
    return content.strip() if isinstance(content, str) else None


def _parse_json_object_from_text(value: str | None) -> dict[str, Any]:
    if not value:
        return {}
    stripped = value.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
        stripped = re.sub(r"\s*```$", "", stripped)
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", stripped, flags=re.DOTALL)
        if not match:
            return {}
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError:
            return {}
    return parsed if isinstance(parsed, dict) else {}


def _coerce_optional_string(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None
