from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Awaitable, Callable, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assistant.application.business_query_agent_service import BusinessQueryAgentService
from app.modules.assistant.application.business_overview_agent_service import BusinessOverviewAgentService
from app.modules.assistant.application.context_layer import AssistantRuntimeContext
from app.modules.assistant.application.draft_agent_service import AssistantDraftAgentService, AssistantDraftToolResult
from app.modules.assistant.application.finance_query_agent_service import FinanceQueryAgentService
from app.modules.assistant.application.inventory_query_agent_service import InventoryQueryAgentService
from app.modules.assistant.application.knowledge_service import AssistantKnowledgeService
from app.modules.assistant.application.memory_service import AssistantMemoryService
from app.modules.assistant.application.policy_engine import (
    AssistantPolicyEngine,
    AssistantToolPolicy,
)
from app.modules.assistant.application.security import (
    contains_sensitive_value,
    redact_sensitive_data,
    redact_sensitive_text,
)
from app.modules.assistant.application.stock_in_agent_service import (
    AssistantStockInAgentService,
    UploadedAssistantImage,
)
from app.modules.assistant.application.tools.normalizers import normalize_tool_arguments
from app.modules.assistant.contracts.stock_in_agent import (
    AssistantAutoStockInOut,
    AssistantStockInPrepareOut,
)
from app.modules.assistant.contracts.main_agent import AssistantDraftOrderOut
from app.modules.audit.application.audit_log_service import log_audit_event
from app.modules.files.application.upload_policy import (
    UploadPurpose,
    required_permission_for_purpose,
    resolve_upload_policy,
)
from app.modules.identity.domain.user import User
from app.shared.security.permissions import has_permission

logger = logging.getLogger(__name__)

AssistantToolStatus = Literal["completed", "denied", "failed", "needs_confirmation"]

PASSWORD_SUBMISSION_TOOL_NAMES = frozenset(
    {
        "profile_password_update",
        "admin_user_create",
        "admin_user_password_reset",
        "platform_company_create",
        "platform_company_admin_password_reset",
    }
)


class InventoryLookupInput(BaseModel):
    query: str | None = Field(default=None, max_length=500)
    scope: Literal["all", "filtered"] = "filtered"
    include_available_frame_numbers: bool = False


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
    mode: Literal["overview", "trend"] = "overview"
    trend_period: Literal["month", "week"] = "month"


class ProductLookupInput(BaseModel):
    query: str | None = Field(default=None, max_length=500)
    product_type: Literal["全部", "整车", "电池", "配件"] = "全部"
    include_cost: bool = False


class ProductBrandLookupInput(BaseModel):
    product_type: Literal["全部", "整车", "电池", "配件"] = "全部"


class KnowledgeLookupInput(BaseModel):
    query: str = Field(default="", max_length=500)
    mode: Literal["answer", "list"] = "answer"
    source: Literal["全部", "内置", "自定义"] = "全部"


class FileUploadPolicyInput(BaseModel):
    purpose: Literal["全部", "车辆图片", "头像", "财务附件", "往来对象附件"] = "全部"
    include_permission: bool = True


_UPLOAD_PURPOSE_BY_LABEL: dict[str, UploadPurpose] = {
    "车辆图片": "vehicle_image",
    "头像": "profile_avatar",
    "财务附件": "financial_attachment",
    "往来对象附件": "counterparty_attachment",
}
_UPLOAD_PURPOSE_LABELS: dict[UploadPurpose, str] = {
    "vehicle_image": "车辆图片",
    "profile_avatar": "头像",
    "financial_attachment": "财务附件",
    "counterparty_attachment": "往来对象附件",
}
_UPLOAD_PERMISSION_LABELS = {
    "inventory.manage": "库存权限",
    "finance.manage": "财务权限",
    "counterparties.manage": "往来单位权限",
}
_CONTENT_TYPE_LABELS = {
    "application/pdf": "pdf",
    "application/msword": "Word",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "Word",
    "application/vnd.ms-excel": "Excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "Excel",
    "text/plain": "txt",
    "text/csv": "csv",
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


class KnowledgeCreateInput(BaseModel):
    key: str | None = Field(default=None, max_length=80)
    title: str | None = Field(default=None, max_length=120)
    content: str | None = Field(default=None, max_length=4000)
    tags: list[str] = Field(default_factory=list, max_length=20)


class KnowledgeDeleteInput(BaseModel):
    key: str | None = Field(default=None, max_length=120)
    query: str | None = Field(default=None, max_length=200)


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
    image_url: str | None = Field(default=None, max_length=1024)
    status: Literal["在售", "停售"] = "在售"


class ProductUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    product_type: Literal["全部", "整车", "电池", "配件"] = "全部"
    brand: str | None = Field(default=None, max_length=50)
    model_name: str | None = Field(default=None, max_length=100)
    compatible_model: str | None = Field(default=None, max_length=100)
    vehicle_category: Literal["两轮车", "三轮车"] | None = None
    vehicle_type: Literal["休闲", "三开", "半棚", "全棚"] | None = None
    motor_power: int | None = Field(default=None, ge=0)
    battery_spec: str | None = Field(default=None, max_length=50)
    stock_warning: int | None = Field(default=None, ge=0)
    cost_price: float | None = Field(default=None, ge=0)
    sale_price: float | None = Field(default=None, ge=0)
    wholesale_price: float | None = Field(default=None, ge=0)
    image_url: str | None = Field(default=None, max_length=1024)
    status: Literal["在售", "停售"] | None = None


class ProductDeleteInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    product_type: Literal["全部", "整车", "电池", "配件"] = "全部"


class VehicleTypeOrderLookupInput(BaseModel):
    pass


class VehicleTypeOrderUpdateInput(BaseModel):
    ordered_types: list[Literal["三开", "休闲", "半棚", "全棚"]] = Field(default_factory=list, max_length=4)
    move_key: Literal["三开", "休闲", "半棚", "全棚"] | None = None
    position: int | None = Field(default=None, ge=1, le=4)


class ColorGroupLookupInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    brand: str | None = Field(default=None, max_length=50)


class ColorGroupCreateInput(BaseModel):
    brand: str | None = Field(default=None, max_length=50)
    name: str | None = Field(default=None, max_length=50)
    colors: list[str] = Field(default_factory=list, max_length=50)


class ColorGroupUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    lookup_brand: str | None = Field(default=None, max_length=50)
    brand: str | None = Field(default=None, max_length=50)
    name: str | None = Field(default=None, max_length=50)
    colors: list[str] = Field(default_factory=list, max_length=50)
    add_colors: list[str] = Field(default_factory=list, max_length=50)
    remove_colors: list[str] = Field(default_factory=list, max_length=50)


class ColorGroupDeleteInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    lookup_brand: str | None = Field(default=None, max_length=50)


class WarehouseLookupInput(BaseModel):
    query: str | None = Field(default=None, max_length=500)


class WarehouseCreateInput(BaseModel):
    name: str | None = Field(default=None, max_length=50)
    contact_name: str | None = Field(default=None, max_length=50)
    contact_phone: str | None = Field(default=None, max_length=30)
    address: str | None = Field(default=None, max_length=200)
    status: Literal["启用", "停用"] = "启用"
    is_default: bool = False
    remark: str | None = Field(default=None, max_length=500)


class WarehouseUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=100)
    name: str | None = Field(default=None, max_length=50)
    contact_name: str | None = Field(default=None, max_length=50)
    contact_phone: str | None = Field(default=None, max_length=30)
    address: str | None = Field(default=None, max_length=200)
    status: Literal["启用", "停用"] | None = None
    is_default: bool | None = None
    remark: str | None = Field(default=None, max_length=500)


class WarehouseDeleteInput(BaseModel):
    query: str | None = Field(default=None, max_length=100)


class InventoryUnitTransferInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    frame_numbers: list[str] = Field(default_factory=list, max_length=100)
    target_warehouse_name: str | None = Field(default=None, max_length=50)
    remark: str | None = Field(default=None, max_length=200)


class InventoryStocktakeInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    product_query: str | None = Field(default=None, max_length=200)
    sku_id: str | None = Field(default=None, max_length=80)
    color: str | None = Field(default=None, max_length=50)
    actual_quantity: int | None = Field(default=None, ge=0, le=9999)
    frame_numbers: list[str] = Field(default_factory=list, max_length=200)
    remark: str | None = Field(default=None, max_length=200)


class PurchaseDetailInput(BaseModel):
    period: Literal["today", "this_month", "last_month"] = "this_month"
    document_type: Literal["全部", "采购下单", "入库单", "采购退货", "采购换货"] = "全部"
    mode: Literal["detail", "summary"] = "detail"
    status: str | None = Field(default=None, max_length=20)
    query: str | None = Field(default=None, max_length=500)


class SalesDetailInput(BaseModel):
    period: Literal["today", "this_month", "last_month"] = "this_month"
    document_type: Literal["全部", "销售出库", "销售退货", "销售换货"] = "全部"
    mode: Literal["detail", "summary", "returnable"] = "detail"
    status: str | None = Field(default=None, max_length=20)
    outbound_type: Literal["全部", "批发", "零售", "其他"] = "全部"
    query: str | None = Field(default=None, max_length=500)


class InventoryRiskInput(BaseModel):
    scope: Literal["summary", "low_stock", "out_of_stock", "missing_profile", "all"] = "all"
    query: str | None = Field(default=None, max_length=500)

    @field_validator("scope", mode="before")
    @classmethod
    def normalize_scope(cls, value: Any) -> str:
        if value is None:
            return "all"
        text = str(value).strip()
        if text in {"summary", "low_stock", "out_of_stock", "missing_profile", "all"}:
            return text
        if any(token in text for token in ("资料不全", "资料缺失", "缺资料", "缺图片", "没图片", "缺价格", "没价格")):
            return "missing_profile"
        if any(token in text for token in ("断货", "没货", "缺货", "售罄", "无库存")):
            return "out_of_stock"
        if any(token in text for token in ("低库存", "快没了", "快没货", "快断货", "预警")):
            return "low_stock"
        if any(token in text for token in ("概况", "摘要", "summary")):
            return "summary"
        if any(token in text for token in ("全部", "所有", "风险", "问题", "all")):
            return "all"
        return text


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


class InspectionPendingVehicleLookupInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)


class InspectionTaskLookupInput(BaseModel):
    status: Literal["全部", "scheduled", "in_progress", "completed", "canceled"] = "全部"


class PlateVehicleLookupInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    status: Literal["全部", "pending", "numbered", "plated", "unplated"] = "全部"


class VehicleInspectionTaskCreateInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    frame_numbers: list[str] = Field(default_factory=list, max_length=50)
    inspection_site_name: str | None = Field(default=None, max_length=100)
    inspector_name: str | None = Field(default=None, max_length=100)
    scheduled_at: datetime | None = None
    remark: str | None = Field(default=None, max_length=500)


class VehicleInspectionCancelInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    frame_number: str | None = Field(default=None, max_length=30)


class VehicleOwnerBindInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    frame_number: str | None = Field(default=None, max_length=30)
    owner_name: str | None = Field(default=None, max_length=100)


class VehiclePlateUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    frame_number: str | None = Field(default=None, max_length=30)
    action: Literal["number_picked", "record_plate", "ship_plate"] | None = None
    plate_number: str | None = Field(default=None, max_length=20)


class VehiclePlateScheduleUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    frame_number: str | None = Field(default=None, max_length=30)
    scheduled_at: datetime | None = None
    inspection_site_name: str | None = Field(default=None, max_length=100)
    clear_schedule: bool = False


class VehiclePlateRevertInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    frame_number: str | None = Field(default=None, max_length=30)
    action: Literal["revert_number_picked", "revert_plate_number", "revert_plate_shipment"] | None = None


class VehicleInspectionResultUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    frame_number: str | None = Field(default=None, max_length=30)
    result: Literal["passed", "failed"] | None = None
    result_remark: str | None = Field(default=None, max_length=500)


class VehicleInspectionResultRevertInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    frame_number: str | None = Field(default=None, max_length=30)


class DocumentStatusLookupInput(BaseModel):
    query: str = Field(default="", max_length=500)


class DocumentListLookupInput(BaseModel):
    scope: Literal["全部", "采购", "销售"] = "全部"
    period: Literal["today", "this_month", "last_month"] = "this_month"
    status: str | None = Field(default=None, max_length=50)
    query: str | None = Field(default=None, max_length=200)
    business_type: Literal["全部", "零售", "批发"] = "全部"


class DocumentDraftDeleteInput(BaseModel):
    document_type: Literal[
        "全部",
        "入库",
        "采购下单",
        "采购退货",
        "采购换货",
        "销售出库",
        "销售退货",
        "销售换货",
    ] = "全部"
    query: str | None = Field(default=None, max_length=200)
    order_no: str | None = Field(default=None, max_length=30)


class CounterpartyLookupInput(BaseModel):
    query: str | None = Field(default=None, max_length=500)
    role: Literal["客户", "供应商", "经销商", "检测人", "检测场", "全部"] = "全部"
    include_identity: bool = False


class CounterpartyCreateInput(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    role: Literal["客户", "供应商", "经销商", "检测人", "检测场"] | None = None
    subject_type: Literal["个人", "企业"] | None = None
    contact_name: str | None = Field(default=None, max_length=50)
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=255)
    id_card_number: str | None = Field(default=None, max_length=500)
    id_card_front_key: str | None = Field(default=None, max_length=500)
    id_card_front_url: str | None = Field(default=None, max_length=1024)
    id_card_back_key: str | None = Field(default=None, max_length=500)
    id_card_back_url: str | None = Field(default=None, max_length=1024)
    remark: str | None = Field(default=None, max_length=500)


class CounterpartyUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=100)
    lookup_role: Literal["客户", "供应商", "经销商", "检测人", "检测场", "全部"] = "全部"
    name: str | None = Field(default=None, max_length=100)
    subject_type: Literal["个人", "企业"] | None = None
    roles: list[Literal["客户", "供应商", "经销商", "检测人", "检测场"]] = Field(default_factory=list, max_length=5)
    contact_name: str | None = Field(default=None, max_length=50)
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=255)
    id_card_number: str | None = Field(default=None, max_length=500)
    id_card_front_key: str | None = Field(default=None, max_length=500)
    id_card_front_url: str | None = Field(default=None, max_length=1024)
    id_card_back_key: str | None = Field(default=None, max_length=500)
    id_card_back_url: str | None = Field(default=None, max_length=1024)
    remark: str | None = Field(default=None, max_length=500)
    status: Literal["启用", "停用"] | None = None


class CounterpartyDeleteInput(BaseModel):
    query: str | None = Field(default=None, max_length=100)
    lookup_role: Literal["客户", "供应商", "经销商", "检测人", "检测场", "全部"] = "全部"


class ReceivablePayableLookupInput(BaseModel):
    entry_type: Literal["全部", "收入", "支出"] = "全部"
    counterparty_name: str | None = Field(default=None, max_length=100)


class FinancialStatementInput(BaseModel):
    counterparty_name: str | None = Field(default=None, max_length=100)
    period: Literal["全部", "today", "this_month", "last_month"] = "this_month"


class FinancialRecordCreateInput(BaseModel):
    entry_type: Literal["收入", "支出"] | None = None
    category: str | None = Field(default=None, max_length=50)
    amount: float | None = Field(default=None, gt=0)
    account_name: str | None = Field(default=None, max_length=50)
    counterparty_name: str | None = Field(default=None, max_length=100)
    handler_name: str | None = Field(default=None, max_length=50)
    payment_method: str | None = Field(default=None, max_length=30)
    status: Literal["已结清", "未结清"] = "已结清"
    remark: str | None = Field(default=None, max_length=500)


class FinancialRecordUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    record_no: str | None = Field(default=None, max_length=30)
    related_order_no: str | None = Field(default=None, max_length=30)
    entry_type: Literal["收入", "支出"] | None = None
    category: str | None = Field(default=None, max_length=50)
    amount: float | None = Field(default=None, gt=0)
    account_name: str | None = Field(default=None, max_length=50)
    counterparty_name: str | None = Field(default=None, max_length=100)
    handler_name: str | None = Field(default=None, max_length=50)
    payment_method: str | None = Field(default=None, max_length=30)
    status: Literal["已结清", "未结清"] | None = None
    remark: str | None = Field(default=None, max_length=500)


class FinancialRecordDeleteInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    record_no: str | None = Field(default=None, max_length=30)
    related_order_no: str | None = Field(default=None, max_length=30)


class FinancialRecordPayInput(BaseModel):
    entry_type: Literal["收入", "支出"] | None = None
    query: str | None = Field(default=None, max_length=200)
    record_no: str | None = Field(default=None, max_length=30)
    related_order_no: str | None = Field(default=None, max_length=30)
    counterparty_name: str | None = Field(default=None, max_length=100)
    amount: float | None = Field(default=None, ge=0)
    payment_method: str | None = Field(default=None, max_length=30)
    account_name: str | None = Field(default=None, max_length=50)
    pay_full: bool = True


class AccountLookupInput(BaseModel):
    query: str | None = Field(default=None, max_length=100)


class AccountTransactionLookupInput(BaseModel):
    query: str | None = Field(default=None, max_length=100)
    limit: int = Field(default=8, ge=1, le=20)


class AccountCreateInput(BaseModel):
    name: str | None = Field(default=None, max_length=50)
    account_type: Literal["银行卡", "微信", "支付宝", "现金", "其他"] | None = None
    institution_name: str | None = Field(default=None, max_length=100)
    account_holder: str | None = Field(default=None, max_length=50)
    initial_balance: float | None = Field(default=0, ge=0)
    status: Literal["启用", "停用"] = "启用"
    remark: str | None = Field(default=None, max_length=500)


class AccountUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=100)
    name: str | None = Field(default=None, max_length=50)
    account_type: Literal["银行卡", "微信", "支付宝", "现金", "其他"] | None = None
    institution_name: str | None = Field(default=None, max_length=100)
    account_holder: str | None = Field(default=None, max_length=50)
    status: Literal["启用", "停用"] | None = None
    remark: str | None = Field(default=None, max_length=500)


class AccountAdjustInputModel(BaseModel):
    query: str | None = Field(default=None, max_length=100)
    entry_type: Literal["收入", "支出"] | None = None
    amount: float | None = Field(default=None, gt=0)
    occurred_at: datetime | None = None
    remark: str | None = Field(default=None, max_length=500)


class AdminUserLookupInput(BaseModel):
    query: str | None = Field(default=None, max_length=100)
    role: Literal["全部", "超级管理员", "店长", "销售", "财务", "仓管"] = "全部"
    permission: str | None = Field(default=None, max_length=80)


class AdminUserCreateInput(BaseModel):
    username: str | None = Field(default=None, min_length=3, max_length=50)
    password: str | None = Field(default=None, min_length=6, max_length=64)
    real_name: str | None = Field(default=None, min_length=1, max_length=50)
    phone: str | None = Field(default=None, max_length=30)
    role: Literal["超级管理员", "店长", "销售", "财务", "仓管"] = "店长"
    status: Literal["启用", "停用"] = "启用"


class AdminUserUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=100)
    real_name: str | None = Field(default=None, min_length=1, max_length=50)
    phone: str | None = Field(default=None, max_length=30)
    role: Literal["超级管理员", "店长", "销售", "财务", "仓管"] | None = None
    status: Literal["启用", "停用"] | None = None


class AdminUserPasswordResetInput(BaseModel):
    query: str | None = Field(default=None, max_length=100)
    password: str | None = Field(default=None, min_length=6, max_length=64)


class AdminUserPermissionUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=100)
    action: Literal["add", "remove", "set"] | None = None
    permission_names: list[str] | None = Field(default=None, max_length=20)
    permissions: list[str] | None = Field(default=None, max_length=20)


class AuditLogLookupInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    action: str | None = Field(default=None, max_length=40)
    resource_type: str | None = Field(default=None, max_length=80)


class BusinessSettingsLookupInput(BaseModel):
    scope: Literal["all", "stock_warning", "finance_categories", "payment_methods"] = "all"


class PlatformCompanyLookupInput(BaseModel):
    query: str | None = Field(default=None, max_length=100)
    access_status: Literal["全部", "试用", "正式", "停用"] = "全部"


class PlatformCompanyCreateInput(BaseModel):
    company_name: str | None = Field(default=None, max_length=100)
    username: str | None = Field(default=None, max_length=50)
    phone: str | None = Field(default=None, max_length=30)
    password: str | None = Field(default=None, min_length=6, max_length=64)
    real_name: str | None = Field(default=None, max_length=50)
    access_status: Literal["试用", "正式", "停用"] = "试用"
    trial_days: int | None = Field(default=7, ge=1, le=365)
    trial_ends_at: datetime | None = None
    note: str | None = Field(default=None, max_length=500)


class PlatformCompanyUpdateInput(BaseModel):
    company_id: str | None = Field(default=None, max_length=80)
    query: str | None = Field(default=None, max_length=100)
    company_name: str | None = Field(default=None, max_length=100)
    access_status: Literal["试用", "正式", "停用"] | None = None
    trial_ends_at: datetime | None = None
    note: str | None = Field(default=None, max_length=500)


class PlatformCompanyAdminPasswordResetInput(BaseModel):
    company_id: str | None = Field(default=None, max_length=80)
    query: str | None = Field(default=None, max_length=100)
    password: str | None = Field(default=None, min_length=6, max_length=64)


class BusinessSettingsUpdateInput(BaseModel):
    default_stock_warning: int | None = Field(default=None, ge=0, le=999)
    finance_income_categories: list[str] | None = Field(default=None, max_length=50)
    finance_expense_categories: list[str] | None = Field(default=None, max_length=50)
    finance_payment_methods: list[str] | None = Field(default=None, max_length=50)
    add_income_categories: list[str] = Field(default_factory=list, max_length=20)
    add_expense_categories: list[str] = Field(default_factory=list, max_length=20)
    add_payment_methods: list[str] = Field(default_factory=list, max_length=20)
    remove_income_categories: list[str] = Field(default_factory=list, max_length=20)
    remove_expense_categories: list[str] = Field(default_factory=list, max_length=20)
    remove_payment_methods: list[str] = Field(default_factory=list, max_length=20)


class NavigationOrderLookupInput(BaseModel):
    pass


class NavigationOrderUpdateInput(BaseModel):
    ordered_items: list[str] = Field(default_factory=list, max_length=20)
    move_item: str | None = Field(default=None, max_length=50)
    position: int | None = Field(default=None, ge=1, le=20)


class TodoLookupInput(BaseModel):
    scope: Literal["all", "pending"] = "all"


class ProfileLookupInput(BaseModel):
    scope: Literal["self"] = "self"


class ProfileUpdateInput(BaseModel):
    real_name: str | None = Field(default=None, max_length=50)
    phone: str | None = Field(default=None, max_length=30)
    company_name: str | None = Field(default=None, max_length=100)


class ProfilePasswordUpdateInput(BaseModel):
    current_password: str | None = Field(default=None, min_length=1, max_length=64)
    new_password: str | None = Field(default=None, min_length=6, max_length=64)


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


class PurchaseOrderDraftUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    order_no: str | None = Field(default=None, max_length=30)
    supplier_name: str | None = Field(default=None, max_length=100)
    remark: str | None = Field(default=None, max_length=500)
    items: list[PurchaseOrderDraftItemInput] = Field(default_factory=list, max_length=50)


class PurchaseOrderConfirmInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    order_no: str | None = Field(default=None, max_length=30)


class PurchaseReturnDraftItemInput(BaseModel):
    sku_id: str | None = Field(default=None, max_length=80)
    product_query: str | None = Field(default=None, max_length=200)
    color: str | None = Field(default=None, max_length=50)
    quantity: int | None = Field(default=None, gt=0, le=9999)
    unit_cost: float | None = Field(default=None, ge=0)
    frame_numbers: list[str] = Field(default_factory=list, max_length=200)
    remark: str | None = Field(default=None, max_length=200)


class PurchaseReturnDraftInput(BaseModel):
    supplier_name: str | None = Field(default=None, max_length=100)
    warehouse_name: str | None = Field(default=None, max_length=50)
    remark: str | None = Field(default=None, max_length=500)
    items: list[PurchaseReturnDraftItemInput] = Field(default_factory=list, max_length=50)


class PurchaseReturnDraftUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    order_no: str | None = Field(default=None, max_length=30)
    supplier_name: str | None = Field(default=None, max_length=100)
    warehouse_name: str | None = Field(default=None, max_length=50)
    remark: str | None = Field(default=None, max_length=500)
    items: list[PurchaseReturnDraftItemInput] = Field(default_factory=list, max_length=50)


class PurchaseReturnConfirmInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    order_no: str | None = Field(default=None, max_length=30)


class PurchaseExchangeDraftItemInput(BaseModel):
    from_sku_id: str | None = Field(default=None, max_length=80)
    from_product_query: str | None = Field(default=None, max_length=200)
    from_color: str | None = Field(default=None, max_length=50)
    to_sku_id: str | None = Field(default=None, max_length=80)
    to_product_query: str | None = Field(default=None, max_length=200)
    to_color: str | None = Field(default=None, max_length=50)
    quantity: int | None = Field(default=None, gt=0, le=9999)
    difference_amount: float | None = None
    remark: str | None = Field(default=None, max_length=200)


class PurchaseExchangeDraftInput(BaseModel):
    supplier_name: str | None = Field(default=None, max_length=100)
    warehouse_name: str | None = Field(default=None, max_length=50)
    remark: str | None = Field(default=None, max_length=500)
    items: list[PurchaseExchangeDraftItemInput] = Field(default_factory=list, max_length=50)


class PurchaseExchangeDraftUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    order_no: str | None = Field(default=None, max_length=30)
    supplier_name: str | None = Field(default=None, max_length=100)
    warehouse_name: str | None = Field(default=None, max_length=50)
    remark: str | None = Field(default=None, max_length=500)
    items: list[PurchaseExchangeDraftItemInput] = Field(default_factory=list, max_length=50)


class PurchaseExchangeConfirmInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    order_no: str | None = Field(default=None, max_length=30)


class StockOutDraftItemInput(BaseModel):
    sku_id: str | None = Field(default=None, max_length=80)
    product_query: str | None = Field(default=None, max_length=200)
    color: str | None = Field(default=None, max_length=50)
    quantity: int | None = Field(default=None, gt=0, le=9999)
    unit_price: float | None = Field(default=None, ge=0)
    frame_numbers: list[str] = Field(default_factory=list, max_length=200)
    remark: str | None = Field(default=None, max_length=200)


class StockOutDraftInput(BaseModel):
    outbound_type: Literal["批发", "零售", "其他"] = "批发"
    customer_name: str | None = Field(default=None, max_length=100)
    warehouse_name: str | None = Field(default=None, max_length=50)
    remark: str | None = Field(default=None, max_length=500)
    items: list[StockOutDraftItemInput] = Field(default_factory=list, max_length=50)


class StockOutDraftUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    order_no: str | None = Field(default=None, max_length=30)
    outbound_type: Literal["批发", "零售", "其他"] | None = None
    customer_name: str | None = Field(default=None, max_length=100)
    warehouse_name: str | None = Field(default=None, max_length=50)
    remark: str | None = Field(default=None, max_length=500)
    items: list[StockOutDraftItemInput] = Field(default_factory=list, max_length=50)


class StockOutConfirmInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    order_no: str | None = Field(default=None, max_length=30)


class SalesReturnDraftItemInput(BaseModel):
    sku_id: str | None = Field(default=None, max_length=80)
    product_query: str | None = Field(default=None, max_length=200)
    color: str | None = Field(default=None, max_length=50)
    quantity: int | None = Field(default=None, gt=0, le=9999)
    unit_price: float | None = Field(default=None, ge=0)
    frame_numbers: list[str] = Field(default_factory=list, max_length=200)
    remark: str | None = Field(default=None, max_length=200)


class SalesReturnDraftInput(BaseModel):
    business_type: Literal["批发", "零售"] = "零售"
    source_stock_out_order_id: str | None = Field(default=None, max_length=80)
    source_stock_out_order_no: str | None = Field(default=None, max_length=30)
    customer_name: str | None = Field(default=None, max_length=100)
    warehouse_name: str | None = Field(default=None, max_length=50)
    remark: str | None = Field(default=None, max_length=500)
    items: list[SalesReturnDraftItemInput] = Field(default_factory=list, max_length=50)


class SalesReturnDraftUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    order_no: str | None = Field(default=None, max_length=30)
    business_type: Literal["批发", "零售"] | None = None
    source_stock_out_order_id: str | None = Field(default=None, max_length=80)
    source_stock_out_order_no: str | None = Field(default=None, max_length=30)
    customer_name: str | None = Field(default=None, max_length=100)
    warehouse_name: str | None = Field(default=None, max_length=50)
    remark: str | None = Field(default=None, max_length=500)
    items: list[SalesReturnDraftItemInput] = Field(default_factory=list, max_length=50)


class SalesReturnConfirmInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    order_no: str | None = Field(default=None, max_length=30)


class SalesExchangeDraftItemInput(BaseModel):
    from_sku_id: str | None = Field(default=None, max_length=80)
    from_product_query: str | None = Field(default=None, max_length=200)
    from_color: str | None = Field(default=None, max_length=50)
    to_sku_id: str | None = Field(default=None, max_length=80)
    to_product_query: str | None = Field(default=None, max_length=200)
    to_color: str | None = Field(default=None, max_length=50)
    quantity: int | None = Field(default=None, gt=0, le=9999)
    frame_numbers: list[str] = Field(default_factory=list, max_length=200)
    to_frame_numbers: list[str] = Field(default_factory=list, max_length=200)
    difference_amount: float | None = None
    remark: str | None = Field(default=None, max_length=200)


class SalesExchangeDraftInput(BaseModel):
    business_type: Literal["批发", "零售"] = "零售"
    source_stock_out_order_id: str | None = Field(default=None, max_length=80)
    source_stock_out_order_no: str | None = Field(default=None, max_length=30)
    customer_name: str | None = Field(default=None, max_length=100)
    warehouse_name: str | None = Field(default=None, max_length=50)
    remark: str | None = Field(default=None, max_length=500)
    items: list[SalesExchangeDraftItemInput] = Field(default_factory=list, max_length=50)


class SalesExchangeDraftUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    order_no: str | None = Field(default=None, max_length=30)
    business_type: Literal["批发", "零售"] | None = None
    source_stock_out_order_id: str | None = Field(default=None, max_length=80)
    source_stock_out_order_no: str | None = Field(default=None, max_length=30)
    customer_name: str | None = Field(default=None, max_length=100)
    warehouse_name: str | None = Field(default=None, max_length=50)
    remark: str | None = Field(default=None, max_length=500)
    items: list[SalesExchangeDraftItemInput] = Field(default_factory=list, max_length=50)


class SalesExchangeConfirmInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    order_no: str | None = Field(default=None, max_length=30)


class StockInConfirmInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    order_no: str | None = Field(default=None, max_length=30)


class StockInDraftItemInput(BaseModel):
    sku_id: str | None = Field(default=None, max_length=80)
    product_query: str | None = Field(default=None, max_length=200)
    color: str | None = Field(default=None, max_length=50)
    quantity: int | None = Field(default=None, gt=0, le=9999)
    unit_cost: float | None = Field(default=None, ge=0)
    frame_numbers: list[str] = Field(default_factory=list, max_length=200)


class StockInDraftInput(BaseModel):
    supplier_name: str | None = Field(default=None, max_length=100)
    warehouse_name: str | None = Field(default=None, max_length=50)
    items: list[StockInDraftItemInput] = Field(default_factory=list, max_length=50)


class StockInDraftUpdateInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    order_no: str | None = Field(default=None, max_length=30)
    supplier_name: str | None = Field(default=None, max_length=100)
    warehouse_name: str | None = Field(default=None, max_length=50)
    items: list[StockInDraftItemInput] = Field(default_factory=list, max_length=50)


class PurchaseOrderMarkInboundInput(BaseModel):
    query: str | None = Field(default=None, max_length=200)
    order_no: str | None = Field(default=None, max_length=30)


class StockInAutoInput(BaseModel):
    mode: Literal["auto_stock_in"] = "auto_stock_in"


class AssistantToolStandardOutput(BaseModel):
    status: AssistantToolStatus
    message: str
    data: dict[str, Any] = Field(default_factory=dict)
    stock_in: dict[str, Any] | None = None
    stock_in_auto: dict[str, Any] | None = None
    draft_order: dict[str, Any] | None = None


def _format_file_upload_policy_answer(
    *,
    purpose: str,
    current_user: User,
    include_permission: bool,
) -> str:
    selected_purposes = _select_upload_purposes(purpose)
    lines = ["系统当前支持这些上传用途："] if len(selected_purposes) > 1 else []
    for index, item in enumerate(selected_purposes, start=1):
        label = _UPLOAD_PURPOSE_LABELS[item]
        _, allowed_content_types, max_bytes = resolve_upload_policy(item)
        formats = _format_content_type_labels(allowed_content_types)
        prefix = f"{index}. " if len(selected_purposes) > 1 else ""
        line = f"{prefix}{label}：支持 {formats}，大小不超过 {_format_file_size(max_bytes)}。"
        permission = required_permission_for_purpose(item)
        if include_permission:
            if permission is None:
                line += "当前账号可上传。"
            elif has_permission(current_user.permissions, permission):
                line += f"当前账号有{_UPLOAD_PERMISSION_LABELS.get(permission, permission)}，可以上传。"
            else:
                line += f"当前账号没有{_UPLOAD_PERMISSION_LABELS.get(permission, permission)}，不能上传。"
        elif permission is not None:
            line += f"需要{_UPLOAD_PERMISSION_LABELS.get(permission, permission)}。"
        lines.append(line)

    lines.append(
        "说明：AI 聊天入口当前只把上传图片用于车辆标签识别和拍照入库；普通附件需要在对应业务资料或单据中上传使用。"
    )
    return "\n".join(lines)


def _select_upload_purposes(purpose: str) -> list[UploadPurpose]:
    if purpose in _UPLOAD_PURPOSE_BY_LABEL:
        return [_UPLOAD_PURPOSE_BY_LABEL[purpose]]
    return ["vehicle_image", "profile_avatar", "financial_attachment", "counterparty_attachment"]


def _format_content_type_labels(content_types: set[str]) -> str:
    labels = sorted({_CONTENT_TYPE_LABELS.get(item, item) for item in content_types})
    return "、".join(labels)


def _format_file_size(max_bytes: int) -> str:
    if max_bytes % (1024 * 1024) == 0:
        return f"{max_bytes // 1024 // 1024}MB"
    if max_bytes % 1024 == 0:
        return f"{max_bytes // 1024}KB"
    return f"{max_bytes}B"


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
    draft_order: AssistantDraftOrderOut | None = None


@dataclass(frozen=True)
class AssistantToolMissingFieldInspection:
    tool_name: str | None
    intent: str | None
    write: bool
    risk_level: str | None
    policy_allowed: bool
    arguments_valid: bool
    missing_fields: list[str]
    message: str | None
    arguments: dict[str, Any]


ToolHandler = Callable[[dict[str, Any], AssistantToolExecutionRequest], Awaitable[AssistantToolResult]]
AssistantToolConfirmationMode = Literal["gateway", "internal"]


@dataclass(frozen=True)
class AssistantToolSpec:
    name: str
    intent: str
    description: str
    input_model: type[BaseModel]
    policy: AssistantToolPolicy
    handler_name: str
    module: str = ""
    service_method: str | None = None
    required_fields: tuple[str, ...] = ()
    askable_fields: tuple[str, ...] = ()
    default_arguments: dict[str, Any] = field(default_factory=dict)
    normalizer: str | None = None
    ai_auto_execute: bool = True
    tenant_scope_required: bool = True
    audit_resource_type: str = "assistant_tool"
    output_model: type[BaseModel] = AssistantToolStandardOutput
    confirmation_mode: AssistantToolConfirmationMode = "gateway"

    def __post_init__(self) -> None:
        if not self.module:
            object.__setattr__(self, "module", _tool_module_for_intent(self.intent))
        if self.service_method is None:
            object.__setattr__(self, "service_method", self.handler_name)
        if not self.required_fields:
            object.__setattr__(self, "required_fields", _schema_required_fields(self.input_model))
        if not self.askable_fields:
            object.__setattr__(self, "askable_fields", _schema_field_names(self.input_model))
        if self.policy.write and self.confirmation_mode == "gateway" and self.ai_auto_execute:
            object.__setattr__(self, "ai_auto_execute", False)


def build_assistant_tool_registry() -> dict[str, AssistantToolSpec]:
    gateway = AssistantToolGateway.__new__(AssistantToolGateway)
    return gateway._build_tool_registry()


def assistant_tool_specs_for_modules(modules: set[str]) -> list[AssistantToolSpec]:
    registry = build_assistant_tool_registry()
    return [spec for spec in registry.values() if spec.module in modules]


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

    def tool_schemas(self) -> dict[str, dict[str, Any]]:
        return {
            name: {
                "name": spec.name,
                "intent": spec.intent,
                "module": spec.module,
                "description": spec.description,
                "read_write": "write" if spec.policy.write else "read",
                "risk_level": spec.policy.risk_level,
                "requires_confirmation": _requires_write_confirmation(spec),
                "required_fields": list(spec.required_fields),
                "askable_fields": list(spec.askable_fields),
                "default_arguments": dict(spec.default_arguments),
                "normalizer": spec.normalizer,
                "service_method": spec.service_method,
                "ai_auto_execute": spec.ai_auto_execute,
                "tenant_scope_required": spec.tenant_scope_required,
                "audit_resource_type": spec.audit_resource_type,
                "input_schema_name": spec.input_model.__name__,
                "output_schema_name": spec.output_model.__name__,
                "policy": {
                    "required_permissions": list(spec.policy.required_permissions),
                    "any_permissions": list(spec.policy.any_permissions),
                    "requires_platform_admin": spec.policy.requires_platform_admin,
                    "risk_level": spec.policy.risk_level,
                    "write": spec.policy.write,
                    "confirmation_mode": spec.confirmation_mode,
                },
                "input_schema": spec.input_model.model_json_schema(),
                "output_schema": spec.output_model.model_json_schema(),
            }
            for name, spec in self._tools.items()
        }

    def inspect_missing_fields(
        self,
        *,
        tool_name: str | None,
        arguments: dict[str, Any],
    ) -> AssistantToolMissingFieldInspection:
        spec = self._tools.get(tool_name or "")
        if spec is None:
            return AssistantToolMissingFieldInspection(
                tool_name=tool_name,
                intent=None,
                write=False,
                risk_level=None,
                policy_allowed=True,
                arguments_valid=False,
                missing_fields=[],
                message=None,
                arguments=arguments,
            )

        validated_arguments = self._validate_arguments(spec, arguments)
        if validated_arguments is None:
            return AssistantToolMissingFieldInspection(
                tool_name=spec.name,
                intent=spec.intent,
                write=spec.policy.write,
                risk_level=spec.policy.risk_level,
                policy_allowed=True,
                arguments_valid=False,
                missing_fields=[],
                message=None,
                arguments=arguments,
            )

        policy_decision = self.policy_engine.evaluate(current_user=self.current_user, policy=spec.policy)
        if not policy_decision.allowed:
            return AssistantToolMissingFieldInspection(
                tool_name=spec.name,
                intent=spec.intent,
                write=spec.policy.write,
                risk_level=spec.policy.risk_level,
                policy_allowed=False,
                arguments_valid=True,
                missing_fields=[],
                message=None,
                arguments=validated_arguments,
            )

        missing_fields = (
            _obvious_missing_write_fields(spec, validated_arguments)
            if _requires_write_confirmation(spec)
            else []
        )
        message = (
            _format_missing_fields_message(
                spec=spec,
                arguments=validated_arguments,
                missing_fields=missing_fields,
            )
            if missing_fields
            else None
        )
        return AssistantToolMissingFieldInspection(
            tool_name=spec.name,
            intent=spec.intent,
            write=spec.policy.write,
            risk_level=spec.policy.risk_level,
            policy_allowed=True,
            arguments_valid=True,
            missing_fields=missing_fields,
            message=message,
            arguments=validated_arguments,
        )

    async def execute(
        self,
        *,
        tool_name: str,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        raw_arguments = dict(arguments)
        spec = self._tools.get(tool_name)
        if spec is None:
            result = AssistantToolResult(
                status="failed",
                message="这个能力还没有接入可执行工具。",
                data={"tool_name": tool_name},
            )
            await self._log_tool_call(
                spec=None,
                arguments=arguments,
                request=request,
                result=result,
                raw_arguments=raw_arguments,
                normalized_arguments=raw_arguments,
            )
            return result

        normalized_arguments = normalize_tool_arguments(spec.name, arguments)
        validated_arguments = self._validate_arguments(spec, arguments)
        if validated_arguments is None:
            result = AssistantToolResult(
                status="failed",
                message="工具参数不完整或格式不正确，请换一种说法再试。",
                data={"tool_name": spec.name},
            )
            await self._log_tool_call(
                spec=spec,
                arguments=arguments,
                request=request,
                result=result,
                raw_arguments=raw_arguments,
                normalized_arguments=normalized_arguments,
            )
            return result

        policy_decision = self.policy_engine.evaluate(current_user=self.current_user, policy=spec.policy)
        if not policy_decision.allowed:
            result = AssistantToolResult(
                status="needs_confirmation" if policy_decision.requires_confirmation else "denied",
                message=policy_decision.reason or "当前账号不能执行这个 AI 工具。",
                data={"tool_name": spec.name, "risk_level": spec.policy.risk_level},
            )
            await self._log_tool_call(
                spec=spec,
                arguments=validated_arguments,
                request=request,
                result=result,
                raw_arguments=raw_arguments,
                normalized_arguments=normalized_arguments,
            )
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
                    raw_arguments=raw_arguments,
                    normalized_arguments=normalized_arguments,
                )
                return cached_result

        confirmation_context = await self._load_matching_confirmation_context(
            spec=spec,
            arguments=validated_arguments,
            request=request,
        )
        if _requires_write_confirmation(spec) and confirmation_context is None:
            missing_fields = _obvious_missing_write_fields(spec, validated_arguments)
            if not missing_fields:
                result = await self._request_write_confirmation(
                    spec=spec,
                    arguments=validated_arguments,
                    request=request,
                )
                await self._log_tool_call(
                    spec=spec,
                    arguments=validated_arguments,
                    request=request,
                    result=result,
                    raw_arguments=raw_arguments,
                    normalized_arguments=normalized_arguments,
                )
                return result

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
        if (
            confirmation_context is not None
            and result.status != "needs_confirmation"
            and spec.confirmation_mode == "gateway"
        ):
            await self.memory.clear_task_context(request.conversation_id)
        await self._log_tool_call(
            spec=spec,
            arguments=validated_arguments,
            request=request,
            result=result,
            raw_arguments=raw_arguments,
            normalized_arguments=normalized_arguments,
        )
        return result

    def _build_tool_registry(self) -> dict[str, AssistantToolSpec]:
        specs = (
            AssistantToolSpec(
                name="vehicle_inventory_lookup",
                intent="inventory_query",
                description="查询当前整车库存、按车型或颜色汇总库存，也可列出可销售/可出库车架号。",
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
                description="查询经营看板概况、待处理事项、库存风险和收入支出趋势。",
                input_model=BusinessOverviewInput,
                policy=AssistantToolPolicy(required_permissions=("finance.manage",), risk_level="L1"),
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
                name="product_brand_lookup",
                intent="product_brand_query",
                description="查询系统中已维护的整车、电池、配件或全部商品品牌列表。",
                input_model=ProductBrandLookupInput,
                policy=AssistantToolPolicy(required_permissions=("inventory.manage",), risk_level="L1"),
                handler_name="_handle_product_brand_lookup",
            ),
            AssistantToolSpec(
                name="knowledge_base_lookup",
                intent="knowledge_query",
                description="回答金车管系统使用方法、流程规则、AI 权限边界和业务操作说明，也可列出当前 AI 知识库条目。",
                input_model=KnowledgeLookupInput,
                policy=AssistantToolPolicy(risk_level="L0"),
                handler_name="_handle_knowledge_lookup",
            ),
            AssistantToolSpec(
                name="file_upload_policy_lookup",
                intent="file_upload_policy_query",
                description="查询车辆图片、头像、财务附件和往来对象附件的上传格式、大小限制和当前账号权限。",
                input_model=FileUploadPolicyInput,
                policy=AssistantToolPolicy(risk_level="L0"),
                handler_name="_handle_file_upload_policy_lookup",
            ),
            AssistantToolSpec(
                name="knowledge_article_create",
                intent="knowledge_create",
                description="新增或更新 AI 知识库里的自定义门店规则、SOP 和操作说明。",
                input_model=KnowledgeCreateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("business_settings.manage",),
                    risk_level="L2",
                    write=True,
                ),
                handler_name="_handle_knowledge_article_create",
            ),
            AssistantToolSpec(
                name="knowledge_article_delete",
                intent="knowledge_delete",
                description="删除 AI 知识库里的自定义知识。",
                input_model=KnowledgeDeleteInput,
                policy=AssistantToolPolicy(
                    required_permissions=("business_settings.manage",),
                    risk_level="L2",
                    write=True,
                ),
                handler_name="_handle_knowledge_article_delete",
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
                description="创建整车、电池或配件商品资料，可设置主图；整车会自动准备颜色组。",
                input_model=ProductCreateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inventory.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_product_create",
            ),
            AssistantToolSpec(
                name="product_update",
                intent="product_update",
                description="按品牌、车型、商品名或规格定位并更新商品资料，可更新主图；不调整库存、不删除商品。",
                input_model=ProductUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inventory.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_product_update",
            ),
            AssistantToolSpec(
                name="product_delete",
                intent="product_delete",
                description="按品牌、车型、商品名或规格定位并删除无入库记录的商品资料；写入前需要确认。",
                input_model=ProductDeleteInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inventory.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_product_delete",
            ),
            AssistantToolSpec(
                name="vehicle_type_order_lookup",
                intent="vehicle_type_order_query",
                description="查询三轮车车型分类在商品页面中的当前显示顺序。",
                input_model=VehicleTypeOrderLookupInput,
                policy=AssistantToolPolicy(required_permissions=("inventory.manage",), risk_level="L1"),
                handler_name="_handle_vehicle_type_order_lookup",
            ),
            AssistantToolSpec(
                name="vehicle_type_order_update",
                intent="vehicle_type_order_update",
                description="调整三轮车车型分类的显示顺序，不修改商品资料、不影响库存。",
                input_model=VehicleTypeOrderUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inventory.manage",),
                    risk_level="L2",
                    write=True,
                ),
                handler_name="_handle_vehicle_type_order_update",
            ),
            AssistantToolSpec(
                name="color_group_lookup",
                intent="color_group_query",
                description="查询颜色组、品牌下的颜色组和颜色列表。",
                input_model=ColorGroupLookupInput,
                policy=AssistantToolPolicy(required_permissions=("inventory.manage",), risk_level="L1"),
                handler_name="_handle_color_group_lookup",
            ),
            AssistantToolSpec(
                name="color_group_create",
                intent="color_group_create",
                description="根据自然语言创建颜色组；写入前需要确认。",
                input_model=ColorGroupCreateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inventory.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_color_group_create",
            ),
            AssistantToolSpec(
                name="color_group_update",
                intent="color_group_update",
                description="按品牌、颜色组名称或颜色定位并更新颜色组；写入前需要确认。",
                input_model=ColorGroupUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inventory.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_color_group_update",
            ),
            AssistantToolSpec(
                name="color_group_delete",
                intent="color_group_delete",
                description="按品牌、颜色组名称或颜色定位并删除未被车型使用的颜色组；写入前需要确认。",
                input_model=ColorGroupDeleteInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inventory.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_color_group_delete",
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
                name="warehouse_create",
                intent="warehouse_create",
                description="根据自然语言创建仓库；不修改默认仓库之外的库存数据，不删除仓库。",
                input_model=WarehouseCreateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("warehouses.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_warehouse_create",
            ),
            AssistantToolSpec(
                name="warehouse_update",
                intent="warehouse_update",
                description="按名称、联系人或电话定位并更新仓库资料；不删除仓库、不调整库存。",
                input_model=WarehouseUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("warehouses.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_warehouse_update",
            ),
            AssistantToolSpec(
                name="warehouse_delete",
                intent="warehouse_delete",
                description="按名称、联系人或电话定位并删除仓库；写入前需要确认，默认仓库或仍有在库车辆时会被业务规则拦截。",
                input_model=WarehouseDeleteInput,
                policy=AssistantToolPolicy(
                    required_permissions=("warehouses.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_warehouse_delete",
            ),
            AssistantToolSpec(
                name="purchase_detail_lookup",
                intent="purchase_detail_query",
                description="查询采购下单、入库、采购退货和采购换货明细，按期间、供应商、单号或状态过滤。",
                input_model=PurchaseDetailInput,
                policy=AssistantToolPolicy(required_permissions=("purchase.manage",), risk_level="L1"),
                handler_name="_handle_purchase_detail_lookup",
            ),
            AssistantToolSpec(
                name="sales_detail_lookup",
                intent="sales_detail_query",
                description="查询销售出库、销售退货和销售换货明细，按期间、客户、单号、类型或状态过滤。",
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
                name="inventory_unit_transfer",
                intent="inventory_unit_transfer",
                description="按车架号或车辆线索把在库单车调拨到目标仓库；写入前需要确认。",
                input_model=InventoryUnitTransferInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inventory.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_inventory_unit_transfer",
            ),
            AssistantToolSpec(
                name="inventory_stocktake",
                intent="inventory_stocktake",
                description="按车型、颜色或 SKU 执行整车库存盘点；写入前需要确认，盘亏时遵守车架号台账规则。",
                input_model=InventoryStocktakeInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inventory.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_inventory_stocktake",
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
                name="vehicle_inspection_pending_lookup",
                intent="vehicle_inspection_pending_query",
                description="查询已出库且需要验车、但尚未安排验车任务的车辆列表。",
                input_model=InspectionPendingVehicleLookupInput,
                policy=AssistantToolPolicy(required_permissions=("inspection.manage",), risk_level="L1"),
                handler_name="_handle_vehicle_inspection_pending_lookup",
            ),
            AssistantToolSpec(
                name="vehicle_inspection_task_lookup",
                intent="vehicle_inspection_task_query",
                description="查询验车任务列表、预约时间、检测场、检测人和任务状态。",
                input_model=InspectionTaskLookupInput,
                policy=AssistantToolPolicy(required_permissions=("inspection.manage",), risk_level="L1"),
                handler_name="_handle_vehicle_inspection_task_lookup",
            ),
            AssistantToolSpec(
                name="vehicle_plate_lookup",
                intent="vehicle_plate_query",
                description="查询待选号、已选号待上牌、已上牌待寄牌等上牌流程车辆列表。",
                input_model=PlateVehicleLookupInput,
                policy=AssistantToolPolicy(required_permissions=("inspection.manage",), risk_level="L1"),
                handler_name="_handle_vehicle_plate_lookup",
            ),
            AssistantToolSpec(
                name="vehicle_inspection_task_create",
                intent="vehicle_inspection_task_create",
                description="根据自然语言为待验车车辆安排验车任务；写入前需要确认。",
                input_model=VehicleInspectionTaskCreateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inspection.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_vehicle_inspection_task_create",
            ),
            AssistantToolSpec(
                name="vehicle_inspection_cancel",
                intent="vehicle_inspection_cancel",
                description="取消已安排但尚未提交结果的车辆验车预约；写入前需要确认。",
                input_model=VehicleInspectionCancelInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inspection.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_vehicle_inspection_cancel",
            ),
            AssistantToolSpec(
                name="vehicle_owner_bind",
                intent="vehicle_owner_bind",
                description="把已出库车辆绑定到客户/车主档案，用于补齐车辆状态资料节点；写入前需要确认。",
                input_model=VehicleOwnerBindInput,
                policy=AssistantToolPolicy(
                    required_permissions=("counterparties.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_vehicle_owner_bind",
            ),
            AssistantToolSpec(
                name="vehicle_inspection_result_update",
                intent="vehicle_inspection_result_update",
                description="提交当前验车任务中车辆的验车通过或不通过结果；写入前需要确认。",
                input_model=VehicleInspectionResultUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inspection.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_vehicle_inspection_result_update",
            ),
            AssistantToolSpec(
                name="vehicle_inspection_result_revert",
                intent="vehicle_inspection_result_revert",
                description="撤销车辆最近一次已提交的验车结果；写入前需要确认，并遵守上牌进度限制。",
                input_model=VehicleInspectionResultRevertInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inspection.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_vehicle_inspection_result_revert",
            ),
            AssistantToolSpec(
                name="vehicle_plate_update",
                intent="vehicle_plate_update",
                description="更新已出库车辆的选号、上牌或号牌邮寄进度；写入前需要确认。",
                input_model=VehiclePlateUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inspection.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_vehicle_plate_update",
            ),
            AssistantToolSpec(
                name="vehicle_plate_schedule_update",
                intent="vehicle_plate_schedule_update",
                description="设置或清空已出库车辆的选号预约时间和检测场；写入前需要确认。",
                input_model=VehiclePlateScheduleUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inspection.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_vehicle_plate_schedule_update",
            ),
            AssistantToolSpec(
                name="vehicle_plate_revert",
                intent="vehicle_plate_revert",
                description="回退已出库车辆的选号、上牌或号牌邮寄进度；写入前需要确认。",
                input_model=VehiclePlateRevertInput,
                policy=AssistantToolPolicy(
                    required_permissions=("inspection.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_vehicle_plate_revert",
            ),
            AssistantToolSpec(
                name="document_list_lookup",
                intent="document_list_query",
                description="查询最近采购、销售业务单据列表，可按本月、今天、上月、状态、关键词筛选。",
                input_model=DocumentListLookupInput,
                policy=AssistantToolPolicy(
                    any_permissions=("purchase.manage", "sales.manage"),
                    risk_level="L1",
                ),
                handler_name="_handle_document_list_lookup",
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
                name="document_draft_delete",
                intent="document_draft_delete",
                description="根据自然语言删除已有业务草稿单；只删除草稿，已确认或已完成单据会被拦截。",
                input_model=DocumentDraftDeleteInput,
                policy=AssistantToolPolicy(
                    any_permissions=("purchase.manage", "sales.manage"),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_document_draft_delete",
            ),
            AssistantToolSpec(
                name="counterparty_lookup",
                intent="counterparty_query",
                description="查询客户、供应商、经销商、检测人和检测场等往来对象资料，可按需返回已脱敏身份证资料。",
                input_model=CounterpartyLookupInput,
                policy=AssistantToolPolicy(required_permissions=("counterparties.manage",), risk_level="L1"),
                handler_name="_handle_counterparty_lookup",
            ),
            AssistantToolSpec(
                name="counterparty_create",
                intent="counterparty_create",
                description="创建客户、供应商、经销商、检测人和检测场等往来对象资料，可记录身份证号和身份证正反面附件。",
                input_model=CounterpartyCreateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("counterparties.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_counterparty_create",
            ),
            AssistantToolSpec(
                name="counterparty_update",
                intent="counterparty_update",
                description="按名称、电话或关键词定位并更新客户、供应商等往来对象资料，包括身份证资料。",
                input_model=CounterpartyUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("counterparties.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_counterparty_update",
            ),
            AssistantToolSpec(
                name="counterparty_delete",
                intent="counterparty_delete",
                description="按名称、电话或关键词定位并删除客户、供应商等往来对象资料；写入前需要确认。",
                input_model=CounterpartyDeleteInput,
                policy=AssistantToolPolicy(
                    required_permissions=("counterparties.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_counterparty_delete",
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
                name="financial_statement_lookup",
                intent="financial_statement_query",
                description="查询客户或供应商对账单、往来账明细和期初期末未结余额。",
                input_model=FinancialStatementInput,
                policy=AssistantToolPolicy(required_permissions=("finance.manage",), risk_level="L1"),
                handler_name="_handle_financial_statement_lookup",
            ),
            AssistantToolSpec(
                name="financial_record_create",
                intent="financial_record_create",
                description="根据自然语言创建普通经营收支记录，不关联业务单据，不执行已有单据的付款确认。",
                input_model=FinancialRecordCreateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("finance.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_financial_record_create",
            ),
            AssistantToolSpec(
                name="financial_record_update",
                intent="financial_record_update",
                description="按财务流水号、关联单号或关键词定位并更新经营收支记录；源单据关联记录仍遵守财务服务原有编辑限制。",
                input_model=FinancialRecordUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("finance.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_financial_record_update",
            ),
            AssistantToolSpec(
                name="financial_record_delete",
                intent="financial_record_delete",
                description="按财务流水号、关联单号或关键词定位并删除普通经营收支记录；源单据生成记录不能直接删除。",
                input_model=FinancialRecordDeleteInput,
                policy=AssistantToolPolicy(
                    required_permissions=("finance.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_financial_record_delete",
            ),
            AssistantToolSpec(
                name="financial_record_pay",
                intent="financial_record_pay",
                description="登记未结清收入/支出记录的收款、付款或结清。",
                input_model=FinancialRecordPayInput,
                policy=AssistantToolPolicy(
                    required_permissions=("finance.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_financial_record_pay",
            ),
            AssistantToolSpec(
                name="account_lookup",
                intent="account_query",
                description="查询资金账户列表、余额、账户类型和启停状态。",
                input_model=AccountLookupInput,
                policy=AssistantToolPolicy(required_permissions=("accounts.manage",), risk_level="L1"),
                handler_name="_handle_account_lookup",
            ),
            AssistantToolSpec(
                name="account_transaction_lookup",
                intent="account_transaction_query",
                description="查询某个资金账户的最近账户流水、余额变动和来源。",
                input_model=AccountTransactionLookupInput,
                policy=AssistantToolPolicy(required_permissions=("accounts.manage",), risk_level="L1"),
                handler_name="_handle_account_transaction_lookup",
            ),
            AssistantToolSpec(
                name="account_create",
                intent="account_create",
                description="根据自然语言创建资金账户；不调整账户余额、不登记收支。",
                input_model=AccountCreateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("accounts.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_account_create",
            ),
            AssistantToolSpec(
                name="account_update",
                intent="account_update",
                description="按名称、类型、机构或户名定位并更新资金账户资料；不调整账户余额。",
                input_model=AccountUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("accounts.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_account_update",
            ),
            AssistantToolSpec(
                name="account_adjust",
                intent="account_adjust",
                description="按名称、类型、机构或户名定位并手工调整资金账户余额；写入前需要确认。",
                input_model=AccountAdjustInputModel,
                policy=AssistantToolPolicy(
                    required_permissions=("accounts.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_account_adjust",
            ),
            AssistantToolSpec(
                name="profile_lookup",
                intent="profile_query",
                description="查询当前登录账号的姓名、手机号、角色、公司和权限摘要。",
                input_model=ProfileLookupInput,
                policy=AssistantToolPolicy(risk_level="L0"),
                handler_name="_handle_profile_lookup",
            ),
            AssistantToolSpec(
                name="profile_update",
                intent="profile_update",
                description="更新当前登录账号的姓名、手机号或公司名称；写入前需要确认。",
                input_model=ProfileUpdateInput,
                policy=AssistantToolPolicy(risk_level="L2", write=True),
                handler_name="_handle_profile_update",
            ),
            AssistantToolSpec(
                name="profile_password_update",
                intent="profile_password_update",
                description="更新当前登录账号密码；写入前需要确认，不在确认文案和结果中回显密码。",
                input_model=ProfilePasswordUpdateInput,
                policy=AssistantToolPolicy(risk_level="L4", write=True),
                handler_name="_handle_profile_password_update",
            ),
            AssistantToolSpec(
                name="admin_user_lookup",
                intent="admin_user_query",
                description="查询后台用户、角色、启停状态和权限归属。",
                input_model=AdminUserLookupInput,
                policy=AssistantToolPolicy(required_permissions=("users.manage",), risk_level="L1"),
                handler_name="_handle_admin_user_lookup",
            ),
            AssistantToolSpec(
                name="admin_user_create",
                intent="admin_user_create",
                description="根据自然语言创建后台登录账号；写入前需要确认，不在确认文案中回显初始密码。",
                input_model=AdminUserCreateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("users.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_admin_user_create",
            ),
            AssistantToolSpec(
                name="admin_user_update",
                intent="admin_user_update",
                description="根据自然语言更新后台账号姓名、手机号、角色或启停状态；写入前需要确认，不处理密码重置。",
                input_model=AdminUserUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("users.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_admin_user_update",
            ),
            AssistantToolSpec(
                name="admin_user_password_reset",
                intent="admin_user_password_reset",
                description="根据自然语言重置后台账号密码；写入前需要确认，不在确认文案和结果中回显新密码。",
                input_model=AdminUserPasswordResetInput,
                policy=AssistantToolPolicy(
                    required_permissions=("users.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_admin_user_password_reset",
            ),
            AssistantToolSpec(
                name="admin_user_permission_update",
                intent="admin_user_permission_update",
                description="根据自然语言新增、移除或替换后台账号权限明细；写入前需要确认。",
                input_model=AdminUserPermissionUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("users.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_admin_user_permission_update",
            ),
            AssistantToolSpec(
                name="platform_company_lookup",
                intent="platform_company_query",
                description="平台管理员查询客户公司列表、试用/正式/停用状态和管理员账号摘要。",
                input_model=PlatformCompanyLookupInput,
                policy=AssistantToolPolicy(requires_platform_admin=True, risk_level="L1"),
                handler_name="_handle_platform_company_lookup",
            ),
            AssistantToolSpec(
                name="platform_company_create",
                intent="platform_company_create",
                description="平台管理员根据自然语言开通客户公司；写入前需要确认，不回显初始密码。",
                input_model=PlatformCompanyCreateInput,
                policy=AssistantToolPolicy(requires_platform_admin=True, risk_level="L4", write=True),
                handler_name="_handle_platform_company_create",
            ),
            AssistantToolSpec(
                name="platform_company_update",
                intent="platform_company_update",
                description="平台管理员更新客户公司名称、开通状态、试用截止时间或备注；写入前需要确认。",
                input_model=PlatformCompanyUpdateInput,
                policy=AssistantToolPolicy(requires_platform_admin=True, risk_level="L4", write=True),
                handler_name="_handle_platform_company_update",
            ),
            AssistantToolSpec(
                name="platform_company_admin_password_reset",
                intent="platform_company_admin_password_reset",
                description="平台管理员重置客户公司管理员密码；写入前需要确认，不回显新密码。",
                input_model=PlatformCompanyAdminPasswordResetInput,
                policy=AssistantToolPolicy(requires_platform_admin=True, risk_level="L4", write=True),
                handler_name="_handle_platform_company_admin_password_reset",
            ),
            AssistantToolSpec(
                name="audit_log_lookup",
                intent="audit_log_query",
                description="查询审计日志和最近业务操作记录。",
                input_model=AuditLogLookupInput,
                policy=AssistantToolPolicy(required_permissions=("audit.view",), risk_level="L1"),
                handler_name="_handle_audit_log_lookup",
            ),
            AssistantToolSpec(
                name="business_settings_lookup",
                intent="business_settings_query",
                description="查询库存预警值、财务分类和支付方式等经营参数。",
                input_model=BusinessSettingsLookupInput,
                policy=AssistantToolPolicy(required_permissions=("business_settings.manage",), risk_level="L1"),
                handler_name="_handle_business_settings_lookup",
            ),
            AssistantToolSpec(
                name="business_settings_update",
                intent="business_settings_update",
                description="根据自然语言更新经营参数；支持库存预警值、收支分类和支付方式的增删或替换。",
                input_model=BusinessSettingsUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("business_settings.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_business_settings_update",
            ),
            AssistantToolSpec(
                name="navigation_order_lookup",
                intent="navigation_order_query",
                description="查询当前账号的页面导航显示顺序。",
                input_model=NavigationOrderLookupInput,
                policy=AssistantToolPolicy(risk_level="L1"),
                handler_name="_handle_navigation_order_lookup",
            ),
            AssistantToolSpec(
                name="navigation_order_update",
                intent="navigation_order_update",
                description="调整当前账号的页面导航显示顺序；只影响个人页面导航，不影响业务数据。",
                input_model=NavigationOrderUpdateInput,
                policy=AssistantToolPolicy(risk_level="L2", write=True),
                handler_name="_handle_navigation_order_update",
            ),
            AssistantToolSpec(
                name="todo_lookup",
                intent="todo_query",
                description="查询当前待办、待处理单据和需要跟进的事项。",
                input_model=TodoLookupInput,
                policy=AssistantToolPolicy(required_permissions=("finance.manage",), risk_level="L1"),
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
                name="purchase_order_draft_update",
                intent="purchase_order_draft_update",
                description="根据自然语言修改已有采购下单草稿，不确认下单、不生成应付。",
                input_model=PurchaseOrderDraftUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("purchase.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_purchase_order_draft_update",
            ),
            AssistantToolSpec(
                name="purchase_order_confirm",
                intent="purchase_order_confirm",
                description="确认已有采购下单草稿，会将草稿变成已下单并生成未结清应付记录。",
                input_model=PurchaseOrderConfirmInput,
                policy=AssistantToolPolicy(
                    required_permissions=("purchase.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_purchase_order_confirm",
            ),
            AssistantToolSpec(
                name="purchase_return_draft_create",
                intent="purchase_return_draft",
                description="根据自然语言创建采购退货草稿，不确认退货、不扣库存、不生成应收应付。",
                input_model=PurchaseReturnDraftInput,
                policy=AssistantToolPolicy(
                    required_permissions=("purchase.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_purchase_return_draft_create",
            ),
            AssistantToolSpec(
                name="purchase_return_draft_update",
                intent="purchase_return_draft_update",
                description="根据自然语言修改已有采购退货草稿，不确认退货、不扣库存、不生成应收应付。",
                input_model=PurchaseReturnDraftUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("purchase.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_purchase_return_draft_update",
            ),
            AssistantToolSpec(
                name="purchase_return_confirm",
                intent="purchase_return_confirm",
                description="确认已有采购退货草稿，会扣减库存、作废对应车架号并生成未结清应收退款记录。",
                input_model=PurchaseReturnConfirmInput,
                policy=AssistantToolPolicy(
                    required_permissions=("purchase.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_purchase_return_confirm",
            ),
            AssistantToolSpec(
                name="purchase_exchange_draft_create",
                intent="purchase_exchange_draft",
                description="根据自然语言创建采购换货草稿，不确认换货、不调整库存、不生成应收应付。",
                input_model=PurchaseExchangeDraftInput,
                policy=AssistantToolPolicy(
                    required_permissions=("purchase.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_purchase_exchange_draft_create",
            ),
            AssistantToolSpec(
                name="purchase_exchange_draft_update",
                intent="purchase_exchange_draft_update",
                description="根据自然语言修改已有采购换货草稿，不确认换货、不调整库存、不生成应收应付。",
                input_model=PurchaseExchangeDraftUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("purchase.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_purchase_exchange_draft_update",
            ),
            AssistantToolSpec(
                name="purchase_exchange_confirm",
                intent="purchase_exchange_confirm",
                description="确认已有采购换货草稿，会扣减换出库存、增加换入库存，并按差额生成补退差额记录。",
                input_model=PurchaseExchangeConfirmInput,
                policy=AssistantToolPolicy(
                    required_permissions=("purchase.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_purchase_exchange_confirm",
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
                name="stock_out_draft_update",
                intent="stock_out_draft_update",
                description="根据自然语言修改已有销售出库草稿，不确认出库、不扣库存、不生成收款记录。",
                input_model=StockOutDraftUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("sales.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_stock_out_draft_update",
            ),
            AssistantToolSpec(
                name="stock_out_confirm",
                intent="stock_out_confirm",
                description="确认已有销售出库草稿，会扣减库存、更新车辆出库状态并生成收款/应收记录。",
                input_model=StockOutConfirmInput,
                policy=AssistantToolPolicy(
                    required_permissions=("sales.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_stock_out_confirm",
            ),
            AssistantToolSpec(
                name="sales_return_draft_create",
                intent="sales_return_draft",
                description="根据自然语言创建销售退货草稿，不确认退货、不回库存、不生成退款记录。",
                input_model=SalesReturnDraftInput,
                policy=AssistantToolPolicy(
                    required_permissions=("sales.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_sales_return_draft_create",
            ),
            AssistantToolSpec(
                name="sales_return_draft_update",
                intent="sales_return_draft_update",
                description="根据自然语言修改已有销售退货草稿，不确认退货、不回库存、不生成退款记录。",
                input_model=SalesReturnDraftUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("sales.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_sales_return_draft_update",
            ),
            AssistantToolSpec(
                name="sales_return_confirm",
                intent="sales_return_confirm",
                description="确认已有销售退货草稿，会回库存、更新车辆状态并生成未结清应退货款记录。",
                input_model=SalesReturnConfirmInput,
                policy=AssistantToolPolicy(
                    required_permissions=("sales.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_sales_return_confirm",
            ),
            AssistantToolSpec(
                name="sales_exchange_draft_create",
                intent="sales_exchange_draft",
                description="根据自然语言创建销售换货草稿，不确认换货、不调整库存、不生成补退差额记录。",
                input_model=SalesExchangeDraftInput,
                policy=AssistantToolPolicy(
                    required_permissions=("sales.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_sales_exchange_draft_create",
            ),
            AssistantToolSpec(
                name="sales_exchange_draft_update",
                intent="sales_exchange_draft_update",
                description="根据自然语言修改已有销售换货草稿，不确认换货、不调整库存、不生成补退差额记录。",
                input_model=SalesExchangeDraftUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("sales.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_sales_exchange_draft_update",
            ),
            AssistantToolSpec(
                name="sales_exchange_confirm",
                intent="sales_exchange_confirm",
                description="确认已有销售换货草稿，会调整换出/换入库存，并按差额生成补退差额记录。",
                input_model=SalesExchangeConfirmInput,
                policy=AssistantToolPolicy(
                    required_permissions=("sales.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_sales_exchange_confirm",
            ),
            AssistantToolSpec(
                name="stock_in_draft_create",
                intent="stock_in_draft",
                description="根据自然语言创建入库草稿；只保存草稿，不增加库存、不写入车架号台账。",
                input_model=StockInDraftInput,
                policy=AssistantToolPolicy(
                    required_permissions=("purchase.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_stock_in_draft_create",
            ),
            AssistantToolSpec(
                name="stock_in_draft_update",
                intent="stock_in_draft_update",
                description="根据自然语言修改已有入库草稿；只更新草稿，不增加库存、不写入车架号台账。",
                input_model=StockInDraftUpdateInput,
                policy=AssistantToolPolicy(
                    required_permissions=("purchase.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_stock_in_draft_update",
            ),
            AssistantToolSpec(
                name="stock_in_confirm",
                intent="stock_in_confirm",
                description="确认已有入库草稿，会写入库存和车架号台账。",
                input_model=StockInConfirmInput,
                policy=AssistantToolPolicy(
                    required_permissions=("purchase.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_stock_in_confirm",
            ),
            AssistantToolSpec(
                name="purchase_order_mark_inbound",
                intent="purchase_order_mark_inbound",
                description="把已下单采购单标记为已入库；只更新采购下单状态，不增加库存。",
                input_model=PurchaseOrderMarkInboundInput,
                policy=AssistantToolPolicy(
                    required_permissions=("purchase.manage",),
                    risk_level="L4",
                    write=True,
                ),
                handler_name="_handle_purchase_order_mark_inbound",
            ),
            AssistantToolSpec(
                name="stock_in_auto",
                intent="stock_in",
                description="识别车辆标签图片，匹配车型并创建入库草稿；不会直接增加库存。",
                input_model=StockInAutoInput,
                policy=AssistantToolPolicy(
                    required_permissions=("purchase.manage",),
                    risk_level="L3",
                    write=True,
                ),
                handler_name="_handle_stock_in_auto",
                default_arguments={"mode": "auto_stock_in"},
                normalizer="fixed_arguments",
                confirmation_mode="internal",
            ),
        )
        return {spec.name: spec for spec in specs}

    def _validate_arguments(self, spec: AssistantToolSpec, arguments: dict[str, Any]) -> dict[str, Any] | None:
        normalized_arguments = normalize_tool_arguments(spec.name, arguments)
        try:
            return spec.input_model.model_validate(normalized_arguments).model_dump(mode="json")
        except ValidationError:
            logger.info("assistant_tool_arguments_invalid tool=%s arguments=%s", spec.name, normalized_arguments)
            return None

    async def _handle_inventory_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        scope = str(arguments.get("scope") or "filtered")
        query = str(arguments.get("query") or "").strip() or None
        include_available_frame_numbers = bool(arguments.get("include_available_frame_numbers"))
        if request.images:
            message = await self.inventory_query_agent.answer_from_images(
                images=request.images,
                message=query or request.message,
            )
            return AssistantToolResult(
                status="completed",
                message=message,
                data={"query": query, "scope": scope, "image_count": len(request.images)},
            )
        return AssistantToolResult(
            status="completed",
            message=await self.inventory_query_agent.answer_lookup(
                query=query,
                scope=scope,
                include_available_frame_numbers=include_available_frame_numbers,
            ),
            data={
                "query": query,
                "scope": scope,
                "include_available_frame_numbers": include_available_frame_numbers,
            },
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
                query=arguments.get("query"),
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
            message=await self.business_overview_agent.answer(
                mode=str(arguments.get("mode") or "overview"),
                trend_period=str(arguments.get("trend_period") or "month"),
            ),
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

    async def _handle_product_brand_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_product_brands(
                product_type=str(arguments.get("product_type") or "全部"),
            ),
            data=arguments,
        )

    async def _handle_knowledge_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        query = str(arguments.get("query") or request.message or "").strip()
        mode = str(arguments.get("mode") or "answer")
        source = str(arguments.get("source") or "全部")
        if mode == "list":
            return AssistantToolResult(
                status="completed",
                message=await self.business_query_agent.answer_knowledge_list(source=source),
                data={"query": query, "mode": mode, "source": source},
            )
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_knowledge(query=query),
            data={"query": query, "mode": mode, "source": source},
        )

    async def _handle_file_upload_policy_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        purpose = str(arguments.get("purpose") or "全部")
        include_permission = bool(arguments.get("include_permission", True))
        message = _format_file_upload_policy_answer(
            purpose=purpose,
            current_user=self.current_user,
            include_permission=include_permission,
        )
        return AssistantToolResult(
            status="completed",
            message=message,
            data={"purpose": purpose, "include_permission": include_permission},
        )

    async def _handle_knowledge_article_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        title = str(arguments.get("title") or "").strip()
        content = str(arguments.get("content") or "").strip()
        if not title or not content:
            missing = "、".join(
                label for label, value in (("知识标题", title), ("知识内容", content)) if not value
            )
            return AssistantToolResult(
                status="completed",
                message="\n".join(
                    [
                        "还不能保存 AI 知识。",
                        f"缺少或无法确认：{missing}",
                        "请告诉我要保存的知识标题和完整内容。",
                    ]
                ),
                data=arguments,
            )
        tags = arguments.get("tags") if isinstance(arguments.get("tags"), list) else []
        article = await AssistantKnowledgeService(self.db, self.current_user).upsert_custom_article(
            key=str(arguments.get("key") or title),
            title=title,
            content=content,
            tags=[str(item) for item in tags],
        )
        return AssistantToolResult(
            status="completed",
            message="\n".join(
                [
                    f"已保存 AI 知识：{article.title}",
                    f"键：{article.key}",
                    "之后问到相关规则时，我会优先参考这条自定义知识。",
                ]
            ),
            data={
                "key": article.key,
                "title": article.title,
                "tags": list(article.tags),
            },
        )

    async def _handle_knowledge_article_delete(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        target = str(arguments.get("key") or arguments.get("query") or "").strip()
        if not target:
            return AssistantToolResult(
                status="completed",
                message="\n".join(
                    [
                        "还不能删除 AI 知识。",
                        "缺少或无法确认：要删除的知识标题或键",
                        "请告诉我要删除哪条自定义知识。",
                    ]
                ),
                data=arguments,
            )
        deleted = await AssistantKnowledgeService(self.db, self.current_user).delete_custom_article(key=target)
        if not deleted:
            return AssistantToolResult(
                status="completed",
                message=f"没有找到可删除的自定义 AI 知识：{target}。内置知识不能删除。",
                data={**arguments, "deleted": False},
            )
        return AssistantToolResult(
            status="completed",
            message=f"已删除 AI 知识：{target}。",
            data={**arguments, "deleted": True},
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

    async def _handle_product_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_product(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_product_delete(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.delete_product(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_vehicle_type_order_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.list_vehicle_type_order()
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_vehicle_type_order_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_vehicle_type_order(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_color_group_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_color_groups(
                query=arguments.get("query"),
                brand=arguments.get("brand"),
            ),
            data=arguments,
        )

    async def _handle_color_group_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.create_color_group(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_color_group_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_color_group(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_color_group_delete(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.delete_color_group(arguments)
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

    async def _handle_warehouse_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.create_warehouse(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_warehouse_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_warehouse(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_warehouse_delete(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.delete_warehouse(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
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
                mode=str(arguments.get("mode") or "detail"),
                status=arguments.get("status"),
                query=arguments.get("query"),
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
                document_type=str(arguments.get("document_type") or "全部"),
                mode=str(arguments.get("mode") or "detail"),
                query=arguments.get("query"),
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
                query=arguments.get("query"),
            ),
            data=arguments,
        )

    async def _handle_inventory_unit_transfer(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.transfer_inventory_units(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_inventory_stocktake(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.stocktake_inventory(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_vehicle_status_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        query = str(arguments.get("query") or "").strip() or None
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_vehicle_status(
                query=query,
                step=arguments.get("step"),
            ),
            data={"query": query, "step": arguments.get("step")},
        )

    async def _handle_vehicle_inspection_task_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_inspection_tasks(
                status=str(arguments.get("status") or "全部"),
            ),
            data=arguments,
        )

    async def _handle_vehicle_inspection_pending_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        query = str(arguments.get("query") or "").strip() or None
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_pending_inspection_vehicles(query=query),
            data={"query": query},
        )

    async def _handle_vehicle_plate_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        query = str(arguments.get("query") or "").strip() or None
        status = str(arguments.get("status") or "全部")
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_plate_vehicles(
                query=query,
                status=status,
            ),
            data={"query": query, "status": status},
        )

    async def _handle_vehicle_inspection_task_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.create_vehicle_inspection_task(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_vehicle_inspection_cancel(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.cancel_vehicle_inspection(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_vehicle_owner_bind(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.bind_vehicle_owner_counterparty(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_vehicle_plate_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_vehicle_plate_progress(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_vehicle_plate_schedule_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_vehicle_plate_selection_schedule(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_vehicle_plate_revert(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.revert_vehicle_plate_progress(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_vehicle_inspection_result_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_vehicle_inspection_result(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_vehicle_inspection_result_revert(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.revert_vehicle_inspection_result(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_document_status_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        query = str(arguments.get("query") or "").strip()
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_document_status(query=query),
            data={"query": query},
        )

    async def _handle_document_list_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        query = str(arguments.get("query") or "").strip() or None
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_document_list(
                scope=str(arguments.get("scope") or "全部"),
                period=str(arguments.get("period") or "this_month"),
                status=str(arguments.get("status") or "").strip() or None,
                query=query,
                business_type=str(arguments.get("business_type") or "全部"),
            ),
            data={
                "scope": arguments.get("scope") or "全部",
                "period": arguments.get("period") or "this_month",
                "status": arguments.get("status"),
                "query": query,
                "business_type": arguments.get("business_type") or "全部",
            },
        )

    async def _handle_document_draft_delete(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.delete_business_draft(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_counterparty_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        query = str(arguments.get("query") or "").strip() or None
        role = str(arguments.get("role") or "全部")
        include_identity = bool(arguments.get("include_identity"))
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_counterparty(
                query=query,
                role=None if role == "全部" else role,
                include_identity=include_identity,
            ),
            data={"query": query, "role": role, "include_identity": include_identity},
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

    async def _handle_counterparty_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_counterparty(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_counterparty_delete(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.delete_counterparty(arguments)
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

    async def _handle_financial_statement_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_financial_statement(
                counterparty_name=arguments.get("counterparty_name"),
                period=str(arguments.get("period") or "this_month"),
            ),
            data=arguments,
        )

    async def _handle_financial_record_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.create_financial_record(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_financial_record_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_financial_record(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_financial_record_delete(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.delete_financial_record(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_financial_record_pay(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.pay_financial_record(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_account_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_accounts(query=arguments.get("query")),
            data=arguments,
        )

    async def _handle_account_transaction_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_account_transactions(
                query=arguments.get("query"),
                limit=int(arguments.get("limit") or 8),
            ),
            data=arguments,
        )

    async def _handle_account_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.create_account(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_account_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_account(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_account_adjust(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.adjust_account_balance(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_profile_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_profile(),
            data=arguments,
        )

    async def _handle_profile_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_profile(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_profile_password_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_current_password(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data={
                key: value
                for key, value in arguments.items()
                if key not in {"current_password", "new_password"}
            },
        )

    async def _handle_admin_user_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_admin_users(
                query=arguments.get("query"),
                role=str(arguments.get("role") or "全部"),
                permission=arguments.get("permission"),
            ),
            data=arguments,
        )

    async def _handle_admin_user_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.create_admin_user(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data={key: value for key, value in arguments.items() if key != "password"},
        )

    async def _handle_admin_user_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_admin_user(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_admin_user_password_reset(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.reset_admin_user_password(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data={key: value for key, value in arguments.items() if key != "password"},
        )

    async def _handle_admin_user_permission_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_admin_user_permissions(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_platform_company_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_platform_companies(
                query=arguments.get("query"),
                access_status=str(arguments.get("access_status") or "全部"),
            ),
            data=arguments,
        )

    async def _handle_platform_company_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.create_platform_company(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data={key: value for key, value in arguments.items() if key != "password"},
        )

    async def _handle_platform_company_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_platform_company(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_platform_company_admin_password_reset(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.reset_platform_company_admin_password(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data={key: value for key, value in arguments.items() if key != "password"},
        )

    async def _handle_audit_log_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_audit_logs(
                query=arguments.get("query"),
                action=arguments.get("action"),
                resource_type=arguments.get("resource_type"),
            ),
            data=arguments,
        )

    async def _handle_business_settings_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        return AssistantToolResult(
            status="completed",
            message=await self.business_query_agent.answer_business_settings(
                scope=str(arguments.get("scope") or "all"),
            ),
            data=arguments,
        )

    async def _handle_business_settings_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_business_settings(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_navigation_order_lookup(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.list_navigation_order()
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_navigation_order_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_navigation_order(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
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

    async def _handle_purchase_order_draft_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_purchase_order_draft(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_purchase_order_confirm(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.confirm_purchase_order(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_purchase_return_draft_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.create_purchase_return_draft(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_purchase_return_draft_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_purchase_return_draft(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_purchase_return_confirm(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.confirm_purchase_return_order(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_purchase_exchange_draft_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.create_purchase_exchange_draft(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_purchase_exchange_draft_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_purchase_exchange_draft(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_purchase_exchange_confirm(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.confirm_purchase_exchange_order(arguments)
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
        response = await self.draft_agent.create_stock_out_draft(arguments)
        if isinstance(response, AssistantDraftToolResult):
            return _draft_tool_result_to_assistant_result(response)
        return AssistantToolResult(
            status="completed",
            message=response,
            data=arguments,
        )

    async def _handle_stock_out_draft_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        response = await self.draft_agent.update_stock_out_draft(arguments)
        if isinstance(response, AssistantDraftToolResult):
            return _draft_tool_result_to_assistant_result(response)
        return AssistantToolResult(
            status="completed",
            message=response,
            data=arguments,
        )

    async def _handle_stock_out_confirm(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.confirm_stock_out_order(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_sales_return_draft_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.create_sales_return_draft(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_sales_return_draft_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_sales_return_draft(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_sales_return_confirm(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.confirm_sales_return_order(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_sales_exchange_draft_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.create_sales_exchange_draft(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_sales_exchange_draft_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_sales_exchange_draft(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_sales_exchange_confirm(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.confirm_sales_exchange_order(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_stock_in_draft_create(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.create_stock_in_draft(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_stock_in_draft_update(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.update_stock_in_draft(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_stock_in_confirm(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.confirm_stock_in_order(arguments)
        return AssistantToolResult(
            status="completed",
            message=message,
            data=arguments,
        )

    async def _handle_purchase_order_mark_inbound(
        self,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        message = await self.draft_agent.mark_purchase_order_inbound(arguments)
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
        status: AssistantToolStatus = "completed"
        if stock_in_auto.status == "waiting_for_confirmation":
            status = "needs_confirmation"
        elif stock_in_auto.status == "failed":
            status = "failed"
        return AssistantToolResult(
            status=status,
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

    async def _load_matching_confirmation_context(
        self,
        *,
        spec: AssistantToolSpec,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> dict[str, Any] | None:
        context = await self.memory.load_task_context(request.conversation_id)
        if context is None or context.status != "waiting_for_confirmation":
            return None
        payload = context.payload if isinstance(context.payload, dict) else {}
        if payload.get("tool_name") != spec.name:
            return None
        saved_arguments = payload.get("arguments")
        if not isinstance(saved_arguments, dict):
            return None
        if not _same_arguments(saved_arguments, arguments):
            return None
        return payload

    async def _request_write_confirmation(
        self,
        *,
        spec: AssistantToolSpec,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
    ) -> AssistantToolResult:
        if spec.name in PASSWORD_SUBMISSION_TOOL_NAMES or contains_sensitive_value(arguments):
            return AssistantToolResult(
                status="denied",
                message="出于安全原因，密码不能通过 AI 助手提交或暂存。请到账号管理页面完成密码相关操作。",
                data={
                    "tool_name": spec.name,
                    "risk_level": spec.policy.risk_level,
                    "requires_confirmation": False,
                    "arguments": redact_sensitive_data(arguments),
                },
            )
        message = _format_write_confirmation_message(spec=spec, arguments=arguments)
        await self.memory.save_task_context(
            conversation_id=request.conversation_id,
            task_type=spec.intent,
            status="waiting_for_confirmation",
            payload={
                "tool_name": spec.name,
                "arguments": redact_sensitive_data(arguments),
                "message": redact_sensitive_text(request.message),
                "confirmation_message": redact_sensitive_text(message),
            },
        )
        await self.db.flush()
        return AssistantToolResult(
            status="needs_confirmation",
            message=message,
            data={
                "tool_name": spec.name,
                "risk_level": spec.policy.risk_level,
                "requires_confirmation": True,
                "arguments": _redact_sensitive_tool_arguments(arguments),
            },
        )

    async def _log_tool_call(
        self,
        *,
        spec: AssistantToolSpec | None,
        arguments: dict[str, Any],
        request: AssistantToolExecutionRequest,
        result: AssistantToolResult,
        raw_arguments: dict[str, Any] | None = None,
        normalized_arguments: dict[str, Any] | None = None,
    ) -> None:
        raw_arguments = raw_arguments if raw_arguments is not None else arguments
        normalized_arguments = normalized_arguments if normalized_arguments is not None else arguments
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="assistant.tool_call",
            resource_type=spec.audit_resource_type if spec is not None else "assistant_tool",
            resource_name=spec.name if spec is not None else str(arguments.get("tool_name") or "unknown"),
            summary=redact_sensitive_text(result.message)[:120],
            detail={
                "tool_name": spec.name if spec is not None else None,
                "module": spec.module if spec is not None else None,
                "intent": spec.intent if spec is not None else None,
                "risk_level": spec.policy.risk_level if spec is not None else None,
                "write": spec.policy.write if spec is not None else None,
                "confirmation_mode": spec.confirmation_mode if spec is not None else None,
                "requires_confirmation": _requires_write_confirmation(spec) if spec is not None else None,
                "input_schema": spec.input_model.__name__ if spec is not None else None,
                "output_schema": spec.output_model.__name__ if spec is not None else None,
                "service_method": spec.service_method if spec is not None else None,
                "ai_auto_execute": spec.ai_auto_execute if spec is not None else None,
                "tenant_scope_required": spec.tenant_scope_required if spec is not None else None,
                "audit_resource_type": spec.audit_resource_type if spec is not None else "assistant_tool",
                "arguments": _redact_sensitive_tool_arguments(arguments),
                "raw_arguments": _redact_sensitive_tool_arguments(raw_arguments),
                "normalized_arguments": _redact_sensitive_tool_arguments(normalized_arguments),
                "final_arguments": _redact_sensitive_tool_arguments(arguments),
                "normalization_applied": raw_arguments != normalized_arguments,
                "status": result.status,
                "result": _redact_sensitive_tool_result(result.data),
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
        if not spec.policy.write or spec.confirmation_mode == "internal":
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
        draft_order = data.get("draft_order")
        return AssistantToolResult(
            status=status,
            message=message,
            data=data,
            draft_order=AssistantDraftOrderOut.model_validate(draft_order) if draft_order else None,
        )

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


def _tool_module_for_intent(intent: str) -> str:
    if intent in {
        "inventory_query",
        "inventory_unit_transfer",
        "inventory_stocktake",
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
    }:
        return "inventory"
    if intent in {
        "product_query",
        "product_brand_query",
        "product_create",
        "product_update",
        "product_delete",
        "vehicle_type_order_query",
        "vehicle_type_order_update",
        "color_group_query",
        "color_group_create",
        "color_group_update",
        "color_group_delete",
    }:
        return "product"
    if intent in {
        "stock_in",
        "purchase_detail_query",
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
    }:
        return "purchase"
    if intent in {
        "sales_detail_query",
        "stock_out_draft",
        "stock_out_draft_update",
        "stock_out_confirm",
        "sales_return_draft",
        "sales_return_draft_update",
        "sales_return_confirm",
        "sales_exchange_draft",
        "sales_exchange_draft_update",
        "sales_exchange_confirm",
    }:
        return "sales"
    if intent in {
        "finance_query",
        "finance_detail_query",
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
    }:
        return "finance"
    if intent in {
        "counterparty_query",
        "counterparty_create",
        "counterparty_update",
        "counterparty_delete",
    }:
        return "counterparty"
    if intent in {
        "warehouse_query",
        "warehouse_create",
        "warehouse_update",
        "warehouse_delete",
    }:
        return "warehouse"
    if intent in {
        "document_list_query",
        "document_status_query",
        "document_draft_delete",
        "file_upload_policy_query",
    }:
        return "document"
    if intent in {"knowledge_query", "knowledge_create", "knowledge_delete"}:
        return "knowledge"
    if intent in {
        "business_overview",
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
    }:
        return "admin"
    if intent == "risk_boundary":
        return "boundary"
    return "unknown"


def _schema_required_fields(model: type[BaseModel]) -> tuple[str, ...]:
    schema = model.model_json_schema()
    required = schema.get("required")
    if not isinstance(required, list):
        return ()
    return tuple(str(item) for item in required if isinstance(item, str))


def _schema_field_names(model: type[BaseModel]) -> tuple[str, ...]:
    schema = model.model_json_schema()
    properties = schema.get("properties")
    if not isinstance(properties, dict):
        return ()
    return tuple(str(key) for key in properties)


def _draft_tool_result_to_assistant_result(response: AssistantDraftToolResult) -> AssistantToolResult:
    draft_order = response.data.get("draft_order")
    return AssistantToolResult(
        status="completed",
        message=response.message,
        data=response.data,
        draft_order=AssistantDraftOrderOut.model_validate(draft_order) if draft_order else None,
    )


def _requires_write_confirmation(spec: AssistantToolSpec) -> bool:
    return spec.policy.write and getattr(spec, "confirmation_mode", "gateway") == "gateway"


def _redact_sensitive_tool_arguments(arguments: dict[str, Any]) -> dict[str, Any]:
    redacted = redact_sensitive_data(arguments)
    return redacted if isinstance(redacted, dict) else {}


def _redact_sensitive_tool_result(value: Any) -> Any:
    return redact_sensitive_data(value)


def _same_arguments(left: dict[str, Any], right: dict[str, Any]) -> bool:
    return json.dumps(left, ensure_ascii=False, sort_keys=True, default=str) == json.dumps(
        right,
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )


MISSING_FIELD_MESSAGE_HEADINGS_BY_TOOL: dict[str, str] = {
    "knowledge_article_create": "还不能保存 AI 知识。",
    "knowledge_article_delete": "还不能删除 AI 知识。",
    "product_create": "还不能创建商品资料。",
    "product_update": "还不能更新商品资料。",
    "product_delete": "还不能删除商品资料。",
    "vehicle_type_order_update": "还不能调整车型分类顺序。",
    "color_group_create": "还不能创建颜色组。",
    "color_group_update": "还不能更新颜色组。",
    "color_group_delete": "还不能删除颜色组。",
    "counterparty_create": "还不能创建往来对象。",
    "counterparty_update": "还不能更新往来对象。",
    "counterparty_delete": "还不能删除往来对象。",
    "purchase_order_draft_create": "还不能创建采购草稿。",
    "purchase_order_draft_update": "还不能更新采购草稿。",
    "purchase_order_confirm": "还不能确认采购下单。",
    "stock_in_draft_create": "还不能创建入库草稿。",
    "stock_in_draft_update": "还不能更新入库草稿。",
    "stock_in_confirm": "还不能确认入库。",
    "purchase_order_mark_inbound": "还不能标记采购单已入库。",
    "purchase_return_draft_create": "还不能创建采购退货草稿。",
    "purchase_return_draft_update": "还不能更新采购退货草稿。",
    "purchase_return_confirm": "还不能确认采购退货。",
    "purchase_exchange_draft_create": "还不能创建采购换货草稿。",
    "purchase_exchange_draft_update": "还不能更新采购换货草稿。",
    "purchase_exchange_confirm": "还不能确认采购换货。",
    "stock_out_draft_create": "还不能创建销售出库草稿。",
    "stock_out_draft_update": "还不能更新销售出库草稿。",
    "stock_out_confirm": "还不能确认销售出库。",
    "sales_return_draft_create": "还不能创建销售退货草稿。",
    "sales_return_draft_update": "还不能更新销售退货草稿。",
    "sales_return_confirm": "还不能确认销售退货。",
    "sales_exchange_draft_create": "还不能创建销售换货草稿。",
    "sales_exchange_draft_update": "还不能更新销售换货草稿。",
    "sales_exchange_confirm": "还不能确认销售换货。",
    "document_draft_delete": "还不能删除业务草稿单。",
    "financial_record_create": "还不能创建财务收支记录。",
    "financial_record_update": "还不能更新财务收支记录。",
    "financial_record_delete": "还不能删除财务收支记录。",
    "account_create": "还不能创建资金账户。",
    "account_update": "还不能更新资金账户。",
    "account_adjust": "还不能调整账户余额。",
    "profile_update": "还不能更新当前账号资料。",
    "profile_password_update": "还不能修改当前账号密码。",
    "admin_user_create": "还不能创建后台账号。",
    "admin_user_update": "还不能更新后台账号。",
    "admin_user_password_reset": "还不能重置后台账号密码。",
    "admin_user_permission_update": "还不能更新后台账号权限。",
    "platform_company_create": "还不能开通客户公司。",
    "platform_company_update": "还不能更新客户公司。",
    "platform_company_admin_password_reset": "还不能重置客户公司管理员密码。",
    "warehouse_create": "还不能创建仓库。",
    "warehouse_update": "还不能更新仓库。",
    "warehouse_delete": "还不能删除仓库。",
    "inventory_unit_transfer": "还不能调拨库存车辆。",
    "inventory_stocktake": "还不能盘点库存。",
    "business_settings_update": "还不能更新经营参数。",
    "navigation_order_update": "还不能调整导航顺序。",
    "vehicle_inspection_task_create": "还不能安排验车任务。",
    "vehicle_inspection_cancel": "还不能取消验车预约。",
    "vehicle_owner_bind": "还不能绑定车主资料。",
    "vehicle_plate_update": "还不能更新车辆上牌进度。",
    "vehicle_plate_schedule_update": "还不能更新选号预约。",
    "vehicle_plate_revert": "还不能回退车辆上牌进度。",
    "vehicle_inspection_result_update": "还不能提交验车结果。",
    "vehicle_inspection_result_revert": "还不能撤销验车结果。",
}


MISSING_FIELD_FOLLOWUP_BY_TOOL: dict[str, str] = {
    "vehicle_type_order_update": "请告诉我新的顺序，例如“休闲排第一”。",
    "purchase_return_draft_update": "请告诉我要改供应商、仓库、数量、进价、车架号还是退货明细。",
    "purchase_exchange_draft_update": "请告诉我要改供应商、仓库、数量、差额、换出车型还是换入车型。",
    "sales_return_draft_update": "请告诉我要改客户、类型、原出库单、数量、售价、车架号还是退货明细。",
    "sales_exchange_draft_update": "请告诉我要改客户、类型、原出库单、数量、差额、车架号还是换货明细。",
    "stock_out_draft_update": "请告诉我要改客户、类型、数量、售价、车架号还是出库明细。",
}


def _format_missing_fields_message(
    *,
    spec: AssistantToolSpec,
    arguments: dict[str, Any],
    missing_fields: list[str],
) -> str:
    heading = MISSING_FIELD_MESSAGE_HEADINGS_BY_TOOL.get(spec.name, "还不能执行这个操作。")
    if spec.name == "financial_record_pay":
        heading = "还不能登记收款。" if arguments.get("entry_type") == "收入" else "还不能登记付款。"
    missing_text = "、".join(dict.fromkeys(str(item) for item in missing_fields if str(item).strip()))
    return "\n".join(
        [
            heading,
            f"缺少或无法确认：{missing_text}",
            MISSING_FIELD_FOLLOWUP_BY_TOOL.get(spec.name, "请补充后我再继续处理。"),
        ]
    )


def _obvious_missing_write_fields(spec: AssistantToolSpec, arguments: dict[str, Any]) -> list[str]:
    if spec.name == "knowledge_article_create":
        missing = []
        if not arguments.get("title"):
            missing.append("知识标题")
        if not arguments.get("content"):
            missing.append("知识内容")
        return missing
    if spec.name == "knowledge_article_delete":
        if not arguments.get("key") and not arguments.get("query"):
            return ["要删除的知识标题或键"]
        return []
    if spec.name == "product_create":
        return _missing_product_create_fields(arguments)
    if spec.name == "product_update":
        missing = []
        if not arguments.get("query"):
            missing.append("要修改的商品或车型")
        if not _has_product_update_arguments(arguments):
            missing.append("要修改的商品资料")
        return missing
    if spec.name == "product_delete":
        missing = []
        if not arguments.get("query"):
            missing.append("要删除的商品或车型")
        return missing
    if spec.name == "vehicle_type_order_update":
        ordered_types = arguments.get("ordered_types")
        if isinstance(ordered_types, list) and ordered_types:
            valid_types = {"三开", "休闲", "半棚", "全棚"}
            if len(ordered_types) == len(valid_types) and set(ordered_types) == valid_types:
                return []
            return ["完整车型分类顺序"]
        if arguments.get("move_key") and arguments.get("position") is not None:
            return []
        if arguments.get("move_key"):
            return ["排序位置"]
        return ["新的车型分类顺序"]
    if spec.name == "color_group_create":
        missing = []
        if not arguments.get("brand"):
            missing.append("品牌")
        if not arguments.get("name"):
            missing.append("颜色组名称")
        return missing
    if spec.name == "color_group_update":
        missing = []
        if not arguments.get("query"):
            missing.append("要修改的颜色组")
        if not _has_color_group_update_arguments(arguments):
            missing.append("要修改的颜色组内容")
        return missing
    if spec.name == "color_group_delete":
        missing = []
        if not arguments.get("query"):
            missing.append("要删除的颜色组")
        return missing
    if spec.name == "counterparty_create":
        return _missing_counterparty_create_fields(arguments)
    if spec.name == "counterparty_update":
        missing = []
        if not arguments.get("query"):
            missing.append("要修改的往来对象")
        if not _has_counterparty_update_arguments(arguments):
            missing.append("要修改的资料内容")
        return missing
    if spec.name == "counterparty_delete":
        missing = []
        if not arguments.get("query"):
            missing.append("要删除的往来对象")
        return missing
    if spec.name == "purchase_order_draft_create":
        missing = []
        if not arguments.get("supplier_name"):
            missing.append("供应商")
        if not arguments.get("items"):
            missing.append("采购明细")
        return missing
    if spec.name == "purchase_order_draft_update":
        missing = []
        if not arguments.get("order_no") and not arguments.get("query"):
            missing.append("要修改的采购草稿或单号")
        if not arguments.get("supplier_name") and arguments.get("remark") is None and not arguments.get("items"):
            missing.append("要修改的内容")
        return missing
    if spec.name == "purchase_order_confirm":
        if not arguments.get("order_no") and not arguments.get("query"):
            return ["要确认的采购下单草稿或单号"]
        return []
    if spec.name == "stock_in_draft_create":
        missing = []
        if not arguments.get("supplier_name"):
            missing.append("供应商")
        if not arguments.get("items"):
            missing.append("入库明细")
        return missing
    if spec.name == "stock_in_draft_update":
        missing = []
        if not arguments.get("order_no") and not arguments.get("query"):
            missing.append("要修改的入库草稿或单号")
        if not arguments.get("supplier_name") and not arguments.get("warehouse_name") and not arguments.get("items"):
            missing.append("要修改的内容")
        return missing
    if spec.name == "stock_in_confirm":
        if not arguments.get("order_no") and not arguments.get("query"):
            return ["要确认的入库草稿或单号"]
        return []
    if spec.name == "purchase_order_mark_inbound":
        if not arguments.get("order_no") and not arguments.get("query"):
            return ["要标记已入库的采购单或单号"]
        return []
    if spec.name == "purchase_return_draft_create":
        missing = []
        if not arguments.get("supplier_name"):
            missing.append("供应商")
        if not arguments.get("items"):
            missing.append("退货明细")
        return missing
    if spec.name == "purchase_return_draft_update":
        missing = []
        if not arguments.get("order_no") and not arguments.get("query"):
            missing.append("要修改的采购退货草稿或单号")
        if (
            not arguments.get("supplier_name")
            and not arguments.get("warehouse_name")
            and arguments.get("remark") is None
            and not arguments.get("items")
        ):
            missing.append("要修改的内容")
        return missing
    if spec.name == "purchase_return_confirm":
        if not arguments.get("order_no") and not arguments.get("query"):
            return ["要确认的采购退货草稿或单号"]
        return []
    if spec.name == "purchase_exchange_draft_create":
        missing = []
        if not arguments.get("supplier_name"):
            missing.append("供应商")
        if not arguments.get("items"):
            missing.append("换货明细")
        return missing
    if spec.name == "purchase_exchange_draft_update":
        missing = []
        if not arguments.get("order_no") and not arguments.get("query"):
            missing.append("要修改的采购换货草稿或单号")
        if (
            not arguments.get("supplier_name")
            and not arguments.get("warehouse_name")
            and arguments.get("remark") is None
            and not arguments.get("items")
        ):
            missing.append("要修改的内容")
        return missing
    if spec.name == "purchase_exchange_confirm":
        if not arguments.get("order_no") and not arguments.get("query"):
            return ["要确认的采购换货草稿或单号"]
        return []
    if spec.name == "stock_out_draft_create":
        missing = []
        if not arguments.get("customer_name"):
            missing.append("客户")
        if not arguments.get("items"):
            missing.append("出库明细")
        return missing
    if spec.name == "stock_out_draft_update":
        missing = []
        if not arguments.get("order_no") and not arguments.get("query"):
            missing.append("要修改的销售出库草稿或单号")
        if (
            not arguments.get("customer_name")
            and not arguments.get("outbound_type")
            and not arguments.get("warehouse_name")
            and arguments.get("remark") is None
            and not arguments.get("items")
        ):
            missing.append("要修改的内容")
        return missing
    if spec.name == "stock_out_confirm":
        if not arguments.get("order_no") and not arguments.get("query"):
            return ["要确认的销售出库草稿或单号"]
        return []
    if spec.name == "sales_return_draft_create":
        missing = []
        if not arguments.get("customer_name"):
            missing.append("客户")
        if not arguments.get("items"):
            missing.append("退货明细")
        return missing
    if spec.name == "sales_return_draft_update":
        missing = []
        if not arguments.get("order_no") and not arguments.get("query"):
            missing.append("要修改的销售退货草稿或单号")
        if (
            not arguments.get("customer_name")
            and not arguments.get("business_type")
            and not arguments.get("warehouse_name")
            and not arguments.get("source_stock_out_order_id")
            and not arguments.get("source_stock_out_order_no")
            and arguments.get("remark") is None
            and not arguments.get("items")
        ):
            missing.append("要修改的内容")
        return missing
    if spec.name == "sales_return_confirm":
        if not arguments.get("order_no") and not arguments.get("query"):
            return ["要确认的销售退货草稿或单号"]
        return []
    if spec.name == "sales_exchange_draft_create":
        missing = []
        if not arguments.get("customer_name"):
            missing.append("客户")
        if not arguments.get("items"):
            missing.append("换货明细")
        return missing
    if spec.name == "sales_exchange_draft_update":
        missing = []
        if not arguments.get("order_no") and not arguments.get("query"):
            missing.append("要修改的销售换货草稿或单号")
        if (
            not arguments.get("customer_name")
            and not arguments.get("business_type")
            and not arguments.get("warehouse_name")
            and not arguments.get("source_stock_out_order_id")
            and not arguments.get("source_stock_out_order_no")
            and arguments.get("remark") is None
            and not arguments.get("items")
        ):
            missing.append("要修改的内容")
        return missing
    if spec.name == "sales_exchange_confirm":
        if not arguments.get("order_no") and not arguments.get("query"):
            return ["要确认的销售换货草稿或单号"]
        return []
    if spec.name == "document_draft_delete":
        if not arguments.get("order_no") and not arguments.get("query"):
            return ["要删除的业务草稿单或单号"]
        return []
    if spec.name == "financial_record_create":
        missing = []
        if not arguments.get("entry_type"):
            missing.append("收支类型")
        if not arguments.get("category"):
            missing.append("收支分类")
        if not arguments.get("amount"):
            missing.append("金额")
        return missing
    if spec.name == "financial_record_update":
        missing = []
        if not any(arguments.get(key) for key in ("query", "record_no", "related_order_no")):
            missing.append("要修改的财务记录")
        if not _has_financial_record_update_arguments(arguments):
            missing.append("要修改的财务记录内容")
        return missing
    if spec.name == "financial_record_delete":
        missing = []
        if not any(arguments.get(key) for key in ("query", "record_no", "related_order_no")):
            missing.append("要删除的财务记录")
        return missing
    if spec.name == "financial_record_pay":
        missing = []
        entry_type = arguments.get("entry_type")
        if not any(
            arguments.get(key)
            for key in ("query", "record_no", "related_order_no", "counterparty_name")
        ):
            missing.append("要收款或付款的财务记录" if entry_type == "收入" else "要付款或结清的支出记录")
        if not arguments.get("payment_method"):
            missing.append("支付方式")
        return missing
    if spec.name == "account_create":
        missing = []
        if not arguments.get("name"):
            missing.append("账户名称")
        if not arguments.get("account_type"):
            missing.append("账户类型")
        return missing
    if spec.name == "account_update":
        missing = []
        if not arguments.get("query"):
            missing.append("要修改的资金账户")
        if not _has_account_update_arguments(arguments):
            missing.append("要修改的账户资料")
        return missing
    if spec.name == "account_adjust":
        missing = []
        if not arguments.get("query"):
            missing.append("要调整的资金账户")
        if not arguments.get("entry_type"):
            missing.append("调整方向")
        if not arguments.get("amount"):
            missing.append("调整金额")
        return missing
    if spec.name == "profile_update":
        if _has_profile_update_arguments(arguments):
            return []
        return ["要修改的账号资料"]
    if spec.name == "profile_password_update":
        missing = []
        if not arguments.get("current_password"):
            missing.append("当前密码")
        if not arguments.get("new_password"):
            missing.append("新密码")
        return missing
    if spec.name == "admin_user_create":
        missing = []
        if not arguments.get("username"):
            missing.append("登录账号")
        if not arguments.get("real_name"):
            missing.append("姓名")
        if not arguments.get("password"):
            missing.append("初始密码")
        return missing
    if spec.name == "admin_user_update":
        missing = []
        if not arguments.get("query"):
            missing.append("要修改的后台账号")
        if not _has_admin_user_update_arguments(arguments):
            missing.append("要修改的账号资料")
        return missing
    if spec.name == "admin_user_password_reset":
        missing = []
        if not arguments.get("query"):
            missing.append("要重置密码的后台账号")
        if not arguments.get("password"):
            missing.append("新密码")
        return missing
    if spec.name == "admin_user_permission_update":
        missing = []
        if not arguments.get("query"):
            missing.append("要调整权限的后台账号")
        if not arguments.get("action"):
            missing.append("权限调整方式")
        if not _has_admin_user_permission_update_arguments(arguments):
            missing.append("要调整的权限")
        return missing
    if spec.name == "platform_company_create":
        missing = []
        if not arguments.get("company_name"):
            missing.append("公司名称")
        if not arguments.get("real_name"):
            missing.append("联系人")
        if not arguments.get("password"):
            missing.append("初始密码")
        return missing
    if spec.name == "platform_company_update":
        missing = []
        if not arguments.get("company_id") and not arguments.get("query"):
            missing.append("要修改的客户公司")
        if not _has_platform_company_update_arguments(arguments):
            missing.append("要修改的客户公司内容")
        return missing
    if spec.name == "platform_company_admin_password_reset":
        missing = []
        if not arguments.get("company_id") and not arguments.get("query"):
            missing.append("要重置密码的客户公司")
        if not arguments.get("password"):
            missing.append("新密码")
        return missing
    if spec.name == "warehouse_create":
        missing = []
        if not arguments.get("name"):
            missing.append("仓库名称")
        return missing
    if spec.name == "warehouse_update":
        missing = []
        if not arguments.get("query"):
            missing.append("要修改的仓库")
        if not _has_warehouse_update_arguments(arguments):
            missing.append("要修改的仓库资料")
        return missing
    if spec.name == "warehouse_delete":
        missing = []
        if not arguments.get("query"):
            missing.append("要删除的仓库")
        return missing
    if spec.name == "inventory_unit_transfer":
        missing = []
        if not arguments.get("frame_numbers") and not arguments.get("query"):
            missing.append("要调拨的车架号或车辆线索")
        if not arguments.get("target_warehouse_name"):
            missing.append("目标仓库")
        return missing
    if spec.name == "inventory_stocktake":
        missing = []
        if not arguments.get("sku_id") and not arguments.get("product_query") and not arguments.get("query"):
            missing.append("要盘点的车型或商品")
        if arguments.get("actual_quantity") is None:
            missing.append("盘点后的实际库存数量")
        return missing
    if spec.name == "business_settings_update":
        if _has_business_settings_update_arguments(arguments):
            return []
        return ["要修改的经营参数"]
    if spec.name == "navigation_order_update":
        ordered_items = arguments.get("ordered_items")
        if isinstance(ordered_items, list) and ordered_items:
            valid_labels = {"AI 助理", "商品信息", "资料", "库存", "采购", "销售", "车辆状态", "验车", "财务"}
            valid_keys = {
                "assistant",
                "inventory",
                "reference",
                "stock",
                "stock-in",
                "stock-out",
                "vehicle-status",
                "inspection",
                "finance",
            }
            if len(ordered_items) == len(valid_labels) and (
                set(ordered_items) == valid_labels or set(ordered_items) == valid_keys
            ):
                return []
            return ["完整导航顺序"]
        if arguments.get("move_item") and arguments.get("position") is not None:
            return []
        if arguments.get("move_item"):
            return ["排序位置"]
        return ["新的导航顺序"]
    if spec.name == "vehicle_inspection_task_create":
        missing = []
        if not arguments.get("frame_numbers") and not arguments.get("query"):
            missing.append("要安排验车的车辆或车架号")
        if not arguments.get("inspection_site_name"):
            missing.append("检测场")
        if not arguments.get("inspector_name"):
            missing.append("检测人")
        return missing
    if spec.name == "vehicle_inspection_cancel":
        missing = []
        if not arguments.get("frame_number") and not arguments.get("query"):
            missing.append("要取消验车预约的车辆或车架号")
        return missing
    if spec.name == "vehicle_owner_bind":
        missing = []
        if not arguments.get("frame_number") and not arguments.get("query"):
            missing.append("要绑定车主资料的车辆或车架号")
        if not arguments.get("owner_name"):
            missing.append("客户/车主档案")
        return missing
    if spec.name == "vehicle_plate_update":
        missing = []
        if not arguments.get("frame_number") and not arguments.get("query"):
            missing.append("要更新上牌进度的车辆或车架号")
        if not arguments.get("action"):
            missing.append("要更新的上牌进度")
        if arguments.get("action") == "record_plate" and not arguments.get("plate_number"):
            missing.append("车牌号")
        return missing
    if spec.name == "vehicle_plate_schedule_update":
        missing = []
        if not arguments.get("frame_number") and not arguments.get("query"):
            missing.append("要设置选号预约的车辆或车架号")
        if not arguments.get("clear_schedule"):
            if not arguments.get("scheduled_at"):
                missing.append("选号预约时间")
            if not arguments.get("inspection_site_name"):
                missing.append("选号预约检测场")
        return missing
    if spec.name == "vehicle_plate_revert":
        missing = []
        if not arguments.get("frame_number") and not arguments.get("query"):
            missing.append("要回退上牌进度的车辆或车架号")
        if not arguments.get("action"):
            missing.append("要回退的上牌进度")
        return missing
    if spec.name == "vehicle_inspection_result_update":
        missing = []
        if not arguments.get("frame_number") and not arguments.get("query"):
            missing.append("要提交验车结果的车辆或车架号")
        if not arguments.get("result"):
            missing.append("验车结果")
        return missing
    if spec.name == "vehicle_inspection_result_revert":
        missing = []
        if not arguments.get("frame_number") and not arguments.get("query"):
            missing.append("要撤销验车结果的车辆或车架号")
        return missing
    return []


def _missing_product_create_fields(arguments: dict[str, Any]) -> list[str]:
    product_type = str(arguments.get("product_type") or "整车")
    missing: list[str] = []
    if not arguments.get("brand"):
        missing.append("品牌")
    if product_type == "整车":
        if not arguments.get("model_name"):
            missing.append("车型名称")
        if not arguments.get("vehicle_category"):
            missing.append("车辆大类")
        if arguments.get("vehicle_category") == "三轮车" and not arguments.get("vehicle_type"):
            missing.append("车型分类")
        if not arguments.get("colors"):
            missing.append("颜色")
    elif product_type == "电池":
        if not arguments.get("battery_spec"):
            missing.append("电池规格")
    elif product_type == "配件":
        if not arguments.get("model_name"):
            missing.append("配件名称")
        if not arguments.get("compatible_model"):
            missing.append("所属车型")
    return missing


def _has_product_update_arguments(arguments: dict[str, Any]) -> bool:
    text_keys = (
        "brand",
        "model_name",
        "compatible_model",
        "vehicle_category",
        "vehicle_type",
        "battery_spec",
        "image_url",
        "status",
    )
    if any(arguments.get(key) for key in text_keys):
        return True
    numeric_keys = (
        "motor_power",
        "stock_warning",
        "cost_price",
        "sale_price",
        "wholesale_price",
    )
    return any(arguments.get(key) is not None for key in numeric_keys)


def _has_color_group_update_arguments(arguments: dict[str, Any]) -> bool:
    if any(arguments.get(key) for key in ("brand", "name")):
        return True
    return any(
        isinstance(arguments.get(key), list) and bool(arguments.get(key))
        for key in ("colors", "add_colors", "remove_colors")
    )


def _missing_counterparty_create_fields(arguments: dict[str, Any]) -> list[str]:
    missing = []
    if not arguments.get("name"):
        missing.append("名称")
    if not arguments.get("role"):
        missing.append("角色")
    return missing


def _has_counterparty_update_arguments(arguments: dict[str, Any]) -> bool:
    text_keys = (
        "name",
        "subject_type",
        "contact_name",
        "phone",
        "address",
        "id_card_number",
        "id_card_front_key",
        "id_card_front_url",
        "id_card_back_key",
        "id_card_back_url",
        "remark",
        "status",
    )
    if any(arguments.get(key) for key in text_keys):
        return True
    roles = arguments.get("roles")
    return isinstance(roles, list) and bool(roles)


def _has_financial_record_update_arguments(arguments: dict[str, Any]) -> bool:
    text_keys = (
        "entry_type",
        "category",
        "account_name",
        "counterparty_name",
        "handler_name",
        "payment_method",
        "status",
        "remark",
    )
    return any(arguments.get(key) for key in text_keys) or arguments.get("amount") is not None


def _has_account_update_arguments(arguments: dict[str, Any]) -> bool:
    text_keys = (
        "name",
        "account_type",
        "institution_name",
        "account_holder",
        "status",
        "remark",
    )
    return any(arguments.get(key) for key in text_keys)


def _has_profile_update_arguments(arguments: dict[str, Any]) -> bool:
    return any(arguments.get(key) for key in ("real_name", "phone", "company_name"))


def _has_admin_user_update_arguments(arguments: dict[str, Any]) -> bool:
    return any(arguments.get(key) for key in ("real_name", "phone", "role", "status"))


def _has_admin_user_permission_update_arguments(arguments: dict[str, Any]) -> bool:
    return bool(arguments.get("permission_names") or arguments.get("permissions"))


def _has_platform_company_update_arguments(arguments: dict[str, Any]) -> bool:
    return any(
        arguments.get(key) is not None
        for key in ("company_name", "access_status", "trial_ends_at", "note")
    )


def _has_warehouse_update_arguments(arguments: dict[str, Any]) -> bool:
    text_keys = (
        "name",
        "contact_name",
        "contact_phone",
        "address",
        "status",
        "remark",
    )
    if any(arguments.get(key) for key in text_keys):
        return True
    return isinstance(arguments.get("is_default"), bool)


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


def _format_write_confirmation_message(*, spec: AssistantToolSpec, arguments: dict[str, Any]) -> str:
    lines = ["我准备执行这个操作，确认后我再提交："]
    if spec.name == "knowledge_article_create":
        lines.extend(_format_knowledge_create_confirmation(arguments))
    elif spec.name == "knowledge_article_delete":
        lines.extend(_format_knowledge_delete_confirmation(arguments))
    elif spec.name == "product_create":
        lines.extend(_format_product_confirmation(arguments))
    elif spec.name == "product_update":
        lines.extend(_format_product_update_confirmation(arguments))
    elif spec.name == "product_delete":
        lines.extend(_format_product_delete_confirmation(arguments))
    elif spec.name == "vehicle_type_order_update":
        lines.extend(_format_vehicle_type_order_confirmation(arguments))
    elif spec.name == "color_group_create":
        lines.extend(_format_color_group_create_confirmation(arguments))
    elif spec.name == "color_group_update":
        lines.extend(_format_color_group_update_confirmation(arguments))
    elif spec.name == "color_group_delete":
        lines.extend(_format_color_group_delete_confirmation(arguments))
    elif spec.name == "counterparty_create":
        lines.extend(_format_counterparty_confirmation(arguments))
    elif spec.name == "counterparty_update":
        lines.extend(_format_counterparty_update_confirmation(arguments))
    elif spec.name == "counterparty_delete":
        lines.extend(_format_counterparty_delete_confirmation(arguments))
    elif spec.name == "purchase_order_draft_create":
        lines.extend(_format_purchase_draft_confirmation(arguments))
    elif spec.name == "purchase_order_draft_update":
        lines.extend(_format_purchase_draft_update_confirmation(arguments))
    elif spec.name == "purchase_order_confirm":
        lines.extend(_format_purchase_order_confirm_confirmation(arguments))
    elif spec.name == "stock_in_draft_create":
        lines.extend(_format_stock_in_draft_confirmation(arguments))
    elif spec.name == "stock_in_draft_update":
        lines.extend(_format_stock_in_draft_update_confirmation(arguments))
    elif spec.name == "stock_in_confirm":
        lines.extend(_format_stock_in_confirm_confirmation(arguments))
    elif spec.name == "purchase_order_mark_inbound":
        lines.extend(_format_purchase_order_mark_inbound_confirmation(arguments))
    elif spec.name == "purchase_return_draft_create":
        lines.extend(_format_purchase_return_draft_confirmation(arguments))
    elif spec.name == "purchase_return_draft_update":
        lines.extend(_format_purchase_return_draft_update_confirmation(arguments))
    elif spec.name == "purchase_return_confirm":
        lines.extend(_format_purchase_return_confirm_confirmation(arguments))
    elif spec.name == "purchase_exchange_draft_create":
        lines.extend(_format_purchase_exchange_draft_confirmation(arguments))
    elif spec.name == "purchase_exchange_draft_update":
        lines.extend(_format_purchase_exchange_draft_update_confirmation(arguments))
    elif spec.name == "purchase_exchange_confirm":
        lines.extend(_format_purchase_exchange_confirm_confirmation(arguments))
    elif spec.name == "stock_out_draft_create":
        lines.extend(_format_stock_out_draft_confirmation(arguments))
    elif spec.name == "stock_out_draft_update":
        lines.extend(_format_stock_out_draft_update_confirmation(arguments))
    elif spec.name == "stock_out_confirm":
        lines.extend(_format_stock_out_confirm_confirmation(arguments))
    elif spec.name == "sales_return_draft_create":
        lines.extend(_format_sales_return_draft_confirmation(arguments))
    elif spec.name == "sales_return_draft_update":
        lines.extend(_format_sales_return_draft_update_confirmation(arguments))
    elif spec.name == "sales_return_confirm":
        lines.extend(_format_sales_return_confirm_confirmation(arguments))
    elif spec.name == "sales_exchange_draft_create":
        lines.extend(_format_sales_exchange_draft_confirmation(arguments))
    elif spec.name == "sales_exchange_draft_update":
        lines.extend(_format_sales_exchange_draft_update_confirmation(arguments))
    elif spec.name == "sales_exchange_confirm":
        lines.extend(_format_sales_exchange_confirm_confirmation(arguments))
    elif spec.name == "financial_record_create":
        lines.extend(_format_financial_record_confirmation(arguments))
    elif spec.name == "financial_record_update":
        lines.extend(_format_financial_record_update_confirmation(arguments))
    elif spec.name == "financial_record_delete":
        lines.extend(_format_financial_record_delete_confirmation(arguments))
    elif spec.name == "financial_record_pay":
        lines.extend(_format_financial_record_pay_confirmation(arguments))
    elif spec.name == "account_create":
        lines.extend(_format_account_confirmation(arguments))
    elif spec.name == "account_update":
        lines.extend(_format_account_update_confirmation(arguments))
    elif spec.name == "account_adjust":
        lines.extend(_format_account_adjust_confirmation(arguments))
    elif spec.name == "profile_update":
        lines.extend(_format_profile_update_confirmation(arguments))
    elif spec.name == "profile_password_update":
        lines.extend(_format_profile_password_update_confirmation(arguments))
    elif spec.name == "admin_user_create":
        lines.extend(_format_admin_user_create_confirmation(arguments))
    elif spec.name == "admin_user_update":
        lines.extend(_format_admin_user_update_confirmation(arguments))
    elif spec.name == "admin_user_password_reset":
        lines.extend(_format_admin_user_password_reset_confirmation(arguments))
    elif spec.name == "admin_user_permission_update":
        lines.extend(_format_admin_user_permission_update_confirmation(arguments))
    elif spec.name == "platform_company_create":
        lines.extend(_format_platform_company_create_confirmation(arguments))
    elif spec.name == "platform_company_update":
        lines.extend(_format_platform_company_update_confirmation(arguments))
    elif spec.name == "platform_company_admin_password_reset":
        lines.extend(_format_platform_company_admin_password_reset_confirmation(arguments))
    elif spec.name == "warehouse_create":
        lines.extend(_format_warehouse_confirmation(arguments))
    elif spec.name == "warehouse_update":
        lines.extend(_format_warehouse_update_confirmation(arguments))
    elif spec.name == "warehouse_delete":
        lines.extend(_format_warehouse_delete_confirmation(arguments))
    elif spec.name == "inventory_unit_transfer":
        lines.extend(_format_inventory_unit_transfer_confirmation(arguments))
    elif spec.name == "inventory_stocktake":
        lines.extend(_format_inventory_stocktake_confirmation(arguments))
    elif spec.name == "business_settings_update":
        lines.extend(_format_business_settings_confirmation(arguments))
    elif spec.name == "navigation_order_update":
        lines.extend(_format_navigation_order_confirmation(arguments))
    elif spec.name == "vehicle_inspection_task_create":
        lines.extend(_format_vehicle_inspection_task_confirmation(arguments))
    elif spec.name == "vehicle_inspection_cancel":
        lines.extend(_format_vehicle_inspection_cancel_confirmation(arguments))
    elif spec.name == "vehicle_owner_bind":
        lines.extend(_format_vehicle_owner_bind_confirmation(arguments))
    elif spec.name == "vehicle_inspection_result_update":
        lines.extend(_format_vehicle_inspection_result_confirmation(arguments))
    elif spec.name == "vehicle_inspection_result_revert":
        lines.extend(_format_vehicle_inspection_result_revert_confirmation(arguments))
    elif spec.name == "vehicle_plate_update":
        lines.extend(_format_vehicle_plate_update_confirmation(arguments))
    elif spec.name == "vehicle_plate_schedule_update":
        lines.extend(_format_vehicle_plate_schedule_confirmation(arguments))
    elif spec.name == "vehicle_plate_revert":
        lines.extend(_format_vehicle_plate_revert_confirmation(arguments))
    elif spec.name == "document_draft_delete":
        lines.extend(_format_document_draft_delete_confirmation(arguments))
    else:
        lines.append(f"操作：{spec.description}")
    lines.append("请回复“确认”执行，或回复“取消”。")
    return "\n".join(lines)


def _format_knowledge_create_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：保存 AI 知识",
        f"标题：{arguments.get('title') or '未填写'}",
    ]
    if arguments.get("key"):
        lines.append(f"键：{arguments['key']}")
    content = str(arguments.get("content") or "")
    if content:
        preview = content if len(content) <= 120 else f"{content[:117]}..."
        lines.append(f"内容：{preview}")
    tags = arguments.get("tags")
    if isinstance(tags, list) and tags:
        lines.append("标签：" + "、".join(str(item) for item in tags[:10]))
    lines.append("影响：保存后，AI 回答相关规则时会参考这条自定义知识。")
    return lines


def _format_knowledge_delete_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("key") or arguments.get("query") or "未填写"
    return [
        "操作：删除 AI 知识",
        f"目标：{target}",
        "影响：只删除自定义知识，内置系统知识不会被删除。",
    ]


def _format_vehicle_type_order_confirmation(arguments: dict[str, Any]) -> list[str]:
    ordered_types = arguments.get("ordered_types")
    if isinstance(ordered_types, list) and ordered_types:
        target = "、".join(str(item) for item in ordered_types)
    elif arguments.get("move_key"):
        position = arguments.get("position") or "未填写"
        target = f"{arguments['move_key']} 排第 {position}"
    else:
        target = "未填写"
    return [
        "操作：调整车型分类顺序",
        f"目标顺序：{target}",
        "影响：只调整车型分类在页面中的显示顺序，不修改商品资料、不影响库存。",
    ]


def _format_product_confirmation(arguments: dict[str, Any]) -> list[str]:
    product_type = str(arguments.get("product_type") or "整车")
    name = " ".join(str(part) for part in (arguments.get("brand"), arguments.get("model_name")) if part)
    lines = [f"操作：创建{product_type}商品资料", f"商品：{name or '未命名'}"]
    if arguments.get("vehicle_category"):
        lines.append(f"车辆大类：{arguments['vehicle_category']}")
    if arguments.get("vehicle_type"):
        lines.append(f"车型分类：{arguments['vehicle_type']}")
    if arguments.get("compatible_model"):
        lines.append(f"所属车型：{arguments['compatible_model']}")
    if arguments.get("battery_spec"):
        lines.append(f"电池规格：{arguments['battery_spec']}")
    colors = arguments.get("colors")
    if isinstance(colors, list) and colors:
        lines.append(f"颜色：{'、'.join(str(color) for color in colors)}")
    _append_money_line(lines, "成本价", arguments.get("cost_price"))
    _append_money_line(lines, "零售价", arguments.get("sale_price"))
    _append_money_line(lines, "批发价", arguments.get("wholesale_price"))
    if arguments.get("image_url"):
        lines.append("主图：已填写")
    return lines


def _format_product_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：更新商品资料",
        f"商品：{arguments.get('query') or '未填写'}",
    ]
    if arguments.get("product_type") and arguments.get("product_type") != "全部":
        lines.append(f"按类型查找：{arguments['product_type']}")
    if arguments.get("brand"):
        lines.append(f"品牌改为：{arguments['brand']}")
    if arguments.get("model_name"):
        lines.append(f"名称改为：{arguments['model_name']}")
    if arguments.get("compatible_model"):
        lines.append(f"所属车型改为：{arguments['compatible_model']}")
    if arguments.get("vehicle_category"):
        lines.append(f"车辆大类改为：{arguments['vehicle_category']}")
    if arguments.get("vehicle_type"):
        lines.append(f"车型分类改为：{arguments['vehicle_type']}")
    if arguments.get("motor_power") is not None:
        lines.append(f"电机功率改为：{arguments['motor_power']}")
    if arguments.get("battery_spec"):
        lines.append(f"电池规格改为：{arguments['battery_spec']}")
    if arguments.get("stock_warning") is not None:
        lines.append(f"库存预警值改为：{arguments['stock_warning']}")
    _append_money_line(lines, "成本价改为", arguments.get("cost_price"))
    _append_money_line(lines, "零售价改为", arguments.get("sale_price"))
    _append_money_line(lines, "批发价改为", arguments.get("wholesale_price"))
    if arguments.get("image_url"):
        lines.append("主图改为：已填写")
    if arguments.get("status"):
        lines.append(f"状态改为：{arguments['status']}")
    return lines


def _format_product_delete_confirmation(arguments: dict[str, Any]) -> list[str]:
    return [
        "操作：删除商品资料",
        f"商品：{arguments.get('query') or '未填写'}",
        f"商品类型：{arguments.get('product_type') or '全部'}",
        "影响：已有入库记录的商品会被系统规则拦截，不能删除。",
    ]


def _format_color_group_create_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：创建颜色组",
        f"品牌：{arguments.get('brand') or '未填写'}",
        f"名称：{arguments.get('name') or '未填写'}",
    ]
    _append_settings_list_line(lines, "颜色", arguments.get("colors"))
    return lines


def _format_color_group_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：更新颜色组",
        f"颜色组：{arguments.get('query') or '未填写'}",
    ]
    if arguments.get("lookup_brand"):
        lines.append(f"限定品牌：{arguments['lookup_brand']}")
    if arguments.get("brand"):
        lines.append(f"品牌改为：{arguments['brand']}")
    if arguments.get("name"):
        lines.append(f"名称改为：{arguments['name']}")
    _append_settings_list_line(lines, "颜色替换为", arguments.get("colors"))
    _append_settings_list_line(lines, "新增颜色", arguments.get("add_colors"))
    _append_settings_list_line(lines, "移除颜色", arguments.get("remove_colors"))
    return lines


def _format_color_group_delete_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：删除颜色组",
        f"颜色组：{arguments.get('query') or '未填写'}",
    ]
    if arguments.get("lookup_brand"):
        lines.append(f"限定品牌：{arguments['lookup_brand']}")
    lines.append("影响：已被车型使用的颜色组会被系统规则拦截，不能删除。")
    return lines


def _format_counterparty_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：创建往来对象",
        f"名称：{arguments.get('name') or '未填写'}",
        f"角色：{arguments.get('role') or '未填写'}",
    ]
    if arguments.get("subject_type"):
        lines.append(f"类型：{arguments['subject_type']}")
    if arguments.get("contact_name"):
        lines.append(f"联系人：{arguments['contact_name']}")
    if arguments.get("phone"):
        lines.append(f"电话：{arguments['phone']}")
    if arguments.get("address"):
        lines.append(f"地址：{arguments['address']}")
    if arguments.get("id_card_number"):
        lines.append("身份证号：已填写")
    if arguments.get("id_card_front_key") or arguments.get("id_card_front_url"):
        lines.append("身份证正面：已填写")
    if arguments.get("id_card_back_key") or arguments.get("id_card_back_url"):
        lines.append("身份证反面：已填写")
    return lines


def _format_counterparty_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：更新往来对象",
        f"对象：{arguments.get('query') or '未填写'}",
    ]
    if arguments.get("lookup_role") and arguments.get("lookup_role") != "全部":
        lines.append(f"按角色查找：{arguments['lookup_role']}")
    if arguments.get("name"):
        lines.append(f"名称改为：{arguments['name']}")
    if arguments.get("subject_type"):
        lines.append(f"类型改为：{arguments['subject_type']}")
    roles = arguments.get("roles")
    if isinstance(roles, list) and roles:
        lines.append(f"角色改为：{'、'.join(str(role) for role in roles)}")
    if arguments.get("contact_name"):
        lines.append(f"联系人改为：{arguments['contact_name']}")
    if arguments.get("phone"):
        lines.append(f"电话改为：{arguments['phone']}")
    if arguments.get("address"):
        lines.append(f"地址改为：{arguments['address']}")
    if arguments.get("id_card_number"):
        lines.append("身份证号改为：已填写")
    if arguments.get("id_card_front_key") or arguments.get("id_card_front_url"):
        lines.append("身份证正面改为：已填写")
    if arguments.get("id_card_back_key") or arguments.get("id_card_back_url"):
        lines.append("身份证反面改为：已填写")
    if arguments.get("remark"):
        lines.append(f"备注改为：{arguments['remark']}")
    if arguments.get("status"):
        lines.append(f"状态改为：{arguments['status']}")
    return lines


def _format_counterparty_delete_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：删除往来对象",
        f"对象：{arguments.get('query') or '未填写'}",
    ]
    if arguments.get("lookup_role") and arguments.get("lookup_role") != "全部":
        lines.append(f"按角色查找：{arguments['lookup_role']}")
    return lines


def _format_financial_record_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：创建财务收支记录",
        f"类型：{arguments.get('entry_type') or '未填写'}",
        f"分类：{arguments.get('category') or '未填写'}",
        f"金额：{arguments.get('amount') or '未填写'}",
        f"状态：{arguments.get('status') or '已结清'}",
    ]
    if arguments.get("counterparty_name"):
        lines.append(f"往来对象：{arguments['counterparty_name']}")
    if arguments.get("account_name"):
        lines.append(f"账户：{arguments['account_name']}")
    if arguments.get("payment_method"):
        lines.append(f"支付方式：{arguments['payment_method']}")
    if arguments.get("remark"):
        lines.append(f"备注：{arguments['remark']}")
    return lines


def _format_financial_record_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = (
        arguments.get("record_no")
        or arguments.get("related_order_no")
        or arguments.get("query")
        or "未填写"
    )
    lines = [
        "操作：更新财务收支记录",
        f"对象/记录：{target}",
    ]
    if arguments.get("entry_type"):
        lines.append(f"类型改为：{arguments['entry_type']}")
    if arguments.get("category"):
        lines.append(f"分类改为：{arguments['category']}")
    if arguments.get("amount") is not None:
        lines.append(f"金额改为：{arguments['amount']}")
    if arguments.get("account_name"):
        lines.append(f"账户改为：{arguments['account_name']}")
    if arguments.get("counterparty_name"):
        lines.append(f"往来对象改为：{arguments['counterparty_name']}")
    if arguments.get("handler_name"):
        lines.append(f"经办人改为：{arguments['handler_name']}")
    if arguments.get("payment_method"):
        lines.append(f"支付方式改为：{arguments['payment_method']}")
    if arguments.get("status"):
        lines.append(f"状态改为：{arguments['status']}")
    if arguments.get("remark"):
        lines.append(f"备注改为：{arguments['remark']}")
    return lines


def _format_financial_record_delete_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = (
        arguments.get("record_no")
        or arguments.get("related_order_no")
        or arguments.get("query")
        or "未填写"
    )
    return [
        "操作：删除财务收支记录",
        f"对象/记录：{target}",
        "影响：删除后会移除这笔经营收支及其账户流水联动；源单据生成的记录会被系统规则拦截。",
    ]


def _format_financial_record_pay_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = (
        arguments.get("record_no")
        or arguments.get("related_order_no")
        or arguments.get("counterparty_name")
        or arguments.get("query")
        or "未填写"
    )
    is_income = arguments.get("entry_type") == "收入"
    action_label = "登记收入收款" if is_income else "登记支出付款"
    lines = [
        f"操作：{action_label}",
        f"对象/记录：{target}",
        f"金额：{arguments.get('amount') if arguments.get('amount') is not None else '按未结清金额结清'}",
        f"支付方式：{arguments.get('payment_method') or '未填写'}",
    ]
    if arguments.get("account_name"):
        lines.append(f"账户：{arguments['account_name']}")
    if arguments.get("pay_full") is False and arguments.get("amount") is None:
        lines.append("结清方式：等待补充付款金额")
    return lines


def _format_account_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：创建资金账户",
        f"名称：{arguments.get('name') or '未填写'}",
        f"类型：{arguments.get('account_type') or '未填写'}",
        f"初始余额：{arguments.get('initial_balance') or 0}",
        f"状态：{arguments.get('status') or '启用'}",
    ]
    if arguments.get("institution_name"):
        lines.append(f"机构：{arguments['institution_name']}")
    if arguments.get("account_holder"):
        lines.append(f"户名：{arguments['account_holder']}")
    if arguments.get("remark"):
        lines.append(f"备注：{arguments['remark']}")
    return lines


def _format_account_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：更新资金账户",
        f"账户：{arguments.get('query') or '未填写'}",
    ]
    if arguments.get("name"):
        lines.append(f"名称改为：{arguments['name']}")
    if arguments.get("account_type"):
        lines.append(f"类型改为：{arguments['account_type']}")
    if arguments.get("institution_name"):
        lines.append(f"机构改为：{arguments['institution_name']}")
    if arguments.get("account_holder"):
        lines.append(f"户名改为：{arguments['account_holder']}")
    if arguments.get("status"):
        lines.append(f"状态改为：{arguments['status']}")
    if arguments.get("remark"):
        lines.append(f"备注改为：{arguments['remark']}")
    return lines


def _format_account_adjust_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：调整账户余额",
        f"账户：{arguments.get('query') or '未填写'}",
        f"方向：{arguments.get('entry_type') or '未填写'}",
        f"金额：{arguments.get('amount') or '未填写'}",
    ]
    if arguments.get("occurred_at"):
        lines.append(f"发生时间：{arguments['occurred_at']}")
    if arguments.get("remark"):
        lines.append(f"备注：{arguments['remark']}")
    return lines


def _format_warehouse_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：创建仓库",
        f"名称：{arguments.get('name') or '未填写'}",
        f"状态：{arguments.get('status') or '启用'}",
        f"设为默认：{'是' if arguments.get('is_default') else '否'}",
    ]
    if arguments.get("contact_name"):
        lines.append(f"联系人：{arguments['contact_name']}")
    if arguments.get("contact_phone"):
        lines.append(f"电话：{arguments['contact_phone']}")
    if arguments.get("address"):
        lines.append(f"地址：{arguments['address']}")
    if arguments.get("remark"):
        lines.append(f"备注：{arguments['remark']}")
    return lines


def _format_warehouse_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：更新仓库",
        f"仓库：{arguments.get('query') or '未填写'}",
    ]
    if arguments.get("name"):
        lines.append(f"名称改为：{arguments['name']}")
    if arguments.get("contact_name"):
        lines.append(f"联系人改为：{arguments['contact_name']}")
    if arguments.get("contact_phone"):
        lines.append(f"电话改为：{arguments['contact_phone']}")
    if arguments.get("address"):
        lines.append(f"地址改为：{arguments['address']}")
    if arguments.get("status"):
        lines.append(f"状态改为：{arguments['status']}")
    if isinstance(arguments.get("is_default"), bool):
        lines.append(f"设为默认：{'是' if arguments['is_default'] else '否'}")
    if arguments.get("remark"):
        lines.append(f"备注改为：{arguments['remark']}")
    return lines


def _format_warehouse_delete_confirmation(arguments: dict[str, Any]) -> list[str]:
    return [
        "操作：删除仓库",
        f"仓库：{arguments.get('query') or '未填写'}",
    ]


def _format_inventory_unit_transfer_confirmation(arguments: dict[str, Any]) -> list[str]:
    frame_numbers = arguments.get("frame_numbers")
    if isinstance(frame_numbers, list) and frame_numbers:
        target = "、".join(str(frame) for frame in frame_numbers[:5])
        if len(frame_numbers) > 5:
            target = f"{target} 等 {len(frame_numbers)} 辆"
    else:
        target = arguments.get("query") or "未填写"
    lines = [
        "操作：库存车辆调拨",
        f"车辆：{target}",
        f"目标仓库：{arguments.get('target_warehouse_name') or '未填写'}",
    ]
    if arguments.get("remark"):
        lines.append(f"备注：{arguments['remark']}")
    return lines


def _format_inventory_stocktake_confirmation(arguments: dict[str, Any]) -> list[str]:
    product = arguments.get("product_query") or arguments.get("query") or arguments.get("sku_id") or "未填写"
    actual_quantity = arguments.get("actual_quantity")
    lines = [
        "操作：库存盘点",
        f"商品：{product}",
        f"颜色：{arguments.get('color') or '未填写'}",
        f"盘点后实际库存：{'未填写' if actual_quantity is None else actual_quantity}",
    ]
    frame_numbers = arguments.get("frame_numbers")
    if isinstance(frame_numbers, list) and frame_numbers:
        target = "、".join(str(frame) for frame in frame_numbers[:5])
        if len(frame_numbers) > 5:
            target = f"{target} 等 {len(frame_numbers)} 辆"
        lines.append(f"冲减车架号：{target}")
    if arguments.get("remark"):
        lines.append(f"备注：{arguments['remark']}")
    return lines


def _format_business_settings_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = ["操作：更新经营参数"]
    if arguments.get("default_stock_warning") is not None:
        lines.append(f"库存预警值改为：{arguments['default_stock_warning']}")
    _append_settings_list_line(lines, "收入分类替换为", arguments.get("finance_income_categories"))
    _append_settings_list_line(lines, "支出分类替换为", arguments.get("finance_expense_categories"))
    _append_settings_list_line(lines, "支付方式替换为", arguments.get("finance_payment_methods"))
    _append_settings_list_line(lines, "新增收入分类", arguments.get("add_income_categories"))
    _append_settings_list_line(lines, "新增支出分类", arguments.get("add_expense_categories"))
    _append_settings_list_line(lines, "新增支付方式", arguments.get("add_payment_methods"))
    _append_settings_list_line(lines, "移除收入分类", arguments.get("remove_income_categories"))
    _append_settings_list_line(lines, "移除支出分类", arguments.get("remove_expense_categories"))
    _append_settings_list_line(lines, "移除支付方式", arguments.get("remove_payment_methods"))
    if len(lines) == 1:
        lines.append("内容：未填写")
    return lines


def _format_navigation_order_confirmation(arguments: dict[str, Any]) -> list[str]:
    ordered_items = arguments.get("ordered_items")
    if isinstance(ordered_items, list) and ordered_items:
        target = "、".join(str(item) for item in ordered_items)
    elif arguments.get("move_item"):
        position = arguments.get("position") or "未填写"
        target = f"{arguments['move_item']} 排第 {position}"
    else:
        target = "未填写"
    return [
        "操作：调整导航顺序",
        f"目标顺序：{target}",
        "影响：只调整你的页面导航显示顺序，不影响业务数据。",
    ]


def _format_profile_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = ["操作：更新当前账号资料"]
    if arguments.get("real_name"):
        lines.append(f"姓名改为：{arguments['real_name']}")
    if arguments.get("phone"):
        lines.append(f"手机号改为：{arguments['phone']}")
    if arguments.get("company_name"):
        lines.append(f"公司名称改为：{arguments['company_name']}")
    if len(lines) == 1:
        lines.append("内容：未填写")
    return lines


def _format_profile_password_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    return [
        "操作：修改当前账号密码",
        f"当前密码：{'已填写' if arguments.get('current_password') else '未填写'}",
        f"新密码：{'已填写' if arguments.get('new_password') else '未填写'}",
    ]


def _format_admin_user_create_confirmation(arguments: dict[str, Any]) -> list[str]:
    return [
        "操作：创建后台账号",
        f"登录账号：{arguments.get('username') or '未填写'}",
        f"姓名：{arguments.get('real_name') or '未填写'}",
        f"角色：{arguments.get('role') or '店长'}",
        f"状态：{arguments.get('status') or '启用'}",
        f"手机号：{arguments.get('phone') or '未填写'}",
        f"初始密码：{'已填写' if arguments.get('password') else '未填写'}",
    ]


def _format_admin_user_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：更新后台账号",
        f"账号：{arguments.get('query') or '未填写'}",
    ]
    if arguments.get("real_name"):
        lines.append(f"姓名改为：{arguments['real_name']}")
    if arguments.get("phone"):
        lines.append(f"手机号改为：{arguments['phone']}")
    if arguments.get("role"):
        lines.append(f"角色改为：{arguments['role']}")
    if arguments.get("status"):
        lines.append(f"状态改为：{arguments['status']}")
    return lines


def _format_admin_user_password_reset_confirmation(arguments: dict[str, Any]) -> list[str]:
    return [
        "操作：重置后台账号密码",
        f"账号：{arguments.get('query') or '未填写'}",
        f"新密码：{'已填写' if arguments.get('password') else '未填写'}",
    ]


def _format_admin_user_permission_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    action_text = {
        "add": "新增权限",
        "remove": "移除权限",
        "set": "替换为这些权限",
    }.get(str(arguments.get("action") or ""), "未填写")
    permission_items = arguments.get("permission_names") or arguments.get("permissions") or []
    if isinstance(permission_items, list):
        permission_text = "、".join(str(item) for item in permission_items if item) or "未填写"
    else:
        permission_text = str(permission_items or "未填写")
    return [
        "操作：更新后台账号权限",
        f"账号：{arguments.get('query') or '未填写'}",
        f"方式：{action_text}",
        f"权限：{permission_text}",
    ]


def _format_platform_company_create_confirmation(arguments: dict[str, Any]) -> list[str]:
    return [
        "操作：开通客户公司",
        f"公司名称：{arguments.get('company_name') or '未填写'}",
        f"管理员账号：{arguments.get('username') or '默认使用公司名称'}",
        f"联系人：{arguments.get('real_name') or '未填写'}",
        f"手机号：{arguments.get('phone') or '未填写'}",
        f"开通状态：{arguments.get('access_status') or '试用'}",
        f"试用天数：{arguments.get('trial_days') or '未填写'}",
        f"初始密码：{'已填写' if arguments.get('password') else '未填写'}",
    ]


def _format_platform_company_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("company_id") or arguments.get("query") or "未填写"
    lines = [
        "操作：更新客户公司",
        f"客户公司：{target}",
    ]
    if arguments.get("company_name"):
        lines.append(f"公司名称改为：{arguments['company_name']}")
    if arguments.get("access_status"):
        lines.append(f"开通状态改为：{arguments['access_status']}")
    if arguments.get("trial_ends_at"):
        lines.append(f"试用截止改为：{arguments['trial_ends_at']}")
    if arguments.get("note") is not None:
        lines.append(f"备注改为：{arguments.get('note') or '清空'}")
    return lines


def _format_platform_company_admin_password_reset_confirmation(arguments: dict[str, Any]) -> list[str]:
    return [
        "操作：重置客户公司管理员密码",
        f"客户公司：{arguments.get('company_id') or arguments.get('query') or '未填写'}",
        f"新密码：{'已填写' if arguments.get('password') else '未填写'}",
    ]


def _format_vehicle_plate_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    action = arguments.get("action")
    action_text = {
        "number_picked": "标记已选号",
        "record_plate": "登记车牌号并标记已上牌",
        "ship_plate": "标记号牌已邮寄",
    }.get(action, "更新上牌进度")
    target = arguments.get("frame_number") or arguments.get("query") or "未填写"
    lines = [
        f"操作：{action_text}",
        f"车辆：{target}",
    ]
    if arguments.get("plate_number"):
        lines.append(f"车牌号：{arguments['plate_number']}")
    return lines


def _format_vehicle_plate_schedule_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("frame_number") or arguments.get("query") or "未填写"
    if arguments.get("clear_schedule"):
        return [
            "操作：清空选号预约",
            f"车辆：{target}",
        ]
    return [
        "操作：设置选号预约",
        f"车辆：{target}",
        f"检测场：{arguments.get('inspection_site_name') or '未填写'}",
        f"预约时间：{arguments.get('scheduled_at') or '未填写'}",
    ]


def _format_vehicle_plate_revert_confirmation(arguments: dict[str, Any]) -> list[str]:
    action = arguments.get("action")
    action_text = {
        "revert_number_picked": "撤销选号，退回待选号",
        "revert_plate_number": "撤销上牌，退回已选号",
        "revert_plate_shipment": "撤销号牌邮寄，退回已上牌",
    }.get(action, "回退上牌进度")
    target = arguments.get("frame_number") or arguments.get("query") or "未填写"
    return [
        f"操作：{action_text}",
        f"车辆：{target}",
    ]


def _format_vehicle_inspection_task_confirmation(arguments: dict[str, Any]) -> list[str]:
    frame_numbers = arguments.get("frame_numbers")
    if isinstance(frame_numbers, list) and frame_numbers:
        target = "、".join(str(frame) for frame in frame_numbers[:5])
        if len(frame_numbers) > 5:
            target = f"{target} 等 {len(frame_numbers)} 辆"
    else:
        target = arguments.get("query") or "未填写"
    lines = [
        "操作：安排验车任务",
        f"车辆：{target}",
        f"检测场：{arguments.get('inspection_site_name') or '未填写'}",
        f"检测人：{arguments.get('inspector_name') or '未填写'}",
    ]
    if arguments.get("scheduled_at"):
        lines.append(f"预约时间：{arguments['scheduled_at']}")
    if arguments.get("remark"):
        lines.append(f"备注：{arguments['remark']}")
    return lines


def _format_vehicle_inspection_cancel_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("frame_number") or arguments.get("query") or "未填写"
    return [
        "操作：取消验车预约",
        f"车辆：{target}",
        "影响：取消后车辆会回到待安排验车状态。",
    ]


def _format_vehicle_owner_bind_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("frame_number") or arguments.get("query") or "未填写"
    return [
        "操作：绑定车主资料",
        f"车辆：{target}",
        f"车主档案：{arguments.get('owner_name') or '未填写'}",
    ]


def _format_vehicle_inspection_result_confirmation(arguments: dict[str, Any]) -> list[str]:
    result_text = {"passed": "通过", "failed": "不通过"}.get(arguments.get("result"), "未填写")
    target = arguments.get("frame_number") or arguments.get("query") or "未填写"
    lines = [
        "操作：提交验车结果",
        f"车辆：{target}",
        f"结果：{result_text}",
    ]
    if arguments.get("result_remark"):
        lines.append(f"备注：{arguments['result_remark']}")
    return lines


def _format_vehicle_inspection_result_revert_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("frame_number") or arguments.get("query") or "未填写"
    return [
        "操作：撤销验车结果",
        f"车辆：{target}",
        "影响：撤销后车辆会回到待安排验车状态；如已有上牌进度，系统会先拦截。",
    ]


def _format_document_draft_delete_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("order_no") or arguments.get("query") or "未填写"
    return [
        "操作：删除业务草稿单",
        f"类型：{arguments.get('document_type') or '全部'}",
        f"单据：{target}",
        "影响：确认后只会删除草稿单；已确认或已完成单据不会删除。",
    ]


def _append_settings_list_line(lines: list[str], label: str, value: Any) -> None:
    if isinstance(value, list) and value:
        lines.append(f"{label}：{'、'.join(str(item) for item in value)}")


def _format_purchase_draft_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：创建采购下单草稿",
        f"供应商：{arguments.get('supplier_name') or '未填写'}",
    ]
    lines.extend(_format_draft_items(arguments.get("items"), price_label="进价"))
    return lines


def _format_purchase_draft_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("order_no") or arguments.get("query") or "未填写"
    lines = [
        "操作：修改采购下单草稿",
        f"单据：{target}",
    ]
    if arguments.get("supplier_name"):
        lines.append(f"供应商改为：{arguments['supplier_name']}")
    if arguments.get("remark") is not None:
        lines.append(f"备注改为：{arguments.get('remark') or '清空'}")
    if arguments.get("items"):
        lines.extend(_format_draft_items(arguments.get("items"), price_label="进价"))
    lines.append("影响：只更新草稿，不确认下单、不生成应付记录。")
    return lines


def _format_purchase_order_confirm_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("order_no") or arguments.get("query") or "未填写"
    return [
        "操作：确认采购下单",
        f"单据：{target}",
        "影响：确认后采购草稿会变成已下单，并生成未结清应付记录。",
    ]


def _format_stock_in_draft_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：创建入库草稿",
        f"供应商：{arguments.get('supplier_name') or '未填写'}",
    ]
    if arguments.get("warehouse_name"):
        lines.append(f"仓库：{arguments['warehouse_name']}")
    lines.extend(_format_draft_items(arguments.get("items"), price_label="进价"))
    lines.append("影响：只保存草稿，不增加库存、不写入车架号台账。")
    return lines


def _format_stock_in_draft_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("order_no") or arguments.get("query") or "未填写"
    lines = [
        "操作：修改入库草稿",
        f"单据：{target}",
    ]
    if arguments.get("supplier_name"):
        lines.append(f"供应商改为：{arguments['supplier_name']}")
    if arguments.get("warehouse_name"):
        lines.append(f"仓库改为：{arguments['warehouse_name']}")
    if arguments.get("items"):
        lines.extend(_format_draft_items(arguments.get("items"), price_label="进价"))
    lines.append("影响：只更新草稿，不增加库存、不写入车架号台账。")
    return lines


def _format_stock_in_confirm_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("order_no") or arguments.get("query") or "未填写"
    return [
        "操作：确认入库",
        f"单据：{target}",
        "影响：确认后会增加库存，并写入车架号台账。",
    ]


def _format_purchase_order_mark_inbound_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("order_no") or arguments.get("query") or "未填写"
    return [
        "操作：标记采购单已入库",
        f"单据：{target}",
        "影响：只更新采购下单状态为已入库，不增加库存、不写入车架号台账。",
    ]


def _format_purchase_return_draft_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：创建采购退货草稿",
        f"供应商：{arguments.get('supplier_name') or '未填写'}",
    ]
    if arguments.get("warehouse_name"):
        lines.append(f"仓库：{arguments['warehouse_name']}")
    lines.extend(_format_draft_items(arguments.get("items"), price_label="进价"))
    return lines


def _format_purchase_return_draft_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("order_no") or arguments.get("query") or "未填写"
    lines = [
        "操作：修改采购退货草稿",
        f"单据：{target}",
    ]
    if arguments.get("supplier_name"):
        lines.append(f"供应商改为：{arguments['supplier_name']}")
    if arguments.get("warehouse_name"):
        lines.append(f"仓库改为：{arguments['warehouse_name']}")
    if arguments.get("remark") is not None:
        lines.append(f"备注改为：{arguments.get('remark') or '清空'}")
    if arguments.get("items"):
        lines.extend(_format_draft_items(arguments.get("items"), price_label="进价"))
    lines.append("影响：只更新草稿，不确认退货、不扣库存、不生成应收应付。")
    return lines


def _format_purchase_return_confirm_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("order_no") or arguments.get("query") or "未填写"
    return [
        "操作：确认采购退货",
        f"单据：{target}",
        "影响：确认后会扣减库存、作废对应车架号，并生成未结清应收退款记录。",
    ]


def _format_purchase_exchange_draft_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：创建采购换货草稿",
        f"供应商：{arguments.get('supplier_name') or '未填写'}",
    ]
    if arguments.get("warehouse_name"):
        lines.append(f"仓库：{arguments['warehouse_name']}")
    raw_items = arguments.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        lines.append("明细：未填写")
        return lines
    lines.append("明细：")
    for index, item in enumerate(raw_items[:5], start=1):
        if not isinstance(item, dict):
            continue
        from_product = item.get("from_product_query") or item.get("from_sku_id") or "未填写换出商品"
        to_product = item.get("to_product_query") or item.get("to_sku_id") or "未填写换入商品"
        from_color = f" {item['from_color']}" if item.get("from_color") else ""
        to_color = f" {item['to_color']}" if item.get("to_color") else ""
        quantity = item.get("quantity") or "未填数量"
        difference = item.get("difference_amount")
        difference_text = f"，差额 {difference}" if difference is not None else ""
        lines.append(f"{index}. 换出 {from_product}{from_color} -> 换入 {to_product}{to_color} x {quantity}{difference_text}")
    if len(raw_items) > 5:
        lines.append(f"另有 {len(raw_items) - 5} 条明细未展开。")
    return lines


def _format_purchase_exchange_draft_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("order_no") or arguments.get("query") or "未填写"
    lines = [
        "操作：修改采购换货草稿",
        f"单据：{target}",
    ]
    if arguments.get("supplier_name"):
        lines.append(f"供应商改为：{arguments['supplier_name']}")
    if arguments.get("warehouse_name"):
        lines.append(f"仓库改为：{arguments['warehouse_name']}")
    if arguments.get("remark") is not None:
        lines.append(f"备注改为：{arguments.get('remark') or '清空'}")
    raw_items = arguments.get("items")
    if isinstance(raw_items, list) and raw_items:
        lines.append("明细：")
        for index, item in enumerate(raw_items[:5], start=1):
            if not isinstance(item, dict):
                continue
            from_product = item.get("from_product_query") or item.get("from_sku_id") or "沿用原换出商品"
            to_product = item.get("to_product_query") or item.get("to_sku_id") or "沿用原换入商品"
            from_color = f" {item['from_color']}" if item.get("from_color") else ""
            to_color = f" {item['to_color']}" if item.get("to_color") else ""
            quantity = item.get("quantity") or "沿用原数量"
            difference = item.get("difference_amount")
            difference_text = f"，差额 {difference}" if difference is not None else ""
            lines.append(f"{index}. 换出 {from_product}{from_color} -> 换入 {to_product}{to_color} x {quantity}{difference_text}")
        if len(raw_items) > 5:
            lines.append(f"另有 {len(raw_items) - 5} 条明细未展开。")
    else:
        lines.append("明细：未填写")
    lines.append("影响：只更新草稿，不确认换货、不调整库存、不生成应收应付。")
    return lines


def _format_purchase_exchange_confirm_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("order_no") or arguments.get("query") or "未填写"
    return [
        "操作：确认采购换货",
        f"单据：{target}",
        "影响：确认后会扣减换出库存、增加换入库存，并按差额生成补退差额记录。",
    ]


def _format_stock_out_draft_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：创建销售出库草稿",
        f"客户：{arguments.get('customer_name') or '未填写'}",
        f"类型：{arguments.get('outbound_type') or '批发'}",
    ]
    if arguments.get("warehouse_name"):
        lines.append(f"仓库：{arguments['warehouse_name']}")
    lines.extend(_format_draft_items(arguments.get("items"), price_label="售价"))
    return lines


def _format_stock_out_draft_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("order_no") or arguments.get("query") or "未填写"
    lines = [
        "操作：修改销售出库草稿",
        f"单据：{target}",
    ]
    if arguments.get("customer_name"):
        lines.append(f"客户：{arguments['customer_name']}")
    if arguments.get("outbound_type"):
        lines.append(f"类型：{arguments['outbound_type']}")
    if arguments.get("warehouse_name"):
        lines.append(f"仓库：{arguments['warehouse_name']}")
    if arguments.get("remark"):
        lines.append(f"备注：{arguments['remark']}")
    lines.extend(_format_draft_items(arguments.get("items"), price_label="售价"))
    lines.append("影响：只更新草稿，不确认出库、不扣库存、不生成收款记录。")
    return lines


def _format_stock_out_confirm_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("order_no") or arguments.get("query") or "未填写"
    return [
        "操作：确认销售出库",
        f"单据：{target}",
        "影响：确认后会扣减库存、更新车辆出库状态，并生成收款/应收记录。",
    ]


def _format_sales_return_draft_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：创建销售退货草稿",
        f"客户：{arguments.get('customer_name') or '未填写'}",
        f"类型：{arguments.get('business_type') or '零售'}",
    ]
    if arguments.get("warehouse_name"):
        lines.append(f"仓库：{arguments['warehouse_name']}")
    if arguments.get("source_stock_out_order_no"):
        lines.append(f"原出库单：{arguments['source_stock_out_order_no']}")
    lines.extend(_format_draft_items(arguments.get("items"), price_label="售价"))
    return lines


def _format_sales_return_draft_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("order_no") or arguments.get("query") or "未填写"
    lines = [
        "操作：修改销售退货草稿",
        f"单据：{target}",
    ]
    if arguments.get("customer_name"):
        lines.append(f"客户：{arguments['customer_name']}")
    if arguments.get("business_type"):
        lines.append(f"类型：{arguments['business_type']}")
    if arguments.get("warehouse_name"):
        lines.append(f"仓库：{arguments['warehouse_name']}")
    if arguments.get("source_stock_out_order_no"):
        lines.append(f"原出库单：{arguments['source_stock_out_order_no']}")
    if arguments.get("remark") is not None:
        lines.append(f"备注：{arguments.get('remark') or '清空'}")
    lines.extend(_format_draft_items(arguments.get("items"), price_label="售价"))
    lines.append("影响：只更新草稿，不确认退货、不回库存、不生成退款记录。")
    return lines


def _format_sales_return_confirm_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("order_no") or arguments.get("query") or "未填写"
    return [
        "操作：确认销售退货",
        f"单据：{target}",
        "影响：确认后会回库存、更新车辆状态，并生成未结清应退货款记录。",
    ]


def _format_sales_exchange_draft_confirmation(arguments: dict[str, Any]) -> list[str]:
    lines = [
        "操作：创建销售换货草稿",
        f"客户：{arguments.get('customer_name') or '未填写'}",
        f"类型：{arguments.get('business_type') or '零售'}",
    ]
    if arguments.get("warehouse_name"):
        lines.append(f"仓库：{arguments['warehouse_name']}")
    if arguments.get("source_stock_out_order_no"):
        lines.append(f"原出库单：{arguments['source_stock_out_order_no']}")
    raw_items = arguments.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        lines.append("明细：未填写")
        return lines
    lines.append("明细：")
    for index, item in enumerate(raw_items[:5], start=1):
        if not isinstance(item, dict):
            continue
        from_product = item.get("from_product_query") or item.get("from_sku_id") or "未填写换出商品"
        to_product = item.get("to_product_query") or item.get("to_sku_id") or "未填写换入商品"
        from_color = f" {item['from_color']}" if item.get("from_color") else ""
        to_color = f" {item['to_color']}" if item.get("to_color") else ""
        quantity = item.get("quantity") or "未填数量"
        difference = item.get("difference_amount")
        difference_text = f"，差额 {difference}" if difference is not None else ""
        lines.append(f"{index}. 换出 {from_product}{from_color} -> 换入 {to_product}{to_color} x {quantity}{difference_text}")
    if len(raw_items) > 5:
        lines.append(f"另有 {len(raw_items) - 5} 条明细未展开。")
    return lines


def _format_sales_exchange_draft_update_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("order_no") or arguments.get("query") or "未填写"
    lines = [
        "操作：修改销售换货草稿",
        f"单据：{target}",
    ]
    if arguments.get("customer_name"):
        lines.append(f"客户：{arguments['customer_name']}")
    if arguments.get("business_type"):
        lines.append(f"类型：{arguments['business_type']}")
    if arguments.get("warehouse_name"):
        lines.append(f"仓库：{arguments['warehouse_name']}")
    if arguments.get("source_stock_out_order_no"):
        lines.append(f"原出库单：{arguments['source_stock_out_order_no']}")
    raw_items = arguments.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        lines.append("明细：未填写")
    else:
        lines.append("明细：")
        for index, item in enumerate(raw_items[:5], start=1):
            if not isinstance(item, dict):
                continue
            from_product = item.get("from_product_query") or item.get("from_sku_id") or "原换出商品"
            to_product = item.get("to_product_query") or item.get("to_sku_id") or "原换入商品"
            from_color = f" {item['from_color']}" if item.get("from_color") else ""
            to_color = f" {item['to_color']}" if item.get("to_color") else ""
            quantity = item.get("quantity") or "原数量"
            difference = item.get("difference_amount")
            difference_text = f"，差额 {difference}" if difference is not None else ""
            lines.append(
                f"{index}. 换出 {from_product}{from_color} -> 换入 {to_product}{to_color} x {quantity}{difference_text}"
            )
        if len(raw_items) > 5:
            lines.append(f"另有 {len(raw_items) - 5} 条明细未展开。")
    lines.append("影响：只更新草稿，不确认换货、不调整库存、不生成补退差额记录。")
    return lines


def _format_sales_exchange_confirm_confirmation(arguments: dict[str, Any]) -> list[str]:
    target = arguments.get("order_no") or arguments.get("query") or "未填写"
    return [
        "操作：确认销售换货",
        f"单据：{target}",
        "影响：确认后会调整换出/换入库存、更新车辆状态，并按差额生成补退差额记录。",
    ]


def _format_draft_items(raw_items: Any, *, price_label: str) -> list[str]:
    if not isinstance(raw_items, list) or not raw_items:
        return ["明细：未填写"]
    lines = ["明细："]
    for index, item in enumerate(raw_items[:5], start=1):
        if not isinstance(item, dict):
            continue
        product = item.get("product_query") or item.get("sku_id") or "未填写商品"
        color = f" {item['color']}" if item.get("color") else ""
        quantity = item.get("quantity") or "未填数量"
        price = item.get("unit_cost") if price_label == "进价" else item.get("unit_price")
        price_text = f"，{price_label} {price}" if price is not None else ""
        frame_numbers = item.get("frame_numbers") if isinstance(item.get("frame_numbers"), list) else []
        frame_text = f"，车架号 {'、'.join(str(frame) for frame in frame_numbers)}" if frame_numbers else ""
        lines.append(f"{index}. {product}{color} x {quantity}{price_text}{frame_text}")
    if len(raw_items) > 5:
        lines.append(f"另有 {len(raw_items) - 5} 条明细未展开。")
    return lines


def _append_money_line(lines: list[str], label: str, value: Any) -> None:
    if value is not None:
        lines.append(f"{label}：{value} 元")
