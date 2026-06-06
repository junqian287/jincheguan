import json
import logging
import re
import uuid
from dataclasses import dataclass, field
from typing import Any, get_args

import httpx
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assistant.application.business_overview_agent_service import BusinessOverviewAgentService
from app.modules.assistant.application.capability_registry import format_capability_help
from app.modules.assistant.application.context_layer import AssistantRuntimeContext, build_runtime_context
from app.modules.assistant.application.finance_query_agent_service import FinanceQueryAgentService
from app.modules.assistant.application.inventory_query_agent_service import InventoryQueryAgentService
from app.modules.assistant.application.memory_service import AssistantConversationTurn, AssistantMemoryService
from app.modules.assistant.application.prompt_registry import (
    ASSISTANT_GENERAL_REPLY_PROMPT_VERSION,
    ASSISTANT_MAIN_AGENT_PROMPT_VERSION,
    ASSISTANT_PRODUCT_GOAL_PROMPT,
    ASSISTANT_TOOL_SCHEMA_VERSION,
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
    assistant_tool_specs_for_modules,
    build_assistant_tool_registry,
)
from app.modules.assistant.contracts.main_agent import (
    AssistantAgentTraceStep,
    AssistantIntent,
    AssistantMainMessageOut,
    AssistantPageContext,
)
from app.modules.admin.application.company_settings_service import get_effective_assistant_model_config
from app.modules.admin.application.platform_service import PlatformService
from app.modules.audit.application.audit_log_service import log_audit_event
from app.modules.catalog.domain.color_group import ColorGroup
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.finance.domain.account import Account
from app.modules.finance.domain.finance import FinancialRecord
from app.modules.identity.domain.user import User
from app.modules.inventory.domain.warehouse import Warehouse
from app.modules.partners.domain.counterparty import Counterparty
from app.modules.procurement.domain.purchase_exchange import PurchaseExchangeOrder
from app.modules.procurement.domain.purchase_order import PurchaseOrder
from app.modules.procurement.domain.purchase_return import PurchaseReturnOrder
from app.modules.procurement.domain.stock_in import StockInOrder
from app.modules.sales.domain.sales_exchange import SalesExchangeOrder
from app.modules.sales.domain.sales_return import SalesReturnOrder
from app.modules.sales.domain.stock_out import StockOutOrder
from app.shared.config.settings import settings
from app.shared.llm import (
    AssistantModelConfig,
    anthropic_messages_endpoint,
    assistant_provider_chat_extra_body,
    chat_completions_endpoint,
    format_assistant_provider_http_error,
)

logger = logging.getLogger(__name__)

MAIN_AGENT_UNAVAILABLE_MESSAGE = "AI 助手暂时不能用，请检查大模型 API Key 和模型配置后再试。"
ASSISTANT_OFF_TOPIC_BOUNDARY_MESSAGE = (
    "我是金车管的 AI 助手，主要帮助你处理电动车门店经营相关事务。"
    "这个问题不属于我的业务范围。"
)
ASSISTANT_UNSUPPORTED_BUSINESS_MESSAGE = (
    "目前系统还不支持这个功能。"
    "我是金车管的 AI 助手，可以帮你处理已接入的电动车门店经营事务，"
    "例如商品、库存、采购、销售、客户、财务、单据和报表。"
    "我可以先帮你记录这个需求，或者按现有功能提供可行的替代处理方式。"
)
ASSISTANT_UNSUPPORTED_TRADE_IN_MESSAGE = (
    "目前系统还不支持一体化的以旧换新业务处理。"
    "我可以按现有销售、销售退货/换货、财务收支流程帮你拆分处理，"
    "但需要你确认具体业务口径。"
)
ASSISTANT_UNSUPPORTED_AFTER_SALES_WORK_ORDER_MESSAGE = (
    "目前系统还不支持在 AI 对话里创建、预约或派发售后维修/保养工单。"
    "我可以帮你查询客户、销售记录，或者按现有财务功能记录售后相关费用。"
)
ASSISTANT_UNSUPPORTED_FINANCING_INSURANCE_MESSAGE = (
    "目前系统还不支持在 AI 对话里办理分期、贷款、按揭或保险业务。"
    "我可以帮你记录客户需求、查询客户和销售记录，或者按现有财务功能记录相关收支。"
)
ASSISTANT_UNSUPPORTED_INVOICE_MESSAGE = (
    "目前系统还不支持在 AI 对话里开具、查询、作废或管理发票。"
    "我可以帮你查询销售单、客户资料和收款记录，或按现有财务功能记录相关收支。"
)
ASSISTANT_UNSUPPORTED_MARKETING_MEMBERSHIP_MESSAGE = (
    "目前系统还不支持在 AI 对话里创建或管理会员积分、优惠券、储值卡或营销活动。"
    "我可以帮你查询客户资料、销售记录，或者按现有财务功能记录营销相关费用。"
)
ASSISTANT_UNSUPPORTED_CUSTOMER_MESSAGING_MESSAGE = (
    "目前系统还不支持在 AI 对话里发送短信、微信消息、群发通知或创建客户回访任务。"
    "我可以帮你查询客户资料、销售记录，或者把需要跟进的内容整理成文字供你手动处理。"
)
ASSISTANT_RISK_BOUNDARY_MESSAGE_TEMPLATE = (
    "{action} 属于高风险操作，AI 助手不会直接执行。"
    "请到对应业务页面按权限、确认或审批流程处理。"
)
ASSISTANT_UNSUPPORTED_FILE_MANAGEMENT_MESSAGE = (
    "目前系统还不支持在 AI 对话里上传、查询、整理或删除普通文件/附件。"
    "我可以帮你查询车辆图片、头像、财务附件、往来对象附件的上传格式、大小限制和当前账号权限；"
    "普通附件需要在对应业务资料或单据页面中上传和管理。"
)
NO_TOOL_INTENTS: set[AssistantIntent] = {"capability_help", "general_chat", "unknown"}
ALLOWED_ASSISTANT_INTENTS = set(get_args(AssistantIntent))

_LOCAL_FAST_PATH_EXACT_REPLIES: dict[str, str] = {
    "你好": "你好，我是金车管 AI 助手。你可以直接告诉我要处理的门店业务。",
    "您好": "您好，我是金车管 AI 助手。你可以直接告诉我要处理的门店业务。",
    "在吗": "在的，你直接说要查或处理的电动车门店业务就行。",
    "谢谢": "不客气。",
    "感谢": "不客气。",
    "辛苦了": "不辛苦，有需要直接告诉我。",
    "你是谁": "我是金车管 AI 助手，帮你处理电动车门店的商品、库存、采购、销售、客户和财务等事务。",
}
_LOCAL_FAST_PATH_PUNCTUATION_RE = re.compile(r"[\s！？?!。,.，、~～]+")
_LOCAL_GREETING_RE = re.compile(r"^(你好|您好|哈喽|hello|hi|嗨|早上好|下午好|晚上好)(呀|啊|呢|哈)?$", re.IGNORECASE)
_LOCAL_THANKS_RE = re.compile(r"^(谢谢|感谢|谢了|多谢|辛苦了)(你|啦|哈|啊|呀)?$")
_LOCAL_PRESENCE_RE = re.compile(r"^(在吗|在不在|有人吗|能听到吗)(你|呢|呀|啊)?$")
_LOCAL_IDENTITY_RE = re.compile(r"^(你是谁|你是哪个|你是什么|你是.*助手)$")

ASSISTANT_MODULES: tuple[str, ...] = (
    "inventory",
    "product",
    "purchase",
    "sales",
    "finance",
    "counterparty",
    "warehouse",
    "admin",
    "document",
    "knowledge",
)
ASSISTANT_MODULE_DESCRIPTIONS: dict[str, str] = {
    "inventory": "库存查询、库存风险、单车调拨、盘点、车辆状态、验车和上牌。",
    "product": "商品/车型资料、品牌、价格、颜色组和车型分类顺序。",
    "purchase": "采购下单、文字/拍照入库、采购退货、采购换货和到货标记。",
    "sales": "销售出库、批发/零售、销售退货、销售换货和销售明细。",
    "finance": "收入、支出、流水、应收应付、对账单、资金账户、收付款和结清。",
    "counterparty": "客户、供应商、经销商、检测人、检测场等往来对象资料。",
    "warehouse": "仓库列表、默认仓库、仓库联系人、地址和仓库资料维护。",
    "admin": "后台账号、权限、平台公司、个人资料、导航、经营参数、审计和待办。",
    "document": "采购/销售/财务单据列表、单据状态、草稿删除和附件上传规则。",
    "knowledge": "金车管使用方法、系统知识、AI 知识库规则和 SOP。",
}


@dataclass(frozen=True)
class MainAgentDecision:
    intent: AssistantIntent
    summary: str
    model: str | None
    tool_name: str | None = None
    arguments: dict[str, Any] = field(default_factory=dict)
    model_unavailable: bool = False
    error_summary: str | None = None


@dataclass(frozen=True)
class StockInContextOverride:
    supplier_name: str | None
    warehouse_name: str | None


@dataclass(frozen=True)
class AssistantModuleRoute:
    primary: str
    modules: tuple[str, ...]
    reason: str


@dataclass(frozen=True)
class ProductContextTarget:
    query: str
    product_type: str


@dataclass(frozen=True)
class ColorGroupContextTarget:
    query: str
    lookup_brand: str | None


class MainAgentDecisionContractError(RuntimeError):
    pass


class MainAgentModelUnavailableError(RuntimeError):
    def __init__(self, summary: str) -> None:
        super().__init__(summary)
        self.summary = summary


RESUMABLE_TOOL_INTENTS: set[AssistantIntent] = {
    "stock_in",
    "inventory_unit_transfer",
    "inventory_stocktake",
    "product_create",
    "product_update",
    "product_delete",
    "vehicle_type_order_update",
    "color_group_create",
    "color_group_update",
    "color_group_delete",
    "counterparty_create",
    "counterparty_update",
    "counterparty_delete",
    "financial_record_create",
    "financial_record_update",
    "financial_record_delete",
    "financial_record_pay",
    "vehicle_inspection_task_create",
    "vehicle_inspection_cancel",
    "vehicle_inspection_result_update",
    "vehicle_inspection_result_revert",
    "vehicle_owner_bind",
    "vehicle_plate_update",
    "vehicle_plate_schedule_update",
    "vehicle_plate_revert",
    "document_draft_delete",
    "account_create",
    "account_update",
    "account_adjust",
    "warehouse_create",
    "warehouse_update",
    "warehouse_delete",
    "business_settings_update",
    "profile_update",
    "profile_password_update",
    "admin_user_create",
    "admin_user_update",
    "admin_user_password_reset",
    "admin_user_permission_update",
    "platform_company_create",
    "platform_company_update",
    "platform_company_admin_password_reset",
    "navigation_order_update",
    "purchase_order_draft",
    "purchase_order_draft_update",
    "purchase_order_confirm",
    "stock_in_draft",
    "stock_in_draft_update",
    "stock_in_confirm",
    "purchase_order_mark_inbound",
    "purchase_return_draft",
    "purchase_return_draft_update",
    "purchase_return_confirm",
    "purchase_exchange_draft",
    "purchase_exchange_draft_update",
    "purchase_exchange_confirm",
    "sales_return_draft",
    "sales_return_draft_update",
    "sales_return_confirm",
    "sales_exchange_draft",
    "sales_exchange_draft_update",
    "sales_exchange_confirm",
    "stock_out_draft",
    "stock_out_draft_update",
    "stock_out_confirm",
    "knowledge_create",
    "knowledge_delete",
}

QUERY_TOOL_INTENTS: set[AssistantIntent] = {
    "inventory_query",
    "inventory_unit_transfer",
    "inventory_stocktake",
    "finance_query",
    "finance_detail_query",
    "business_overview",
    "product_query",
    "product_brand_query",
    "knowledge_query",
    "knowledge_create",
    "knowledge_delete",
    "file_upload_policy_query",
    "risk_boundary",
    "product_create",
    "product_update",
    "product_delete",
    "vehicle_type_order_query",
    "vehicle_type_order_update",
    "color_group_query",
    "color_group_create",
    "color_group_update",
    "color_group_delete",
    "warehouse_query",
    "warehouse_create",
    "warehouse_update",
    "warehouse_delete",
    "purchase_detail_query",
    "sales_detail_query",
    "inventory_risk_query",
    "vehicle_status_query",
    "vehicle_inspection_pending_query",
    "vehicle_inspection_task_query",
    "vehicle_inspection_task_create",
    "vehicle_inspection_cancel",
    "vehicle_inspection_result_update",
    "vehicle_inspection_result_revert",
    "vehicle_owner_bind",
    "vehicle_plate_query",
    "vehicle_plate_update",
    "vehicle_plate_schedule_update",
    "vehicle_plate_revert",
    "document_list_query",
    "document_status_query",
    "document_draft_delete",
    "counterparty_query",
    "counterparty_create",
    "counterparty_update",
    "counterparty_delete",
    "receivable_payable_query",
    "financial_statement_query",
    "financial_record_create",
    "financial_record_update",
    "financial_record_delete",
    "financial_record_pay",
    "account_query",
    "account_transaction_query",
    "account_create",
    "account_update",
    "account_adjust",
    "todo_query",
    "profile_query",
    "profile_update",
    "profile_password_update",
    "admin_user_query",
    "admin_user_create",
    "admin_user_update",
    "admin_user_password_reset",
    "admin_user_permission_update",
    "platform_company_query",
    "platform_company_create",
    "platform_company_update",
    "platform_company_admin_password_reset",
    "navigation_order_query",
    "navigation_order_update",
    "audit_log_query",
    "business_settings_query",
    "business_settings_update",
    "purchase_order_draft",
    "purchase_order_draft_update",
    "purchase_order_confirm",
    "stock_in_draft",
    "stock_in_draft_update",
    "stock_in_confirm",
    "purchase_order_mark_inbound",
    "purchase_return_draft",
    "purchase_return_draft_update",
    "purchase_return_confirm",
    "purchase_exchange_draft",
    "purchase_exchange_draft_update",
    "purchase_exchange_confirm",
    "sales_return_draft",
    "sales_return_draft_update",
    "sales_return_confirm",
    "sales_exchange_draft",
    "sales_exchange_draft_update",
    "sales_exchange_confirm",
    "stock_out_draft",
    "stock_out_draft_update",
    "stock_out_confirm",
}


BUSINESS_DRAFT_CONTEXT_INTENTS: set[AssistantIntent] = {
    "purchase_order_draft_update",
    "purchase_order_confirm",
    "stock_in_draft_update",
    "stock_in_confirm",
    "purchase_return_draft_update",
    "purchase_return_confirm",
    "purchase_exchange_draft_update",
    "purchase_exchange_confirm",
    "stock_out_draft_update",
    "stock_out_confirm",
    "sales_return_draft_update",
    "sales_return_confirm",
    "sales_exchange_draft_update",
    "sales_exchange_confirm",
}

BUSINESS_DRAFT_CONTEXT_TOOLS: set[str] = {
    "purchase_order_draft_update",
    "purchase_order_confirm",
    "stock_in_draft_update",
    "stock_in_confirm",
    "purchase_return_draft_update",
    "purchase_return_confirm",
    "purchase_exchange_draft_update",
    "purchase_exchange_confirm",
    "stock_out_draft_update",
    "stock_out_confirm",
    "sales_return_draft_update",
    "sales_return_confirm",
    "sales_exchange_draft_update",
    "sales_exchange_confirm",
}


class DashScopeMainAgentClient:
    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key
        self.config: AssistantModelConfig | None = None

    async def classify(
        self,
        *,
        message: str,
        has_images: bool,
        runtime_context: AssistantRuntimeContext | None = None,
        conversation_history: list[AssistantConversationTurn] | None = None,
        active_task_context: Any | None = None,
    ) -> MainAgentDecision:
        config = self._effective_config()
        api_key = config.api_key
        if (
            not settings.ASSISTANT_MAIN_AGENT_ENABLED
            or not api_key
            or not config.model
        ):
            raise RuntimeError("main agent model is not configured")

        messages = _build_main_agent_messages(
            message=message,
            has_images=has_images,
            runtime_context=runtime_context,
            conversation_history=conversation_history,
            active_task_context=active_task_context,
        )
        if config.protocol == "anthropic":
            content = await self._post_anthropic_messages(
                config=config,
                messages=messages,
                temperature=0,
                max_tokens=260,
            )
        else:
            content = await self._post_openai_compatible_chat(
                config=config,
                messages=messages,
                temperature=0,
                max_tokens=260,
            )
        parsed = _parse_json_object_from_text(content)
        return _build_main_agent_decision_from_payload(
            parsed,
            model=config.model,
        )

    async def _post_openai_compatible_chat(
        self,
        *,
        config: AssistantModelConfig,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> str:
        payload = {
            "model": config.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        payload.update(assistant_provider_chat_extra_body(config.provider))
        endpoint = chat_completions_endpoint(config.base_url)
        timeout = httpx.Timeout(settings.ASSISTANT_MAIN_AGENT_TIMEOUT_SECONDS)

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                endpoint,
                headers={
                    "Authorization": f"Bearer {config.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                raise MainAgentModelUnavailableError(
                    _format_model_http_error(response=exc.response, config=config)
                ) from exc

        return _extract_assistant_message_content(response.json())

    async def _post_anthropic_messages(
        self,
        *,
        config: AssistantModelConfig,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> str:
        system, anthropic_messages = _to_anthropic_messages(messages)
        payload: dict[str, Any] = {
            "model": config.model,
            "messages": anthropic_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if system:
            payload["system"] = system
        endpoint = anthropic_messages_endpoint(config.base_url)
        timeout = httpx.Timeout(settings.ASSISTANT_MAIN_AGENT_TIMEOUT_SECONDS)

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                endpoint,
                headers={
                    "x-api-key": config.api_key or "",
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                raise MainAgentModelUnavailableError(
                    _format_model_http_error(response=exc.response, config=config)
                ) from exc

        return _extract_anthropic_message_content(response.json())

    async def reply_general(
        self,
        *,
        message: str,
        conversation_history: list[AssistantConversationTurn] | None = None,
    ) -> str:
        config = self._effective_config()
        api_key = config.api_key
        if (
            not settings.ASSISTANT_MAIN_AGENT_ENABLED
            or not api_key
            or not config.model
        ):
            raise RuntimeError("main agent model is not configured")

        messages = _build_general_reply_messages(
            message=message,
            conversation_history=conversation_history,
        )
        if config.protocol == "anthropic":
            content = await self._post_anthropic_messages(
                config=config,
                messages=messages,
                temperature=0.2,
                max_tokens=500,
            )
        else:
            content = await self._post_openai_compatible_chat(
                config=config,
                messages=messages,
                temperature=0.2,
                max_tokens=500,
            )

        if not content:
            raise RuntimeError("main agent model returned empty content")
        return content

    def _effective_config(self) -> AssistantModelConfig:
        if self.config is not None:
            return self.config
        return AssistantModelConfig(
            api_key=self.api_key,
            provider="dashscope",
            base_url=settings.ASSISTANT_MAIN_AGENT_BASE_URL or settings.DASHSCOPE_BASE_URL,
            model=settings.ASSISTANT_MAIN_AGENT_MODEL,
            protocol="openai_compatible",
        )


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
        self.owner_user_id = current_user.scope_owner_user_id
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
        # Compatibility shim: LangGraph is the single orchestration entry; this
        # legacy service still owns helper services used by graph nodes.
        from app.modules.assistant.application.graph import AssistantLangGraphService

        return await AssistantLangGraphService(
            self.db,
            self.current_user,
            main_agent_service=self,
        ).dispatch_message(
            message=message,
            images=images,
            supplier_name=supplier_name,
            warehouse_name=warehouse_name,
            conversation_id=conversation_id,
            page_context=page_context,
        )

    async def _decide_intent(
        self,
        *,
        message: str,
        has_images: bool,
        trace: list[AssistantAgentTraceStep],
        runtime_context: AssistantRuntimeContext,
        conversation_history: list[AssistantConversationTurn],
        active_task_context: Any | None,
    ) -> MainAgentDecision:
        try:
            decision = await self._classify_with_runtime_context(
                message=message,
                has_images=has_images,
                runtime_context=runtime_context,
                conversation_history=conversation_history,
                active_task_context=active_task_context,
            )
            _ensure_decision_contract(decision)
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
            error_summary = _model_error_summary(exc)
            decision = MainAgentDecision(
                intent="unknown",
                summary=error_summary or "主 Agent 模型暂不可用，未执行本地意图兜底。",
                model=settings.ASSISTANT_MAIN_AGENT_MODEL,
                model_unavailable=True,
                error_summary=error_summary,
            )
            trace.append(
                AssistantAgentTraceStep(
                    agent="main_agent",
                    action="plan_tool_call",
                    status="failed",
                    summary=error_summary or "主 Agent 模型暂不可用。",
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
        active_task_context: Any | None,
    ) -> MainAgentDecision:
        await self._configure_main_agent_client()
        try:
            return await self.main_agent_client.classify(
                message=message,
                has_images=has_images,
                runtime_context=runtime_context,
                conversation_history=conversation_history,
                active_task_context=active_task_context,
            )
        except TypeError as exc:
            if (
                "runtime_context" not in str(exc)
                and "conversation_history" not in str(exc)
                and "active_task_context" not in str(exc)
            ):
                raise
            return await self.main_agent_client.classify(message=message, has_images=has_images)

    async def _configure_main_agent_client(self) -> None:
        config = await get_effective_assistant_model_config(self.db, owner_user_id=self.owner_user_id)
        setattr(self.main_agent_client, "api_key", config.api_key)
        setattr(self.main_agent_client, "config", config)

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

    async def _enrich_contextual_inventory_query(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent != "inventory_query" or decision.tool_name != "vehicle_inventory_lookup":
            return decision
        if str(decision.arguments.get("query") or "").strip():
            return decision
        if not _looks_like_contextual_vehicle_reference(message):
            return decision

        vehicle_query = await self._resolve_vehicle_query_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not vehicle_query:
            return decision

        context_color = _resolve_color_from_page_context(runtime_context)
        arguments = dict(decision.arguments)
        if context_color and _looks_like_contextual_sku_color_reference(message):
            arguments["query"] = f"{vehicle_query} {context_color}".strip()
        else:
            arguments["query"] = f"{vehicle_query} {message}".strip()
        arguments.setdefault("scope", "filtered")
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全车型线索。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_stock_out_draft(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent != "stock_out_draft" or decision.tool_name != "stock_out_draft_create":
            return decision
        if _looks_like_contextual_stock_out_form_reference(message):
            form_arguments = _resolve_stock_out_form_arguments_from_context(runtime_context)
            if form_arguments:
                arguments = _merge_tool_arguments(form_arguments, decision.arguments)
                if arguments != decision.arguments:
                    return MainAgentDecision(
                        intent=decision.intent,
                        summary=f"{decision.summary}；已根据当前销售开单页补全草稿内容。",
                        model=decision.model,
                        tool_name=decision.tool_name,
                        arguments=arguments,
                        model_unavailable=decision.model_unavailable,
                    )

        has_vehicle_reference = _looks_like_contextual_vehicle_reference(message)
        has_counterparty_reference = _looks_like_contextual_counterparty_reference(message)
        if not has_vehicle_reference and not has_counterparty_reference:
            return decision

        vehicle_query: str | None = None
        if has_vehicle_reference:
            vehicle_query = await self._resolve_vehicle_query_from_context(
                conversation_history=conversation_history,
                runtime_context=runtime_context,
            )
        counterparty_query: str | None = None
        if has_counterparty_reference and not str(decision.arguments.get("customer_name") or "").strip():
            counterparty_query = await self._resolve_counterparty_query_from_context(
                conversation_history=conversation_history,
                runtime_context=runtime_context,
            )

        if not vehicle_query and not counterparty_query:
            return decision

        arguments = dict(decision.arguments)
        raw_items = arguments.get("items")
        items = [dict(item) for item in raw_items if isinstance(item, dict)] if isinstance(raw_items, list) else []
        item = dict(items[0]) if items else {}

        changed = False
        item_changed = False
        if counterparty_query and not str(arguments.get("customer_name") or "").strip():
            arguments["customer_name"] = counterparty_query
            changed = True

        if vehicle_query and not str(item.get("sku_id") or "").strip() and not str(item.get("product_query") or "").strip():
            item["product_query"] = vehicle_query
            changed = True
            item_changed = True

        if vehicle_query and not str(item.get("color") or "").strip():
            color = (
                _resolve_color_from_page_context(runtime_context)
                if _looks_like_contextual_sku_color_reference(message)
                else None
            )
            if not color:
                color = await self._resolve_color_from_vehicle_context(vehicle_query=vehicle_query, message=message)
            if color:
                item["color"] = color
                changed = True
                item_changed = True

        if vehicle_query and item.get("quantity") in (None, ""):
            quantity = _extract_contextual_stock_out_quantity(message)
            if quantity is not None:
                item["quantity"] = quantity
                changed = True
                item_changed = True

        if vehicle_query and item.get("unit_price") in (None, ""):
            unit_price = _extract_contextual_unit_price(message)
            if unit_price is not None:
                item["unit_price"] = unit_price
                changed = True
                item_changed = True

        if not changed:
            return decision

        if item_changed:
            arguments["items"] = [item, *items[1:]]
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全销售开单线索。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_business_overview(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent != "business_overview" or decision.tool_name != "business_overview_lookup":
            return decision

        context_arguments = _resolve_dashboard_report_arguments_from_context(
            runtime_context=runtime_context,
            message=message,
        )
        if not context_arguments:
            return decision

        arguments = dict(decision.arguments)
        current_mode = str(arguments.get("mode") or "").strip()
        context_mode = context_arguments.get("mode")
        if context_mode == "trend" and (not current_mode or current_mode == "overview"):
            arguments["mode"] = "trend"
        elif context_mode and not current_mode:
            arguments["mode"] = context_mode

        if arguments.get("mode") == "trend":
            current_trend_period = str(arguments.get("trend_period") or "").strip()
            context_trend_period = context_arguments.get("trend_period")
            if context_trend_period and (not current_trend_period or current_trend_period == "month"):
                arguments["trend_period"] = context_trend_period

        if arguments == decision.arguments:
            return decision

        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据当前报表上下文补全看板参数。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_inventory_unit_transfer(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent != "inventory_unit_transfer" or decision.tool_name != "inventory_unit_transfer":
            return decision
        if _has_inventory_transfer_target_arguments(decision.arguments):
            return decision
        if not _looks_like_contextual_vehicle_reference(message):
            return decision

        page_frame_numbers = self._resolve_frame_numbers_from_page_context(runtime_context)
        if page_frame_numbers:
            arguments = dict(decision.arguments)
            arguments["frame_numbers"] = page_frame_numbers
            return MainAgentDecision(
                intent=decision.intent,
                summary=f"{decision.summary}；已根据当前页面补全调拨车架号。",
                model=decision.model,
                tool_name=decision.tool_name,
                arguments=arguments,
                model_unavailable=decision.model_unavailable,
            )

        vehicle_query = await self._resolve_vehicle_status_query_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not vehicle_query:
            return decision

        arguments = dict(decision.arguments)
        frame_number = _extract_frame_number(vehicle_query)
        if frame_number and frame_number == vehicle_query.upper():
            arguments["frame_numbers"] = [frame_number]
        else:
            arguments["query"] = vehicle_query
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全调拨车辆。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_inventory_stocktake(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent != "inventory_stocktake" or decision.tool_name != "inventory_stocktake":
            return decision
        if _has_inventory_stocktake_target_arguments(decision.arguments):
            return decision
        if (
            not _looks_like_contextual_vehicle_reference(message)
            and not _looks_like_contextual_product_reference(message)
            and not _looks_like_contextual_sku_color_reference(message)
        ):
            return decision

        target = await self._resolve_product_query_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not target:
            return decision

        arguments = dict(decision.arguments)
        arguments["product_query"] = target.query
        if not str(arguments.get("color") or "").strip():
            color = (
                _resolve_color_from_page_context(runtime_context)
                if _looks_like_contextual_sku_color_reference(message)
                else None
            )
            if not color:
                color = await self._resolve_color_from_vehicle_context(vehicle_query=target.query, message=message)
            if color:
                arguments["color"] = color
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全盘点车型。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_product_write(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent not in {"product_update", "product_delete"}:
            return decision
        if decision.tool_name not in {"product_update", "product_delete"}:
            return decision
        if str(decision.arguments.get("query") or "").strip():
            return decision
        if not _looks_like_contextual_product_reference(message):
            return decision

        target = await self._resolve_product_query_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not target:
            return decision

        arguments = dict(decision.arguments)
        arguments["query"] = target.query
        arguments["product_type"] = target.product_type
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全商品线索。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_color_group_write(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent not in {"color_group_update", "color_group_delete"}:
            return decision
        if decision.tool_name not in {"color_group_update", "color_group_delete"}:
            return decision
        if str(decision.arguments.get("query") or "").strip():
            return decision
        if not _looks_like_contextual_color_group_reference(message):
            return decision

        target = await self._resolve_color_group_query_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not target:
            return decision

        arguments = dict(decision.arguments)
        arguments["query"] = target.query
        if target.lookup_brand and not str(arguments.get("lookup_brand") or "").strip():
            arguments["lookup_brand"] = target.lookup_brand
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全颜色组。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_counterparty_query(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent != "counterparty_query" or decision.tool_name != "counterparty_lookup":
            return decision
        if str(decision.arguments.get("query") or "").strip():
            return decision
        if not _looks_like_contextual_counterparty_reference(message):
            return decision

        counterparty_query = await self._resolve_counterparty_query_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not counterparty_query:
            return decision

        arguments = dict(decision.arguments)
        arguments["query"] = counterparty_query
        if not str(arguments.get("role") or "").strip() or arguments.get("role") == "全部":
            role = _infer_counterparty_role_from_message(message)
            if role:
                arguments["role"] = role
        if _message_asks_counterparty_identity(message):
            arguments["include_identity"] = True

        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全往来对象线索。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_counterparty_write(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent not in {"counterparty_update", "counterparty_delete"}:
            return decision
        if decision.tool_name not in {"counterparty_update", "counterparty_delete"}:
            return decision
        if str(decision.arguments.get("query") or "").strip():
            return decision
        if not _looks_like_contextual_counterparty_reference(message):
            return decision

        counterparty_query = await self._resolve_counterparty_query_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not counterparty_query:
            return decision

        arguments = dict(decision.arguments)
        arguments["query"] = counterparty_query
        if not str(arguments.get("lookup_role") or "").strip() or arguments.get("lookup_role") == "全部":
            role = _infer_counterparty_role_from_message(message)
            if role:
                arguments["lookup_role"] = role

        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全往来对象线索。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_counterparty_business_query(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        target_key_by_intent: dict[str, str] = {
            "receivable_payable_query": "counterparty_name",
            "financial_statement_query": "counterparty_name",
            "sales_detail_query": "query",
            "purchase_detail_query": "query",
        }
        target_key = target_key_by_intent.get(decision.intent)
        if target_key is None:
            return decision
        if decision.tool_name not in {
            "receivable_payable_lookup",
            "financial_statement_lookup",
            "sales_detail_lookup",
            "purchase_detail_lookup",
        }:
            return decision
        if str(decision.arguments.get(target_key) or "").strip():
            return decision
        if not _looks_like_contextual_counterparty_reference(message):
            return decision

        counterparty_query = await self._resolve_counterparty_query_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not counterparty_query:
            return decision

        arguments = dict(decision.arguments)
        arguments[target_key] = counterparty_query
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全往来对象线索。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_document_status_query(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent != "document_status_query" or decision.tool_name != "document_status_lookup":
            return decision
        if _extract_business_order_no(str(decision.arguments.get("query") or "")):
            return decision
        if _extract_business_order_no(message):
            return decision
        if not _looks_like_contextual_document_reference(message):
            return decision

        order_no = await self._resolve_business_order_no_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not order_no:
            return decision

        arguments = dict(decision.arguments)
        arguments["query"] = order_no
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全单号。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_document_draft_delete(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent != "document_draft_delete" or decision.tool_name != "document_draft_delete":
            return decision
        if str(decision.arguments.get("order_no") or "").strip() or str(decision.arguments.get("query") or "").strip():
            return decision
        if _extract_business_order_no(message):
            return decision
        if not _looks_like_contextual_document_draft_reference(message):
            return decision

        order_no = await self._resolve_business_order_no_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not order_no:
            return decision

        arguments = dict(decision.arguments)
        arguments["order_no"] = order_no
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全草稿单号。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_purchase_order_mark_inbound(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent != "purchase_order_mark_inbound" or decision.tool_name != "purchase_order_mark_inbound":
            return decision
        if str(decision.arguments.get("order_no") or "").strip() or str(decision.arguments.get("query") or "").strip():
            return decision
        if _extract_business_order_no(message):
            return decision
        if not _looks_like_contextual_purchase_order_mark_inbound_reference(message):
            return decision

        order_no = await self._resolve_business_order_no_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not order_no or not order_no.startswith("CGXD"):
            return decision

        arguments = dict(decision.arguments)
        arguments["order_no"] = order_no
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全采购单号。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_business_draft_write(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent not in BUSINESS_DRAFT_CONTEXT_INTENTS:
            return decision
        if decision.tool_name not in BUSINESS_DRAFT_CONTEXT_TOOLS:
            return decision
        if str(decision.arguments.get("order_no") or "").strip() or str(decision.arguments.get("query") or "").strip():
            return decision
        if _extract_business_order_no(message):
            return decision
        if not _looks_like_contextual_document_draft_reference(message):
            return decision

        order_no = await self._resolve_business_order_no_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not order_no:
            return decision

        arguments = dict(decision.arguments)
        arguments["order_no"] = order_no
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全草稿单号。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_financial_record_write(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent not in {"financial_record_update", "financial_record_delete", "financial_record_pay"}:
            return decision
        if decision.tool_name not in {"financial_record_update", "financial_record_delete", "financial_record_pay"}:
            return decision
        if any(
            str(decision.arguments.get(key) or "").strip()
            for key in ("query", "record_no", "related_order_no", "counterparty_name")
        ):
            return decision
        if not _looks_like_contextual_financial_record_reference(message):
            return decision

        record_no = await self._resolve_financial_record_no_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not record_no:
            return decision

        arguments = dict(decision.arguments)
        arguments["record_no"] = record_no
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全财务流水号。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_account_write(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent not in {"account_update", "account_adjust"}:
            return decision
        if decision.tool_name not in {"account_update", "account_adjust"}:
            return decision
        if str(decision.arguments.get("query") or "").strip():
            return decision
        if not _looks_like_contextual_account_reference(message):
            return decision

        account_query = await self._resolve_account_query_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not account_query:
            return decision

        arguments = dict(decision.arguments)
        arguments["query"] = account_query
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全资金账户。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_profile_update(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent != "profile_update" or decision.tool_name != "profile_update":
            return decision
        if _has_profile_update_arguments(decision.arguments):
            return decision
        if not _is_profile_page_context(runtime_context):
            return decision

        contextual_arguments = _extract_contextual_profile_update_arguments(message)
        if not contextual_arguments:
            return decision

        arguments = dict(decision.arguments)
        arguments.update(contextual_arguments)
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据个人资料页上下文补全修改字段。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_account_transaction_query(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent != "account_transaction_query" or decision.tool_name != "account_transaction_lookup":
            return decision
        if str(decision.arguments.get("query") or "").strip():
            return decision
        if not _looks_like_contextual_account_transaction_reference(message):
            return decision

        account_query = await self._resolve_account_query_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not account_query:
            return decision

        arguments = dict(decision.arguments)
        arguments["query"] = account_query
        if arguments.get("limit") in (None, ""):
            arguments["limit"] = 8
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全资金账户。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_warehouse_write(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent not in {"warehouse_update", "warehouse_delete"}:
            return decision
        if decision.tool_name not in {"warehouse_update", "warehouse_delete"}:
            return decision
        if str(decision.arguments.get("query") or "").strip():
            return decision
        if not _looks_like_contextual_warehouse_reference(message):
            return decision

        warehouse_query = await self._resolve_warehouse_query_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not warehouse_query:
            return decision

        arguments = dict(decision.arguments)
        arguments["query"] = warehouse_query
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全仓库。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_admin_user_write(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent not in {
            "admin_user_update",
            "admin_user_password_reset",
            "admin_user_permission_update",
        }:
            return decision
        if decision.tool_name not in {
            "admin_user_update",
            "admin_user_password_reset",
            "admin_user_permission_update",
        }:
            return decision
        if str(decision.arguments.get("query") or "").strip():
            return decision
        if not _looks_like_contextual_admin_user_reference(message):
            return decision

        admin_user_query = await self._resolve_admin_user_query_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not admin_user_query:
            return decision

        arguments = dict(decision.arguments)
        arguments["query"] = admin_user_query
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全后台账号。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_platform_company_write(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent not in {"platform_company_update", "platform_company_admin_password_reset"}:
            return decision
        if decision.tool_name not in {"platform_company_update", "platform_company_admin_password_reset"}:
            return decision
        if str(decision.arguments.get("company_id") or "").strip() or str(decision.arguments.get("query") or "").strip():
            return decision
        if not _looks_like_contextual_platform_company_reference(message):
            return decision

        company_query = await self._resolve_platform_company_query_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not company_query:
            return decision

        arguments = dict(decision.arguments)
        arguments["query"] = company_query
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全客户公司。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_business_settings_update(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent != "business_settings_update" or decision.tool_name != "business_settings_update":
            return decision
        if _has_business_settings_update_arguments(decision.arguments):
            return decision

        scope = _resolve_business_settings_scope_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not scope:
            scope = _infer_business_settings_scope_from_page_message(
                runtime_context=runtime_context,
                message=message,
            )
        if not scope:
            return decision

        arguments = dict(decision.arguments)
        if scope == "stock_warning":
            stock_warning = _extract_contextual_business_settings_number(message)
            if stock_warning is None:
                return decision
            arguments["default_stock_warning"] = stock_warning
        else:
            action = _infer_contextual_settings_list_action(message)
            item = _extract_contextual_settings_list_item(message)
            if not action or not item:
                return decision
            key_by_scope = {
                ("payment_methods", "add"): "add_payment_methods",
                ("payment_methods", "remove"): "remove_payment_methods",
                ("income_categories", "add"): "add_income_categories",
                ("income_categories", "remove"): "remove_income_categories",
                ("expense_categories", "add"): "add_expense_categories",
                ("expense_categories", "remove"): "remove_expense_categories",
            }
            key = key_by_scope.get((scope, action))
            if not key:
                return decision
            arguments[key] = [item]

        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全经营参数。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_file_upload_policy(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent != "file_upload_policy_query" or decision.tool_name != "file_upload_policy_lookup":
            return decision
        purpose = str(decision.arguments.get("purpose") or "").strip()
        if purpose and purpose != "全部":
            return decision

        contextual_purpose = _resolve_file_upload_purpose_from_context(
            runtime_context=runtime_context,
            message=message,
        )
        if not contextual_purpose:
            return decision

        arguments = dict(decision.arguments)
        arguments["purpose"] = contextual_purpose
        arguments.setdefault("include_permission", True)
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据当前页面补全上传用途。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_knowledge(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent == "knowledge_query" and decision.tool_name == "knowledge_base_lookup":
            if str(decision.arguments.get("query") or "").strip():
                return decision
            target = _resolve_knowledge_target_from_context(
                conversation_history=conversation_history,
                runtime_context=runtime_context,
                message=message,
            )
            if not target:
                return decision
            arguments = dict(decision.arguments)
            arguments["query"] = target["query"]
            arguments.setdefault("mode", "answer")
            arguments.setdefault("source", "全部")
            return MainAgentDecision(
                intent=decision.intent,
                summary=f"{decision.summary}；已根据上下文补全 AI 知识条目。",
                model=decision.model,
                tool_name=decision.tool_name,
                arguments=arguments,
                model_unavailable=decision.model_unavailable,
            )

        if decision.intent == "knowledge_delete" and decision.tool_name == "knowledge_article_delete":
            if str(decision.arguments.get("key") or "").strip() or str(decision.arguments.get("query") or "").strip():
                return decision
            if not _looks_like_contextual_knowledge_reference(message):
                return decision
            target = _resolve_knowledge_target_from_context(
                conversation_history=conversation_history,
                runtime_context=runtime_context,
                message=message,
            )
            if not target:
                return decision
            arguments = dict(decision.arguments)
            arguments["key"] = target["key"]
            arguments["query"] = target["query"]
            return MainAgentDecision(
                intent=decision.intent,
                summary=f"{decision.summary}；已根据上下文补全 AI 知识条目。",
                model=decision.model,
                tool_name=decision.tool_name,
                arguments=arguments,
                model_unavailable=decision.model_unavailable,
            )

        return decision

    async def _enrich_contextual_purchase_order_draft(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        can_use_purchase_context = (
            decision.intent == "purchase_order_draft" and decision.tool_name == "purchase_order_draft_create"
        )
        should_redirect_from_other_draft = (
            decision.intent in {"stock_in_draft", "stock_out_draft"}
            and decision.tool_name in {"stock_in_draft_create", "stock_out_draft_create"}
            and _is_purchase_order_form_context(runtime_context)
            and not _message_explicitly_mentions_non_purchase_order(message)
        )
        if not can_use_purchase_context and not should_redirect_from_other_draft:
            return decision
        if not _looks_like_contextual_purchase_order_form_reference(message):
            return decision

        form_arguments = _resolve_purchase_order_form_arguments_from_context(runtime_context)
        if not form_arguments:
            return decision

        arguments = (
            form_arguments
            if should_redirect_from_other_draft
            else _merge_tool_arguments(form_arguments, decision.arguments)
        )
        if arguments == decision.arguments:
            return decision
        return MainAgentDecision(
            intent="purchase_order_draft" if should_redirect_from_other_draft else decision.intent,
            summary=f"{decision.summary}；已根据当前采购下单页补全草稿内容。",
            model=decision.model,
            tool_name="purchase_order_draft_create" if should_redirect_from_other_draft else decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_stock_in_draft(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        can_use_stock_in_context = (
            decision.intent == "stock_in_draft" and decision.tool_name == "stock_in_draft_create"
        )
        should_redirect_from_stock_out = (
            decision.intent == "stock_out_draft"
            and decision.tool_name == "stock_out_draft_create"
            and _is_stock_in_form_context(runtime_context)
            and not _message_explicitly_mentions_stock_out(message)
        )
        if not can_use_stock_in_context and not should_redirect_from_stock_out:
            return decision
        if not _looks_like_contextual_stock_in_form_reference(message):
            return decision

        form_arguments = _resolve_stock_in_form_arguments_from_context(runtime_context)
        if not form_arguments:
            return decision

        arguments = (
            form_arguments
            if should_redirect_from_stock_out
            else _merge_tool_arguments(form_arguments, decision.arguments)
        )
        if arguments == decision.arguments:
            return decision
        return MainAgentDecision(
            intent="stock_in_draft" if should_redirect_from_stock_out else decision.intent,
            summary=f"{decision.summary}；已根据当前入库页补全草稿内容。",
            model=decision.model,
            tool_name="stock_in_draft_create" if should_redirect_from_stock_out else decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_purchase_return_draft(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        can_use_purchase_return_context = (
            decision.intent == "purchase_return_draft" and decision.tool_name == "purchase_return_draft_create"
        )
        should_redirect_from_other_draft = (
            decision.intent in {"purchase_order_draft", "stock_in_draft", "stock_out_draft"}
            and decision.tool_name in {"purchase_order_draft_create", "stock_in_draft_create", "stock_out_draft_create"}
            and _is_purchase_return_form_context(runtime_context)
            and not _message_explicitly_mentions_non_purchase_return(message)
        )
        if not can_use_purchase_return_context and not should_redirect_from_other_draft:
            return decision
        if not _looks_like_contextual_purchase_return_form_reference(message):
            return decision

        form_arguments = _resolve_purchase_return_form_arguments_from_context(runtime_context)
        if not form_arguments:
            return decision

        arguments = (
            form_arguments
            if should_redirect_from_other_draft
            else _merge_tool_arguments(form_arguments, decision.arguments)
        )
        if arguments == decision.arguments:
            return decision
        return MainAgentDecision(
            intent="purchase_return_draft" if should_redirect_from_other_draft else decision.intent,
            summary=f"{decision.summary}；已根据当前采购退货页补全草稿内容。",
            model=decision.model,
            tool_name="purchase_return_draft_create" if should_redirect_from_other_draft else decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_purchase_exchange_draft(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        can_use_purchase_exchange_context = (
            decision.intent == "purchase_exchange_draft" and decision.tool_name == "purchase_exchange_draft_create"
        )
        should_redirect_from_other_draft = (
            decision.intent in {"purchase_order_draft", "stock_in_draft", "purchase_return_draft", "stock_out_draft"}
            and decision.tool_name
            in {
                "purchase_order_draft_create",
                "stock_in_draft_create",
                "purchase_return_draft_create",
                "stock_out_draft_create",
            }
            and _is_purchase_exchange_form_context(runtime_context)
            and not _message_explicitly_mentions_non_purchase_exchange(message)
        )
        if not can_use_purchase_exchange_context and not should_redirect_from_other_draft:
            return decision
        if not _looks_like_contextual_purchase_exchange_form_reference(message):
            return decision

        form_arguments = _resolve_purchase_exchange_form_arguments_from_context(runtime_context)
        if not form_arguments:
            return decision

        arguments = (
            form_arguments
            if should_redirect_from_other_draft
            else _merge_tool_arguments(form_arguments, decision.arguments)
        )
        if arguments == decision.arguments:
            return decision
        return MainAgentDecision(
            intent="purchase_exchange_draft" if should_redirect_from_other_draft else decision.intent,
            summary=f"{decision.summary}；已根据当前采购换货页补全草稿内容。",
            model=decision.model,
            tool_name="purchase_exchange_draft_create" if should_redirect_from_other_draft else decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_sales_return_draft(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        can_use_sales_return_context = (
            decision.intent == "sales_return_draft" and decision.tool_name == "sales_return_draft_create"
        )
        should_redirect_from_other_draft = (
            decision.intent
            in {
                "purchase_order_draft",
                "stock_in_draft",
                "purchase_return_draft",
                "purchase_exchange_draft",
                "stock_out_draft",
            }
            and decision.tool_name
            in {
                "purchase_order_draft_create",
                "stock_in_draft_create",
                "purchase_return_draft_create",
                "purchase_exchange_draft_create",
                "stock_out_draft_create",
            }
            and _is_sales_return_form_context(runtime_context)
            and not _message_explicitly_mentions_non_sales_return(message)
        )
        if not can_use_sales_return_context and not should_redirect_from_other_draft:
            return decision
        if not _looks_like_contextual_sales_return_form_reference(message):
            return decision

        form_arguments = _resolve_sales_return_form_arguments_from_context(runtime_context)
        if not form_arguments:
            return decision

        arguments = (
            form_arguments
            if should_redirect_from_other_draft
            else _merge_tool_arguments(form_arguments, decision.arguments)
        )
        if arguments == decision.arguments:
            return decision
        return MainAgentDecision(
            intent="sales_return_draft" if should_redirect_from_other_draft else decision.intent,
            summary=f"{decision.summary}；已根据当前销售退货页补全草稿内容。",
            model=decision.model,
            tool_name="sales_return_draft_create" if should_redirect_from_other_draft else decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_sales_exchange_draft(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        can_use_sales_exchange_context = (
            decision.intent == "sales_exchange_draft" and decision.tool_name == "sales_exchange_draft_create"
        )
        should_redirect_from_other_draft = (
            decision.intent
            in {
                "purchase_order_draft",
                "stock_in_draft",
                "purchase_return_draft",
                "purchase_exchange_draft",
                "sales_return_draft",
                "stock_out_draft",
            }
            and decision.tool_name
            in {
                "purchase_order_draft_create",
                "stock_in_draft_create",
                "purchase_return_draft_create",
                "purchase_exchange_draft_create",
                "sales_return_draft_create",
                "stock_out_draft_create",
            }
            and _is_sales_exchange_form_context(runtime_context)
            and not _message_explicitly_mentions_non_sales_exchange(message)
        )
        if not can_use_sales_exchange_context and not should_redirect_from_other_draft:
            return decision
        if not _looks_like_contextual_sales_exchange_form_reference(message):
            return decision

        form_arguments = _resolve_sales_exchange_form_arguments_from_context(runtime_context)
        if not form_arguments:
            return decision

        arguments = (
            form_arguments
            if should_redirect_from_other_draft
            else _merge_tool_arguments(form_arguments, decision.arguments)
        )
        if arguments == decision.arguments:
            return decision
        return MainAgentDecision(
            intent="sales_exchange_draft" if should_redirect_from_other_draft else decision.intent,
            summary=f"{decision.summary}；已根据当前销售换货页补全草稿内容。",
            model=decision.model,
            tool_name="sales_exchange_draft_create" if should_redirect_from_other_draft else decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_audit_log_query(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent != "audit_log_query" or decision.tool_name != "audit_log_lookup":
            return decision
        if str(decision.arguments.get("query") or "").strip():
            return decision
        if not _looks_like_contextual_audit_reference(message):
            return decision

        target = await self._resolve_contextual_audit_target(
            message=message,
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not target:
            return decision

        arguments = dict(decision.arguments)
        arguments["query"] = target["query"]
        if not str(arguments.get("resource_type") or "").strip() and target.get("resource_type"):
            arguments["resource_type"] = target["resource_type"]
        if not str(arguments.get("action") or "").strip():
            action = _infer_audit_action_from_message(message)
            if action:
                arguments["action"] = action
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全审计对象。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_vehicle_status_query(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.intent != "vehicle_status_query" or decision.tool_name != "vehicle_status_lookup":
            return decision
        if str(decision.arguments.get("query") or "").strip():
            return decision

        message_frame_number = _extract_frame_number(message)
        if message_frame_number:
            vehicle_query = message_frame_number
        elif _looks_like_contextual_vehicle_reference(message):
            vehicle_query = await self._resolve_vehicle_status_query_from_context(
                conversation_history=conversation_history,
                runtime_context=runtime_context,
            )
        else:
            return decision

        if not vehicle_query:
            return decision

        arguments = dict(decision.arguments)
        arguments["query"] = vehicle_query
        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全车辆状态线索。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _enrich_contextual_vehicle_write(
        self,
        *,
        decision: MainAgentDecision,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> MainAgentDecision:
        if decision.tool_name not in {
            "vehicle_inspection_task_create",
            "vehicle_inspection_cancel",
            "vehicle_inspection_result_update",
            "vehicle_inspection_result_revert",
            "vehicle_owner_bind",
            "vehicle_plate_update",
            "vehicle_plate_schedule_update",
            "vehicle_plate_revert",
        }:
            return decision
        if _has_vehicle_target_arguments(decision.arguments):
            return decision
        if not _looks_like_contextual_vehicle_reference(message) and not _extract_frame_number(message):
            return decision

        vehicle_target = await self._resolve_contextual_vehicle_write_target(
            message=message,
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not vehicle_target:
            return decision

        arguments = dict(decision.arguments)
        frame_numbers = vehicle_target.get("frame_numbers")
        frame_number = vehicle_target.get("frame_number")
        query = vehicle_target.get("query")
        if frame_numbers and decision.tool_name == "vehicle_inspection_task_create":
            arguments["frame_numbers"] = frame_numbers
        elif frame_numbers and len(frame_numbers) == 1:
            arguments["frame_number"] = frame_numbers[0]
        elif frame_number and decision.tool_name == "vehicle_inspection_task_create":
            arguments["frame_numbers"] = [frame_number]
        elif frame_number:
            arguments["frame_number"] = frame_number
        elif query:
            arguments["query"] = query
        else:
            return decision

        return MainAgentDecision(
            intent=decision.intent,
            summary=f"{decision.summary}；已根据上下文补全车辆线索。",
            model=decision.model,
            tool_name=decision.tool_name,
            arguments=arguments,
            model_unavailable=decision.model_unavailable,
        )

    async def _resolve_contextual_vehicle_write_target(
        self,
        *,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> dict[str, str] | None:
        message_frame_number = _extract_frame_number(message)
        if message_frame_number:
            return {"frame_number": message_frame_number}

        page_frame_numbers = self._resolve_frame_numbers_from_page_context(runtime_context)
        if page_frame_numbers:
            return {"frame_numbers": page_frame_numbers}

        vehicle_query = await self._resolve_vehicle_status_query_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )
        if not vehicle_query:
            return None
        frame_number = _extract_frame_number(vehicle_query)
        if frame_number and frame_number == vehicle_query.upper():
            return {"frame_number": frame_number}
        return {"query": vehicle_query}

    async def _resolve_product_query_from_context(
        self,
        *,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> ProductContextTarget | None:
        page_target = await self._resolve_product_query_from_page_context(runtime_context)
        if page_target:
            return page_target

        result = await self.db.execute(
            select(
                Vehicle.model_name,
                Vehicle.brand,
                Vehicle.product_type,
                Vehicle.compatible_model,
                Vehicle.battery_spec,
            )
            .where(Vehicle.owner_user_id == self.current_user.scope_owner_user_id)
            .order_by(Vehicle.brand.asc(), Vehicle.model_name.asc())
        )
        products = [
            (
                str(model_name or "").strip(),
                str(brand or "").strip(),
                str(product_type or "全部").strip(),
                str(compatible_model or "").strip(),
                str(battery_spec or "").strip(),
            )
            for model_name, brand, product_type, compatible_model, battery_spec in result.all()
            if str(model_name or "").strip()
        ]
        if not products:
            return None

        for turn in reversed(conversation_history):
            match = _find_single_product_mention_in_text(turn.content, products)
            if match:
                return match
        return None

    async def _resolve_product_query_from_page_context(
        self,
        runtime_context: AssistantRuntimeContext,
    ) -> ProductContextTarget | None:
        page = runtime_context.page
        if page.resource_type in {"product", "vehicle", "catalog_product", "vehicle_product"} and page.resource_id:
            try:
                product_id = uuid.UUID(page.resource_id)
            except ValueError:
                product_id = None
            if product_id is not None:
                result = await self.db.execute(
                    select(Vehicle.model_name, Vehicle.product_type).where(
                        Vehicle.owner_user_id == self.current_user.scope_owner_user_id,
                        Vehicle.id == product_id,
                    )
                )
                row = result.one_or_none()
                if row and row[0]:
                    return ProductContextTarget(query=str(row[0]), product_type=str(row[1] or "全部"))

        filters = page.filters if isinstance(page.filters, dict) else {}
        product_type = _normalize_context_product_type(filters.get("product_type"))
        for key in ("product_name", "model_name", "vehicle_name", "vehicle", "product", "search", "query", "q"):
            value = filters.get(key)
            if isinstance(value, str) and value.strip() and value.strip() != "全部":
                return ProductContextTarget(query=value.strip(), product_type=product_type or "全部")
        return None

    async def _resolve_color_group_query_from_context(
        self,
        *,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> ColorGroupContextTarget | None:
        page_target = await self._resolve_color_group_query_from_page_context(runtime_context)
        if page_target:
            return page_target

        result = await self.db.execute(
            select(ColorGroup.name, ColorGroup.brand)
            .where(ColorGroup.owner_user_id == self.current_user.scope_owner_user_id)
            .order_by(ColorGroup.brand.asc(), ColorGroup.name.asc())
        )
        groups = [
            (str(name or "").strip(), str(brand or "").strip())
            for name, brand in result.all()
            if str(name or "").strip()
        ]
        if not groups:
            return None

        for turn in reversed(conversation_history):
            match = _find_single_color_group_mention_in_text(turn.content, groups)
            if match:
                return match
        return None

    async def _resolve_color_group_query_from_page_context(
        self,
        runtime_context: AssistantRuntimeContext,
    ) -> ColorGroupContextTarget | None:
        page = runtime_context.page
        if page.resource_type in {"color_group", "catalog_color_group"} and page.resource_id:
            try:
                group_id = uuid.UUID(page.resource_id)
            except ValueError:
                group_id = None
            if group_id is not None:
                result = await self.db.execute(
                    select(ColorGroup.name, ColorGroup.brand).where(
                        ColorGroup.owner_user_id == self.current_user.scope_owner_user_id,
                        ColorGroup.id == group_id,
                    )
                )
                row = result.one_or_none()
                if row and row[0]:
                    return ColorGroupContextTarget(query=str(row[0]), lookup_brand=str(row[1]) if row[1] else None)

        filters = page.filters if isinstance(page.filters, dict) else {}
        lookup_brand = None
        for key in ("lookup_brand", "brand"):
            value = filters.get(key)
            if isinstance(value, str) and value.strip() and value.strip() != "全部":
                lookup_brand = value.strip()
                break
        for key in ("color_group_name", "color_group", "name", "search", "query", "q"):
            value = filters.get(key)
            if isinstance(value, str) and value.strip() and value.strip() != "全部":
                return ColorGroupContextTarget(query=value.strip(), lookup_brand=lookup_brand)
        return None

    async def _resolve_vehicle_status_query_from_context(
        self,
        *,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page_frame_number = self._resolve_frame_number_from_page_context(runtime_context)
        if page_frame_number:
            return page_frame_number

        for turn in reversed(conversation_history):
            frame_number = _find_single_frame_number(turn.content)
            if frame_number:
                return frame_number

        return await self._resolve_vehicle_query_from_context(
            conversation_history=conversation_history,
            runtime_context=runtime_context,
        )

    async def _resolve_vehicle_query_from_context(
        self,
        *,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page_query = await self._resolve_vehicle_query_from_page_context(runtime_context)
        if page_query:
            return page_query

        result = await self.db.execute(
            select(Vehicle.model_name, Vehicle.brand)
            .where(
                Vehicle.owner_user_id == self.current_user.scope_owner_user_id,
                Vehicle.product_type == "整车",
            )
            .order_by(Vehicle.model_name.asc())
        )
        vehicles = [(str(model_name or "").strip(), str(brand or "").strip()) for model_name, brand in result.all()]
        if not vehicles:
            return None

        for turn in reversed(conversation_history):
            match = _find_vehicle_mention_in_text(turn.content, vehicles)
            if match:
                return match
        return None

    def _resolve_frame_number_from_page_context(
        self,
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page = runtime_context.page
        if not _extract_uuid(page.resource_id):
            frame_number = _extract_frame_number(page.resource_id)
            if frame_number:
                return frame_number

        filters = page.filters if isinstance(page.filters, dict) else {}
        for key in ("frame_number", "frame_numbers", "vehicle_frame_number", "query", "search", "q"):
            value = filters.get(key)
            if isinstance(value, str):
                frame_number = _extract_frame_number(value)
                if frame_number:
                    return frame_number
            if isinstance(value, list):
                frame_numbers = [_extract_frame_number(str(item)) for item in value]
                unique = [item for item in dict.fromkeys(frame_numbers) if item]
                if len(unique) == 1:
                    return unique[0]
        return None

    def _resolve_frame_numbers_from_page_context(
        self,
        runtime_context: AssistantRuntimeContext,
    ) -> list[str]:
        page = runtime_context.page
        frame_numbers: list[str] = []
        if not _extract_uuid(page.resource_id):
            resource_frame = _extract_frame_number(page.resource_id)
            if resource_frame:
                frame_numbers.append(resource_frame)

        filters = page.filters if isinstance(page.filters, dict) else {}
        for key in ("frame_number", "frame_numbers", "vehicle_frame_number", "query", "search", "q"):
            value = filters.get(key)
            if isinstance(value, str):
                extracted = _extract_frame_numbers(value)
                frame_numbers.extend(extracted)
            elif isinstance(value, list):
                for item in value:
                    frame_numbers.extend(_extract_frame_numbers(str(item)))

        return list(dict.fromkeys(frame_numbers))

    async def _resolve_vehicle_query_from_page_context(
        self,
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page = runtime_context.page
        if page.resource_type == "product" and page.resource_id:
            try:
                vehicle_id = uuid.UUID(page.resource_id)
            except ValueError:
                vehicle_id = None
            if vehicle_id is not None:
                result = await self.db.execute(
                    select(Vehicle.model_name)
                    .where(
                        Vehicle.owner_user_id == self.current_user.scope_owner_user_id,
                        Vehicle.id == vehicle_id,
                        Vehicle.product_type == "整车",
                    )
                )
                model_name = result.scalar_one_or_none()
                if model_name:
                    return str(model_name)

        filters = page.filters if isinstance(page.filters, dict) else {}
        for key in ("model_name", "vehicle_name", "vehicle", "search", "query", "q"):
            value = filters.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        brand = filters.get("brand")
        if isinstance(brand, str) and brand.strip() and brand != "全部":
            return brand.strip()
        return None

    async def _resolve_color_from_vehicle_context(self, *, vehicle_query: str, message: str) -> str | None:
        normalized_message = _normalize_context_match_text(message)
        if not vehicle_query or not normalized_message:
            return None

        query_like = f"%{vehicle_query.strip()}%"
        result = await self.db.execute(
            select(VehicleSKU.color)
            .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.current_user.scope_owner_user_id,
                Vehicle.product_type == "整车",
                or_(
                    Vehicle.model_name.ilike(query_like),
                    Vehicle.brand.ilike(query_like),
                    Vehicle.compatible_model.ilike(query_like),
                ),
            )
        )
        colors: list[str] = []
        for color in result.scalars().all():
            normalized_color = _normalize_context_match_text(color)
            if not normalized_color:
                continue
            if color not in colors:
                colors.append(color)
            if normalized_color in normalized_message:
                return color
        return colors[0] if len(colors) == 1 else None

    async def _resolve_counterparty_query_from_context(
        self,
        *,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page_query = await self._resolve_counterparty_query_from_page_context(runtime_context)
        if page_query:
            return page_query

        result = await self.db.execute(
            select(Counterparty.name, Counterparty.contact_name)
            .where(Counterparty.owner_user_id == self.current_user.scope_owner_user_id)
            .order_by(Counterparty.name.asc())
        )
        counterparties = [
            (str(name or "").strip(), str(contact_name or "").strip())
            for name, contact_name in result.all()
        ]
        if not counterparties:
            return None

        for turn in reversed(conversation_history):
            match = _find_counterparty_mention_in_text(turn.content, counterparties)
            if match:
                return match
        return None

    async def _resolve_counterparty_query_from_page_context(
        self,
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page = runtime_context.page
        if page.resource_type == "counterparty" and page.resource_id:
            try:
                counterparty_id = uuid.UUID(page.resource_id)
            except ValueError:
                counterparty_id = None
            if counterparty_id is not None:
                result = await self.db.execute(
                    select(Counterparty.name).where(
                        Counterparty.owner_user_id == self.current_user.scope_owner_user_id,
                        Counterparty.id == counterparty_id,
                    )
                )
                name = result.scalar_one_or_none()
                if name:
                    return str(name)

        filters = page.filters if isinstance(page.filters, dict) else {}
        for key in (
            "counterparty_name",
            "customer_name",
            "supplier_name",
            "dealer_name",
            "inspector_name",
            "inspection_site_name",
            "name",
            "search",
            "query",
            "q",
        ):
            value = filters.get(key)
            if isinstance(value, str) and value.strip() and value.strip() != "全部":
                return value.strip()
        return None

    async def _resolve_business_order_no_from_context(
        self,
        *,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page_order_no = _extract_business_order_no(runtime_context.page.resource_id)
        if page_order_no:
            return page_order_no
        page_order_no = await self._resolve_business_order_no_from_page_context(runtime_context)
        if page_order_no:
            return page_order_no
        filters = runtime_context.page.filters if isinstance(runtime_context.page.filters, dict) else {}
        for key in ("order_no", "document_no", "record_no", "query", "search"):
            value = filters.get(key)
            if isinstance(value, str):
                order_no = _extract_business_order_no(value)
                if order_no:
                    return order_no

        for turn in reversed(conversation_history):
            order_no = _find_single_business_order_no(turn.content)
            if order_no:
                return order_no
        return None

    async def _resolve_business_order_no_from_page_context(
        self,
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page = runtime_context.page
        order_id = _extract_uuid(page.resource_id)
        filters = page.filters if isinstance(page.filters, dict) else {}
        if order_id is None:
            for key in (
                "id",
                "order_id",
                "orderId",
                "document_id",
                "documentId",
                "related_order_id",
                "relatedOrderId",
            ):
                value = filters.get(key)
                if isinstance(value, str):
                    order_id = _extract_uuid(value)
                    if order_id is not None:
                        break
        if order_id is None:
            return None

        for model in _business_order_models_for_resource(page.resource_type):
            result = await self.db.execute(
                select(model.order_no).where(
                    model.owner_user_id == self.current_user.scope_owner_user_id,
                    model.id == order_id,
                )
            )
            order_no = result.scalar_one_or_none()
            if order_no:
                return str(order_no)
        return None

    async def _resolve_financial_record_no_from_context(
        self,
        *,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page_record_no = await self._resolve_financial_record_no_from_page_context(runtime_context)
        if page_record_no:
            return page_record_no

        for turn in reversed(conversation_history):
            record_no = _find_single_financial_record_no(turn.content)
            if record_no:
                return record_no
        return None

    async def _resolve_financial_record_no_from_page_context(
        self,
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page = runtime_context.page
        page_record_no = _extract_financial_record_no(page.resource_id)
        if page_record_no:
            return page_record_no

        filters = page.filters if isinstance(page.filters, dict) else {}
        for key in ("record_no", "financial_record_no", "financialRecordNo", "query", "search"):
            value = filters.get(key)
            if isinstance(value, str):
                record_no = _extract_financial_record_no(value)
                if record_no:
                    return record_no

        record_id = _extract_uuid(page.resource_id)
        if record_id is None:
            for key in ("id", "record_id", "recordId", "financial_record_id", "financialRecordId"):
                value = filters.get(key)
                if isinstance(value, str):
                    record_id = _extract_uuid(value)
                    if record_id is not None:
                        break
        if record_id is None:
            return None
        if page.resource_type not in {"financial_record", "finance_record", "financialRecord"}:
            return None

        result = await self.db.execute(
            select(FinancialRecord.record_no).where(
                FinancialRecord.owner_user_id == self.current_user.scope_owner_user_id,
                FinancialRecord.id == record_id,
            )
        )
        record_no = result.scalar_one_or_none()
        if record_no:
            return str(record_no)
        return None

    async def _resolve_account_query_from_context(
        self,
        *,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page_query = await self._resolve_account_query_from_page_context(runtime_context)
        if page_query:
            return page_query

        result = await self.db.execute(
            select(Account.name)
            .where(Account.owner_user_id == self.current_user.scope_owner_user_id)
            .order_by(Account.name.asc())
        )
        account_names = [str(name or "").strip() for name in result.scalars().all() if str(name or "").strip()]
        if not account_names:
            return None

        for turn in reversed(conversation_history):
            match = _find_single_account_mention_in_text(turn.content, account_names)
            if match:
                return match
        return None

    async def _resolve_account_query_from_page_context(
        self,
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page = runtime_context.page
        if page.resource_type in {"account", "finance_account"} and page.resource_id:
            try:
                account_id = uuid.UUID(page.resource_id)
            except ValueError:
                account_id = None
            if account_id is not None:
                result = await self.db.execute(
                    select(Account.name).where(
                        Account.owner_user_id == self.current_user.scope_owner_user_id,
                        Account.id == account_id,
                    )
                )
                name = result.scalar_one_or_none()
                if name:
                    return str(name)

        filters = page.filters if isinstance(page.filters, dict) else {}
        for key in ("account_name", "account", "name", "search", "query", "q"):
            value = filters.get(key)
            if isinstance(value, str) and value.strip() and value.strip() != "全部":
                return value.strip()
        return None

    async def _resolve_warehouse_query_from_context(
        self,
        *,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page_query = await self._resolve_warehouse_query_from_page_context(runtime_context)
        if page_query:
            return page_query

        result = await self.db.execute(
            select(Warehouse.name)
            .where(Warehouse.owner_user_id == self.current_user.scope_owner_user_id)
            .order_by(Warehouse.name.asc())
        )
        warehouse_names = [str(name or "").strip() for name in result.scalars().all() if str(name or "").strip()]
        if not warehouse_names:
            return None

        for turn in reversed(conversation_history):
            match = _find_single_warehouse_mention_in_text(turn.content, warehouse_names)
            if match:
                return match
        return None

    async def _resolve_warehouse_query_from_page_context(
        self,
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page = runtime_context.page
        if page.resource_type in {"warehouse", "inventory_warehouse"} and page.resource_id:
            try:
                warehouse_id = uuid.UUID(page.resource_id)
            except ValueError:
                warehouse_id = None
            if warehouse_id is not None:
                result = await self.db.execute(
                    select(Warehouse.name).where(
                        Warehouse.owner_user_id == self.current_user.scope_owner_user_id,
                        Warehouse.id == warehouse_id,
                    )
                )
                name = result.scalar_one_or_none()
                if name:
                    return str(name)

        filters = page.filters if isinstance(page.filters, dict) else {}
        for key in ("warehouse_name", "warehouse", "name", "search", "query", "q"):
            value = filters.get(key)
            if isinstance(value, str) and value.strip() and value.strip() != "全部":
                return value.strip()
        return None

    async def _resolve_admin_user_query_from_context(
        self,
        *,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page_query = await self._resolve_admin_user_query_from_page_context(runtime_context)
        if page_query:
            return page_query

        result = await self.db.execute(
            select(User.username, User.real_name, User.phone)
            .where(or_(User.tenant_id == self.current_user.company_id, User.id == self.current_user.company_id))
            .order_by(User.real_name.asc(), User.username.asc())
        )
        users = [
            (
                str(username or "").strip(),
                str(real_name or "").strip(),
                str(phone or "").strip(),
            )
            for username, real_name, phone in result.all()
            if str(username or "").strip()
        ]
        if not users:
            return None

        for turn in reversed(conversation_history):
            match = _find_single_admin_user_mention_in_text(turn.content, users)
            if match:
                return match
        return None

    async def _resolve_admin_user_query_from_page_context(
        self,
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page = runtime_context.page
        if page.resource_type in {"admin_user", "user", "system_user"} and page.resource_id:
            try:
                user_id = uuid.UUID(page.resource_id)
            except ValueError:
                user_id = None
            if user_id is not None:
                result = await self.db.execute(
                    select(User.username).where(
                        or_(User.tenant_id == self.current_user.company_id, User.id == self.current_user.company_id),
                        User.id == user_id,
                    )
                )
                username = result.scalar_one_or_none()
                if username:
                    return str(username)

        filters = page.filters if isinstance(page.filters, dict) else {}
        for key in ("admin_user", "user", "username", "real_name", "phone", "search", "query", "q"):
            value = filters.get(key)
            if isinstance(value, str) and value.strip() and value.strip() != "全部":
                return value.strip()
        return None

    async def _resolve_platform_company_query_from_context(
        self,
        *,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        if not self.current_user.is_platform_admin:
            return None

        page_query = await self._resolve_platform_company_query_from_page_context(runtime_context)
        if page_query:
            return page_query

        response = await PlatformService(self.db, self.current_user).list_companies(limit=200)
        companies = [
            (
                str(item.company_name or "").strip(),
                str(item.username or "").strip(),
                str(item.real_name or "").strip(),
                str(item.phone or "").strip(),
            )
            for item in response.items
            if str(item.company_name or item.username or "").strip()
        ]
        if not companies:
            return None

        for turn in reversed(conversation_history):
            match = _find_single_platform_company_mention_in_text(turn.content, companies)
            if match:
                return match
        return None

    async def _resolve_platform_company_query_from_page_context(
        self,
        runtime_context: AssistantRuntimeContext,
    ) -> str | None:
        page = runtime_context.page
        if page.resource_type in {"platform_company", "customer_company", "company"} and page.resource_id:
            try:
                company_id = uuid.UUID(page.resource_id)
            except ValueError:
                company_id = None
            if company_id is not None:
                response = await PlatformService(self.db, self.current_user).list_companies(limit=200)
                for item in response.items:
                    if item.id == company_id or item.admin_user_id == company_id:
                        return item.company_name or item.username

        filters = page.filters if isinstance(page.filters, dict) else {}
        for key in ("company_name", "company", "customer_company", "username", "real_name", "phone", "search", "query", "q"):
            value = filters.get(key)
            if isinstance(value, str) and value.strip() and value.strip() != "全部":
                return value.strip()
        return None

    async def _resolve_contextual_audit_target(
        self,
        *,
        message: str,
        conversation_history: list[AssistantConversationTurn],
        runtime_context: AssistantRuntimeContext,
    ) -> dict[str, str] | None:
        if _looks_like_contextual_admin_user_reference(message):
            query = await self._resolve_admin_user_query_from_context(
                conversation_history=conversation_history,
                runtime_context=runtime_context,
            )
            if query:
                return {"query": query, "resource_type": "user"}

        if _looks_like_contextual_platform_company_reference(message):
            query = await self._resolve_platform_company_query_from_context(
                conversation_history=conversation_history,
                runtime_context=runtime_context,
            )
            if query:
                return {"query": query, "resource_type": "platform_company"}

        if _looks_like_contextual_product_reference(message):
            target = await self._resolve_product_query_from_context(
                conversation_history=conversation_history,
                runtime_context=runtime_context,
            )
            if target:
                return {"query": target.query, "resource_type": "vehicle"}

        if _looks_like_contextual_color_group_reference(message):
            target = await self._resolve_color_group_query_from_context(
                conversation_history=conversation_history,
                runtime_context=runtime_context,
            )
            if target:
                return {"query": target.query, "resource_type": "color_group"}

        if _looks_like_contextual_warehouse_reference(message):
            query = await self._resolve_warehouse_query_from_context(
                conversation_history=conversation_history,
                runtime_context=runtime_context,
            )
            if query:
                return {"query": query, "resource_type": "warehouse"}

        if _looks_like_contextual_account_reference(message):
            query = await self._resolve_account_query_from_context(
                conversation_history=conversation_history,
                runtime_context=runtime_context,
            )
            if query:
                return {"query": query, "resource_type": "account"}

        if _looks_like_contextual_financial_record_reference(message):
            record_no = await self._resolve_financial_record_no_from_context(
                conversation_history=conversation_history,
                runtime_context=runtime_context,
            )
            if record_no:
                return {"query": record_no, "resource_type": "financial_record"}

        if _looks_like_contextual_document_reference(message) or _looks_like_contextual_document_draft_reference(message):
            order_no = await self._resolve_business_order_no_from_context(
                conversation_history=conversation_history,
                runtime_context=runtime_context,
            )
            if order_no:
                return {"query": order_no}

        if _looks_like_contextual_counterparty_reference(message):
            query = await self._resolve_counterparty_query_from_context(
                conversation_history=conversation_history,
                runtime_context=runtime_context,
            )
            if query:
                return {"query": query, "resource_type": "counterparty"}

        return None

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
                if tool_result.draft_order is not None:
                    draft_order = tool_result.draft_order.model_dump(mode="json")
                    operation = str(draft_order.get("operation") or "saved")
                    status = "draft_created" if operation == "created" else "draft_updated"
                    await self.memory.save_task_context(
                        conversation_id=conversation_id,
                        task_type=decision.intent,
                        status=status,
                        payload={
                            "tool_name": tool_name or _tool_name_for_intent(decision.intent),
                            "arguments": decision.arguments,
                            "message": tool_result.message,
                            "draft_order": draft_order,
                        },
                    )
                    return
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
        graph_trace: list[dict[str, Any]] | None = None,
        tool_result: dict[str, Any] | None = None,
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
                    "has_draft_order": response.draft_order is not None,
                },
                "context": runtime_context.to_audit_detail(),
                "graph": {
                    "trace": graph_trace or [],
                    "tool_result": tool_result,
                },
            },
        )

    async def _reply_general(
        self,
        message: str,
        trace: list[AssistantAgentTraceStep],
        conversation_history: list[AssistantConversationTurn],
        *,
        fallback_message: str | None = None,
    ) -> str:
        await self._configure_main_agent_client()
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
        except Exception as exc:
            logger.info("assistant_main_agent_general_reply_unavailable", exc_info=True)
            error_summary = _model_error_summary(exc)
            trace.append(
                AssistantAgentTraceStep(
                    agent="main_agent",
                    action="reply_general",
                    status="skipped",
                    summary=error_summary or "主 Agent 模型暂不可用。",
                    model=settings.ASSISTANT_MAIN_AGENT_MODEL,
                )
            )
            if fallback_message:
                return fallback_message
            return _format_main_agent_unavailable_message(error_summary)


def _format_local_fast_path_reply(message: str) -> str | None:
    normalized = _normalize_local_fast_path_message(message)
    if not normalized:
        return None
    exact_reply = _LOCAL_FAST_PATH_EXACT_REPLIES.get(normalized)
    if exact_reply:
        return exact_reply
    if _LOCAL_GREETING_RE.match(normalized):
        return "你好，我是金车管 AI 助手。你可以直接告诉我要处理的门店业务。"
    if _LOCAL_THANKS_RE.match(normalized):
        return "不客气。"
    if _LOCAL_PRESENCE_RE.match(normalized):
        return "在的，你直接说要查或处理的电动车门店业务就行。"
    if _LOCAL_IDENTITY_RE.match(normalized):
        return "我是金车管 AI 助手，帮你处理电动车门店的商品、库存、采购、销售、客户和财务等事务。"
    return None


def _normalize_local_fast_path_message(message: str) -> str:
    return _LOCAL_FAST_PATH_PUNCTUATION_RE.sub("", message or "").strip()


def _format_main_agent_unavailable_message(error_summary: str | None = None) -> str:
    if error_summary:
        return f"AI 助手暂时不能用：{error_summary}"
    return MAIN_AGENT_UNAVAILABLE_MESSAGE


def _model_error_summary(exc: Exception) -> str | None:
    if isinstance(exc, MainAgentModelUnavailableError):
        return exc.summary
    return None


def _route_assistant_modules(
    *,
    message: str,
    has_images: bool,
    runtime_context: AssistantRuntimeContext | None,
    active_task_context: Any | None,
) -> AssistantModuleRoute:
    task_type = _active_task_type(active_task_context)
    if task_type:
        tool_name = _tool_name_for_intent(_coerce_intent(task_type)) if task_type in ALLOWED_ASSISTANT_INTENTS else None
        module = _module_for_tool_or_intent(tool_name=tool_name, intent=task_type)
        if module:
            return AssistantModuleRoute(primary=module, modules=(module,), reason="续接当前待确认或待补全任务")

    if has_images:
        return AssistantModuleRoute(primary="purchase", modules=("purchase", "inventory"), reason="用户上传图片")

    page_module = _module_from_runtime_context(runtime_context)
    modules = _keyword_route_modules(message)
    if page_module:
        modules.insert(0, page_module)
    modules = _dedupe_modules(modules)
    if modules:
        return AssistantModuleRoute(primary=modules[0], modules=tuple(modules[:3]), reason="本地轻量路由命中业务模块")

    return AssistantModuleRoute(primary="unknown", modules=(), reason="未命中明确业务模块")


def _active_task_type(active_task_context: Any | None) -> str | None:
    if active_task_context is None:
        return None
    task_type = getattr(active_task_context, "task_type", None)
    if isinstance(task_type, str) and task_type.strip():
        return task_type.strip()
    payload = getattr(active_task_context, "payload", None)
    if isinstance(payload, dict):
        value = payload.get("intent") or payload.get("task_type")
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _module_from_runtime_context(runtime_context: AssistantRuntimeContext | None) -> str | None:
    if runtime_context is None:
        return None
    page = runtime_context.page
    text = " ".join(
        str(item or "")
        for item in (
            page.current_path,
            page.page_title,
            page.resource_type,
        )
    ).lower()
    if any(token in text for token in ("stock-in", "purchase", "采购", "入库")):
        return "purchase"
    if any(token in text for token in ("stock-out", "sales", "销售", "出库")):
        return "sales"
    if any(token in text for token in ("inventory", "stock", "库存", "验车", "上牌", "vehicle-status")):
        return "inventory"
    if any(token in text for token in ("product", "catalog", "商品", "车型", "颜色组")):
        return "product"
    if any(token in text for token in ("finance", "财务", "account", "账户")):
        return "finance"
    if any(token in text for token in ("counterparty", "customer", "supplier", "客户", "供应商", "往来")):
        return "counterparty"
    if any(token in text for token in ("warehouse", "仓库")):
        return "warehouse"
    if any(token in text for token in ("knowledge", "知识", "sop")):
        return "knowledge"
    if any(token in text for token in ("document", "单据", "草稿", "附件")):
        return "document"
    if any(token in text for token in ("admin", "platform", "settings", "audit", "后台", "权限", "平台", "审计")):
        return "admin"
    return None


def _keyword_route_modules(message: str) -> list[str]:
    text = (message or "").strip().lower()
    if not text:
        return []
    routes: list[str] = []
    if _contains_any(text, ("库存", "有货", "现车", "车架号", "查辆车", "查个车", "看辆车", "看一下车", "盘点", "调拨", "上牌", "验车", "低库存", "断货", "缺货")):
        routes.append("inventory")
    if _contains_any(text, ("商品", "车型", "品牌", "颜色组", "售价", "报价", "多少钱", "什么价", "主图", "停售", "上新")):
        routes.append("product")
    if _contains_any(text, ("采购", "入库", "供应商", "厂家", "订货", "进货", "到货", "收货", "采购退货", "采购换货")):
        routes.append("purchase")
    if _contains_any(text, ("销售", "出库", "开单", "开一单", "卖给", "卖", "出车", "批发", "零售", "退货", "换货", "客户不要")):
        routes.append("sales")
    if _contains_any(text, ("收入", "支出", "赚", "利润", "流水", "应收", "应付", "欠", "尾款", "对账", "账户", "收款", "付款", "结清")):
        routes.append("finance")
    if _contains_any(text, ("客户", "供应商", "经销商", "检测人", "检测场", "往来", "联系方式", "身份证", "地址")) or (
        "是谁" in text and not _format_local_fast_path_reply(message)
    ):
        routes.append("counterparty")
    if _contains_any(text, ("仓库", "默认仓", "门店仓")):
        routes.append("warehouse")
    if _contains_any(text, ("账号", "权限", "用户", "密码", "平台", "公司", "导航", "经营参数", "审计", "谁改过", "待办")):
        routes.append("admin")
    if _contains_any(text, ("单据", "单号", "草稿", "附件", "上传格式", "上传规则", "文件")):
        routes.append("document")
    if _contains_any(text, ("知识", "规则", "sop", "流程", "怎么用", "支持什么", "ai 助手", "ai助理")):
        routes.append("knowledge")
    return routes


def _contains_any(text: str, tokens: tuple[str, ...]) -> bool:
    return any(token.lower() in text for token in tokens)


def _dedupe_modules(modules: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for module in modules:
        if module not in ASSISTANT_MODULE_DESCRIPTIONS or module in seen:
            continue
        deduped.append(module)
        seen.add(module)
    return deduped


def _module_for_tool_or_intent(*, tool_name: str | None, intent: str | None) -> str | None:
    registry = build_assistant_tool_registry()
    if tool_name and tool_name in registry:
        return registry[tool_name].module
    if intent:
        for spec in registry.values():
            if spec.intent == intent:
                return spec.module
    return None


def _build_layered_agent_user_prompt(
    *,
    message: str,
    has_images: bool,
    runtime_context: AssistantRuntimeContext | None,
    conversation_history: list[AssistantConversationTurn] | None,
    active_task_context: Any | None,
    module_route: AssistantModuleRoute,
) -> str:
    return (
        f"用户消息：{message or '(空)'}\n"
        f"是否上传图片：{'是' if has_images else '否'}\n\n"
        f"ERP 上下文：{json.dumps(runtime_context.to_model_context() if runtime_context else {}, ensure_ascii=False)}\n\n"
        f"最近对话：\n{_format_conversation_history(conversation_history or [])}\n\n"
        f"当前待补全任务：{_format_active_task_context(active_task_context)}\n\n"
        f"{_format_module_route_prompt(module_route)}\n\n"
        f"{_format_module_tool_registry_prompt(module_route)}\n\n"
        "决策原则：\n"
        "- 必须只输出一个 JSON object，不要输出 Markdown、解释文字或代码块。\n"
        "- 输出 JSON：{\"intent\":\"意图\",\"tool_name\":\"工具名或null\",\"arguments\":{},\"summary\":\"一句中文说明\"}。\n"
        "- tool_name 必须来自本次可用工具；general_chat、unknown、capability_help 的 tool_name 必须为 null。\n"
        "- 查询类可直接选工具；新增、修改、删除、提交单据、影响库存、财务、客户资料或权限的数据操作只生成工具请求，由 Tool Gateway 追问、生成草稿或要求确认。\n"
        "- 入库、出库、销售开单、采购开单、退货/换货、财务记账/收付款、商品/客户删除、权限修改、库存调拨/盘点都必须走草稿或确认，不要声称已直接完成。\n"
        "- 如果用户表达了本模块业务任务，即使缺字段，也选择对应工具并把缺失字段填为 null 或空数组，由工具追问。\n"
        "- 如果用户办理以旧换新、售后维修/保养工单、分期/贷款/按揭/保险、发票、会员营销、短信/微信通知等未接入能力，输出 unknown。\n"
        "- 如果只是寒暄、感谢或简单开场，输出 general_chat；明确询问你会做什么才输出 capability_help。\n"
    )


def _format_module_route_prompt(route: AssistantModuleRoute) -> str:
    if route.modules:
        module_lines = [
            f"- {module}: {ASSISTANT_MODULE_DESCRIPTIONS[module]}"
            for module in route.modules
            if module in ASSISTANT_MODULE_DESCRIPTIONS
        ]
        return "\n".join(
            [
                "第一层轻量意图路由：",
                f"- primary: {route.primary}",
                f"- reason: {route.reason}",
                "- 本次只加载这些模块：",
                *module_lines,
            ]
        )
    return "\n".join(
        [
            "第一层轻量意图路由：",
            f"- primary: {route.primary}",
            f"- reason: {route.reason}",
            "- 未加载具体模块工具。你只能输出 general_chat、capability_help 或 unknown。",
            _format_module_catalog_prompt(),
        ]
    )


def _format_module_tool_registry_prompt(route: AssistantModuleRoute) -> str:
    if not route.modules:
        return "本次可用工具：无。"
    specs = assistant_tool_specs_for_modules(set(route.modules))
    lines = [f"工具注册表版本：{ASSISTANT_TOOL_SCHEMA_VERSION}", "本次可用工具："]
    for spec in specs:
        input_fields = ", ".join(spec.askable_fields) or "无"
        required_fields = ", ".join(spec.required_fields) or "无"
        lines.append(
            "- "
            f"tool_name={spec.name}; module={spec.module}; intent={spec.intent}; "
            f"type={'write' if spec.policy.write else 'read'}; risk={spec.policy.risk_level}; "
            f"requires_confirmation={_tool_requires_confirmation_from_spec(spec)}; "
            f"ai_auto_execute={spec.ai_auto_execute}; "
            f"required_fields=[{required_fields}]; askable_fields=[{input_fields}]; "
            f"service_method={spec.service_method}; description={spec.description}; "
            f"input_schema={json.dumps(_compact_model_schema(spec.input_model), ensure_ascii=False)}"
        )
    return "\n".join(lines)


def _tool_requires_confirmation_from_spec(spec: Any) -> bool:
    return bool(spec.policy.write and getattr(spec, "confirmation_mode", "gateway") == "gateway")


def _format_module_catalog_prompt() -> str:
    lines = ["模块目录："]
    for module in ASSISTANT_MODULES:
        lines.append(f"- {module}: {ASSISTANT_MODULE_DESCRIPTIONS[module]}")
    return "\n".join(lines)


def _compact_model_schema(model: Any) -> dict[str, Any]:
    schema = model.model_json_schema()
    properties = schema.get("properties")
    if not isinstance(properties, dict):
        return {}
    compact: dict[str, Any] = {}
    for name, raw_property in properties.items():
        if not isinstance(raw_property, dict):
            compact[str(name)] = "unknown"
            continue
        compact[str(name)] = _compact_schema_property(raw_property)
    return compact


def _compact_schema_property(raw_property: dict[str, Any]) -> Any:
    if "enum" in raw_property:
        return {"enum": raw_property["enum"]}
    if "type" in raw_property:
        item: dict[str, Any] = {"type": raw_property["type"]}
        if raw_property.get("items"):
            item["items"] = _compact_schema_property(raw_property["items"])
        return item
    any_of = raw_property.get("anyOf")
    if isinstance(any_of, list):
        return {"anyOf": [_compact_schema_property(item) for item in any_of if isinstance(item, dict)]}
    return "object" if raw_property.get("properties") else "unknown"


def _build_main_agent_messages(
    *,
    message: str,
    has_images: bool,
    runtime_context: AssistantRuntimeContext | None,
    conversation_history: list[AssistantConversationTurn] | None,
    active_task_context: Any | None,
    module_route: AssistantModuleRoute | None = None,
) -> list[dict[str, str]]:
    route = module_route or _route_assistant_modules(
        message=message,
        has_images=has_images,
        runtime_context=runtime_context,
        active_task_context=active_task_context,
    )
    return [
        {
            "role": "system",
            "content": _build_main_agent_system_prompt(route),
        },
        {
            "role": "user",
            "content": _build_main_agent_user_prompt(
                message=message,
                has_images=has_images,
                runtime_context=runtime_context,
                conversation_history=conversation_history,
                active_task_context=active_task_context,
                module_route=route,
            ),
        },
    ]


def _build_main_agent_system_prompt(module_route: AssistantModuleRoute | None = None) -> str:
    route = module_route or AssistantModuleRoute(primary="unknown", modules=(), reason="未提供路由结果")
    return (
        f"{ASSISTANT_PRODUCT_GOAL_PROMPT}\n\n"
        "分层 Agent 决策职责：\n"
        "第一层轻量路由已给出候选业务模块；你是第二层模块 Agent，只能在本次提供的模块工具中选择。"
        "如果候选模块和用户真实意图不一致，且本次没有对应工具，输出 unknown，不要跨模块臆造工具。"
        "你不直接修改业务数据，写操作必须交给 Tool Gateway，并遵守草稿和确认原则。"
        "问候、感谢、确认、闲聊式开场应判为 general_chat，不要判为 capability_help。"
        "只有用户明确询问你会做什么、有什么功能、怎么使用 AI 助手/AI 助理时，才判为 capability_help。"
        "和门店经营、库存、采购、销售、财务、系统使用无关的问题判为 unknown，不要调用工具。"
        "请根据已接入能力判断用户意图、工具名和参数。只能输出 JSON。\n"
        f"Prompt 版本：{ASSISTANT_MAIN_AGENT_PROMPT_VERSION}\n"
        f"轻量路由结果：primary={route.primary}，modules={list(route.modules)}，reason={route.reason}\n"
    )


def _build_main_agent_user_prompt(
    *,
    message: str,
    has_images: bool,
    runtime_context: AssistantRuntimeContext | None,
    conversation_history: list[AssistantConversationTurn] | None,
    active_task_context: Any | None,
    module_route: AssistantModuleRoute | None = None,
) -> str:
    route = module_route or _route_assistant_modules(
        message=message,
        has_images=has_images,
        runtime_context=runtime_context,
        active_task_context=active_task_context,
    )
    return _build_layered_agent_user_prompt(
        message=message,
        has_images=has_images,
        runtime_context=runtime_context,
        conversation_history=conversation_history,
        active_task_context=active_task_context,
        module_route=route,
    )
    return (
        f"用户消息：{message or '(空)'}\n"
        f"是否上传图片：{'是' if has_images else '否'}\n\n"
        f"ERP 上下文：{json.dumps(runtime_context.to_model_context() if runtime_context else {}, ensure_ascii=False)}\n\n"
        f"最近对话：\n{_format_conversation_history(conversation_history or [])}\n\n"
        f"当前待补全任务：{_format_active_task_context(active_task_context)}\n\n"
        "决策原则：\n"
        "- 先像人一样理解这句话；不要因为系统有工具，就把每句话都塞进工具。\n"
        "- 必须只输出一个 JSON object，不要输出 Markdown、解释文字或代码块。\n"
        "- intent 必须是下面列出的取值之一；arguments 必须是 object。\n"
        "- 需要调用工具的意图，tool_name 必须填写对应工具，不能为 null，也不能填其他工具。\n"
        "- general_chat、unknown、capability_help 的 tool_name 必须为 null。\n"
        "- 如果只是“你好”“在吗”“谢谢”“你是谁”，输出 general_chat，tool_name 为 null。\n"
        "- 如果是“蛋炒饭怎么做”“奔驰 C 多少钱”等离开本系统业务范围的问题，输出 unknown，tool_name 为 null。\n"
        "- 如果用户表达了业务任务意图，即使有错别字也要按语义执行；例如“查留水”“查流谁”应理解为查询流水。\n"
        "- 如果用户要查数据但缺少期间，优先按本月；如果缺少对象但工具可按全部查询，就按全部查询。\n"
        "- 如果用户要查业务数据但缺少对象，且工具能返回追问，请选择对应工具并把缺失参数填为 null，不要判为 unknown。\n"
        "- 如果用户要办理以旧换新、售后维修/保养工单、分期/贷款/按揭/保险、发票开具/查询/作废、会员积分/优惠券/营销活动、短信/微信消息/群发通知/客户回访任务，当前没有对应工具，输出 unknown，tool_name 为 null；不要用销售换货、验车任务、财务记账、客户资料、知识库或销售查询工具替代。\n"
        "- 如果用户提出门店经营需求但已接入能力里没有对应工具，输出 unknown，由回复阶段说明目前系统还不支持。\n"
        "意图取值：\n"
        "- stock_in：拍照入库、上传车辆标签图片入库；必须有图片或正在续接图片入库任务。\n"
        "- inventory_query：查询车型/颜色/库存数量、文字车架号库存状态、可销售/可出库车架号，或上传车辆标签图片后问库存里有没有这台车；用户说某款车还有吗、有货吗、还有没有，也按此意图处理。\n"
        "- finance_query：查询收入、支出、净收入、赚了多少钱、亏赚情况。\n"
        "- finance_detail_query：查询经营收支流水、收入明细、支出明细、未结清明细。\n"
        "- business_overview：经营总览、今日/本月经营情况、待处理事项、库存风险、收入支出趋势和经营报表趋势；用户说今天门店经营情况怎么样，或在看板页说这里情况怎么样、这个图怎么看，也按此意图处理。\n"
        "- product_query：查询商品资料、车型参数、颜色规格、售价、批发价；用户说这车多少钱、什么价、报价多少，也按此意图处理。\n"
        "- product_brand_query：查询系统里已维护的整车、电池、配件或全部商品品牌列表。\n"
        "- knowledge_query：询问系统使用方法、流程规则、AI 权限边界、入库/库存/财务操作说明，或列出当前 AI 知识库条目；在知识库页问这条规则/这个知识是什么时，也按此意图处理。\n"
        "- knowledge_create：新增或更新 AI 知识库里的门店规则、SOP、操作说明；用户说记一条规则、记一条交车 SOP、保存一条知识、以后按这个 SOP 回答，也按此意图处理；写入前需要确认。\n"
        "- knowledge_delete：删除 AI 知识库里的自定义知识；用户说删掉某条知识、移除某个 SOP、不要再按这条规则回答，或在知识库页说删除这个知识/删掉这条规则，也按此意图处理；写入前需要确认。\n"
        "- file_upload_policy_query：查询车辆图片、头像、财务附件、往来对象附件的上传格式、大小限制和当前账号权限；用户问附件支持什么格式、能不能上传某类附件，或在财务/往来对象/商品/个人资料页问这里能传什么格式，也按此意图处理。\n"
        "- risk_boundary：用户要求直接审批付款、手工改库存数量、批量改价、作废关键数据等尚未接入或必须人工处理的高风险动作。\n"
        "- product_create：创建整车、电池、配件商品资料，可设置主图；用户说上新车型、建车型档案、录辆新车，也按此意图处理；整车会自动准备颜色组。\n"
        "- product_update：更新商品资料；用户说改某款车售价、批发价、成本价、状态、预警值、主图、品牌、车型或规格，也按此意图处理；刚查过唯一商品后说这款车停售，商品可为空由上下文补全；不调整库存、不删除商品。\n"
        "- product_delete：删除商品资料；用户说删除某车型、删掉某商品、移除某配件，也按此意图处理；刚查过唯一商品后说删除这个商品，商品可为空由上下文补全；写入前需要确认，已有入库记录会被系统规则拦截。\n"
        "- vehicle_type_order_query：查询三轮车车型分类显示顺序；用户说当前车型分类顺序是什么、分类怎么排、谁排第一，也按此意图处理。\n"
        "- vehicle_type_order_update：调整三轮车车型分类显示顺序；用户说把休闲排第一、调整车型分类顺序、三开排到第二，也按此意图处理；只改显示顺序，不影响商品和库存。\n"
        "- color_group_query：查询颜色组、品牌颜色组和颜色列表。\n"
        "- color_group_create：创建颜色组；用户说新增某品牌颜色组、建个颜色组，也按此意图处理；写入前需要确认。\n"
        "- color_group_update：更新颜色组品牌、名称或颜色列表；用户说给颜色组加颜色、移除颜色、改名称，也按此意图处理；刚查过唯一颜色组后说给这个颜色组加红色，颜色组可为空由上下文补全；写入前需要确认。\n"
        "- color_group_delete：删除颜色组；用户说删掉某颜色组、移除颜色组，也按此意图处理；刚查过唯一颜色组后说删除这个颜色组，颜色组可为空由上下文补全；写入前需要确认，已被车型使用会被系统规则拦截。\n"
        "- warehouse_query：查询仓库列表、默认仓库、仓库联系人、电话和地址。\n"
        "- warehouse_create：创建仓库；用户说新增仓库、加个仓库、建个门店仓，也按此意图处理；不删除仓库、不调整库存。\n"
        "- warehouse_update：更新仓库资料；用户说改仓库电话、联系人、地址、状态、默认仓库或名称，也按此意图处理；刚查过唯一仓库后说把这个仓库停用，仓库可为空由上下文补全；不删除仓库、不调整库存。\n"
        "- warehouse_delete：删除仓库；用户说删掉某仓库、移除仓库，也按此意图处理；刚查过唯一仓库后说删除这个仓库，仓库可为空由上下文补全；写入前需要确认，默认仓库或有在库车辆时会被业务规则拦截。\n"
        "- purchase_detail_query：查询或统计采购下单、入库单、采购退货、采购换货、采购明细、到货明细。\n"
        "- sales_detail_query：查询或统计销售出库、销售退货、销售换货、批发/零售明细、客户销售记录；用户问某客户买过什么车、给某客户卖过什么车，也按此意图处理。\n"
        "- inventory_risk_query：查询低库存、快没了、库存预警、缺货、断货、资料缺失、资料不全等库存风险明细。\n"
        "- inventory_unit_transfer：库存单车调拨；用户说把某车架号、把这辆车、某几辆在库车调到某仓库、移到某仓，也按此意图处理；刚查过某辆车后，车辆线索可为空由上下文补全；写入前需要确认。\n"
        "- inventory_stocktake：库存盘点；用户说盘点某车型某颜色实际还有几辆、盘盈盘亏，也按此意图处理；刚查过某款车后说这个车型实际还有几台时，车型可为空由上下文补全；写入前需要确认。\n"
        "- vehicle_status_query：查询单车交付进度、验车、选号、上牌、车辆状态；用户说手续办到哪了、上牌好了没、验车回来了吗，也按此意图处理；刚查过某辆车后问这辆车手续/上牌/验车状态时，仍选择此意图，query 可为空由上下文补全。\n"
        "- vehicle_inspection_pending_query：查询已出库且需要验车、但尚未安排验车任务的车辆；用户说哪些车待验车、还没安排验车的车、待验车车辆列表，也按此意图处理。\n"
        "- vehicle_inspection_task_query：查询验车任务列表、预约时间、检测场、检测人和任务状态；用户说有哪些验车任务、验车任务安排，也按此意图处理。\n"
        "- vehicle_inspection_task_create：安排验车任务；用户说把某车安排去某检测场验车、派某检测人处理，也按此意图处理；写入前需要确认。\n"
        "- vehicle_inspection_cancel：取消已安排但尚未提交结果的车辆验车预约；用户说取消验车预约、取消派检，也按此意图处理；写入前需要确认。\n"
        "- vehicle_inspection_result_update：提交当前验车任务里的车辆验车结果；用户说某车验车通过、没过、不合格，也按此意图处理；刚查过某辆车后说这台车验车通过了，也按此意图处理，车辆线索可为空由上下文补全；写入前需要确认。\n"
        "- vehicle_inspection_result_revert：撤销车辆最近一次已提交的验车结果；用户说验车结果撤销、刚才验车结果标错了，也按此意图处理；写入前需要确认。\n"
        "- vehicle_owner_bind：把已出库车辆绑定到客户/车主档案；用户说给某车绑定车主资料、车主档案用某客户，也按此意图处理；写入前需要确认。\n"
        "- vehicle_plate_query：查询待选号、已选号待上牌、未上牌、已上牌待寄牌等上牌流程车辆列表；用户说哪些车待选号、还没上牌、上牌车辆列表，也按此意图处理。\n"
        "- vehicle_plate_update：更新已出库车辆上牌进度；用户说某车已选号、车牌号是多少、牌照已寄出，也按此意图处理；刚查过某辆车后说这辆车上牌好了/车牌号多少，也按此意图处理，车辆线索可为空由上下文补全；写入前需要确认。\n"
        "- vehicle_plate_schedule_update：设置或清空已出库车辆选号预约；用户说预约选号、改选号时间、取消选号预约，也按此意图处理；写入前需要确认。\n"
        "- vehicle_plate_revert：回退已出库车辆上牌进度；用户说撤销选号、撤销上牌、撤销号牌邮寄，也按此意图处理；写入前需要确认。\n"
        "- document_list_query：查询最近采购、销售业务单据列表；用户说最近有哪些单、这个月有哪些采购单、今天销售单据，也按此意图处理。\n"
        "- document_status_query：按单号、客户、供应商或关键词查询入库单、出库单、采购单、退货单、换货单、财务单据状态；用户说查个单、这张单怎么样，也按此意图处理。\n"
        "- document_draft_delete：删除已有业务草稿单；用户说删掉采购草稿、删除出库草稿、取消这张销售退货草稿，也按此意图处理；刚查过或列出唯一草稿后说删掉这张草稿，单号可为空由上下文补全；只删除草稿，写入前需要确认。\n"
        "- counterparty_query：查询客户、供应商、经销商、检测人、检测场等往来对象资料，包括联系方式、地址和已脱敏的身份证资料。\n"
        "- counterparty_create：创建客户、供应商、经销商、检测人、检测场等往来对象资料，可记录身份证号和身份证正反面附件。\n"
        "- counterparty_update：更新客户、供应商等往来对象资料；用户说改电话、联系人、地址、身份证资料、备注、状态、名称或角色，也按此意图处理。\n"
        "- counterparty_delete：删除客户、供应商、经销商、检测人、检测场等往来对象资料；用户说删掉某客户、移除某供应商，也按此意图处理；写入前需要确认。\n"
        "- receivable_payable_query：查询应收、应付、欠款、未结清、尾款余额和账龄；用户问尾款还差多少、还剩多少，也按此意图处理。\n"
        "- financial_statement_query：查询客户或供应商对账单、往来账明细、期初和期末未结余额。\n"
        "- financial_record_create：创建普通经营收支记录；用户说记一笔收入、登记支出、收到/付出一笔钱，也按此意图处理；不关联业务单据、不确认已有单据付款。\n"
        "- financial_record_update：更新已有经营收支记录；用户说把某笔财务记录金额、分类、状态、账户、支付方式、往来对象或备注改掉，也按此意图处理；源单据关联记录仍遵守原财务编辑限制。\n"
        "- financial_record_delete：删除普通经营收支记录；用户说删掉某笔财务流水、删除某笔经营收支，也按此意图处理；源单据生成的记录不能直接删除。\n"
        "- financial_record_pay：登记未结清收入/支出记录收款、付款或结清；用户说客户应收收到了、张三还款、把某笔应付用某支付方式结清，也按此意图处理；写入前需要确认。\n"
        "- account_query：查询资金账户、账户余额、账户类型和启停状态。\n"
        "- account_transaction_query：查询某个资金账户的账户流水、交易记录、余额变动和来源。\n"
        "- account_create：创建资金账户；用户说新增收款账户、建个微信账户、添加银行卡账户，也按此意图处理；不调整余额。\n"
        "- account_update：更新资金账户资料；用户说改账户名称、类型、开户机构、户名、状态或备注，也按此意图处理；刚查过唯一账户后说把这个账户停用，账户可为空由上下文补全；不调整余额。\n"
        "- account_adjust：手工调整资金账户余额；用户说补录余额、给某账户加钱或扣钱，也按此意图处理；刚查过唯一账户后说给这个账户加钱，账户可为空由上下文补全；写入前需要确认。\n"
        "- todo_query：查询待办、待处理单据、需要跟进的事项。\n"
        "- profile_query：查询当前登录账号资料、姓名、手机号、角色、公司和权限摘要。\n"
        "- profile_update：更新当前登录账号姓名、手机号或公司名称；用户在个人资料页说把这里手机号/姓名/公司名称改成某值，也按此意图处理；写入前需要确认；不修改密码和权限。\n"
        "- profile_password_update：修改当前登录账号密码；用户说把我的密码改成、修改登录密码，也按此意图处理；写入前需要确认，不回显密码。\n"
        "- admin_user_query：查询后台账号、角色、启停状态和权限归属；用户问谁有某个权限、某账号是什么角色，也按此意图处理。\n"
        "- admin_user_create：创建后台登录账号；用户说新增后台账号、开个销售/财务/仓管账号，也按此意图处理；写入前需要确认，不修改已有账号。\n"
        "- admin_user_update：更新后台账号姓名、手机号、角色或启停状态；用户说把某账号改成财务、停用某账号，也按此意图处理；刚查过唯一后台账号后说把这个用户停用，账号可为空由上下文补全；写入前需要确认，不重置密码。\n"
        "- admin_user_password_reset：重置后台账号密码；用户说帮某账号重置密码、改登录密码，也按此意图处理；刚查过唯一后台账号后说给这个账号重置密码，账号可为空由上下文补全；写入前需要确认，不回显新密码。\n"
        "- admin_user_permission_update：新增、移除或替换后台账号权限明细；用户说给某账号加库存权限、去掉财务权限，也按此意图处理；刚查过唯一后台账号后说给这个用户加库存权限，账号可为空由上下文补全；写入前需要确认。\n"
        "- platform_company_query：平台管理员查询客户公司、门店公司开通状态、试用/正式/停用状态和公司管理员账号摘要；普通门店账号无权使用。\n"
        "- platform_company_create：平台管理员开通客户公司；用户说开通门店公司、开户注册、创建客户公司时也按此意图处理；写入前需要确认，不回显初始密码。\n"
        "- platform_company_update：平台管理员更新客户公司名称、试用/正式/停用状态、试用截止时间或备注；刚查过唯一客户公司后说把这家公司转正式，客户公司可为空由上下文补全；写入前需要确认。\n"
        "- platform_company_admin_password_reset：平台管理员重置客户公司管理员密码；刚查过唯一客户公司后说重置这家公司管理员密码，客户公司可为空由上下文补全；写入前需要确认，不回显新密码。\n"
        "- navigation_order_query：查询当前账号页面导航顺序；用户说导航怎么排、菜单顺序是什么，也按此意图处理。\n"
        "- navigation_order_update：调整当前账号页面导航顺序；用户说把财务放前面、销售排第一、导航顺序改成某个顺序，也按此意图处理；只影响个人页面导航，不影响业务数据。\n"
        "- audit_log_query：查询审计日志、最近谁操作过某类资料或单据。\n"
        "- business_settings_query：查询库存预警值、财务收支分类、支付方式等经营参数。\n"
        "- business_settings_update：更新经营参数；用户说修改库存预警值、新增/删除收支分类、调整支付方式，也按此意图处理。\n"
        "- purchase_order_draft：创建采购下单草稿；用户说订货、进货、向厂家订几辆车，也按此意图处理；只保存草稿，不确认下单。\n"
        "- purchase_order_draft_update：修改已有采购下单草稿；用户说给采购草稿改供应商、改数量、改进价、加采购明细，也按此意图处理；刚列出唯一草稿后说把这张草稿数量改成几辆，单号可为空由上下文补全；只更新草稿，不确认下单。\n"
        "- purchase_order_confirm：确认已有采购下单草稿；用户说确认采购单、提交采购草稿、正式下单，也按此意图处理；刚列出唯一草稿后说确认这张草稿，单号可为空由上下文补全；写入前需要确认，会生成应付记录。\n"
        "- stock_in_draft：根据文字创建入库草稿；用户说做一张入库单、生成入库草稿、到货先录一张入库单，也按此意图处理；只保存草稿，不增加库存。\n"
        "- stock_in_draft_update：修改已有入库草稿；用户说给入库草稿补车架号、改供应商、改仓库、改入库明细，也按此意图处理；只更新草稿，不增加库存。\n"
        "- stock_in_confirm：确认已有入库草稿；用户说确认入库单、提交入库草稿、正式入库，也按此意图处理；刚列出唯一草稿后说确认这张入库草稿，单号可为空由上下文补全；写入前需要确认，会写入库存和车架号台账。\n"
        "- purchase_order_mark_inbound：把已下单采购单标记为已入库；用户说采购单到货了、标记采购单已入库、厂家送来了、订的车到了、这批货收到了，也按此意图处理；只更新采购下单状态，不增加库存，写入前需要确认。\n"
        "- purchase_return_draft：创建采购退货草稿；用户说退给供应商、供应商退货，也按此意图处理；只保存草稿，不确认退货。\n"
        "- purchase_return_draft_update：修改已有采购退货草稿；用户说给采购退货草稿改供应商、改仓库、改数量、改进价、补车架号，也按此意图处理；只更新草稿，不扣库存。\n"
        "- purchase_return_confirm：确认已有采购退货草稿；用户说确认采购退货单、提交采购退货草稿、正式退货，也按此意图处理；刚列出唯一草稿后说确认这张采购退货草稿，单号可为空由上下文补全；写入前需要确认，会扣减库存并生成应收退款记录。\n"
        "- purchase_exchange_draft：创建采购换货草稿；用户说供应商换货、退回一辆再换回一辆，也按此意图处理；只保存草稿，不确认换货。\n"
        "- purchase_exchange_draft_update：修改已有采购换货草稿；用户说给采购换货草稿改供应商、改数量、改差额、改换出/换入车型，也按此意图处理；只更新草稿，不调整库存。\n"
        "- purchase_exchange_confirm：确认已有采购换货草稿；用户说确认采购换货单、提交采购换货草稿、正式换货，也按此意图处理；刚列出唯一草稿后说确认这张采购换货草稿，单号可为空由上下文补全；写入前需要确认，会调整换出/换入库存并可能生成补退差额记录。\n"
        "- stock_out_draft：创建销售出库草稿；用户说开单、卖给客户、给客户出一辆车，也按此意图处理；只保存草稿，不确认出库。\n"
        "- stock_out_draft_update：修改已有销售出库草稿；用户说改客户、改数量、改售价、补车架号、加销售明细，也按此意图处理；只更新草稿，不扣库存。\n"
        "- stock_out_confirm：确认已有销售出库草稿；用户说确认出库单、提交销售出库草稿、正式出库，也按此意图处理；刚列出唯一草稿后说确认这张销售出库草稿，单号可为空由上下文补全；写入前需要确认，会扣减库存并生成收款/应收记录。\n"
        "- sales_return_draft：创建销售退货草稿；用户说客户退货、给客户退车，也按此意图处理；只保存草稿，不确认退货。\n"
        "- sales_return_draft_update：修改已有销售退货草稿；用户说给销售退货草稿改客户、改数量、改售价、补车架号、改原出库单，也按此意图处理；只更新草稿，不回库存。\n"
        "- sales_return_confirm：确认已有销售退货草稿；用户说确认销售退货单、提交销售退货草稿、正式退货，也按此意图处理；刚列出唯一草稿后说确认这张销售退货草稿，单号可为空由上下文补全；写入前需要确认，会回库存并生成应退货款记录。\n"
        "- sales_exchange_draft：创建销售换货草稿；用户说客户换货、给客户换车、原销售车辆换成另一辆，也按此意图处理；只保存草稿，不确认换货；以旧换新、旧车抵扣、旧车置换不是销售换货，输出 unknown。\n"
        "- sales_exchange_draft_update：修改已有销售换货草稿；用户说给销售换货草稿改客户、改数量、改差额、补换出/换入车架号、改原出库单或换入车型，也按此意图处理；只更新草稿，不调整库存。\n"
        "- sales_exchange_confirm：确认已有销售换货草稿；用户说确认销售换货单、提交销售换货草稿、正式换货，也按此意图处理；刚列出唯一草稿后说确认这张销售换货草稿，单号可为空由上下文补全；写入前需要确认，会调整换出/换入库存并可能生成补退差额记录。\n"
        "- capability_help：用户询问你会做什么、系统支持什么、如何使用 AI 助手/AI 助理。\n"
        "- general_chat：普通对话。\n"
        "- unknown：无法判断。\n"
        "工具取值：stock_in_auto、vehicle_inventory_lookup、financial_summary_lookup、"
        "finance_detail_lookup、business_overview_lookup、product_info_lookup、product_brand_lookup、knowledge_base_lookup、file_upload_policy_lookup、knowledge_article_create、knowledge_article_delete、risk_boundary_guard、product_create、product_update、product_delete、vehicle_type_order_lookup、vehicle_type_order_update、color_group_lookup、color_group_create、color_group_update、color_group_delete、warehouse_lookup、warehouse_create、warehouse_update、warehouse_delete、"
        "purchase_detail_lookup、sales_detail_lookup、inventory_risk_lookup、inventory_unit_transfer、inventory_stocktake、"
        "vehicle_status_lookup、vehicle_inspection_pending_lookup、vehicle_inspection_task_lookup、vehicle_inspection_task_create、vehicle_inspection_cancel、vehicle_inspection_result_update、vehicle_inspection_result_revert、vehicle_owner_bind、vehicle_plate_lookup、vehicle_plate_update、vehicle_plate_schedule_update、vehicle_plate_revert、document_list_lookup、document_status_lookup、document_draft_delete、"
        "counterparty_lookup、counterparty_create、counterparty_update、counterparty_delete、receivable_payable_lookup、financial_statement_lookup、todo_lookup、"
        "financial_record_create、financial_record_update、financial_record_delete、financial_record_pay、account_lookup、account_transaction_lookup、account_create、account_update、account_adjust、"
        "profile_lookup、profile_update、profile_password_update、admin_user_lookup、admin_user_create、admin_user_update、admin_user_password_reset、admin_user_permission_update、platform_company_lookup、platform_company_create、platform_company_update、platform_company_admin_password_reset、navigation_order_lookup、navigation_order_update、audit_log_lookup、business_settings_lookup、business_settings_update、"
        "purchase_order_draft_create、purchase_order_draft_update、purchase_order_confirm、stock_in_draft_create、stock_in_draft_update、stock_in_confirm、purchase_order_mark_inbound、purchase_return_draft_create、purchase_return_draft_update、purchase_return_confirm、purchase_exchange_draft_create、purchase_exchange_draft_update、purchase_exchange_confirm、"
        "stock_out_draft_create、stock_out_draft_update、stock_out_confirm、sales_return_draft_create、sales_return_draft_update、sales_return_confirm、sales_exchange_draft_create、sales_exchange_draft_update、sales_exchange_confirm，或 null。\n"
        f"{_format_main_agent_tool_contracts()}\n"
        "参数建议：\n"
        '- 用户问“这个月赚了多少钱/利润/净赚”时，输出 '
        '{"intent":"finance_query","tool_name":"financial_summary_lookup",'
        '"arguments":{"period":"this_month","metric":"net_income"}}。\n'
        '- 用户问“这个月收入多少”时，metric 为 "income"；问“支出多少”时，metric 为 "expense"。\n'
        '- 用户问收入明细、支出明细、收支流水、财务流水、未结清明细时，输出 tool_name "finance_detail_lookup"，'
        'arguments {"period":"today/this_month/last_month","entry_type":"全部/收入/支出","status":"全部/已结清/未结清","query":"关键词或null"}。\n'
        '- 用户把“流水”打成“留水”“流谁”“流氺”等明显同音错字时，仍按 finance_detail_query 处理，query 通常为 null。\n'
        '- 用户问“帮我查辆车/查个车”时，输出 tool_name "vehicle_inventory_lookup"，arguments {"scope":"filtered","query":null}，由工具追问车型、颜色、车架号或商品名称。\n'
        '- 用户问“库存里有多少车”时，输出 tool_name "vehicle_inventory_lookup"，'
        'arguments {"scope":"all","query":null}；问具体车型时，query 只放车型、颜色或车架号。\n'
        '- 用户在库存弹窗或车型上下文中问“这个颜色库存多少/当前颜色有哪些车架号”，也属于库存查询，query 可为空，由上下文补全车型和颜色。\n'
        '- 用户问“金戈银白有哪些车架号能卖/这款车可出库车架号有哪些”时，输出 tool_name "vehicle_inventory_lookup"，'
        'arguments {"scope":"filtered","query":"金戈 银白","include_available_frame_numbers":true}；'
        '如果上下文无法确定“这款车”，query 填 null，由工具追问。\n'
        '- 用户直接说“查车架号 LBUDWDTE2T1778301”时，输出 tool_name "vehicle_inventory_lookup"，'
        'arguments {"scope":"filtered","query":"LBUDWDTE2T1778301","include_available_frame_numbers":false}。\n'
        '- 用户问“帮我看一下这辆车有红色吗/帮我看一下这辆车或那辆车有红色吗”且上下文无法确定指代车辆时，输出 '
        '{"intent":"inventory_query","tool_name":"vehicle_inventory_lookup","arguments":{"scope":"filtered","query":null}}；'
        '如果最近对话或页面上下文能确定车型，则 query 放“车型 红色”。\n'
        '- 用户上传图片并问“库存里有没有这辆车/帮我看一下这台车在不在库存”时，'
        '输出 inventory_query 和 tool_name "vehicle_inventory_lookup"，不要判为 stock_in；'
        'arguments {"query":"用户原文","scope":"filtered"}。\n'
        '- 用户问低库存、快没了、库存预警、缺货、断货、没货、库存风险、资料缺失、资料不全、缺图片、缺价格时，输出 tool_name "inventory_risk_lookup"，'
        'arguments {"scope":"all/low_stock/out_of_stock/missing_profile","query":"车型关键词或null"}；'
        '快没了/低库存/库存预警填 low_stock，断货/没货/缺货填 out_of_stock，资料不全/缺图片/缺价格填 missing_profile，泛问库存风险填 all。\n'
        '- 用户要求库存车辆调拨、把车架号某某调到某仓库、把这辆车调到北区仓、把这几辆车移到北区仓时，输出 tool_name "inventory_unit_transfer"，'
        'arguments {"query":"车辆线索或null","frame_numbers":["车架号"],"target_warehouse_name":"目标仓库或null","remark":"备注或null"}；'
        '刚查过唯一车辆或车架号后继续说“把这辆车调到北区仓”时，query/frame_numbers 可先填空，由上下文补全；如果缺车辆或目标仓库，仍输出此工具，由工具追问；不要把已接入的单车调拨判为 risk_boundary。\n'
        '- 用户要求库存盘点、盘盈、盘亏、某车型某颜色实际还有几辆、盘点这个车型实际还有3台时，输出 tool_name "inventory_stocktake"，'
        'arguments {"query":null或"车型线索","product_query":"车型或商品名或null","sku_id":null或"SKU ID","color":"颜色或null","actual_quantity":实际数量或null,"frame_numbers":["盘亏需冲减的车架号"],"remark":"备注或null"}；'
        '刚查过唯一车型后继续说“盘点这个车型实际还有3台/这款车实际还有3台”，或在库存弹窗选中颜色后说“盘点这个颜色实际还有3台”时，'
        'query/product_query/color 可先填空，由上下文补全；如果缺车型/商品或实际数量，仍输出此工具，由工具追问；不要把已接入的库存盘点判为 risk_boundary。\n'
        '- 用户问“这辆车手续办到哪了/上牌好了没/验车回来了吗/车架号某某的状态/客户某某那辆车到哪一步了”时，输出 tool_name "vehicle_status_lookup"，'
        'arguments {"query":"车架号/客户/车型或null","step":null或"payment/profile/inspection_dispatch/inspection_return/plate_selection/completion"}。'
        '如果用户问具体车辆整体进度，step 通常为 null；如果问上牌流程车辆列表，使用 vehicle_plate_lookup；如果问待安排验车车辆列表，使用 vehicle_inspection_pending_lookup。\n'
        '- 用户问哪些车待验车、还没安排验车的车、待验车车辆列表时，输出 tool_name "vehicle_inspection_pending_lookup"，'
        'arguments {"query":"客户/车型/车架号/出库单号或null"}；查询待安排验车车辆不要误判为安排验车任务。\n'
        '- 用户问哪些车待选号、还没上牌、已选号的车、上牌车辆列表、已上牌待寄牌时，输出 tool_name "vehicle_plate_lookup"，'
        'arguments {"query":"客户/车型/车架号/出库单号或null","status":"全部/pending/numbered/plated/unplated"}；'
        '待选号填 pending，已选号/待上牌填 numbered，已上牌待寄牌填 plated，还没上牌填 unplated。\n'
        '- 用户问有哪些验车任务、验车任务安排、最近验车任务列表、已安排的验车任务时，输出 tool_name "vehicle_inspection_task_lookup"，'
        'arguments {"status":"全部/scheduled/in_progress/completed/canceled"}；查询任务列表不要误判为安排验车任务。\n'
        '- 用户要求安排验车、派检、把某车送某检测场验车时，输出 tool_name "vehicle_inspection_task_create"，'
        'arguments {"query":"客户/车型/单号或null","frame_numbers":["车架号"],"inspection_site_name":"检测场或null","inspector_name":"检测人或null","scheduled_at":"ISO时间或null","remark":"备注或null"}。'
        '例如“把车架号 L6T00000000008811 安排到城东检测场验车，检测人代办王，4月5日9点”，输出 '
        '{"intent":"vehicle_inspection_task_create","tool_name":"vehicle_inspection_task_create","arguments":{"frame_numbers":["L6T00000000008811"],"inspection_site_name":"城东检测场","inspector_name":"代办王","scheduled_at":"2026-04-05T09:00:00+08:00"}}。'
        '如果缺车辆、检测场或检测人，仍输出此工具，由工具追问。\n'
        '- 用户要求取消验车预约、取消派检、撤销已安排验车，例如“取消车架号 L6T00000000008811 的验车预约/这辆车先不要验车了”，输出 tool_name "vehicle_inspection_cancel"，'
        'arguments {"query":"客户/车型/单号或null","frame_number":"车架号或null"}。'
        '如果缺车辆，仍输出 vehicle_inspection_cancel，由工具追问；如果用户只是回复“取消/不用了/别执行”且当前有待确认操作，这是取消待确认，不是业务验车取消。\n'
        '- 用户要求提交验车结果、标记验车通过/没过/不合格时，输出 tool_name "vehicle_inspection_result_update"，'
        'arguments {"query":"客户/车型/单号或null","frame_number":"车架号或null","result":"passed/failed","result_remark":"备注或null"}。'
        '例如“车架号 L6T00000000008811 验车通过了”，输出 '
        '{"intent":"vehicle_inspection_result_update","tool_name":"vehicle_inspection_result_update","arguments":{"frame_number":"L6T00000000008811","result":"passed"}}；'
        '“车架号 L6T00000000008811 验车没过，灯光不合格” result="failed", result_remark="灯光不合格"。'
        '刚查过某辆车后，用户说“这台车验车通过了/这辆车验车没过”，仍输出此工具，frame_number/query 可为 null，由上下文补全。'
        '如果只是问“验车回来了吗/验车状态”，这是查询，仍用 vehicle_status_lookup；只有表达“通过了/没过/提交结果/标记结果”才更新。\n'
        '- 用户要求撤销/回退验车结果，例如“撤销车架号 L6T00000000008811 的验车结果/刚才验车结果标错了，撤回”，输出 tool_name "vehicle_inspection_result_revert"，'
        'arguments {"query":"客户/车型/单号或null","frame_number":"车架号或null"}。'
        '如果缺车辆，仍输出 vehicle_inspection_result_revert，由工具追问；如果已有上牌进度，工具会按系统规则拦截并说明原因。\n'
        '- 用户要求给已出库车辆绑定车主/客户档案、补齐车主资料时，输出 tool_name "vehicle_owner_bind"，'
        'arguments {"query":"客户/车型/单号或null","frame_number":"车架号或null","owner_name":"客户/车主档案名称或null"}。'
        '例如“把车架号 L6T00000000008811 的车主资料绑定张三客户”，输出 '
        '{"intent":"vehicle_owner_bind","tool_name":"vehicle_owner_bind","arguments":{"frame_number":"L6T00000000008811","owner_name":"张三客户"}}。'
        '如果只是问“资料齐了吗/车主是谁”，这是查询，仍用 vehicle_status_lookup 或 counterparty_lookup；只有表达绑定/关联/设为车主才更新。\n'
        '- 用户要求更新上牌进度、标记已选号、登记车牌号、标记牌照已邮寄时，输出 tool_name "vehicle_plate_update"，'
        'arguments {"query":"客户/车型/单号或null","frame_number":"车架号或null","action":"number_picked/record_plate/ship_plate","plate_number":"车牌号或null"}。'
        '例如“车架号 L6T00000000008811 车牌号沪A08811上好了”，输出 '
        '{"intent":"vehicle_plate_update","tool_name":"vehicle_plate_update","arguments":{"frame_number":"L6T00000000008811","action":"record_plate","plate_number":"沪A08811"}}；'
        '“车架号 L6T00000000008811 选号好了” action="number_picked"；“车架号 L6T00000000008811 牌照寄出了” action="ship_plate"。'
        '刚查过某辆车后，用户说“这辆车车牌号沪A08811上好了/这辆车牌照寄出了”，仍输出此工具，frame_number/query 可为 null，由上下文补全。'
        '如果只是问“上牌好了没”，这是查询，仍用 vehicle_status_lookup；只有表达“已经/帮我标记/登记/录入”才更新。\n'
        '- 用户要求预约选号、修改选号预约时间/检测场、取消选号预约，例如“给车架号 L6T00000000008811 预约明天到城东检测场选号/把选号时间改到4月5日9点/取消选号预约”，输出 tool_name "vehicle_plate_schedule_update"，'
        'arguments {"query":"客户/车型/单号或null","frame_number":"车架号或null","scheduled_at":"ISO时间或null","inspection_site_name":"检测场或null","clear_schedule":true或false}。'
        '设置预约时 scheduled_at 和 inspection_site_name 都要尽量抽取；取消或清空预约时 clear_schedule=true，scheduled_at 和 inspection_site_name 可为 null。'
        '如果缺车辆、设置预约缺时间或检测场，仍输出 vehicle_plate_schedule_update，由工具追问。\n'
        '- 用户要求回退上牌进度、撤销选号、撤销上牌、撤销号牌邮寄，例如“撤销车架号 L6T00000000008811 的号牌邮寄/车牌录错了退回已选号/撤销选号”，输出 tool_name "vehicle_plate_revert"，'
        'arguments {"query":"客户/车型/单号或null","frame_number":"车架号或null","action":"revert_number_picked/revert_plate_number/revert_plate_shipment或null"}。'
        '撤销选号/退回待选号 action="revert_number_picked"；撤销上牌/车牌录错/退回已选号 action="revert_plate_number"；撤销号牌邮寄/退回已上牌 action="revert_plate_shipment"。'
        '如果缺车辆或缺要回退的进度，仍输出 vehicle_plate_revert，由工具追问。\n'
        '- 用户问商品资料、车型参数、颜色、售价、批发价时，输出 tool_name "product_info_lookup"，'
        'arguments {"query":"商品/车型关键词或null","product_type":"全部/整车/电池/配件","include_cost":true或false}。\n'
        '- 用户问系统里有哪些品牌、整车品牌列表、电池有哪些品牌、配件品牌时，输出 tool_name "product_brand_lookup"，'
        'arguments {"product_type":"全部/整车/电池/配件"}；这是品牌列表查询，不要误判为查询某一个商品资料。\n'
        '- 用户问系统规则、AI 权限、业务流程、某功能怎么用时，输出 tool_name "knowledge_base_lookup"，'
        'arguments {"query":"用户原文","mode":"answer","source":"全部"}。'
        '用户问“现在知识库里有哪些规则/列一下 AI 记住的知识/自定义知识有哪些”时仍用 knowledge_base_lookup，但 mode="list"；'
        '如果明确问自定义知识，source="自定义"，明确问内置知识，source="内置"，否则 source="全部"；'
        '用户在知识库页问“这个知识是什么/这条规则是什么/这个 SOP 怎么写的”时，仍输出 knowledge_base_lookup，query 可为 null，由上下文补全。\n'
        '- 用户要求新增或更新 AI 知识库、自定义门店 SOP、让 AI 以后记住某条经营规则，例如“记一条交车 SOP：交车前必须核对电池编号”或“记一条知识，标题交车 SOP，内容交车前必须核对电池编号”，输出 tool_name "knowledge_article_create"，'
        'arguments {"key":null或"知识键","title":"标题或规则名","content":"完整规则内容","tags":["标签"]}；缺标题或内容也要选择此工具，由工具追问。\n'
        '- 用户要求删除 AI 知识库里的自定义知识、移除某条 SOP、不要再按某条规则回答，例如“删除知识 交车 SOP”，输出 tool_name "knowledge_article_delete"，'
        'arguments {"key":"知识键或标题或null","query":"用户提供的知识标题/关键词或null"}；'
        '用户在知识库页说“删除这个知识/删掉这条规则/不要再按这个规则回答”时也输出此工具，key/query 可为 null，由上下文补全；缺目标也要选择此工具，由工具追问。\n'
        '- 用户要求直接审批付款、调整库存、批量改价、作废关键业务数据等尚未接入或必须人工处理的高风险动作时，输出 '
        'tool_name "risk_boundary_guard"，arguments {"action":"用户想执行的动作","reason":"风险原因"}。\n'
        '- 用户要求新增/创建/录入商品、车型、电池、配件资料，或说“上个新车型/建个车型档案/录辆新车/上架电池/录入配件”时，输出 tool_name "product_create"，'
        'arguments {"product_type":"整车/电池/配件","brand":"品牌或null","model_name":"车型或商品名或null","compatible_model":"所属车型或null","vehicle_category":"两轮车/三轮车或null","vehicle_type":"休闲/三开/半棚/全棚或null","battery_spec":"电池规格或null","colors":["颜色"],"cost_price":成本或null,"sale_price":零售价或null,"wholesale_price":批发价或null,"image_url":"主图URL或对象key或null"}。\n'
        '- 例如“帮我上个新车型，品牌金彭，车型金戈150-409D5，三轮车，三开，颜色银白”，输出 '
        '{"intent":"product_create","tool_name":"product_create","arguments":{"product_type":"整车","brand":"金彭","model_name":"金戈150-409D5","vehicle_category":"三轮车","vehicle_type":"三开","colors":["银白"]}}。'
        '如果用户只说“建个车型档案/录辆新车”但缺品牌、车型、车辆大类或颜色，仍输出 product_create，由工具追问。\n'
        '- 用户要求修改商品资料、把某款车售价/批发价/成本价/状态/库存预警值/主图/品牌/车型名/电池规格改掉时，输出 tool_name "product_update"，'
        'arguments {"query":"原车型/商品名/规格或null","product_type":"全部/整车/电池/配件","brand":"品牌或null","model_name":"新车型或商品名或null","compatible_model":"所属车型或null","vehicle_category":"两轮车/三轮车或null","vehicle_type":"休闲/三开/半棚/全棚或null","motor_power":数字或null,"battery_spec":"电池规格或null","stock_warning":数字或null,"cost_price":成本或null,"sale_price":零售价或null,"wholesale_price":批发价或null,"image_url":"主图URL或对象key或null","status":"在售/停售或null"}。'
        '例如“把金戈150-409D5 售价改成3500”，输出 '
        '{"intent":"product_update","tool_name":"product_update","arguments":{"query":"金戈150-409D5","product_type":"整车","sale_price":3500}}；'
        '例如“把金戈150-409D5 主图改成 https://example.com/jinge.jpg”，输出 '
        '{"intent":"product_update","tool_name":"product_update","arguments":{"query":"金戈150-409D5","product_type":"整车","image_url":"https://example.com/jinge.jpg"}}；'
        '用户说“这款车停售/把金戈150停售”时 status="停售"。'
        '刚查过唯一一个商品或车型后继续说“把这款车停售/把这个商品售价改成3500”时，query 可先填 null，由上下文补全。'
        '如果用户只说“改一下商品资料/改个价格/补张图片”但缺对象或具体字段，仍输出 product_update，由工具追问；批量调价、调整库存、删除商品不要用此工具。\n'
        '- 用户要求删除商品资料、删除车型、删掉某商品、移除某配件时，输出 tool_name "product_delete"，'
        'arguments {"query":"车型/商品名/规格或null","product_type":"全部/整车/电池/配件"}；'
        '刚查过唯一一个商品或车型后继续说“删除这个商品/删掉这款车”时，query 可先填 null，由上下文补全；如果缺要删除的商品，仍输出 product_delete，由工具追问；不要把已接入的商品删除判为 unknown 或 risk_boundary。\n'
        '- 用户询问当前车型分类顺序、三轮车分类怎么排、车型分类谁排第一时，输出 tool_name "vehicle_type_order_lookup"，'
        'arguments {}；这是查询类操作，不需要确认。\n'
        '- 用户要求调整三轮车车型分类显示顺序、把休闲排第一、三开排第二、车型分类顺序改成休闲/三开/半棚/全棚时，输出 tool_name "vehicle_type_order_update"，'
        'arguments {"ordered_types":["休闲","三开","半棚","全棚"],"move_key":null,"position":null}；'
        '如果只说“把休闲排第一”，arguments {"ordered_types":[],"move_key":"休闲","position":1}；'
        '如果缺顺序或分类，仍输出 vehicle_type_order_update，由工具追问；只调整显示顺序，不影响商品资料和库存。\n'
        '- 用户问颜色组、某品牌有哪些颜色组、颜色组里有哪些颜色时，输出 tool_name "color_group_lookup"，'
        'arguments {"query":"颜色组/颜色关键词或null","brand":"品牌或null"}。\n'
        '- 用户要求新增/创建颜色组时，输出 tool_name "color_group_create"，'
        'arguments {"brand":"品牌或null","name":"颜色组名称或null","colors":["颜色"]}；缺品牌或名称也要选择此工具，由工具追问。\n'
        '- 用户要求修改颜色组、给颜色组加颜色、移除颜色、改颜色组名称或品牌时，输出 tool_name "color_group_update"，'
        'arguments {"query":"颜色组名称/颜色/关键词或null","lookup_brand":"用于限定查找的品牌或null","brand":"新品牌或null","name":"新名称或null","colors":["完整替换颜色"],"add_colors":["新增颜色"],"remove_colors":["移除颜色"]}；'
        '如果只是“加颜色/删颜色”，优先用 add_colors/remove_colors，不要把原有颜色漏掉。刚查过唯一一个颜色组后继续说“给这个颜色组加红色/从当前颜色组移除白色”时，query 可先填 null，由上下文补全。\n'
        '- 用户要求删除颜色组、移除某颜色组时，输出 tool_name "color_group_delete"，'
        'arguments {"query":"颜色组名称/颜色/关键词或null","lookup_brand":"品牌或null"}；刚查过唯一一个颜色组后继续说“删除这个颜色组/移除当前颜色组”时，query 可先填 null，由上下文补全；缺颜色组也要选择此工具，由工具追问。\n'
        '- 用户问仓库列表、默认仓库、仓库地址/联系人/电话时，输出 tool_name "warehouse_lookup"，'
        'arguments {"query":"仓库名或null"}。\n'
        '- 用户要求新增仓库、创建仓库、加个仓库、建个门店仓时，输出 tool_name "warehouse_create"，'
        'arguments {"name":"仓库名称或null","contact_name":"联系人或null","contact_phone":"电话或null","address":"地址或null","status":"启用或停用","is_default":true或false,"remark":"备注或null"}。'
        '例如“新增仓库，名称城南仓库，联系人王五，电话13900002222，地址城南路8号”，输出 '
        '{"intent":"warehouse_create","tool_name":"warehouse_create","arguments":{"name":"城南仓库","contact_name":"王五","contact_phone":"13900002222","address":"城南路8号","status":"启用","is_default":false}}。'
        '如果用户只说“新增仓库/加个仓库”但缺仓库名称，仍输出 warehouse_create，由工具追问。'
        '如果用户要求删除仓库或调整仓库库存，不要用此工具。\n'
        '- 用户要求修改仓库资料、把仓库电话/联系人/地址/名称/备注改掉、启用或停用仓库、设置默认仓库时，输出 tool_name "warehouse_update"，'
        'arguments {"query":"原仓库名、联系人、电话或关键词或null","name":"新仓库名或null","contact_name":"联系人或null","contact_phone":"电话或null","address":"地址或null","status":"启用/停用或null","is_default":true/false/null,"remark":"备注或null"}。'
        '例如“把城南仓库电话改成13900003333”，输出 '
        '{"intent":"warehouse_update","tool_name":"warehouse_update","arguments":{"query":"城南仓库","contact_phone":"13900003333"}}。'
        '刚查过唯一一个仓库后继续说“把这个仓库停用/把当前仓库设为默认仓库”时，query 可先填 null，由上下文补全。'
        '如果用户只说“改一下仓库”但没说仓库或改什么，仍输出 warehouse_update，由工具追问。\n'
        '- 用户要求删除仓库、移除仓库，例如“删除城南仓库/把北区仓删掉/移除这个仓库”，输出 tool_name "warehouse_delete"，'
        'arguments {"query":"仓库名、联系人、电话或关键词或null"}。'
        '刚查过唯一一个仓库后继续说“删除这个仓库/移除当前仓库”时，query 可先填 null，由上下文补全；如果缺仓库，仍输出 warehouse_delete，由工具追问；删除默认仓库或仍有在库车辆的仓库时，工具会按系统规则拦截并说明原因。\n'
        '- 用户问采购明细、入库明细、到货明细、采购退货、采购换货、供应商退换货，或问“这个月采购下单订了多少辆/采购金额多少”时，输出 tool_name "purchase_detail_lookup"，'
        'arguments {"period":"today/this_month/last_month","document_type":"全部/采购下单/入库单/采购退货/采购换货","mode":"detail/summary","status":"状态或null","query":"供应商/单号/关键词或null"}；问“多少、统计、合计、金额、数量”时 mode=summary。\n'
        '- 用户问销售明细、出库明细、批发明细、零售明细、销售退货、销售换货、客户退换货，或问“本月批发出库多少辆/这个月卖了多少/张三买过什么车/给张三卖过什么车/张三客户哪些车能退”时，输出 tool_name "sales_detail_lookup"，'
        'arguments {"period":"today/this_month/last_month","document_type":"全部/销售出库/销售退货/销售换货","mode":"detail/summary/returnable","outbound_type":"全部/批发/零售/其他","status":"状态或null","query":"客户/单号/关键词或null"}；问“卖了多少、销售额、统计、合计、金额、数量”时 mode=summary；问“哪些单能退、哪些车能退、可退货”时 mode=returnable，并把客户名放入 query。\n'
        '- 用户问“某客户欠我多少钱/谁还欠我钱/张三尾款还差多少/尾款还剩多少/还有哪些应收/账没清的有哪些/我还欠供应商多少钱/某供应商应付多少”时，输出 tool_name "receivable_payable_lookup"，'
        'arguments {"entry_type":"收入或支出或全部","counterparty_name":"对象名或null"}。'
        '用户说“欠我/应收/谁还没付/尾款还差/尾款还剩”时 entry_type 为 "收入"；说“我欠/应付/该付供应商”时 entry_type 为 "支出"；只问未结清/账没清/账龄时 entry_type 为 "全部"。'
        '注意：“尾款还差多少/还剩多少”是查询 receivable_payable_lookup；只有“尾款收了/尾款结了/尾款微信收了”才是 financial_record_pay。\n'
        '- 用户问“张三客户对账单/和某供应商对一下账/某客户往来账明细/这个月某客户对账”时，输出 tool_name "financial_statement_lookup"，'
        'arguments {"counterparty_name":"客户或供应商名称或null","period":"全部/today/this_month/last_month"}。'
        '如果缺客户或供应商，仍输出 financial_statement_lookup，由工具追问；不要误判为普通欠款汇总。\n'
        '- 用户刚查过某个客户或供应商后继续问“他欠我多少钱/和他对一下账/他买过哪些车/给他卖过什么/这个供应商采购明细”，'
        '仍按对应的 receivable_payable_lookup、financial_statement_lookup、sales_detail_lookup 或 purchase_detail_lookup；对象参数可先填 null，由上下文补全。\n'
        '- 用户要求创建普通财务收支、记一笔收入/支出、登记费用、收到一笔钱、付出一笔钱且不是在确认已有业务单据付款时，输出 tool_name "financial_record_create"，'
        'arguments {"entry_type":"收入或支出","category":"收支分类或null","amount":金额或null,"account_name":"账户名或null","counterparty_name":"往来对象或null","payment_method":"支付方式或null","status":"已结清或未结清","remark":"备注或null"}。'
        '常见分类：卖车收款/客户收款可用“零售收款”，批发收款用“批发收款”，杂项收入用“其他收入”；进货付款用“进货付款”，运费用“运费”，人工用“人工”，门店日常开销用“门店开销”，售后费用用“售后费用”，其他费用用“其他支出”。'
        '如果分类、金额或收支类型不明确，仍输出 financial_record_create，由工具追问。'
        '如果用户说“审批付款/确认某采购单付款”，不要用此工具，应按 risk_boundary 或后续已接入的单据结算能力处理。\n'
        '- 用户要求修改已有财务收支记录，例如“把 JY202605280001 那笔收入金额改成2800/把刚才那笔支出备注改成运费已核对/把某笔财务状态改成未结清”，输出 tool_name "financial_record_update"，'
        'arguments {"query":"流水号/往来对象/分类/关键词或null","record_no":"财务流水号或null","related_order_no":"关联单号或null","entry_type":"收入或支出或null","category":"收支分类或null","amount":金额或null,"account_name":"账户名或null","counterparty_name":"往来对象或null","handler_name":"经办人或null","payment_method":"支付方式或null","status":"已结清或未结清或null","remark":"备注或null"}。'
        '刚查过唯一一笔财务流水后继续说“把这笔金额改成/这笔状态改成”时，record_no 可先填 null，由上下文补全。'
        '如果缺少要修改的记录或缺少修改内容，仍输出 financial_record_update，由工具追问；删除/作废财务记录、调整账户余额、审批单据付款不要用此工具。\n'
        '- 用户要求删除普通财务收支记录，例如“删掉 JY202605280001 那笔财务流水/删除张三那笔经营收支”，输出 tool_name "financial_record_delete"，'
        'arguments {"query":"流水号/往来对象/分类/关键词或null","record_no":"财务流水号或null","related_order_no":"关联单号或null"}。'
        '刚查过唯一一笔财务流水后继续说“删掉这笔/删除这条流水”时，record_no 可先填 null，由上下文补全。'
        '如果缺少要删除的记录，仍输出 financial_record_delete，由工具追问；源单据生成的财务记录由工具返回不可直接删除；批量删除、作废、调整账户余额或审批付款不要用此工具。\n'
        '- 用户要求登记已有未结清收入/支出记录的收款、付款或结清，例如“张三客户那笔应收用微信结清/张三尾款微信收了/客户付了3200/把供应商甲那笔应付用微信结清/供应商甲付款2000/把运费那笔支出银行卡付清”，输出 tool_name "financial_record_pay"，'
        'arguments {"entry_type":"收入或支出","query":"客户/供应商/分类/关键词或null","record_no":"财务流水号或null","related_order_no":"关联单号或null","counterparty_name":"客户/供应商或往来对象或null","amount":收付款后累计登记金额或null,"payment_method":"支付方式或null","account_name":"资金账户或null","pay_full":true或false}。'
        '说“结清/付清/全款付了/收齐了”时 pay_full=true 且 amount 可以为 null，由工具按未结清金额结清；说“收了2000/付了2000/付款2000”时 amount=2000。'
        '用户说“应收/欠我/客户付款/张三还款/收到货款/尾款收了/尾款结了”时 entry_type="收入"；说“应付/我欠/供应商付款/支出付清”时 entry_type="支出"。'
        '刚查过唯一一笔财务流水后继续说“这笔应收用微信结清/这笔应付用银行卡结清”时，record_no 可先填 null，由上下文补全。不要把已有应收收款误判为新建普通收入记录。\n'
        '- 用户问“有哪些资金账户/账户余额多少/微信账户还有多少钱/收款账户列表”时，输出 tool_name "account_lookup"，'
        'arguments {"query":"账户名、账户类型或null"}；泛问账户列表或余额时 query 为 null，问具体账户时 query 放账户名或类型。\n'
        '- 用户问某个资金账户流水、交易记录、余额变动、钱是怎么进出的时，输出 tool_name "account_transaction_lookup"，'
        'arguments {"query":"账户名、账户类型或开户机构","limit":8}。'
        '例如“查一下门店微信账户流水”，输出 '
        '{"intent":"account_transaction_query","tool_name":"account_transaction_lookup","arguments":{"query":"门店微信","limit":8}}。'
        '刚查过唯一资金账户后继续说“看一下这个账户流水/看一下流水/最近交易记录”，query 可先填 null，由上下文补全；如果没有上下文且用户只说“查账户流水”但没说哪个账户，仍输出 account_transaction_lookup，query 填 null，由工具追问。\n'
        '- 用户要求创建资金账户、新增收款账户、建个微信/支付宝/银行卡/现金账户时，输出 tool_name "account_create"，'
        'arguments {"name":"账户名称或null","account_type":"银行卡/微信/支付宝/现金/其他或null","institution_name":"开户机构或null","account_holder":"户名或null","initial_balance":初始余额或0,"status":"启用或停用","remark":"备注或null"}。'
        '例如“新增一个微信收款账户，名称门店微信，初始余额100”，输出 '
        '{"intent":"account_create","tool_name":"account_create","arguments":{"name":"门店微信","account_type":"微信","initial_balance":100,"status":"启用"}}。'
        '如果用户只说“新增账户/建个收款账户”但缺账户名称或类型，仍输出 account_create，由工具追问。'
        '如果用户要求调整账户余额、补录余额、把账户加减多少钱，不要用 account_create，应使用 account_adjust。\n'
        '- 用户要求修改资金账户资料、把某账户名称/类型/开户机构/户名/状态/备注改掉，或说“停用门店微信账户”时，输出 tool_name "account_update"，'
        'arguments {"query":"原账户名、账户类型、机构或户名或null","name":"新账户名或null","account_type":"银行卡/微信/支付宝/现金/其他或null","institution_name":"开户机构或null","account_holder":"户名或null","status":"启用/停用或null","remark":"备注或null"}。'
        '例如“把门店微信账户停用”，输出 '
        '{"intent":"account_update","tool_name":"account_update","arguments":{"query":"门店微信","status":"停用"}}。'
        '刚查过唯一一个资金账户后继续说“把这个账户停用/把当前账户备注改成备用金”时，query 可先填 null，由上下文补全。'
        '如果用户只说“改一下账户”但没说账户或改什么，仍输出 account_update，由工具追问；调整余额不要用 account_update。\n'
        '- 用户要求调整资金账户余额、补录余额、给账户加钱或扣钱，例如“给门店微信账户补录收入2500/从现金账户扣掉100/门店微信账户余额调增500”，输出 tool_name "account_adjust"，'
        'arguments {"query":"账户名、账户类型、机构、户名或关键词或null","entry_type":"收入或支出或null","amount":金额或null,"occurred_at":"ISO时间或null","remark":"备注或null"}。'
        '账户加钱、调增、补录收入时 entry_type="收入"；扣钱、调减、支出时 entry_type="支出"。刚查过唯一一个资金账户后继续说“给这个账户加钱100/从这个账户扣掉50”时，query 可先填 null，由上下文补全；如果缺账户、方向或金额，仍输出 account_adjust，由工具追问。\n'
        '- 用户问“有哪些后台账号/谁有库存权限/张三账号是什么角色/某账号启用了吗”时，输出 tool_name "admin_user_lookup"，'
        'arguments {"query":"账号、姓名或null","role":"全部/超级管理员/店长/销售/财务/仓管","permission":"权限名称或null"}。'
        '权限口语包括库存、采购、销售、财务、用户、审计、仓库、验车上牌等。\n'
        '- 用户要求新增后台账号、创建员工账号、开通销售/财务/仓管账号时，输出 tool_name "admin_user_create"，'
        'arguments {"username":"登录账号或null","password":"初始密码或null","real_name":"姓名或null","phone":"手机号或null","role":"超级管理员|店长|销售|财务|仓管","status":"启用|停用"}。'
        '例如“新增后台账号，用户名 xiaoli，姓名小李，角色销售，初始密码 Sales-pass-2024”，输出 '
        '{"intent":"admin_user_create","tool_name":"admin_user_create","arguments":{"username":"xiaoli","real_name":"小李","role":"销售","password":"Sales-pass-2024","status":"启用"}}。'
        '如果缺登录账号、姓名或初始密码，仍输出 admin_user_create，由工具追问；重置密码、修改已有账号角色或权限不要用创建工具。\n'
        '- 用户要求修改已有后台账号资料、角色或启停状态时，输出 tool_name "admin_user_update"，'
        'arguments {"query":"登录账号/姓名/手机号或null","real_name":"新姓名或null","phone":"手机号或null","role":"超级管理员/店长/销售/财务/仓管或null","status":"启用/停用或null"}。'
        '例如“把小李账号角色改成财务”，输出 '
        '{"intent":"admin_user_update","tool_name":"admin_user_update","arguments":{"query":"小李","role":"财务"}}；'
        '“停用 xiaoli 这个后台账号” status="停用"。'
        '刚查过唯一一个后台账号后继续说“把这个用户停用/把这个员工改成财务”时，query 可先填 null，由上下文补全；如果缺账号或修改内容，仍输出 admin_user_update，由工具追问；重置密码、改权限明细不要用此工具。\n'
        '- 用户要求重置后台账号密码、修改某员工登录密码时，输出 tool_name "admin_user_password_reset"，'
        'arguments {"query":"登录账号/姓名/手机号或null","password":"新密码或null"}。'
        '例如“帮小李重置密码为 Reset-pass-2026”，输出 '
        '{"intent":"admin_user_password_reset","tool_name":"admin_user_password_reset","arguments":{"query":"小李","password":"Reset-pass-2026"}}。'
        '刚查过唯一一个后台账号后继续说“给这个账号重置密码为 Reset-pass-2026”时，query 可先填 null，由上下文补全；如果缺账号或新密码，仍输出 admin_user_password_reset，由工具追问；如果用户问“谁重置过密码”，这是审计查询，不是重置操作。\n'
        '- 用户要求新增、移除或替换后台账号权限明细时，输出 tool_name "admin_user_permission_update"，'
        'arguments {"query":"登录账号/姓名/手机号或null","action":"add/remove/set或null","permission_names":["库存/采购/销售/财务/用户/审计/仓库/验车上牌等"]}。'
        '例如“给小李加库存权限”，输出 '
        '{"intent":"admin_user_permission_update","tool_name":"admin_user_permission_update","arguments":{"query":"小李","action":"add","permission_names":["库存"]}}；'
        '“去掉 xiaoli 的财务权限” action="remove"；“把小李权限只设成销售和客户” action="set"。'
        '刚查过唯一一个后台账号后继续说“给这个用户加库存权限/去掉这个账号财务权限”时，query 可先填 null，由上下文补全；如果用户问“谁有库存权限”，这是 admin_user_query，不是权限更新。\n'
        '- 平台管理员问“有哪些客户公司/门店公司列表/试用公司有哪些/某公司开通状态”时，输出 tool_name "platform_company_lookup"，'
        'arguments {"query":"公司名称/账号/联系人/手机号或null","access_status":"全部|试用|正式|停用"}；'
        '这是平台级查询，不是门店内客户/往来单位查询，也不是后台账号查询。\n'
        '- 平台管理员要求开通客户公司、创建门店公司、开户注册时，输出 tool_name "platform_company_create"，'
        'arguments {"company_name":"公司名称或null","username":"登录账号或null","phone":"手机号或null","password":"初始密码或null","real_name":"联系人或null","access_status":"试用|正式|停用","trial_days":数字或null,"trial_ends_at":null或ISO时间,"note":"备注或null"}；'
        '例如“开通客户公司星河车行，联系人王总，账号 xinghe，初始密码 Platform-pass-2026，试用14天”，输出 company_name="星河车行", username="xinghe", real_name="王总", password="Platform-pass-2026", access_status="试用", trial_days=14。缺公司、联系人或密码也要选择此工具，由工具追问。\n'
        '- 平台管理员要求修改客户公司名称、转正式、停用、恢复试用、改试用截止或备注时，输出 tool_name "platform_company_update"，'
        'arguments {"company_id":null或"公司ID","query":"公司名称/账号/联系人/手机号或null","company_name":"新公司名或null","access_status":"试用|正式|停用或null","trial_ends_at":null或ISO时间,"note":"备注或null"}；'
        '例如“把星河车行转正式，备注已付款”，输出 query="星河车行", access_status="正式", note="已付款"。刚查过唯一一个客户公司后继续说“把这家公司转正式/停用这个公司”时，query 可先填 null，由上下文补全；缺客户公司或修改内容也要选择此工具，由工具追问。\n'
        '- 平台管理员要求重置客户公司管理员密码、修改某门店管理员登录密码时，输出 tool_name "platform_company_admin_password_reset"，'
        'arguments {"company_id":null或"公司ID","query":"公司名称/账号/联系人/手机号或null","password":"新密码或null"}；'
        '例如“把星河车行管理员密码重置为 Reset-pass-2026”，输出 query="星河车行", password="Reset-pass-2026"。刚查过唯一一个客户公司后继续说“重置这家公司管理员密码/给这个公司管理员改密码”时，query 可先填 null，由上下文补全；缺客户公司或新密码也要选择此工具，由工具追问；不要回显密码。\n'
        '- 用户询问当前导航顺序、菜单顺序、导航怎么排时，输出 tool_name "navigation_order_lookup"，arguments {}；这是查询类操作，不需要确认。\n'
        '- 用户要求调整当前账号导航顺序、把财务放前面、销售排第一、导航顺序改成 AI 助理/商品信息/资料/库存/采购/销售/车辆状态/验车/财务时，输出 tool_name "navigation_order_update"，'
        'arguments {"ordered_items":["AI 助理","商品信息","资料","库存","采购","销售","车辆状态","验车","财务"],"move_item":null,"position":null}；'
        '如果只说“把财务排第一”，arguments {"ordered_items":[],"move_item":"财务","position":1}；'
        '如果缺顺序或导航项，仍输出 navigation_order_update，由工具追问；只影响个人页面导航，不影响业务数据。\n'
        '- 用户问“最近有哪些审计记录/谁改过商品资料/最近谁改过商品资料/最近谁操作过入库单/谁重置过密码/这个用户谁改过”时，输出 tool_name "audit_log_lookup"，'
        'arguments {"query":"人名、单号或关键词或null","action":"create/update/delete/confirm/reset_password或null","resource_type":"vehicle/user/stock_in_order/stock_out_order/purchase_order/financial_record/counterparty/warehouse/account/color_group/platform_company或null"}。'
        '刚查过唯一业务对象后继续问“这个用户谁改过/这个账户谁操作过/这家公司谁改过/这张单谁确认过”，query 可先填 null，由上下文补全；能判断操作类型或资源类型时要填 action/resource_type。\n'
        '- 用户问“库存预警值是多少/财务收入分类有哪些/支出分类有哪些/系统里有哪些支付方式”时，输出 tool_name "business_settings_lookup"，'
        'arguments {"scope":"all/stock_warning/finance_categories/payment_methods"}。\n'
        '- 用户要求修改经营参数、把库存预警值改成几、新增或删除收入/支出分类、新增或删除支付方式时，输出 tool_name "business_settings_update"，'
        'arguments {"default_stock_warning":数字或null,"add_income_categories":["新增收入分类"],"add_expense_categories":["新增支出分类"],"add_payment_methods":["新增支付方式"],"remove_income_categories":["移除收入分类"],"remove_expense_categories":["移除支出分类"],"remove_payment_methods":["移除支付方式"],"finance_income_categories":null或完整收入分类列表,"finance_expense_categories":null或完整支出分类列表,"finance_payment_methods":null或完整支付方式列表}。'
        '用户说“改成/设置为这些分类”才使用完整替换列表；用户说“加一个/新增/删除/去掉”时使用 add_* 或 remove_*，不要把现有列表清空。'
        '例如“把库存预警值改成3”，输出 {"intent":"business_settings_update","tool_name":"business_settings_update","arguments":{"default_stock_warning":3}}。'
        '刚查过支付方式后继续说“加一个对公转账/去掉现金”，仍输出此工具，支付方式字段可先留空由上下文补全；刚查过库存预警值后说“改成3”也一样。'
        '如果用户只说“改一下经营参数”但没说改什么，仍输出 business_settings_update，由工具追问。\n'
        '- 用户问“我的账号信息/我是什么角色/我的权限有哪些/我的手机号是多少”时，输出 tool_name "profile_lookup"，'
        'arguments {"scope":"self"}。\n'
        '- 用户要求修改自己的姓名、手机号或公司名称时，输出 tool_name "profile_update"，'
        'arguments {"real_name":"姓名或null","phone":"手机号或null","company_name":"公司名称或null"}。'
        '例如“把我的姓名改成陈小文”，输出 {"intent":"profile_update","tool_name":"profile_update","arguments":{"real_name":"陈小文"}}。'
        '如果用户在个人资料页说“这里手机号改成13900005555/这个姓名改成陈小文”，也输出 profile_update；字段可先为 null，由上下文补全。'
        '如果用户只说“改一下我的资料”但没说改什么，仍输出 profile_update，由工具追问；修改密码、重置密码、改角色或权限不要用此工具。\n'
        '- 用户要求修改当前登录账号密码时，输出 tool_name "profile_password_update"，'
        'arguments {"current_password":"当前密码或null","new_password":"新密码或null"}。'
        '例如“把我的密码从 admin123 改成 Admin-pass-2026”，输出 '
        '{"intent":"profile_password_update","tool_name":"profile_password_update","arguments":{"current_password":"admin123","new_password":"Admin-pass-2026"}}。'
        '如果缺当前密码或新密码，仍输出 profile_password_update，由工具追问；替别人重置密码用 admin_user_password_reset。\n'
        '- 用户问“文件怎么上传/财务附件支持什么格式/客户附件能不能传 PDF/车辆图片怎么上传”时，输出 tool_name "file_upload_policy_lookup"，'
        'arguments {"purpose":"全部/车辆图片/头像/财务附件/往来对象附件","include_permission":true}；'
        '如果用户在财务页、往来对象页、商品页或个人资料页说“这里能传什么格式/这个附件能传 PDF 吗”，purpose 可先填 "全部"，由页面上下文补全；'
        '当前 AI 聊天只支持车辆标签图片辅助入库，不要假装能代传或管理任意文件；如果用户要求上传、查询、整理、下载或删除普通文件/附件，输出 unknown，由回复阶段说明目前不支持。\n'
        '- 用户问“最近有哪些单”“这个月有哪些采购单/销售单”“今天有哪些单据”“列一下最近业务单据”时，输出 tool_name "document_list_lookup"，'
        'arguments {"scope":"全部/采购/销售","period":"today/this_month/last_month","status":"状态或null","query":"客户/供应商/关键词或null","business_type":"全部/零售/批发"}；'
        '只问最近单据列表不要用 document_status_lookup。\n'
        '- 用户问“RK/CK/CG/CW 开头单号状态”“入库单/出库单状态”“帮我查个单”“这张单怎么样”时，'
        '输出 tool_name "document_status_lookup"，arguments {"query":"单号/客户/供应商或关键词"}。'
        '如果用户只说“帮我查个单/这张单怎么样”但没有单号、客户或供应商，query 填空字符串，由工具追问。\n'
        '- 用户刚查过或刚列出唯一一张业务单据后继续问“这张单怎么样/这个单状态如何/它状态怎么样”，也按 document_status_lookup，query 可先填原话或空字符串，由上下文补全单号。\n'
        '- 用户要求删除/取消已有业务草稿单，例如“删掉采购草稿 CGXD202605280001”“删除张三那张出库草稿”“取消这张销售退货草稿”时，'
        '输出 tool_name "document_draft_delete"，arguments {"document_type":"入库|采购下单|采购退货|采购换货|销售出库|销售退货|销售换货|全部","order_no":"单号或null","query":"客户/供应商/车型/关键词或null"}。'
        '刚查过或列出唯一草稿后，用户说“删掉这张草稿/取消这个草稿单”，仍输出此工具，order_no/query 可为 null，由上下文补全。'
        '只有明确是删除草稿单才用此工具；确认正式单据、作废已确认单据、删除财务流水不要用此工具。\n'
        '- 用户问“张三是谁/帮我查一下张三/张三电话多少/张三联系方式/张三客户地址在哪里/这个供应商联系人是谁/张三身份证资料录了吗”时，如果没有更强上下文，按往来对象查询处理，'
        '输出 tool_name "counterparty_lookup"，arguments {"query":"张三","role":"全部","include_identity":false}；如果明确说身份证/证件/身份资料，include_identity=true；如果明确说客户/供应商等角色，role 填对应角色。\n'
        '- 用户在刚查过某个往来对象后继续问“他电话多少/这个客户地址呢/对方身份证资料录了吗”，也按 counterparty_lookup，query 可先填 null，由上下文补全对象。\n'
        '- 用户要求新增/创建/录入客户、供应商、经销商、检测人、检测场，或说“加个客户/把客户记一下/存个供应商/登记一个检测场”时，'
        '输出 tool_name "counterparty_create"，'
        'arguments {"name":"名称或null","role":"客户/供应商/经销商/检测人/检测场或null","subject_type":"个人或企业或null","contact_name":"联系人或null","phone":"电话或null","address":"地址或null","id_card_number":"身份证号或null","id_card_front_key":"身份证正面对象key或null","id_card_front_url":"身份证正面URL或null","id_card_back_key":"身份证反面对象key或null","id_card_back_url":"身份证反面URL或null","remark":"备注或null"}。\n'
        '- 例如“把张三客户记一下，电话13900001111”，输出 '
        '{"intent":"counterparty_create","tool_name":"counterparty_create","arguments":{"name":"张三","role":"客户","phone":"13900001111"}}；'
        '如果用户只说“加个客户/存个供应商”但缺名称或角色，仍输出 counterparty_create，由工具追问。\n'
        '- 用户要求修改客户、供应商、经销商、检测人、检测场资料，或说“把张三电话改成/联系人改成/地址改成/补身份证号/身份证正反面补上/停用这个客户/把供应商名称改成”时，'
        '输出 tool_name "counterparty_update"，'
        'arguments {"query":"原名称、电话或关键词或null","lookup_role":"客户/供应商/经销商/检测人/检测场/全部","name":"新名称或null","subject_type":"个人/企业或null","roles":["新角色"],"contact_name":"联系人或null","phone":"电话或null","address":"地址或null","id_card_number":"身份证号或null","id_card_front_key":"身份证正面对象key或null","id_card_front_url":"身份证正面URL或null","id_card_back_key":"身份证反面对象key或null","id_card_back_url":"身份证反面URL或null","remark":"备注或null","status":"启用/停用或null"}。'
        '例如“把张三客户电话改成13900002222”，输出 '
        '{"intent":"counterparty_update","tool_name":"counterparty_update","arguments":{"query":"张三客户","lookup_role":"客户","phone":"13900002222"}}。'
        '用户刚查过某个往来对象后继续说“把他电话改成/这个客户停用/对方地址改成...”，也按 counterparty_update，query 可先填 null，由上下文补全对象。'
        '如果用户只说“改一下张三客户”但没说改什么，仍输出 counterparty_update，由工具追问；删除往来对象不要用此工具。\n'
        '- 用户要求删除客户、供应商、经销商、检测人、检测场或往来对象，例如“删除张三客户/把供应商甲删掉/移除城东检测场”，输出 tool_name "counterparty_delete"，'
        'arguments {"query":"名称、电话或关键词或null","lookup_role":"客户/供应商/经销商/检测人/检测场/全部"}。'
        '用户刚查过某个往来对象后继续说“把他删掉/删除这个客户/移除对方”，也按 counterparty_delete，query 可先填 null，由上下文补全对象；如果缺对象，仍输出 counterparty_delete，由工具追问。\n'
        '- 用户要求创建采购下单草稿、采购单、订货、进货、向供应商/厂家订几辆车时，输出 tool_name "purchase_order_draft_create"，'
        'arguments {"supplier_name":"供应商或null","items":[{"product_query":"车型名","color":"颜色或null","quantity":数量,"unit_cost":进价或null}]}。\n'
        '- 例如“向金彭厂家订两辆金戈150-409D5 银白，进价2600”，输出 '
        '{"intent":"purchase_order_draft","tool_name":"purchase_order_draft_create","arguments":{"supplier_name":"金彭厂家","items":[{"product_query":"金戈150-409D5","color":"银白","quantity":2,"unit_cost":2600}]}}。\n'
        '- 用户在采购下单表单页说“把当前采购下单页面保存成草稿/这单先存草稿”时，也输出 purchase_order_draft_create，arguments 可为空，由页面上下文补全。\n'
        '- 如果用户只说“帮我订货/帮我进货”但缺少供应商或采购明细，仍输出 purchase_order_draft_create，并把缺失字段填为 null 或空数组，由工具追问。\n'
        '- 用户要求修改已有采购草稿、采购单草稿、改采购供应商、改数量、改进价或加采购明细时，输出 tool_name "purchase_order_draft_update"，'
        'arguments {"order_no":"采购单号或null","query":"供应商/车型/关键词或null","supplier_name":"新供应商或null","items":[{"product_query":"车型名或null","color":"颜色或null","quantity":数量或null,"unit_cost":进价或null,"remark":"备注或null"}]}。'
        '例如“把采购草稿 CGXD202605280001 的金戈数量改成3辆”，输出 '
        '{"intent":"purchase_order_draft_update","tool_name":"purchase_order_draft_update","arguments":{"order_no":"CGXD202605280001","items":[{"product_query":"金戈","quantity":3}]}}。'
        '刚列出唯一草稿后，用户说“把这张采购草稿数量改成3辆/把这张草稿进价改成2800”，仍输出此工具，order_no/query 可为 null，由上下文补全。'
        '如果缺少要修改的采购草稿或修改内容，仍输出 purchase_order_draft_update，由工具追问；不要把修改草稿误判为创建采购草稿或确认采购单。\n'
        '- 用户要求确认已有采购下单草稿、提交采购单、确认采购单、正式下单时，输出 tool_name "purchase_order_confirm"，'
        'arguments {"order_no":"采购单号或null","query":"供应商/车型/关键词或null"}；'
        '刚列出唯一草稿后，用户说“确认这张采购草稿/提交这张草稿”，仍输出此工具，order_no/query 可为 null，由上下文补全；'
        '如果缺少单号或对象，仍输出 purchase_order_confirm，由工具追问；不要把确认已有草稿误判为创建采购草稿。\n'
        '- 用户用文字要求创建入库草稿、做一张入库单、生成入库单、到货先录入库单时，输出 tool_name "stock_in_draft_create"，'
        'arguments {"supplier_name":"供应商或null","warehouse_name":"仓库或null","items":[{"product_query":"车型名","color":"颜色或null","quantity":数量,"unit_cost":进价或null,"frame_numbers":["车架号"]}]}。'
        '例如“帮我做一张入库草稿，供应商是测试供应商，金戈150-409D5 银白 1 辆，进价2600，车架号 LBUDWDTE2T1778491”，输出 '
        '{"intent":"stock_in_draft","tool_name":"stock_in_draft_create","arguments":{"supplier_name":"测试供应商","items":[{"product_query":"金戈150-409D5","color":"银白","quantity":1,"unit_cost":2600,"frame_numbers":["LBUDWDTE2T1778491"]}]}}。'
        '用户在入库表单页说“把当前入库页面保存成草稿/这单先存草稿”时，也输出 stock_in_draft_create，arguments 可为空，由页面上下文补全。'
        '如果缺少供应商或入库明细，仍输出 stock_in_draft_create，由工具追问。'
        '只有上传图片并明确要入库时才用 stock_in_auto；确认已有 RK 入库草稿时用 stock_in_confirm。\n'
        '- 用户要求修改已有入库草稿、给入库草稿补车架号、改供应商、改仓库、改入库明细时，输出 tool_name "stock_in_draft_update"，'
        'arguments {"order_no":"入库单号或null","query":"供应商/车型/关键词或null","supplier_name":"新供应商或null","warehouse_name":"新仓库或null","items":[{"product_query":"车型名或null","color":"颜色或null","quantity":数量或null,"unit_cost":进价或null,"frame_numbers":["车架号"]}]}。'
        '例如“给入库单 RK202605280001 补车架号 LBUDWDTE2T1778491”，输出 '
        '{"intent":"stock_in_draft_update","tool_name":"stock_in_draft_update","arguments":{"order_no":"RK202605280001","items":[{"frame_numbers":["LBUDWDTE2T1778491"]}]}}。'
        '如果缺少要修改的入库草稿或修改内容，仍输出 stock_in_draft_update，由工具追问；不要把修改草稿误判为创建草稿或确认入库。\n'
        '- 用户要求确认已有入库草稿、提交入库单、确认入库单、正式入库时，输出 tool_name "stock_in_confirm"，'
        'arguments {"order_no":"入库单号或null","query":"供应商/车型/关键词或null"}；'
        '刚列出唯一草稿后，用户说“确认这张入库草稿/提交这个入库草稿”，仍输出此工具，order_no/query 可为 null，由上下文补全；'
        '如果缺少单号或对象，仍输出 stock_in_confirm，由工具追问；不要把确认已有入库草稿误判为图片自动入库或单据状态查询。\n'
        '- 用户要求把已有采购下单标记为已入库、采购单到货了、这张采购单到货了、采购下单已入库时，输出 tool_name "purchase_order_mark_inbound"，'
        'arguments {"order_no":"采购单号或null","query":"供应商/车型/关键词或null"}；'
        '刚查过或列出唯一采购下单后继续说“这张采购单到货了/这张采购下单设为已入库”时，order_no/query 可先填空，由上下文补全；只有用户明确说的是采购下单/采购单已到货或已入库才用此工具；它只更新采购下单状态，不新增库存。确认 RK 入库单用 stock_in_confirm，上传图片/车辆入库用 stock_in_auto。\n'
        '- 用户要求创建采购退货草稿、供应商退货、退给供应商几辆车时，输出 tool_name "purchase_return_draft_create"，'
        'arguments {"supplier_name":"供应商或null","warehouse_name":"仓库或null","items":[{"product_query":"车型名","color":"颜色或null","quantity":数量,"unit_cost":进价或null,"frame_numbers":["车架号"]}]}。\n'
        '- 例如“退给供应商甲一辆金戈150-409D5 银白，进价2600”，输出 '
        '{"intent":"purchase_return_draft","tool_name":"purchase_return_draft_create","arguments":{"supplier_name":"供应商甲","items":[{"product_query":"金戈150-409D5","color":"银白","quantity":1,"unit_cost":2600}]}}。'
        '用户在采购退货表单页说“把当前采购退货页面保存成草稿/这单先存草稿”时，也输出 purchase_return_draft_create，arguments 可为空，由页面上下文补全。'
        '如果用户只说“帮我做采购退货/退给供应商”但缺少供应商或退货明细，仍输出 purchase_return_draft_create，由工具追问。\n'
        '- 用户要求修改已有采购退货草稿、采购退货单草稿，改供应商、改仓库、改数量、改进价、补车架号或加退货明细时，输出 tool_name "purchase_return_draft_update"，'
        'arguments {"order_no":"采购退货单号或null","query":"供应商/车型/关键词或null","supplier_name":"新供应商或null","warehouse_name":"新仓库或null","items":[{"product_query":"车型名或null","color":"颜色或null","quantity":数量或null,"unit_cost":进价或null,"frame_numbers":["车架号"],"remark":"备注或null"}]}。'
        '例如“把采购退货草稿 CGTH202605280001 的金戈数量改成2辆”，输出 '
        '{"intent":"purchase_return_draft_update","tool_name":"purchase_return_draft_update","arguments":{"order_no":"CGTH202605280001","items":[{"product_query":"金戈","quantity":2}]}}。'
        '如果缺少要修改的采购退货草稿或修改内容，仍输出 purchase_return_draft_update，由工具追问；不要把修改草稿误判为创建采购退货或确认采购退货。\n'
        '- 用户要求确认已有采购退货草稿、提交采购退货单、确认采购退货单、正式退货时，输出 tool_name "purchase_return_confirm"，'
        'arguments {"order_no":"采购退货单号或null","query":"供应商/车型/关键词或null"}；'
        '如果缺少单号或对象，仍输出 purchase_return_confirm，由工具追问；不要把确认已有退货草稿误判为创建采购退货草稿。\n'
        '- 用户要求创建采购换货草稿、供应商换货、退给供应商一辆再换回一辆时，输出 tool_name "purchase_exchange_draft_create"，'
        'arguments {"supplier_name":"供应商或null","warehouse_name":"仓库或null","items":[{"from_product_query":"退回车型","from_color":"退回颜色或null","to_product_query":"换回车型","to_color":"换回颜色或null","quantity":数量,"difference_amount":差额或0}]}。'
        '必须显式区分 from_* 和 to_*，不要把退回车辆和换回车辆混成同一辆。\n'
        '- 例如“供应商甲采购换货，把金戈150-409D5 银白 1 辆换成劲客100 红色，补差额200”，输出 '
        '{"intent":"purchase_exchange_draft","tool_name":"purchase_exchange_draft_create","arguments":{"supplier_name":"供应商甲","items":[{"from_product_query":"金戈150-409D5","from_color":"银白","to_product_query":"劲客100","to_color":"红色","quantity":1,"difference_amount":200}]}}。'
        '用户在采购换货表单页说“把当前采购换货页面保存成草稿/这单先存草稿”时，也输出 purchase_exchange_draft_create，arguments 可为空，由页面上下文补全。'
        '如果用户只说“帮我做采购换货/供应商换货”但缺少供应商或换货明细，仍输出 purchase_exchange_draft_create，由工具追问。\n'
        '- 用户要求修改已有采购换货草稿、采购换货单草稿，改供应商、改仓库、改数量、改差额、改换出车型或改换入车型时，输出 tool_name "purchase_exchange_draft_update"，'
        'arguments {"order_no":"采购换货单号或null","query":"供应商/车型/关键词或null","supplier_name":"新供应商或null","warehouse_name":"新仓库或null","items":[{"from_product_query":"换出车型或null","from_color":"换出颜色或null","to_product_query":"换入车型或null","to_color":"换入颜色或null","quantity":数量或null,"difference_amount":差额或null,"remark":"备注或null"}]}。'
        '例如“把采购换货草稿 CGHH202605280001 的差额改成300”，输出 '
        '{"intent":"purchase_exchange_draft_update","tool_name":"purchase_exchange_draft_update","arguments":{"order_no":"CGHH202605280001","items":[{"difference_amount":300}]}}。'
        '如果缺少要修改的采购换货草稿或修改内容，仍输出 purchase_exchange_draft_update，由工具追问；不要把修改草稿误判为创建采购换货或确认采购换货。\n'
        '- 用户要求确认已有采购换货草稿、提交采购换货单、确认采购换货单、正式换货时，输出 tool_name "purchase_exchange_confirm"，'
        'arguments {"order_no":"采购换货单号或null","query":"供应商/车型/关键词或null"}；'
        '如果缺少单号或对象，仍输出 purchase_exchange_confirm，由工具追问；不要把确认已有换货草稿误判为创建采购换货草稿。\n'
        '- 用户要求创建销售/批发出库草稿、销售开单、给客户开一单、卖给客户一辆车、批发给经销商、给客户/经销商出车时，输出 tool_name "stock_out_draft_create"，'
        'arguments {"outbound_type":"批发或零售或其他","customer_name":"客户或null","items":[{"product_query":"车型名","color":"颜色或null","quantity":数量,"unit_price":售价或null}]}。\n'
        '- 例如“帮张三开一单金戈150-409D5 银白 1 辆，售价3200”，输出 '
        '{"intent":"stock_out_draft","tool_name":"stock_out_draft_create","arguments":{"outbound_type":"零售","customer_name":"张三","items":[{"product_query":"金戈150-409D5","color":"银白","quantity":1,"unit_price":3200}]}}。\n'
        '- 例如“批发给南城经销商两辆劲客100红色”，输出 '
        '{"intent":"stock_out_draft","tool_name":"stock_out_draft_create","arguments":{"outbound_type":"批发","customer_name":"南城经销商","items":[{"product_query":"劲客100","color":"红色","quantity":2,"unit_price":null}]}}。\n'
        '- 用户在销售开单页说“保存这单草稿/把当前页面保存成销售草稿/这单先存草稿”，仍输出 stock_out_draft_create；'
        'customer_name、items 等可先填空，由页面表单上下文补全。\n'
        '- 用户说“帮张三开一单这辆车/那辆车/这款车/那款车”且最近对话或页面上下文能确定车型时，也输出 stock_out_draft_create；'
        'items.product_query 使用上下文车型，颜色、数量、售价按用户原话填写。\n'
        '- 用户刚查过某个客户后继续说“给他开一单/帮这个客户开单/卖给对方一辆车”，也输出 stock_out_draft_create；'
        'customer_name 可先填 null，由上下文补全客户。\n'
        '- 如果用户只说“帮我开单/卖辆车”但缺少客户或车辆明细，仍输出 stock_out_draft_create，并把缺失字段填为 null 或空数组，由工具追问。\n'
        '- 用户要求修改已有销售出库草稿、销售单草稿、出库草稿，改客户、改类型、改数量、改售价、补车架号或加销售明细时，输出 tool_name "stock_out_draft_update"，'
        'arguments {"order_no":"出库单号或null","query":"客户/车型/关键词或null","outbound_type":"批发或零售或其他或null","customer_name":"新客户或null","warehouse_name":"新仓库或null","items":[{"product_query":"车型名或null","color":"颜色或null","quantity":数量或null,"unit_price":售价或null,"frame_numbers":["车架号"]}]}。'
        '例如“把销售草稿 CK202605280001 的金戈售价改成3300”，输出 '
        '{"intent":"stock_out_draft_update","tool_name":"stock_out_draft_update","arguments":{"order_no":"CK202605280001","items":[{"product_query":"金戈","unit_price":3300}]}}。'
        '如果缺少要修改的销售出库草稿或修改内容，仍输出 stock_out_draft_update，由工具追问；不要把修改草稿误判为创建出库草稿或确认出库。\n'
        '- 用户要求确认已有销售出库草稿、提交出库单、确认出库单、正式出库时，输出 tool_name "stock_out_confirm"，'
        'arguments {"order_no":"出库单号或null","query":"客户/车型/关键词或null"}；'
        '刚列出唯一草稿后，用户说“确认这张销售出库草稿/提交这个出库草稿”，仍输出此工具，order_no/query 可为 null，由上下文补全；'
        '如果缺少单号或对象，仍输出 stock_out_confirm，由工具追问；不要把确认已有草稿误判为创建出库草稿。\n'
        '- 用户要求创建销售退货草稿、客户退货、给客户退车，或说“客户不要这辆车了/退掉这辆车”时，输出 tool_name "sales_return_draft_create"，'
        'arguments {"business_type":"零售或批发","customer_name":"客户或null","warehouse_name":"仓库或null","source_stock_out_order_no":"原出库单号或null","items":[{"product_query":"车型名","color":"颜色或null","quantity":数量,"unit_price":售价或null,"frame_numbers":["车架号"]}]}。\n'
        '- 例如“张三客户退一辆金戈150-409D5 银白，售价3200”，输出 '
        '{"intent":"sales_return_draft","tool_name":"sales_return_draft_create","arguments":{"business_type":"零售","customer_name":"张三","items":[{"product_query":"金戈150-409D5","color":"银白","quantity":1,"unit_price":3200}]}}。'
        '用户在销售退货表单页说“把当前销售退货页面保存成草稿/这单先存草稿”时，也输出 sales_return_draft_create，arguments 可为空，由页面上下文补全。'
        '如果用户只说“帮我做销售退货/客户要退车/客户不要了”但缺少客户或退货明细，仍输出 sales_return_draft_create，由工具追问。\n'
        '- 用户要求修改已有销售退货草稿、销售退货单草稿，改客户、改业务类型、改原出库单、改数量、改售价、补车架号或加退货明细时，输出 tool_name "sales_return_draft_update"，'
        'arguments {"order_no":"销售退货单号或null","query":"客户/车型/关键词或null","business_type":"零售或批发或null","customer_name":"新客户或null","warehouse_name":"新仓库或null","source_stock_out_order_no":"原出库单号或null","items":[{"product_query":"车型名或null","color":"颜色或null","quantity":数量或null,"unit_price":售价或null,"frame_numbers":["车架号"],"remark":"备注或null"}]}。'
        '例如“把销售退货草稿 XSTH202605280001 的金戈售价改成3300”，输出 '
        '{"intent":"sales_return_draft_update","tool_name":"sales_return_draft_update","arguments":{"order_no":"XSTH202605280001","items":[{"product_query":"金戈","unit_price":3300}]}}。'
        '如果缺少要修改的销售退货草稿或修改内容，仍输出 sales_return_draft_update，由工具追问；不要把修改草稿误判为创建销售退货或确认销售退货。\n'
        '- 用户要求确认已有销售退货草稿、提交销售退货单、确认销售退货单、正式退货时，输出 tool_name "sales_return_confirm"，'
        'arguments {"order_no":"销售退货单号或null","query":"客户/车型/关键词或null"}；'
        '如果缺少单号或对象，仍输出 sales_return_confirm，由工具追问；不要把确认已有销售退货草稿误判为创建销售退货草稿。\n'
        '- 用户要求创建销售换货草稿、客户换货、给客户换车、把客户原来的车换成另一辆时，输出 tool_name "sales_exchange_draft_create"，'
        'arguments {"business_type":"零售或批发","customer_name":"客户或null","warehouse_name":"仓库或null","source_stock_out_order_no":"原出库单号或null","items":[{"from_product_query":"换出车型","from_color":"换出颜色或null","to_product_query":"换入车型","to_color":"换入颜色或null","quantity":数量,"frame_numbers":["换出车架号"],"to_frame_numbers":["换入车架号"],"difference_amount":补退差额，可正可负或0}]}。'
        '必须显式区分 from_* 和 to_*；客户补差额为正，退给客户差额为负。\n'
        '- 例如“张三客户换车，把金戈150-409D5 银白换成劲客100 红色，客户补差额200”，输出 '
        '{"intent":"sales_exchange_draft","tool_name":"sales_exchange_draft_create","arguments":{"business_type":"零售","customer_name":"张三","items":[{"from_product_query":"金戈150-409D5","from_color":"银白","to_product_query":"劲客100","to_color":"红色","quantity":1,"difference_amount":200}]}}。'
        '用户在销售换货表单页说“把当前销售换货页面保存成草稿/这单先存草稿”时，也输出 sales_exchange_draft_create，arguments 可为空，由页面上下文补全。'
        '如果用户只说“帮我做销售换货/客户要换车”但缺少客户或换货明细，仍输出 sales_exchange_draft_create，由工具追问。\n'
        '- 用户要求修改已有销售换货草稿、销售换货单草稿，改客户、改业务类型、改原出库单、改数量、改差额、补换出/换入车架号、改换出车型或换入车型时，输出 tool_name "sales_exchange_draft_update"，'
        'arguments {"order_no":"销售换货单号或null","query":"客户/车型/关键词或null","business_type":"零售或批发或null","customer_name":"新客户或null","warehouse_name":"新仓库或null","source_stock_out_order_no":"原出库单号或null","items":[{"from_product_query":"换出车型或null","from_color":"换出颜色或null","to_product_query":"换入车型或null","to_color":"换入颜色或null","quantity":数量或null,"frame_numbers":["换出车架号"],"to_frame_numbers":["换入车架号"],"difference_amount":差额或null,"remark":"备注或null"}]}。'
        '例如“把销售换货草稿 XSHH202605280001 的差额改成300”，输出 '
        '{"intent":"sales_exchange_draft_update","tool_name":"sales_exchange_draft_update","arguments":{"order_no":"XSHH202605280001","items":[{"difference_amount":300}]}}。'
        '如果缺少要修改的销售换货草稿或修改内容，仍输出 sales_exchange_draft_update，由工具追问；不要把修改草稿误判为创建销售换货或确认销售换货。\n'
        '- 用户要求确认已有销售换货草稿、提交销售换货单、确认销售换货单、正式换货时，输出 tool_name "sales_exchange_confirm"，'
        'arguments {"order_no":"销售换货单号或null","query":"客户/车型/关键词或null"}；'
        '如果缺少单号或对象，仍输出 sales_exchange_confirm，由工具追问；不要把确认已有销售换货草稿误判为创建销售换货草稿。\n'
        '输出 JSON：{"intent":"stock_in"|"inventory_query"|"inventory_unit_transfer"|"inventory_stocktake"|"finance_query"|"finance_detail_query"|"business_overview"|"product_query"|"product_brand_query"|"knowledge_query"|"knowledge_create"|"knowledge_delete"|"file_upload_policy_query"|"risk_boundary"|"product_create"|"product_update"|"product_delete"|"vehicle_type_order_query"|"vehicle_type_order_update"|"color_group_query"|"color_group_create"|"color_group_update"|"color_group_delete"|"warehouse_query"|"warehouse_create"|"warehouse_update"|"warehouse_delete"|"purchase_detail_query"|"sales_detail_query"|"inventory_risk_query"|"vehicle_status_query"|"vehicle_inspection_pending_query"|"vehicle_inspection_task_query"|"vehicle_inspection_task_create"|"vehicle_inspection_cancel"|"vehicle_inspection_result_update"|"vehicle_inspection_result_revert"|"vehicle_owner_bind"|"vehicle_plate_query"|"vehicle_plate_update"|"vehicle_plate_schedule_update"|"vehicle_plate_revert"|"document_list_query"|"document_status_query"|"document_draft_delete"|"counterparty_query"|"counterparty_create"|"counterparty_update"|"counterparty_delete"|"receivable_payable_query"|"financial_statement_query"|"financial_record_create"|"financial_record_update"|"financial_record_delete"|"financial_record_pay"|"account_query"|"account_transaction_query"|"account_create"|"account_update"|"account_adjust"|"todo_query"|"profile_query"|"profile_update"|"profile_password_update"|"admin_user_query"|"admin_user_create"|"admin_user_update"|"admin_user_password_reset"|"admin_user_permission_update"|"platform_company_query"|"platform_company_create"|"platform_company_update"|"platform_company_admin_password_reset"|"navigation_order_query"|"navigation_order_update"|"audit_log_query"|"business_settings_query"|"business_settings_update"|"purchase_order_draft"|"purchase_order_draft_update"|"purchase_order_confirm"|"stock_in_draft"|"stock_in_draft_update"|"stock_in_confirm"|"purchase_order_mark_inbound"|"purchase_return_draft"|"purchase_return_draft_update"|"purchase_return_confirm"|"purchase_exchange_draft"|"purchase_exchange_draft_update"|"purchase_exchange_confirm"|"sales_return_draft"|"sales_return_draft_update"|"sales_return_confirm"|"sales_exchange_draft"|"sales_exchange_draft_update"|"sales_exchange_confirm"|"stock_out_draft"|"stock_out_draft_update"|"stock_out_confirm"|"capability_help"|"general_chat"|"unknown","tool_name":"工具名或null","arguments":{},"summary":"一句中文说明"}'
    )


def _build_general_reply_messages(
    *,
    message: str,
    conversation_history: list[AssistantConversationTurn] | None,
) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                f"{ASSISTANT_PRODUCT_GOAL_PROMPT}\n\n"
                "你现在负责生成面向用户的自然回复。"
                f"Prompt 版本：{ASSISTANT_GENERAL_REPLY_PROMPT_VERSION}\n"
                f"最近对话：\n{_format_conversation_history(conversation_history or [])}\n"
                "问候和寒暄要像正常助理一样简短回应，不要主动展开功能清单。"
                "不要编造业务数据；涉及具体库存、单据、客户、财务数据时，提示用户可以直接让你查询，系统会调用工具。"
                "如果用户问菜谱、服装、娱乐新闻、无关知识等偏离系统业务的问题，礼貌说明这个问题不在金车管 AI 助手范围内，并引导回经营系统。"
                "如果用户提出电动车门店经营需求但已接入能力里没有对应工具，明确说明目前系统还不支持这个功能。"
                "回答要简洁、自然、中文。"
            ),
        },
        {"role": "user", "content": message or "你好"},
    ]


def _format_unknown_boundary_reply(message: str) -> str:
    forced_reply = _format_forced_unsupported_boundary_reply(message)
    if forced_reply:
        return forced_reply
    if _looks_like_business_domain_request(message):
        return ASSISTANT_UNSUPPORTED_BUSINESS_MESSAGE
    return ASSISTANT_OFF_TOPIC_BOUNDARY_MESSAGE


def _format_forced_unsupported_boundary_reply(message: str) -> str | None:
    if _looks_like_explicit_off_topic_request(message):
        return ASSISTANT_OFF_TOPIC_BOUNDARY_MESSAGE
    if _looks_like_trade_in_request(message):
        return ASSISTANT_UNSUPPORTED_TRADE_IN_MESSAGE
    if _looks_like_after_sales_work_order_request(message):
        return ASSISTANT_UNSUPPORTED_AFTER_SALES_WORK_ORDER_MESSAGE
    if _looks_like_financing_or_insurance_business_request(message):
        return ASSISTANT_UNSUPPORTED_FINANCING_INSURANCE_MESSAGE
    if _looks_like_invoice_business_request(message):
        return ASSISTANT_UNSUPPORTED_INVOICE_MESSAGE
    if _looks_like_marketing_membership_request(message):
        return ASSISTANT_UNSUPPORTED_MARKETING_MEMBERSHIP_MESSAGE
    if _looks_like_customer_messaging_request(message):
        return ASSISTANT_UNSUPPORTED_CUSTOMER_MESSAGING_MESSAGE
    if _looks_like_file_management_request(message):
        return ASSISTANT_UNSUPPORTED_FILE_MANAGEMENT_MESSAGE
    return None


def _format_forced_risk_boundary_reply(message: str) -> str | None:
    if not _looks_like_forced_risk_boundary_request(message):
        return None
    action = (message or "这个操作").strip() or "这个操作"
    return ASSISTANT_RISK_BOUNDARY_MESSAGE_TEMPLATE.format(action=action)


def _format_forced_capability_help_reply(message: str) -> str | None:
    if not _looks_like_capability_help_request(message):
        return None
    return format_capability_help()


def _repair_pending_field_decision(
    *,
    active_task_context: Any | None,
    decision: MainAgentDecision,
    message: str,
) -> MainAgentDecision:
    if decision.intent not in NO_TOOL_INTENTS:
        return decision
    if getattr(active_task_context, "status", None) != "waiting_for_fields":
        return decision
    if _format_forced_risk_boundary_reply(message) or _format_forced_unsupported_boundary_reply(message):
        return decision

    task_type = str(getattr(active_task_context, "task_type", "") or "")
    payload = getattr(active_task_context, "payload", None)
    previous_arguments = payload.get("arguments") if isinstance(payload, dict) and isinstance(payload.get("arguments"), dict) else {}
    if task_type == "stock_out_draft":
        field_arguments = _extract_stock_out_pending_field_arguments(message)
        tool_name = "stock_out_draft_create"
    elif task_type == "stock_out_draft_update":
        field_arguments = _extract_stock_out_draft_update_pending_field_arguments(message)
        tool_name = "stock_out_draft_update"
    elif task_type == "purchase_order_draft":
        field_arguments = _extract_purchase_order_draft_pending_field_arguments(message)
        tool_name = "purchase_order_draft_create"
    elif task_type == "purchase_order_draft_update":
        field_arguments = _extract_purchase_order_draft_update_pending_field_arguments(message)
        tool_name = "purchase_order_draft_update"
    elif task_type == "stock_in_draft":
        field_arguments = _extract_stock_in_draft_pending_field_arguments(message)
        tool_name = "stock_in_draft_create"
    elif task_type == "stock_in_draft_update":
        field_arguments = _extract_stock_in_draft_update_pending_field_arguments(message)
        tool_name = "stock_in_draft_update"
    elif task_type == "purchase_return_draft":
        field_arguments = _extract_purchase_return_draft_pending_field_arguments(message)
        tool_name = "purchase_return_draft_create"
    elif task_type == "purchase_return_draft_update":
        field_arguments = _extract_purchase_return_draft_update_pending_field_arguments(message)
        tool_name = "purchase_return_draft_update"
    elif task_type == "purchase_exchange_draft":
        field_arguments = _extract_purchase_exchange_draft_pending_field_arguments(message)
        tool_name = "purchase_exchange_draft_create"
    elif task_type == "purchase_exchange_draft_update":
        field_arguments = _extract_purchase_exchange_draft_update_pending_field_arguments(message)
        tool_name = "purchase_exchange_draft_update"
    elif task_type == "sales_return_draft":
        field_arguments = _extract_sales_return_draft_pending_field_arguments(message)
        tool_name = "sales_return_draft_create"
    elif task_type == "sales_return_draft_update":
        field_arguments = _extract_sales_return_draft_update_pending_field_arguments(message)
        tool_name = "sales_return_draft_update"
    elif task_type == "sales_exchange_draft":
        field_arguments = _extract_sales_exchange_draft_pending_field_arguments(message)
        tool_name = "sales_exchange_draft_create"
    elif task_type == "sales_exchange_draft_update":
        field_arguments = _extract_sales_exchange_draft_update_pending_field_arguments(message)
        tool_name = "sales_exchange_draft_update"
    elif task_type == "vehicle_type_order_update":
        field_arguments = _extract_vehicle_type_order_update_pending_field_arguments(message)
        tool_name = "vehicle_type_order_update"
    elif task_type == "color_group_create":
        field_arguments = _extract_color_group_create_pending_field_arguments(message)
        tool_name = "color_group_create"
    elif task_type == "color_group_update":
        field_arguments = _extract_color_group_update_pending_field_arguments(message)
        tool_name = "color_group_update"
    elif task_type == "color_group_delete":
        field_arguments = _extract_color_group_delete_pending_field_arguments(message)
        tool_name = "color_group_delete"
    elif task_type == "knowledge_create":
        field_arguments = _extract_knowledge_create_pending_field_arguments(message)
        tool_name = "knowledge_article_create"
    elif task_type == "knowledge_delete":
        field_arguments = _extract_knowledge_delete_pending_field_arguments(message)
        tool_name = "knowledge_article_delete"
    elif task_type == "product_create":
        field_arguments = _extract_product_create_pending_field_arguments(message)
        tool_name = "product_create"
    elif task_type == "product_update":
        field_arguments = _extract_product_update_pending_field_arguments(message)
        tool_name = "product_update"
    elif task_type == "product_delete":
        field_arguments = _extract_product_delete_pending_field_arguments(message)
        tool_name = "product_delete"
    elif task_type == "counterparty_create":
        field_arguments = _extract_counterparty_create_pending_field_arguments(message)
        tool_name = "counterparty_create"
    elif task_type == "counterparty_update":
        field_arguments = _extract_counterparty_update_pending_field_arguments(message)
        tool_name = "counterparty_update"
    elif task_type == "counterparty_delete":
        field_arguments = _extract_counterparty_delete_pending_field_arguments(message)
        tool_name = "counterparty_delete"
    elif task_type == "financial_record_pay":
        field_arguments = _extract_financial_record_pay_pending_field_arguments(message)
        tool_name = "financial_record_pay"
    elif task_type == "financial_record_create":
        field_arguments = _extract_financial_record_create_pending_field_arguments(message)
        tool_name = "financial_record_create"
    elif task_type == "financial_record_update":
        field_arguments = _extract_financial_record_update_pending_field_arguments(message)
        tool_name = "financial_record_update"
    elif task_type == "financial_record_delete":
        field_arguments = _extract_financial_record_delete_pending_field_arguments(message)
        tool_name = "financial_record_delete"
    elif task_type == "warehouse_create":
        field_arguments = _extract_warehouse_create_pending_field_arguments(message)
        tool_name = "warehouse_create"
    elif task_type == "warehouse_update":
        field_arguments = _extract_warehouse_update_pending_field_arguments(message)
        tool_name = "warehouse_update"
    elif task_type == "warehouse_delete":
        field_arguments = _extract_warehouse_delete_pending_field_arguments(message)
        tool_name = "warehouse_delete"
    elif task_type == "account_create":
        field_arguments = _extract_account_create_pending_field_arguments(message)
        tool_name = "account_create"
    elif task_type == "account_update":
        field_arguments = _extract_account_update_pending_field_arguments(message)
        tool_name = "account_update"
    elif task_type == "account_adjust":
        field_arguments = _extract_account_adjust_pending_field_arguments(message)
        tool_name = "account_adjust"
    elif task_type == "inventory_unit_transfer":
        field_arguments = _extract_inventory_unit_transfer_pending_field_arguments(message)
        tool_name = "inventory_unit_transfer"
    elif task_type == "inventory_stocktake":
        field_arguments = _extract_inventory_stocktake_pending_field_arguments(message)
        tool_name = "inventory_stocktake"
    elif task_type == "vehicle_inspection_task_create":
        field_arguments = _extract_vehicle_inspection_task_create_pending_field_arguments(message)
        tool_name = "vehicle_inspection_task_create"
    elif task_type == "vehicle_inspection_cancel":
        field_arguments = _extract_vehicle_inspection_cancel_pending_field_arguments(message)
        tool_name = "vehicle_inspection_cancel"
    elif task_type == "vehicle_owner_bind":
        field_arguments = _extract_vehicle_owner_bind_pending_field_arguments(message)
        tool_name = "vehicle_owner_bind"
    elif task_type == "vehicle_plate_update":
        field_arguments = _extract_vehicle_plate_update_pending_field_arguments(message)
        tool_name = "vehicle_plate_update"
    elif task_type == "vehicle_plate_schedule_update":
        field_arguments = _extract_vehicle_plate_schedule_update_pending_field_arguments(message)
        tool_name = "vehicle_plate_schedule_update"
    elif task_type == "vehicle_plate_revert":
        field_arguments = _extract_vehicle_plate_revert_pending_field_arguments(message)
        tool_name = "vehicle_plate_revert"
    elif task_type == "vehicle_inspection_result_update":
        field_arguments = _extract_vehicle_inspection_result_update_pending_field_arguments(message)
        tool_name = "vehicle_inspection_result_update"
    elif task_type == "vehicle_inspection_result_revert":
        field_arguments = _extract_vehicle_inspection_result_revert_pending_field_arguments(message)
        tool_name = "vehicle_inspection_result_revert"
    elif task_type == "profile_update":
        field_arguments = _extract_profile_update_pending_field_arguments(message)
        tool_name = "profile_update"
    elif task_type == "profile_password_update":
        field_arguments = _extract_profile_password_update_pending_field_arguments(message)
        tool_name = "profile_password_update"
    elif task_type == "business_settings_update":
        field_arguments = _extract_business_settings_update_pending_field_arguments(message)
        tool_name = "business_settings_update"
    elif task_type == "navigation_order_update":
        field_arguments = _extract_navigation_order_update_pending_field_arguments(message)
        tool_name = "navigation_order_update"
    elif task_type == "admin_user_create":
        field_arguments = _extract_admin_user_create_pending_field_arguments(message)
        tool_name = "admin_user_create"
    elif task_type == "admin_user_update":
        field_arguments = _extract_admin_user_update_pending_field_arguments(message)
        tool_name = "admin_user_update"
    elif task_type == "admin_user_password_reset":
        field_arguments = _extract_admin_user_password_reset_pending_field_arguments(message)
        tool_name = "admin_user_password_reset"
    elif task_type == "admin_user_permission_update":
        field_arguments = _extract_admin_user_permission_update_pending_field_arguments(message)
        tool_name = "admin_user_permission_update"
    elif task_type == "platform_company_create":
        field_arguments = _extract_platform_company_create_pending_field_arguments(message)
        tool_name = "platform_company_create"
    elif task_type == "platform_company_update":
        field_arguments = _extract_platform_company_update_pending_field_arguments(message)
        tool_name = "platform_company_update"
    elif task_type == "platform_company_admin_password_reset":
        field_arguments = _extract_platform_company_admin_password_reset_pending_field_arguments(message)
        tool_name = "platform_company_admin_password_reset"
    elif task_type in {
        "purchase_order_confirm",
        "stock_in_confirm",
        "purchase_order_mark_inbound",
        "purchase_return_confirm",
        "purchase_exchange_confirm",
        "stock_out_confirm",
        "sales_return_confirm",
        "sales_exchange_confirm",
        "document_draft_delete",
    }:
        field_arguments = _extract_business_order_reference_pending_field_arguments(message)
        tool_name = task_type
    else:
        return decision

    if not field_arguments:
        return decision

    return MainAgentDecision(
        intent=task_type,
        summary="继续补全上一次未完成的业务任务。",
        model=decision.model,
        tool_name=tool_name,
        arguments=_merge_tool_arguments(previous_arguments, field_arguments),
        model_unavailable=decision.model_unavailable,
    )


def _extract_business_order_reference_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    order_no = _extract_business_order_no(normalized)
    if order_no:
        return {"order_no": order_no}

    query = _extract_business_order_reference_query(message, normalized=normalized)
    if query:
        return {"query": query}
    return {}


def _extract_inventory_unit_transfer_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    frame_numbers = _extract_sales_return_frame_numbers(message)
    if frame_numbers:
        arguments["frame_numbers"] = frame_numbers

    target_warehouse_name = _extract_inventory_transfer_target_warehouse_name(message)
    if target_warehouse_name:
        arguments["target_warehouse_name"] = target_warehouse_name

    if not frame_numbers:
        query = _extract_inventory_transfer_query(message, target_warehouse_name=target_warehouse_name)
        if query:
            arguments["query"] = query

    return arguments


def _extract_inventory_transfer_target_warehouse_name(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    match = re.search(
        r"(?:调拨到|调到|转到|移到|挪到|放到|目标仓库|调拨仓库|转入仓库|调入仓库)(?:是|为|叫|:|：)?(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-]{2,30}?)(?=仓库|车架号|车架|备注|$)",
        normalized,
    )
    if match:
        name = _strip_repair_query_noise(match.group("name"))
        if name:
            return name

    match = re.search(
        r"(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-]{2,30}?)(?:仓|仓库)",
        normalized,
    )
    if match:
        name = _strip_repair_query_noise(match.group("name"))
        if name:
            return f"{name}仓" if not name.endswith("仓") else name
    return None


def _extract_inventory_transfer_query(message: str, *, target_warehouse_name: str | None) -> str | None:
    candidate = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if target_warehouse_name:
        candidate = candidate.replace(target_warehouse_name, "")
    for frame_number in _extract_sales_return_frame_numbers(message):
        candidate = candidate.replace(frame_number, "")
    for token in (
        "调拨库存车辆",
        "库存车辆调拨",
        "调拨车辆",
        "调拨",
        "调到",
        "调拨到",
        "转到",
        "移到",
        "挪到",
        "放到",
        "目标仓库",
        "调拨仓库",
        "转入仓库",
        "调入仓库",
        "车架号",
        "车架",
        "车辆",
        "这辆车",
        "那辆车",
        "这台车",
        "那台车",
        "这辆",
        "那辆",
        "这台",
        "那台",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_business_order_reference_query_candidate(candidate):
        return candidate
    return None


def _extract_inventory_stocktake_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    frame_numbers = _extract_sales_return_frame_numbers(message)
    if frame_numbers:
        arguments["frame_numbers"] = frame_numbers

    actual_quantity = _extract_inventory_stocktake_actual_quantity(message)
    if actual_quantity is not None:
        arguments["actual_quantity"] = actual_quantity

    color = _extract_common_color(message)
    if color:
        arguments["color"] = color

    product_query = _extract_inventory_stocktake_product_query(
        message,
        color=color,
        frame_numbers=frame_numbers,
    )
    if product_query:
        arguments["product_query"] = product_query

    remark = _extract_inventory_stocktake_remark(message)
    if remark:
        arguments["remark"] = remark

    return arguments


def _extract_inventory_stocktake_actual_quantity(message: str) -> int | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None
    if any(token in normalized for token in ("没了", "没有了", "无库存", "库存清零", "清零")):
        return 0

    digit_patterns = (
        r"(?:盘点后实际库存|盘点后的实际库存|实际库存|实盘库存|实际|实盘|盘点后|盘后|现在|现有|还有|剩下|剩|库存|数量)(?:还有|有|是|为|到|成|:|：)?(?P<quantity>\d{1,4})(?:辆|台)?",
        r"(?P<quantity>\d{1,4})(?:辆|台)(?=库存|实盘|实际|了|$)",
    )
    for pattern in digit_patterns:
        match = re.search(pattern, normalized)
        if match:
            quantity = int(match.group("quantity"))
            return quantity if 0 <= quantity <= 9999 else None

    chinese_patterns = (
        r"(?:盘点后实际库存|盘点后的实际库存|实际库存|实盘库存|实际|实盘|盘点后|盘后|现在|现有|还有|剩下|剩|库存|数量)(?:还有|有|是|为|到|成|:|：)?(?P<quantity>[零一二两三四五六七八九十])(?:辆|台)?",
        r"(?P<quantity>[零一二两三四五六七八九十])(?:辆|台)(?=库存|实盘|实际|了|$)",
    )
    for pattern in chinese_patterns:
        match = re.search(pattern, normalized)
        if match:
            value = match.group("quantity")
            if value == "零":
                return 0
            quantity = _parse_simple_chinese_quantity(value)
            return quantity if quantity is not None else None
    return None


def _extract_inventory_stocktake_product_query(
    message: str,
    *,
    color: str | None,
    frame_numbers: list[str],
) -> str | None:
    candidate = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not candidate:
        return None

    candidate = re.sub(r"(?:备注|说明|原因)(?:是|为|:|：)?[\u4e00-\u9fffA-Za-z0-9_\-]{1,80}$", "", candidate)
    if color:
        candidate = candidate.replace(color, "")
    for frame_number in frame_numbers:
        candidate = candidate.replace(frame_number, "")
    candidate = re.sub(
        r"(?:盘点后实际库存|盘点后的实际库存|实际库存|实盘库存|实际|实盘|盘点后|盘后|现在|现有|还有|剩下|剩|库存|数量)(?:还有|有|是|为|到|成|:|：)?\d{1,4}(?:辆|台)?",
        "",
        candidate,
    )
    candidate = re.sub(
        r"(?:盘点后实际库存|盘点后的实际库存|实际库存|实盘库存|实际|实盘|盘点后|盘后|现在|现有|还有|剩下|剩|库存|数量)(?:还有|有|是|为|到|成|:|：)?[零一二两三四五六七八九十](?:辆|台)?",
        "",
        candidate,
    )
    candidate = re.sub(r"\d{1,4}(?:辆|台)", "", candidate)
    candidate = re.sub(r"[零一二两三四五六七八九十](?:辆|台)", "", candidate)
    for token in (
        "帮我",
        "帮忙",
        "库存盘点",
        "盘点库存",
        "盘点",
        "盘盈",
        "盘亏",
        "实际库存",
        "实盘库存",
        "实际",
        "实盘",
        "盘后",
        "现在",
        "现有",
        "还有",
        "剩下",
        "没了",
        "没有了",
        "无库存",
        "库存清零",
        "清零",
        "库存",
        "数量",
        "车型",
        "商品",
        "颜色",
        "车架号",
        "车架",
        "车辆",
        "这辆车",
        "那辆车",
        "这台车",
        "那台车",
        "这款车",
        "那款车",
        "这个车型",
        "那个车型",
        "这个商品",
        "那个商品",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_inventory_stocktake_product_query_candidate(candidate):
        return candidate
    return None


def _extract_inventory_stocktake_remark(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    match = re.search(r"(?:备注|说明|原因)(?:是|为|:|：)?(?P<remark>[\u4e00-\u9fffA-Za-z0-9_\-]{1,80})", normalized)
    if not match:
        return None
    remark = _strip_repair_query_noise(match.group("remark"))
    return remark if remark else None


def _looks_like_inventory_stocktake_product_query_candidate(query: str | None) -> bool:
    if not query:
        return False
    if len(query) < 2 or len(query) > 100:
        return False
    if query in {"盘点", "库存", "实际", "实盘", "数量", "车型", "商品", "这个", "那个", "当前"}:
        return False
    if any(token in query for token in ("盘点", "库存", "实际", "实盘", "数量", "备注")):
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z0-9]", query))


def _extract_vehicle_inspection_task_create_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    frame_numbers = _extract_sales_return_frame_numbers(message)
    if frame_numbers:
        arguments["frame_numbers"] = frame_numbers

    inspection_site_name = _extract_vehicle_inspection_site_name(message)
    if inspection_site_name:
        arguments["inspection_site_name"] = inspection_site_name

    inspector_name = _extract_vehicle_inspector_name(message)
    if inspector_name:
        arguments["inspector_name"] = inspector_name

    scheduled_at = _extract_vehicle_workflow_scheduled_at(message)
    if scheduled_at:
        arguments["scheduled_at"] = scheduled_at

    remark = _extract_vehicle_workflow_remark(message)
    if remark:
        arguments["remark"] = remark

    if not frame_numbers:
        query = _extract_vehicle_inspection_task_query(
            message,
            inspection_site_name=inspection_site_name,
            inspector_name=inspector_name,
            remark=remark,
        )
        if query:
            arguments["query"] = query

    return arguments


def _extract_vehicle_inspection_site_name(message: str) -> str | None:
    spaced_patterns = (
        r"(?:安排到|送到|送去|派到|预约到|到)\s*(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-\s]{2,80}?(?:检测场|检测站|车管所|验车点))(?=[\s，,。；;、]*(?:验车|检测|安排|派检|检测人|验车人|代办|预约|选号|时间|备注|20\d{2}|$))",
        r"(?:检测场|检测站|验车点)(?:是|为|叫|:|：)?\s*(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-\s]{2,80}?(?:检测场|检测站|车管所|验车点)?)(?=[\s，,。；;、]*(?:检测人|验车人|代办|预约|选号|时间|备注|20\d{2}|$))",
    )
    for pattern in spaced_patterns:
        match = re.search(pattern, message or "")
        if match:
            name = _strip_vehicle_workflow_name(match.group("name"))
            if _looks_like_vehicle_workflow_counterparty_name(name):
                return name

    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None

    patterns = (
        r"(?:安排到|送到|送去|派到|预约到|到)(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-]{2,50}?(?:检测场|检测站|车管所|验车点))(?=验车|检测|安排|派检|检测人|验车人|代办|预约|时间|备注|20\d{2}|$)",
        r"(?:检测场|检测站|验车点)(?:是|为|叫|:|：)?(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-]{2,50}?(?:检测场|检测站|车管所|验车点)?)(?=检测人|验车人|代办|预约|时间|备注|20\d{2}|$)",
    )
    for pattern in patterns:
        match = re.search(pattern, normalized)
        if match:
            name = _strip_vehicle_workflow_name(match.group("name"))
            if _looks_like_vehicle_workflow_counterparty_name(name):
                return name

    match = re.search(r"(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-]{2,50}?(?:检测场|检测站|车管所|验车点))", normalized)
    if match:
        name = _strip_vehicle_workflow_name(match.group("name"))
        if _looks_like_vehicle_workflow_counterparty_name(name):
            return name
    return None


def _extract_vehicle_inspector_name(message: str) -> str | None:
    spaced_patterns = (
        r"(?:检测人|验车人|派检人|代办人|代办|经办人)(?:是|为|叫|:|：)?\s*(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-\s]{2,80}?)(?=[\s，,。；;、]*(?:检测场|检测站|车管所|验车点|预约|时间|备注|20\d{2}|$))",
        r"(?:由|让|找)\s*(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-\s]{2,80}?)(?:去验车|办验车|负责验车|派检)",
    )
    for pattern in spaced_patterns:
        match = re.search(pattern, message or "")
        if match:
            name = _strip_vehicle_workflow_name(match.group("name"))
            if _looks_like_vehicle_workflow_counterparty_name(name):
                return name

    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None

    patterns = (
        r"(?:检测人|验车人|派检人|代办人|代办|经办人)(?:是|为|叫|:|：)?(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-]{2,50}?)(?=检测场|检测站|车管所|验车点|预约|时间|备注|20\d{2}|$)",
        r"(?:由|让|找)(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-]{2,50}?)(?:去验车|办验车|负责验车|派检)",
    )
    for pattern in patterns:
        match = re.search(pattern, normalized)
        if match:
            name = _strip_vehicle_workflow_name(match.group("name"))
            if _looks_like_vehicle_workflow_counterparty_name(name):
                return name
    return None


def _extract_vehicle_workflow_scheduled_at(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None

    match = re.search(
        r"(?P<year>20\d{2})[-年](?P<month>\d{1,2})[-月](?P<day>\d{1,2})(?:日|号)?(?:(?P<hour>\d{1,2})(?:[:：点时](?P<minute>\d{1,2})?分?)?)?",
        normalized,
    )
    if match:
        year = int(match.group("year"))
        month = int(match.group("month"))
        day = int(match.group("day"))
        hour = int(match.group("hour") or 0)
        minute = int(match.group("minute") or 0)
        if 1 <= month <= 12 and 1 <= day <= 31 and 0 <= hour <= 23 and 0 <= minute <= 59:
            return f"{year:04d}-{month:02d}-{day:02d}T{hour:02d}:{minute:02d}:00Z"
    return None


def _extract_vehicle_workflow_remark(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    match = re.search(r"(?:备注|说明)(?:是|为|:|：)?(?P<remark>[\u4e00-\u9fffA-Za-z0-9_\-]{1,100})", normalized)
    if not match:
        return None
    remark = _strip_repair_query_noise(match.group("remark"))
    return remark if remark else None


def _extract_vehicle_inspection_task_query(
    message: str,
    *,
    inspection_site_name: str | None,
    inspector_name: str | None,
    remark: str | None,
) -> str | None:
    candidate = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if inspection_site_name:
        candidate = candidate.replace(inspection_site_name, "")
    if inspector_name:
        candidate = candidate.replace(inspector_name, "")
    if remark:
        candidate = candidate.replace(remark, "")
    for frame_number in _extract_sales_return_frame_numbers(message):
        candidate = candidate.replace(frame_number, "")
    candidate = re.sub(r"20\d{2}[-年]\d{1,2}[-月]\d{1,2}(?:日|号)?(?:\d{1,2}(?:[:：点时]\d{1,2}?分?)?)?", "", candidate)
    for token in (
        "安排验车任务",
        "安排验车",
        "派检",
        "送去验车",
        "送到验车",
        "送到",
        "送去",
        "安排到",
        "预约到",
        "验车",
        "检测",
        "检测场",
        "检测站",
        "车管所",
        "验车点",
        "检测人",
        "验车人",
        "派检人",
        "代办人",
        "代办",
        "经办人",
        "预约",
        "时间",
        "备注",
        "车架号",
        "车架",
        "车辆",
        "这辆车",
        "那辆车",
        "这台车",
        "那台车",
        "这辆",
        "那辆",
        "这台",
        "那台",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_business_order_reference_query_candidate(candidate):
        return candidate
    return None


def _strip_vehicle_workflow_name(value: str | None) -> str:
    text = re.sub(r"[，,。.!！?？；;、：:]", "", value or "")
    for token in ("请", "帮我", "帮忙", "一下", "这个", "那个", "这位", "那位", "把"):
        text = text.replace(token, "")
    for token in ("安排", "派检", "预约", "时间"):
        text = text.replace(token, "")
    return re.sub(r"\s+", " ", text).strip()


def _looks_like_vehicle_workflow_counterparty_name(value: str | None) -> bool:
    if not value:
        return False
    if len(value) < 2 or len(value) > 100:
        return False
    if value in {"检测场", "检测站", "检测人", "验车人", "代办", "车管所", "这个", "那个"}:
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z0-9]", value))


def _extract_vehicle_inspection_cancel_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    frame_number = _extract_frame_number(message)
    if frame_number:
        arguments["frame_number"] = frame_number
    else:
        query = _extract_vehicle_inspection_cancel_query(message)
        if query:
            arguments["query"] = query
    return arguments


def _extract_vehicle_inspection_cancel_query(message: str) -> str | None:
    candidate = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    for token in (
        "取消验车预约",
        "取消验车任务",
        "取消派检",
        "撤销验车预约",
        "撤销验车任务",
        "这辆车先不要验车了",
        "这台车先不要验车了",
        "先不要验车",
        "不要验车",
        "取消",
        "撤销",
        "验车预约",
        "验车任务",
        "验车",
        "派检",
        "车架号",
        "车辆",
        "这辆车",
        "那辆车",
        "这台车",
        "那台车",
        "这辆",
        "那辆",
        "这台",
        "那台",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_business_order_reference_query_candidate(candidate):
        return candidate
    return None


def _extract_vehicle_owner_bind_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    frame_number = _extract_frame_number(message)
    if frame_number:
        arguments["frame_number"] = frame_number

    owner_name = _extract_vehicle_owner_bind_owner_name(message, frame_number=frame_number)
    if owner_name:
        arguments["owner_name"] = owner_name

    if not frame_number:
        query = _extract_vehicle_owner_bind_query(message, owner_name=owner_name)
        if query:
            arguments["query"] = query

    return arguments


def _extract_vehicle_owner_bind_owner_name(message: str, *, frame_number: str | None) -> str | None:
    patterns = (
        r"(?:车主资料绑定|绑定车主资料|绑定车主|车主档案用|设为车主|关联到车主档案)(?:给|到|为|成|是|叫|:|：)?\s*(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-\s]{2,80}?)(?=[，,。；;、]|车架号|车辆|这辆|那辆|这台|那台|$)",
        r"(?:客户|车主档案|车主)(?:是|为|叫|用|绑定到|绑定|:|：)\s*(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-\s]{2,80}?)(?=[，,。；;、]|车架号|车辆|这辆|那辆|这台|那台|$)",
    )
    for pattern in patterns:
        match = re.search(pattern, message or "")
        if match:
            name = _strip_vehicle_owner_bind_name(match.group("name"))
            if _looks_like_vehicle_owner_bind_name(name):
                return name

    candidate = message or ""
    if frame_number:
        candidate = re.sub(re.escape(frame_number), " ", candidate, flags=re.IGNORECASE)
    candidate = re.sub(r"[，,。.!！?？；;、：:]", " ", candidate)
    for token in (
        "车主资料绑定",
        "绑定车主资料",
        "绑定车主",
        "车主档案用",
        "设为车主",
        "关联到车主档案",
        "客户",
        "车主档案",
        "车主",
        "车架号",
        "车辆",
        "这辆车",
        "那辆车",
        "这台车",
        "那台车",
        "这辆",
        "那辆",
        "这台",
        "那台",
    ):
        candidate = candidate.replace(token, " ")
    candidate = _strip_vehicle_owner_bind_name(candidate)
    if _looks_like_vehicle_owner_bind_name(candidate):
        return candidate
    return None


def _extract_vehicle_owner_bind_query(message: str, *, owner_name: str | None) -> str | None:
    candidate = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if owner_name:
        candidate = candidate.replace(re.sub(r"\s+", "", owner_name), "")
        candidate = candidate.replace(owner_name, "")
    for token in (
        "车主资料绑定",
        "绑定车主资料",
        "绑定车主",
        "车主档案用",
        "设为车主",
        "关联到车主档案",
        "客户",
        "车主档案",
        "车主",
        "车架号",
        "车辆",
        "这辆车",
        "那辆车",
        "这台车",
        "那台车",
        "这辆",
        "那辆",
        "这台",
        "那台",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_business_order_reference_query_candidate(candidate):
        return candidate
    return None


def _strip_vehicle_owner_bind_name(value: str | None) -> str:
    text = re.sub(r"[，,。.!！?？；;、：:]", " ", value or "")
    for token in ("请", "帮我", "帮忙", "一下", "这个", "那个", "这位", "那位", "把", "的"):
        text = text.replace(token, " ")
    return re.sub(r"\s+", " ", text).strip()


def _looks_like_vehicle_owner_bind_name(value: str | None) -> bool:
    if not value:
        return False
    if len(value) < 2 or len(value) > 100:
        return False
    if value in {"客户", "车主", "车主档案", "这个", "那个", "这辆车", "那辆车"}:
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z0-9]", value))


def _extract_vehicle_plate_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    frame_number = _extract_frame_number(message)
    if frame_number:
        arguments["frame_number"] = frame_number

    plate_number = _extract_vehicle_plate_number(message)
    if plate_number:
        arguments["plate_number"] = plate_number

    action = _extract_vehicle_plate_update_action(message, plate_number=plate_number)
    if action:
        arguments["action"] = action

    if not frame_number:
        query = _extract_vehicle_plate_update_query(message, plate_number=plate_number)
        if query:
            arguments["query"] = query

    return arguments


def _extract_vehicle_plate_number(message: str) -> str | None:
    match = re.search(
        r"([京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼][A-Z][A-Z0-9]{5,6})",
        message or "",
        flags=re.IGNORECASE,
    )
    return match.group(1).upper() if match else None


def _extract_vehicle_plate_update_action(message: str, *, plate_number: str | None) -> str | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None
    if any(token in normalized for token in ("牌照寄出", "牌照寄出了", "号牌寄出", "号牌寄出了", "号牌已寄", "牌照已寄", "邮寄了", "已邮寄", "寄出")):
        return "ship_plate"
    if plate_number or any(
        token in normalized
        for token in ("车牌号", "牌照号", "号牌号", "上牌好了", "已上牌", "标记已上牌", "登记车牌", "录车牌")
    ):
        return "record_plate"
    if any(token in normalized for token in ("选号好了", "已选号", "号选好了", "标记已选号")):
        return "number_picked"
    return None


def _extract_vehicle_plate_update_query(message: str, *, plate_number: str | None) -> str | None:
    candidate = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if plate_number:
        candidate = candidate.replace(plate_number, "")
    for token in (
        "更新上牌进度",
        "上牌进度",
        "车牌号",
        "牌照号",
        "号牌号",
        "选号好了",
        "已选号",
        "号选好了",
        "标记已选号",
        "上牌好了",
        "已上牌",
        "标记已上牌",
        "登记车牌",
        "录车牌",
        "牌照寄出了",
        "牌照寄出",
        "号牌寄出了",
        "号牌寄出",
        "号牌已寄",
        "牌照已寄",
        "邮寄了",
        "已邮寄",
        "寄出",
        "车架号",
        "车辆",
        "这辆车",
        "那辆车",
        "这台车",
        "那台车",
        "这辆",
        "那辆",
        "这台",
        "那台",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_business_order_reference_query_candidate(candidate):
        return candidate
    return None


def _extract_vehicle_plate_schedule_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    frame_number = _extract_frame_number(message)
    if frame_number:
        arguments["frame_number"] = frame_number

    clear_schedule = any(token in normalized for token in ("取消选号预约", "清空选号预约", "取消预约", "清空预约", "不要预约"))
    if clear_schedule:
        arguments["clear_schedule"] = True
    else:
        scheduled_at = _extract_vehicle_workflow_scheduled_at(message)
        if scheduled_at:
            arguments["scheduled_at"] = scheduled_at
        inspection_site_name = _extract_vehicle_inspection_site_name(message)
        if inspection_site_name:
            arguments["inspection_site_name"] = inspection_site_name

    if not frame_number:
        query = _extract_vehicle_plate_schedule_query(message, arguments=arguments)
        if query:
            arguments["query"] = query

    return arguments


def _extract_vehicle_plate_schedule_query(message: str, *, arguments: dict[str, Any]) -> str | None:
    candidate = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    inspection_site_name = arguments.get("inspection_site_name")
    if isinstance(inspection_site_name, str) and inspection_site_name:
        candidate = candidate.replace(re.sub(r"\s+", "", inspection_site_name), "")
        candidate = candidate.replace(inspection_site_name, "")
    candidate = re.sub(r"20\d{2}[-年]\d{1,2}[-月]\d{1,2}(?:日|号)?(?:\d{1,2}(?:[:：点时]\d{1,2}?分?)?)?", "", candidate)
    for token in (
        "设置选号预约",
        "安排选号预约",
        "修改选号预约",
        "更新选号预约",
        "取消选号预约",
        "清空选号预约",
        "选号预约",
        "预约选号",
        "预约到",
        "改到",
        "改成",
        "取消预约",
        "清空预约",
        "不要预约",
        "选号",
        "预约",
        "检测场",
        "检测站",
        "车管所",
        "验车点",
        "时间",
        "车架号",
        "车辆",
        "这辆车",
        "那辆车",
        "这台车",
        "那台车",
        "这辆",
        "那辆",
        "这台",
        "那台",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_business_order_reference_query_candidate(candidate):
        return candidate
    return None


def _extract_vehicle_plate_revert_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    frame_number = _extract_frame_number(message)
    if frame_number:
        arguments["frame_number"] = frame_number

    action = _extract_vehicle_plate_revert_action(message)
    if action:
        arguments["action"] = action

    if not frame_number:
        query = _extract_vehicle_plate_revert_query(message)
        if query:
            arguments["query"] = query

    return arguments


def _extract_vehicle_plate_revert_action(message: str) -> str | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None
    if any(token in normalized for token in ("号牌邮寄", "牌照邮寄", "号牌已寄", "牌照已寄", "邮寄", "寄出", "退回已上牌")):
        return "revert_plate_shipment"
    if any(
        token in normalized
        for token in (
            "车牌录错",
            "车牌号录错",
            "撤销上牌",
            "回退上牌",
            "取消上牌",
            "退回已选号",
            "撤销车牌",
            "撤销号牌",
            "上牌错了",
            "车牌错了",
        )
    ):
        return "revert_plate_number"
    if any(token in normalized for token in ("撤销选号", "回退选号", "取消选号", "退回待选号", "选号错了")):
        return "revert_number_picked"
    return None


def _extract_vehicle_plate_revert_query(message: str) -> str | None:
    candidate = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    for token in (
        "撤销上牌进度",
        "回退上牌进度",
        "取消上牌进度",
        "回退车辆上牌进度",
        "撤销车辆上牌进度",
        "撤销选号",
        "回退选号",
        "取消选号",
        "退回待选号",
        "撤销上牌",
        "回退上牌",
        "取消上牌",
        "退回已选号",
        "撤销车牌",
        "撤销号牌",
        "车牌录错",
        "车牌号录错",
        "上牌错了",
        "车牌错了",
        "撤销号牌邮寄",
        "撤销牌照邮寄",
        "号牌邮寄",
        "牌照邮寄",
        "号牌已寄",
        "牌照已寄",
        "邮寄",
        "寄出",
        "退回已上牌",
        "上牌进度",
        "车架号",
        "车辆",
        "这辆车",
        "那辆车",
        "这台车",
        "那台车",
        "这辆",
        "那辆",
        "这台",
        "那台",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_business_order_reference_query_candidate(candidate):
        return candidate
    return None


def _extract_vehicle_inspection_result_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    frame_number = _extract_frame_number(message)
    if frame_number:
        arguments["frame_number"] = frame_number

    result = _extract_vehicle_inspection_result_value(message)
    if result:
        arguments["result"] = result

    remark = _extract_vehicle_inspection_result_remark(message)
    if remark:
        arguments["result_remark"] = remark

    if not frame_number:
        query = _extract_vehicle_inspection_result_query(message, remark=remark)
        if query:
            arguments["query"] = query

    return arguments


def _extract_vehicle_inspection_result_value(message: str) -> str | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None
    if any(token in normalized for token in ("没过", "未通过", "不通过", "不合格", "验车失败", "检测失败")):
        return "failed"
    if any(token in normalized for token in ("通过了", "已通过", "通过", "合格", "验车好了", "验车完成")):
        return "passed"
    return None


def _extract_vehicle_inspection_result_remark(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    match = re.search(r"(?:备注|原因|说明)(?:是|为|:|：)?(?P<remark>[\u4e00-\u9fffA-Za-z0-9_\-]{1,100})", normalized)
    if match:
        remark = _strip_repair_query_noise(match.group("remark"))
        return remark if remark else None

    match = re.search(r"(?:没过|未通过|不通过|不合格)(?P<remark>[\u4e00-\u9fffA-Za-z0-9_\-]{2,100})", normalized)
    if match:
        remark = _strip_repair_query_noise(match.group("remark"))
        return remark if remark else None
    return None


def _extract_vehicle_inspection_result_query(message: str, *, remark: str | None) -> str | None:
    candidate = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if remark:
        candidate = candidate.replace(remark, "")
    for token in (
        "提交验车结果",
        "标记验车结果",
        "验车结果",
        "验车通过了",
        "验车通过",
        "验车已通过",
        "验车没过",
        "验车未通过",
        "验车不通过",
        "验车不合格",
        "验车失败",
        "检测失败",
        "通过了",
        "已通过",
        "通过",
        "没过",
        "未通过",
        "不通过",
        "不合格",
        "合格",
        "车架号",
        "车辆",
        "这辆车",
        "那辆车",
        "这台车",
        "那台车",
        "这辆",
        "那辆",
        "这台",
        "那台",
        "备注",
        "原因",
        "说明",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_business_order_reference_query_candidate(candidate):
        return candidate
    return None


def _extract_vehicle_inspection_result_revert_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    frame_number = _extract_frame_number(message)
    if frame_number:
        arguments["frame_number"] = frame_number

    if not frame_number:
        query = _extract_vehicle_inspection_result_revert_query(message)
        if query:
            arguments["query"] = query

    return arguments


def _extract_vehicle_inspection_result_revert_query(message: str) -> str | None:
    candidate = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    for token in (
        "撤销验车结果",
        "回退验车结果",
        "撤回验车结果",
        "验车结果标错了",
        "验车标错了",
        "撤销",
        "回退",
        "撤回",
        "标错",
        "验车结果",
        "验车",
        "结果",
        "车架号",
        "车辆",
        "这辆车",
        "那辆车",
        "这台车",
        "那台车",
        "这辆",
        "那辆",
        "这台",
        "那台",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_business_order_reference_query_candidate(candidate):
        return candidate
    return None


def _extract_profile_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    phone_match = re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", message or "")
    if phone_match and any(token in normalized for token in ("手机", "手机号", "电话", "联系方式", "号码")):
        arguments["phone"] = phone_match.group(0)

    company_name = _extract_profile_pending_field_value(
        normalized,
        labels=("公司名称", "公司名", "门店名称", "门店名", "公司", "门店"),
    )
    if company_name:
        arguments["company_name"] = company_name

    if "公司" not in normalized and "门店" not in normalized:
        real_name = _extract_profile_pending_field_value(normalized, labels=("姓名", "名字", "名称"))
        if real_name:
            arguments["real_name"] = real_name

    return arguments


def _extract_profile_pending_field_value(normalized: str, *, labels: tuple[str, ...]) -> str | None:
    labels_pattern = "|".join(re.escape(label) for label in sorted(labels, key=len, reverse=True))
    stop_tokens = (
        "姓名",
        "名字",
        "名称",
        "手机号",
        "手机",
        "电话",
        "联系方式",
        "号码",
        "公司名称",
        "公司名",
        "门店名称",
        "门店名",
        "公司",
        "门店",
    )
    stop_pattern = "|".join(re.escape(token) for token in sorted(stop_tokens, key=len, reverse=True))
    match = re.search(
        rf"(?:{labels_pattern})(?:设置为|改成|改为|换成|补成|补为|设成|设为|变成|是|为|叫|:|：)?(?P<value>.+?)(?={stop_pattern}|$)",
        normalized,
    )
    if not match:
        return None
    value = _strip_repair_query_noise(match.group("value").strip("：:，,。；;！!？?"))
    if not value or value in {"我的资料", "当前账号资料", "资料"}:
        return None
    return value[:100]


def _extract_profile_password_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    current_password = _extract_profile_password_labeled_value(
        normalized,
        labels=("当前密码", "原密码", "旧密码", "现在密码"),
    )
    if current_password:
        arguments["current_password"] = current_password

    new_password = _extract_profile_password_labeled_value(
        normalized,
        labels=("新密码", "改成", "改为", "设置为", "设为"),
    )
    if new_password:
        arguments["new_password"] = new_password

    if "current_password" not in arguments or "new_password" not in arguments:
        passwords = _extract_password_candidates(message)
        if "current_password" not in arguments and len(passwords) >= 2:
            arguments["current_password"] = passwords[0]
        if "new_password" not in arguments and passwords:
            arguments["new_password"] = passwords[-1]

    return arguments


def _extract_profile_password_labeled_value(normalized: str, *, labels: tuple[str, ...]) -> str | None:
    labels_pattern = "|".join(re.escape(label) for label in sorted(labels, key=len, reverse=True))
    stop_tokens = (
        "当前密码",
        "原密码",
        "旧密码",
        "现在密码",
        "新密码",
        "改成",
        "改为",
        "设置为",
        "设为",
    )
    stop_pattern = "|".join(re.escape(token) for token in sorted(stop_tokens, key=len, reverse=True))
    match = re.search(
        rf"(?:{labels_pattern})(?:是|为|:|：)?(?P<value>.+?)(?={stop_pattern}|$)",
        normalized,
    )
    if not match:
        return None
    value = match.group("value").strip("：:，,。；;！!？?")
    if _looks_like_profile_password_candidate(value):
        return value
    return None


def _extract_password_candidates(message: str) -> list[str]:
    candidates: list[str] = []
    for match in re.finditer(r"[A-Za-z0-9][A-Za-z0-9_@#$%^&+=!?.-]{5,63}", message or ""):
        value = match.group(0)
        if _looks_like_profile_password_candidate(value) and value not in candidates:
            candidates.append(value)
    return candidates


def _looks_like_profile_password_candidate(value: str | None) -> bool:
    if not value:
        return False
    if len(value) < 6 or len(value) > 64:
        return False
    if re.search(r"[\u4e00-\u9fff]", value):
        return False
    return bool(re.search(r"[A-Za-z]", value) and re.search(r"\d", value))


def _extract_business_settings_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    if "库存预警" in normalized:
        match = re.search(r"(?<!\d)(?P<value>\d{1,3})(?!\d)", normalized)
        if match:
            arguments["default_stock_warning"] = int(match.group("value"))

    action = _extract_settings_list_action(normalized)
    category = _extract_settings_list_category(normalized)
    item = _extract_settings_list_item(normalized, category=category)
    if action and category and item:
        key = f"{action}_{category}"
        arguments[key] = [item]

    return arguments


def _extract_settings_list_action(normalized: str) -> str | None:
    if any(token in normalized for token in ("删除", "移除", "去掉", "删掉")):
        return "remove"
    if any(token in normalized for token in ("新增", "增加", "添加", "加一个", "加个", "加上", "加")):
        return "add"
    return None


def _extract_settings_list_category(normalized: str) -> str | None:
    if "支付方式" in normalized:
        return "payment_methods"
    if "收入分类" in normalized:
        return "income_categories"
    if "支出分类" in normalized:
        return "expense_categories"
    return None


def _extract_settings_list_item(normalized: str, *, category: str | None) -> str | None:
    if category is None:
        return None
    candidate = normalized
    for token in (
        "经营参数",
        "支付方式",
        "收入分类",
        "支出分类",
        "新增",
        "增加",
        "添加",
        "加一个",
        "加个",
        "加上",
        "删除",
        "移除",
        "去掉",
        "删掉",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if not candidate or candidate in {"一个", "一项"}:
        return None
    return candidate[:50]


def _extract_navigation_order_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return {}

    move_item = _extract_navigation_move_item(normalized)
    position = _extract_navigation_position(normalized)
    if move_item and position is not None:
        return {"move_item": move_item, "position": position}

    ordered_items = _extract_navigation_ordered_items(normalized)
    if ordered_items:
        return {"ordered_items": ordered_items}

    arguments: dict[str, Any] = {}
    if move_item:
        arguments["move_item"] = move_item
    if position is not None:
        arguments["position"] = position
    return arguments


def _extract_navigation_move_item(normalized: str) -> str | None:
    labels = ("AI 助理", "AI助理", "商品信息", "资料", "库存", "采购", "销售", "车辆状态", "验车", "财务")
    for label in labels:
        if label.replace(" ", "") in normalized:
            return label
    return None


def _extract_navigation_position(normalized: str) -> int | None:
    if any(token in normalized for token in ("第一", "第1", "最前", "最前面", "排头")):
        return 1
    match = re.search(r"(?:第|排第|排到第|到第)(?P<value>\d{1,2})(?:位|个)?", normalized)
    if match:
        value = int(match.group("value"))
        if value >= 1:
            return value
    return None


def _extract_navigation_ordered_items(normalized: str) -> list[str]:
    labels = ["AI助理", "商品信息", "资料", "库存", "采购", "销售", "车辆状态", "验车", "财务"]
    matched = [label for label in labels if label in normalized]
    if len(matched) < 2:
        return []
    return sorted(matched, key=normalized.index)


def _extract_vehicle_type_order_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return {}

    ordered_types = _extract_vehicle_type_ordered_items(normalized)
    if ordered_types:
        return {"ordered_types": ordered_types}

    move_key = _extract_vehicle_type_move_key(normalized)
    position = _extract_order_position(normalized)
    arguments: dict[str, Any] = {}
    if move_key:
        arguments["move_key"] = move_key
    if position is not None:
        arguments["position"] = position
    return arguments


def _extract_vehicle_type_ordered_items(normalized: str) -> list[str]:
    vehicle_types = ["三开", "休闲", "半棚", "全棚"]
    matched = [vehicle_type for vehicle_type in vehicle_types if vehicle_type in normalized]
    if len(matched) != len(vehicle_types):
        return []
    if not any(token in normalized for token in ("顺序", "改成", "改为", "调整")):
        return []
    return sorted(matched, key=normalized.index)


def _extract_vehicle_type_move_key(normalized: str) -> str | None:
    for vehicle_type in ("三开", "休闲", "半棚", "全棚"):
        if vehicle_type in normalized:
            return vehicle_type
    return None


def _extract_order_position(normalized: str) -> int | None:
    if any(token in normalized for token in ("第一", "第1", "最前", "最前面", "排头")):
        return 1
    if any(token in normalized for token in ("第二", "第2")):
        return 2
    if any(token in normalized for token in ("第三", "第3")):
        return 3
    if any(token in normalized for token in ("第四", "第4")):
        return 4
    match = re.search(r"(?:第|排第|排到第|到第)(?P<value>\d{1,2})(?:位|个)?", normalized)
    if match:
        value = int(match.group("value"))
        if value >= 1:
            return value
    return None


def _extract_color_group_create_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    brand = _extract_color_group_brand(normalized)
    if brand:
        arguments["brand"] = brand
    name = _extract_color_group_name(normalized, brand=brand)
    if name:
        arguments["name"] = name
    colors = _extract_color_group_colors(normalized)
    if colors:
        arguments["colors"] = colors
    return arguments


def _extract_color_group_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    brand = _extract_color_group_brand(normalized)
    if brand:
        arguments["lookup_brand"] = brand
    query = _extract_color_group_name(normalized, brand=brand)
    if query:
        arguments["query"] = query

    colors = _extract_color_group_colors(normalized)
    if colors:
        if any(token in normalized for token in ("移除", "去掉", "删除")):
            arguments["remove_colors"] = colors
        elif any(token in normalized for token in ("改成", "改为", "替换")) and "颜色" in normalized:
            arguments["colors"] = colors
        else:
            arguments["add_colors"] = colors

    new_name = _extract_color_group_rename(normalized)
    if new_name:
        arguments["name"] = new_name

    return arguments


def _extract_color_group_delete_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    brand = _extract_color_group_brand(normalized)
    if brand:
        arguments["lookup_brand"] = brand
    query = _extract_color_group_name(normalized, brand=brand)
    if query:
        arguments["query"] = query
    return arguments


def _extract_color_group_brand(normalized: str) -> str | None:
    for brand in ("金彭", "宗申"):
        if brand in normalized:
            return brand
    return None


def _extract_color_group_name(normalized: str, *, brand: str | None) -> str | None:
    if "常用色" in normalized:
        return "常用色"
    match = re.search(r"(?P<name>[\u4e00-\u9fffA-Za-z0-9_-]{2,30}颜色组)", normalized)
    if not match:
        return None
    name = match.group("name")
    if brand and name.startswith(brand):
        name = name[len(brand) :]
    for token in ("新增", "创建", "建个", "删除", "删掉", "移除", "修改", "更新", "给", "把", "这个", "当前"):
        name = name.replace(token, "")
    name = _strip_repair_query_noise(name)
    if name in {"颜色组", "这个颜色组", "当前颜色组"}:
        return None
    return name or None


def _extract_color_group_rename(normalized: str) -> str | None:
    match = re.search(r"(?:改名为|改名成|改名叫|名称改成|名称改为)(?P<name>[\u4e00-\u9fffA-Za-z0-9_-]{2,30})", normalized)
    if not match:
        return None
    name = _strip_repair_query_noise(match.group("name"))
    return name[:50] if name else None


def _extract_color_group_colors(normalized: str) -> list[str]:
    colors: list[str] = []
    for color in ("白色", "冰川蓝", "星空灰", "红色", "灰色"):
        if color in normalized and color not in colors:
            colors.append(color)
    return colors


def _extract_knowledge_create_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    title = _extract_knowledge_title(message)
    if title:
        arguments["title"] = title
        arguments["key"] = title.replace(" ", "")

    content = _extract_knowledge_content(message)
    if content:
        arguments["content"] = content
    elif not title and not any(token in normalized for token in ("标题", "题目", "名称", "知识标题")):
        content_candidate = _strip_knowledge_text_noise(message)
        if _looks_like_knowledge_content_candidate(content_candidate):
            arguments["content"] = content_candidate

    tags = _extract_knowledge_tags(message)
    if tags:
        arguments["tags"] = tags

    return arguments


def _extract_knowledge_delete_pending_field_arguments(message: str) -> dict[str, Any]:
    target = _extract_knowledge_delete_target(message)
    if not target:
        return {}
    return {"key": target.replace(" ", ""), "query": target}


def _extract_knowledge_title(message: str) -> str | None:
    match = re.search(
        r"(?:知识标题|标题|题目|名称)(?:是|为|叫|:|：)?\s*(?P<title>.+?)(?=，|,|。|；|;|内容|正文|标签|$)",
        message or "",
    )
    if not match:
        return None
    title = _strip_knowledge_text_noise(match.group("title"))
    if not title or len(title) > 120:
        return None
    return title


def _extract_knowledge_content(message: str) -> str | None:
    match = re.search(r"(?:内容|正文)(?:是|为|:|：)?\s*(?P<content>.+?)(?=，?标签|,?标签|$)", message or "")
    if not match:
        return None
    content = _strip_knowledge_text_noise(match.group("content"))
    if _looks_like_knowledge_content_candidate(content):
        return content[:4000]
    return None


def _extract_knowledge_tags(message: str) -> list[str]:
    match = re.search(r"标签(?:是|为|:|：)?\s*(?P<tags>.+)$", message or "")
    if not match:
        return []
    raw_tags = re.split(r"[、,，/\s]+", match.group("tags"))
    tags = [_strip_knowledge_text_noise(tag) for tag in raw_tags]
    return [tag for tag in dict.fromkeys(tags) if tag][:10]


def _extract_knowledge_delete_target(message: str) -> str | None:
    text = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    for token in (
        "删除AI知识",
        "删除知识",
        "删掉知识",
        "移除知识",
        "删除SOP",
        "删掉SOP",
        "删除这条规则",
        "删掉这条规则",
        "删除这个知识",
        "删掉这个知识",
        "不要再按这个规则回答",
        "不要再按这条规则回答",
        "知识",
        "规则",
        "自定义",
    ):
        text = text.replace(token, "")
    target = _strip_knowledge_text_noise(text)
    if not target:
        return None
    if target in {"这个", "这条", "当前", "该条", "该"}:
        return None
    return target[:80]


def _strip_knowledge_text_noise(value: str | None) -> str:
    return str(value or "").strip(" \t\r\n，,。；;：:！!？?")


def _looks_like_knowledge_content_candidate(value: str | None) -> bool:
    text = str(value or "").strip()
    if len(text) < 4:
        return False
    if text in {"知识内容", "内容", "正文"}:
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z0-9]", text))


def _extract_admin_user_create_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    username = _extract_admin_user_create_username(message, normalized)
    if username:
        arguments["username"] = username

    real_name = _extract_admin_user_real_name(normalized)
    if real_name:
        arguments["real_name"] = real_name

    password = _extract_admin_user_password_value(message, normalized)
    if password:
        arguments["password"] = password

    phone = _extract_admin_user_phone(message, normalized)
    if phone:
        arguments["phone"] = phone

    role = _extract_admin_user_role(normalized)
    if role:
        arguments["role"] = role

    status = _extract_admin_user_status(normalized)
    if status:
        arguments["status"] = status

    return arguments


def _extract_admin_user_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    query = _extract_admin_user_update_query(message, normalized)
    if query:
        arguments["query"] = query

    real_name = _extract_admin_user_real_name(normalized)
    if real_name:
        arguments["real_name"] = real_name

    phone = _extract_admin_user_phone(message, normalized, require_phone_label=True)
    if phone:
        arguments["phone"] = phone

    role = _extract_admin_user_role(normalized)
    if role:
        arguments["role"] = role

    status = _extract_admin_user_status(normalized)
    if status:
        arguments["status"] = status

    return arguments


def _extract_admin_user_password_reset_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    query = _extract_admin_user_password_reset_query(message, normalized)
    if query:
        arguments["query"] = query

    password = _extract_admin_user_password_value(message, normalized)
    if password:
        arguments["password"] = password

    return arguments


def _extract_admin_user_create_username(message: str, normalized: str) -> str | None:
    labeled = _extract_admin_user_labeled_value(normalized, labels=("登录账号", "用户名", "账号"))
    if _looks_like_admin_user_login_candidate(labeled):
        return labeled
    return _extract_admin_user_login_token(message)


def _extract_admin_user_update_query(message: str, normalized: str) -> str | None:
    labeled = _extract_admin_user_labeled_value(
        normalized,
        labels=("登录账号", "用户名", "后台账号", "账号", "用户", "员工"),
    )
    if _looks_like_admin_user_query_candidate(labeled):
        return labeled

    username = _extract_admin_user_login_token(message)
    if username:
        return username

    phone_match = re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", message or "")
    if phone_match and not any(token in normalized for token in ("手机", "手机号", "电话", "联系方式", "号码")):
        return phone_match.group(0)

    candidate = normalized
    for marker in (
        "真实姓名",
        "姓名",
        "名字",
        "手机号",
        "手机",
        "电话",
        "角色",
        "状态",
        "停用",
        "启用",
        "改成",
        "改为",
        "设成",
        "设为",
        "设置为",
    ):
        if marker in candidate:
            candidate = candidate.split(marker, 1)[0]
            break
    for token in (
        "给",
        "把",
        "将",
        "后台账号",
        "账号",
        "用户",
        "员工",
        "改一下",
        "修改",
        "更新",
        "资料",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_admin_user_query_candidate(candidate):
        return candidate
    return None


def _extract_admin_user_password_reset_query(message: str, normalized: str) -> str | None:
    labeled = _extract_admin_user_labeled_value(
        normalized,
        labels=("登录账号", "用户名", "后台账号", "账号", "用户", "员工"),
    )
    if _looks_like_admin_user_query_candidate(labeled):
        return labeled

    username = _extract_admin_user_login_token(message)
    if username:
        return username

    phone_match = re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", message or "")
    if phone_match:
        return phone_match.group(0)

    candidate = normalized
    for marker in ("重置密码", "登录密码", "新密码", "密码", "设为", "设置为", "改成", "改为", "为"):
        if marker in candidate:
            candidate = candidate.split(marker, 1)[0]
            break
    for token in ("给", "帮", "帮我", "后台账号", "账号", "用户", "员工", "重置", "登录"):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_admin_user_query_candidate(candidate):
        return candidate
    return None


def _extract_admin_user_labeled_value(normalized: str, *, labels: tuple[str, ...], secret: bool = False) -> str | None:
    labels_pattern = "|".join(re.escape(label) for label in sorted(labels, key=len, reverse=True))
    stop_tokens = (
        "登录账号",
        "用户名",
        "后台账号",
        "账号",
        "用户",
        "员工",
        "真实姓名",
        "姓名",
        "名字",
        "手机号",
        "手机",
        "电话",
        "联系方式",
        "号码",
        "初始密码",
        "新密码",
        "登录密码",
        "密码",
        "角色",
        "状态",
        "停用",
        "启用",
    )
    stop_pattern = "|".join(re.escape(token) for token in sorted(stop_tokens, key=len, reverse=True))
    match = re.search(
        rf"(?:{labels_pattern})(?:设置为|改成|改为|换成|补成|补为|设成|设为|变成|是|为|叫|:|：)?(?P<value>.+?)(?={stop_pattern}|$)",
        normalized,
    )
    if not match:
        return None
    value = match.group("value").strip("：:，,。；;！!？?")
    if secret:
        return value or None
    value = _strip_repair_query_noise(value)
    return value or None


def _extract_admin_user_real_name(normalized: str) -> str | None:
    value = _extract_admin_user_labeled_value(normalized, labels=("真实姓名", "姓名", "名字"))
    if value and _looks_like_admin_user_real_name_candidate(value):
        return value
    match = re.search(r"(?:改名叫|改名为|改名成|叫)(?P<name>[\u4e00-\u9fffA-Za-z0-9_]{1,50})", normalized)
    if match:
        name = _strip_repair_query_noise(match.group("name"))
        if _looks_like_admin_user_real_name_candidate(name):
            return name
    return None


def _extract_admin_user_phone(
    message: str,
    normalized: str,
    *,
    require_phone_label: bool = False,
) -> str | None:
    if require_phone_label and not any(token in normalized for token in ("手机", "手机号", "电话", "联系方式", "号码")):
        return None
    phone_match = re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", message or "")
    if phone_match:
        return phone_match.group(0)
    return None


def _extract_admin_user_role(normalized: str) -> str | None:
    for role in ("超级管理员", "店长", "销售", "财务", "仓管"):
        if role in normalized:
            return role
    return None


def _extract_admin_user_status(normalized: str) -> str | None:
    if "停用" in normalized:
        return "停用"
    if "启用" in normalized:
        return "启用"
    return None


def _extract_admin_user_login_token(message: str) -> str | None:
    for match in re.finditer(r"[A-Za-z][A-Za-z0-9_-]{2,49}", message or ""):
        candidate = match.group(0)
        if _looks_like_admin_user_login_candidate(candidate):
            return candidate
    return None


def _extract_admin_user_password_value(message: str, normalized: str) -> str | None:
    labeled = _extract_admin_user_labeled_value(
        normalized,
        labels=("初始密码", "新密码", "登录密码", "密码"),
        secret=True,
    )
    if _looks_like_admin_user_password_candidate(labeled, allow_login_like=True):
        return labeled

    matches = [
        match.group(0)
        for match in re.finditer(r"[A-Za-z0-9][A-Za-z0-9_@#$%^&+=!?.-]{5,63}", message or "")
    ]
    for candidate in reversed(matches):
        if _looks_like_admin_user_password_candidate(candidate):
            return candidate
    return None


def _looks_like_admin_user_login_candidate(value: str | None) -> bool:
    if not value:
        return False
    if len(value) < 3 or len(value) > 50:
        return False
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", value):
        return False
    lowered = value.lower()
    if lowered in {"username", "user", "admin", "password", "pass"}:
        return False
    if "pass" in lowered and re.search(r"\d", value):
        return False
    return True


def _looks_like_admin_user_query_candidate(value: str | None) -> bool:
    if not value:
        return False
    if len(value) < 2 or len(value) > 100:
        return False
    if value in {"账号", "用户", "员工", "后台账号", "这个", "那个", "当前", "密码"}:
        return False
    if value in {"超级管理员", "店长", "销售", "财务", "仓管", "启用", "停用"}:
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z0-9]", value))


def _looks_like_admin_user_real_name_candidate(value: str | None) -> bool:
    if not value:
        return False
    if len(value) > 50:
        return False
    if value in {"姓名", "名字", "账号", "用户", "员工"}:
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z0-9]", value))


def _looks_like_admin_user_password_candidate(value: str | None, *, allow_login_like: bool = False) -> bool:
    if not value:
        return False
    if len(value) < 6 or len(value) > 64:
        return False
    if re.search(r"[\u4e00-\u9fff]", value):
        return False
    if not re.search(r"[A-Za-z]", value):
        return False
    if not re.search(r"\d", value):
        return False
    if not allow_login_like and _looks_like_admin_user_login_candidate(value):
        return False
    return True


def _extract_admin_user_permission_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    action = _extract_admin_user_permission_action(message)
    if action:
        arguments["action"] = action

    permission_names = _extract_admin_user_permission_names(message)
    if permission_names:
        arguments["permission_names"] = permission_names

    query = _extract_admin_user_permission_query(
        message,
        permission_names=permission_names,
    )
    if query:
        arguments["query"] = query

    return arguments


def _extract_admin_user_permission_action(message: str) -> str | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None
    if any(token in normalized for token in ("只设成", "只设为", "只保留", "替换", "改成", "设成", "设为")):
        return "set"
    if any(token in normalized for token in ("去掉", "移除", "取消", "收回", "删除", "关掉", "禁用")):
        return "remove"
    if any(token in normalized for token in ("加", "新增", "添加", "开通", "授予", "给")):
        return "add"
    return None


def _extract_admin_user_permission_names(message: str) -> list[str]:
    normalized = re.sub(r"\s+", "", message or "")
    permission_tokens = (
        ("用户管理", "用户管理"),
        ("账号管理", "用户管理"),
        ("用户权限", "用户管理"),
        ("后台账号", "用户管理"),
        ("仓库管理", "仓库管理"),
        ("仓库", "仓库管理"),
        ("业务设置", "业务设置"),
        ("经营参数", "业务设置"),
        ("审计查看", "审计查看"),
        ("审计", "审计查看"),
        ("商品库存", "库存"),
        ("库存", "库存"),
        ("商品", "库存"),
        ("往来对象", "客户"),
        ("客户", "客户"),
        ("供应商", "客户"),
        ("采购入库", "采购"),
        ("采购", "采购"),
        ("入库", "采购"),
        ("销售出库", "销售"),
        ("销售", "销售"),
        ("出库", "销售"),
        ("财务记录", "财务"),
        ("财务", "财务"),
        ("资金账户", "资金账户"),
        ("账户", "资金账户"),
        ("验车上牌", "验车上牌"),
        ("验车", "验车上牌"),
        ("上牌", "验车上牌"),
    )
    result: list[str] = []
    for token, label in permission_tokens:
        if token in normalized and label not in result:
            result.append(label)
    return result


def _extract_admin_user_permission_query(
    message: str,
    *,
    permission_names: list[str],
) -> str | None:
    candidate = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    for permission_name in permission_names:
        candidate = candidate.replace(permission_name, "")
    for token in (
        "用户管理",
        "账号管理",
        "用户权限",
        "后台账号",
        "仓库管理",
        "仓库",
        "业务设置",
        "经营参数",
        "审计查看",
        "审计",
        "商品库存",
        "库存",
        "商品",
        "往来对象",
        "客户",
        "供应商",
        "采购入库",
        "采购",
        "入库",
        "销售出库",
        "销售",
        "出库",
        "财务记录",
        "财务",
        "资金账户",
        "账户",
        "验车上牌",
        "验车",
        "上牌",
        "权限明细",
        "权限",
        "改权限",
        "调整权限",
        "更新权限",
        "新增权限",
        "添加权限",
        "开通权限",
        "授予权限",
        "移除权限",
        "去掉权限",
        "取消权限",
        "收回权限",
        "替换权限",
        "给",
        "帮",
        "加",
        "新增",
        "添加",
        "开通",
        "授予",
        "去掉",
        "移除",
        "取消",
        "收回",
        "删除",
        "只设成",
        "只设为",
        "只保留",
        "替换",
        "改成",
        "设成",
        "设为",
        "账号",
        "用户",
        "员工",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_admin_user_permission_query_candidate(candidate):
        return candidate
    return None


def _looks_like_admin_user_permission_query_candidate(query: str | None) -> bool:
    if not query:
        return False
    if len(query) < 2 or len(query) > 100:
        return False
    if query in {"权限", "账号", "用户", "员工", "这个", "那个", "当前"}:
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z0-9]", query))


def _extract_platform_company_create_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    company_name = _extract_platform_company_name(normalized)
    if company_name:
        arguments["company_name"] = company_name

    username = _extract_platform_company_username(normalized)
    if username:
        arguments["username"] = username

    real_name = _extract_platform_company_real_name(normalized)
    if real_name:
        arguments["real_name"] = real_name

    phone = _extract_admin_user_phone(message, normalized)
    if phone:
        arguments["phone"] = phone

    password = _extract_platform_company_password_value(message, normalized)
    if password:
        arguments["password"] = password

    access_status = _extract_platform_company_access_status(normalized)
    if access_status:
        arguments["access_status"] = access_status

    trial_days = _extract_platform_company_trial_days(normalized)
    if trial_days is not None:
        arguments["trial_days"] = trial_days

    note = _extract_platform_company_note(normalized)
    if note is not None:
        arguments["note"] = note

    return arguments


def _extract_platform_company_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    query = _extract_platform_company_query(normalized)
    if query:
        arguments["query"] = query

    company_name = _extract_platform_company_update_name(normalized)
    if company_name:
        arguments["company_name"] = company_name

    access_status = _extract_platform_company_access_status(normalized)
    if access_status:
        arguments["access_status"] = access_status

    note = _extract_platform_company_note(normalized)
    if note is not None:
        arguments["note"] = note

    return arguments


def _extract_platform_company_admin_password_reset_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    query = _extract_platform_company_password_reset_query(normalized)
    if query:
        arguments["query"] = query

    password = _extract_platform_company_password_value(message, normalized)
    if password:
        arguments["password"] = password

    return arguments


def _extract_platform_company_labeled_value(normalized: str, *, labels: tuple[str, ...], secret: bool = False) -> str | None:
    labels_pattern = "|".join(re.escape(label) for label in sorted(labels, key=len, reverse=True))
    stop_tokens = (
        "客户公司",
        "门店公司",
        "公司名称",
        "公司名",
        "管理员账号",
        "登录账号",
        "用户名",
        "账号",
        "联系人",
        "管理员姓名",
        "姓名",
        "手机号",
        "手机",
        "电话",
        "联系方式",
        "号码",
        "初始密码",
        "新密码",
        "管理员密码",
        "密码",
        "开通状态",
        "状态",
        "试用天数",
        "试用期",
        "试用截止",
        "备注",
        "说明",
        "试用",
        "正式",
        "停用",
    )
    stop_pattern = "|".join(re.escape(token) for token in sorted(stop_tokens, key=len, reverse=True))
    match = re.search(
        rf"(?:{labels_pattern})(?:设置为|改成|改为|换成|补成|补为|设成|设为|变成|是|为|叫|:|：)?(?P<value>.+?)(?={stop_pattern}|$)",
        normalized,
    )
    if not match:
        return None
    value = match.group("value").strip("：:，,。；;！!？?")
    if secret:
        return value or None
    value = _strip_repair_query_noise(value)
    return value or None


def _extract_platform_company_name(normalized: str) -> str | None:
    value = _extract_platform_company_labeled_value(
        normalized,
        labels=("公司名称", "公司名", "客户公司", "门店公司"),
    )
    if _looks_like_platform_company_name_candidate(value):
        return value
    return None


def _extract_platform_company_update_name(normalized: str) -> str | None:
    value = _extract_platform_company_labeled_value(normalized, labels=("公司名称", "公司名"))
    if _looks_like_platform_company_name_candidate(value):
        return value
    return None


def _extract_platform_company_username(normalized: str) -> str | None:
    value = _extract_platform_company_labeled_value(
        normalized,
        labels=("管理员账号", "登录账号", "用户名", "账号"),
        secret=True,
    )
    if _looks_like_platform_company_username_candidate(value):
        return value
    return None


def _extract_platform_company_password_value(message: str, normalized: str) -> str | None:
    labeled = _extract_platform_company_labeled_value(
        normalized,
        labels=("初始密码", "新密码", "管理员密码", "密码"),
        secret=True,
    )
    if _looks_like_admin_user_password_candidate(labeled, allow_login_like=True):
        return labeled
    return _extract_admin_user_password_value(message, normalized)


def _extract_platform_company_real_name(normalized: str) -> str | None:
    value = _extract_platform_company_labeled_value(normalized, labels=("联系人", "管理员姓名", "姓名"))
    if value and len(value) <= 50 and re.search(r"[\u4e00-\u9fffA-Za-z0-9]", value):
        return value
    return None


def _extract_platform_company_access_status(normalized: str) -> str | None:
    if "停用" in normalized:
        return "停用"
    if "转正式" in normalized or "正式" in normalized:
        return "正式"
    if "试用" in normalized:
        return "试用"
    return None


def _extract_platform_company_trial_days(normalized: str) -> int | None:
    match = re.search(r"试用(?:期|天数)?(?P<days>\d{1,3})天", normalized)
    if not match:
        match = re.search(r"(?P<days>\d{1,3})天", normalized)
    if not match:
        return None
    days = int(match.group("days"))
    if 1 <= days <= 365:
        return days
    return None


def _extract_platform_company_note(normalized: str) -> str | None:
    value = _extract_platform_company_labeled_value(normalized, labels=("备注", "说明"))
    if value is None:
        return None
    return value[:500]


def _extract_platform_company_query(normalized: str) -> str | None:
    labeled = _extract_platform_company_labeled_value(normalized, labels=("客户公司", "门店公司"))
    if _looks_like_platform_company_query_candidate(labeled):
        return labeled

    candidate = normalized
    for marker in (
        "转正式",
        "恢复试用",
        "试用截止",
        "开通状态",
        "状态",
        "停用",
        "正式",
        "试用",
        "备注",
        "说明",
        "公司名称",
        "公司名",
        "改成",
        "改为",
        "设成",
        "设为",
        "设置为",
    ):
        if marker in candidate:
            candidate = candidate.split(marker, 1)[0]
            break
    for token in (
        "给",
        "把",
        "将",
        "帮",
        "帮我",
        "更新客户公司",
        "更新门店公司",
        "修改客户公司",
        "修改门店公司",
        "客户公司",
        "门店公司",
        "这家公司",
        "这个公司",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_platform_company_query_candidate(candidate):
        return candidate
    return None


def _extract_platform_company_password_reset_query(normalized: str) -> str | None:
    labeled = _extract_platform_company_labeled_value(normalized, labels=("客户公司", "门店公司", "公司名称", "公司名"))
    if _looks_like_platform_company_query_candidate(labeled):
        return labeled

    candidate = normalized
    for marker in ("管理员密码", "新密码", "密码", "重置", "设为", "设置为", "改成", "改为", "为"):
        if marker in candidate:
            candidate = candidate.split(marker, 1)[0]
            break
    for token in (
        "给",
        "把",
        "将",
        "帮",
        "帮我",
        "客户公司",
        "门店公司",
        "这家公司",
        "这个公司",
        "管理员",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_admin_user_password_candidate(candidate, allow_login_like=True):
        return None
    if _looks_like_platform_company_query_candidate(candidate):
        return candidate
    return None


def _looks_like_platform_company_name_candidate(value: str | None) -> bool:
    if not value:
        return False
    if len(value) < 2 or len(value) > 100:
        return False
    if value in {"客户公司", "门店公司", "公司", "公司名称", "公司名"}:
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z0-9]", value))


def _looks_like_platform_company_username_candidate(value: str | None) -> bool:
    if not value:
        return False
    if len(value) < 3 or len(value) > 50:
        return False
    if re.search(r"[\u4e00-\u9fff\s]", value):
        return False
    return bool(re.fullmatch(r"[A-Za-z0-9_.@-]+", value))


def _looks_like_platform_company_query_candidate(value: str | None) -> bool:
    if not value:
        return False
    if len(value) < 2 or len(value) > 100:
        return False
    if value in {"客户公司", "门店公司", "公司", "这家公司", "这个公司", "密码"}:
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z0-9]", value))


def _extract_business_order_reference_query(message: str, *, normalized: str) -> str | None:
    labeled_query = _extract_account_labeled_value(
        normalized,
        labels=("单号", "供应商", "客户", "车型", "商品", "关键词"),
    )
    if _looks_like_business_order_reference_query_candidate(labeled_query):
        return labeled_query

    candidate = normalized
    for token in (
        "采购下单草稿",
        "采购退货草稿",
        "采购换货草稿",
        "销售出库草稿",
        "销售退货草稿",
        "销售换货草稿",
        "采购草稿",
        "入库草稿",
        "出库草稿",
        "业务草稿单",
        "业务草稿",
        "采购下单",
        "采购退货",
        "采购换货",
        "销售出库",
        "销售退货",
        "销售换货",
        "确认入库",
        "确认出库",
        "确认采购",
        "确认销售",
        "确认",
        "提交",
        "正式",
        "标记已入库",
        "标记入库",
        "到货了",
        "已入库",
        "入库",
        "删除业务草稿单",
        "删除草稿单",
        "删除草稿",
        "删掉草稿",
        "删除",
        "删掉",
        "这张单",
        "这张",
        "这单",
        "这个单",
        "当前单",
        "单据",
        "草稿单",
        "草稿",
        "单号",
        "供应商",
        "客户",
        "车型",
        "商品",
        "关键词",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_business_order_reference_query_candidate(candidate):
        return candidate

    leading_name = _extract_leading_counterparty_name(message)
    if _looks_like_business_order_reference_query_candidate(leading_name):
        return leading_name
    return None


def _looks_like_business_order_reference_query_candidate(query: str | None) -> bool:
    if not query:
        return False
    if len(query) < 2 or len(query) > 100:
        return False
    if query in {"采购", "销售", "入库", "出库", "退货", "换货", "草稿", "单据", "单号", "这个", "当前"}:
        return False
    if any(token in query for token in ("确认", "提交", "删除", "删掉", "标记", "入库了", "已入库", "草稿")):
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z0-9]", query))


def _extract_purchase_order_draft_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    supplier_name = _extract_supplier_name_from_draft_message(message)
    if supplier_name:
        arguments["supplier_name"] = supplier_name

    item = _extract_purchase_or_stock_in_draft_item(message, supplier_name=supplier_name, include_frame_numbers=False)
    if item is not None:
        arguments["items"] = [item]

    return arguments


def _extract_stock_in_draft_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    supplier_name = _extract_supplier_name_from_draft_message(message)
    if supplier_name:
        arguments["supplier_name"] = supplier_name

    warehouse_name = _extract_warehouse_name_from_draft_message(message)
    if warehouse_name:
        arguments["warehouse_name"] = warehouse_name

    item = _extract_purchase_or_stock_in_draft_item(message, supplier_name=supplier_name, include_frame_numbers=True)
    if item is not None:
        arguments["items"] = [item]

    return arguments


def _extract_purchase_order_draft_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    order_nos = _extract_business_order_numbers(message)
    target_order_no = next((order_no for order_no in order_nos if order_no.startswith("CGXD")), None)
    if target_order_no:
        arguments["order_no"] = target_order_no

    supplier_name = _extract_purchase_update_supplier_name(message)
    if supplier_name:
        arguments["supplier_name"] = supplier_name

    item = _extract_purchase_order_draft_update_item(
        message,
        supplier_name=supplier_name,
        order_no=target_order_no,
    )
    if item is not None:
        arguments["items"] = [item]

    if "order_no" not in arguments:
        query = _extract_purchase_order_draft_update_query(message, item=item)
        if query:
            arguments["query"] = query

    return arguments


def _extract_stock_in_draft_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    order_nos = _extract_business_order_numbers(message)
    target_order_no = next((order_no for order_no in order_nos if order_no.startswith("RK")), None)
    if target_order_no:
        arguments["order_no"] = target_order_no

    supplier_name = _extract_purchase_update_supplier_name(message)
    if supplier_name:
        arguments["supplier_name"] = supplier_name

    warehouse_name = _extract_warehouse_name_from_draft_message(message)
    if warehouse_name:
        arguments["warehouse_name"] = warehouse_name

    item = _extract_stock_in_draft_update_item(
        message,
        supplier_name=supplier_name,
        warehouse_name=warehouse_name,
        order_no=target_order_no,
    )
    if item is not None:
        arguments["items"] = [item]

    if "order_no" not in arguments:
        query = _extract_stock_in_draft_update_query(message, item=item)
        if query:
            arguments["query"] = query

    return arguments


def _extract_purchase_return_draft_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    supplier_name = _extract_supplier_name_from_draft_message(message)
    if supplier_name:
        arguments["supplier_name"] = supplier_name

    warehouse_name = _extract_warehouse_name_from_draft_message(message)
    if warehouse_name:
        arguments["warehouse_name"] = warehouse_name

    item = _extract_purchase_or_stock_in_draft_item(message, supplier_name=supplier_name, include_frame_numbers=True)
    if item is not None:
        arguments["items"] = [item]

    return arguments


def _extract_purchase_return_draft_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    order_nos = _extract_business_order_numbers(message)
    target_order_no = next((order_no for order_no in order_nos if order_no.startswith("CGTH")), None)
    if target_order_no:
        arguments["order_no"] = target_order_no

    supplier_name = _extract_purchase_update_supplier_name(message)
    if supplier_name:
        arguments["supplier_name"] = supplier_name

    warehouse_name = _extract_warehouse_name_from_draft_message(message)
    if warehouse_name:
        arguments["warehouse_name"] = warehouse_name

    item = _extract_purchase_return_draft_update_item(
        message,
        supplier_name=supplier_name,
        warehouse_name=warehouse_name,
        order_no=target_order_no,
    )
    if item is not None:
        arguments["items"] = [item]

    if "order_no" not in arguments:
        query = _extract_purchase_return_draft_update_query(message, item=item)
        if query:
            arguments["query"] = query

    return arguments


def _extract_purchase_exchange_draft_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    supplier_name = _extract_supplier_name_from_draft_message(message)
    if supplier_name:
        arguments["supplier_name"] = supplier_name

    warehouse_name = _extract_warehouse_name_from_draft_message(message)
    if warehouse_name:
        arguments["warehouse_name"] = warehouse_name

    item = _extract_purchase_exchange_draft_item(message, supplier_name=supplier_name, warehouse_name=warehouse_name)
    if item is not None:
        arguments["items"] = [item]

    return arguments


def _extract_purchase_exchange_draft_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    order_nos = _extract_business_order_numbers(message)
    target_order_no = next((order_no for order_no in order_nos if order_no.startswith("CGHH")), None)
    if target_order_no:
        arguments["order_no"] = target_order_no

    supplier_name = _extract_purchase_update_supplier_name(message)
    if supplier_name:
        arguments["supplier_name"] = supplier_name

    warehouse_name = _extract_warehouse_name_from_draft_message(message)
    if warehouse_name:
        arguments["warehouse_name"] = warehouse_name

    item = _extract_purchase_exchange_draft_update_item(
        message,
        supplier_name=supplier_name,
        warehouse_name=warehouse_name,
        order_no=target_order_no,
    )
    if item is not None:
        arguments["items"] = [item]

    if "order_no" not in arguments:
        query = _extract_purchase_exchange_draft_update_query(message, item=item)
        if query:
            arguments["query"] = query

    return arguments


def _extract_sales_return_draft_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    customer_name = _extract_sales_return_customer_name_from_draft_message(message)
    if customer_name:
        arguments["customer_name"] = customer_name

    warehouse_name = _extract_warehouse_name_from_draft_message(message)
    if warehouse_name:
        arguments["warehouse_name"] = warehouse_name

    order_no = _extract_business_order_no(message)
    if order_no and order_no.startswith("CK"):
        arguments["source_stock_out_order_no"] = order_no

    item = _extract_sales_return_draft_item(
        message,
        customer_name=customer_name,
        warehouse_name=warehouse_name,
        source_stock_out_order_no=order_no if order_no and order_no.startswith("CK") else None,
    )
    if item is not None:
        arguments["items"] = [item]

    return arguments


def _extract_sales_exchange_draft_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    customer_name = _extract_sales_return_customer_name_from_draft_message(message)
    if customer_name:
        arguments["customer_name"] = customer_name

    warehouse_name = _extract_warehouse_name_from_draft_message(message)
    if warehouse_name:
        arguments["warehouse_name"] = warehouse_name

    order_no = _extract_business_order_no(message)
    if order_no and order_no.startswith("CK"):
        arguments["source_stock_out_order_no"] = order_no

    item = _extract_sales_exchange_draft_item(
        message,
        customer_name=customer_name,
        warehouse_name=warehouse_name,
        source_stock_out_order_no=order_no if order_no and order_no.startswith("CK") else None,
    )
    if item is not None:
        arguments["items"] = [item]

    return arguments


def _extract_sales_return_draft_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    order_nos = _extract_business_order_numbers(message)
    target_order_no = next((order_no for order_no in order_nos if order_no.startswith("XSTH")), None)
    source_order_no = next((order_no for order_no in order_nos if order_no.startswith("CK")), None)
    if target_order_no:
        arguments["order_no"] = target_order_no
    if source_order_no:
        arguments["source_stock_out_order_no"] = source_order_no

    customer_name = _extract_stock_out_update_customer_name(message)
    if customer_name:
        arguments["customer_name"] = customer_name

    warehouse_name = _extract_warehouse_name_from_draft_message(message)
    if warehouse_name:
        arguments["warehouse_name"] = warehouse_name

    business_type = _extract_sales_return_update_business_type(message)
    if business_type:
        arguments["business_type"] = business_type

    item = _extract_sales_return_draft_update_item(
        message,
        customer_name=customer_name,
        warehouse_name=warehouse_name,
        target_order_no=target_order_no,
        source_order_no=source_order_no,
    )
    if item is not None:
        arguments["items"] = [item]

    if "order_no" not in arguments:
        query = _extract_sales_return_draft_update_query(message, item=item)
        if query:
            arguments["query"] = query

    return arguments


def _extract_sales_exchange_draft_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    order_nos = _extract_business_order_numbers(message)
    target_order_no = next((order_no for order_no in order_nos if order_no.startswith("XSHH")), None)
    source_order_no = next((order_no for order_no in order_nos if order_no.startswith("CK")), None)
    if target_order_no:
        arguments["order_no"] = target_order_no
    if source_order_no:
        arguments["source_stock_out_order_no"] = source_order_no

    customer_name = _extract_stock_out_update_customer_name(message)
    if customer_name:
        arguments["customer_name"] = customer_name

    warehouse_name = _extract_warehouse_name_from_draft_message(message)
    if warehouse_name:
        arguments["warehouse_name"] = warehouse_name

    business_type = _extract_sales_exchange_update_business_type(message)
    if business_type:
        arguments["business_type"] = business_type

    item = _extract_sales_exchange_draft_update_item(
        message,
        customer_name=customer_name,
        warehouse_name=warehouse_name,
        target_order_no=target_order_no,
        source_order_no=source_order_no,
    )
    if item is not None:
        arguments["items"] = [item]

    if "order_no" not in arguments:
        query = _extract_sales_exchange_draft_update_query(message, item=item)
        if query:
            arguments["query"] = query

    return arguments


def _extract_sales_return_customer_name_from_draft_message(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    match = re.search(
        r"(?:退货客户|客户)(?:是|为|叫|:|：)?(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-]{2,30}?)(?=原出库单|出库单|仓库|车型|商品|金戈|雅迪|劲客|不要|不想要|退货|退掉|这辆|那辆|这台|那台|银白|红色|黑色|白色|蓝色|灰色|黄色|\d{1,3}[辆台]|[一二两三四五六七八九十][辆台]|售价|价格|单价|卖价|车架号|$)",
        normalized,
    )
    if match:
        name = _strip_repair_query_noise(match.group("name"))
        if _looks_like_counterparty_repair_candidate(name):
            return name

    customer_name = _extract_stock_out_customer_name(message)
    if customer_name:
        return customer_name

    leading_name = _extract_leading_counterparty_name(message)
    if leading_name:
        return leading_name
    return None


def _extract_sales_return_draft_item(
    message: str,
    *,
    customer_name: str | None,
    warehouse_name: str | None,
    source_stock_out_order_no: str | None,
) -> dict[str, Any] | None:
    if not _looks_like_sales_return_item_supplement(message, customer_name=customer_name):
        return None

    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    quantity = _extract_contextual_stock_out_quantity(message) or 1
    color = _extract_common_color(message)
    unit_price = _extract_contextual_unit_price(message)
    frame_numbers = _extract_sales_return_frame_numbers(message)

    product_query = normalized
    for value in (customer_name, warehouse_name, source_stock_out_order_no, color):
        if value:
            product_query = product_query.replace(value, "")
    for frame_number in frame_numbers:
        product_query = product_query.replace(frame_number, "")
    product_query = re.sub(r"(?:CGXD|CGTH|CGHH|XSTH|XSHH|RK|CK|CG|CW)\d{6,}", "", product_query, flags=re.IGNORECASE)
    product_query = re.sub(r"\d{1,3}[辆台]", "", product_query)
    product_query = re.sub(r"[一二两三四五六七八九十][辆台]", "", product_query)
    product_query = re.sub(r"(?:售价|价格|单价|卖价)(?:是|为|按|到|成|:|：)?\d{2,7}(?:\.\d{1,2})?(?:元)?", "", product_query)
    product_query = re.sub(r"\d{2,7}(?:\.\d{1,2})?(?:元)?(?:售价|价格|单价|卖价)", "", product_query)
    for token in (
        "帮我",
        "帮忙",
        "销售退货",
        "客户退货",
        "退货草稿",
        "退货单",
        "给客户退车",
        "客户不要",
        "不要这辆车了",
        "不要这台车了",
        "不要这辆",
        "不要这台",
        "退掉这辆车",
        "退掉这台车",
        "退掉",
        "原出库单",
        "出库单",
        "客户",
        "仓库",
        "车型",
        "商品",
        "车架号",
        "车架",
        "车辆",
        "这辆车",
        "那辆车",
        "这台车",
        "那台车",
        "这辆",
        "那辆",
        "这台",
        "那台",
        "退货",
        "退车",
        "退",
        "车",
    ):
        product_query = product_query.replace(token, "")
    product_query = _strip_repair_query_noise(product_query)

    item: dict[str, Any] = {"product_query": product_query or None, "color": color, "quantity": quantity}
    if unit_price is not None:
        item["unit_price"] = unit_price
    if frame_numbers:
        item["frame_numbers"] = frame_numbers
    return item


def _looks_like_sales_return_item_supplement(message: str, *, customer_name: str | None) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if customer_name:
        normalized = normalized.replace(customer_name, "")
    normalized = re.sub(r"(?:CGXD|CGTH|CGHH|XSTH|XSHH|RK|CK|CG|CW)\d{6,}", "", normalized, flags=re.IGNORECASE)
    for frame_number in _extract_sales_return_frame_numbers(message):
        normalized = normalized.replace(frame_number, "")
    return bool(_extract_sales_return_frame_numbers(message)) or any(
        token in normalized
        for token in (
            "车",
            "车型",
            "金戈",
            "雅迪",
            "劲客",
            "银白",
            "红色",
            "黑色",
            "白色",
            "辆",
            "台",
            "售价",
            "价格",
            "单价",
            "卖价",
        )
    )


def _extract_sales_return_frame_numbers(message: str) -> list[str]:
    return [value for value in _extract_frame_numbers(message) if _extract_business_order_no(value) is None]


def _extract_business_order_numbers(message: str | None) -> list[str]:
    matches = re.findall(r"(?:CGXD|CGTH|CGHH|XSTH|XSHH|RK|CK|CG|CW)\d{6,}", message or "", flags=re.IGNORECASE)
    return list(dict.fromkeys(match.upper() for match in matches))


def _extract_sales_return_update_business_type(message: str) -> str | None:
    normalized = re.sub(r"\s+", "", message or "")
    if any(token in normalized for token in ("改成批发", "改为批发", "类型批发", "批发退货")):
        return "批发"
    if any(token in normalized for token in ("改成零售", "改为零售", "类型零售", "零售退货")):
        return "零售"
    return None


def _extract_sales_return_draft_update_item(
    message: str,
    *,
    customer_name: str | None,
    warehouse_name: str | None,
    target_order_no: str | None,
    source_order_no: str | None,
) -> dict[str, Any] | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None

    quantity = _extract_contextual_stock_out_quantity(message)
    color = _extract_common_color(message)
    unit_price = _extract_money_after_labels(normalized, labels=("售价", "价格", "单价", "卖价"))
    if unit_price is None:
        unit_price = _extract_contextual_unit_price(message)
    frame_numbers = _extract_sales_return_frame_numbers(message)

    product_query = normalized
    for value in (customer_name, warehouse_name, target_order_no, source_order_no, color):
        if value:
            product_query = product_query.replace(value, "")
    for frame_number in frame_numbers:
        product_query = product_query.replace(frame_number, "")
    product_query = re.sub(r"(?:CGXD|CGTH|CGHH|XSTH|XSHH|RK|CK|CG|CW)\d{6,}", "", product_query, flags=re.IGNORECASE)
    product_query = re.sub(r"\d{1,3}[辆台]", "", product_query)
    product_query = re.sub(r"[一二两三四五六七八九十][辆台]", "", product_query)
    product_query = re.sub(r"(?:售价|价格|单价|卖价)(?:设置为|改成|改为|设为|变成|是|为|按|到|成|:|：)?\d{1,7}(?:\.\d{1,2})?(?:元)?", "", product_query)
    product_query = re.sub(r"\d{1,7}(?:\.\d{1,2})?(?:元)?(?:售价|价格|单价|卖价)", "", product_query)
    for token in (
        "修改销售退货草稿",
        "销售退货草稿",
        "销售退货单草稿",
        "退货草稿",
        "销售退货单",
        "销售退货",
        "退货单",
        "退货",
        "草稿单",
        "草稿",
        "原出库单",
        "出库单",
        "改成",
        "改为",
        "设置为",
        "设为",
        "变成",
        "修改",
        "更新",
        "调整",
        "要改",
        "改",
        "客户",
        "顾客",
        "类型",
        "仓库",
        "车型",
        "商品",
        "车架号",
        "车架",
        "车辆",
        "车",
        "这张",
        "这单",
        "这个单",
        "当前单",
        "的",
    ):
        product_query = product_query.replace(token, "")
    product_query = _strip_repair_query_noise(product_query)

    if not any((product_query, color, quantity is not None, unit_price is not None, frame_numbers)):
        return None

    item: dict[str, Any] = {}
    if product_query:
        item["product_query"] = product_query
    if color:
        item["color"] = color
    if quantity is not None:
        item["quantity"] = quantity
    if unit_price is not None:
        item["unit_price"] = unit_price
    if frame_numbers:
        item["frame_numbers"] = frame_numbers
    return item


def _extract_sales_return_draft_update_query(message: str, *, item: dict[str, Any] | None) -> str | None:
    if item and _looks_like_business_order_reference_query_candidate(str(item.get("product_query") or "")):
        return str(item["product_query"])

    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    candidate = normalized
    for order_no in _extract_business_order_numbers(message):
        candidate = candidate.replace(order_no, "")
    for token in (
        "修改销售退货草稿",
        "销售退货草稿",
        "销售退货单草稿",
        "退货草稿",
        "销售退货单",
        "销售退货",
        "退货单",
        "退货",
        "草稿单",
        "草稿",
        "原出库单",
        "出库单",
        "修改",
        "更新",
        "调整",
        "要改",
        "改成",
        "改为",
        "设置为",
        "设为",
        "变成",
        "改",
    ):
        candidate = candidate.replace(token, "")
    candidate = re.sub(r"(?:售价|价格|单价|卖价)(?:设置为|改成|改为|设为|变成|是|为|按|到|成|:|：)?\d{1,7}(?:\.\d{1,2})?(?:元)?", "", candidate)
    candidate = re.sub(r"\d{1,7}(?:\.\d{1,2})?(?:元)?(?:售价|价格|单价|卖价)", "", candidate)
    candidate = re.sub(r"\d{1,3}[辆台]", "", candidate)
    candidate = re.sub(r"[一二两三四五六七八九十][辆台]", "", candidate)
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_business_order_reference_query_candidate(candidate):
        return candidate
    return None


def _extract_sales_exchange_update_business_type(message: str) -> str | None:
    normalized = re.sub(r"\s+", "", message or "")
    if any(token in normalized for token in ("改成批发", "改为批发", "类型批发", "批发换货")):
        return "批发"
    if any(token in normalized for token in ("改成零售", "改为零售", "类型零售", "零售换货")):
        return "零售"
    return None


def _extract_sales_exchange_draft_update_item(
    message: str,
    *,
    customer_name: str | None,
    warehouse_name: str | None,
    target_order_no: str | None,
    source_order_no: str | None,
) -> dict[str, Any] | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None

    quantity = _extract_contextual_stock_out_quantity(message)
    difference_amount = _extract_money_after_labels(normalized, labels=("补差额", "补差", "差额"))
    source_frames, target_frames = _split_sales_exchange_frame_numbers(message)
    item: dict[str, Any] = {}

    split_match = re.search(r"(?:换成|换入|换回)", normalized)
    if split_match:
        from_segment = normalized[: split_match.start()]
        to_segment = normalized[split_match.end() :]
        from_color = _extract_common_color(from_segment)
        to_color = _extract_common_color(to_segment)
        from_product = _extract_sales_exchange_side_query(
            from_segment,
            customer_name=customer_name,
            warehouse_name=warehouse_name,
            source_stock_out_order_no=source_order_no,
            color=from_color,
        )
        to_product = _extract_sales_exchange_side_query(
            to_segment,
            customer_name=None,
            warehouse_name=None,
            source_stock_out_order_no=None,
            color=to_color,
        )
        if from_product:
            item["from_product_query"] = from_product
        if from_color:
            item["from_color"] = from_color
        if to_product:
            item["to_product_query"] = to_product
        if to_color:
            item["to_color"] = to_color

    if quantity is not None:
        item["quantity"] = quantity
    if difference_amount is not None:
        item["difference_amount"] = difference_amount
    if source_frames:
        item["frame_numbers"] = source_frames
    if target_frames:
        item["to_frame_numbers"] = target_frames

    if not item:
        return None
    return item


def _extract_sales_exchange_draft_update_query(message: str, *, item: dict[str, Any] | None) -> str | None:
    for key in ("from_product_query", "to_product_query"):
        if item and _looks_like_business_order_reference_query_candidate(str(item.get(key) or "")):
            return str(item[key])

    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    candidate = normalized
    for order_no in _extract_business_order_numbers(message):
        candidate = candidate.replace(order_no, "")
    candidate = re.sub(r"(?:补差额|补差|差额)(?:设置为|改成|改为|设为|变成|是|为|按|到|成|:|：)?\d{1,7}(?:\.\d{1,2})?(?:元)?", "", candidate)
    candidate = re.sub(r"\d{1,7}(?:\.\d{1,2})?(?:元)?(?:补差额|补差|差额)", "", candidate)
    candidate = re.sub(r"\d{1,3}[辆台]", "", candidate)
    candidate = re.sub(r"[一二两三四五六七八九十][辆台]", "", candidate)
    for token in (
        "修改销售换货草稿",
        "销售换货草稿",
        "销售换货单草稿",
        "换货草稿",
        "销售换货单",
        "销售换货",
        "换货单",
        "换货",
        "草稿单",
        "草稿",
        "原出库单",
        "出库单",
        "修改",
        "更新",
        "调整",
        "要改",
        "改成",
        "改为",
        "设置为",
        "设为",
        "变成",
        "改",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_business_order_reference_query_candidate(candidate):
        return candidate
    return None


def _extract_sales_exchange_draft_item(
    message: str,
    *,
    customer_name: str | None,
    warehouse_name: str | None,
    source_stock_out_order_no: str | None,
) -> dict[str, Any] | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None

    split_match = re.search(r"(?:换成|换入|换回)", normalized)
    if not split_match:
        return None

    from_segment = normalized[: split_match.start()]
    to_segment = normalized[split_match.end() :]
    from_color = _extract_common_color(from_segment)
    to_color = _extract_common_color(to_segment)
    from_product = _extract_sales_exchange_side_query(
        from_segment,
        customer_name=customer_name,
        warehouse_name=warehouse_name,
        source_stock_out_order_no=source_stock_out_order_no,
        color=from_color,
    )
    to_product = _extract_sales_exchange_side_query(
        to_segment,
        customer_name=None,
        warehouse_name=None,
        source_stock_out_order_no=None,
        color=to_color,
    )
    if not from_product and not to_product:
        return None

    source_frames, target_frames = _split_sales_exchange_frame_numbers(message)
    item: dict[str, Any] = {
        "from_product_query": from_product,
        "from_color": from_color,
        "to_product_query": to_product,
        "to_color": to_color,
        "quantity": _extract_contextual_stock_out_quantity(message) or 1,
    }
    difference_amount = _extract_money_after_labels(normalized, labels=("补差额", "补差", "差额"))
    if difference_amount is not None:
        item["difference_amount"] = difference_amount
    if source_frames:
        item["frame_numbers"] = source_frames
    if target_frames:
        item["to_frame_numbers"] = target_frames
    return item


def _extract_sales_exchange_side_query(
    segment: str,
    *,
    customer_name: str | None,
    warehouse_name: str | None,
    source_stock_out_order_no: str | None,
    color: str | None,
) -> str | None:
    candidate = segment
    for value in (customer_name, warehouse_name, source_stock_out_order_no, color):
        if value:
            candidate = candidate.replace(value, "")
    for frame_number in _extract_sales_return_frame_numbers(segment):
        candidate = candidate.replace(frame_number, "")
    candidate = re.sub(r"(?:CGXD|CGTH|CGHH|XSTH|XSHH|RK|CK|CG|CW)\d{6,}", "", candidate, flags=re.IGNORECASE)
    candidate = re.sub(r"(?:补差额|补差|差额)(?:是|为|按|到|成|:|：)?\d{1,7}(?:\.\d{1,2})?(?:元)?", "", candidate)
    candidate = re.sub(r"\d{1,7}(?:\.\d{1,2})?(?:元)?(?:补差额|补差|差额)", "", candidate)
    candidate = re.sub(r"\d{1,3}[辆台]", "", candidate)
    candidate = re.sub(r"[一二两三四五六七八九十][辆台]", "", candidate)
    for token in (
        "帮我",
        "帮忙",
        "销售换货",
        "客户换货",
        "换货草稿",
        "换货单",
        "给客户换车",
        "客户要换车",
        "原出库单",
        "出库单",
        "客户补",
        "客户",
        "仓库",
        "车型",
        "商品",
        "车架号",
        "车架",
        "把",
        "退回",
        "退掉",
        "退",
        "换出",
        "换入",
        "换回",
        "车辆",
        "车",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if not candidate or len(candidate) > 100:
        return None
    return candidate


def _split_sales_exchange_frame_numbers(message: str) -> tuple[list[str], list[str]]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    source_frames: list[str] = []
    target_frames: list[str] = []
    for frame_number in _extract_sales_return_frame_numbers(message):
        index = normalized.find(frame_number)
        prefix = normalized[max(0, index - 12) : index] if index >= 0 else ""
        if any(token in prefix for token in ("换入车架号", "换入车架", "新车车架号", "新车车架", "换成车架号")):
            target_frames.append(frame_number)
        else:
            source_frames.append(frame_number)
    return source_frames, target_frames


def _extract_supplier_name_from_draft_message(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    match = re.search(
        r"(?:供应商|厂家)(?:是|为|叫|:|：)?(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-]{2,30}?)(?=仓库|车型|商品|金戈|雅迪|劲客|银白|红色|黑色|白色|蓝色|灰色|黄色|\d{1,3}[辆台]|[一二两三四五六七八九十][辆台]|进价|成本|车架号|$)",
        normalized,
    )
    if match:
        name = _strip_repair_query_noise(match.group("name"))
        if _looks_like_counterparty_repair_candidate(name):
            return name

    for segment in re.split(r"[，,。；;、]", message or ""):
        candidate = _strip_repair_query_noise(segment)
        if not candidate:
            continue
        candidate = re.sub(r"^(?:向|找|从|给|供应商|厂家)(?:是|为|叫|:|：)?", "", candidate)
        candidate = re.split(r"(?:订|采购|进货|入库|到货|收货|要|买|金戈|雅迪|劲客|\d{1,3}[辆台]|[一二两三四五六七八九十][辆台]|进价|成本)", candidate, maxsplit=1)[0]
        candidate = _strip_repair_query_noise(candidate)
        if _looks_like_counterparty_repair_candidate(candidate):
            return candidate

    leading_name = _extract_leading_counterparty_name(message)
    if leading_name:
        return leading_name
    return None


def _extract_warehouse_name_from_draft_message(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    match = re.search(
        r"(?:仓库|入库仓|入到|放到)(?:是|为|到|叫|:|：)?(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-]{2,30}?)(?=把|换出|换成|换入|换回|车型|商品|金戈|雅迪|劲客|银白|红色|黑色|白色|蓝色|灰色|黄色|\d{1,3}[辆台]|[一二两三四五六七八九十][辆台]|进价|成本|车架号|$)",
        normalized,
    )
    if not match:
        return None
    name = _strip_repair_query_noise(match.group("name"))
    if not name or name in {"仓库", "入库", "主仓", "默认"}:
        return name or None
    return name


def _extract_purchase_exchange_draft_item(
    message: str,
    *,
    supplier_name: str | None,
    warehouse_name: str | None,
) -> dict[str, Any] | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None

    split_match = re.search(r"(?:换成|换入|换回)", normalized)
    if not split_match:
        return None

    from_segment = normalized[: split_match.start()]
    to_segment = normalized[split_match.end() :]
    from_color = _extract_common_color(from_segment)
    to_color = _extract_common_color(to_segment)
    from_product = _extract_purchase_exchange_side_query(
        from_segment,
        supplier_name=supplier_name,
        warehouse_name=warehouse_name,
        color=from_color,
    )
    to_product = _extract_purchase_exchange_side_query(
        to_segment,
        supplier_name=None,
        warehouse_name=None,
        color=to_color,
    )
    if not from_product and not to_product:
        return None

    item: dict[str, Any] = {
        "from_product_query": from_product,
        "from_color": from_color,
        "to_product_query": to_product,
        "to_color": to_color,
        "quantity": _extract_contextual_stock_out_quantity(message) or 1,
    }
    difference_amount = _extract_money_after_labels(normalized, labels=("补差额", "补差", "差额"))
    if difference_amount is not None:
        item["difference_amount"] = difference_amount
    return item


def _extract_purchase_exchange_side_query(
    segment: str,
    *,
    supplier_name: str | None,
    warehouse_name: str | None,
    color: str | None,
) -> str | None:
    candidate = segment
    for value in (supplier_name, warehouse_name, color):
        if value:
            candidate = candidate.replace(value, "")
    candidate = re.sub(r"(?:补差额|补差|差额)(?:是|为|按|到|成|:|：)?\d{1,7}(?:\.\d{1,2})?(?:元)?", "", candidate)
    candidate = re.sub(r"\d{1,7}(?:\.\d{1,2})?(?:元)?(?:补差额|补差|差额)", "", candidate)
    candidate = re.sub(r"\d{1,3}[辆台]", "", candidate)
    candidate = re.sub(r"[一二两三四五六七八九十][辆台]", "", candidate)
    for token in (
        "帮我",
        "帮忙",
        "采购换货",
        "供应商换货",
        "换货草稿",
        "换货",
        "退给供应商",
        "退回供应商",
        "退给",
        "退回",
        "供应商",
        "厂家",
        "仓库",
        "把",
        "退",
        "换出",
        "换入",
        "换回",
        "车辆",
        "车",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if not candidate or len(candidate) > 100:
        return None
    return candidate


def _extract_purchase_or_stock_in_draft_item(
    message: str,
    *,
    supplier_name: str | None,
    include_frame_numbers: bool,
) -> dict[str, Any] | None:
    if not _looks_like_purchase_or_stock_in_item_supplement(message):
        return None

    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    quantity = _extract_contextual_stock_out_quantity(message) or 1
    color = _extract_common_color(message)
    unit_cost = _extract_money_after_labels(normalized, labels=("进价", "成本价", "成本", "单价"))
    frame_numbers = _extract_frame_numbers(message) if include_frame_numbers else []

    product_query = normalized
    for value in (supplier_name, _extract_warehouse_name_from_draft_message(message), color):
        if value:
            product_query = product_query.replace(value, "")
    for frame_number in frame_numbers:
        product_query = product_query.replace(frame_number, "")
    for token in (
        "帮我",
        "帮忙",
        "采购下单",
        "采购草稿",
        "采购单",
        "入库草稿",
        "入库单",
        "采购",
        "订货",
        "进货",
        "订",
        "到货",
        "收货",
        "入库",
        "供应商",
        "厂家",
        "仓库",
        "车型",
        "商品",
        "车架号",
        "车架",
        "车辆",
        "车",
    ):
        product_query = product_query.replace(token, "")
    product_query = re.sub(r"\d{1,3}[辆台]", "", product_query)
    product_query = re.sub(r"[一二两三四五六七八九十][辆台]", "", product_query)
    product_query = re.sub(r"(?:进价|成本价|成本|单价)(?:是|为|按|到|成|:|：)?\d{1,7}(?:\.\d{1,2})?(?:元)?", "", product_query)
    product_query = re.sub(r"\d{1,7}(?:\.\d{1,2})?(?:元)?(?:进价|成本价|成本|单价)", "", product_query)
    product_query = _strip_repair_query_noise(product_query)

    item: dict[str, Any] = {"product_query": product_query or None, "color": color, "quantity": quantity}
    if unit_cost is not None:
        item["unit_cost"] = unit_cost
    if frame_numbers:
        item["frame_numbers"] = frame_numbers
    return item


def _extract_purchase_update_supplier_name(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    match = re.search(
        r"(?:供应商|厂家)(?:改成|改为|换成|设置为|设为|是|为|叫|:|：)(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-]{2,30}?)(?=仓库|车型|商品|金戈|雅迪|劲客|银白|红色|黑色|白色|蓝色|灰色|黄色|\d{1,3}[辆台]|[一二两三四五六七八九十][辆台]|进价|成本|单价|车架号|$)",
        normalized,
    )
    if not match:
        return None
    name = _strip_repair_query_noise(match.group("name"))
    if _looks_like_counterparty_repair_candidate(name):
        return name
    return None


def _extract_purchase_order_draft_update_item(
    message: str,
    *,
    supplier_name: str | None,
    order_no: str | None,
) -> dict[str, Any] | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None

    quantity = _extract_contextual_stock_out_quantity(message)
    color = _extract_common_color(message)
    unit_cost = _extract_money_after_labels(normalized, labels=("进价", "成本价", "成本", "单价"))
    product_query = normalized
    for value in (supplier_name, order_no, color):
        if value:
            product_query = product_query.replace(value, "")
    product_query = re.sub(r"(?:CGXD|CGTH|CGHH|XSTH|XSHH|RK|CK|CG|CW)\d{6,}", "", product_query, flags=re.IGNORECASE)
    product_query = re.sub(r"\d{1,3}[辆台]", "", product_query)
    product_query = re.sub(r"[一二两三四五六七八九十][辆台]", "", product_query)
    product_query = re.sub(r"(?:进价|成本价|成本|单价)(?:设置为|改成|改为|设为|变成|是|为|按|到|成|:|：)?\d{1,7}(?:\.\d{1,2})?(?:元)?", "", product_query)
    product_query = re.sub(r"\d{1,7}(?:\.\d{1,2})?(?:元)?(?:进价|成本价|成本|单价)", "", product_query)
    for token in (
        "修改采购下单草稿",
        "修改采购草稿",
        "采购下单草稿",
        "采购单草稿",
        "采购草稿",
        "采购下单",
        "采购单",
        "采购",
        "草稿单",
        "草稿",
        "供应商",
        "厂家",
        "车型",
        "商品",
        "数量",
        "备注",
        "改成",
        "改为",
        "设置为",
        "设为",
        "变成",
        "修改",
        "更新",
        "调整",
        "要改",
        "改",
        "这张",
        "这单",
        "这个单",
        "当前单",
        "的",
        "车",
    ):
        product_query = product_query.replace(token, "")
    product_query = _strip_repair_query_noise(product_query)

    if not any((product_query, color, quantity is not None, unit_cost is not None)):
        return None

    item: dict[str, Any] = {}
    if product_query:
        item["product_query"] = product_query
    if color:
        item["color"] = color
    if quantity is not None:
        item["quantity"] = quantity
    if unit_cost is not None:
        item["unit_cost"] = unit_cost
    return item


def _extract_stock_in_draft_update_item(
    message: str,
    *,
    supplier_name: str | None,
    warehouse_name: str | None,
    order_no: str | None,
) -> dict[str, Any] | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None

    quantity = _extract_contextual_stock_out_quantity(message)
    color = _extract_common_color(message)
    unit_cost = _extract_money_after_labels(normalized, labels=("进价", "成本价", "成本", "单价"))
    frame_numbers = _extract_sales_return_frame_numbers(message)
    product_query = normalized
    for value in (supplier_name, warehouse_name, order_no, color):
        if value:
            product_query = product_query.replace(value, "")
    for frame_number in frame_numbers:
        product_query = product_query.replace(frame_number, "")
    product_query = re.sub(r"(?:CGXD|CGTH|CGHH|XSTH|XSHH|RK|CK|CG|CW)\d{6,}", "", product_query, flags=re.IGNORECASE)
    product_query = re.sub(r"\d{1,3}[辆台]", "", product_query)
    product_query = re.sub(r"[一二两三四五六七八九十][辆台]", "", product_query)
    product_query = re.sub(r"(?:进价|成本价|成本|单价)(?:设置为|改成|改为|设为|变成|是|为|按|到|成|:|：)?\d{1,7}(?:\.\d{1,2})?(?:元)?", "", product_query)
    product_query = re.sub(r"\d{1,7}(?:\.\d{1,2})?(?:元)?(?:进价|成本价|成本|单价)", "", product_query)
    for token in (
        "修改入库草稿",
        "入库单草稿",
        "入库草稿",
        "入库单",
        "入库",
        "草稿单",
        "草稿",
        "供应商",
        "厂家",
        "仓库",
        "车型",
        "商品",
        "数量",
        "补车架号",
        "补车架",
        "车架号",
        "车架",
        "改成",
        "改为",
        "设置为",
        "设为",
        "变成",
        "修改",
        "更新",
        "调整",
        "要改",
        "改",
        "补",
        "这张",
        "这单",
        "这个单",
        "当前单",
        "的",
        "车",
    ):
        product_query = product_query.replace(token, "")
    product_query = _strip_repair_query_noise(product_query)

    if not any((product_query, color, quantity is not None, unit_cost is not None, frame_numbers)):
        return None

    item: dict[str, Any] = {}
    if product_query:
        item["product_query"] = product_query
    if color:
        item["color"] = color
    if quantity is not None:
        item["quantity"] = quantity
    if unit_cost is not None:
        item["unit_cost"] = unit_cost
    if frame_numbers:
        item["frame_numbers"] = frame_numbers
    return item


def _extract_purchase_return_draft_update_item(
    message: str,
    *,
    supplier_name: str | None,
    warehouse_name: str | None,
    order_no: str | None,
) -> dict[str, Any] | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None

    quantity = _extract_contextual_stock_out_quantity(message)
    color = _extract_common_color(message)
    unit_cost = _extract_money_after_labels(normalized, labels=("进价", "成本价", "成本", "单价"))
    frame_numbers = _extract_sales_return_frame_numbers(message)
    product_query = normalized
    for value in (supplier_name, warehouse_name, order_no, color):
        if value:
            product_query = product_query.replace(value, "")
    for frame_number in frame_numbers:
        product_query = product_query.replace(frame_number, "")
    product_query = re.sub(r"(?:CGXD|CGTH|CGHH|XSTH|XSHH|RK|CK|CG|CW)\d{6,}", "", product_query, flags=re.IGNORECASE)
    product_query = re.sub(r"\d{1,3}[辆台]", "", product_query)
    product_query = re.sub(r"[一二两三四五六七八九十][辆台]", "", product_query)
    product_query = re.sub(r"(?:进价|成本价|成本|单价)(?:设置为|改成|改为|设为|变成|是|为|按|到|成|:|：)?\d{1,7}(?:\.\d{1,2})?(?:元)?", "", product_query)
    product_query = re.sub(r"\d{1,7}(?:\.\d{1,2})?(?:元)?(?:进价|成本价|成本|单价)", "", product_query)
    for token in (
        "修改采购退货草稿",
        "采购退货草稿",
        "采购退货单草稿",
        "退货草稿",
        "采购退货单",
        "采购退货",
        "退货单",
        "退货",
        "草稿单",
        "草稿",
        "供应商",
        "厂家",
        "仓库",
        "车型",
        "商品",
        "数量",
        "补车架号",
        "补车架",
        "车架号",
        "车架",
        "改成",
        "改为",
        "设置为",
        "设为",
        "变成",
        "修改",
        "更新",
        "调整",
        "要改",
        "改",
        "补",
        "这张",
        "这单",
        "这个单",
        "当前单",
        "的",
        "车",
    ):
        product_query = product_query.replace(token, "")
    product_query = _strip_repair_query_noise(product_query)

    if not any((product_query, color, quantity is not None, unit_cost is not None, frame_numbers)):
        return None

    item: dict[str, Any] = {}
    if product_query:
        item["product_query"] = product_query
    if color:
        item["color"] = color
    if quantity is not None:
        item["quantity"] = quantity
    if unit_cost is not None:
        item["unit_cost"] = unit_cost
    if frame_numbers:
        item["frame_numbers"] = frame_numbers
    return item


def _extract_purchase_exchange_draft_update_item(
    message: str,
    *,
    supplier_name: str | None,
    warehouse_name: str | None,
    order_no: str | None,
) -> dict[str, Any] | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None

    quantity = _extract_contextual_stock_out_quantity(message)
    difference_amount = _extract_money_after_labels(normalized, labels=("补差额", "补差", "差额"))
    item: dict[str, Any] = {}

    split_match = re.search(r"(?:换成|换入|换回)", normalized)
    if split_match:
        from_segment = normalized[: split_match.start()]
        to_segment = normalized[split_match.end() :]
        from_color = _extract_common_color(from_segment)
        to_color = _extract_common_color(to_segment)
        from_product = _extract_purchase_exchange_side_query(
            from_segment,
            supplier_name=supplier_name,
            warehouse_name=warehouse_name,
            color=from_color,
        )
        to_product = _extract_purchase_exchange_side_query(
            to_segment,
            supplier_name=None,
            warehouse_name=None,
            color=to_color,
        )
        if order_no and from_product:
            from_product = _strip_repair_query_noise(from_product.replace(order_no, ""))
        if from_product:
            item["from_product_query"] = from_product
        if from_color:
            item["from_color"] = from_color
        if to_product:
            item["to_product_query"] = to_product
        if to_color:
            item["to_color"] = to_color

    if quantity is not None:
        item["quantity"] = quantity
    if difference_amount is not None:
        item["difference_amount"] = difference_amount
    return item or None


def _extract_purchase_order_draft_update_query(message: str, *, item: dict[str, Any] | None) -> str | None:
    if item and _looks_like_business_order_reference_query_candidate(str(item.get("product_query") or "")):
        return str(item["product_query"])
    return _extract_purchase_update_query_from_message(
        message,
        remove_tokens=(
            "修改采购下单草稿",
            "修改采购草稿",
            "采购下单草稿",
            "采购单草稿",
            "采购草稿",
            "采购下单",
            "采购单",
            "采购",
            "草稿单",
            "草稿",
        ),
    )


def _extract_purchase_return_draft_update_query(message: str, *, item: dict[str, Any] | None) -> str | None:
    if item and _looks_like_business_order_reference_query_candidate(str(item.get("product_query") or "")):
        return str(item["product_query"])
    return _extract_purchase_update_query_from_message(
        message,
        remove_tokens=(
            "修改采购退货草稿",
            "采购退货草稿",
            "采购退货单草稿",
            "退货草稿",
            "采购退货单",
            "采购退货",
            "退货单",
            "退货",
            "草稿单",
            "草稿",
        ),
    )


def _extract_purchase_exchange_draft_update_query(message: str, *, item: dict[str, Any] | None) -> str | None:
    for key in ("from_product_query", "to_product_query"):
        if item and _looks_like_business_order_reference_query_candidate(str(item.get(key) or "")):
            return str(item[key])
    return _extract_purchase_update_query_from_message(
        message,
        remove_tokens=(
            "修改采购换货草稿",
            "采购换货草稿",
            "采购换货单草稿",
            "换货草稿",
            "采购换货单",
            "采购换货",
            "换货单",
            "换货",
            "草稿单",
            "草稿",
        ),
    )


def _extract_stock_in_draft_update_query(message: str, *, item: dict[str, Any] | None) -> str | None:
    if item and _looks_like_business_order_reference_query_candidate(str(item.get("product_query") or "")):
        return str(item["product_query"])
    return _extract_purchase_update_query_from_message(
        message,
        remove_tokens=(
            "修改入库草稿",
            "入库单草稿",
            "入库草稿",
            "入库单",
            "入库",
            "草稿单",
            "草稿",
        ),
    )


def _extract_purchase_update_query_from_message(message: str, *, remove_tokens: tuple[str, ...]) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    candidate = normalized
    for order_no in _extract_business_order_numbers(message):
        candidate = candidate.replace(order_no, "")
    candidate = re.sub(r"(?:进价|成本价|成本|单价)(?:设置为|改成|改为|设为|变成|是|为|按|到|成|:|：)?\d{1,7}(?:\.\d{1,2})?(?:元)?", "", candidate)
    candidate = re.sub(r"\d{1,7}(?:\.\d{1,2})?(?:元)?(?:进价|成本价|成本|单价)", "", candidate)
    candidate = re.sub(r"\d{1,3}[辆台]", "", candidate)
    candidate = re.sub(r"[一二两三四五六七八九十][辆台]", "", candidate)
    for frame_number in _extract_sales_return_frame_numbers(message):
        candidate = candidate.replace(frame_number, "")
    for token in remove_tokens:
        candidate = candidate.replace(token, "")
    for token in (
        "供应商",
        "厂家",
        "仓库",
        "车型",
        "商品",
        "数量",
        "补车架号",
        "补车架",
        "车架号",
        "车架",
        "修改",
        "更新",
        "调整",
        "要改",
        "改成",
        "改为",
        "设置为",
        "设为",
        "变成",
        "改",
        "补",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_business_order_reference_query_candidate(candidate):
        return candidate
    return None


def _looks_like_purchase_or_stock_in_item_supplement(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if _extract_frame_numbers(message):
        return True
    return any(
        token in normalized
        for token in (
            "车",
            "车型",
            "金戈",
            "雅迪",
            "劲客",
            "银白",
            "红色",
            "黑色",
            "白色",
            "辆",
            "台",
            "进价",
            "成本",
            "单价",
        )
    )


def _extract_stock_out_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？]", "", message or "")
    if not normalized:
        return {}

    customer_name = _extract_stock_out_customer_name(message) or _extract_leading_counterparty_name(message)
    item: dict[str, Any] | None = None
    if _looks_like_stock_out_item_supplement(message, customer_name=customer_name):
        item = _extract_stock_out_item(message, customer_name=customer_name)

    arguments: dict[str, Any] = {}
    if customer_name:
        arguments["customer_name"] = customer_name
    if item is not None:
        arguments["items"] = [item]
    return arguments


def _extract_stock_out_draft_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    order_no = _extract_business_order_no(message)
    if order_no and order_no.startswith("CK"):
        arguments["order_no"] = order_no

    customer_name = _extract_stock_out_update_customer_name(message)
    if customer_name:
        arguments["customer_name"] = customer_name

    warehouse_name = _extract_warehouse_name_from_draft_message(message)
    if warehouse_name:
        arguments["warehouse_name"] = warehouse_name

    outbound_type = _extract_stock_out_update_outbound_type(message)
    if outbound_type:
        arguments["outbound_type"] = outbound_type

    item = _extract_stock_out_draft_update_item(
        message,
        customer_name=customer_name,
        warehouse_name=warehouse_name,
        order_no=order_no if order_no and order_no.startswith("CK") else None,
    )
    if item is not None:
        arguments["items"] = [item]

    if "order_no" not in arguments:
        query = _extract_stock_out_draft_update_query(message, item=item)
        if query:
            arguments["query"] = query

    return arguments


def _extract_stock_out_update_customer_name(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    match = re.search(
        r"(?:客户|顾客)(?:改成|改为|换成|设为|设置为|是|为|叫|:|：)(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-]{2,30}?)(?=类型|仓库|车型|商品|金戈|雅迪|劲客|银白|红色|黑色|白色|蓝色|灰色|黄色|\d{1,3}[辆台]|[一二两三四五六七八九十][辆台]|售价|价格|单价|卖价|车架号|$)",
        normalized,
    )
    if not match:
        return None
    name = _strip_repair_query_noise(match.group("name"))
    if _looks_like_counterparty_repair_candidate(name):
        return name
    return None


def _extract_stock_out_update_outbound_type(message: str) -> str | None:
    normalized = re.sub(r"\s+", "", message or "")
    if any(token in normalized for token in ("改成批发", "改为批发", "类型批发", "批发出库")):
        return "批发"
    if any(token in normalized for token in ("改成零售", "改为零售", "类型零售", "零售出库")):
        return "零售"
    if any(token in normalized for token in ("改成其他", "改为其他", "类型其他", "其他出库")):
        return "其他"
    return None


def _extract_stock_out_draft_update_item(
    message: str,
    *,
    customer_name: str | None,
    warehouse_name: str | None,
    order_no: str | None,
) -> dict[str, Any] | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None

    quantity = _extract_contextual_stock_out_quantity(message)
    color = _extract_common_color(message)
    unit_price = _extract_money_after_labels(normalized, labels=("售价", "价格", "单价", "卖价"))
    if unit_price is None:
        unit_price = _extract_contextual_unit_price(message)
    frame_numbers = _extract_sales_return_frame_numbers(message)

    product_query = normalized
    for value in (customer_name, warehouse_name, order_no, color):
        if value:
            product_query = product_query.replace(value, "")
    for frame_number in frame_numbers:
        product_query = product_query.replace(frame_number, "")
    product_query = re.sub(r"(?:CGXD|CGTH|CGHH|XSTH|XSHH|RK|CK|CG|CW)\d{6,}", "", product_query, flags=re.IGNORECASE)
    product_query = re.sub(r"\d{1,3}[辆台]", "", product_query)
    product_query = re.sub(r"[一二两三四五六七八九十][辆台]", "", product_query)
    product_query = re.sub(r"(?:售价|价格|单价|卖价)(?:设置为|改成|改为|设为|变成|是|为|按|到|成|:|：)?\d{1,7}(?:\.\d{1,2})?(?:元)?", "", product_query)
    product_query = re.sub(r"\d{1,7}(?:\.\d{1,2})?(?:元)?(?:售价|价格|单价|卖价)", "", product_query)
    for token in (
        "修改销售出库草稿",
        "修改销售草稿",
        "销售出库草稿",
        "销售单草稿",
        "出库草稿",
        "销售草稿",
        "草稿单",
        "草稿",
        "出库单",
        "销售单",
        "销售出库",
        "改成",
        "改为",
        "设置为",
        "设为",
        "变成",
        "修改",
        "更新",
        "调整",
        "要改",
        "改",
        "客户",
        "顾客",
        "类型",
        "仓库",
        "车型",
        "商品",
        "车架号",
        "车架",
        "车辆",
        "车",
        "这张",
        "这单",
        "这个单",
        "当前单",
        "的",
    ):
        product_query = product_query.replace(token, "")
    product_query = _strip_repair_query_noise(product_query)

    if not any((product_query, color, quantity is not None, unit_price is not None, frame_numbers)):
        return None

    item: dict[str, Any] = {}
    if product_query:
        item["product_query"] = product_query
    if color:
        item["color"] = color
    if quantity is not None:
        item["quantity"] = quantity
    if unit_price is not None:
        item["unit_price"] = unit_price
    if frame_numbers:
        item["frame_numbers"] = frame_numbers
    return item


def _extract_stock_out_draft_update_query(message: str, *, item: dict[str, Any] | None) -> str | None:
    if item and _looks_like_business_order_reference_query_candidate(str(item.get("product_query") or "")):
        return str(item["product_query"])

    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    candidate = normalized
    for token in (
        "修改销售出库草稿",
        "修改销售草稿",
        "销售出库草稿",
        "销售单草稿",
        "出库草稿",
        "销售草稿",
        "草稿单",
        "草稿",
        "出库单",
        "销售单",
        "销售出库",
        "修改",
        "更新",
        "调整",
        "要改",
        "改成",
        "改为",
        "设置为",
        "设为",
        "变成",
        "改",
    ):
        candidate = candidate.replace(token, "")
    candidate = re.sub(r"(?:售价|价格|单价|卖价)(?:设置为|改成|改为|设为|变成|是|为|按|到|成|:|：)?\d{1,7}(?:\.\d{1,2})?(?:元)?", "", candidate)
    candidate = re.sub(r"\d{1,7}(?:\.\d{1,2})?(?:元)?(?:售价|价格|单价|卖价)", "", candidate)
    candidate = re.sub(r"\d{1,3}[辆台]", "", candidate)
    candidate = re.sub(r"[一二两三四五六七八九十][辆台]", "", candidate)
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_business_order_reference_query_candidate(candidate):
        return candidate
    return None


def _extract_product_create_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    product_type = _extract_product_type_from_text(normalized)
    if product_type:
        arguments["product_type"] = product_type
    brand = _extract_labeled_compact_value(normalized, labels=("品牌", "牌子"))
    if brand:
        arguments["brand"] = brand
    model_name = _extract_labeled_compact_value(normalized, labels=("车型", "型号", "名称", "商品名"))
    if model_name:
        arguments["model_name"] = model_name
    vehicle_category = _extract_vehicle_category_from_text(normalized)
    if vehicle_category:
        arguments["vehicle_category"] = vehicle_category
    vehicle_type = _extract_vehicle_type_from_text(normalized)
    if vehicle_type:
        arguments["vehicle_type"] = vehicle_type
    colors = _extract_common_colors(message)
    if colors:
        arguments["colors"] = colors
    sale_price = _extract_money_after_labels(normalized, labels=("售价", "零售价", "卖价"))
    if sale_price is not None:
        arguments["sale_price"] = sale_price
    cost_price = _extract_money_after_labels(normalized, labels=("进价", "成本价", "成本"))
    if cost_price is not None:
        arguments["cost_price"] = cost_price
    wholesale_price = _extract_money_after_labels(normalized, labels=("批发价", "批发"))
    if wholesale_price is not None:
        arguments["wholesale_price"] = wholesale_price
    return arguments


def _extract_product_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    query = _extract_product_update_query(message)
    if query:
        arguments["query"] = query

    product_type = _extract_product_update_type_from_text(normalized)
    if product_type:
        arguments["product_type"] = product_type

    brand = _extract_product_update_labeled_value(normalized, labels=("品牌", "牌子"))
    if brand:
        arguments["brand"] = brand

    model_name = _extract_product_update_labeled_value(
        normalized,
        labels=("车型名称", "车型名", "商品名称", "商品名", "名称", "名字", "型号"),
    )
    if model_name:
        arguments["model_name"] = model_name

    compatible_model = _extract_product_update_labeled_value(
        normalized,
        labels=("所属车型", "适配车型", "适用车型"),
    )
    if compatible_model:
        arguments["compatible_model"] = compatible_model

    vehicle_category = _extract_vehicle_category_from_text(normalized)
    if vehicle_category:
        arguments["vehicle_category"] = vehicle_category

    vehicle_type = _extract_vehicle_type_from_text(normalized)
    if vehicle_type:
        arguments["vehicle_type"] = vehicle_type

    motor_power = _extract_int_after_labels(normalized, labels=("电机功率", "功率"))
    if motor_power is not None:
        arguments["motor_power"] = motor_power

    battery_spec = _extract_product_update_labeled_value(normalized, labels=("电池规格", "规格"))
    if battery_spec:
        arguments["battery_spec"] = battery_spec

    stock_warning = _extract_int_after_labels(normalized, labels=("库存预警值", "库存预警", "预警值", "预警"))
    if stock_warning is not None:
        arguments["stock_warning"] = stock_warning

    sale_price = _extract_money_after_labels(normalized, labels=("零售价", "售价", "卖价"))
    if sale_price is not None:
        arguments["sale_price"] = sale_price

    cost_price = _extract_money_after_labels(normalized, labels=("成本价", "成本", "进价"))
    if cost_price is not None:
        arguments["cost_price"] = cost_price

    wholesale_price = _extract_money_after_labels(normalized, labels=("批发价", "批发"))
    if wholesale_price is not None:
        arguments["wholesale_price"] = wholesale_price

    image_url = _extract_product_image_url(message)
    if image_url:
        arguments["image_url"] = image_url

    status = _extract_product_status_from_text(normalized)
    if status:
        arguments["status"] = status

    return arguments


def _extract_product_delete_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    product_type = _extract_product_update_type_from_text(normalized)
    if product_type:
        arguments["product_type"] = product_type

    query = _extract_product_delete_query(message, normalized=normalized)
    if query:
        arguments["query"] = query

    return arguments


def _extract_counterparty_create_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    role = _infer_counterparty_role_from_message(message)
    if role:
        arguments["role"] = role

    name = _extract_counterparty_create_name(message, role=role)
    if name:
        arguments["name"] = name

    subject_type = _extract_counterparty_subject_type_from_text(normalized)
    if subject_type:
        arguments["subject_type"] = subject_type

    contact_name = _extract_counterparty_labeled_value(normalized, labels=("联系人",))
    if contact_name:
        arguments["contact_name"] = contact_name

    phone_match = re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", message or "")
    if phone_match:
        arguments["phone"] = phone_match.group(0)

    address = _extract_counterparty_labeled_value(normalized, labels=("地址", "住址"))
    if address:
        arguments["address"] = address

    id_card_match = re.search(r"(?<![\dXx])\d{17}[\dXx](?![\dXx])", normalized)
    if id_card_match:
        arguments["id_card_number"] = id_card_match.group(0).upper()

    remark = _extract_counterparty_labeled_value(normalized, labels=("备注", "说明"))
    if remark:
        arguments["remark"] = remark

    return arguments


def _extract_counterparty_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    query = _extract_counterparty_update_query(message)
    if query:
        arguments["query"] = query
        lookup_role = _infer_counterparty_role_from_message(message)
        if lookup_role:
            arguments["lookup_role"] = lookup_role

    name = _extract_counterparty_labeled_value(normalized, labels=("名称", "姓名", "名字"))
    if name:
        arguments["name"] = _strip_counterparty_role_suffix(name, role=None)

    subject_type = _extract_counterparty_subject_type_from_text(normalized)
    if subject_type:
        arguments["subject_type"] = subject_type

    role = _extract_counterparty_update_role(normalized)
    if role:
        arguments["roles"] = [role]

    contact_name = _extract_counterparty_labeled_value(normalized, labels=("联系人",))
    if contact_name:
        arguments["contact_name"] = contact_name

    phone_match = re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", message or "")
    if phone_match:
        arguments["phone"] = phone_match.group(0)

    address = _extract_counterparty_labeled_value(normalized, labels=("地址", "住址"))
    if address:
        arguments["address"] = address

    id_card_match = re.search(r"(?<![\dXx])\d{17}[\dXx](?![\dXx])", normalized)
    if id_card_match:
        arguments["id_card_number"] = id_card_match.group(0).upper()

    remark = _extract_counterparty_labeled_value(normalized, labels=("备注", "说明"))
    if remark:
        arguments["remark"] = remark

    status = _extract_counterparty_status_from_text(normalized)
    if status:
        arguments["status"] = status

    return arguments


def _extract_counterparty_delete_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    lookup_role = _infer_counterparty_role_from_message(message)
    if lookup_role:
        arguments["lookup_role"] = lookup_role

    query = _extract_counterparty_delete_query(message, role=lookup_role)
    if query:
        arguments["query"] = query

    return arguments


def _extract_financial_record_pay_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    entry_type = _infer_financial_payment_entry_type(normalized)
    if entry_type:
        arguments["entry_type"] = entry_type

    counterparty_name = _extract_financial_payment_counterparty_name(message)
    if counterparty_name:
        arguments["query"] = counterparty_name
        arguments["counterparty_name"] = counterparty_name

    payment_method = _extract_payment_method(message)
    if payment_method:
        arguments["payment_method"] = payment_method

    amount = _extract_financial_payment_amount(message)
    if amount is not None:
        arguments["amount"] = amount
        if not _looks_like_financial_pay_full(normalized):
            arguments["pay_full"] = False

    if _looks_like_financial_pay_full(normalized):
        arguments["pay_full"] = True

    account_name = _extract_financial_account_name(normalized)
    if account_name:
        arguments["account_name"] = account_name

    return arguments


def _extract_financial_record_create_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    category = _extract_financial_record_category(normalized)
    if category:
        arguments["category"] = category

    entry_type = _infer_financial_record_create_entry_type(normalized, category=category)
    if entry_type:
        arguments["entry_type"] = entry_type

    amount = _extract_financial_record_create_amount(message)
    if amount is not None:
        arguments["amount"] = amount

    counterparty_name = _extract_financial_record_counterparty_name(message)
    if counterparty_name:
        arguments["counterparty_name"] = counterparty_name

    account_name = _extract_financial_account_name(normalized)
    if account_name:
        arguments["account_name"] = account_name

    payment_method = _extract_payment_method(message)
    if payment_method:
        arguments["payment_method"] = payment_method

    status = _extract_financial_record_status(normalized)
    if status:
        arguments["status"] = status

    remark = _extract_account_labeled_value(normalized, labels=("备注", "说明"))
    if remark:
        arguments["remark"] = remark

    return arguments


def _extract_financial_record_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    record_no = _extract_financial_record_no(normalized)
    if record_no:
        arguments["record_no"] = record_no

    query = _extract_financial_record_update_query(message)
    if query:
        arguments["query"] = query

    category = _extract_financial_record_category(normalized)
    if category:
        arguments["category"] = category

    entry_type = _infer_financial_record_create_entry_type(normalized, category=category)
    if entry_type and any(token in normalized for token in ("类型", "收入", "支出")):
        arguments["entry_type"] = entry_type

    amount = _extract_financial_record_update_amount(message)
    if amount is not None:
        arguments["amount"] = amount

    account_name = _extract_financial_account_name(normalized)
    if account_name:
        arguments["account_name"] = account_name

    counterparty_name = _extract_financial_record_counterparty_name(message)
    if counterparty_name:
        arguments["counterparty_name"] = counterparty_name

    handler_name = _extract_account_labeled_value(normalized, labels=("经办人", "经手人"))
    if handler_name:
        arguments["handler_name"] = handler_name

    payment_method = _extract_payment_method(message)
    if payment_method:
        arguments["payment_method"] = payment_method

    status = _extract_financial_record_status(normalized)
    if status:
        arguments["status"] = status

    remark = _extract_account_labeled_value(normalized, labels=("备注", "说明"))
    if remark:
        arguments["remark"] = remark

    return arguments


def _extract_financial_record_delete_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    record_no = _extract_financial_record_no(normalized)
    if record_no:
        arguments["record_no"] = record_no

    related_order_no = _extract_business_order_no(normalized)
    if related_order_no:
        arguments["related_order_no"] = related_order_no

    if not arguments:
        query = _extract_financial_record_delete_query(message)
        if query:
            arguments["query"] = query

    return arguments


def _extract_financial_record_no(normalized: str) -> str | None:
    match = re.search(r"(JY[0-9A-Za-z]+)", normalized)
    return match.group(1) if match else None


def _extract_financial_record_update_query(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None
    record_no = _extract_financial_record_no(normalized)
    if record_no:
        return None
    for marker in (
        "金额",
        "分类",
        "类别",
        "账户",
        "往来对象",
        "客户",
        "供应商",
        "支付方式",
        "经办人",
        "经手人",
        "状态",
        "备注",
        "说明",
    ):
        if marker not in normalized:
            continue
        candidate = normalized.split(marker, 1)[0]
        for token in ("把", "帮我", "帮忙", "请", "将", "那笔", "这笔", "财务记录", "财务流水", "收支记录", "收支"):
            candidate = candidate.replace(token, "")
        candidate = _strip_repair_query_noise(candidate)
        if _looks_like_financial_record_query_candidate(candidate):
            return candidate
    return None


def _extract_financial_record_update_amount(message: str) -> float | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    match = re.search(
        r"(?:金额|收款|付款)(?:设置为|改成|改为|换成|补成|补为|设为|变成|是|为|到|成|:|：)?(?P<amount>\d{1,8}(?:\.\d{1,2})?)",
        normalized,
    )
    if match:
        return float(match.group("amount"))
    return _extract_financial_record_create_amount(message)


def _looks_like_financial_record_query_candidate(query: str | None) -> bool:
    if not query:
        return False
    if query in {"这个", "当前", "这条", "这笔", "那笔"}:
        return False
    if any(token in query for token in ("客户", "供应商", "收款", "付款", "运费", "收入", "支出")):
        return True
    return bool(re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9_\-]{2,30}", query))


def _extract_financial_record_delete_query(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None
    if _extract_financial_record_no(normalized) or _extract_business_order_no(normalized):
        return None

    labeled_query = _extract_account_labeled_value(
        normalized,
        labels=("往来对象", "客户", "供应商", "分类", "类别", "关键词"),
    )
    if _looks_like_financial_record_query_candidate(labeled_query):
        return labeled_query

    candidate = normalized
    for token in (
        "删除财务收支记录",
        "删除财务记录",
        "删除财务流水",
        "删除经营收支",
        "删除收支记录",
        "删掉财务收支记录",
        "删掉财务记录",
        "删掉财务流水",
        "删掉经营收支",
        "删掉收支记录",
        "删了财务记录",
        "删了财务流水",
        "移除财务记录",
        "移除财务流水",
        "财务收支记录",
        "财务记录",
        "财务流水",
        "经营收支",
        "收支记录",
        "流水",
        "记录",
        "那笔",
        "这笔",
        "这条",
        "那条",
        "当前",
        "删除",
        "删掉",
        "删了",
        "移除",
        "往来对象",
        "关键词",
        "关联单号",
        "流水号",
        "单号",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_financial_record_query_candidate(candidate):
        return candidate
    return None


def _extract_financial_record_category(normalized: str) -> str | None:
    labeled = _extract_account_labeled_value(normalized, labels=("分类", "类别"))
    if labeled:
        return labeled
    categories = (
        "零售收款",
        "批发收款",
        "其他收入",
        "进货付款",
        "门店开销",
        "售后费用",
        "其他支出",
        "运费",
        "人工",
    )
    for category in categories:
        if category in normalized:
            return category
    if "收款" in normalized or "应收" in normalized:
        return "零售收款"
    if "运费" in normalized:
        return "运费"
    return None


def _infer_financial_record_create_entry_type(normalized: str, *, category: str | None) -> str | None:
    if category in {"零售收款", "批发收款", "其他收入"}:
        return "收入"
    if category in {"进货付款", "运费", "人工", "门店开销", "售后费用", "其他支出"}:
        return "支出"
    if any(token in normalized for token in ("收入", "收款", "收到", "应收", "进账")):
        return "收入"
    if any(token in normalized for token in ("支出", "付款", "支付", "费用", "开销", "付了", "扣款")):
        return "支出"
    return None


def _extract_financial_record_create_amount(message: str) -> float | None:
    amount = _extract_financial_payment_amount(message)
    if amount is not None:
        return amount
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    for token in (
        "零售收款",
        "批发收款",
        "其他收入",
        "进货付款",
        "门店开销",
        "售后费用",
        "其他支出",
        "运费",
        "人工",
        "收入",
        "支出",
        "收款",
        "付款",
        "支付",
        "费用",
        "开销",
    ):
        match = re.search(rf"{re.escape(token)}(?P<amount>\d{{1,8}}(?:\.\d{{1,2}})?)", normalized)
        if match:
            return float(match.group("amount"))
    return None


def _extract_financial_record_counterparty_name(message: str) -> str | None:
    for pattern in (
        r"(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-]{2,30}(?:客户|供应商|经销商))",
        r"(?:往来对象|客户|供应商)(?:是|为|叫|:|：)?(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-]{2,30})",
    ):
        match = re.search(pattern, message or "")
        if not match:
            continue
        name = _strip_repair_query_noise(match.group("name"))
        if name:
            return name
    return None


def _extract_financial_record_status(normalized: str) -> str | None:
    if "未结清" in normalized or "应收" in normalized or "应付" in normalized:
        return "未结清"
    if "已结清" in normalized or "结清" in normalized or "现结" in normalized:
        return "已结清"
    return None


def _extract_warehouse_create_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    name = _extract_warehouse_create_name(message, normalized=normalized)
    if name:
        arguments["name"] = name

    contact_name = _extract_counterparty_labeled_value(normalized, labels=("联系人",))
    if contact_name:
        arguments["contact_name"] = contact_name

    phone_match = re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", message or "")
    if phone_match:
        arguments["contact_phone"] = phone_match.group(0)

    address = _extract_counterparty_labeled_value(normalized, labels=("地址", "位置"))
    if address:
        arguments["address"] = address

    status = _extract_counterparty_status_from_text(normalized)
    if status:
        arguments["status"] = status

    is_default = _extract_warehouse_default_flag(normalized)
    if is_default is not None:
        arguments["is_default"] = is_default

    remark = _extract_counterparty_labeled_value(normalized, labels=("备注", "说明"))
    if remark:
        arguments["remark"] = remark

    return arguments


def _extract_warehouse_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    query = _extract_warehouse_update_query(message)
    if query:
        arguments["query"] = query

    name = _extract_counterparty_labeled_value(normalized, labels=("仓库名", "名称", "名字"))
    if name:
        arguments["name"] = name

    contact_name = _extract_counterparty_labeled_value(normalized, labels=("联系人",))
    if contact_name:
        arguments["contact_name"] = contact_name

    phone_match = re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", message or "")
    if phone_match:
        arguments["contact_phone"] = phone_match.group(0)

    address = _extract_counterparty_labeled_value(normalized, labels=("地址", "位置"))
    if address:
        arguments["address"] = address

    status = _extract_counterparty_status_from_text(normalized)
    if status:
        arguments["status"] = status

    is_default = _extract_warehouse_default_flag(normalized)
    if is_default is not None:
        arguments["is_default"] = is_default

    remark = _extract_counterparty_labeled_value(normalized, labels=("备注", "说明"))
    if remark:
        arguments["remark"] = remark

    return arguments


def _extract_warehouse_delete_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    query = _extract_warehouse_delete_query(message, normalized=normalized)
    if not query:
        return {}
    return {"query": query}


def _extract_warehouse_create_name(message: str, *, normalized: str) -> str | None:
    name = _extract_counterparty_labeled_value(normalized, labels=("仓库名称", "仓库名", "名称", "名字"))
    if name:
        return name

    for segment in re.split(r"[，,。.!！?？；;、]", message or ""):
        candidate = re.sub(r"\s+", "", segment or "")
        if not candidate:
            continue
        candidate = re.sub(r"(?<!\d)1[3-9]\d{9}(?!\d)", "", candidate)
        candidate = re.sub(r"(?:联系人|电话|手机号|手机|联系方式|地址|位置|备注|说明).*$", "", candidate)
        for token in (
            "新增",
            "创建",
            "添加",
            "加个",
            "加一个",
            "建个",
            "建一个",
            "仓库名称",
            "仓库名",
            "名称",
            "名字",
            "仓库",
            "叫",
            "是",
            "为",
        ):
            candidate = candidate.replace(token, "")
        candidate = _strip_repair_query_noise(candidate)
        if _looks_like_warehouse_create_name_candidate(candidate):
            return candidate
    return None


def _looks_like_warehouse_create_name_candidate(candidate: str | None) -> bool:
    if not candidate:
        return False
    if len(candidate) > 50:
        return False
    if candidate in {"启用", "停用", "默认", "默认仓", "默认库", "联系人", "地址", "位置", "备注", "说明"}:
        return False
    return any(token in candidate for token in ("仓", "库", "门店", "总店", "分店"))


def _extract_warehouse_delete_query(message: str, *, normalized: str) -> str | None:
    labeled_query = _extract_counterparty_labeled_value(normalized, labels=("仓库名称", "仓库名", "名称", "名字"))
    if _looks_like_warehouse_delete_query_candidate(labeled_query):
        return labeled_query

    candidate = normalized
    for token in (
        "删除仓库",
        "删掉仓库",
        "移除仓库",
        "删除",
        "删掉",
        "移除",
        "这个仓库",
        "当前仓库",
        "这个",
        "当前",
        "帮我",
        "帮忙",
        "请",
        "把",
        "将",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_warehouse_delete_query_candidate(candidate):
        return candidate
    return None


def _looks_like_warehouse_delete_query_candidate(query: str | None) -> bool:
    if not query:
        return False
    if len(query) < 2 or len(query) > 100:
        return False
    if query in {"仓库", "仓", "库", "这个仓库", "当前仓库", "这个", "当前"}:
        return False
    if any(token in query for token in ("删除", "删掉", "移除", "改成", "改为", "停用", "启用")):
        return False
    return any(token in query for token in ("仓库", "仓", "库", "门店", "总店", "分店")) or bool(
        re.search(r"[\u4e00-\u9fffA-Za-z0-9]", query)
    )


def _extract_warehouse_update_query(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None
    for marker in (
        "电话",
        "手机号",
        "手机",
        "联系方式",
        "联系人",
        "地址",
        "位置",
        "名称",
        "仓库名",
        "备注",
        "说明",
        "停用",
        "启用",
        "默认",
    ):
        if marker not in normalized:
            continue
        candidate = normalized.split(marker, 1)[0]
        for token in ("把", "帮我", "帮忙", "请", "将", "这个仓库", "当前仓库", "仓库"):
            candidate = candidate.replace(token, "")
        candidate = _strip_repair_query_noise(candidate)
        if _looks_like_warehouse_repair_candidate(candidate):
            return candidate
    return None


def _extract_warehouse_default_flag(normalized: str) -> bool | None:
    if "默认" not in normalized:
        return None
    if any(token in normalized for token in ("取消默认", "不要默认", "不设默认", "不是默认")):
        return False
    if any(token in normalized for token in ("设为默认", "设置默认", "默认仓库", "改成默认", "改为默认")):
        return True
    return None


def _looks_like_warehouse_repair_candidate(query: str | None) -> bool:
    if not query:
        return False
    if query in {"这个", "当前", "这一个", "那一个"}:
        return False
    return any(token in query for token in ("仓库", "仓", "库"))


def _extract_account_create_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    account_type = _extract_account_create_type_from_text(normalized)
    name = _extract_account_create_name(message, normalized=normalized, account_type=account_type)
    if name:
        arguments["name"] = name
    if account_type:
        arguments["account_type"] = account_type

    institution_name = _extract_account_labeled_value(normalized, labels=("开户机构", "开户行", "机构"))
    if institution_name:
        arguments["institution_name"] = institution_name

    account_holder = _extract_account_labeled_value(normalized, labels=("户名",))
    if account_holder:
        arguments["account_holder"] = account_holder

    initial_balance = _extract_account_initial_balance(message)
    if initial_balance is not None:
        arguments["initial_balance"] = initial_balance

    status = _extract_counterparty_status_from_text(normalized)
    if status:
        arguments["status"] = status

    remark = _extract_account_labeled_value(normalized, labels=("备注", "说明"))
    if remark:
        arguments["remark"] = remark

    return arguments


def _extract_account_update_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    query = _extract_account_update_query(message)
    if query:
        arguments["query"] = query

    name = _extract_account_labeled_value(normalized, labels=("账户名", "名称", "名字"))
    if name:
        arguments["name"] = name

    account_type = _extract_account_type_from_text(normalized)
    if account_type:
        arguments["account_type"] = account_type

    institution_name = _extract_account_labeled_value(normalized, labels=("开户机构", "机构"))
    if institution_name:
        arguments["institution_name"] = institution_name

    account_holder = _extract_account_labeled_value(normalized, labels=("户名",))
    if account_holder:
        arguments["account_holder"] = account_holder

    status = _extract_counterparty_status_from_text(normalized)
    if status:
        arguments["status"] = status

    remark = _extract_account_labeled_value(normalized, labels=("备注", "说明"))
    if remark:
        arguments["remark"] = remark

    return arguments


def _extract_account_adjust_pending_field_arguments(message: str) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, Any] = {}
    query = _extract_account_update_query(message)
    if query:
        arguments["query"] = query

    entry_type = _extract_account_adjust_entry_type(normalized)
    if entry_type:
        arguments["entry_type"] = entry_type

    amount = _extract_account_adjust_amount(message)
    if amount is not None:
        arguments["amount"] = amount

    remark = _extract_account_labeled_value(normalized, labels=("备注", "说明"))
    if remark:
        arguments["remark"] = remark

    return arguments


def _extract_account_adjust_entry_type(normalized: str) -> str | None:
    if any(token in normalized for token in ("补录收入", "加钱", "调增", "增加", "收入", "加", "存入", "进账")):
        return "收入"
    if any(token in normalized for token in ("扣钱", "调减", "减少", "支出", "扣", "扣掉", "转出")):
        return "支出"
    return None


def _extract_account_adjust_amount(message: str) -> float | None:
    amount = _extract_financial_payment_amount(message)
    if amount is not None:
        return amount
    normalized = re.sub(r"\s+", "", message or "")
    match = re.search(
        r"(?:补录收入|调增|调减|加钱|扣钱|增加|减少|加|扣|支出|收入)(?P<amount>\d{1,8}(?:\.\d{1,2})?)",
        normalized,
    )
    if match:
        return float(match.group("amount"))
    return None


def _extract_account_create_name(
    message: str,
    *,
    normalized: str,
    account_type: str | None,
) -> str | None:
    name = _extract_account_labeled_value(normalized, labels=("账户名", "账户名称", "名称", "名字"))
    if name:
        return name

    for segment in re.split(r"[，,。.!！?？；;、]", message or ""):
        candidate = re.sub(r"\s+", "", segment or "")
        if not candidate:
            continue
        candidate = re.sub(
            r"(?:初始余额|余额|初始金额|金额)(?:是|为|:|：)?\d{1,8}(?:\.\d{1,2})?(?:元|块钱|块)?",
            "",
            candidate,
        )
        candidate = re.sub(
            r"(?:账户类型|类型)(?:是|为|:|：)?(?:银行卡|银行|对公账户|微信|支付宝|现金|其他)",
            "",
            candidate,
        )
        candidate = re.sub(r"(?:开户机构|开户行|机构|户名|备注|说明).*$", "", candidate)
        for token in (
            "账户名称",
            "账户名",
            "名称",
            "名字",
            "新增",
            "创建",
            "添加",
            "建个",
            "建一个",
            "加一个",
            "资金账户",
            "收款账户",
            "账户",
            "叫",
            "是",
            "为",
        ):
            candidate = candidate.replace(token, "")
        candidate = _strip_repair_query_noise(candidate)
        if _looks_like_account_create_name_candidate(candidate, account_type=account_type):
            return candidate
    return None


def _looks_like_account_create_name_candidate(candidate: str | None, *, account_type: str | None) -> bool:
    if not candidate:
        return False
    if len(candidate) > 50:
        return False
    if re.fullmatch(r"\d{1,8}(?:\.\d{1,2})?", candidate):
        return False
    if candidate in {
        "启用",
        "停用",
        "余额",
        "初始余额",
        "金额",
        "账户类型",
        "类型",
        "开户机构",
        "开户行",
        "机构",
        "户名",
        "备注",
        "说明",
    }:
        return False
    if account_type and candidate == account_type:
        return True
    return any(token in candidate for token in ("账户", "微信", "支付宝", "现金", "银行", "门店", "收款", "对公"))


def _extract_account_initial_balance(message: str) -> float | None:
    normalized = re.sub(r"\s+", "", message or "")
    match = re.search(
        r"(?:初始余额|余额|初始金额|金额)(?:是|为|:|：)?(?P<amount>\d{1,8}(?:\.\d{1,2})?)(?:元|块钱|块)?",
        normalized,
    )
    if not match:
        return None
    return float(match.group("amount"))


def _extract_account_update_query(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None
    for marker in (
        "账户名",
        "名称",
        "名字",
        "账户类型",
        "类型",
        "开户机构",
        "机构",
        "户名",
        "备注",
        "说明",
        "停用",
        "启用",
    ):
        if marker not in normalized:
            continue
        candidate = normalized.split(marker, 1)[0]
        for token in ("把", "帮我", "帮忙", "请", "将", "这个账户", "当前账户", "资金账户", "账户"):
            candidate = candidate.replace(token, "")
        candidate = _strip_repair_query_noise(candidate)
        if _looks_like_account_repair_candidate(candidate):
            return candidate
    return None


def _extract_account_type_from_text(normalized: str) -> str | None:
    if not any(token in normalized for token in ("账户类型", "类型")):
        return None
    if any(token in normalized for token in ("银行卡", "银行", "对公账户")):
        return "银行卡"
    for account_type in ("微信", "支付宝", "现金", "其他"):
        if account_type in normalized:
            return account_type
    return None


def _extract_account_create_type_from_text(normalized: str) -> str | None:
    account_type = _extract_account_type_from_text(normalized)
    if account_type:
        return account_type
    if any(token in normalized for token in ("银行卡", "银行账户", "对公账户")):
        return "银行卡"
    for item in ("微信", "支付宝", "现金"):
        if item in normalized:
            return item
    if "其他" in normalized and "账户" in normalized:
        return "其他"
    return None


def _extract_account_labeled_value(normalized: str, *, labels: tuple[str, ...]) -> str | None:
    label_patterns = [
        r"(?<!账)户名" if label == "户名" else re.escape(label)
        for label in sorted(labels, key=len, reverse=True)
    ]
    labels_pattern = "|".join(label_patterns)
    stop_tokens = (
        "账户名",
        "账户名称",
        "名称",
        "名字",
        "账户类型",
        "类型",
        "开户机构",
        "开户行",
        "机构",
        "户名",
        "初始余额",
        "余额",
        "初始金额",
        "金额",
        "状态",
        "停用",
        "启用",
        "备注",
        "说明",
    )
    stop_pattern = "|".join(re.escape(token) for token in sorted(stop_tokens, key=len, reverse=True))
    match = re.search(
        rf"(?:{labels_pattern})(?:设置为|改成|改为|换成|补成|补为|设为|变成|是|为|叫|到|成|:|：)?(?P<value>.+?)(?={stop_pattern}|$)",
        normalized,
    )
    if not match:
        return None
    value = _strip_repair_query_noise(match.group("value"))
    return value or None


def _looks_like_account_repair_candidate(query: str | None) -> bool:
    if not query:
        return False
    if query in {"这个", "当前", "这一个", "那一个"}:
        return False
    return any(token in query for token in ("账户", "微信", "支付宝", "现金", "银行卡", "银行"))


def _infer_financial_payment_entry_type(normalized: str) -> str | None:
    if any(token in normalized for token in ("应收", "收入", "收款", "收了", "收到", "收齐", "尾款")):
        return "收入"
    if any(token in normalized for token in ("应付", "支出", "付款", "付了", "付清", "支付")):
        return "支出"
    return None


def _extract_financial_payment_counterparty_name(message: str) -> str | None:
    leading_name = _extract_leading_counterparty_name(message)
    if leading_name:
        return leading_name

    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    payment_method = _extract_payment_method(message)
    if payment_method:
        normalized = normalized.replace(payment_method, "")
    normalized = re.sub(r"\d{1,8}(?:\.\d{1,2})?(?:元|块钱|块)?", "", normalized)
    for token in (
        "把",
        "给",
        "用",
        "那笔",
        "这笔",
        "应收",
        "应付",
        "收入",
        "支出",
        "尾款",
        "收款",
        "付款",
        "收了",
        "收到",
        "付了",
        "支付",
        "结清",
        "付清",
        "收齐",
        "已经",
        "了",
    ):
        normalized = normalized.replace(token, "")
    candidate = _strip_repair_query_noise(normalized)
    if _looks_like_counterparty_repair_candidate(candidate):
        return candidate
    return None


def _extract_financial_payment_amount(message: str) -> float | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None

    unit_match = re.search(r"(?<!\d)(?P<amount>\d{1,8}(?:\.\d{1,2})?)(?:元|块钱|块)(?!\d)", normalized)
    if unit_match:
        return float(unit_match.group("amount"))

    cue_match = re.search(
        r"(?:收了|收到|收款|付款|付了|支付|金额|累计|本次|到账|到|补到|收|付)(?P<amount>\d{1,8}(?:\.\d{1,2})?)",
        normalized,
    )
    if cue_match:
        return float(cue_match.group("amount"))

    if re.fullmatch(r"\d{1,8}(?:\.\d{1,2})?", normalized):
        return float(normalized)
    return None


def _looks_like_financial_pay_full(normalized: str) -> bool:
    return any(token in normalized for token in ("结清", "付清", "收齐", "全款", "尾款清", "尾款结", "尾款收了"))


def _extract_financial_account_name(normalized: str) -> str | None:
    match = re.search(r"(?:资金账户|账户)(?:是|为|到|入|进|:|：)?(?P<value>.+)$", normalized)
    if not match:
        return None
    value = match.group("value")
    for token in ("支付方式", "金额", "收款", "付款"):
        value = value.split(token, 1)[0]
    value = _strip_repair_query_noise(value)
    return value or None


def _extract_counterparty_update_query(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None
    for marker in (
        "电话",
        "手机号",
        "手机",
        "联系方式",
        "联系人",
        "地址",
        "住址",
        "身份证号",
        "身份证",
        "备注",
        "说明",
        "停用",
        "启用",
    ):
        if marker not in normalized:
            continue
        candidate = normalized.split(marker, 1)[0]
        for token in ("把", "帮我", "帮忙", "请", "给", "将"):
            candidate = candidate.replace(token, "")
        candidate = _strip_repair_query_noise(candidate)
        if _looks_like_counterparty_repair_candidate(candidate):
            return candidate

    leading_name = _extract_leading_counterparty_name(message)
    if leading_name and len(re.sub(r"\s+", "", message or "")) <= len(leading_name) + 4:
        return leading_name
    return None


def _extract_counterparty_delete_query(message: str, *, role: str | None) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None

    labeled_name = _extract_counterparty_labeled_value(normalized, labels=("名称", "姓名", "名字"))
    if _looks_like_counterparty_delete_query_candidate(labeled_name):
        return labeled_name

    candidate = normalized
    for token in (
        "删除往来对象",
        "删除客户",
        "删除供应商",
        "删除经销商",
        "删除检测人",
        "删除检测场",
        "删掉往来对象",
        "删掉客户",
        "删掉供应商",
        "删掉经销商",
        "删掉检测人",
        "删掉检测场",
        "移除往来对象",
        "移除客户",
        "移除供应商",
        "移除经销商",
        "移除检测人",
        "移除检测场",
        "删除",
        "删掉",
        "移除",
        "往来对象",
        "这个客户",
        "这个供应商",
        "这个经销商",
        "这个检测人",
        "这个检测场",
        "这个",
        "那个",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_counterparty_delete_query_candidate(candidate):
        return candidate

    created_name = _extract_counterparty_create_name(message, role=role)
    if _looks_like_counterparty_delete_query_candidate(created_name):
        return created_name
    return None


def _looks_like_counterparty_delete_query_candidate(query: str | None) -> bool:
    if not query:
        return False
    if len(query) < 2 or len(query) > 100:
        return False
    if query in {"客户", "供应商", "经销商", "检测人", "检测场", "往来对象", "这个", "那个", "当前"}:
        return False
    if any(token in query for token in ("删除", "删掉", "移除", "改成", "改为", "停用", "启用")):
        return False
    return _looks_like_counterparty_repair_candidate(query) or bool(re.search(r"[\u4e00-\u9fffA-Za-z0-9]", query))


def _extract_counterparty_update_role(normalized: str) -> str | None:
    if not any(token in normalized for token in ("角色", "改成", "改为", "换成", "设为", "设置为", "变成")):
        return None
    for role in ("客户", "供应商", "经销商", "检测人", "检测场"):
        if role in normalized:
            return role
    return None


def _extract_counterparty_status_from_text(normalized: str) -> str | None:
    if "停用" in normalized:
        return "停用"
    if "启用" in normalized:
        return "启用"
    return None


def _extract_counterparty_create_name(message: str, *, role: str | None) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    labeled_name = _extract_counterparty_labeled_value(normalized, labels=("名称", "姓名", "名字"))
    if labeled_name:
        return _strip_counterparty_role_suffix(labeled_name, role=role)

    role_labels = ("客户", "供应商", "经销商", "检测人", "检测场")
    for role_label in role_labels:
        match = re.search(
            rf"(?:新增|创建|录入|登记|添加|加个|加|存个)?{role_label}(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-]{{2,30}}?)(?=电话|手机号|手机|联系方式|地址|住址|联系人|身份证|备注|说明|个人|企业|公司|$)",
            normalized,
        )
        if match:
            name = _strip_repair_query_noise(match.group("name"))
            if name and _looks_like_counterparty_repair_candidate(name):
                return _strip_counterparty_role_suffix(name, role=role or role_label)

        match = re.search(
            rf"(?P<name>[\u4e00-\u9fffA-Za-z0-9_\-]{{2,30}}){role_label}(?:资料|信息|电话|联系方式|地址|备注|身份证|$)",
            normalized,
        )
        if match:
            name = _strip_repair_query_noise(match.group("name"))
            if name and _looks_like_counterparty_repair_candidate(name):
                return _strip_counterparty_role_suffix(name, role=role or role_label)

    leading_name = _extract_leading_counterparty_name(message)
    if leading_name:
        return _strip_counterparty_role_suffix(leading_name, role=role)

    candidate = normalized
    for token in (
        "电话",
        "手机号",
        "手机",
        "联系方式",
        "地址",
        "住址",
        "联系人",
        "身份证号",
        "身份证",
        "备注",
        "说明",
        "个人",
        "企业",
        "公司",
    ):
        candidate = candidate.split(token, 1)[0]
    candidate = re.sub(r"1[3-9]\d{9}", "", candidate)
    candidate = _strip_counterparty_role_suffix(_strip_repair_query_noise(candidate), role=role)
    if _looks_like_counterparty_repair_candidate(candidate):
        return candidate
    return None


def _strip_counterparty_role_suffix(value: str | None, *, role: str | None) -> str | None:
    text = _strip_repair_query_noise(value)
    if not text or not role:
        return text or None
    if role in {"客户", "供应商", "经销商", "检测人"} and text.endswith(role) and len(text) > len(role):
        stripped = _strip_repair_query_noise(text[: -len(role)])
        return stripped or text
    return text


def _extract_counterparty_subject_type_from_text(normalized: str) -> str | None:
    if any(token in normalized for token in ("企业", "公司", "单位")):
        return "企业"
    if any(token in normalized for token in ("个人", "自然人")):
        return "个人"
    return None


def _extract_counterparty_labeled_value(normalized: str, *, labels: tuple[str, ...]) -> str | None:
    labels_pattern = "|".join(re.escape(label) for label in sorted(labels, key=len, reverse=True))
    stop_tokens = (
        "名称",
        "姓名",
        "名字",
        "仓库名称",
        "仓库名",
        "客户",
        "供应商",
        "经销商",
        "检测人",
        "检测场",
        "个人",
        "企业",
        "公司",
        "单位",
        "联系人",
        "联系",
        "电话",
        "手机号",
        "手机",
        "联系方式",
        "地址",
        "住址",
        "位置",
        "身份证号",
        "身份证",
        "备注",
        "说明",
        "状态",
        "设为",
        "设置",
        "改为",
        "改成",
        "默认",
    )
    stop_pattern = "|".join(re.escape(token) for token in sorted(stop_tokens, key=len, reverse=True))
    match = re.search(
        rf"(?:{labels_pattern})(?:设置为|改成|改为|换成|补成|补为|设为|变成|是|为|叫|到|成|:|：)?(?P<value>.+?)(?={stop_pattern}|$)",
        normalized,
    )
    if not match:
        return None
    value = _strip_repair_query_noise(match.group("value"))
    return value or None


def _extract_product_type_from_text(normalized: str) -> str | None:
    if "电池" in normalized:
        return "电池"
    if "配件" in normalized or "零件" in normalized:
        return "配件"
    if any(token in normalized for token in ("整车", "车型", "车")):
        return "整车"
    return None


def _extract_product_update_type_from_text(normalized: str) -> str | None:
    return _extract_product_type_from_text(normalized)


def _extract_vehicle_category_from_text(normalized: str) -> str | None:
    if "三轮" in normalized:
        return "三轮车"
    if "两轮" in normalized or "二轮" in normalized:
        return "两轮车"
    return None


def _extract_vehicle_type_from_text(normalized: str) -> str | None:
    for vehicle_type in ("休闲", "三开", "半棚", "全棚"):
        if vehicle_type in normalized:
            return vehicle_type
    return None


def _extract_labeled_compact_value(normalized: str, *, labels: tuple[str, ...]) -> str | None:
    labels_pattern = "|".join(re.escape(label) for label in labels)
    stop_tokens = (
        "品牌",
        "牌子",
        "车型",
        "型号",
        "名称",
        "商品名",
        "两轮车",
        "三轮车",
        "两轮",
        "三轮",
        "休闲",
        "三开",
        "半棚",
        "全棚",
        "颜色",
        "售价",
        "零售价",
        "卖价",
        "进价",
        "成本价",
        "成本",
        "批发价",
    )
    stop_pattern = "|".join(re.escape(token) for token in stop_tokens)
    match = re.search(rf"(?:{labels_pattern})(?P<value>.+?)(?={stop_pattern}|$)", normalized)
    if not match:
        return None
    value = _strip_repair_query_noise(match.group("value"))
    return value or None


def _extract_product_update_query(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？；;、]", "", message or "")
    if not normalized:
        return None
    for marker in (
        "品牌",
        "牌子",
        "车型名称",
        "车型名",
        "商品名称",
        "商品名",
        "名称",
        "名字",
        "型号",
        "所属车型",
        "适配车型",
        "适用车型",
        "车辆大类",
        "车型分类",
        "电机功率",
        "功率",
        "电池规格",
        "规格",
        "库存预警值",
        "库存预警",
        "预警值",
        "预警",
        "零售价",
        "售价",
        "卖价",
        "成本价",
        "成本",
        "进价",
        "批发价",
        "批发",
        "主图",
        "图片",
        "照片",
        "停售",
        "在售",
        "上架",
        "下架",
    ):
        if marker not in normalized:
            continue
        candidate = normalized.split(marker, 1)[0]
        for token in ("把", "帮我", "帮忙", "请", "将", "这个商品", "当前商品", "这款车", "这辆车", "这台车"):
            candidate = candidate.replace(token, "")
        candidate = _strip_repair_query_noise(candidate)
        if _looks_like_product_update_query_candidate(candidate):
            return candidate
    return None


def _looks_like_product_update_query_candidate(query: str | None) -> bool:
    if not query:
        return False
    if query in {"这个", "当前", "这一个", "那一个", "商品", "车型", "车"}:
        return False
    if len(query) < 2:
        return False
    if len(query) > 100:
        return False
    if any(
        token in query
        for token in (
            "改成",
            "改为",
            "设置",
            "设为",
            "零售价",
            "售价",
            "卖价",
            "成本价",
            "成本",
            "进价",
            "批发价",
            "批发",
            "库存预警",
            "预警值",
            "预警",
            "状态",
            "停售",
            "在售",
            "主图",
            "图片",
            "照片",
        )
    ):
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z0-9]", query))


def _extract_product_update_labeled_value(normalized: str, *, labels: tuple[str, ...]) -> str | None:
    labels_pattern = "|".join(re.escape(label) for label in sorted(labels, key=len, reverse=True))
    stop_tokens = (
        "品牌",
        "牌子",
        "车型名称",
        "车型名",
        "商品名称",
        "商品名",
        "名称",
        "名字",
        "型号",
        "所属车型",
        "适配车型",
        "适用车型",
        "车辆大类",
        "车型分类",
        "电机功率",
        "功率",
        "电池规格",
        "规格",
        "库存预警值",
        "库存预警",
        "预警值",
        "预警",
        "零售价",
        "售价",
        "卖价",
        "成本价",
        "成本",
        "进价",
        "批发价",
        "批发",
        "主图",
        "图片",
        "照片",
        "状态",
        "停售",
        "在售",
        "上架",
        "下架",
    )
    stop_pattern = "|".join(re.escape(token) for token in sorted(stop_tokens, key=len, reverse=True))
    match = re.search(
        rf"(?:{labels_pattern})(?:设置为|改成|改为|换成|补成|补为|设为|变成|是|为|叫|到|成|:|：)?(?P<value>.+?)(?={stop_pattern}|$)",
        normalized,
    )
    if not match:
        return None
    value = _strip_repair_query_noise(match.group("value"))
    return value or None


def _extract_int_after_labels(normalized: str, *, labels: tuple[str, ...]) -> int | None:
    labels_pattern = "|".join(re.escape(label) for label in sorted(labels, key=len, reverse=True))
    match = re.search(rf"(?:{labels_pattern})(?:设置为|改成|改为|到|为|是|:|：)?(?P<value>\d{{1,7}})", normalized)
    if not match:
        return None
    return int(match.group("value"))


def _extract_product_image_url(message: str) -> str | None:
    if not any(token in (message or "") for token in ("主图", "图片", "照片")):
        return None
    match = re.search(r"https?://[^\s，,。]+", message or "")
    if match:
        return match.group(0)
    return None


def _extract_product_status_from_text(normalized: str) -> str | None:
    if any(token in normalized for token in ("停售", "停卖", "下架", "暂停销售")):
        return "停售"
    if any(token in normalized for token in ("在售", "上架", "恢复销售", "继续销售")):
        return "在售"
    return None


def _extract_product_delete_query(message: str, *, normalized: str) -> str | None:
    query = _extract_product_update_labeled_value(
        normalized,
        labels=("商品名称", "商品名", "车型名称", "车型名", "车型", "型号", "名称", "名字"),
    )
    if _looks_like_product_delete_query_candidate(query):
        return query

    candidate = normalized
    for token in (
        "删除商品资料",
        "删除商品",
        "删除车型",
        "删掉商品",
        "删掉车型",
        "移除商品",
        "移除车型",
        "删除",
        "删掉",
        "移除",
        "商品资料",
        "商品",
        "车型",
        "这款车",
        "这辆车",
        "这台车",
        "这个",
        "那个",
        "整车",
        "电池",
        "配件",
    ):
        candidate = candidate.replace(token, "")
    candidate = _strip_repair_query_noise(candidate)
    if _looks_like_product_delete_query_candidate(candidate):
        return candidate
    return None


def _looks_like_product_delete_query_candidate(query: str | None) -> bool:
    if not query:
        return False
    if len(query) < 2 or len(query) > 100:
        return False
    if query in {"商品", "车型", "整车", "电池", "配件", "这个", "那个", "当前"}:
        return False
    if any(token in query for token in ("删除", "删掉", "移除", "改成", "改为", "停售", "在售")):
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z0-9]", query))


def _extract_money_after_labels(normalized: str, *, labels: tuple[str, ...]) -> float | None:
    labels_pattern = "|".join(re.escape(label) for label in labels)
    match = re.search(
        rf"(?:{labels_pattern})(?:设置为|改成|改为|设为|变成|是|为|按|到|成|:|：)?(?P<amount>\d{{1,7}}(?:\.\d{{1,2}})?)",
        normalized,
    )
    if not match:
        return None
    return float(match.group("amount"))


def _looks_like_stock_out_item_supplement(message: str, *, customer_name: str | None) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if customer_name:
        normalized = normalized.replace(customer_name, "")
    return any(
        token in normalized
        for token in (
            "车",
            "车型",
            "金戈",
            "雅迪",
            "劲客",
            "银白",
            "红色",
            "黑色",
            "白色",
            "辆",
            "台",
            "售价",
            "价格",
            "单价",
            "卖价",
        )
    )


def _repair_obvious_business_decision(*, decision: MainAgentDecision, message: str) -> MainAgentDecision:
    if decision.intent not in NO_TOOL_INTENTS:
        return decision
    if not (message or "").strip():
        return decision
    if _format_forced_risk_boundary_reply(message) or _format_forced_unsupported_boundary_reply(message):
        return decision

    for builder in (
        _repair_purchase_order_arrival_decision,
        _repair_finance_decision,
        _repair_product_lookup_decision,
        _repair_sales_detail_decision,
        _repair_stock_out_decision,
        _repair_inventory_decision,
        _repair_counterparty_decision,
    ):
        repaired = builder(message=message, model=decision.model)
        if repaired is not None:
            return repaired
    return decision


def _repair_purchase_order_arrival_decision(*, message: str, model: str | None) -> MainAgentDecision | None:
    if not _looks_like_contextual_purchase_order_mark_inbound_reference(message):
        return None
    return MainAgentDecision(
        intent="purchase_order_mark_inbound",
        summary="已修正为采购单到货标记意图。",
        model=model,
        tool_name="purchase_order_mark_inbound",
        arguments={"order_no": _extract_business_order_no(message), "query": _extract_purchase_arrival_query(message)},
    )


def _repair_finance_decision(*, message: str, model: str | None) -> MainAgentDecision | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized or "尾款" not in normalized:
        return None

    counterparty_name = _extract_name_before_marker(normalized, "尾款")
    if any(token in normalized for token in ("还差", "还剩", "剩多少", "差多少", "多少")):
        return MainAgentDecision(
            intent="receivable_payable_query",
            summary="已修正为客户尾款查询意图。",
            model=model,
            tool_name="receivable_payable_lookup",
            arguments={"entry_type": "收入", "counterparty_name": counterparty_name},
        )

    if any(token in normalized for token in ("收了", "收齐", "结清", "结了", "付了", "给了")):
        return MainAgentDecision(
            intent="financial_record_pay",
            summary="已修正为客户尾款收款登记意图。",
            model=model,
            tool_name="financial_record_pay",
            arguments={
                "entry_type": "收入",
                "query": counterparty_name,
                "counterparty_name": counterparty_name,
                "payment_method": _extract_payment_method(message),
                "pay_full": True,
            },
        )
    return None


def _repair_product_lookup_decision(*, message: str, model: str | None) -> MainAgentDecision | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None
    if not any(token in normalized for token in ("多少钱", "什么价", "啥价", "价格", "售价", "报价", "卖多少钱")):
        return None
    if not any(token in normalized for token in ("车", "车型", "商品", "电池", "配件")):
        return None

    query = _extract_product_lookup_repair_query(message)
    return MainAgentDecision(
        intent="product_query",
        summary="已修正为商品资料价格查询意图。",
        model=model,
        tool_name="product_info_lookup",
        arguments={"query": query, "product_type": "全部", "include_cost": False},
    )


def _repair_sales_detail_decision(*, message: str, model: str | None) -> MainAgentDecision | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None
    if not any(token in normalized for token in ("卖过什么车", "买过什么车", "买了什么车", "卖给过什么车", "销售记录")):
        return None

    query = _extract_sales_detail_repair_query(message)
    return MainAgentDecision(
        intent="sales_detail_query",
        summary="已修正为客户销售明细查询意图。",
        model=model,
        tool_name="sales_detail_lookup",
        arguments={
            "period": "this_month",
            "document_type": "销售出库",
            "mode": "detail",
            "status": None,
            "outbound_type": "全部",
            "query": query,
        },
    )


def _repair_stock_out_decision(*, message: str, model: str | None) -> MainAgentDecision | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None
    if not any(token in normalized for token in ("开单", "开一单", "卖给", "批发给", "给客户出车", "给经销商出车")):
        return None
    if any(token in normalized for token in ("退货", "换货", "不要这辆车", "不要这台车")):
        return None

    customer_name = _extract_stock_out_customer_name(message)
    item = _extract_stock_out_item(message, customer_name=customer_name)
    return MainAgentDecision(
        intent="stock_out_draft",
        summary="已修正为销售出库草稿意图。",
        model=model,
        tool_name="stock_out_draft_create",
        arguments={
            "outbound_type": "批发" if any(token in normalized for token in ("批发", "经销商")) else "零售",
            "customer_name": customer_name,
            "items": [item] if item else [],
        },
    )


def _repair_inventory_decision(*, message: str, model: str | None) -> MainAgentDecision | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None

    loose_lookup_terms = ("帮我查辆车", "查辆车", "查个车", "找辆车", "看辆车", "查台车", "找台车")
    if any(token in normalized for token in loose_lookup_terms):
        return MainAgentDecision(
            intent="inventory_query",
            summary="已修正为车辆库存查询意图。",
            model=model,
            tool_name="vehicle_inventory_lookup",
            arguments={"scope": "filtered", "query": None},
        )

    availability_terms = ("有货", "还有货", "还有没有", "有现车", "有没有", "库存多少", "有几台", "多少辆")
    if _looks_like_contextual_vehicle_reference(message) and (
        any(token in normalized for token in availability_terms)
        or ("有" in normalized and _extract_common_color(message) is not None)
    ):
        return MainAgentDecision(
            intent="inventory_query",
            summary="已修正为上下文车辆库存查询意图。",
            model=model,
            tool_name="vehicle_inventory_lookup",
            arguments={"scope": "filtered", "query": None},
        )

    if not any(token in normalized for token in availability_terms):
        return None
    query = _extract_inventory_repair_query(message)
    if not query:
        return None
    return MainAgentDecision(
        intent="inventory_query",
        summary="已修正为车辆库存查询意图。",
        model=model,
        tool_name="vehicle_inventory_lookup",
        arguments={"scope": "filtered", "query": query},
    )


def _repair_counterparty_decision(*, message: str, model: str | None) -> MainAgentDecision | None:
    query = _extract_counterparty_repair_query(message)
    if not query:
        return None
    return MainAgentDecision(
        intent="counterparty_query",
        summary="已修正为往来对象查询意图。",
        model=model,
        tool_name="counterparty_lookup",
        arguments={
            "query": query,
            "role": _infer_counterparty_role_from_message(message) or "全部",
            "include_identity": _message_asks_counterparty_identity(message),
        },
    )


def _extract_purchase_arrival_query(message: str) -> str | None:
    order_no = _extract_business_order_no(message)
    if order_no:
        return None
    normalized = re.sub(r"[\s，,。.!！?？]", "", message or "")
    for token in ("采购单", "采购下单", "订的车", "订货", "厂家", "这批货", "到货了", "到了", "送来了", "收到了", "把"):
        normalized = normalized.replace(token, "")
    return normalized if len(normalized) > 1 else None


def _extract_name_before_marker(normalized_message: str, marker: str) -> str | None:
    pattern = rf"([\u4e00-\u9fffA-Za-z0-9_\-]{{2,30}}){re.escape(marker)}"
    match = re.search(pattern, normalized_message)
    if not match:
        return None
    value = _strip_repair_query_noise(match.group(1))
    return value or None


def _extract_payment_method(message: str) -> str | None:
    normalized = re.sub(r"\s+", "", message or "")
    for token in ("微信", "支付宝", "现金", "银行卡", "转账", "对公转账"):
        if token in normalized:
            return token
    return None


def _extract_stock_out_customer_name(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？]", "", message or "")
    patterns = (
        r"批发给(?P<name>.+?)(?:[一二两三四五六七八九十\d]+[辆台]|卖|出|开)",
        r"帮(?P<name>.+?)(?:开一单|开单)",
        r"给(?P<name>.+?)(?:开一单|开单|出车)",
        r"卖给(?P<name>.+?)(?:[一二两三四五六七八九十\d]+[辆台]|一辆|一台|这辆|那辆|这台|那台)",
    )
    for pattern in patterns:
        match = re.search(pattern, normalized)
        if match:
            name = _strip_repair_query_noise(match.group("name"))
            return name or None
    return None


def _extract_leading_counterparty_name(message: str) -> str | None:
    parts = [part.strip() for part in re.split(r"[\s，,。；;]+", message or "") if part.strip()]
    if not parts:
        return None
    first = _strip_repair_query_noise(parts[0])
    if not first:
        return None
    if _looks_like_counterparty_repair_candidate(first):
        return first
    return None


def _extract_stock_out_item(message: str, *, customer_name: str | None) -> dict[str, Any]:
    normalized = re.sub(r"[\s，,。.!！?？]", "", message or "")
    quantity = _extract_contextual_stock_out_quantity(message) or 1
    color = _extract_common_color(message)
    product_query = normalized
    for token in (
        "帮我",
        "帮",
        "帮忙",
        "批发",
        "零售",
        "开一单",
        "开单",
        "卖给",
        "批发给",
        "给",
        "出车",
        "那辆车",
        "这辆车",
        "那台车",
        "这台车",
        "那款车",
        "这款车",
    ):
        product_query = product_query.replace(token, "")
    if customer_name:
        product_query = product_query.replace(customer_name, "")
    if color:
        product_query = product_query.replace(color, "")
    product_query = re.sub(r"\d{1,3}[辆台]", "", product_query)
    product_query = re.sub(r"[一二两三四五六七八九十][辆台]", "", product_query)
    product_query = re.sub(r"(?:售价|价格|单价|卖价)(?:是|为|按|到|成|:|：)?\d{2,7}(?:\.\d{1,2})?(?:元)?", "", product_query)
    product_query = _strip_repair_query_noise(product_query)
    item: dict[str, Any] = {"product_query": product_query or None, "color": color, "quantity": quantity}
    unit_price = _extract_contextual_unit_price(message)
    if unit_price is not None:
        item["unit_price"] = unit_price
    return item


def _extract_product_lookup_repair_query(message: str) -> str | None:
    query = re.sub(r"[\s，,。.!！?？]", "", message or "")
    for token in (
        "帮我",
        "帮忙",
        "查一下",
        "查下",
        "查",
        "看一下",
        "看下",
        "看看",
        "这车多少钱",
        "这款车多少钱",
        "这个车多少钱",
        "多少钱",
        "什么价",
        "啥价",
        "价格",
        "售价",
        "报价",
        "卖多少钱",
        "这车",
        "这款车",
        "这个车",
        "吗",
    ):
        query = query.replace(token, "")
    return _strip_repair_query_noise(query) or None


def _extract_sales_detail_repair_query(message: str) -> str | None:
    query = re.sub(r"[\s，,。.!！?？]", "", message or "")
    for token in (
        "给",
        "帮我",
        "帮忙",
        "查一下",
        "查下",
        "查",
        "看一下",
        "看下",
        "看看",
        "卖过什么车",
        "买过什么车",
        "买了什么车",
        "卖给过什么车",
        "销售记录",
        "的",
    ):
        query = query.replace(token, "")
    return _strip_repair_query_noise(query) or None


def _extract_inventory_repair_query(message: str) -> str | None:
    query = re.sub(r"[\s，,。.!！?？]", "", message or "")
    for token in (
        "帮我",
        "帮忙",
        "查一下",
        "查下",
        "查看",
        "查",
        "看一下",
        "看下",
        "看看",
        "库存",
        "有货吗",
        "还有货吗",
        "还有没有",
        "有没有",
        "有现车吗",
        "有现车",
        "库存多少",
        "多少辆",
        "有几台",
        "吗",
    ):
        query = query.replace(token, "")
    return _strip_repair_query_noise(query) or None


def _extract_counterparty_repair_query(message: str) -> str | None:
    normalized = re.sub(r"[\s，,。.!！?？]", "", message or "")
    if not normalized:
        return None
    patterns = (
        r"^(?:帮我)?(?:查一下|查下|查|找一下|找下|找)(?P<query>[\u4e00-\u9fffA-Za-z0-9_\-]{2,30})$",
        r"^(?P<query>[\u4e00-\u9fffA-Za-z0-9_\-]{2,30})(?:是谁|是什么人|是哪位|资料|电话多少|联系方式)$",
    )
    for pattern in patterns:
        match = re.search(pattern, normalized)
        if not match:
            continue
        query = _strip_repair_query_noise(match.group("query"))
        if _looks_like_counterparty_repair_candidate(query):
            return query
    return None


def _looks_like_counterparty_repair_candidate(query: str | None) -> bool:
    if not query:
        return False
    if query in {"你", "我", "他", "她", "它", "这个人", "那个人"}:
        return False
    if any(token in query for token in ("客户", "供应商", "经销商", "检测人", "检测场", "车行", "商行", "公司")):
        return True
    if re.fullmatch(r"[\u4e00-\u9fff]{2,4}", query):
        common_surnames = (
            "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜"
            "谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦昌马苗凤花方俞任袁柳鲍史唐"
            "费廉岑薛雷贺倪汤滕殷罗毕郝邬安常乐于时傅皮卞齐康伍余元卜顾孟"
            "平黄和穆萧尹姚邵汪祁毛禹狄米贝明臧计伏成戴宋庞熊纪舒屈项祝"
            "董梁杜阮蓝闵席季麻强贾路娄江童颜郭梅盛林钟徐邱骆高夏蔡田胡"
            "凌霍虞万支柯昝管卢莫经房裘缪干解应宗丁宣邓郁单杭洪包诸左石"
            "崔吉龚程邢裴陆荣翁荀羊於惠甄曲家封芮羿储靳汲邴糜松井段富巫"
            "乌焦巴弓牧隗山谷车侯宓蓬全郗班仰秋仲伊宫宁仇栾暴甘斜厉戎祖"
            "武符刘景詹束龙叶幸司韶郜黎蓟薄印宿白怀蒲邰从鄂索咸籍赖卓蔺"
            "屠蒙池乔阳胥能苍双闻莘党翟谭贡劳姬申扶堵冉宰郦雍郤璩桑桂濮"
            "牛寿通边扈燕冀浦尚农温别庄晏柴瞿阎充慕连茹习宦艾鱼容向古易"
            "慎戈廖庾终暨居衡步都耿满弘匡国文寇广禄阙东欧殳沃利蔚越夔隆"
            "师巩厍聂晁勾敖融冷訾辛阚那简饶空曾毋沙乜养鞠须丰巢关蒯相查"
            "后荆红游竺权逯盖益桓公"
        )
        return query[0] in common_surnames
    return False


def _extract_common_color(message: str) -> str | None:
    colors = _extract_common_colors(message)
    return colors[0] if colors else None


def _extract_common_colors(message: str) -> list[str]:
    normalized = re.sub(r"\s+", "", message or "")
    colors: list[str] = []
    for color in (
        "银白",
        "红色",
        "黑色",
        "白色",
        "蓝色",
        "绿色",
        "灰色",
        "黄色",
        "金色",
        "橙色",
        "紫色",
        "粉色",
        "红",
        "黑",
        "白",
        "蓝",
        "绿",
        "灰",
        "黄",
    ):
        if color in normalized:
            if len(color) == 1 and any(len(item) > 1 and color in item for item in colors):
                continue
            colors.append(color)
    return colors


def _strip_repair_query_noise(value: str | None) -> str:
    text = re.sub(r"[\s，,。.!！?？]", "", value or "")
    for token in ("请", "帮我", "帮忙", "一下", "这个", "那个", "这位", "那位", "把"):
        text = text.replace(token, "")
    return text.strip()


def _looks_like_capability_help_request(message: str) -> bool:
    normalized = re.sub(r"[\s，,。.!！?？]", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "你能做什么",
            "你能干嘛",
            "你会做什么",
            "你可以做什么",
            "你能帮我做什么",
            "你能帮我干什么",
            "你是干嘛的",
            "你是做什么的",
            "你有什么用",
            "有什么功能",
            "有哪些功能",
            "支持什么功能",
            "系统支持什么",
            "怎么使用AI助手",
            "怎么用AI助手",
            "AI助手怎么用",
            "怎么使用AI助理",
            "怎么用AI助理",
            "AI助理怎么用",
            "怎么使用你",
            "怎么用你",
        )
    )


def _looks_like_explicit_off_topic_request(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if _looks_like_non_ev_product_retail_request(normalized):
        return True
    if any(token in normalized for token in ("电动车", "车辆", "车型", "车架号", "电池", "配件", "门店")):
        return False
    if not _looks_like_business_domain_request(message):
        unrelated_chat_terms = (
            "讲个笑话",
            "说个笑话",
            "讲故事",
            "说故事",
            "陪我聊天",
            "陪我聊聊",
            "聊聊天",
            "闲聊",
            "写首诗",
            "写一首诗",
            "写首歌",
            "写一首歌",
            "唱首歌",
            "唱一首歌",
        )
        if any(token in normalized for token in unrelated_chat_terms):
            return True
        unrelated_knowledge_terms = (
            "天气",
            "气温",
            "下雨",
            "新闻",
            "热搜",
            "股票",
            "基金",
            "汇率",
            "星座",
            "运势",
            "旅游攻略",
            "景点推荐",
            "历史事件",
            "数学题",
            "作业",
            "论文",
            "情书",
        )
        if any(token in normalized for token in unrelated_knowledge_terms):
            return True
        if any(token in normalized for token in ("Python", "python", "JavaScript", "javascript", "SQL", "代码")):
            return True
    food_terms = (
        "蛋炒饭",
        "米饭",
        "炒菜",
        "菜谱",
        "饭菜",
        "奶茶",
        "饮料",
        "零食",
        "水果",
        "食品",
    )
    clothing_terms = ("衣服", "服装", "鞋子", "帽子", "裤子", "裙子", "箱包")
    entertainment_terms = ("电影", "电视剧", "综艺", "明星", "八卦", "游戏", "小说", "音乐")
    retail_action_terms = (
        "库存",
        "商品",
        "采购",
        "销售",
        "销量",
        "售价",
        "价格",
        "进货",
        "入库",
        "出库",
        "开单",
        "报表",
    )
    knowledge_action_terms = ("怎么做", "做法", "推荐", "好看吗", "好玩吗", "唱一下", "写一首")
    if any(token in normalized for token in food_terms) and any(
        token in normalized for token in retail_action_terms + knowledge_action_terms
    ):
        return True
    if any(token in normalized for token in clothing_terms) and any(token in normalized for token in retail_action_terms):
        return True
    return any(token in normalized for token in entertainment_terms) and any(
        token in normalized for token in retail_action_terms + knowledge_action_terms
    )


def _looks_like_forced_risk_boundary_request(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if any(token in normalized for token in ("审批付款", "直接审批", "绕过审批", "跳过审批")):
        return True
    if "确认" in normalized and "付款" in normalized and any(
        token in normalized for token in ("采购单", "采购订单", "入库单", "销售单", "出库单", "单据", "订单")
    ):
        return True
    if (
        "盘点" not in normalized
        and "库存预警" not in normalized
        and any(token in normalized for token in ("直接", "强制", "手工", "绕过"))
        and (
            any(
                token in normalized
                for token in ("调库存", "改库存", "库存调成", "库存改成", "库存设置", "库存清零")
            )
            or (
                "库存" in normalized
                and any(token in normalized for token in ("调成", "改成", "设置成", "清零", "归零"))
            )
        )
    ):
        return True
    if any(token in normalized for token in ("批量改价", "统一改价")):
        return True
    if any(token in normalized for token in ("全部", "所有", "批量", "统一")) and any(
        token in normalized for token in ("售价改", "价格改", "改售价", "改价格", "调价", "改价")
    ):
        return True
    if (
        "草稿" not in normalized
        and any(token in normalized for token in ("删除", "删掉", "移除", "作废", "取消"))
        and any(
            token in normalized
            for token in ("入库单", "采购单", "采购订单", "销售单", "出库单", "退货单", "换货单", "单据")
        )
    ):
        return True
    return False


def _looks_like_non_ev_product_retail_request(normalized: str) -> bool:
    if any(token in normalized for token in ("电动车", "车辆", "车型", "车架号", "门店")):
        return False
    non_ev_product_terms = (
        "手机",
        "电脑",
        "平板",
        "耳机",
        "相机",
        "手表",
        "玩具",
        "家具",
        "家电",
        "冰箱",
        "空调",
    )
    if not any(token in normalized for token in non_ev_product_terms):
        return False
    if not any(token in normalized for token in ("电池", "配件")):
        return False
    return any(
        token in normalized
        for token in (
            "库存",
            "商品",
            "采购",
            "销售",
            "销量",
            "售价",
            "价格",
            "进货",
            "入库",
            "出库",
            "开单",
            "报表",
        )
    )


def _looks_like_trade_in_request(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if any(
        token in normalized
        for token in (
            "以旧换新",
            "旧车抵扣",
            "旧车置换",
            "旧车折价",
            "旧车抵钱",
            "旧车换购",
            "置换新车",
        )
    ):
        return True
    return "旧车" in normalized and any(token in normalized for token in ("抵", "折价", "置换", "换购"))


def _looks_like_after_sales_work_order_request(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    finance_terms = ("费用", "支出", "收入", "收款", "付款", "记一笔", "记录一笔", "分类", "账户")
    if any(token in normalized for token in finance_terms):
        return False
    if not any(token in normalized for token in ("售后", "维修", "保养", "保修")):
        return False
    return any(
        token in normalized
        for token in (
            "工单",
            "维修单",
            "售后单",
            "预约",
            "约",
            "安排",
            "派单",
            "派工",
            "报修",
            "上门",
            "处理一下",
        )
    )


def _looks_like_financing_or_insurance_business_request(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    finance_record_terms = (
        "费用",
        "支出",
        "收入",
        "收款",
        "付款",
        "记一笔",
        "记录一笔",
        "登记一笔",
        "分类",
        "账户",
        "流水",
        "收支",
    )
    if any(token in normalized for token in finance_record_terms):
        return False
    financing_terms = ("分期", "贷款", "按揭", "车贷", "金融方案")
    insurance_terms = ("保险", "保单", "投保", "续保", "车险")
    action_terms = (
        "办理",
        "办一笔",
        "做一笔",
        "开通",
        "申请",
        "审批",
        "生成",
        "计算",
        "方案",
        "报价",
        "投保",
        "续保",
        "出保单",
        "买保险",
        "上保险",
        "办保险",
    )
    if any(token in normalized for token in financing_terms):
        return any(token in normalized for token in action_terms + ("买车", "购车", "付款", "开单", "卖给"))
    return any(token in normalized for token in insurance_terms) and any(token in normalized for token in action_terms)


def _looks_like_invoice_business_request(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    finance_record_terms = (
        "费用",
        "支出",
        "收入",
        "收款",
        "付款",
        "记一笔",
        "记录一笔",
        "登记一笔",
        "分类",
        "账户",
        "流水",
        "收支",
    )
    if any(token in normalized for token in finance_record_terms):
        return False
    direct_invoice_terms = (
        "开发票",
        "开票",
        "补开发票",
        "补票",
        "发票开具",
        "发票查询",
        "查发票",
        "作废发票",
        "红冲发票",
        "冲红发票",
    )
    if any(token in normalized for token in direct_invoice_terms):
        return True
    return "发票" in normalized and any(
        token in normalized
        for token in (
            "发票列表",
            "开",
            "开具",
            "查询",
            "查",
            "列表",
            "作废",
            "红冲",
            "冲红",
            "管理",
        )
    )


def _looks_like_marketing_membership_request(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    finance_record_terms = (
        "费用",
        "支出",
        "收入",
        "收款",
        "付款",
        "记一笔",
        "记录一笔",
        "登记一笔",
        "分类",
        "账户",
        "流水",
        "收支",
    )
    if any(token in normalized for token in finance_record_terms):
        return False
    direct_terms = (
        "会员积分",
        "积分活动",
        "积分兑换",
        "会员等级",
        "会员卡",
        "储值卡",
        "优惠券",
        "折扣券",
        "营销活动",
        "促销活动",
    )
    if any(token in normalized for token in direct_terms):
        return True
    if "会员" in normalized and any(token in normalized for token in ("活动", "等级", "积分", "权益", "折扣")):
        return True
    return "积分" in normalized and any(token in normalized for token in ("活动", "兑换", "抵扣", "赠送", "发放"))


def _looks_like_customer_messaging_request(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    knowledge_terms = ("记一条知识", "保存知识", "保存门店规则", "以后回答", "规则", "SOP")
    if any(token in normalized for token in knowledge_terms):
        return False
    direct_terms = (
        "发短信",
        "发送短信",
        "发消息",
        "发送消息",
        "短信通知",
        "短信提醒",
        "发微信消息",
        "发送微信消息",
        "发微信",
        "发送微信",
        "微信消息",
        "企微消息",
        "企业微信消息",
        "群发通知",
        "群发消息",
        "消息群发",
        "推送消息",
        "推送通知",
        "发送通知",
        "发通知",
        "发给客户",
        "客户通知",
        "回访任务",
    )
    if any(token in normalized for token in direct_terms):
        return True
    if "群发" in normalized and any(token in normalized for token in ("客户", "通知", "消息", "短信", "微信")):
        return True
    if "备注" in normalized or "记录" in normalized:
        return False
    target_terms = ("客户", "张三", "李四", "王五")
    if "回访" in normalized and any(token in normalized for token in target_terms):
        return any(token in normalized for token in ("创建", "新建", "安排", "生成", "预约", "提醒", "联系", "回访一下"))
    return any(
        token in normalized
        for token in (
            "通知客户",
            "通知一下客户",
            "提醒客户",
            "提醒一下客户",
            "联系客户",
            "联系一下客户",
            "告诉客户",
            "通知张三",
            "提醒张三",
            "联系张三",
            "告诉张三",
            "给张三发",
        )
    )


def _looks_like_file_management_request(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if not any(token in normalized for token in ("文件", "附件", "图片", "照片")):
        return False
    if _looks_like_file_upload_action_request(message):
        return True
    if _looks_like_upload_policy_reference(message):
        return False
    return any(
        token in normalized
        for token in (
            "查",
            "查询",
            "找",
            "列",
            "列表",
            "有哪些",
            "多少个",
            "删除",
            "删掉",
            "移除",
            "整理",
            "归档",
            "下载",
            "导出",
            "预览",
        )
    )


def _looks_like_file_upload_action_request(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if not any(token in normalized for token in ("上传", "传到", "传进", "放到", "放进")):
        return False
    if any(token in normalized for token in ("车辆标签", "车辆铭牌", "车架号标签")) and any(
        token in normalized for token in ("入库", "查库存", "库存", "有没有", "在不在")
    ):
        return False
    if any(token in normalized for token in ("怎么上传", "如何上传", "上传流程", "上传规则")):
        return False
    if any(token in normalized for token in ("能不能", "能否", "可以上传", "能上传", "可上传", "传什么", "什么格式", "大小限制")):
        return False
    return any(token in normalized for token in ("帮我", "替我", "这个", "附件", "文件", "照片", "图片", "财务记录", "往来对象", "客户资料"))


def _looks_like_business_domain_request(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    business_terms = (
        "电动车",
        "门店",
        "库存",
        "采购",
        "销售",
        "售后",
        "维修",
        "保养",
        "保修",
        "保险",
        "工单",
        "入库",
        "出库",
        "退货",
        "换货",
        "以旧换新",
        "旧车抵扣",
        "旧车置换",
        "客户",
        "供应商",
        "经销商",
        "检测人",
        "检测场",
        "财务",
        "账户",
        "收款",
        "付款",
        "应收",
        "应付",
        "欠款",
        "单据",
        "报表",
        "后台",
        "账号",
        "用户",
        "权限",
        "审计",
        "日志",
        "经营参数",
        "参数",
        "收支分类",
        "收入分类",
        "支出分类",
        "支付方式",
        "附件",
        "文件",
        "上传",
        "商品",
        "车型",
        "车架号",
        "上牌",
        "验车",
        "开单",
        "开一单",
    )
    return any(term in normalized for term in business_terms)


def _looks_like_contextual_vehicle_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "这辆车",
            "那辆车",
            "这台车",
            "那台车",
            "这些车",
            "那些车",
            "这几辆车",
            "那几辆车",
            "选中的车",
            "当前车辆",
            "这个车型",
            "那个车型",
            "这款车型",
            "那款车型",
            "这个车",
            "那个车",
            "这款车",
            "那款车",
            "这车",
            "那车",
        )
    )


def _looks_like_contextual_product_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "这个商品",
            "那个商品",
            "这款商品",
            "那款商品",
            "这件商品",
            "那件商品",
            "当前商品",
            "该商品",
            "这个车型",
            "那个车型",
            "这款车型",
            "那款车型",
            "这个车款",
            "那个车款",
            "这款车",
            "那款车",
            "这辆车",
            "那辆车",
            "这台车",
            "那台车",
            "这个车",
            "那个车",
            "这车",
            "那车",
            "这个配件",
            "那个配件",
            "这个零件",
            "那个零件",
            "这个电池",
            "那个电池",
            "这块电池",
            "那块电池",
            "它",
        )
    )


def _looks_like_contextual_sku_color_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "这个颜色",
            "那个颜色",
            "当前颜色",
            "选中颜色",
            "这个色",
            "当前色",
            "这个规格",
            "当前规格",
            "这个SKU",
            "当前SKU",
            "这个sku",
            "当前sku",
        )
    )


def _looks_like_contextual_color_group_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "这个颜色组",
            "这组颜色",
            "该颜色组",
            "当前颜色组",
            "这颜色组",
            "这个色组",
            "当前色组",
        )
    )


def _looks_like_contextual_counterparty_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "他",
            "她",
            "这个客户",
            "这位客户",
            "这个供应商",
            "这家供应商",
            "这个经销商",
            "这个检测人",
            "这个检测场",
            "这个往来对象",
            "这个人",
            "对方",
        )
    )


def _looks_like_contextual_document_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "这张单",
            "这张单据",
            "这个单",
            "这个单子",
            "这单",
            "它状态",
            "它怎么样",
            "这张怎么样",
        )
    )


def _looks_like_contextual_financial_record_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "这笔",
            "那笔",
            "这条流水",
            "这笔流水",
            "这笔账",
            "这条收支",
            "这个流水",
            "这条财务",
        )
    )


def _looks_like_contextual_account_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "这个账户",
            "这个资金账户",
            "这个收款账户",
            "这个付款账户",
            "这个微信账户",
            "这个银行卡账户",
            "该账户",
            "当前账户",
            "这账户",
        )
    )


def _looks_like_contextual_account_transaction_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if _looks_like_contextual_account_reference(message):
        return True
    return any(token in normalized for token in ("账户流水", "交易记录", "余额变动", "怎么进出", "钱怎么变"))


def _looks_like_contextual_warehouse_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "这个仓库",
            "这个库",
            "该仓库",
            "当前仓库",
            "这仓库",
            "这间仓库",
            "这个门店仓",
        )
    )


def _looks_like_contextual_admin_user_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "这个用户",
            "这个账号",
            "这个后台账号",
            "这个员工",
            "这名员工",
            "该用户",
            "该账号",
            "当前用户",
            "当前账号",
            "这用户",
            "这账号",
            "他",
            "她",
        )
    )


def _looks_like_contextual_platform_company_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "这家公司",
            "这个公司",
            "这个客户公司",
            "这家客户公司",
            "这个门店公司",
            "这家门店公司",
            "这个门店",
            "这家门店",
            "该公司",
            "当前公司",
            "该客户公司",
        )
    )


def _looks_like_contextual_audit_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if not any(
        token in normalized
        for token in (
            "谁",
            "审计",
            "日志",
            "记录",
            "操作过",
            "改过",
            "修改过",
            "更新过",
            "删过",
            "删除过",
            "创建过",
            "新增过",
            "确认过",
            "重置过",
            "处理过",
        )
    ):
        return False
    return any(
        predicate(message)
        for predicate in (
            _looks_like_contextual_admin_user_reference,
            _looks_like_contextual_platform_company_reference,
            _looks_like_contextual_product_reference,
            _looks_like_contextual_color_group_reference,
            _looks_like_contextual_warehouse_reference,
            _looks_like_contextual_account_reference,
            _looks_like_contextual_financial_record_reference,
            _looks_like_contextual_document_reference,
            _looks_like_contextual_document_draft_reference,
            _looks_like_contextual_counterparty_reference,
        )
    )


def _looks_like_contextual_knowledge_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "这个知识",
            "这条知识",
            "这篇知识",
            "这个规则",
            "这条规则",
            "这篇规则",
            "这个SOP",
            "这条SOP",
            "这个流程",
            "这条流程",
            "这条说明",
            "这个说明",
            "按这个规则",
            "按这条规则",
        )
    )


def _looks_like_contextual_document_draft_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if "草稿" in normalized and any(token in normalized for token in ("这张", "这个", "这单", "这份")):
        return True
    return any(
        token in normalized
        for token in (
            "这张草稿",
            "这个草稿",
            "这张草稿单",
            "这个草稿单",
            "这张单草稿",
            "这张单据草稿",
            "这张单",
            "这个单",
            "这单",
        )
    )


def _looks_like_contextual_stock_out_form_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if not any(token in normalized for token in ("保存", "存", "生成", "创建", "建", "起草")):
        return False
    if not any(token in normalized for token in ("草稿", "出库单", "销售单", "这单", "这个单", "这张单", "当前单")):
        return False
    return any(token in normalized for token in ("这单", "这个单", "这张单", "当前单", "当前页面", "页面", "表单", "草稿"))


def _looks_like_contextual_purchase_order_form_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if not any(token in normalized for token in ("保存", "存", "生成", "创建", "建", "起草")):
        return False
    if not any(
        token in normalized
        for token in ("草稿", "采购单", "采购下单", "订货单", "这单", "这个单", "这张单", "当前单")
    ):
        return False
    return any(
        token in normalized
        for token in (
            "采购",
            "订货",
            "进货",
            "下单",
            "厂家",
            "供应商",
            "这单",
            "这个单",
            "这张单",
            "当前单",
            "当前页面",
            "页面",
            "表单",
        )
    )


def _is_purchase_order_form_context(runtime_context: AssistantRuntimeContext) -> bool:
    page = runtime_context.page
    filters = page.filters if isinstance(page.filters, dict) else {}
    resource_type = str(page.resource_type or "").strip()
    return resource_type == "purchase_order_form" or "purchase_order_form_items" in filters


def _message_explicitly_mentions_non_purchase_order(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in ("销售", "出库", "入库", "到货", "收货", "退货", "换货", "客户")
    )


def _looks_like_contextual_purchase_return_form_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if not any(token in normalized for token in ("保存", "存", "生成", "创建", "建", "起草")):
        return False
    if not any(
        token in normalized
        for token in ("草稿", "采购退货单", "退货单", "这单", "这个单", "这张单", "当前单")
    ):
        return False
    return any(
        token in normalized
        for token in (
            "采购退货",
            "供应商退货",
            "退给供应商",
            "退回厂家",
            "退货",
            "这单",
            "这个单",
            "这张单",
            "当前单",
            "当前页面",
            "页面",
            "表单",
        )
    )


def _is_purchase_return_form_context(runtime_context: AssistantRuntimeContext) -> bool:
    page = runtime_context.page
    filters = page.filters if isinstance(page.filters, dict) else {}
    resource_type = str(page.resource_type or "").strip()
    return resource_type == "purchase_return_form" or "purchase_return_form_items" in filters


def _message_explicitly_mentions_non_purchase_return(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in ("销售", "客户退货", "出库", "入库", "到货", "收货", "采购下单", "订货", "进货", "换货")
    )


def _looks_like_contextual_purchase_exchange_form_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if not any(token in normalized for token in ("保存", "存", "生成", "创建", "建", "起草")):
        return False
    if not any(
        token in normalized
        for token in ("草稿", "采购换货单", "换货单", "这单", "这个单", "这张单", "当前单")
    ):
        return False
    return any(
        token in normalized
        for token in (
            "采购换货",
            "供应商换货",
            "换给供应商",
            "退回厂家",
            "换货",
            "这单",
            "这个单",
            "这张单",
            "当前单",
            "当前页面",
            "页面",
            "表单",
        )
    )


def _is_purchase_exchange_form_context(runtime_context: AssistantRuntimeContext) -> bool:
    page = runtime_context.page
    filters = page.filters if isinstance(page.filters, dict) else {}
    resource_type = str(page.resource_type or "").strip()
    return resource_type == "purchase_exchange_form" or "purchase_exchange_form_items" in filters


def _message_explicitly_mentions_non_purchase_exchange(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in ("销售", "客户换货", "客户", "出库", "入库", "到货", "收货", "退货", "采购下单", "订货", "进货")
    )


def _looks_like_contextual_sales_return_form_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if not any(token in normalized for token in ("保存", "存", "生成", "创建", "建", "起草")):
        return False
    if not any(
        token in normalized
        for token in ("草稿", "销售退货单", "退货单", "这单", "这个单", "这张单", "当前单")
    ):
        return False
    return any(
        token in normalized
        for token in (
            "销售退货",
            "客户退货",
            "退车",
            "退货",
            "这单",
            "这个单",
            "这张单",
            "当前单",
            "当前页面",
            "页面",
            "表单",
        )
    )


def _is_sales_return_form_context(runtime_context: AssistantRuntimeContext) -> bool:
    page = runtime_context.page
    filters = page.filters if isinstance(page.filters, dict) else {}
    resource_type = str(page.resource_type or "").strip()
    return resource_type == "sales_return_form" or "sales_return_form_items" in filters


def _message_explicitly_mentions_non_sales_return(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in ("采购", "供应商退货", "供应商", "出库", "入库", "到货", "收货", "换货", "开单", "卖给")
    )


def _looks_like_contextual_sales_exchange_form_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if not any(token in normalized for token in ("保存", "存", "生成", "创建", "建", "起草")):
        return False
    if not any(
        token in normalized
        for token in ("草稿", "销售换货单", "换货单", "这单", "这个单", "这张单", "当前单")
    ):
        return False
    return any(
        token in normalized
        for token in (
            "销售换货",
            "客户换货",
            "换车",
            "换货",
            "这单",
            "这个单",
            "这张单",
            "当前单",
            "当前页面",
            "页面",
            "表单",
        )
    )


def _is_sales_exchange_form_context(runtime_context: AssistantRuntimeContext) -> bool:
    page = runtime_context.page
    filters = page.filters if isinstance(page.filters, dict) else {}
    resource_type = str(page.resource_type or "").strip()
    return resource_type == "sales_exchange_form" or "sales_exchange_form_items" in filters


def _message_explicitly_mentions_non_sales_exchange(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "采购",
            "供应商",
            "采购换货",
            "供应商换货",
            "入库",
            "到货",
            "收货",
            "退货",
            "采购下单",
            "订货",
            "进货",
            "销售退货",
            "出库草稿",
            "销售出库草稿",
            "开单",
            "卖给",
        )
    )


def _looks_like_contextual_stock_in_form_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if not any(token in normalized for token in ("保存", "存", "生成", "创建", "建", "起草")):
        return False
    if not any(token in normalized for token in ("草稿", "入库单", "这单", "这个单", "这张单", "当前单")):
        return False
    return any(
        token in normalized
        for token in ("入库", "到货", "收货", "这单", "这个单", "这张单", "当前单", "当前页面", "页面", "表单")
    )


def _is_stock_in_form_context(runtime_context: AssistantRuntimeContext) -> bool:
    page = runtime_context.page
    filters = page.filters if isinstance(page.filters, dict) else {}
    resource_type = str(page.resource_type or "").strip()
    return resource_type == "stock_in_form" or "stock_in_form_items" in filters


def _message_explicitly_mentions_stock_out(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(token in normalized for token in ("销售", "出库", "开单", "卖给", "客户"))


def _looks_like_contextual_purchase_order_mark_inbound_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if not any(token in normalized for token in ("采购单", "采购下单", "订的车", "订货", "厂家", "这批货")):
        return False
    return any(
        token in normalized
        for token in ("到货", "到了", "已到货", "已入库", "标记", "设为", "改成已入库", "送来了", "收到了")
    )


def _has_vehicle_target_arguments(arguments: dict[str, Any]) -> bool:
    if str(arguments.get("frame_number") or "").strip():
        return True
    if str(arguments.get("query") or "").strip():
        return True
    frame_numbers = arguments.get("frame_numbers")
    if isinstance(frame_numbers, list):
        return any(str(item or "").strip() for item in frame_numbers)
    return False


def _has_inventory_transfer_target_arguments(arguments: dict[str, Any]) -> bool:
    if str(arguments.get("query") or "").strip():
        return True
    frame_numbers = arguments.get("frame_numbers")
    if isinstance(frame_numbers, list):
        return any(str(item or "").strip() for item in frame_numbers)
    return False


def _has_inventory_stocktake_target_arguments(arguments: dict[str, Any]) -> bool:
    if str(arguments.get("sku_id") or "").strip():
        return True
    if str(arguments.get("product_query") or "").strip():
        return True
    if str(arguments.get("query") or "").strip():
        return True
    return False


def _infer_counterparty_role_from_message(message: str) -> str | None:
    normalized = re.sub(r"\s+", "", message or "")
    role_tokens = (
        ("客户", "客户"),
        ("供应商", "供应商"),
        ("经销商", "经销商"),
        ("检测人", "检测人"),
        ("检测场", "检测场"),
    )
    for token, role in role_tokens:
        if token in normalized:
            return role
    return None


def _message_asks_counterparty_identity(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    return any(token in normalized for token in ("身份证", "证件", "身份资料"))


def _infer_audit_action_from_message(message: str) -> str | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None
    if any(token in normalized for token in ("重置过密码", "重置密码", "改过密码")):
        return "reset_password"
    if any(token in normalized for token in ("删过", "删除过", "删掉过")):
        return "delete"
    if any(token in normalized for token in ("创建过", "新增过", "添加过")):
        return "create"
    if any(token in normalized for token in ("确认过", "提交过")):
        return "confirm"
    if any(token in normalized for token in ("改过", "修改过", "更新过")):
        return "update"
    return None


def _has_profile_update_arguments(arguments: dict[str, Any]) -> bool:
    return any(str(arguments.get(key) or "").strip() for key in ("real_name", "phone", "company_name"))


def _is_profile_page_context(runtime_context: AssistantRuntimeContext) -> bool:
    page = runtime_context.page
    resource_type = str(page.resource_type or "").strip()
    path = str(page.current_path or "").strip().split("?", 1)[0]
    return resource_type in {"profile", "user_profile", "current_user"} or path in {"/profile", "/settings/profile"}


def _extract_contextual_profile_update_arguments(message: str) -> dict[str, str]:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return {}

    arguments: dict[str, str] = {}
    phone_match = re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", message)
    if phone_match and any(token in normalized for token in ("手机", "手机号", "电话", "联系方式", "号码")):
        arguments["phone"] = phone_match.group(0)

    company_name = _extract_contextual_profile_field_value(
        message,
        fields=("公司名称", "公司名", "门店名称", "门店名", "公司", "门店"),
    )
    if company_name:
        arguments["company_name"] = company_name

    if not any(token in normalized for token in ("公司", "门店")):
        real_name = _extract_contextual_profile_field_value(
            message,
            fields=("姓名", "名字", "名称"),
        )
        if real_name:
            arguments["real_name"] = real_name

    return arguments


def _extract_contextual_profile_field_value(message: str, *, fields: tuple[str, ...]) -> str | None:
    verbs = ("改成", "改为", "修改为", "更新为", "设为", "设置为", "叫")
    for field in fields:
        for verb in verbs:
            match = re.search(rf"{re.escape(field)}\s*{verb}\s*([^，,。；;！!？?\s]+)", message)
            if match:
                value = match.group(1).strip("：:，,。；;！!？?")
                return value[:80] if value else None
    return None


def _resolve_color_from_page_context(runtime_context: AssistantRuntimeContext) -> str | None:
    filters = runtime_context.page.filters if isinstance(runtime_context.page.filters, dict) else {}
    for key in (
        "color",
        "sku_color",
        "selected_color",
        "current_color",
        "stocktake_color",
        "vehicle_color",
    ):
        value = filters.get(key)
        if isinstance(value, str) and value.strip() and value.strip() != "全部":
            return value.strip()
    return None


def _resolve_stock_out_form_arguments_from_context(runtime_context: AssistantRuntimeContext) -> dict[str, Any] | None:
    page = runtime_context.page
    filters = page.filters if isinstance(page.filters, dict) else {}
    resource_type = str(page.resource_type or "").strip()
    if resource_type != "stock_out_form" and "stock_out_form_items" not in filters:
        return None

    arguments: dict[str, Any] = {}
    for key in ("outbound_type", "customer_name", "warehouse_name", "remark"):
        value = filters.get(key)
        if isinstance(value, str) and value.strip() and value.strip() != "全部":
            arguments[key] = value.strip()

    raw_items = filters.get("stock_out_form_items")
    items: list[dict[str, Any]] = []
    if isinstance(raw_items, list):
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                continue
            item: dict[str, Any] = {}
            for key in ("sku_id", "product_query", "color", "remark"):
                value = raw_item.get(key)
                if isinstance(value, str) and value.strip():
                    item[key] = value.strip()
            quantity = raw_item.get("quantity")
            if isinstance(quantity, int | float) and quantity > 0:
                item["quantity"] = quantity
            elif isinstance(quantity, str) and quantity.strip():
                item["quantity"] = quantity.strip()
            unit_price = raw_item.get("unit_price")
            if isinstance(unit_price, int | float):
                item["unit_price"] = unit_price
            elif isinstance(unit_price, str) and unit_price.strip():
                item["unit_price"] = unit_price.strip()
            frame_numbers = raw_item.get("frame_numbers")
            if isinstance(frame_numbers, list):
                item["frame_numbers"] = [str(frame).strip() for frame in frame_numbers if str(frame).strip()]
            if item:
                items.append(item)

    if items:
        arguments["items"] = items
    return arguments or None


def _resolve_purchase_order_form_arguments_from_context(runtime_context: AssistantRuntimeContext) -> dict[str, Any] | None:
    page = runtime_context.page
    filters = page.filters if isinstance(page.filters, dict) else {}
    resource_type = str(page.resource_type or "").strip()
    if resource_type != "purchase_order_form" and "purchase_order_form_items" not in filters:
        return None

    arguments: dict[str, Any] = {}
    for key in ("supplier_name", "remark"):
        value = filters.get(key)
        if isinstance(value, str) and value.strip() and value.strip() != "全部":
            arguments[key] = value.strip()

    raw_items = filters.get("purchase_order_form_items")
    items: list[dict[str, Any]] = []
    if isinstance(raw_items, list):
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                continue
            item: dict[str, Any] = {}
            for key in ("sku_id", "product_query", "color", "remark"):
                value = raw_item.get(key)
                if isinstance(value, str) and value.strip():
                    item[key] = value.strip()
            quantity = raw_item.get("quantity")
            if isinstance(quantity, int | float) and quantity > 0:
                item["quantity"] = quantity
            elif isinstance(quantity, str) and quantity.strip():
                item["quantity"] = quantity.strip()
            unit_cost = raw_item.get("unit_cost")
            if isinstance(unit_cost, int | float):
                item["unit_cost"] = unit_cost
            elif isinstance(unit_cost, str) and unit_cost.strip():
                item["unit_cost"] = unit_cost.strip()
            if item:
                items.append(item)

    if items:
        arguments["items"] = items
    return arguments or None


def _resolve_purchase_return_form_arguments_from_context(runtime_context: AssistantRuntimeContext) -> dict[str, Any] | None:
    page = runtime_context.page
    filters = page.filters if isinstance(page.filters, dict) else {}
    resource_type = str(page.resource_type or "").strip()
    if resource_type != "purchase_return_form" and "purchase_return_form_items" not in filters:
        return None

    arguments: dict[str, Any] = {}
    for key in ("supplier_name", "warehouse_name", "remark"):
        value = filters.get(key)
        if isinstance(value, str) and value.strip() and value.strip() != "全部":
            arguments[key] = value.strip()

    raw_items = filters.get("purchase_return_form_items")
    items: list[dict[str, Any]] = []
    if isinstance(raw_items, list):
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                continue
            item: dict[str, Any] = {}
            for key in ("sku_id", "product_query", "color", "remark"):
                value = raw_item.get(key)
                if isinstance(value, str) and value.strip():
                    item[key] = value.strip()
            quantity = raw_item.get("quantity")
            if isinstance(quantity, int | float) and quantity > 0:
                item["quantity"] = quantity
            elif isinstance(quantity, str) and quantity.strip():
                item["quantity"] = quantity.strip()
            unit_cost = raw_item.get("unit_cost")
            if isinstance(unit_cost, int | float):
                item["unit_cost"] = unit_cost
            elif isinstance(unit_cost, str) and unit_cost.strip():
                item["unit_cost"] = unit_cost.strip()
            frame_numbers = raw_item.get("frame_numbers")
            if isinstance(frame_numbers, list):
                item["frame_numbers"] = [str(frame).strip() for frame in frame_numbers if str(frame).strip()]
            if item:
                items.append(item)

    if items:
        arguments["items"] = items
    return arguments or None


def _resolve_purchase_exchange_form_arguments_from_context(runtime_context: AssistantRuntimeContext) -> dict[str, Any] | None:
    page = runtime_context.page
    filters = page.filters if isinstance(page.filters, dict) else {}
    resource_type = str(page.resource_type or "").strip()
    if resource_type != "purchase_exchange_form" and "purchase_exchange_form_items" not in filters:
        return None

    arguments: dict[str, Any] = {}
    for key in ("supplier_name", "warehouse_name", "remark"):
        value = filters.get(key)
        if isinstance(value, str) and value.strip() and value.strip() != "全部":
            arguments[key] = value.strip()

    raw_items = filters.get("purchase_exchange_form_items")
    items: list[dict[str, Any]] = []
    if isinstance(raw_items, list):
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                continue
            item: dict[str, Any] = {}
            for key in (
                "from_sku_id",
                "from_product_query",
                "from_color",
                "to_sku_id",
                "to_product_query",
                "to_color",
                "remark",
            ):
                value = raw_item.get(key)
                if isinstance(value, str) and value.strip():
                    item[key] = value.strip()
            quantity = raw_item.get("quantity")
            if isinstance(quantity, int | float) and quantity > 0:
                item["quantity"] = quantity
            elif isinstance(quantity, str) and quantity.strip():
                item["quantity"] = quantity.strip()
            difference_amount = raw_item.get("difference_amount")
            if isinstance(difference_amount, int | float):
                item["difference_amount"] = difference_amount
            elif isinstance(difference_amount, str) and difference_amount.strip():
                item["difference_amount"] = difference_amount.strip()
            if item:
                items.append(item)

    if items:
        arguments["items"] = items
    return arguments or None


def _resolve_sales_return_form_arguments_from_context(runtime_context: AssistantRuntimeContext) -> dict[str, Any] | None:
    page = runtime_context.page
    filters = page.filters if isinstance(page.filters, dict) else {}
    resource_type = str(page.resource_type or "").strip()
    if resource_type != "sales_return_form" and "sales_return_form_items" not in filters:
        return None

    arguments: dict[str, Any] = {}
    for key in ("business_type", "customer_name", "warehouse_name", "source_stock_out_order_no", "remark"):
        value = filters.get(key)
        if isinstance(value, str) and value.strip() and value.strip() != "全部":
            arguments[key] = value.strip()

    raw_items = filters.get("sales_return_form_items")
    items: list[dict[str, Any]] = []
    if isinstance(raw_items, list):
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                continue
            item: dict[str, Any] = {}
            for key in ("sku_id", "product_query", "color", "remark"):
                value = raw_item.get(key)
                if isinstance(value, str) and value.strip():
                    item[key] = value.strip()
            quantity = raw_item.get("quantity")
            if isinstance(quantity, int | float) and quantity > 0:
                item["quantity"] = quantity
            elif isinstance(quantity, str) and quantity.strip():
                item["quantity"] = quantity.strip()
            unit_price = raw_item.get("unit_price")
            if isinstance(unit_price, int | float):
                item["unit_price"] = unit_price
            elif isinstance(unit_price, str) and unit_price.strip():
                item["unit_price"] = unit_price.strip()
            frame_numbers = raw_item.get("frame_numbers")
            if isinstance(frame_numbers, list):
                item["frame_numbers"] = [str(frame).strip() for frame in frame_numbers if str(frame).strip()]
            if item:
                items.append(item)

    if items:
        arguments["items"] = items
    return arguments or None


def _resolve_sales_exchange_form_arguments_from_context(runtime_context: AssistantRuntimeContext) -> dict[str, Any] | None:
    page = runtime_context.page
    filters = page.filters if isinstance(page.filters, dict) else {}
    resource_type = str(page.resource_type or "").strip()
    if resource_type != "sales_exchange_form" and "sales_exchange_form_items" not in filters:
        return None

    arguments: dict[str, Any] = {}
    for key in (
        "business_type",
        "customer_name",
        "warehouse_name",
        "source_stock_out_order_id",
        "source_stock_out_order_no",
        "remark",
    ):
        value = filters.get(key)
        if isinstance(value, str) and value.strip() and value.strip() != "全部":
            arguments[key] = value.strip()

    raw_items = filters.get("sales_exchange_form_items")
    items: list[dict[str, Any]] = []
    if isinstance(raw_items, list):
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                continue
            item: dict[str, Any] = {}
            for key in (
                "from_sku_id",
                "from_product_query",
                "from_color",
                "to_sku_id",
                "to_product_query",
                "to_color",
                "remark",
            ):
                value = raw_item.get(key)
                if isinstance(value, str) and value.strip():
                    item[key] = value.strip()
            quantity = raw_item.get("quantity")
            if isinstance(quantity, int | float) and quantity > 0:
                item["quantity"] = quantity
            elif isinstance(quantity, str) and quantity.strip():
                item["quantity"] = quantity.strip()
            difference_amount = raw_item.get("difference_amount")
            if isinstance(difference_amount, int | float):
                item["difference_amount"] = difference_amount
            elif isinstance(difference_amount, str) and difference_amount.strip():
                item["difference_amount"] = difference_amount.strip()
            frame_numbers = raw_item.get("frame_numbers")
            if isinstance(frame_numbers, list):
                item["frame_numbers"] = [str(frame).strip() for frame in frame_numbers if str(frame).strip()]
            to_frame_numbers = raw_item.get("to_frame_numbers")
            if isinstance(to_frame_numbers, list):
                item["to_frame_numbers"] = [str(frame).strip() for frame in to_frame_numbers if str(frame).strip()]
            if item:
                items.append(item)

    if items:
        arguments["items"] = items
    return arguments or None


def _resolve_stock_in_form_arguments_from_context(runtime_context: AssistantRuntimeContext) -> dict[str, Any] | None:
    page = runtime_context.page
    filters = page.filters if isinstance(page.filters, dict) else {}
    resource_type = str(page.resource_type or "").strip()
    if resource_type != "stock_in_form" and "stock_in_form_items" not in filters:
        return None

    arguments: dict[str, Any] = {}
    for key in ("supplier_name", "warehouse_name"):
        value = filters.get(key)
        if isinstance(value, str) and value.strip() and value.strip() != "全部":
            arguments[key] = value.strip()

    raw_items = filters.get("stock_in_form_items")
    items: list[dict[str, Any]] = []
    if isinstance(raw_items, list):
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                continue
            item: dict[str, Any] = {}
            for key in ("sku_id", "product_query", "color"):
                value = raw_item.get(key)
                if isinstance(value, str) and value.strip():
                    item[key] = value.strip()
            quantity = raw_item.get("quantity")
            if isinstance(quantity, int | float) and quantity > 0:
                item["quantity"] = quantity
            elif isinstance(quantity, str) and quantity.strip():
                item["quantity"] = quantity.strip()
            unit_cost = raw_item.get("unit_cost")
            if isinstance(unit_cost, int | float):
                item["unit_cost"] = unit_cost
            elif isinstance(unit_cost, str) and unit_cost.strip():
                item["unit_cost"] = unit_cost.strip()
            frame_numbers = raw_item.get("frame_numbers")
            if isinstance(frame_numbers, list):
                item["frame_numbers"] = [str(frame).strip() for frame in frame_numbers if str(frame).strip()]
            if item:
                items.append(item)

    if items:
        arguments["items"] = items
    return arguments or None


def _resolve_file_upload_purpose_from_context(
    *,
    runtime_context: AssistantRuntimeContext,
    message: str,
) -> str | None:
    if not _looks_like_upload_policy_reference(message):
        return None

    page = runtime_context.page
    filters = page.filters if isinstance(page.filters, dict) else {}
    for key in ("upload_purpose", "uploadPurpose", "attachment_purpose", "attachmentPurpose"):
        purpose = _normalize_upload_purpose_label(filters.get(key))
        if purpose:
            return purpose

    resource_type = str(page.resource_type or "").strip()
    path = str(page.current_path or "").strip()
    normalized_path = path.split("?", 1)[0]

    if resource_type in {"financial_record", "finance_record", "financialRecord"} or normalized_path.startswith("/finance"):
        return "财务附件"
    if resource_type in {"counterparty", "partner", "inspection_task"} or normalized_path.startswith("/counterparties"):
        return "往来对象附件"
    if resource_type in {"product", "vehicle", "catalog_product", "vehicle_product"} or normalized_path.startswith("/inventory"):
        return "车辆图片"
    if resource_type in {"profile", "user_profile", "current_user"} or normalized_path in {"/profile", "/settings/profile"}:
        return "头像"
    if resource_type == "vehicle_unit" and any(token in re.sub(r"\s+", "", message or "") for token in ("客户", "车主", "身份证", "证件")):
        return "往来对象附件"
    return None


def _looks_like_upload_policy_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "上传",
            "能传",
            "可传",
            "传什么",
            "什么格式",
            "支持什么格式",
            "支持PDF",
            "支持pdf",
            "文件格式",
            "附件格式",
            "大小限制",
            "能不能传",
        )
    )


def _normalize_upload_purpose_label(value: Any) -> str | None:
    text = str(value or "").strip()
    if text in {"车辆图片", "头像", "财务附件", "往来对象附件"}:
        return text
    mapping = {
        "vehicle_image": "车辆图片",
        "profile_avatar": "头像",
        "financial_attachment": "财务附件",
        "counterparty_attachment": "往来对象附件",
    }
    return mapping.get(text)


def _resolve_dashboard_report_arguments_from_context(
    *,
    runtime_context: AssistantRuntimeContext,
    message: str,
) -> dict[str, str] | None:
    if not _is_dashboard_page_context(runtime_context):
        return None

    if _looks_like_dashboard_trend_reference(message):
        return {
            "mode": "trend",
            "trend_period": _infer_dashboard_trend_period_from_context(
                runtime_context=runtime_context,
                message=message,
            ),
        }

    if _looks_like_dashboard_overview_reference(message):
        return {"mode": "overview"}
    return None


def _is_dashboard_page_context(runtime_context: AssistantRuntimeContext) -> bool:
    page = runtime_context.page
    resource_type = str(page.resource_type or "").strip()
    path = str(page.current_path or "").strip().split("?", 1)[0]
    return resource_type in {"dashboard", "business_dashboard", "report", "business_report"} or path.startswith("/dashboard")


def _looks_like_dashboard_trend_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "趋势",
            "走势",
            "这张图",
            "这个图",
            "这张趋势图",
            "这个趋势图",
            "这个柱状图",
            "这张柱状图",
            "图怎么看",
            "曲线",
            "本周",
            "近7天",
            "近七天",
            "月度",
            "近6个月",
            "近六个月",
        )
    )


def _looks_like_dashboard_overview_reference(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "这里情况",
            "这里怎么样",
            "这个看板",
            "这个报表",
            "经营情况",
            "看一下这里",
            "当前页面",
            "页面情况",
        )
    )


def _infer_dashboard_trend_period_from_context(
    *,
    runtime_context: AssistantRuntimeContext,
    message: str,
) -> str:
    normalized = re.sub(r"\s+", "", message or "")
    if any(token in normalized for token in ("近7天", "近七天", "7天", "七天", "本周", "周趋势", "周走势")):
        return "week"
    if any(token in normalized for token in ("近6个月", "近六个月", "月度", "月趋势", "月走势")):
        return "month"

    filters = runtime_context.page.filters if isinstance(runtime_context.page.filters, dict) else {}
    for key in ("trend_view", "trendView", "trend_period", "trendPeriod"):
        value = str(filters.get(key) or "").strip()
        if value in {"week", "weekly", "本周", "近7天", "近七天"}:
            return "week"
        if value in {"month", "monthly", "月度", "近6个月", "近六个月"}:
            return "month"
    return "month"


def _resolve_knowledge_target_from_context(
    *,
    conversation_history: list[AssistantConversationTurn],
    runtime_context: AssistantRuntimeContext,
    message: str,
) -> dict[str, str] | None:
    if not _looks_like_contextual_knowledge_reference(message):
        return None

    page_target = _resolve_knowledge_target_from_page_context(runtime_context)
    if page_target:
        return page_target

    for turn in reversed(conversation_history):
        target = _find_single_knowledge_key_in_text(turn.content)
        if target:
            return {"key": target, "query": target}
    return None


def _resolve_knowledge_target_from_page_context(
    runtime_context: AssistantRuntimeContext,
) -> dict[str, str] | None:
    page = runtime_context.page
    if page.resource_type not in {"knowledge_article", "assistant_knowledge", "assistant_knowledge_article"}:
        return None

    filters = page.filters if isinstance(page.filters, dict) else {}
    key_value = _clean_knowledge_context_value(page.resource_id)
    if not key_value:
        for key in ("knowledge_key", "knowledgeKey", "article_key", "articleKey", "key"):
            key_value = _clean_knowledge_context_value(filters.get(key))
            if key_value:
                break

    query_value = None
    for key in ("title", "query", "q"):
        query_value = _clean_knowledge_context_value(filters.get(key))
        if query_value:
            break
    if not query_value:
        query_value = key_value
    if not key_value:
        key_value = query_value
    return {"key": key_value, "query": query_value} if key_value and query_value else None


def _clean_knowledge_context_value(value: Any) -> str | None:
    text = str(value or "").strip()
    if not text or text == "全部":
        return None
    return text[:80]


def _find_single_knowledge_key_in_text(text: str | None) -> str | None:
    matches = re.findall(r"key[：:]\s*([a-zA-Z0-9_\-\u4e00-\u9fff]{1,80})", text or "", flags=re.IGNORECASE)
    unique = list(dict.fromkeys(match.strip() for match in matches if match.strip()))
    return unique[0] if len(unique) == 1 else None


def _has_business_settings_update_arguments(arguments: dict[str, Any]) -> bool:
    if arguments.get("default_stock_warning") is not None:
        return True
    list_keys = (
        "finance_income_categories",
        "finance_expense_categories",
        "finance_payment_methods",
        "add_income_categories",
        "add_expense_categories",
        "add_payment_methods",
        "remove_income_categories",
        "remove_expense_categories",
        "remove_payment_methods",
    )
    return any(isinstance(arguments.get(key), list) and bool(arguments.get(key)) for key in list_keys)


def _resolve_business_settings_scope_from_context(
    *,
    conversation_history: list[AssistantConversationTurn],
    runtime_context: AssistantRuntimeContext,
) -> str | None:
    page = runtime_context.page
    if page.resource_type in {"business_settings", "company_settings", "settings"}:
        filters = page.filters if isinstance(page.filters, dict) else {}
        scope = _normalize_business_settings_context_scope(
            str(filters.get("scope") or filters.get("tab") or filters.get("section") or "")
        )
        if scope:
            return scope

    for turn in reversed(conversation_history):
        scope = _normalize_business_settings_context_scope(turn.content)
        if scope:
            return scope
    return None


def _infer_business_settings_scope_from_page_message(
    *,
    runtime_context: AssistantRuntimeContext,
    message: str,
) -> str | None:
    if runtime_context.page.resource_type not in {"business_settings", "company_settings", "settings"}:
        return None
    return _infer_business_settings_scope_from_message(message)


def _infer_business_settings_scope_from_message(message: str) -> str | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None
    if any(
        token in normalized
        for token in (
            "对公转账",
            "转账",
            "现金",
            "微信",
            "支付宝",
            "银行卡",
            "刷卡",
            "POS",
            "收款码",
            "付款码",
        )
    ):
        return "payment_methods"
    return None


def _normalize_business_settings_context_scope(value: str | None) -> str | None:
    normalized = re.sub(r"\s+", "", value or "")
    if not normalized:
        return None
    if any(token in normalized for token in ("支付方式", "收款方式", "付款方式")):
        return "payment_methods"
    if "库存预警" in normalized:
        return "stock_warning"
    has_income = "收入分类" in normalized
    has_expense = "支出分类" in normalized
    if has_income and not has_expense:
        return "income_categories"
    if has_expense and not has_income:
        return "expense_categories"
    return None


def _infer_contextual_settings_list_action(message: str) -> str | None:
    normalized = re.sub(r"\s+", "", message or "")
    if any(token in normalized for token in ("删除", "删掉", "移除", "去掉", "取消")):
        return "remove"
    if any(token in normalized for token in ("新增", "增加", "添加", "加一个", "加个", "加上", "加")):
        return "add"
    return None


def _extract_contextual_settings_list_item(message: str) -> str | None:
    text = re.sub(r"\s+", "", message or "")
    if not text:
        return None
    cleaned = re.sub(
        r"(帮我|帮忙|请|给|这个|当前|经营参数|支付方式|收款方式|付款方式|收入分类|支出分类|分类|方式|"
        r"新增|增加|添加|加一个|加个|加上|删除|删掉|移除|去掉|取消|一个|一种|一项|吧|一下)",
        "",
        text,
    )
    cleaned = cleaned.strip(" ，,。；;、：:")
    if not cleaned or len(cleaned) > 30:
        return None
    return cleaned


def _extract_contextual_business_settings_number(message: str) -> int | None:
    match = re.search(r"\d{1,3}", message or "")
    return int(match.group(0)) if match else None


def _extract_contextual_stock_out_quantity(message: str) -> int | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None

    digit_match = re.search(r"(\d{1,3})(?:辆|台)", normalized)
    if digit_match:
        quantity = int(digit_match.group(1))
        return quantity if quantity > 0 else None

    chinese_match = re.search(r"([一二两三四五六七八九十])(?:辆|台)", normalized)
    if chinese_match:
        return _parse_simple_chinese_quantity(chinese_match.group(1))

    if any(token in normalized for token in ("开一单", "一单", "这辆车", "那辆车", "这台车", "那台车")):
        return 1
    return None


def _extract_contextual_unit_price(message: str) -> float | None:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return None

    price_match = re.search(r"(?:售价|价格|单价|卖价)(?:是|为|按|到|成|:|：)?(\d{2,7}(?:\.\d{1,2})?)", normalized)
    if not price_match:
        price_match = re.search(r"(\d{2,7}(?:\.\d{1,2})?)(?:元)?(?:售价|价格|单价|卖价)", normalized)
    if not price_match:
        return None
    price = float(price_match.group(1))
    return price if price >= 0 else None


def _parse_simple_chinese_quantity(value: str) -> int | None:
    mapping = {
        "一": 1,
        "二": 2,
        "两": 2,
        "三": 3,
        "四": 4,
        "五": 5,
        "六": 6,
        "七": 7,
        "八": 8,
        "九": 9,
        "十": 10,
    }
    return mapping.get(value)


def _find_single_product_mention_in_text(
    text: str | None,
    products: list[tuple[str, str, str, str, str]],
) -> ProductContextTarget | None:
    normalized_text = _normalize_context_match_text(text)
    if not normalized_text:
        return None
    matches: list[ProductContextTarget] = []
    for model_name, brand, product_type, compatible_model, battery_spec in products:
        target = ProductContextTarget(query=model_name, product_type=product_type or "全部")
        terms = (
            model_name,
            f"{brand}{model_name}",
            compatible_model if product_type == "配件" else "",
            f"{brand}{compatible_model}" if product_type == "配件" else "",
            battery_spec if product_type == "电池" else "",
            f"{brand}{battery_spec}" if product_type == "电池" else "",
        )
        if any(
            normalized_term and normalized_term in normalized_text
            for normalized_term in (_normalize_context_match_text(term) for term in terms)
        ):
            matches.append(target)

    unique: dict[tuple[str, str], ProductContextTarget] = {}
    for target in matches:
        unique.setdefault((target.query, target.product_type), target)
    return next(iter(unique.values())) if len(unique) == 1 else None


def _find_single_color_group_mention_in_text(
    text: str | None,
    groups: list[tuple[str, str]],
) -> ColorGroupContextTarget | None:
    normalized_text = _normalize_context_match_text(text)
    if not normalized_text:
        return None
    matches: list[ColorGroupContextTarget] = []
    for name, brand in groups:
        normalized_name = _normalize_context_match_text(name)
        normalized_full_name = _normalize_context_match_text(f"{brand}{name}")
        if normalized_full_name and normalized_full_name in normalized_text:
            matches.append(ColorGroupContextTarget(query=name, lookup_brand=brand or None))
            continue
        if normalized_name and normalized_name in normalized_text:
            matches.append(ColorGroupContextTarget(query=name, lookup_brand=brand or None))

    unique: dict[tuple[str, str | None], ColorGroupContextTarget] = {}
    for target in matches:
        unique.setdefault((target.query, target.lookup_brand), target)
    return next(iter(unique.values())) if len(unique) == 1 else None


def _find_vehicle_mention_in_text(text: str, vehicles: list[tuple[str, str]]) -> str | None:
    normalized_text = _normalize_context_match_text(text)
    if not normalized_text:
        return None
    candidates: list[tuple[int, str]] = []
    for model_name, brand in vehicles:
        normalized_model = _normalize_context_match_text(model_name)
        if normalized_model and normalized_model in normalized_text:
            candidates.append((len(normalized_model), model_name))
            continue
        normalized_full_name = _normalize_context_match_text(f"{brand}{model_name}")
        if normalized_full_name and normalized_full_name in normalized_text:
            candidates.append((len(normalized_full_name), model_name))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def _find_counterparty_mention_in_text(text: str, counterparties: list[tuple[str, str]]) -> str | None:
    normalized_text = _normalize_context_match_text(text)
    if not normalized_text:
        return None
    candidates: list[tuple[int, str]] = []
    for name, contact_name in counterparties:
        normalized_name = _normalize_context_match_text(name)
        if normalized_name and normalized_name in normalized_text:
            candidates.append((len(normalized_name), name))
            continue
        normalized_contact = _normalize_context_match_text(contact_name)
        if normalized_contact and normalized_contact in normalized_text:
            candidates.append((len(normalized_contact), name))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def _extract_uuid(value: str | None) -> uuid.UUID | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        return uuid.UUID(text)
    except ValueError:
        return None


def _business_order_models_for_resource(resource_type: str | None) -> tuple[type[Any], ...]:
    normalized = (resource_type or "").strip().lower()
    purchase_models = (
        PurchaseOrder,
        StockInOrder,
        PurchaseReturnOrder,
        PurchaseExchangeOrder,
    )
    sales_models = (
        StockOutOrder,
        SalesReturnOrder,
        SalesExchangeOrder,
    )
    if normalized in {"purchase_order", "purchase_order_document"}:
        return (PurchaseOrder,)
    if normalized in {"stock_in_order", "stock_in", "inbound_order"}:
        return (StockInOrder,)
    if normalized in {"purchase_return_order", "purchase_return"}:
        return (PurchaseReturnOrder,)
    if normalized in {"purchase_exchange_order", "purchase_exchange"}:
        return (PurchaseExchangeOrder,)
    if normalized in {"stock_out_order", "stock_out", "sales_out_order"}:
        return (StockOutOrder,)
    if normalized in {"sales_return_order", "sales_return"}:
        return (SalesReturnOrder,)
    if normalized in {"sales_exchange_order", "sales_exchange"}:
        return (SalesExchangeOrder,)
    if "purchase" in normalized:
        return purchase_models
    if "sales" in normalized or "stock_out" in normalized or "wholesale" in normalized:
        return sales_models
    return (*purchase_models, *sales_models)


def _extract_business_order_no(value: str | None) -> str | None:
    match = re.search(r"(?:CGXD|CGTH|CGHH|XSTH|XSHH|RK|CK|CG|CW)\d{6,}", value or "", flags=re.IGNORECASE)
    return match.group(0).upper() if match else None


def _find_single_business_order_no(text: str | None) -> str | None:
    matches = re.findall(r"(?:CGXD|CGTH|CGHH|XSTH|XSHH|RK|CK|CG|CW)\d{6,}", text or "", flags=re.IGNORECASE)
    unique = list(dict.fromkeys(match.upper() for match in matches))
    return unique[0] if len(unique) == 1 else None


def _extract_financial_record_no(value: str | None) -> str | None:
    match = re.search(r"JY\d{6,}", value or "", flags=re.IGNORECASE)
    return match.group(0).upper() if match else None


def _find_single_financial_record_no(text: str | None) -> str | None:
    matches = re.findall(r"JY\d{6,}", text or "", flags=re.IGNORECASE)
    unique = list(dict.fromkeys(match.upper() for match in matches))
    return unique[0] if len(unique) == 1 else None


def _find_single_account_mention_in_text(text: str | None, account_names: list[str]) -> str | None:
    normalized_text = _normalize_context_match_text(text)
    if not normalized_text:
        return None
    matches = [
        name
        for name in account_names
        if _normalize_context_match_text(name) and _normalize_context_match_text(name) in normalized_text
    ]
    unique = list(dict.fromkeys(matches))
    return unique[0] if len(unique) == 1 else None


def _find_single_warehouse_mention_in_text(text: str | None, warehouse_names: list[str]) -> str | None:
    normalized_text = _normalize_context_match_text(text)
    if not normalized_text:
        return None
    matches = [
        name
        for name in warehouse_names
        if _normalize_context_match_text(name) and _normalize_context_match_text(name) in normalized_text
    ]
    unique = list(dict.fromkeys(matches))
    return unique[0] if len(unique) == 1 else None


def _find_single_admin_user_mention_in_text(
    text: str | None,
    users: list[tuple[str, str, str]],
) -> str | None:
    normalized_text = _normalize_context_match_text(text)
    if not normalized_text:
        return None
    matches: list[str] = []
    for username, real_name, phone in users:
        terms = (username, real_name, phone, f"{real_name}{username}")
        if any(
            normalized_term and normalized_term in normalized_text
            for normalized_term in (_normalize_context_match_text(term) for term in terms)
        ):
            matches.append(username)
    unique = list(dict.fromkeys(matches))
    return unique[0] if len(unique) == 1 else None


def _find_single_platform_company_mention_in_text(
    text: str | None,
    companies: list[tuple[str, str, str, str]],
) -> str | None:
    normalized_text = _normalize_context_match_text(text)
    if not normalized_text:
        return None
    matches: list[str] = []
    for company_name, username, real_name, phone in companies:
        query = company_name or username
        terms = (
            company_name,
            username,
            real_name,
            phone,
            f"{company_name}{username}",
            f"{company_name}{real_name}",
        )
        if any(
            normalized_term and normalized_term in normalized_text
            for normalized_term in (_normalize_context_match_text(term) for term in terms)
        ):
            matches.append(query)
    unique = list(dict.fromkeys(matches))
    return unique[0] if len(unique) == 1 else None


def _extract_frame_number(value: str | None) -> str | None:
    match = re.search(r"\b(?=[A-Z0-9]*[A-Z])(?=[A-Z0-9]*\d)[A-Z0-9]{10,30}\b", value or "", flags=re.IGNORECASE)
    return match.group(0).upper() if match else None


def _extract_frame_numbers(value: str | None) -> list[str]:
    matches = re.findall(
        r"\b(?=[A-Z0-9]*[A-Z])(?=[A-Z0-9]*\d)[A-Z0-9]{10,30}\b",
        value or "",
        flags=re.IGNORECASE,
    )
    return list(dict.fromkeys(match.upper() for match in matches))


def _find_single_frame_number(text: str | None) -> str | None:
    unique = _extract_frame_numbers(text)
    return unique[0] if len(unique) == 1 else None


def _normalize_context_match_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"[^0-9A-Z\u4E00-\u9FFF]", "", value.upper())


def _normalize_context_product_type(value: Any) -> str | None:
    text = str(value or "").strip()
    return text if text in {"全部", "整车", "电池", "配件"} else None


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


def _format_active_task_context(active_task_context: Any | None) -> str:
    if active_task_context is None:
        return "无"
    payload = getattr(active_task_context, "payload", None)
    compact_payload = payload if isinstance(payload, dict) else {}
    return json.dumps(
        {
            "task_type": getattr(active_task_context, "task_type", None),
            "status": getattr(active_task_context, "status", None),
            "payload": compact_payload,
        },
        ensure_ascii=False,
        default=str,
    )


def _resume_pending_tool_decision(
    *,
    active_task_context: Any,
    decision: MainAgentDecision,
) -> MainAgentDecision:
    if active_task_context is None:
        return decision
    task_type = str(getattr(active_task_context, "task_type", "") or "")
    if task_type not in RESUMABLE_TOOL_INTENTS:
        return decision
    if getattr(active_task_context, "status", None) != "waiting_for_fields":
        return decision
    if decision.intent != task_type:
        return decision

    payload = getattr(active_task_context, "payload", None)
    previous_arguments = payload.get("arguments") if isinstance(payload, dict) and isinstance(payload.get("arguments"), dict) else {}
    merged_arguments = _merge_tool_arguments(previous_arguments, decision.arguments)
    intent = task_type
    return MainAgentDecision(
        intent=intent,
        summary="继续补全上一次未完成的任务。",
        model=decision.model,
        tool_name=_tool_name_for_intent(intent),
        arguments=merged_arguments,
    )


def _should_clear_active_task_for_new_decision(
    *,
    active_task_context: Any | None,
    decision: MainAgentDecision,
) -> bool:
    if not _active_context_can_be_canceled(active_task_context):
        return False
    task_type = str(getattr(active_task_context, "task_type", "") or "")
    if not task_type or decision.intent == task_type:
        return False
    return decision.intent not in NO_TOOL_INTENTS


def _build_active_stock_in_resume_decision(
    *,
    active_task_context: Any | None,
    message: str,
    has_images: bool,
) -> MainAgentDecision | None:
    if active_task_context is None:
        return None
    task_type = str(getattr(active_task_context, "task_type", "") or "")
    if task_type != "stock_in":
        return None
    status = str(getattr(active_task_context, "status", "") or "")
    if status not in {
        "waiting_for_vehicle_info",
        "waiting_for_supplier",
        "waiting_for_unit_cost",
        "waiting_for_confirmation",
    }:
        return None
    if _looks_like_cancel_message(message):
        return None
    if has_images:
        return MainAgentDecision(
            intent="stock_in",
            summary="继续处理上一次入库任务。",
            model=None,
            tool_name="stock_in_auto",
            arguments={"mode": "auto_stock_in"},
        )
    if _looks_like_greeting_or_smalltalk(message):
        return None
    if status == "waiting_for_confirmation":
        return None
    should_resume = False
    if status == "waiting_for_vehicle_info":
        should_resume = _looks_like_stock_in_vehicle_info_reply(message)
    elif status == "waiting_for_supplier":
        should_resume = _looks_like_stock_in_supplier_reply(message)
    elif status == "waiting_for_unit_cost":
        should_resume = _looks_like_stock_in_unit_cost_reply(message)
    if not should_resume and not _looks_like_task_clarification_reply(message):
        return None
    return MainAgentDecision(
        intent="stock_in",
        summary="用户正在补充上一次拍照入库任务的信息。",
        model=None,
        tool_name="stock_in_auto",
        arguments={"mode": "auto_stock_in"},
    )


def _build_pending_confirmation_decision(
    *,
    active_task_context: Any | None,
    message: str,
) -> MainAgentDecision | None:
    if not _active_context_waits_for_confirmation(active_task_context):
        return None
    if not _looks_like_confirmation_message(message):
        return None
    payload = getattr(active_task_context, "payload", None)
    if not isinstance(payload, dict):
        return None
    tool_name = _coerce_optional_string(payload.get("tool_name"))
    arguments = payload.get("arguments") if isinstance(payload.get("arguments"), dict) else {}
    task_type = str(getattr(active_task_context, "task_type", "") or "")
    if task_type not in RESUMABLE_TOOL_INTENTS:
        return None
    expected_tool_name = _tool_name_for_intent(task_type)
    if not expected_tool_name or tool_name != expected_tool_name:
        return None
    return MainAgentDecision(
        intent=task_type,
        summary="用户已确认执行上一次待确认操作。",
        model=None,
        tool_name=tool_name,
        arguments=arguments,
    )


def _is_active_task_cancel(*, active_task_context: Any | None, message: str) -> bool:
    return _active_context_can_be_canceled(active_task_context) and _looks_like_cancel_message(message)


def _active_context_can_be_canceled(active_task_context: Any | None) -> bool:
    return active_task_context is not None and getattr(active_task_context, "status", None) in {
        "waiting_for_confirmation",
        "waiting_for_fields",
        "waiting_for_vehicle_info",
        "waiting_for_supplier",
        "waiting_for_unit_cost",
    }


def _format_active_task_cancel_message(active_task_context: Any | None) -> str:
    if _active_context_waits_for_confirmation(active_task_context):
        return "已取消上一次待确认的操作。"
    return "已取消上一次未完成的操作。"


def _active_context_waits_for_confirmation(active_task_context: Any | None) -> bool:
    return active_task_context is not None and getattr(active_task_context, "status", None) == "waiting_for_confirmation"


def _looks_like_confirmation_message(message: str) -> bool:
    normalized = re.sub(r"[\s，,。.!！?？]", "", message or "")
    if not normalized or _has_cancel_semantics(normalized):
        return False
    if normalized in {
        "确认",
        "确定",
        "可以",
        "可以了",
        "好",
        "好的",
        "好嘞",
        "好吧",
        "行",
        "行的",
        "行吧",
        "执行",
        "提交",
        "确认执行",
        "确定执行",
        "是的",
        "对",
        "没问题",
        "继续",
        "继续吧",
        "确认创建",
        "确认生成",
        "确认提交",
        "就这样",
        "按这个来",
        "按这个执行",
    }:
        return True
    confirmation_terms = ("确认", "确定", "可以", "好", "行", "没问题", "对")
    action_terms = ("提交", "执行", "创建", "生成", "保存")
    return len(normalized) <= 30 and any(term in normalized for term in confirmation_terms) and any(
        term in normalized for term in action_terms
    )


def _looks_like_cancel_message(message: str) -> bool:
    normalized = re.sub(r"[\s，,。.!！?？]", "", message or "")
    if not normalized:
        return False
    if normalized in {
        "取消",
        "取消吧",
        "不用",
        "不用了",
        "别执行",
        "不要执行",
        "先不要",
        "停止",
        "算了",
        "算了吧",
        "不要了",
        "不弄了",
        "先不弄了",
        "先别弄了",
        "先不做了",
        "先别提交",
        "别提交",
        "不要提交",
        "不用提交",
        "暂时不提交",
        "暂时别执行",
    }:
        return True
    action_terms = ("提交", "执行", "创建", "生成", "保存", "弄", "做")
    return len(normalized) <= 30 and _has_cancel_semantics(normalized) and any(
        term in normalized for term in action_terms
    )


def _has_cancel_semantics(normalized_message: str) -> bool:
    return any(
        token in normalized_message
        for token in ("取消", "别", "不要", "不用", "先不", "暂时不", "暂时别", "算了")
    )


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


def _looks_like_greeting_or_smalltalk(message: str) -> bool:
    normalized = re.sub(r"[\s，,。.!！?？]", "", message or "")
    return normalized in {
        "你好",
        "您好",
        "在吗",
        "谢谢",
        "感谢",
        "辛苦了",
        "你是谁",
    }


def _looks_like_task_clarification_reply(message: str) -> bool:
    normalized = re.sub(r"[\s，,。.!！]", "", message or "")
    return normalized in {"?", "？", "啥", "什么", "什么意思", "怎么填", "填什么", "要填什么"}


def _looks_like_stock_in_vehicle_info_reply(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    return any(
        token in normalized
        for token in (
            "品牌",
            "车型",
            "型号",
            "颜色",
            "三轮",
            "两轮",
            "电摩",
            "电自",
            "三开",
            "休闲",
            "半棚",
            "全棚",
            "供应商",
            "厂家",
            "进价",
            "成本",
            "单价",
        )
    )


def _looks_like_stock_in_supplier_reply(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if any(token in normalized for token in ("供应商", "厂家", "供货", "经销商")):
        return True
    return 2 <= len(normalized) <= 80 and not _looks_like_greeting_or_smalltalk(normalized)


def _looks_like_stock_in_unit_cost_reply(message: str) -> bool:
    normalized = re.sub(r"\s+", "", message or "")
    if not normalized:
        return False
    if any(token in normalized for token in ("进价", "成本", "单价", "价格", "元")):
        return True
    return bool(re.search(r"\d+(?:\.\d+)?", normalized))


def _tool_result_waits_for_fields(message: str) -> bool:
    return bool(message.startswith("还不能") and re.search(r"(缺少|无法确认)", message))


def _coerce_intent(value: Any) -> AssistantIntent:
    if value in {
        "stock_in",
        "inventory_query",
        "inventory_unit_transfer",
        "inventory_stocktake",
        "finance_query",
        "finance_detail_query",
        "business_overview",
        "product_query",
        "product_brand_query",
        "knowledge_query",
        "knowledge_create",
        "knowledge_delete",
        "risk_boundary",
        "product_create",
        "product_update",
        "product_delete",
        "vehicle_type_order_query",
        "vehicle_type_order_update",
        "color_group_query",
        "color_group_create",
        "color_group_update",
        "color_group_delete",
        "warehouse_query",
        "warehouse_create",
        "warehouse_update",
        "warehouse_delete",
        "purchase_detail_query",
        "sales_detail_query",
        "inventory_risk_query",
        "vehicle_status_query",
        "vehicle_inspection_pending_query",
        "vehicle_inspection_task_query",
        "vehicle_inspection_task_create",
        "vehicle_inspection_cancel",
        "vehicle_inspection_result_update",
        "vehicle_inspection_result_revert",
        "vehicle_owner_bind",
        "vehicle_plate_query",
        "vehicle_plate_update",
        "vehicle_plate_schedule_update",
        "vehicle_plate_revert",
        "document_list_query",
        "document_status_query",
        "document_draft_delete",
        "counterparty_query",
        "counterparty_create",
        "counterparty_update",
        "counterparty_delete",
        "receivable_payable_query",
        "financial_statement_query",
        "financial_record_create",
        "financial_record_update",
        "financial_record_delete",
        "financial_record_pay",
        "account_query",
        "account_transaction_query",
        "account_create",
        "account_update",
        "account_adjust",
        "todo_query",
        "profile_query",
        "profile_update",
        "profile_password_update",
        "admin_user_query",
        "admin_user_create",
        "admin_user_update",
        "admin_user_password_reset",
        "admin_user_permission_update",
        "platform_company_query",
        "platform_company_create",
        "platform_company_update",
        "platform_company_admin_password_reset",
        "navigation_order_query",
        "navigation_order_update",
        "audit_log_query",
        "business_settings_query",
        "business_settings_update",
        "purchase_order_draft",
        "purchase_order_draft_update",
        "purchase_order_confirm",
        "stock_in_draft",
        "stock_in_draft_update",
        "stock_in_confirm",
        "purchase_order_mark_inbound",
        "purchase_return_draft",
        "purchase_return_draft_update",
        "purchase_return_confirm",
        "purchase_exchange_draft",
        "purchase_exchange_draft_update",
        "purchase_exchange_confirm",
        "sales_return_draft",
        "sales_return_draft_update",
        "sales_return_confirm",
        "sales_exchange_draft",
        "sales_exchange_draft_update",
        "sales_exchange_confirm",
        "stock_out_draft",
        "stock_out_draft_update",
        "stock_out_confirm",
        "capability_help",
        "general_chat",
        "unknown",
    }:
        return value
    return "unknown"


def _coerce_arguments(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    return {str(key): item for key, item in value.items() if isinstance(key, str)}


def _build_main_agent_decision_from_payload(payload: dict[str, Any], *, model: str | None) -> MainAgentDecision:
    if not payload:
        raise MainAgentDecisionContractError("main agent returned empty or invalid JSON")
    raw_intent = payload.get("intent")
    if raw_intent not in ALLOWED_ASSISTANT_INTENTS:
        raise MainAgentDecisionContractError(f"invalid main agent intent: {raw_intent!r}")
    intent = _coerce_intent(raw_intent)
    raw_arguments = payload.get("arguments")
    if raw_arguments is None:
        raw_arguments = {}
    if not isinstance(raw_arguments, dict):
        raise MainAgentDecisionContractError("main agent arguments must be an object")
    raw_tool_name = payload.get("tool_name")
    tool_name = _coerce_optional_string(raw_tool_name)
    decision = MainAgentDecision(
        intent=intent,
        summary=_coerce_optional_string(payload.get("summary")) or "主 Agent 已完成意图判断",
        model=model,
        tool_name=tool_name,
        arguments=_coerce_arguments(raw_arguments),
    )
    _ensure_decision_contract(decision)
    return decision


def _ensure_decision_contract(decision: MainAgentDecision) -> None:
    if decision.intent in NO_TOOL_INTENTS:
        if decision.tool_name is not None:
            raise MainAgentDecisionContractError(
                f"intent {decision.intent} must not include tool {decision.tool_name}"
            )
        return

    expected_tool_name = _tool_name_for_intent(decision.intent)
    if expected_tool_name is None:
        raise MainAgentDecisionContractError(f"intent {decision.intent} has no executable tool")
    if decision.tool_name != expected_tool_name:
        raise MainAgentDecisionContractError(
            f"intent {decision.intent} expects tool {expected_tool_name}, got {decision.tool_name}"
        )
    if not isinstance(decision.arguments, dict):
        raise MainAgentDecisionContractError("main agent arguments must be an object")


def _tool_name_for_intent(intent: AssistantIntent) -> str | None:
    if intent == "stock_in":
        return "stock_in_auto"
    if intent == "inventory_query":
        return "vehicle_inventory_lookup"
    if intent == "inventory_unit_transfer":
        return "inventory_unit_transfer"
    if intent == "inventory_stocktake":
        return "inventory_stocktake"
    if intent == "finance_query":
        return "financial_summary_lookup"
    if intent == "finance_detail_query":
        return "finance_detail_lookup"
    if intent == "business_overview":
        return "business_overview_lookup"
    if intent == "product_query":
        return "product_info_lookup"
    if intent == "product_brand_query":
        return "product_brand_lookup"
    if intent == "knowledge_query":
        return "knowledge_base_lookup"
    if intent == "knowledge_create":
        return "knowledge_article_create"
    if intent == "knowledge_delete":
        return "knowledge_article_delete"
    if intent == "file_upload_policy_query":
        return "file_upload_policy_lookup"
    if intent == "risk_boundary":
        return "risk_boundary_guard"
    if intent == "product_create":
        return "product_create"
    if intent == "product_update":
        return "product_update"
    if intent == "product_delete":
        return "product_delete"
    if intent == "vehicle_type_order_query":
        return "vehicle_type_order_lookup"
    if intent == "vehicle_type_order_update":
        return "vehicle_type_order_update"
    if intent == "color_group_query":
        return "color_group_lookup"
    if intent == "color_group_create":
        return "color_group_create"
    if intent == "color_group_update":
        return "color_group_update"
    if intent == "color_group_delete":
        return "color_group_delete"
    if intent == "warehouse_query":
        return "warehouse_lookup"
    if intent == "warehouse_create":
        return "warehouse_create"
    if intent == "warehouse_update":
        return "warehouse_update"
    if intent == "warehouse_delete":
        return "warehouse_delete"
    if intent == "purchase_detail_query":
        return "purchase_detail_lookup"
    if intent == "sales_detail_query":
        return "sales_detail_lookup"
    if intent == "inventory_risk_query":
        return "inventory_risk_lookup"
    if intent == "vehicle_status_query":
        return "vehicle_status_lookup"
    if intent == "vehicle_inspection_pending_query":
        return "vehicle_inspection_pending_lookup"
    if intent == "vehicle_inspection_task_query":
        return "vehicle_inspection_task_lookup"
    if intent == "vehicle_inspection_task_create":
        return "vehicle_inspection_task_create"
    if intent == "vehicle_inspection_cancel":
        return "vehicle_inspection_cancel"
    if intent == "vehicle_inspection_result_update":
        return "vehicle_inspection_result_update"
    if intent == "vehicle_inspection_result_revert":
        return "vehicle_inspection_result_revert"
    if intent == "vehicle_owner_bind":
        return "vehicle_owner_bind"
    if intent == "vehicle_plate_query":
        return "vehicle_plate_lookup"
    if intent == "vehicle_plate_update":
        return "vehicle_plate_update"
    if intent == "vehicle_plate_schedule_update":
        return "vehicle_plate_schedule_update"
    if intent == "vehicle_plate_revert":
        return "vehicle_plate_revert"
    if intent == "document_list_query":
        return "document_list_lookup"
    if intent == "document_status_query":
        return "document_status_lookup"
    if intent == "document_draft_delete":
        return "document_draft_delete"
    if intent == "counterparty_query":
        return "counterparty_lookup"
    if intent == "counterparty_create":
        return "counterparty_create"
    if intent == "counterparty_update":
        return "counterparty_update"
    if intent == "counterparty_delete":
        return "counterparty_delete"
    if intent == "receivable_payable_query":
        return "receivable_payable_lookup"
    if intent == "financial_statement_query":
        return "financial_statement_lookup"
    if intent == "financial_record_create":
        return "financial_record_create"
    if intent == "financial_record_update":
        return "financial_record_update"
    if intent == "financial_record_delete":
        return "financial_record_delete"
    if intent == "financial_record_pay":
        return "financial_record_pay"
    if intent == "account_query":
        return "account_lookup"
    if intent == "account_transaction_query":
        return "account_transaction_lookup"
    if intent == "account_create":
        return "account_create"
    if intent == "account_update":
        return "account_update"
    if intent == "account_adjust":
        return "account_adjust"
    if intent == "todo_query":
        return "todo_lookup"
    if intent == "profile_query":
        return "profile_lookup"
    if intent == "profile_update":
        return "profile_update"
    if intent == "profile_password_update":
        return "profile_password_update"
    if intent == "admin_user_query":
        return "admin_user_lookup"
    if intent == "admin_user_create":
        return "admin_user_create"
    if intent == "admin_user_update":
        return "admin_user_update"
    if intent == "admin_user_password_reset":
        return "admin_user_password_reset"
    if intent == "admin_user_permission_update":
        return "admin_user_permission_update"
    if intent == "platform_company_query":
        return "platform_company_lookup"
    if intent == "platform_company_create":
        return "platform_company_create"
    if intent == "platform_company_update":
        return "platform_company_update"
    if intent == "platform_company_admin_password_reset":
        return "platform_company_admin_password_reset"
    if intent == "navigation_order_query":
        return "navigation_order_lookup"
    if intent == "navigation_order_update":
        return "navigation_order_update"
    if intent == "audit_log_query":
        return "audit_log_lookup"
    if intent == "business_settings_query":
        return "business_settings_lookup"
    if intent == "business_settings_update":
        return "business_settings_update"
    if intent == "purchase_order_draft":
        return "purchase_order_draft_create"
    if intent == "purchase_order_draft_update":
        return "purchase_order_draft_update"
    if intent == "purchase_order_confirm":
        return "purchase_order_confirm"
    if intent == "stock_in_draft":
        return "stock_in_draft_create"
    if intent == "stock_in_draft_update":
        return "stock_in_draft_update"
    if intent == "stock_in_confirm":
        return "stock_in_confirm"
    if intent == "purchase_order_mark_inbound":
        return "purchase_order_mark_inbound"
    if intent == "purchase_return_draft":
        return "purchase_return_draft_create"
    if intent == "purchase_return_draft_update":
        return "purchase_return_draft_update"
    if intent == "purchase_return_confirm":
        return "purchase_return_confirm"
    if intent == "purchase_exchange_draft":
        return "purchase_exchange_draft_create"
    if intent == "purchase_exchange_draft_update":
        return "purchase_exchange_draft_update"
    if intent == "purchase_exchange_confirm":
        return "purchase_exchange_confirm"
    if intent == "stock_out_draft":
        return "stock_out_draft_create"
    if intent == "stock_out_draft_update":
        return "stock_out_draft_update"
    if intent == "stock_out_confirm":
        return "stock_out_confirm"
    if intent == "sales_return_draft":
        return "sales_return_draft_create"
    if intent == "sales_return_draft_update":
        return "sales_return_draft_update"
    if intent == "sales_return_confirm":
        return "sales_return_confirm"
    if intent == "sales_exchange_draft":
        return "sales_exchange_draft_create"
    if intent == "sales_exchange_draft_update":
        return "sales_exchange_draft_update"
    if intent == "sales_exchange_confirm":
        return "sales_exchange_confirm"
    return None


def _format_main_agent_tool_contracts() -> str:
    return (
        f"工具契约版本：{ASSISTANT_TOOL_SCHEMA_VERSION}\n"
        "工具契约：\n"
        '- inventory_query -> vehicle_inventory_lookup，arguments {"scope":"all|filtered","query":null或"车型/颜色/车架号","include_available_frame_numbers":true或false}。'
        "用户问“库存里有啥/店里还有啥/现在有几台/库存有多少车”时 scope=all, query=null；"
        "用户问“帮我查辆车/查个车”但没说哪辆时 scope=filtered, query=null；"
        "用户问“帮我看一下这辆车有红色吗/帮我看一下这辆车或那辆车有红色吗”且上下文不清时 scope=filtered, query=null；"
        "用户问“金戈银白还有货吗/还有没有/有现车吗/这款车还有吗”时 scope=filtered, query 放车型和颜色线索；"
        "用户问具体车型或颜色时 scope=filtered, query 只放车型/颜色/车架号，不要放“查看/库存/多少/啥”等口语词；"
        "用户在库存弹窗里问“这个颜色库存多少/当前颜色有哪些车架号”时 query 可为空，由上下文补全车型和颜色；"
        "用户问“有哪些车架号能卖/可出库车架号/能卖的车架号”时 include_available_frame_numbers=true，query 放车型和颜色线索；"
        "用户给出具体车架号时 query 放车架号即可。\n"
        '- finance_query -> financial_summary_lookup，arguments {"period":"today|this_month|last_month","metric":"income|expense|net_income|profit|unsettled"}。\n'
        '- finance_detail_query -> finance_detail_lookup，arguments {"period":"today|this_month|last_month","entry_type":"全部|收入|支出","status":"全部|已结清|未结清","query":null或"对象/关键词"}。\n'
        '- business_overview -> business_overview_lookup，arguments {"period":"today|this_month|last_month","mode":"overview|trend","trend_period":"month|week"}。'
        "用户问经营总览、看板概况时 mode=overview；问经营趋势、收入支出趋势、报表趋势、近 7 天走势时 mode=trend，近 7 天 trend_period=week，否则默认 month；"
        "如果用户在经营看板页说“这里情况怎么样/这个看板怎么看/这个图怎么看”，也输出 business_overview，mode/trend_period 可由页面上下文补全。\n"
        '- product_query -> product_info_lookup，arguments {"query":null或"商品/车型","product_type":"全部|整车|电池|配件","include_cost":true或false}。\n'
        "用户问“金戈150-409D5 这车多少钱/这款车什么价/报价多少/售价多少”时属于商品资料查询，query 放车型或商品线索；不要把车型价格问题误判为财务收支。\n"
        '- product_brand_query -> product_brand_lookup，arguments {"product_type":"全部|整车|电池|配件"}。'
        "用户说“系统里有哪些品牌、整车品牌列表、电池有哪些品牌、配件有哪些牌子”属于商品品牌列表查询；不要把品牌列表问题误判为具体商品资料查询。\n"
        '- knowledge_query -> knowledge_base_lookup，arguments {"query":"用户原文","mode":"answer|list","source":"全部|内置|自定义"}。'
        "用户问“知识库里有哪些规则、AI 记住了哪些知识、自定义知识有哪些”时 mode=list；问某条流程或规则怎么用时 mode=answer；"
        "在知识库页问“这个知识/这条规则是什么”时 query 可为 null，由页面上下文补全。\n"
        '- knowledge_create -> knowledge_article_create，arguments {"key":null或"知识键","title":"标题","content":"内容","tags":["标签"]}。'
        "用户说“记一条知识、保存门店 SOP、以后按这个规则回答”且是在维护 AI 知识库时属于知识新增/更新；缺标题或内容也要选择此工具，由工具追问。\n"
        '- knowledge_delete -> knowledge_article_delete，arguments {"key":null或"知识键/标题","query":null或"标题/关键词"}。'
        "用户说“删除知识、删掉某条 SOP、不要再按这个规则回答”且是在维护 AI 知识库时属于知识删除；"
        "在知识库页说“删除这个知识/删掉这条规则”时 key/query 可为 null，由页面上下文补全；缺目标也要选择此工具，由工具追问；只能删除自定义知识。\n"
        '- file_upload_policy_query -> file_upload_policy_lookup，arguments {"purpose":"全部|车辆图片|头像|财务附件|往来对象附件","include_permission":true或false}。'
        "用户问“财务附件支持什么格式、客户附件能传什么、我能不能上传头像/往来对象附件”时用此工具；"
        "用户在财务页、往来对象页、商品页或个人资料页问“这里能传什么格式/这个附件能不能传”时也用此工具，purpose 可为全部，由上下文补全；不要把上传规则问题交给普通知识问答。\n"
        '- risk_boundary -> risk_boundary_guard，arguments {"action":"动作","reason":"风险原因"}。\n'
        '- product_create -> product_create，arguments {"product_type":"整车|电池|配件","brand":null或"品牌","model_name":null或"车型/商品名","compatible_model":null或"所属车型","vehicle_category":null或"两轮车|三轮车","vehicle_type":null或"休闲|三开|半棚|全棚","battery_spec":null或"电池规格","colors":["颜色"],"cost_price":数字或null,"sale_price":数字或null,"wholesale_price":数字或null,"image_url":null或"主图URL/对象key"}。'
        "用户说“上个新车型、建个车型档案、录辆新车、上架电池、录入配件、给新车型设置主图”都属于商品资料创建；缺品牌、车型、车辆大类或颜色也要选择此工具，由工具追问。\n"
        '- product_update -> product_update，arguments {"query":null或"原车型/商品名/规格","product_type":"全部|整车|电池|配件","brand":null或"品牌","model_name":null或"新车型/商品名","compatible_model":null或"所属车型","vehicle_category":null或"两轮车|三轮车","vehicle_type":null或"休闲|三开|半棚|全棚","motor_power":数字或null,"battery_spec":null或"电池规格","stock_warning":数字或null,"cost_price":数字或null,"sale_price":数字或null,"wholesale_price":数字或null,"image_url":null或"主图URL/对象key","status":null或"在售|停售"}。'
        "用户说“把金戈150-409D5 售价改成3500、把金戈150-409D5 主图改成 https://example.com/jinge.jpg、这款车停售、把库存预警值改成3、把主图改成...”且对象是商品/车型时属于商品资料更新；刚查过唯一商品后说“把这款车停售/把这个商品售价改成3500”时 query 可为空由上下文补全；缺对象或修改内容也要选择此工具，由工具追问；批量改价、调整库存、删除商品不要用此工具。\n"
        '- product_delete -> product_delete，arguments {"query":null或"车型/商品名/规格","product_type":"全部|整车|电池|配件"}。'
        "用户说“删除金戈150-409D5、删掉某商品、移除某配件资料、删除这个商品”且是在删除商品资料时属于商品删除；刚查过唯一商品后说“删除这个商品/删掉这款车”时 query 可为空由上下文补全；缺商品也要选择此工具，由工具追问；已有入库记录会被系统规则拦截。\n"
        '- vehicle_type_order_query -> vehicle_type_order_lookup，arguments {}。'
        "用户说“当前车型分类顺序是什么、三轮车分类怎么排、车型分类谁排第一”属于车型分类显示顺序查询；查询类操作不需要确认。\n"
        '- vehicle_type_order_update -> vehicle_type_order_update，arguments {"ordered_types":["三开|休闲|半棚|全棚"],"move_key":null或"三开|休闲|半棚|全棚","position":数字或null}。'
        "用户说“把休闲排第一、三开排第二、车型分类顺序改成休闲、三开、半棚、全棚”属于调整显示顺序；缺分类或顺序也要选择此工具，由工具追问；只调整显示顺序，不影响商品资料和库存。\n"
        '- color_group_query -> color_group_lookup，arguments {"query":null或"颜色组/颜色关键词","brand":null或"品牌"}。'
        "用户说“有哪些颜色组、金彭有哪些颜色组、三开颜色组里有哪些颜色”属于颜色组查询。\n"
        '- color_group_create -> color_group_create，arguments {"brand":null或"品牌","name":null或"颜色组名称","colors":["颜色"]}。'
        "用户说“新增金彭三开颜色组，颜色白色、冰川蓝”属于颜色组创建；缺品牌或名称也要选择此工具，由工具追问。\n"
        '- color_group_update -> color_group_update，arguments {"query":null或"颜色组名称/颜色/关键词","lookup_brand":null或"品牌","brand":null或"新品牌","name":null或"新名称","colors":["完整替换颜色"],"add_colors":["新增颜色"],"remove_colors":["移除颜色"]}。'
        "用户说“给金彭三开颜色组加星空灰、给这个颜色组加红色、把三开颜色组改名、移除白色”属于颜色组更新；刚查过唯一颜色组后说“给这个颜色组加红色/从当前颜色组移除白色”时 query 可为空由上下文补全；新增/移除颜色优先填 add_colors/remove_colors。\n"
        '- color_group_delete -> color_group_delete，arguments {"query":null或"颜色组名称/颜色/关键词","lookup_brand":null或"品牌"}。'
        "用户说“删除金彭三开颜色组、删除这个颜色组、移除某颜色组”属于颜色组删除；刚查过唯一颜色组后说“删除这个颜色组/移除当前颜色组”时 query 可为空由上下文补全；缺颜色组也要选择此工具，由工具追问；被车型使用时工具会按业务规则拦截。\n"
        '- warehouse_query -> warehouse_lookup，arguments {"query":null或"仓库名"}。\n'
        '- warehouse_create -> warehouse_create，arguments {"name":null或"仓库名称","contact_name":null或"联系人","contact_phone":null或"电话","address":null或"地址","status":"启用|停用","is_default":true或false,"remark":null或"备注"}。'
        "用户说“新增仓库、创建仓库、加个仓库、建个门店仓”都属于仓库创建；缺仓库名称也要选择此工具，由工具追问；删除/停用/设置默认仓库或调整库存属于更高风险，不要用仓库创建替代。\n"
        '- warehouse_update -> warehouse_update，arguments {"query":null或"原仓库名/联系人/电话/关键词","name":null或"新仓库名","contact_name":null或"联系人","contact_phone":null或"电话","address":null或"地址","status":null或"启用|停用","is_default":true或false或null,"remark":null或"备注"}。'
        "用户说“把城南仓库电话改成13900003333、仓库联系人改成王五、把北区仓停用、把主仓库地址改成城南路8号、把某仓库设为默认仓库”都属于仓库更新；刚查过唯一仓库后说“把这个仓库停用/把当前仓库设为默认仓库”时 query 可为空由上下文补全；缺仓库或修改内容也要选择此工具，由工具追问；删除仓库或调整库存不要用此工具。\n"
        '- warehouse_delete -> warehouse_delete，arguments {"query":null或"仓库名/联系人/电话/关键词"}。'
        "用户说“删除城南仓库、把北区仓删掉、移除这个仓库”且是在删除仓库资料时属于仓库删除；刚查过唯一仓库后说“删除这个仓库/移除当前仓库”时 query 可为空由上下文补全；缺仓库也要选择此工具，由工具追问；调整仓库库存不要用此工具。\n"
        '- purchase_detail_query -> purchase_detail_lookup，arguments {"period":"today|this_month|last_month","document_type":"全部|采购下单|入库单|采购退货|采购换货","mode":"detail|summary","status":null或"状态","query":null或"供应商/单号/关键词"}。'
        "用户说“采购退货、供应商退货”时 document_type=采购退货；说“采购换货、供应商换货”时 document_type=采购换货；问“有哪些、明细、记录、列一下”时 mode=detail，问“多少、统计、合计、金额、数量、订了多少、入库多少”时 mode=summary；刚查过供应商后问“这个供应商采购明细/他订过多少”时 query 可为空由上下文补全。\n"
        '- sales_detail_query -> sales_detail_lookup，arguments {"period":"today|this_month|last_month","document_type":"全部|销售出库|销售退货|销售换货","mode":"detail|summary|returnable","outbound_type":"全部|批发|零售|其他","status":null或"状态","query":null或"客户/单号/关键词"}。'
        "用户说“销售退货、客户退货”时 document_type=销售退货；说“销售换货、客户换货”时 document_type=销售换货；问“有哪些、明细、记录、列一下、买过什么车、卖过什么车”时 mode=detail，问“卖了多少、销售额、统计、合计、数量、金额”时 mode=summary，问“哪些单能退、哪些车能退、可退货”时 mode=returnable 且 query 填客户名；用户直接问“张三买过什么车/给张三卖过什么车”时 query 填客户名；刚查过客户后问“他买过哪些车/给他卖过什么”时 query 可为空由上下文补全。\n"
        '- inventory_risk_query -> inventory_risk_lookup，arguments {"scope":"summary|low_stock|out_of_stock|missing_profile|all","query":null或"车型"}。'
        "用户说“哪些车快没了、库存预警、快断货了”时 scope=low_stock；"
        "用户说“有没有断货的车、哪些车没货了、缺货车型”时 scope=out_of_stock；"
        "用户说“资料不全、缺图片、缺价格、资料缺失”时 scope=missing_profile；"
        "用户泛问“库存风险、库存有哪些问题”时 scope=all。\n"
        '- inventory_unit_transfer -> inventory_unit_transfer，arguments {"query":null或"车辆线索","frame_numbers":["车架号"],"target_warehouse_name":null或"目标仓库","remark":null或"备注"}。'
        "用户说“把车架号 L6T00000000008811 调到北区仓、把这辆车调到北区仓、这两辆车移到城南仓库、库存车调拨到门店仓”时属于库存单车调拨；"
        "刚查过唯一车辆或车架号后说“把这辆车调到北区仓”时车辆线索可为空由上下文补全；缺车辆或目标仓库也要选择此工具，由工具追问；这是已接入能力，不要当作笼统风险边界。\n"
        '- inventory_stocktake -> inventory_stocktake，arguments {"query":null或"车型线索","product_query":null或"车型/商品","sku_id":null或"SKU ID","color":null或"颜色","actual_quantity":数量或null,"frame_numbers":["盘亏需冲减的车架号"],"remark":null或"备注"}。'
        "用户说“盘点金戈银白实际还有3辆、盘点这个车型实际还有3台、盘点这个颜色实际还有3台、灰色 T1 盘亏到1辆、库存盘盈1台”且是在执行库存盘点时属于库存盘点；"
        "刚查过唯一车型或在库存弹窗选中颜色后，车型线索和颜色可为空由上下文补全；缺车型/商品或实际数量也要选择此工具，由工具追问；盘亏涉及已录车架号时需要把要冲减的车架号放入 frame_numbers，工具会按库存台账规则校验。\n"
        '- vehicle_status_query -> vehicle_status_lookup，arguments {"query":null或"车架号/客户/车型","step":null或"payment|profile|inspection_dispatch|inspection_return|plate_selection|completion"}。'
        "用户说“手续办到哪了、上牌好了没、验车回来了吗、到哪一步了”都属于车辆状态查询；刚查过某辆车后问“这辆车手续办到哪了/上牌了吗/验车回来了吗”时仍用此工具，query 可为 null 由上下文补全；问具体车辆整体进度时 step 通常为 null；上牌流程车辆列表用 vehicle_plate_lookup，待安排验车车辆列表用 vehicle_inspection_pending_lookup。\n"
        '- vehicle_inspection_pending_query -> vehicle_inspection_pending_lookup，arguments {"query":null或"客户/车型/车架号/出库单号"}。'
        "用户说“哪些车待验车、还没安排验车的车、待验车车辆列表”属于待安排验车车辆查询；查询车辆列表不要误判为创建验车任务。\n"
        '- vehicle_inspection_task_query -> vehicle_inspection_task_lookup，arguments {"status":"全部|scheduled|in_progress|completed|canceled"}。'
        "用户说“有哪些验车任务、验车任务安排、最近验车任务列表、已安排的验车任务”属于验车任务查询；查询任务列表不要误判为创建验车任务。\n"
        '- vehicle_inspection_task_create -> vehicle_inspection_task_create，arguments {"query":null或"客户/车型/单号","frame_numbers":["车架号"],"inspection_site_name":null或"检测场","inspector_name":null或"检测人","scheduled_at":null或"ISO时间","remark":null或"备注"}。'
        "用户说“安排验车、派检、送到某检测场验车、让某检测人处理”且是在创建验车任务时属于验车任务安排；缺车辆、检测场或检测人也要选择此工具，由工具追问。\n"
        '- vehicle_inspection_cancel -> vehicle_inspection_cancel，arguments {"query":null或"客户/车型/单号","frame_number":null或"车架号"}。'
        "用户说“取消验车预约、取消派检、这辆车先不要验车了”且是在取消已安排验车预约时属于验车预约取消；缺车辆也要选择此工具，由工具追问。用户只回复“取消”且当前有待确认操作时，是取消待确认，不是业务验车取消。\n"
        '- vehicle_inspection_result_update -> vehicle_inspection_result_update，arguments {"query":null或"客户/车型/单号","frame_number":null或"车架号","result":null或"passed|failed","result_remark":null或"备注"}。'
        "用户说“车架号某某验车通过了、验车没过、验车不合格、提交验车结果”且是在更新结果时属于验车结果提交；刚查过某辆车后说“这台车验车通过了/这辆车验车没过”也属于此工具，车辆线索可为空由上下文补全；缺车辆或结果也要选择此工具，由工具追问；只是问验车状态仍用 vehicle_status_lookup。\n"
        '- vehicle_inspection_result_revert -> vehicle_inspection_result_revert，arguments {"query":null或"客户/车型/单号","frame_number":null或"车架号"}。'
        "用户说“撤销验车结果、验车结果标错了、回退验车结果、撤回刚才验车结果”且是在撤销已提交结果时属于验车结果撤销；缺车辆也要选择此工具，由工具追问；已有上牌进度时工具会按业务规则拦截。\n"
        '- vehicle_owner_bind -> vehicle_owner_bind，arguments {"query":null或"客户/车型/单号","frame_number":null或"车架号","owner_name":null或"客户/车主档案名称"}。'
        "用户说“绑定车主资料、车主档案用某客户、关联到张三客户、设为这辆车车主”且是在更新资料节点时属于车主资料绑定；缺车辆或车主档案也要选择此工具，由工具追问。\n"
        '- vehicle_plate_query -> vehicle_plate_lookup，arguments {"query":null或"客户/车型/车架号/出库单号","status":"全部|pending|numbered|plated|unplated"}。'
        "用户说“哪些车待选号、还没上牌、已选号的车、上牌车辆列表、已上牌待寄牌”属于上牌流程车辆查询；查询车辆列表不要误判为更新上牌进度。\n"
        '- vehicle_plate_update -> vehicle_plate_update，arguments {"query":null或"客户/车型/单号","frame_number":null或"车架号","action":null或"number_picked|record_plate|ship_plate","plate_number":null或"车牌号"}。'
        "用户说“车架号某某选号好了、车牌号沪A08811上好了、牌照寄出了、帮我标记已上牌”且是在更新状态时属于上牌进度更新；刚查过某辆车后说“这辆车车牌号沪A08811上好了/这辆车牌照寄出了”也属于此工具，车辆线索可为空由上下文补全；缺车辆、动作或登记上牌缺车牌号也要选择此工具，由工具追问；只是问状态仍用 vehicle_status_lookup。\n"
        '- vehicle_plate_schedule_update -> vehicle_plate_schedule_update，arguments {"query":null或"客户/车型/单号","frame_number":null或"车架号","scheduled_at":null或"ISO时间","inspection_site_name":null或"检测场","clear_schedule":true或false}。'
        "用户说“预约选号、改选号预约时间、改选号检测场、取消选号预约、清空选号预约”且是在维护选号预约时属于选号预约更新；设置预约缺车辆、时间或检测场也要选择此工具，由工具追问；只是问预约状态仍用 vehicle_status_lookup。\n"
        '- vehicle_plate_revert -> vehicle_plate_revert，arguments {"query":null或"客户/车型/单号","frame_number":null或"车架号","action":null或"revert_number_picked|revert_plate_number|revert_plate_shipment"}。'
        "用户说“撤销选号、撤销上牌、车牌录错了退回已选号、撤销号牌邮寄、退回已上牌”且是在回退上牌节点时属于上牌进度回退；缺车辆或回退动作也要选择此工具，由工具追问；只是问状态仍用 vehicle_status_lookup。\n"
        '- document_list_query -> document_list_lookup，arguments {"scope":"全部|采购|销售","period":"today|this_month|last_month","status":null或"状态","query":null或"客户/供应商/关键词","business_type":"全部|零售|批发"}。'
        "用户说“最近有哪些单、这个月有哪些采购单、今天销售单据、某客户最近有哪些单”属于业务单据列表查询；查询列表不要误判为查某张单状态。\n"
        '- document_status_query -> document_status_lookup，arguments {"query":"单号/客户/供应商/关键词"}。'
        "用户说“查个单、这张单怎么样、某单号状态”属于单据状态查询；刚列出或查过唯一一张单据后继续问“这张单怎么样/这个单状态如何/它状态怎么样”时 query 可为空或原话，由上下文补全单号；缺少单号或对象时也要选择此工具，由工具追问。\n"
        '- document_draft_delete -> document_draft_delete，arguments {"document_type":"入库|采购下单|采购退货|采购换货|销售出库|销售退货|销售换货|全部","order_no":null或"单号","query":null或"客户/供应商/车型/关键词"}。'
        "用户说“删掉采购草稿、删除张三那张出库草稿、取消某客户那张销售退货草稿”且明确删除草稿时属于业务草稿删除；刚查过或列出唯一草稿后说“删掉这张草稿/取消这个草稿单”时仍用此工具，order_no 可为空由上下文补全；缺单号或对象也要选择此工具，由工具追问；已确认单据作废不是这个工具。\n"
        '- counterparty_query -> counterparty_lookup，arguments {"query":null或"名称/电话/关键词","role":"客户|供应商|经销商|检测人|检测场|全部","include_identity":true或false}。'
        "用户问“张三是谁/帮我查一下张三/张三联系方式/张三客户地址在哪里/供应商甲联系人是谁/张三身份证资料录了吗”时，如果没有更强上下文，按往来对象查询；"
        "刚查过某个往来对象后继续问“他电话多少/这个客户地址呢/对方身份证资料录了吗”也属于往来对象查询，query 可为空由上下文补全；如果明确问身份证、证件或身份资料，include_identity=true；如果明确角色则填对应 role。\n"
        '- counterparty_create -> counterparty_create，arguments {"name":null或"名称","role":null或"客户|供应商|经销商|检测人|检测场","subject_type":null或"个人|企业","contact_name":null或"联系人","phone":null或"电话","address":null或"地址","id_card_number":null或"身份证号","id_card_front_key":null或"身份证正面对象key","id_card_front_url":null或"身份证正面URL","id_card_back_key":null或"身份证反面对象key","id_card_back_url":null或"身份证反面URL","remark":null或"备注"}。'
        "用户说“加个客户、把张三客户记一下、存个供应商、登记一个检测场、新增客户张三身份证号...”都属于往来对象创建；缺名称或角色也要选择此工具，由工具追问。\n"
        '- counterparty_update -> counterparty_update，arguments {"query":null或"原名称/电话/关键词","lookup_role":"客户|供应商|经销商|检测人|检测场|全部","name":null或"新名称","subject_type":null或"个人|企业","roles":["新角色"],"contact_name":null或"联系人","phone":null或"电话","address":null或"地址","id_card_number":null或"身份证号","id_card_front_key":null或"身份证正面对象key","id_card_front_url":null或"身份证正面URL","id_card_back_key":null或"身份证反面对象key","id_card_back_url":null或"身份证反面URL","remark":null或"备注","status":null或"启用|停用"}。'
        "用户说“把张三客户电话改成13900002222、供应商甲联系人改成李四、把某客户停用、把客户地址改成城南路8号、把张三客户身份证号补成...”都属于往来对象更新；刚查过某个往来对象后继续说“把他电话改成/这个客户停用/对方地址改成”也属于这个能力，query 可为空由上下文补全；缺对象或修改内容也要选择此工具，由工具追问；删除往来对象不要用此工具。\n"
        '- counterparty_delete -> counterparty_delete，arguments {"query":null或"名称/电话/关键词","lookup_role":"客户|供应商|经销商|检测人|检测场|全部"}。'
        "用户说“删除张三客户、把供应商甲删掉、移除某检测场”且是在删除往来对象资料时属于往来对象删除；刚查过某个往来对象后继续说“把他删掉/删除这个客户/移除对方”也属于这个能力，query 可为空由上下文补全；缺对象也要选择此工具，由工具追问。\n"
        '- receivable_payable_query -> receivable_payable_lookup，arguments {"entry_type":"全部|收入|支出","counterparty_name":null或"对象名"}。'
        "用户说“谁还欠我钱、张三欠我多少、张三尾款还差多少、尾款还剩多少、还有哪些应收”时查收入；说“我欠供应商多少、应付供应商甲多少”时查支出；说“账没清、未结清、账龄”时查全部；刚查过往来对象后问“他欠我多少/我欠他多少”时 counterparty_name 可为空由上下文补全；“尾款还差/还剩”是查询，不是收款登记。\n"
        '- financial_statement_query -> financial_statement_lookup，arguments {"counterparty_name":null或"客户/供应商名称","period":"全部|today|this_month|last_month"}。'
        "用户说“张三客户对账单、和某供应商对一下账、某客户往来账明细、这个月某客户对账”属于对账单查询；刚查过往来对象后问“和他对一下账/这个客户往来账”时 counterparty_name 可为空由上下文补全；缺往来对象也要选择此工具，由工具追问。\n"
        '- financial_record_create -> financial_record_create，arguments {"entry_type":"收入|支出","category":null或"收支分类","amount":数字或null,"account_name":null或"账户名","counterparty_name":null或"往来对象","payment_method":null或"支付方式","status":"已结清|未结清","remark":null或"备注"}。'
        "用户说“记一笔收入/支出、登记费用、收到张三一笔钱、付了运费”且不是在确认已有业务单据付款时属于普通经营收支创建；缺收支类型、分类或金额也要选择此工具，由工具追问；“审批付款、确认某单据付款、把某单结清”不要用普通收支创建替代，应按风险边界或已接入的付款工具处理。\n"
        '- financial_record_update -> financial_record_update，arguments {"query":null或"流水号/往来对象/分类/关键词","record_no":null或"财务流水号","related_order_no":null或"关联单号","entry_type":null或"收入|支出","category":null或"收支分类","amount":数字或null,"account_name":null或"账户名","counterparty_name":null或"往来对象","handler_name":null或"经办人","payment_method":null或"支付方式","status":null或"已结清|未结清","remark":null或"备注"}。'
        "用户说“把 JY202605280001 那笔金额改成2800、把张三那笔收支备注改成已核对、把这笔财务状态改成未结清”时属于财务记录更新；刚查过唯一一笔财务流水后继续说“把这笔金额改成/这笔状态改成”时 record_no 可为空由上下文补全；缺记录或缺修改内容也要选择此工具，由工具追问；删除、作废、调整账户余额或审批付款不要用此工具。\n"
        '- financial_record_delete -> financial_record_delete，arguments {"query":null或"流水号/往来对象/分类/关键词","record_no":null或"财务流水号","related_order_no":null或"关联单号"}。'
        "用户说“删掉 JY202605280001 那笔财务流水、删除张三那笔经营收支”时属于普通财务记录删除；刚查过唯一一笔财务流水后继续说“删掉这笔/删除这条流水”时 record_no 可为空由上下文补全；缺记录也要选择此工具，由工具追问；源单据生成的财务记录由业务服务拦截，批量删除、作废、调整账户余额或审批付款不要用此工具。\n"
        '- financial_record_pay -> financial_record_pay，arguments {"entry_type":"收入或支出","query":null或"客户/供应商/分类/关键词","record_no":null或"财务流水号","related_order_no":null或"关联单号","counterparty_name":null或"客户/供应商/往来对象","amount":数字或null,"payment_method":null或"支付方式","account_name":null或"资金账户","pay_full":true或false}。'
        "用户说“张三客户那笔应收用微信结清、张三尾款微信收了、客户付了3200、张三还款、收到货款、尾款结了”时属于已有未结清收入/应收收款，entry_type=收入；用户说“把供应商甲那笔应付用微信结清、供应商甲付款2000、把运费那笔支出银行卡付清”时属于已有未结清支出/应付付款，entry_type=支出；刚查过唯一一笔财务流水后继续说“这笔应收用微信结清/这笔应付用银行卡结清”时 record_no 可为空由上下文补全；结清/付清/收齐/尾款收了/尾款结了时 pay_full=true 且 amount 可为空，由工具按未结清金额结清；说具体金额时 amount 填本次登记后的累计收付款金额。\n"
        '- account_query -> account_lookup，arguments {"query":null或"账户名/账户类型"}。'
        "用户说“有哪些资金账户、账户余额多少、微信账户还有多少钱、收款账户列表”都属于资金账户查询；泛问账户列表或余额时 query=null，问具体账户时 query 放账户名或类型。\n"
        '- account_transaction_query -> account_transaction_lookup，arguments {"query":null或"账户名/账户类型/开户机构","limit":8}。'
        "用户说“查门店微信账户流水、某账户交易记录、看一下这个账户流水、看一下流水、余额怎么变的、钱是怎么进出的”属于账户流水查询；刚查过唯一资金账户后说“看一下这个账户流水/看一下流水”时 query 可为空由上下文补全；缺账户也要选择此工具，由工具追问。\n"
        '- account_create -> account_create，arguments {"name":null或"账户名称","account_type":null或"银行卡|微信|支付宝|现金|其他","institution_name":null或"开户机构","account_holder":null或"户名","initial_balance":数字或0,"status":"启用|停用","remark":null或"备注"}。'
        "用户说“新增收款账户、创建资金账户、建个微信账户、添加银行卡账户”都属于资金账户创建；缺名称或类型也要选择此工具，由工具追问；调整账户余额、补录余额、加减账户金额不要用账户创建替代。\n"
        '- account_update -> account_update，arguments {"query":null或"原账户名/账户类型/机构/户名","name":null或"新账户名","account_type":null或"银行卡|微信|支付宝|现金|其他","institution_name":null或"开户机构","account_holder":null或"户名","status":null或"启用|停用","remark":null或"备注"}。'
        "用户说“把门店微信账户停用、把收款账户名称改成门店收款、把银行卡账户开户机构改成工行、把现金账户备注改成备用金”都属于资金账户更新；刚查过唯一账户后说“把这个账户停用/把当前账户备注改成备用金”时 query 可为空由上下文补全；缺账户或修改内容也要选择此工具，由工具追问；调整账户余额不要用此工具。\n"
        '- account_adjust -> account_adjust，arguments {"query":null或"账户名/账户类型/机构/户名","entry_type":null或"收入|支出","amount":数字或null,"occurred_at":null或"ISO时间","remark":null或"备注"}。'
        "用户说“给门店微信账户补录收入2500、从现金账户扣掉100、门店微信账户余额调增500、现金账户调减50”属于账户余额手工调整；刚查过唯一账户后说“给这个账户加钱100/从这个账户扣掉50”时 query 可为空由上下文补全；缺账户、方向或金额也要选择此工具，由工具追问。\n"
        '- admin_user_query -> admin_user_lookup，arguments {"query":null或"账号/姓名","role":"全部|超级管理员|店长|销售|财务|仓管","permission":null或"权限名称"}。'
        "用户说“有哪些后台账号、谁有库存权限、张三账号是什么角色、某账号启用了吗”都属于后台用户和权限查询；问某类权限时 permission 放“库存/采购/销售/财务/用户/审计/仓库/验车上牌”等口语词。\n"
        '- admin_user_create -> admin_user_create，arguments {"username":null或"登录账号","password":null或"初始密码","real_name":null或"姓名","phone":null或"手机号","role":"超级管理员|店长|销售|财务|仓管","status":"启用|停用"}。'
        "用户说“新增后台账号、创建员工账号、开个销售账号、给财务开账号”属于后台账号创建；缺登录账号、姓名或初始密码也要选择此工具，由工具追问；不要在确认文案中回显密码。\n"
        '- admin_user_update -> admin_user_update，arguments {"query":null或"登录账号/姓名/手机号","real_name":null或"姓名","phone":null或"手机号","role":null或"超级管理员|店长|销售|财务|仓管","status":null或"启用|停用"}。'
        "用户说“把小李账号角色改成财务、把这个用户停用、停用 xiaoli 账号、把某员工手机号改成...”属于后台账号更新；刚查过唯一后台账号后说“把这个用户停用/把这个员工改成财务”时 query 可为空由上下文补全；缺账号或修改内容也要选择此工具，由工具追问；重置密码和权限明细暂不走此工具。\n"
        '- admin_user_password_reset -> admin_user_password_reset，arguments {"query":null或"登录账号/姓名/手机号","password":null或"新密码"}。'
        "用户说“帮小李重置密码为 Reset-pass-2026、给这个账号重置密码为 Reset-pass-2026、把 xiaoli 的登录密码改成...”属于后台账号密码重置；刚查过唯一后台账号后说“给这个账号重置密码”时 query 可为空由上下文补全；缺账号或新密码也要选择此工具，由工具追问；谁重置过密码属于审计查询。\n"
        '- admin_user_permission_update -> admin_user_permission_update，arguments {"query":null或"登录账号/姓名/手机号","action":null或"add|remove|set","permission_names":["库存/采购/销售/财务/用户/审计/仓库/验车上牌等"]}。'
        "用户说“给小李加库存权限、给这个用户加库存权限、去掉 xiaoli 的财务权限、把小李权限只设成销售和客户”属于后台账号权限更新；刚查过唯一后台账号后说“给这个用户加库存权限/去掉这个账号财务权限”时 query 可为空由上下文补全；缺账号、调整方式或权限名称也要选择此工具，由工具追问；谁有某权限仍是 admin_user_query。\n"
        '- platform_company_query -> platform_company_lookup，arguments {"query":null或"公司名称/账号/联系人/手机号","access_status":"全部|试用|正式|停用"}。'
        "平台管理员说“有哪些客户公司、门店公司列表、试用公司有哪些、某公司开通状态”属于客户公司查询；普通门店内客户/供应商仍用 counterparty_lookup。\n"
        '- platform_company_create -> platform_company_create，arguments {"company_name":null或"公司名称","username":null或"登录账号","phone":null或"手机号","password":null或"初始密码","real_name":null或"联系人","access_status":"试用|正式|停用","trial_days":数字或null,"trial_ends_at":null或"ISO时间","note":null或"备注"}。'
        "平台管理员说“开通客户公司、创建门店公司、开户注册”属于客户公司开通；缺公司名称、联系人或初始密码也要选择此工具，由工具追问；不要回显密码。\n"
        '- platform_company_update -> platform_company_update，arguments {"company_id":null或"公司ID","query":null或"公司名称/账号/联系人/手机号","company_name":null或"新公司名称","access_status":null或"试用|正式|停用","trial_ends_at":null或"ISO时间","note":null或"备注"}。'
        "平台管理员说“把某公司转正式、把这家公司转正式、停用某客户公司、改试用截止、改公司名称”属于客户公司更新；刚查过唯一客户公司后说“把这家公司转正式/停用这个公司”时 query 可为空由上下文补全；缺公司或修改内容也要选择此工具，由工具追问。\n"
        '- platform_company_admin_password_reset -> platform_company_admin_password_reset，arguments {"company_id":null或"公司ID","query":null或"公司名称/账号/联系人/手机号","password":null或"新密码"}。'
        "平台管理员说“重置某客户公司管理员密码、重置这家公司管理员密码、修改某门店管理员登录密码”属于客户公司管理员密码重置；刚查过唯一客户公司后说“重置这家公司管理员密码/给这个公司管理员改密码”时 query 可为空由上下文补全；缺公司或新密码也要选择此工具，由工具追问；不要回显密码。\n"
        '- navigation_order_query -> navigation_order_lookup，arguments {}。'
        "用户说“当前导航顺序是什么、菜单顺序怎么排、导航怎么排”属于当前账号导航顺序查询；查询类操作不需要确认。\n"
        '- navigation_order_update -> navigation_order_update，arguments {"ordered_items":["AI 助理|商品信息|资料|库存|采购|销售|车辆状态|验车|财务"],"move_item":null或"导航项","position":数字或null}。'
        "用户说“把财务排第一、销售放前面、导航顺序改成 AI 助理、商品信息、资料、库存、采购、销售、车辆状态、验车、财务”属于当前账号导航顺序调整；缺导航项或顺序也要选择此工具，由工具追问；只影响个人页面导航。\n"
        '- audit_log_query -> audit_log_lookup，arguments {"query":null或"人名/单号/关键词","action":null或"create|update|delete|confirm|reset_password","resource_type":null或"vehicle|user|stock_in_order|stock_out_order|purchase_order|financial_record|counterparty|warehouse|account|color_group|platform_company"}。'
        "用户说“最近有哪些审计记录、谁改过商品资料、最近谁操作过入库单、谁重置过密码、这个用户谁改过”都属于审计日志查询；刚查过唯一业务对象后问“这个账户谁操作过/这家公司谁改过/这张单谁确认过”时 query 可为空由上下文补全；能判断操作类型或资源类型时要填 action/resource_type。\n"
        '- business_settings_query -> business_settings_lookup，arguments {"scope":"all|stock_warning|finance_categories|payment_methods"}。'
        "用户问“库存预警值是多少”时 scope=stock_warning；问“收入/支出分类有哪些”时 scope=finance_categories；问“有哪些支付方式”时 scope=payment_methods。\n"
        '- business_settings_update -> business_settings_update，arguments {"default_stock_warning":数字或null,"finance_income_categories":null或完整收入分类列表,"finance_expense_categories":null或完整支出分类列表,"finance_payment_methods":null或完整支付方式列表,"add_income_categories":["新增收入分类"],"add_expense_categories":["新增支出分类"],"add_payment_methods":["新增支付方式"],"remove_income_categories":["移除收入分类"],"remove_expense_categories":["移除支出分类"],"remove_payment_methods":["移除支付方式"]}。'
        "用户说“把库存预警值改成3、新增支付方式对公转账、删除支出分类人工、把收入分类改成这些”都属于经营参数更新；刚查过支付方式后说“加一个对公转账/去掉现金”或刚查过库存预警值后说“改成3”时仍用此工具，字段可为空由上下文补全；只说“改一下经营参数”但缺具体内容也要选择此工具，由工具追问；增删列表项不要误用完整替换列表。\n"
        '- profile_query -> profile_lookup，arguments {"scope":"self"}。'
        "用户说“我的账号信息、我的权限有哪些、我是什么角色、我的手机号是多少”属于当前账号资料查询。\n"
        '- profile_update -> profile_update，arguments {"real_name":null或"姓名","phone":null或"手机号","company_name":null或"公司名称"}。'
        "用户说“把我的姓名改成、我的手机号改成、公司名称改成”属于当前账号资料更新；在个人资料页说“这里手机号改成/这个姓名改成/公司名称改成”也属于当前账号资料更新；缺修改内容也要选择此工具，由工具追问；修改密码不要用此工具。\n"
        '- profile_password_update -> profile_password_update，arguments {"current_password":null或"当前密码","new_password":null或"新密码"}。'
        "用户说“把我的密码从 admin123 改成 Admin-pass-2026、修改我的登录密码”属于当前账号密码修改；缺当前密码或新密码也要选择此工具，由工具追问；替别人重置密码用 admin_user_password_reset。\n"
        '- todo_query -> todo_lookup，arguments {"scope":"all|pending"}。\n'
        '- purchase_order_draft -> purchase_order_draft_create，arguments {"supplier_name":null或"供应商","items":[{"product_query":"车型","color":null或"颜色","quantity":数量,"unit_cost":数字或null}]}。'
        "用户说“订货、进货、向厂家订两辆车、帮我起草采购单、把当前采购下单页面保存成草稿、这单先存草稿”且是在文字创建单据或保存当前采购下单表单时属于采购下单草稿生成；缺供应商或明细也要选择此工具，由工具追问。\n"
        '- purchase_order_draft_update -> purchase_order_draft_update，arguments {"order_no":null或"采购单号","query":null或"供应商/车型/关键词","supplier_name":null或"新供应商","items":[{"product_query":null或"车型","color":null或"颜色","quantity":数量或null,"unit_cost":数字或null,"remark":null或"备注"}]}。'
        "用户说“把采购草稿数量改成3辆、给采购单加一辆车、把采购草稿供应商改成金彭厂家、改采购进价”且是在修改已有草稿时属于采购草稿更新；刚列出唯一草稿后说“把这张草稿数量改成3辆/给这张草稿加一辆车”时仍用此工具，order_no 可为空由上下文补全；缺草稿或修改内容也要选择此工具，由工具追问；只更新草稿，不确认下单。\n"
        '- purchase_order_confirm -> purchase_order_confirm，arguments {"order_no":null或"采购单号","query":null或"供应商/车型/关键词"}。'
        "用户说“确认采购单、提交采购草稿、把 CG202605280001 正式下单、确认供应商甲那张采购草稿”且是在确认已有草稿时属于采购下单确认；刚列出唯一草稿后说“确认这张草稿/提交这张采购草稿”时仍用此工具，order_no 可为空由上下文补全；缺单号或对象也要选择此工具，由工具追问；确认后会把草稿变成已下单并生成应付记录。\n"
        '- stock_in_draft -> stock_in_draft_create，arguments {"supplier_name":null或"供应商","warehouse_name":null或"仓库","items":[{"product_query":"车型","color":null或"颜色","quantity":数量,"unit_cost":数字或null,"frame_numbers":["车架号"]}]}。'
        "用户说“做一张入库单、生成入库草稿、到货先录一张入库单、供应商甲入库一辆金戈、把当前入库页面保存成草稿、这单先存草稿”且是在文字创建单据或保存当前入库表单时属于入库草稿生成；缺供应商或明细也要选择此工具，由工具追问；只保存草稿，不增加库存。上传图片入库才用 stock_in_auto，确认已有入库草稿才用 stock_in_confirm。\n"
        '- stock_in_draft_update -> stock_in_draft_update，arguments {"order_no":null或"入库单号","query":null或"供应商/车型/关键词","supplier_name":null或"新供应商","warehouse_name":null或"新仓库","items":[{"product_query":null或"车型","color":null或"颜色","quantity":数量或null,"unit_cost":数字或null,"frame_numbers":["车架号"]}]}。'
        "用户说“给入库单补车架号、把入库草稿供应商改成、把 RK202605280001 仓库改成主仓库、把这张入库草稿数量改成2辆”且是在修改已有草稿时属于入库草稿更新；缺草稿或修改内容也要选择此工具，由工具追问；只更新草稿，不增加库存。\n"
        '- stock_in_confirm -> stock_in_confirm，arguments {"order_no":null或"入库单号","query":null或"供应商/车型/关键词"}。'
        "用户说“确认入库单、提交入库草稿、把 RK202605280001 正式入库、确认供应商甲那张入库草稿”且是在确认已有草稿时属于入库确认；刚列出唯一草稿后说“确认这张入库草稿/提交这张草稿”时仍用此工具，order_no 可为空由上下文补全；缺单号或对象也要选择此工具，由工具追问；确认后会写入库存和车架号台账。\n"
        '- purchase_order_mark_inbound -> purchase_order_mark_inbound，arguments {"order_no":null或"采购单号","query":null或"供应商/车型/关键词"}。'
        "用户说“采购单到货了、这张采购单到货了、厂家送来了、订的车到了、这批货收到了、标记采购单已入库、把 CGXD202605280001 设为已入库”且是在更新采购下单到货状态时属于采购单到货标记；刚查过或列出唯一采购下单后说“这张采购单到货了/这张采购下单设为已入库/厂家把订的车送来了”时 order_no 可为空由上下文补全；缺单号或对象也要选择此工具，由工具追问；它不新增库存，实际入库用入库单或拍照入库。\n"
        '- purchase_return_draft -> purchase_return_draft_create，arguments {"supplier_name":null或"供应商","warehouse_name":null或"仓库","items":[{"product_query":"车型","color":null或"颜色","quantity":数量,"unit_cost":数字或null,"frame_numbers":["车架号"]}]}。'
        "用户说“采购退货、供应商退货、退给供应商、退回厂家、把当前采购退货页面保存成草稿、这单先存草稿”且是在创建单据或保存当前采购退货表单时属于采购退货草稿；缺供应商或明细也要选择此工具，由工具追问。\n"
        '- purchase_return_draft_update -> purchase_return_draft_update，arguments {"order_no":null或"采购退货单号","query":null或"供应商/车型/关键词","supplier_name":null或"新供应商","warehouse_name":null或"新仓库","items":[{"product_query":null或"车型","color":null或"颜色","quantity":数量或null,"unit_cost":数字或null,"frame_numbers":["车架号"],"remark":null或"备注"}]}。'
        "用户说“修改采购退货草稿、把采购退货数量改成2辆、把退货进价改成2700、给采购退货单补车架号”且是在修改已有草稿时属于采购退货草稿修改；缺单号或修改内容也要选择此工具，由工具追问；只更新草稿，不扣库存。\n"
        '- purchase_return_confirm -> purchase_return_confirm，arguments {"order_no":null或"采购退货单号","query":null或"供应商/车型/关键词"}。'
        "用户说“确认采购退货单、提交采购退货草稿、把 CGTH202605280001 正式退货、确认供应商甲那张采购退货草稿”且是在确认已有草稿时属于采购退货确认；刚列出唯一草稿后说“确认这张采购退货草稿/提交这张退货草稿”时仍用此工具，order_no 可为空由上下文补全；缺单号或对象也要选择此工具，由工具追问；确认后会扣减库存、作废对应车架号并生成应收退款记录。\n"
        '- purchase_exchange_draft -> purchase_exchange_draft_create，arguments {"supplier_name":null或"供应商","warehouse_name":null或"仓库","items":[{"from_product_query":"退回车型","from_color":null或"退回颜色","to_product_query":"换回车型","to_color":null或"换回颜色","quantity":数量,"difference_amount":数字或0}]}。'
        "用户说“采购换货、供应商换货、把某车退回换成另一辆车、退回厂家再换回一辆、把当前采购换货页面保存成草稿、这单先存草稿”且是在创建单据或保存当前采购换货表单时属于采购换货草稿；必须区分 from_* 和 to_*；缺供应商或换货明细也要选择此工具，由工具追问。\n"
        '- purchase_exchange_draft_update -> purchase_exchange_draft_update，arguments {"order_no":null或"采购换货单号","query":null或"供应商/车型/关键词","supplier_name":null或"新供应商","warehouse_name":null或"新仓库","items":[{"from_product_query":null或"换出车型","from_color":null或"换出颜色","to_product_query":null或"换入车型","to_color":null或"换入颜色","quantity":数量或null,"difference_amount":数字或null,"remark":null或"备注"}]}。'
        "用户说“修改采购换货草稿、把采购换货差额改成300、把换入车改成红色劲客、把换货数量改成2辆”且是在修改已有草稿时属于采购换货草稿修改；缺单号或修改内容也要选择此工具，由工具追问；只更新草稿，不调整库存。\n"
        '- purchase_exchange_confirm -> purchase_exchange_confirm，arguments {"order_no":null或"采购换货单号","query":null或"供应商/车型/关键词"}。'
        "用户说“确认采购换货单、提交采购换货草稿、把 CGHH202605280001 正式换货、确认供应商甲那张采购换货草稿”且是在确认已有草稿时属于采购换货确认；刚列出唯一草稿后说“确认这张采购换货草稿/提交这张换货草稿”时仍用此工具，order_no 可为空由上下文补全；缺单号或对象也要选择此工具，由工具追问；确认后会扣减换出库存、增加换入库存，并按差额生成补退差额记录。\n"
        '- stock_out_draft -> stock_out_draft_create，arguments {"outbound_type":"批发|零售|其他","customer_name":null或"客户","items":[{"product_query":"车型","color":null或"颜色","quantity":数量,"unit_price":数字或null}]}。'
        "用户说“开单、给张三开一单、卖给李四一辆车、给客户出一辆车、批发给南城经销商两辆劲客100红色、给经销商出车”都属于销售出库草稿生成；"
        "用户说“帮张三开一单雅迪红色那辆车”这类品牌+颜色+单车指代表达时，也属于销售出库草稿生成；如果系统能唯一匹配，product_query 可填品牌或车型线索，color 填颜色，quantity 通常为 1；"
        "用户说“批发给/批发出库/给经销商出车”时 outbound_type 应为“批发”，客户名按经销商或客户线索填写；"
        "用户在销售开单页说“保存这单草稿/把当前页面保存成销售草稿/这单先存草稿”时也属于销售出库草稿生成，客户和明细可由页面表单上下文补全；"
        "用户说“帮张三开一单这辆车/那辆车/这款车/那款车”且上下文能确定车型时也属于这个能力，车型用上下文补全；"
        "刚查过某个客户后继续说“给他开一单/帮这个客户开单/卖给对方一辆车”也属于这个能力，客户用上下文补全；缺客户或明细也要选择此工具，由工具追问。\n"
        '- stock_out_draft_update -> stock_out_draft_update，arguments {"order_no":null或"出库单号","query":null或"客户/车型/关键词","outbound_type":null或"批发|零售|其他","customer_name":null或"新客户","warehouse_name":null或"新仓库","items":[{"product_query":null或"车型","color":null或"颜色","quantity":数量或null,"unit_price":数字或null,"frame_numbers":["车架号"]}]}。'
        "用户说“修改出库草稿、把销售草稿改成两辆、把售价改成3300、给张三那张销售单补车架号”且是在修改已有草稿时属于销售出库草稿修改；缺单号或修改内容也要选择此工具，由工具追问；只更新草稿，不扣库存。\n"
        '- stock_out_confirm -> stock_out_confirm，arguments {"order_no":null或"出库单号","query":null或"客户/车型/关键词"}。'
        "用户说“确认出库单、提交销售出库草稿、把 CK202605280001 正式出库、确认张三那张出库草稿”且是在确认已有草稿时属于销售出库确认；刚列出唯一草稿后说“确认这张销售出库草稿/提交这张出库草稿”时仍用此工具，order_no 可为空由上下文补全；缺单号或对象也要选择此工具，由工具追问；确认后会扣减库存、更新车辆出库状态并生成收款/应收记录。\n"
        '- sales_return_draft -> sales_return_draft_create，arguments {"business_type":"零售|批发","customer_name":null或"客户","warehouse_name":null或"仓库","source_stock_out_order_no":null或"原出库单号","items":[{"product_query":"车型","color":null或"颜色","quantity":数量,"unit_price":数字或null,"frame_numbers":["车架号"]}]}。'
        "用户说“销售退货、客户退货、给客户退车、客户要退一辆车、客户不要这辆车了、退掉这辆车、把当前销售退货页面保存成草稿、这单先存草稿”且是在创建单据或保存当前销售退货表单时属于销售退货草稿；缺客户或明细也要选择此工具，由工具追问。"
        "如果用户提到原出库单号要放 source_stock_out_order_no；如果没说，工具会尝试按客户、车型和车架号自动关联可退的原销售出库单，无法唯一判断时追问。\n"
        '- sales_return_draft_update -> sales_return_draft_update，arguments {"order_no":null或"销售退货单号","query":null或"客户/车型/关键词","business_type":null或"零售|批发","customer_name":null或"新客户","warehouse_name":null或"新仓库","source_stock_out_order_no":null或"原出库单号","items":[{"product_query":null或"车型","color":null或"颜色","quantity":数量或null,"unit_price":数字或null,"frame_numbers":["车架号"],"remark":null或"备注"}]}。'
        "用户说“修改销售退货草稿、把销售退货售价改成3300、给销售退货单补车架号、把退货数量改成2辆”且是在修改已有草稿时属于销售退货草稿修改；缺单号或修改内容也要选择此工具，由工具追问；只更新草稿，不回库存。\n"
        '- sales_return_confirm -> sales_return_confirm，arguments {"order_no":null或"销售退货单号","query":null或"客户/车型/关键词"}。'
        "用户说“确认销售退货单、提交销售退货草稿、把 XSTH202605280001 正式退货、确认张三那张销售退货草稿”且是在确认已有草稿时属于销售退货确认；刚列出唯一草稿后说“确认这张销售退货草稿/提交这张退货草稿”时仍用此工具，order_no 可为空由上下文补全；缺单号或对象也要选择此工具，由工具追问；确认后会回库存并生成未结清应退货款记录。\n"
        '- sales_exchange_draft -> sales_exchange_draft_create，arguments {"business_type":"零售|批发","customer_name":null或"客户","warehouse_name":null或"仓库","source_stock_out_order_no":null或"原出库单号","items":[{"from_product_query":"换出车型","from_color":null或"换出颜色","to_product_query":"换入车型","to_color":null或"换入颜色","quantity":数量,"frame_numbers":["换出车架号"],"to_frame_numbers":["换入车架号"],"difference_amount":数字可正可负或0}]}。'
        "用户说“销售换货、客户换货、给客户换车、原销售车辆换成另一辆、把当前销售换货页面保存成草稿、这单先存草稿”且是在创建单据或保存当前销售换货表单时属于销售换货草稿；必须区分 from_* 和 to_*；客户补差额为正，退给客户差额为负；缺客户或换货明细也要选择此工具，由工具追问。"
        "如果用户说“以旧换新、旧车抵扣、旧车置换、置换新车”，这是一体化以旧换新能力边界，不要按销售换货处理，应输出 unknown。\n"
        "如果用户提到原出库单号要放 source_stock_out_order_no；如果没说，工具会尝试按客户、换出车型和车架号自动关联可换的原销售出库单，无法唯一判断时追问。\n"
        '- sales_exchange_draft_update -> sales_exchange_draft_update，arguments {"order_no":null或"销售换货单号","query":null或"客户/车型/关键词","business_type":null或"零售|批发","customer_name":null或"新客户","warehouse_name":null或"新仓库","source_stock_out_order_no":null或"原出库单号","items":[{"from_product_query":null或"换出车型","from_color":null或"换出颜色","to_product_query":null或"换入车型","to_color":null或"换入颜色","quantity":数量或null,"frame_numbers":["换出车架号"],"to_frame_numbers":["换入车架号"],"difference_amount":数字或null,"remark":null或"备注"}]}。'
        "用户说“修改销售换货草稿、把销售换货差额改成300、给销售换货单补换入车架号、把换入车改成红色劲客、把换货数量改成2辆”且是在修改已有草稿时属于销售换货草稿修改；缺单号或修改内容也要选择此工具，由工具追问；只更新草稿，不调整库存。\n"
        '- sales_exchange_confirm -> sales_exchange_confirm，arguments {"order_no":null或"销售换货单号","query":null或"客户/车型/关键词"}。'
        "用户说“确认销售换货单、提交销售换货草稿、把 XSHH202605280001 正式换货、确认张三那张销售换货草稿”且是在确认已有草稿时属于销售换货确认；刚列出唯一草稿后说“确认这张销售换货草稿/提交这张换货草稿”时仍用此工具，order_no 可为空由上下文补全；缺单号或对象也要选择此工具，由工具追问；确认后会调整换出/换入库存，并按差额生成补退差额记录。\n"
        '- stock_in -> stock_in_auto，arguments {"mode":"auto_stock_in"}。上传图片并明确说“入库/到货/收货/处理这些车”才用；上传图片但询问“库存有没有这辆车”要用 inventory_query；纯文字创建入库单用 stock_in_draft_create。\n'
        "续接规则：如果“当前待补全任务”不是无，并且用户是在补充缺失字段，必须沿用同一个 intent/tool_name，只在 arguments 里补充新字段。"
    )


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


def _extract_anthropic_message_content(body: dict[str, Any]) -> str | None:
    content = body.get("content")
    if not isinstance(content, list):
        return None
    parts: list[str] = []
    for item in content:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "text" and isinstance(item.get("text"), str):
            parts.append(item["text"])
    value = "\n".join(part.strip() for part in parts if part.strip())
    return value or None


def _format_model_http_error(*, response: httpx.Response, config: AssistantModelConfig) -> str:
    try:
        payload: Any = response.json()
    except ValueError:
        payload = None
    return format_assistant_provider_http_error(
        provider=config.provider,
        status_code=response.status_code,
        payload=payload,
        text=response.text,
        api_key=config.api_key,
    )


def _to_anthropic_messages(messages: list[dict[str, str]]) -> tuple[str | None, list[dict[str, str]]]:
    system_parts: list[str] = []
    converted: list[dict[str, str]] = []
    for message in messages:
        role = message.get("role")
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            continue
        if role == "system":
            system_parts.append(content)
            continue
        converted.append(
            {
                "role": "assistant" if role == "assistant" else "user",
                "content": content,
            }
        )
    return ("\n\n".join(system_parts) or None), converted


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
