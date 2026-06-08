from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.modules.assistant.contracts.main_agent import AssistantIntent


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
