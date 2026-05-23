from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assistant.application.business_query_agent_service import BusinessQueryAgentService
from app.modules.assistant.application.business_overview_agent_service import BusinessOverviewAgentService
from app.modules.assistant.application.context_layer import AssistantRuntimeContext
from app.modules.assistant.application.draft_agent_service import AssistantDraftAgentService
from app.modules.assistant.application.finance_query_agent_service import FinanceQueryAgentService
from app.modules.assistant.application.inventory_query_agent_service import InventoryQueryAgentService
from app.modules.assistant.application.memory_service import AssistantMemoryService
from app.modules.assistant.application.policy_engine import (
    AssistantPolicyEngine,
    AssistantToolPolicy,
)
from app.modules.assistant.application.stock_in_agent_service import (
    AssistantStockInAgentService,
    UploadedAssistantImage,
)
from app.modules.assistant.contracts.stock_in_agent import (
    AssistantAutoStockInOut,
    AssistantStockInPrepareOut,
)
from app.modules.audit.application.audit_log_service import log_audit_event
from app.modules.identity.domain.user import User

logger = logging.getLogger(__name__)

AssistantToolStatus = Literal["completed", "denied", "failed", "needs_confirmation"]


class InventoryLookupInput(BaseModel):
    query: str = Field(default="", max_length=500)
    scope: Literal["all", "filtered"] = "filtered"


class FinancialSummaryInput(BaseModel):
    period: Literal["today", "this_month", "last_month"] = "this_month"
    metric: Literal["income", "expense", "net_income", "profit", "unsettled"] = "net_income"


class FinanceDetailInput(BaseModel):
    period: Literal["today", "this_month", "last_month"] = "this_month"
    entry_type: Literal["全部", "收入", "支出"] = "全部"
    status: Literal["全部", "已结清", "未结清"] = "全部"
    query: str | None = Field(default=None, max_length=500)


class BusinessOverviewInput(BaseModel):
    period: Literal["today", "this_month", "last_month"] = "this_month"


class ProductLookupInput(BaseModel):
    query: str | None = Field(default=None, max_length=500)
    product_type: Literal["全部", "整车", "电池", "配件"] = "全部"
    include_cost: bool = False


class KnowledgeLookupInput(BaseModel):
    query: str = Field(default="", max_length=500)


class RiskBoundaryInput(BaseModel):
    action: str = Field(default="", max_length=200)
    reason: str = Field(default="", max_length=500)


class ProductCreateInput(BaseModel):
    product_type: Literal["整车", "电池", "配件"] = "整车"
    brand: str | None = Field(default=None, max_length=50)
    model_name: str | None = Field(default=None, max_length=100)
    compatible_model: str | None = Field(default=None, max_length=100)
    vehicle_category: Literal["两轮车", "三轮车"] | None = None
    vehicle_type: Literal["休闲", "三开", "半棚", "全棚"] | None = None
    motor_power: int | None = Field(default=None, ge=0)
    battery_spec: str | None = Field(default=None, max_length=50)
    colors: list[str] = Field(default_factory=list, max_length=20)
    cost_price: float | None = Field(default=None, ge=0)
    sale_price: float | None = Field(default=None, ge=0)
    wholesale_price: float | None = Field(default=None, ge=0)
    status: Literal["在售", "停售"] = "在售"


class WarehouseLookupInput(BaseModel):
    query: str | None = Field(default=None, max_length=500)


class PurchaseDetailInput(BaseModel):
    period: Literal["today", "this_month", "last_month"] = "this_month"
    document_type: Literal["全部", "采购下单", "入库单"] = "全部"
    status: str | None = Field(default=None, max_length=20)
    query: str | None = Field(default=None, max_length=500)


class SalesDetailInput(BaseModel):
    period: Literal["today", "this_month", "last_month"] = "this_month"
    status: str | None = Field(default=None, max_length=20)
    outbound_type: Literal["全部", "批发", "零售", "其他"] = "全部"
    query: str | None = Field(default=None, max_length=500)


class InventoryRiskInput(BaseModel):
    scope: Literal["summary", "low_stock", "out_of_stock", "missing_profile", "all"] = "all"
    query: str | None = Field(default=None, max_length=500)


class VehicleStatusLookupInput(BaseModel):
    query: str | None = Field(default=None, max_length=500)
    step: Literal[
        "payment",
        "profile",
        "inspection_dispatch",
        "inspection_return",
        "plate_selection",
        "completion",
    ] | None = None


class DocumentStatusLookupInput(BaseModel):
    query: str = Field(default="", max_length=500)


class CounterpartyLookupInput(BaseModel):
    query: str | None = Field(default=None, max_length=500)
    role: Literal["客户", "供应商", "经销商", "检测人", "检测场", "全部"] = "全部"


class CounterpartyCreateInput(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    role: Literal["客户", "供应商", "经销商", "检测人", "检测场"] | None = None
    subject_type: Literal["个人", "企业"] | None = None
    contact_name: str | None = Field(default=None, max_length=50)
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=255)
    remark: str | None = Field(default=None, max_length=500)


class ReceivablePayableLookupInput(BaseModel):
    entry_type: Literal["全部", "收入", "支出"] = "全部"
    counterparty_name: str | None = Field(default=None, max_length=100)


class TodoLookupInput(BaseModel):
    scope: Literal["all", "pending"] = "all"


class PurchaseOrderDraftItemInput(BaseModel):
    sku_id: str | None = Field(default=None, max_length=80)
    product_query: str | None = Field(default=None, max_length=200)
    color: str | None = Field(default=None, max_length=50)
    quantity: int | None = Field(default=None, gt=0, le=9999)
    unit_cost: float | None = Field(default=None, ge=0)
    remark: str | None = Field(default=None, max_length=200)


class PurchaseOrderDraftInput(BaseModel):
    supplier_name: str | None = Field(default=None, max_length=100)
    remark: str | None = Field(default=None, max_length=500)
    items: list[PurchaseOrderDraftItemInput] = Field(default_factory=list, max_length=50)


class StockOutDraftItemInput(BaseModel):
    sku_id: str | None = Field(default=None, max_length=80)
    product_query: str | None = Field(default=None, max_length=200)
    color: str | None = Field(default=None, max_length=50)
    quantity: int | None = Field(default=None, gt=0, le=9999)
    unit_price: float | None = Field(default=None, ge=0)
    remark: str | None = Field(default=None, max_length=200)


class StockOutDraftInput(BaseModel):
    outbound_type: Literal["批发", "零售", "其他"] = "批发"
    customer_name: str | None = Field(default=None, max_length=100)
    warehouse_name: str | None = Field(default=None, max_length=50)
    remark: str | None = Field(default=None, max_length=500)
    items: list[StockOutDraftItemInput] = Field(default_factory=list, max_length=50)


class StockInAutoInput(BaseModel):
    mode: Literal["auto_stock_in"] = "auto_stock_in"


@dataclass(frozen=True)
class AssistantToolExecutionRequest:
    message: str
    images: list[UploadedAssistantImage]
    supplier_name: str | None
    warehouse_name: str | None
    conversation_id: str | None
    runtime_context: AssistantRuntimeContext


@dataclass
class AssistantToolResult:
    status: AssistantToolStatus
    message: str
    data: dict[str, Any] = field(default_factory=dict)
    stock_in: AssistantStockInPrepareOut | None = None
    stock_in_auto: AssistantAutoStockInOut | None = None


ToolHandler = Callable[[dict[str, Any], AssistantToolExecutionRequest], Awaitable[AssistantToolResult]]


@dataclass(frozen=True)
class AssistantToolSpec:
    name: str
    intent: str
    description: str
    input_model: type[BaseModel]
    policy: AssistantToolPolicy
    handler_name: str


class AssistantToolGateway:
    def __init__(
        self,
        db: AsyncSession,
        current_user: User,
        *,
        stock_in_agent: AssistantStockInAgentService | None = None,
        inventory_query_agent: InventoryQueryAgentService | None = None,
        finance_query_agent: FinanceQueryAgentService | None = None,
        business_overview_agent: BusinessOverviewAgentService | None = None,
        business_query_agent: BusinessQueryAgentService | None = None,
        draft_agent: AssistantDraftAgentService | None = None,
        policy_engine: AssistantPolicyEngine | None = None,
    ) -> None:
        self.db = db
        self.current_user = current_user
        self.policy_engine = policy_engine or AssistantPolicyEngine()
        self.stock_in_agent = stock_in_agent or AssistantStockInAgentService(db, current_user)
        self.inventory_query_agent = inventory_query_agent or InventoryQueryAgentService(db, current_user)
        self.finance_query_agent = finance_query_agent or FinanceQueryAgentService(db, current_user)
        self.business_overview_agent = business_overview_agent or BusinessOverviewAgentService(db, current_user)
        self.business_query_agent = business_query_agent or BusinessQueryAgentService(db, current_user)
        self.draft_agent = draft_agent or AssistantDraftAgentService(db, current_user)
        self.memory = AssistantMemoryService(db, current_user)
        self._tools = self._build_tool_registry()

    @property
    def tools(self) -> dict[str, AssistantToolSpec]:
        return self._tools

    async def execute(
        self,
        *,
        tool_name: str,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        spec = self._tools.get(tool_name)
        if spec is None:
            result = AssistantToolResult(
                status="failed",
                message="这个能力还没有接入可执行工具。",
                data={"tool_name": tool_name},
            )
            await self._log_tool_call(spec=None, arguments=arguments, request=request, result=result)
            return result

        validated_arguments = self._validate_arguments(spec, arguments)
        if validated_arguments is None:
            result = AssistantToolResult(
                status="failed",
                message="工具参数不完整或格式不正确，请换一种说法再试。",
                data={"tool_name": spec.name},
            )
            await self._log_tool_call(spec=spec, arguments=arguments, request=request, result=result)
            return result

        policy_decision = self.policy_engine.evaluate(current_user=self.current_user, policy=spec.policy)
        if not policy_decision.allowed:
            result = AssistantToolResult(
                status="needs_confirmation" if policy_decision.requires_confirmation else "denied",
                message=policy_decision.reason or "当前账号不能执行这个 AI 工具。",
                data={"tool_name": spec.name, "risk_level": spec.policy.risk_level},
            )
            await self._log_tool_call(spec=spec, arguments=validated_arguments, request=request, result=result)
            return result

        idempotency_key = self._build_idempotency_key(spec, validated_arguments, request)
        if idempotency_key is not None:
            cached_result = await self._load_cached_tool_result(idempotency_key)
            if cached_result is not None:
                await self._log_tool_call(
                    spec=spec,
                    arguments=validated_arguments,
                    request=request,
                    result=cached_result,
                )
                return cached_result

        try:
            handler = getattr(self, spec.handler_name)
            result = await handler(validated_arguments, request)
        except Exception:
            logger.warning("assistant_tool_call_failed tool=%s", spec.name, exc_info=True)
            result = AssistantToolResult(
                status="failed",
                message="AI 工具执行失败，请稍后再试或换一种说法。",
                data={"tool_name": spec.name, "risk_level": spec.policy.risk_level},
            )

        if idempotency_key is not None and _can_cache_tool_result(result):
            await self._save_cached_tool_result(idempotency_key, result)
        await self._log_tool_call(spec=spec, arguments=validated_arguments, request=request, result=result)
        return result

    def _build_tool_registry(self) -> dict[str, AssistantToolSpec]:
        specs = (
            AssistantToolSpec(
                name="vehicle_inventory_lookup",
                intent="inventory_query",
                description="查询当前整车库存、按车型或颜色汇总库存。",
                input_model=InventoryLookupInput,
                policy=AssistantToolPolicy(required_permissions=("inventory.manage",), risk_level="L1"),
                handler_name="_handle_inventory_lookup",
            ),
            AssistantToolSpec(
                name="financial_summary_lookup",
                intent="finance_query",
                description="查询本月收入、支出、净收入和未结清金额。",
                input_model=FinancialSummaryInput,
                policy=AssistantToolPolicy(required_permissions=("finance.manage",), risk_level="L1"),
                handler_name="_handle_financial_summary",
            ),
            AssistantToolSpec(
                name="finance_detail_lookup",
                intent="finance_detail_query",
                description="查询经营收支流水明细、收入明细、支出明细和未结清记录列表。",
                input_model=FinanceDetailInput,
                policy=AssistantToolPolicy(required_permissions=("finance.manage",), risk_level="L1"),
                handler_name="_handle_finance_detail_lookup",
            ),
            AssistantToolSpec(
                name="business_overview_lookup",
                intent="business_overview",
                description="查询经营看板概况、待处理事项和库存风险。",
                input_model=BusinessOverviewInput,
                policy=AssistantToolPolicy(risk_level="L1"),
                handler_name="_handle_business_overview",
            ),
            AssistantToolSpec(
                name="product_info_lookup",
                intent="product_query",
                description="查询车型、商品资料、颜色规格、售价、批发价和商品状态。",
                input_model=ProductLookupInput,
                policy=AssistantToolPolicy(required_permissions=("inventory.manage",), risk_level="L1"),
                handler_name="_handle_product_info_lookup",
            ),
            AssistantToolSpec(
                name="knowledge_base_lookup",
                intent="knowledge_query",
                description="回答 ComeBike 系统使用方法、流程规则、AI 权限边界和业务操作说明。",
                input_model=KnowledgeLookupInput,
                policy=AssistantToolPolicy(risk_level="L0"),
                handler_name="_handle_knowledge_lookup",
            ),
            AssistantToolSpec(
                name="risk_boundary_guard",
                intent="risk_boundary",
                description="识别并阻断需要人工确认、审批流或原业务页面执行的高风险动作。",
                input_model=RiskBoundaryInput,
                policy=AssistantToolPolicy(risk_level="L4"),
                handler_name="_handle_risk_boundary_guard",
            ),
            AssistantToolSpec(
                name="product_create",
                intent="product_create",
                description="创建整车、电池或配件商品资料；整车会自动准备颜色组。",
                input_model=ProductCreateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inventory.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_product_create",
            ),
            AssistantToolSpec(
                name="warehouse_lookup",
                intent="warehouse_query",
                description="查询仓库列表、默认仓库、仓库联系人、电话和地址。",
                input_model=WarehouseLookupInput,
                policy=AssistantToolPolicy(risk_level="L1"),
                handler_name="_handle_warehouse_lookup",
            ),
            AssistantToolSpec(
                name="purchase_detail_lookup",
                intent="purchase_detail_query",
                description="查询采购下单和入库单明细，按期间、供应商、单号或状态过滤。",
                input_model=PurchaseDetailInput,
                policy=AssistantToolPolicy(required_permissions=("purchase.manage",), risk_level="L1"),
                handler_name="_handle_purchase_detail_lookup",
            ),
            AssistantToolSpec(
                name="sales_detail_lookup",
                intent="sales_detail_query",
                description="查询销售出库明细，按期间、客户、单号、出库类型或状态过滤。",
                input_model=SalesDetailInput,
                policy=AssistantToolPolicy(required_permissions=("sales.manage",), risk_level="L1"),
                handler_name="_handle_sales_detail_lookup",
            ),
            AssistantToolSpec(
                name="inventory_risk_lookup",
                intent="inventory_risk_query",
                description="查询低库存、缺货、资料缺失等库存风险明细。",
                input_model=InventoryRiskInput,
                policy=AssistantToolPolicy(required_permissions=("inventory.manage",), risk_level="L1"),
                handler_name="_handle_inventory_risk_lookup",
            ),
            AssistantToolSpec(
                name="vehicle_status_lookup",
                intent="vehicle_status_query",
                description="查询已出库车辆的交付进度、验车、选号、上牌和完成状态。",
                input_model=VehicleStatusLookupInput,
                policy=AssistantToolPolicy(required_permissions=("sales.manage",), risk_level="L1"),
                handler_name="_handle_vehicle_status_lookup",
            ),
            AssistantToolSpec(
                name="document_status_lookup",
                intent="document_status_query",
                description="按单号、客户、供应商或关键词查询采购、销售、财务单据状态。",
                input_model=DocumentStatusLookupInput,
                policy=AssistantToolPolicy(
                    any_permissions=("purchase.manage", "sales.manage", "finance.manage"),
                    risk_level="L1",
                ),
                handler_name="_handle_document_status_lookup",
            ),
            AssistantToolSpec(
                name="counterparty_lookup",
                intent="counterparty_query",
                description="查询客户、供应商、经销商、检测人和检测场等往来对象资料。",
                input_model=CounterpartyLookupInput,
                policy=AssistantToolPolicy(required_permissions=("counterparties.manage",), risk_level="L1"),
                handler_name="_handle_counterparty_lookup",
            ),
            AssistantToolSpec(
                name="counterparty_create",
                intent="counterparty_create",
                description="创建客户、供应商、经销商、检测人和检测场等往来对象资料。",
                input_model=CounterpartyCreateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("counterparties.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_counterparty_create",
            ),
            AssistantToolSpec(
                name="receivable_payable_lookup",
                intent="receivable_payable_query",
                description="查询应收、应付、欠款、未结清记录和账龄。",
                input_model=ReceivablePayableLookupInput,
                policy=AssistantToolPolicy(required_permissions=("finance.manage",), risk_level="L1"),
                handler_name="_handle_receivable_payable_lookup",
            ),
            AssistantToolSpec(
                name="todo_lookup",
                intent="todo_query",
                description="查询当前待办、待处理单据和需要跟进的事项。",
                input_model=TodoLookupInput,
                policy=AssistantToolPolicy(risk_level="L1"),
                handler_name="_handle_todo_lookup",
            ),
            AssistantToolSpec(
                name="purchase_order_draft_create",
                intent="purchase_order_draft",
                description="根据自然语言创建采购下单草稿，不确认下单、不生成应付。",
                input_model=PurchaseOrderDraftInput,
                policy=AssistantToolPolicy(
                    required_permissions=("purchase.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_purchase_order_draft_create",
            ),
            AssistantToolSpec(
                name="stock_out_draft_create",
                intent="stock_out_draft",
                description="根据自然语言创建销售出库草稿，不确认出库、不扣库存、不生成收款记录。",
                input_model=StockOutDraftInput,
                policy=AssistantToolPolicy(
                    required_permissions=("sales.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_stock_out_draft_create",
            ),
            AssistantToolSpec(
                name="stock_in_auto",
                intent="stock_in",
                description="识别车辆标签图片，匹配车型并通过采购入库服务完成入库。",
                input_model=StockInAutoInput,
                policy=AssistantToolPolicy(
                    required_permissions=("purchase.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_stock_in_auto",
            ),
        )
        return {spec.name: spec for spec in specs}

    def _validate_arguments(self, spec: AssistantToolSpec, arguments: dict[str, Any]) -> dict[str, Any] | None:
        try:
            return spec.input_model.model_validate(arguments).model_dump(mode="json")
        except ValidationError:
            logger.info("assistant_tool_arguments_invalid tool=%s arguments=%s", spec.name, arguments)
            return None

    async def _handle_inventory_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        query = str(arguments.get("query") or request.message)
        if request.images:
            message = await self.inventory_query_agent.answer_from_images(
                images=request.images,
                message=query,
            )
            return AssistantToolResult(
                status="completed",
                message=message,
                data={"query": query, "image_count": len(request.images)},
            )
        return AssistantToolResult(
            status="completed",
            message=await self.inventory_query_agent.answer(query),
            data={"query": query},
        )

    async def _handle_financial_summary(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.finance_query_agent.answer(request.message, arguments=arguments),
            data=arguments,
        )

    async def _handle_finance_detail_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_finance_detail(
                period=str(arguments.get("period") or "this_month"),
                entry_type=str(arguments.get("entry_type") or "全部"),
                status=str(arguments.get("status") or "全部"),
                query=arguments.get("query") or request.message,
            ),
            data=arguments,
        )

    async def _handle_business_overview(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_overview_agent.answer(),
            data=arguments,
        )

    async def _handle_product_info_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_product_info(
                query=arguments.get("query"),
                product_type=str(arguments.get("product_type") or "全部"),
                include_cost=bool(arguments.get("include_cost")),
            ),
            data=arguments,
        )

    async def _handle_knowledge_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        query = str(arguments.get("query") or request.message or "").strip()
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_knowledge(query=query),
            data={"query": query},
        )

    async def _handle_risk_boundary_guard(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        action = str(arguments.get("action") or request.message or "这个操作").strip()
        reason = str(arguments.get("reason") or "该动作可能修改关键业务数据").strip()
        return AssistantToolResult(
            status="needs_confirmation",
            message=(
                f"{action} 属于高风险操作，AI 助理不会直接执行。"
                f"{reason}，请到对应业务页面按权限、确认或审批流程处理。"
            ),
            data={
                "action": action,
                "reason": reason,
                "risk_level": "L4",
            },
        )

    async def _handle_product_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.create_product(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_warehouse_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_warehouses(
                query=arguments.get("query"),
            ),
            data=arguments,
        )

    async def _handle_purchase_detail_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_purchase_detail(
                period=str(arguments.get("period") or "this_month"),
                document_type=str(arguments.get("document_type") or "全部"),
                status=arguments.get("status"),
                query=arguments.get("query") or request.message,
            ),
            data=arguments,
        )

    async def _handle_sales_detail_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_sales_detail(
                period=str(arguments.get("period") or "this_month"),
                status=arguments.get("status"),
                outbound_type=str(arguments.get("outbound_type") or "全部"),
                query=arguments.get("query") or request.message,
            ),
            data=arguments,
        )

    async def _handle_inventory_risk_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_inventory_risk(
                scope=str(arguments.get("scope") or "all"),
                query=arguments.get("query") or request.message,
            ),
            data=arguments,
        )

    async def _handle_vehicle_status_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        query = str(arguments.get("query") or request.message or "").strip() or None
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_vehicle_status(
                query=query,
                step=arguments.get("step"),
            ),
            data={"query": query, "step": arguments.get("step")},
        )

    async def _handle_document_status_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        query = str(arguments.get("query") or request.message or "").strip()
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_document_status(query=query),
            data={"query": query},
        )

    async def _handle_counterparty_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        query = str(arguments.get("query") or request.message or "").strip() or None
        role = str(arguments.get("role") or "全部")
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_counterparty(
                query=query,
                role=None if role == "全部" else role,
            ),
            data={"query": query, "role": role},
        )

    async def _handle_counterparty_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.create_counterparty(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_receivable_payable_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_receivable_payable(
                entry_type=str(arguments.get("entry_type") or "全部"),
                counterparty_name=arguments.get("counterparty_name"),
            ),
            data=arguments,
        )

    async def _handle_todo_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_todos(),
            data=arguments,
        )

    async def _handle_purchase_order_draft_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.create_purchase_order_draft(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_stock_out_draft_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.create_stock_out_draft(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_stock_in_auto(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        stock_in_auto, stock_in = await self.stock_in_agent.auto_stock_in(
            images=request.images,
            message=request.message,
            supplier_name=request.supplier_name,
            warehouse_name=request.warehouse_name,
            conversation_id=request.conversation_id,
        )
        return AssistantToolResult(
            status="completed",
            message=stock_in_auto.message,
            data={
                "auto_status": stock_in_auto.status,
                "matched_count": stock_in.matched_count,
                "issue_count": stock_in.issue_count,
                "order_no": stock_in_auto.order_no,
            },
            stock_in=stock_in,
            stock_in_auto=stock_in_auto,
        )

    async def _log_tool_call(
        self,
        *,
        spec: AssistantToolSpec | None,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
        result: AssistantToolResult,
    ) -> None:
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="assistant.tool_call",
            resource_type="assistant_tool",
            resource_name=spec.name if spec is not None else str(arguments.get("tool_name") or "unknown"),
            summary=result.message[:120],
            detail={
                "tool_name": spec.name if spec is not None else None,
                "intent": spec.intent if spec is not None else None,
                "risk_level": spec.policy.risk_level if spec is not None else None,
                "write": spec.policy.write if spec is not None else None,
                "arguments": arguments,
                "status": result.status,
                "result": result.data,
                "conversation_id": request.conversation_id,
                "context": request.runtime_context.to_audit_detail(),
            },
        )

    def _build_idempotency_key(
        self,
        spec: AssistantToolSpec,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> str | None:
        if not spec.policy.write or spec.name == "stock_in_auto":
            return None
        payload = {
            "conversation_id": request.conversation_id,
            "tool_name": spec.name,
            "arguments": arguments,
        }
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    async def _load_cached_tool_result(self, idempotency_key: str) -> AssistantToolResult | None:
        cached = await self.memory.get_memory("assistant_tool_result", idempotency_key)
        if cached is None:
            return None
        status = cached.get("status")
        if status not in {"completed", "denied", "failed", "needs_confirmation"}:
            return None
        data = cached.get("data") if isinstance(cached.get("data"), dict) else {}
        data = {**data, "idempotency_hit": True}
        message = str(cached.get("message") or "这次请求已经处理过。")
        return AssistantToolResult(status=status, message=message, data=data)

    async def _save_cached_tool_result(self, idempotency_key: str, result: AssistantToolResult) -> None:
        await self.memory.upsert_memory(
            memory_type="assistant_tool_result",
            memory_key=idempotency_key,
            value={
                "status": result.status,
                "message": result.message,
                "data": result.data,
            },
            source="assistant_tool_gateway",
        )
        await self.db.flush()


def _can_cache_tool_result(result: AssistantToolResult) -> bool:
    if result.status != "completed":
        return False
    return not result.message.startswith("还不能")
