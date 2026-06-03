from __future__ import annotations

from typing import Any

from app.modules.assistant.application.main_agent_service import (
    NO_TOOL_INTENTS,
    RESUMABLE_TOOL_INTENTS,
    MainAgentDecision,
    _extract_account_adjust_pending_field_arguments,
    _extract_account_create_pending_field_arguments,
    _extract_account_update_pending_field_arguments,
    _extract_admin_user_create_pending_field_arguments,
    _extract_admin_user_password_reset_pending_field_arguments,
    _extract_admin_user_permission_update_pending_field_arguments,
    _extract_admin_user_update_pending_field_arguments,
    _extract_business_order_reference_pending_field_arguments,
    _extract_business_settings_update_pending_field_arguments,
    _extract_color_group_create_pending_field_arguments,
    _extract_color_group_delete_pending_field_arguments,
    _extract_color_group_update_pending_field_arguments,
    _extract_counterparty_create_pending_field_arguments,
    _extract_counterparty_delete_pending_field_arguments,
    _extract_counterparty_update_pending_field_arguments,
    _extract_financial_record_create_pending_field_arguments,
    _extract_financial_record_delete_pending_field_arguments,
    _extract_financial_record_pay_pending_field_arguments,
    _extract_financial_record_update_pending_field_arguments,
    _extract_inventory_stocktake_pending_field_arguments,
    _extract_inventory_unit_transfer_pending_field_arguments,
    _extract_knowledge_create_pending_field_arguments,
    _extract_knowledge_delete_pending_field_arguments,
    _extract_navigation_order_update_pending_field_arguments,
    _extract_platform_company_admin_password_reset_pending_field_arguments,
    _extract_platform_company_create_pending_field_arguments,
    _extract_platform_company_update_pending_field_arguments,
    _extract_product_create_pending_field_arguments,
    _extract_product_delete_pending_field_arguments,
    _extract_product_update_pending_field_arguments,
    _extract_profile_password_update_pending_field_arguments,
    _extract_profile_update_pending_field_arguments,
    _extract_purchase_exchange_draft_pending_field_arguments,
    _extract_purchase_exchange_draft_update_pending_field_arguments,
    _extract_purchase_order_draft_pending_field_arguments,
    _extract_purchase_order_draft_update_pending_field_arguments,
    _extract_purchase_return_draft_pending_field_arguments,
    _extract_purchase_return_draft_update_pending_field_arguments,
    _extract_sales_exchange_draft_pending_field_arguments,
    _extract_sales_exchange_draft_update_pending_field_arguments,
    _extract_sales_return_draft_pending_field_arguments,
    _extract_sales_return_draft_update_pending_field_arguments,
    _extract_stock_in_draft_pending_field_arguments,
    _extract_stock_in_draft_update_pending_field_arguments,
    _extract_stock_out_draft_update_pending_field_arguments,
    _extract_stock_out_pending_field_arguments,
    _extract_vehicle_inspection_cancel_pending_field_arguments,
    _extract_vehicle_inspection_result_revert_pending_field_arguments,
    _extract_vehicle_inspection_result_update_pending_field_arguments,
    _extract_vehicle_inspection_task_create_pending_field_arguments,
    _extract_vehicle_owner_bind_pending_field_arguments,
    _extract_vehicle_plate_revert_pending_field_arguments,
    _extract_vehicle_plate_schedule_update_pending_field_arguments,
    _extract_vehicle_plate_update_pending_field_arguments,
    _extract_vehicle_type_order_update_pending_field_arguments,
    _extract_warehouse_create_pending_field_arguments,
    _extract_warehouse_delete_pending_field_arguments,
    _extract_warehouse_update_pending_field_arguments,
    _format_forced_risk_boundary_reply,
    _format_forced_unsupported_boundary_reply,
    _merge_tool_arguments,
    _tool_name_for_intent,
)


PENDING_FIELD_EXTRACTORS: dict[str, tuple[str, Any]] = {
    "stock_out_draft": ("stock_out_draft_create", _extract_stock_out_pending_field_arguments),
    "stock_out_draft_update": ("stock_out_draft_update", _extract_stock_out_draft_update_pending_field_arguments),
    "purchase_order_draft": ("purchase_order_draft_create", _extract_purchase_order_draft_pending_field_arguments),
    "purchase_order_draft_update": (
        "purchase_order_draft_update",
        _extract_purchase_order_draft_update_pending_field_arguments,
    ),
    "stock_in_draft": ("stock_in_draft_create", _extract_stock_in_draft_pending_field_arguments),
    "stock_in_draft_update": ("stock_in_draft_update", _extract_stock_in_draft_update_pending_field_arguments),
    "purchase_return_draft": (
        "purchase_return_draft_create",
        _extract_purchase_return_draft_pending_field_arguments,
    ),
    "purchase_return_draft_update": (
        "purchase_return_draft_update",
        _extract_purchase_return_draft_update_pending_field_arguments,
    ),
    "purchase_exchange_draft": (
        "purchase_exchange_draft_create",
        _extract_purchase_exchange_draft_pending_field_arguments,
    ),
    "purchase_exchange_draft_update": (
        "purchase_exchange_draft_update",
        _extract_purchase_exchange_draft_update_pending_field_arguments,
    ),
    "sales_return_draft": ("sales_return_draft_create", _extract_sales_return_draft_pending_field_arguments),
    "sales_return_draft_update": (
        "sales_return_draft_update",
        _extract_sales_return_draft_update_pending_field_arguments,
    ),
    "sales_exchange_draft": (
        "sales_exchange_draft_create",
        _extract_sales_exchange_draft_pending_field_arguments,
    ),
    "sales_exchange_draft_update": (
        "sales_exchange_draft_update",
        _extract_sales_exchange_draft_update_pending_field_arguments,
    ),
    "vehicle_type_order_update": ("vehicle_type_order_update", _extract_vehicle_type_order_update_pending_field_arguments),
    "color_group_create": ("color_group_create", _extract_color_group_create_pending_field_arguments),
    "color_group_update": ("color_group_update", _extract_color_group_update_pending_field_arguments),
    "color_group_delete": ("color_group_delete", _extract_color_group_delete_pending_field_arguments),
    "knowledge_create": ("knowledge_article_create", _extract_knowledge_create_pending_field_arguments),
    "knowledge_delete": ("knowledge_article_delete", _extract_knowledge_delete_pending_field_arguments),
    "product_create": ("product_create", _extract_product_create_pending_field_arguments),
    "product_update": ("product_update", _extract_product_update_pending_field_arguments),
    "product_delete": ("product_delete", _extract_product_delete_pending_field_arguments),
    "counterparty_create": ("counterparty_create", _extract_counterparty_create_pending_field_arguments),
    "counterparty_update": ("counterparty_update", _extract_counterparty_update_pending_field_arguments),
    "counterparty_delete": ("counterparty_delete", _extract_counterparty_delete_pending_field_arguments),
    "financial_record_pay": ("financial_record_pay", _extract_financial_record_pay_pending_field_arguments),
    "financial_record_create": ("financial_record_create", _extract_financial_record_create_pending_field_arguments),
    "financial_record_update": ("financial_record_update", _extract_financial_record_update_pending_field_arguments),
    "financial_record_delete": ("financial_record_delete", _extract_financial_record_delete_pending_field_arguments),
    "warehouse_create": ("warehouse_create", _extract_warehouse_create_pending_field_arguments),
    "warehouse_update": ("warehouse_update", _extract_warehouse_update_pending_field_arguments),
    "warehouse_delete": ("warehouse_delete", _extract_warehouse_delete_pending_field_arguments),
    "account_create": ("account_create", _extract_account_create_pending_field_arguments),
    "account_update": ("account_update", _extract_account_update_pending_field_arguments),
    "account_adjust": ("account_adjust", _extract_account_adjust_pending_field_arguments),
    "inventory_unit_transfer": ("inventory_unit_transfer", _extract_inventory_unit_transfer_pending_field_arguments),
    "inventory_stocktake": ("inventory_stocktake", _extract_inventory_stocktake_pending_field_arguments),
    "vehicle_inspection_task_create": (
        "vehicle_inspection_task_create",
        _extract_vehicle_inspection_task_create_pending_field_arguments,
    ),
    "vehicle_inspection_cancel": (
        "vehicle_inspection_cancel",
        _extract_vehicle_inspection_cancel_pending_field_arguments,
    ),
    "vehicle_owner_bind": ("vehicle_owner_bind", _extract_vehicle_owner_bind_pending_field_arguments),
    "vehicle_plate_update": ("vehicle_plate_update", _extract_vehicle_plate_update_pending_field_arguments),
    "vehicle_plate_schedule_update": (
        "vehicle_plate_schedule_update",
        _extract_vehicle_plate_schedule_update_pending_field_arguments,
    ),
    "vehicle_plate_revert": ("vehicle_plate_revert", _extract_vehicle_plate_revert_pending_field_arguments),
    "vehicle_inspection_result_update": (
        "vehicle_inspection_result_update",
        _extract_vehicle_inspection_result_update_pending_field_arguments,
    ),
    "vehicle_inspection_result_revert": (
        "vehicle_inspection_result_revert",
        _extract_vehicle_inspection_result_revert_pending_field_arguments,
    ),
    "profile_update": ("profile_update", _extract_profile_update_pending_field_arguments),
    "profile_password_update": ("profile_password_update", _extract_profile_password_update_pending_field_arguments),
    "business_settings_update": ("business_settings_update", _extract_business_settings_update_pending_field_arguments),
    "navigation_order_update": ("navigation_order_update", _extract_navigation_order_update_pending_field_arguments),
    "admin_user_create": ("admin_user_create", _extract_admin_user_create_pending_field_arguments),
    "admin_user_update": ("admin_user_update", _extract_admin_user_update_pending_field_arguments),
    "admin_user_password_reset": (
        "admin_user_password_reset",
        _extract_admin_user_password_reset_pending_field_arguments,
    ),
    "admin_user_permission_update": (
        "admin_user_permission_update",
        _extract_admin_user_permission_update_pending_field_arguments,
    ),
    "platform_company_create": (
        "platform_company_create",
        _extract_platform_company_create_pending_field_arguments,
    ),
    "platform_company_update": (
        "platform_company_update",
        _extract_platform_company_update_pending_field_arguments,
    ),
    "platform_company_admin_password_reset": (
        "platform_company_admin_password_reset",
        _extract_platform_company_admin_password_reset_pending_field_arguments,
    ),
}

BUSINESS_ORDER_REFERENCE_TASK_TYPES = {
    "purchase_order_confirm",
    "stock_in_confirm",
    "purchase_order_mark_inbound",
    "purchase_return_confirm",
    "purchase_exchange_confirm",
    "stock_out_confirm",
    "sales_return_confirm",
    "sales_exchange_confirm",
    "document_draft_delete",
}


def resume_pending_tool_decision(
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
    previous_arguments = (
        payload.get("arguments") if isinstance(payload, dict) and isinstance(payload.get("arguments"), dict) else {}
    )
    merged_arguments = _merge_tool_arguments(previous_arguments, decision.arguments)
    intent = task_type
    return MainAgentDecision(
        intent=intent,
        summary="继续补全上一次未完成的任务。",
        model=decision.model,
        tool_name=_tool_name_for_intent(intent),
        arguments=merged_arguments,
    )


def repair_pending_field_decision(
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
    previous_arguments = (
        payload.get("arguments") if isinstance(payload, dict) and isinstance(payload.get("arguments"), dict) else {}
    )
    extractor_config = PENDING_FIELD_EXTRACTORS.get(task_type)
    if extractor_config is None and task_type in BUSINESS_ORDER_REFERENCE_TASK_TYPES:
        extractor_config = (task_type, _extract_business_order_reference_pending_field_arguments)
    if extractor_config is None:
        return decision

    tool_name, extractor = extractor_config
    field_arguments = extractor(message)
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
