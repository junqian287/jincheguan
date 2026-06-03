from __future__ import annotations

from dataclasses import dataclass
from typing import get_args

from app.modules.assistant.contracts.main_agent import AssistantIntent


@dataclass(frozen=True)
class AssistantBusinessSubgraph:
    key: str
    name: str
    description: str
    intents: frozenset[str]


ASSISTANT_BUSINESS_SUBGRAPHS: tuple[AssistantBusinessSubgraph, ...] = (
    AssistantBusinessSubgraph(
        "inventory",
        "库存子图",
        "库存查询、调拨、盘点和车辆状态相关意图。",
        frozenset(
            {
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
            }
        ),
    ),
    AssistantBusinessSubgraph(
        "catalog",
        "商品/车辆子图",
        "商品、车辆、车型顺序和颜色组相关意图。",
        frozenset(
            {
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
            }
        ),
    ),
    AssistantBusinessSubgraph(
        "purchase",
        "采购/入库子图",
        "采购下单、入库、采购退货和采购换货相关意图。",
        frozenset(
            {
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
            }
        ),
    ),
    AssistantBusinessSubgraph(
        "sales",
        "销售/出库子图",
        "销售出库、销售退货和销售换货相关意图。",
        frozenset(
            {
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
            }
        ),
    ),
    AssistantBusinessSubgraph(
        "counterparty",
        "往来单位子图",
        "客户、供应商和其他往来对象相关意图。",
        frozenset(
            {
                "counterparty_query",
                "counterparty_create",
                "counterparty_update",
                "counterparty_delete",
            }
        ),
    ),
    AssistantBusinessSubgraph(
        "finance",
        "财务子图",
        "收支、账户、应收应付和财务报表相关意图。",
        frozenset(
            {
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
            }
        ),
    ),
    AssistantBusinessSubgraph(
        "admin",
        "后台管理子图",
        "账号、权限、经营参数、仓库和平台公司相关意图。",
        frozenset(
            {
                "warehouse_query",
                "warehouse_create",
                "warehouse_update",
                "warehouse_delete",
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
                "business_settings_query",
                "business_settings_update",
            }
        ),
    ),
    AssistantBusinessSubgraph(
        "knowledge",
        "AI 知识库子图",
        "AI 知识查询、新增、删除和文件使用说明相关意图。",
        frozenset(
            {
                "knowledge_query",
                "knowledge_create",
                "knowledge_delete",
                "file_upload_policy_query",
                "document_list_query",
                "document_status_query",
                "document_draft_delete",
            }
        ),
    ),
    AssistantBusinessSubgraph(
        "audit",
        "报表/审计子图",
        "经营概览、审计日志、待办和报表相关意图。",
        frozenset(
            {
                "business_overview",
                "todo_query",
                "audit_log_query",
            }
        ),
    ),
)


NON_BUSINESS_SUBGRAPH_INTENTS = frozenset({"capability_help", "general_chat", "unknown", "risk_boundary"})


def _build_intent_index() -> dict[str, AssistantBusinessSubgraph]:
    index: dict[str, AssistantBusinessSubgraph] = {}
    for subgraph in ASSISTANT_BUSINESS_SUBGRAPHS:
        for intent in subgraph.intents:
            existing = index.get(intent)
            if existing is not None:
                raise RuntimeError(f"assistant intent {intent!r} mapped to both {existing.key!r} and {subgraph.key!r}")
            index[intent] = subgraph

    all_intents = set(get_args(AssistantIntent))
    missing = all_intents - set(index) - NON_BUSINESS_SUBGRAPH_INTENTS
    if missing:
        raise RuntimeError(f"assistant intents missing business subgraph mapping: {sorted(missing)!r}")
    return index


INTENT_BUSINESS_SUBGRAPH_INDEX = _build_intent_index()


def list_business_subgraph_keys() -> list[str]:
    return [item.key for item in ASSISTANT_BUSINESS_SUBGRAPHS]


def resolve_business_subgraph(intent: str | None) -> AssistantBusinessSubgraph | None:
    if intent is None:
        return None
    return INTENT_BUSINESS_SUBGRAPH_INDEX.get(intent)
