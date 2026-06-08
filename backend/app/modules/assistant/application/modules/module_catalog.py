from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AssistantModuleAgentSpec:
    module: str
    description: str
    preferred_tools: tuple[str, ...]


MODULE_AGENT_CATALOG: dict[str, AssistantModuleAgentSpec] = {
    "purchase": AssistantModuleAgentSpec(
        module="purchase",
        description="采购、入库、采购退货、采购换货和到货标记。",
        preferred_tools=(
            "purchase_order_draft_create",
            "purchase_order_confirm",
            "stock_in_draft_create",
            "stock_in_auto",
            "stock_in_confirm",
            "purchase_return_draft_create",
            "purchase_exchange_draft_create",
            "purchase_order_mark_inbound",
        ),
    ),
    "sales": AssistantModuleAgentSpec(
        module="sales",
        description="销售出库、销售退货和销售换货。",
        preferred_tools=(
            "stock_out_draft_create",
            "stock_out_confirm",
            "sales_return_draft_create",
            "sales_exchange_draft_create",
        ),
    ),
    "inventory": AssistantModuleAgentSpec(
        module="inventory",
        description="库存查询、库存风险、单车调拨、盘点、验车和上牌。",
        preferred_tools=(
            "vehicle_inventory_lookup",
            "inventory_risk_lookup",
            "inventory_unit_transfer",
            "inventory_stocktake",
        ),
    ),
    "finance": AssistantModuleAgentSpec(
        module="finance",
        description="收支、账户、收付款、结清、流水查询。",
        preferred_tools=(
            "financial_summary_lookup",
            "financial_record_create",
            "financial_record_pay",
            "account_transaction_lookup",
        ),
    ),
    "admin": AssistantModuleAgentSpec(
        module="admin",
        description="账号、权限、平台公司、经营参数、导航、审计。",
        preferred_tools=(
            "admin_user_lookup",
            "admin_user_permission_update",
            "business_settings_lookup",
            "audit_log_lookup",
        ),
    ),
}
