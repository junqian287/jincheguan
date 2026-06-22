import uuid
import json
import re
from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.modules.admin.application.company_settings_service import ensure_company_settings
from app.modules.admin.domain.company_settings import CompanySettings
from app.modules.assistant.domain.memory import AssistantConversationMessage, AssistantMemory, AssistantTaskContext
from app.modules.assistant.application import main_agent_service, stock_in_agent_service
from app.modules.assistant.application.context_layer import build_runtime_context
from app.modules.assistant.application.editable_draft_service import AssistantEditableDraftService
from app.modules.assistant.application.memory_service import AssistantMemoryService
from app.modules.assistant.application.main_agent_service import DashScopeMainAgentClient, MainAgentDecision
from app.modules.assistant.application.tool_gateway import (
    AssistantToolExecutionRequest,
    AssistantToolGateway,
    AssistantToolResult,
)
from app.modules.assistant.contracts.main_agent import AssistantPageContext
from app.modules.assistant.contracts.draft import AssistantDraftUpdateIn, AssistantDraftVersionIn
from app.modules.assistant.contracts.stock_in_agent import AssistantAutoStockInOut, AssistantStockInPrepareOut
from app.modules.audit.domain.audit_log import AuditLog
from app.modules.catalog.domain.color_group import ColorGroup
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.finance.domain.account import Account
from app.modules.finance.domain.finance import FinancialRecord
from app.modules.inventory.domain.warehouse import Warehouse
from app.modules.procurement.domain.purchase_exchange import PurchaseExchangeOrder
from app.modules.procurement.domain.purchase_order import PurchaseOrder
from app.modules.procurement.domain.purchase_return import PurchaseReturnOrder
from app.modules.procurement.domain.stock_in import StockInOrder, VehicleUnit
from app.modules.procurement.contracts.stock_in import StockInOrderUpsert
from app.modules.sales.domain.sales_exchange import SalesExchangeOrder
from app.modules.sales.domain.sales_return import SalesReturnOrder
from app.modules.sales.domain.stock_out import StockOutMovement, StockOutOrder
from app.modules.assistant.application.stock_in_agent_service import (
    DashScopeVehicleLabelClient,
    UploadedAssistantImage,
    VehicleLabelExtraction,
    _build_label_extraction_from_ocr_data,
)
from app.modules.identity.domain.user import User
from app.modules.partners.domain.counterparty import Counterparty
from app.shared.security.secret_crypto import decrypt_secret_value, encrypt_secret_value
from app.shared.security.security import create_access_token, verify_password
from app.shared.web.exceptions import NotFoundError
from tests.helpers import with_color_group
from tests.modules.sales.test_stock_out import (
    confirm_stock_in,
    create_account,
    create_vehicle_with_sku,
    self_plate_inputs,
)


async def _create_vehicle(client: AsyncClient):
    payload = {
        "brand": "金彭",
        "model_name": "金戈150-409D5",
        "vehicle_category": "三轮车",
        "vehicle_type": "三开",
        "battery_spec": "60V20Ah",
        "cost_price": 2600,
        "sale_price": 3200,
        "status": "在售",
        "skus": [{"color": "银白"}],
    }
    res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert res.status_code == 201
    return res.json()


async def _create_second_vehicle(client: AsyncClient):
    payload = {
        "brand": "金彭",
        "model_name": "劲客100",
        "vehicle_category": "两轮车",
        "vehicle_type": None,
        "battery_spec": "60V20Ah",
        "cost_price": 1800,
        "sale_price": 2600,
        "status": "在售",
        "skus": [{"color": "红色"}],
    }
    res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert res.status_code == 201
    return res.json()


async def _create_staff_headers(
    client: AsyncClient,
    *,
    username: str,
    role: str,
    permissions: list[str] | None = None,
) -> dict[str, str]:
    payload = {
        "username": username,
        "password": "Staff-secure-2024",
        "real_name": f"{role}员工",
        "role": role,
        "status": "启用",
    }
    if permissions is not None:
        payload["permissions"] = permissions
    res = await client.post("/api/v1/users", json=payload)
    assert res.status_code == 201
    user = res.json()
    return {"Authorization": f"Bearer {create_access_token(user['id'])}"}


async def _confirm_assistant_action(client: AsyncClient, conversation_id: str | None, *, headers: dict | None = None):
    data = {"message": "确认"}
    if conversation_id:
        data["conversation_id"] = conversation_id
    return await client.post("/api/v1/assistant/messages", data=data, headers=headers)


def _test_main_agent_decision(*, message: str, has_images: bool) -> MainAgentDecision:
    message = message or ""

    def decision(intent, tool_name=None, arguments=None, summary="测试模型意图判断"):
        return MainAgentDecision(
            intent=intent,
            summary=summary,
            model="test-model",
            tool_name=tool_name,
            arguments=arguments or {},
        )

    def id_card_number() -> str | None:
        matched = re.search(r"\d{17}[\dXx]", message)
        return matched.group(0).upper() if matched else None

    def image_url() -> str | None:
        matched = re.search(r"https?://[^\s，,。]+", message)
        return matched.group(0) if matched else None

    if has_images:
        if "库存" in message and ("有没有" in message or "在不在" in message or "看" in message):
            return decision("inventory_query", "vehicle_inventory_lookup", {"query": message, "scope": "filtered"})
        return decision("stock_in", "stock_in_auto", {"mode": "auto_stock_in"})
    if "你能做什么" in message:
        return decision("capability_help")
    if message.strip() == "你好":
        return decision("general_chat")
    if "蛋炒饭" in message:
        return decision("unknown")
    if "审批付款" in message:
        return decision("risk_boundary", "risk_boundary_guard", {"action": message, "reason": "需要人工确认"})
    if "重置" in message and ("客户公司" in message or "门店公司" in message or "管理员密码" in message):
        query = "AI平台写入公司" if "AI平台写入公司" in message else None
        password = "Reset-platform-2026" if "Reset-platform-2026" in message else None
        return decision(
            "platform_company_admin_password_reset",
            "platform_company_admin_password_reset",
            {"query": query, "password": password},
        )
    if ("转正式" in message or "停用" in message or "试用截止" in message) and (
        "客户公司" in message
        or "门店公司" in message
        or "AI平台写入公司" in message
        or "这家公司" in message
        or "这个公司" in message
    ):
        query = "AI平台写入公司" if "AI平台写入公司" in message else None
        access_status = None
        if "转正式" in message or "正式" in message:
            access_status = "正式"
        elif "停用" in message:
            access_status = "停用"
        note = "已付款" if "已付款" in message else None
        return decision(
            "platform_company_update",
            "platform_company_update",
            {"query": query, "access_status": access_status, "note": note},
        )
    if "开通客户公司" in message or "创建门店公司" in message:
        return decision(
            "platform_company_create",
            "platform_company_create",
            {
                "company_name": "AI平台写入公司" if "AI平台写入公司" in message else None,
                "username": "ai-platform-write@example.com" if "ai-platform-write@example.com" in message else None,
                "phone": "13900009102" if "13900009102" in message else None,
                "password": "Platform-write-2026" if "Platform-write-2026" in message else None,
                "real_name": "写入管理员" if "写入管理员" in message else None,
                "access_status": "试用",
                "trial_days": 14 if "14" in message else 7,
            },
        )
    if "客户公司" in message or "门店公司" in message or "开通状态" in message:
        query = None
        if "AI平台测试公司" in message:
            query = "AI平台测试公司"
        if "AI平台写入公司" in message:
            query = "AI平台写入公司"
        access_status = "全部"
        if "试用" in message:
            access_status = "试用"
        elif "正式" in message:
            access_status = "正式"
        elif "停用" in message:
            access_status = "停用"
        return decision(
            "platform_company_query",
            "platform_company_lookup",
            {"query": query, "access_status": access_status},
        )
    if "尾款" in message and any(token in message for token in ("还差", "还剩", "剩多少", "差多少", "多少")):
        return decision(
            "receivable_payable_query",
            "receivable_payable_lookup",
            {"entry_type": "收入", "counterparty_name": "张三客户" if "张三" in message else None},
        )
    if (
        (
            "结清" in message
            or "收齐" in message
            or "还款" in message
            or "收款" in message
            or "付了" in message
            or "收了" in message
            or "结了" in message
            or "尾款" in message
        )
        and ("应收" in message or "收入" in message or "客户" in message or "张三" in message)
        and "记一笔" not in message
        and "登记一笔" not in message
    ):
        amount = None
        if "3200" in message:
            amount = 3200
        if "800" in message:
            amount = 800
        payment_method = None
        if "银行卡" in message:
            payment_method = "银行卡"
        elif "微信" in message:
            payment_method = "微信"
        elif "现金" in message:
            payment_method = "现金"
        return decision(
            "financial_record_pay",
            "financial_record_pay",
            {
                "entry_type": "收入",
                "query": "张三客户" if "张三" in message else None,
                "counterparty_name": "张三客户" if "张三" in message else None,
                "amount": amount,
                "payment_method": payment_method,
                "pay_full": "结清" in message or "收齐" in message or "收了" in message or "结了" in message or amount is None,
            },
        )
    if (
        ("结清" in message or "付清" in message or "付款" in message)
        and ("应付" in message or "支出" in message or "供应商" in message or "广告供应商" in message or "那笔" in message)
        and "记一笔" not in message
        and "登记一笔" not in message
    ):
        amount = None
        if "2000" in message:
            amount = 2000
        if "600" in message:
            amount = 600
        payment_method = None
        if "银行卡" in message:
            payment_method = "银行卡"
        elif "微信" in message:
            payment_method = "微信"
        elif "现金" in message:
            payment_method = "现金"
        return decision(
            "financial_record_pay",
            "financial_record_pay",
            {
                "entry_type": "支出",
                "query": "广告供应商" if "广告供应商" in message else ("供应商甲" if "供应商甲" in message else None),
                "counterparty_name": "广告供应商" if "广告供应商" in message else ("供应商甲" if "供应商甲" in message else None),
                "amount": amount,
                "payment_method": payment_method,
                "pay_full": "结清" in message or "付清" in message or amount is None,
            },
        )
    if (
        any(token in message for token in ("改成", "改一下", "修改", "更新"))
        and (
            "收支" in message
            or "财务记录" in message
            or "财务流水" in message
            or "那笔" in message
            or "这笔" in message
            or "JY" in message
            or ("财务" in message and any(token in message for token in ("金额", "分类", "状态", "备注", "支付方式")))
        )
        and "付款" not in message
    ):
        record_match = re.search(r"(JY[0-9A-Za-z]+)", message)
        return decision(
            "financial_record_update",
            "financial_record_update",
            {
                "query": (
                    None
                    if record_match
                    else ("张三客户" if "张三" in message else ("广告供应商" if "广告供应商" in message else None))
                ),
                "record_no": record_match.group(1) if record_match else None,
                "related_order_no": None,
                "amount": 2800 if "2800" in message else None,
                "remark": "运费已核对" if "运费已核对" in message else None,
                "status": "未结清" if "未结清" in message else ("已结清" if "已结清" in message else None),
            },
        )
    if (
        any(token in message for token in ("删掉", "删除", "删了"))
        and any(token in message for token in ("财务", "收支", "流水", "那笔", "这笔", "JY"))
    ):
        record_match = re.search(r"(JY[0-9A-Za-z]+)", message)
        return decision(
            "financial_record_delete",
            "financial_record_delete",
            {
                "query": None if record_match else ("张三客户" if "张三" in message else None),
                "record_no": record_match.group(1) if record_match else None,
                "related_order_no": None,
            },
        )
    if (
        any(token in message for token in ("删除", "删掉", "删了", "取消", "撤销"))
        and "草稿" in message
        and not any(token in message for token in ("验车", "选号", "上牌"))
    ):
        order_no_match = re.search(r"(RK|CGXD|CGTH|CGHH|CK|XSTH|XSHH)\d+", message)
        order_no = order_no_match.group(0) if order_no_match else None
        document_type = "全部"
        if order_no:
            if order_no.startswith("RK"):
                document_type = "入库"
            elif order_no.startswith("CGXD"):
                document_type = "采购下单"
            elif order_no.startswith("CGTH"):
                document_type = "采购退货"
            elif order_no.startswith("CGHH"):
                document_type = "采购换货"
            elif order_no.startswith("CK"):
                document_type = "销售出库"
            elif order_no.startswith("XSTH"):
                document_type = "销售退货"
            elif order_no.startswith("XSHH"):
                document_type = "销售换货"
        elif "入库" in message:
            document_type = "入库"
        elif "采购退货" in message:
            document_type = "采购退货"
        elif "采购换货" in message:
            document_type = "采购换货"
        elif "采购" in message:
            document_type = "采购下单"
        elif "销售退货" in message or "客户退货" in message:
            document_type = "销售退货"
        elif "销售换货" in message or "客户换货" in message:
            document_type = "销售换货"
        elif "出库" in message:
            document_type = "销售出库"

        query = None
        if not order_no:
            if "张三" in message:
                query = "张三"
            elif "测试供应商" in message:
                query = "测试供应商"
            elif "退货供应商" in message:
                query = "退货供应商"
            elif "换货供应商" in message:
                query = "换货供应商"
            elif "金戈" in message:
                query = "金戈150-409D5"
        return decision(
            "document_draft_delete",
            "document_draft_delete",
            {
                "document_type": document_type,
                "order_no": order_no,
                "query": query,
            },
        )
    if any(token in message for token in ("记一条知识", "保存一条知识", "保存门店规则", "记住门店规则")):
        return decision(
            "knowledge_create",
            "knowledge_article_create",
            {
                "key": "交车SOP" if "交车" in message else None,
                "title": "交车 SOP" if "交车" in message else "门店规则",
                "content": "交车前必须核对电池编号。" if "电池编号" in message else None,
                "tags": ["SOP", "交车"] if "交车" in message else ["规则"],
            },
        )
    if any(token in message for token in ("删除这个知识", "删掉这个知识", "删除这条规则", "删掉这条规则", "不要再按这个规则")):
        return decision(
            "knowledge_delete",
            "knowledge_article_delete",
            {
                "key": None,
                "query": None,
            },
        )
    if any(token in message for token in ("删除知识", "删掉知识", "移除知识", "删除SOP", "删掉SOP")):
        return decision(
            "knowledge_delete",
            "knowledge_article_delete",
            {
                "key": "交车SOP" if "交车" in message else None,
                "query": "交车SOP" if "交车" in message else None,
            },
        )
    if any(token in message for token in ("这个知识是什么", "这条规则是什么", "这个SOP怎么写")):
        return decision("knowledge_query", "knowledge_base_lookup", {"query": None})
    if "SOP" in message or "流程怎么用" in message:
        return decision("knowledge_query", "knowledge_base_lookup", {"query": message})
    if any(token in message for token in ("知识库里有哪些", "记住了哪些知识", "自定义知识有哪些", "有哪些规则")):
        return decision(
            "knowledge_query",
            "knowledge_base_lookup",
            {
                "query": message,
                "mode": "list",
                "source": "自定义" if "自定义" in message else "全部",
            },
        )
    if (
        "文件" in message
        or "附件" in message
        or "上传" in message
        or "能传" in message
        or "传什么" in message
        or ("格式" in message and "传" in message)
    ):
        purpose = "全部"
        if "财务" in message:
            purpose = "财务附件"
        elif "客户" in message or "往来" in message:
            purpose = "往来对象附件"
        elif "头像" in message:
            purpose = "头像"
        elif "车辆图片" in message or "图片" in message:
            purpose = "车辆图片"
        return decision(
            "file_upload_policy_query",
            "file_upload_policy_lookup",
            {"purpose": purpose, "include_permission": True},
        )
    if any(token in message for token in ("最近有哪些单", "有哪些单据", "业务单据", "销售单据", "采购单据")):
        scope = "全部"
        if "采购" in message:
            scope = "采购"
        elif "销售" in message:
            scope = "销售"
        period = "today" if "今天" in message else "this_month"
        query = "张三客户" if "张三" in message else None
        return decision(
            "document_list_query",
            "document_list_lookup",
            {"scope": scope, "period": period, "status": None, "query": query, "business_type": "全部"},
        )
    if (
        ("入库单" in message and "状态" in message)
        or "查个单" in message
        or "这张单" in message
    ):
        return decision("document_status_query", "document_status_lookup", {"query": message})
    is_summary_question = any(token in message for token in ("多少", "统计", "合计", "金额", "数量", "销售额", "订了"))
    is_detail_question = is_summary_question or any(token in message for token in ("有哪些", "明细", "记录", "列一下"))
    is_draft_update_message = "草稿" in message and any(token in message for token in ("改", "修改", "更新", "补", "添加"))
    if ("采购退货" in message or "供应商退货" in message) and is_detail_question and not is_draft_update_message:
        return decision(
            "purchase_detail_query",
            "purchase_detail_lookup",
            {"period": "this_month", "document_type": "采购退货", "mode": "summary" if is_summary_question else "detail", "query": None},
        )
    if ("采购换货" in message or "供应商换货" in message) and is_detail_question and not is_draft_update_message:
        return decision(
            "purchase_detail_query",
            "purchase_detail_lookup",
            {"period": "this_month", "document_type": "采购换货", "mode": "summary" if is_summary_question else "detail", "query": None},
        )
    if ("销售退货" in message or "客户退货" in message) and is_detail_question and not is_draft_update_message:
        return decision(
            "sales_detail_query",
            "sales_detail_lookup",
            {"period": "this_month", "document_type": "销售退货", "mode": "summary" if is_summary_question else "detail", "query": None},
        )
    if ("销售换货" in message or "客户换货" in message) and is_detail_question and not is_draft_update_message:
        return decision(
            "sales_detail_query",
            "sales_detail_lookup",
            {"period": "this_month", "document_type": "销售换货", "mode": "summary" if is_summary_question else "detail", "query": None},
        )
    if "入库明细" in message:
        return decision("purchase_detail_query", "purchase_detail_lookup", {"period": "this_month", "mode": "detail", "query": None})
    if any(token in message for token in ("采购下单", "订了多少", "采购金额")) and is_summary_question:
        return decision(
            "purchase_detail_query",
            "purchase_detail_lookup",
            {"period": "this_month", "document_type": "采购下单", "mode": "summary", "query": None},
        )
    if "销售明细" in message:
        return decision("sales_detail_query", "sales_detail_lookup", {"period": "this_month", "mode": "detail", "query": None})
    if any(token in message for token in ("买过", "卖过", "卖给他", "卖给她", "给他卖", "给她卖", "给张三卖")):
        return decision(
            "sales_detail_query",
            "sales_detail_lookup",
            {
                "period": "this_month",
                "document_type": "销售出库",
                "mode": "detail",
                "outbound_type": "全部",
                "query": "张三客户" if "张三" in message else None,
            },
        )
    if any(token in message for token in ("哪些车能退", "哪些单能退", "可退货")):
        return decision(
            "sales_detail_query",
            "sales_detail_lookup",
            {
                "period": "this_month",
                "document_type": "销售退货",
                "mode": "returnable",
                "outbound_type": "批发" if "批发" in message else "全部",
                "query": "张三客户" if "张三" in message else None,
            },
        )
    if any(token in message for token in ("卖了多少", "销售额", "批发出库多少")) and is_summary_question:
        return decision(
            "sales_detail_query",
            "sales_detail_lookup",
            {
                "period": "this_month",
                "document_type": "销售出库",
                "mode": "summary",
                "outbound_type": "批发" if "批发" in message else "全部",
                "query": None,
            },
        )
    if "库存风险" in message or "库存有哪些问题" in message:
        return decision("inventory_risk_query", "inventory_risk_lookup", {"scope": "all", "query": None})
    settings_action = any(
        token in message
        for token in ("改成", "修改", "设置", "新增", "增加", "添加", "加一个", "加个", "加上", "加", "删除", "移除", "去掉", "改一下")
    )
    settings_subject = any(token in message for token in ("经营参数", "库存预警值", "收入分类", "支出分类", "支付方式"))
    if settings_action and settings_subject:
        removes_expense_category = "支出分类" in message and "人工" in message and any(
            token in message for token in ("删除", "移除", "去掉")
        )
        return decision(
            "business_settings_update",
            "business_settings_update",
            {
                "default_stock_warning": 3 if "库存预警值" in message and "3" in message else None,
                "add_payment_methods": ["对公转账"]
                if "对公转账" in message and ("新增" in message or "增加" in message)
                else [],
                "remove_expense_categories": ["人工"] if removes_expense_category else [],
            },
        )
    if (
        settings_action
        and "账户" not in message
        and any(token in message for token in ("对公转账", "现金", "银行卡", "微信", "支付宝"))
    ):
        return decision("business_settings_update", "business_settings_update", {})
    if "库存预警值" in message or "收入分类" in message or "支出分类" in message or "支付方式" in message:
        scope = "stock_warning"
        if "收入分类" in message or "支出分类" in message:
            scope = "finance_categories"
        if "支付方式" in message:
            scope = "payment_methods"
        return decision("business_settings_query", "business_settings_lookup", {"scope": scope})
    if "资料不全" in message or "资料缺失" in message or "缺图片" in message or "缺价格" in message:
        return decision("inventory_risk_query", "inventory_risk_lookup", {"scope": "missing_profile", "query": None})
    if "快没了" in message or "低库存" in message or "库存预警" in message or "快断货" in message:
        return decision("inventory_risk_query", "inventory_risk_lookup", {"scope": "low_stock", "query": None})
    if "缺货" in message or "断货" in message or "没货" in message:
        return decision("inventory_risk_query", "inventory_risk_lookup", {"scope": "out_of_stock", "query": None})
    if (
        "仓库" not in message
        and any(token in message for token in ("删除", "删掉", "移除"))
        and any(token in message for token in ("客户", "供应商", "往来对象", "经销商", "检测人", "检测场"))
    ):
        return decision(
            "counterparty_delete",
            "counterparty_delete",
            {
                "query": "张三客户" if "张三客户" in message else ("供应商甲" if "供应商甲" in message else None),
                "lookup_role": "客户" if "客户" in message else ("供应商" if "供应商" in message else "全部"),
            },
        )
    if (
        "仓库" not in message
        and any(token in message for token in ("改成", "补成", "补上", "改一下", "修改", "更新", "停用", "启用"))
        and any(token in message for token in ("客户", "供应商", "往来对象", "联系人", "电话", "地址", "身份证", "证件", "身份资料"))
    ):
        return decision(
            "counterparty_update",
            "counterparty_update",
            {
                "query": "张三客户" if "张三客户" in message else ("供应商甲" if "供应商甲" in message else None),
                "lookup_role": "客户" if "客户" in message else ("供应商" if "供应商" in message else "全部"),
                "phone": "13900002222" if "13900002222" in message else None,
                "address": "城南路8号" if "城南路8号" in message else None,
                "contact_name": "李四" if "李四" in message else None,
                "id_card_number": id_card_number(),
                "status": "停用" if "停用" in message else ("启用" if "启用" in message else None),
            },
        )
    if (
        "张三是谁" in message
        or message.strip() == "帮我查一下张三"
        or "联系方式" in message
        or (
            "地址" in message
            and "张三" in message
            and not any(token in message for token in ("新增", "创建", "加个", "记一下", "存个", "录入"))
        )
        or "身份证资料" in message
        or (
            any(token in message for token in ("他", "她", "这个客户", "这位客户", "对方"))
            and any(token in message for token in ("电话", "联系方式", "地址", "联系人", "身份证", "证件", "身份资料"))
        )
    ):
        return decision(
            "counterparty_query",
            "counterparty_lookup",
            {
                "query": "张三" if "张三" in message else None,
                "role": "客户" if "客户" in message else "全部",
                "include_identity": "身份证" in message or "证件" in message,
            },
        )
    if "新增客户" in message or message.startswith("新增客户") or "加个客户" in message or "记一下" in message:
        return decision(
            "counterparty_create",
            "counterparty_create",
            {
                "name": "张三" if "张三" in message else None,
                "role": "客户",
                "phone": "13900001111" if "13900001111" in message else None,
                "address": "人民路1号" if "人民路1号" in message else None,
                "id_card_number": id_card_number(),
            },
        )
    if (
        any(token in message for token in ("修改", "更新", "改", "添加", "新增", "加"))
        and any(token in message for token in ("采购草稿", "采购单", "采购下单"))
        and not any(token in message for token in ("确认采购", "提交采购", "正式下单", "到货", "已入库", "标记"))
    ):
        order_no_match = re.search(r"CGXD\d+", message)
        quantity = 3 if re.search(r"(?:3|三)\s*辆", message) else None
        items = []
        if "金戈" in message or quantity is not None:
            items.append(
                {
                    "product_query": "金戈150-409D5" if "金戈" in message else None,
                    "color": "银白" if "银白" in message else None,
                    "quantity": quantity,
                    "unit_cost": 2800
                    if re.search(r"(?:进价|单价|成本)\s*2800|2800\s*元", message)
                    else None,
                }
            )
        return decision(
            "purchase_order_draft_update",
            "purchase_order_draft_update",
            {
                "order_no": order_no_match.group(0) if order_no_match else None,
                "query": "测试供应商" if "测试供应商" in message else None,
                "supplier_name": "新供应商" if "新供应商" in message else None,
                "items": items,
            },
        )
    if (
        any(token in message for token in ("修改", "更新", "改", "添加", "新增", "加", "补"))
        and any(token in message for token in ("销售出库草稿", "销售草稿", "出库草稿", "销售单", "出库单"))
        and not any(token in message for token in ("确认出库", "确认销售出库", "提交出库", "正式出库", "删除"))
    ):
        order_no_match = re.search(r"CK\d+", message)
        quantity = 2 if re.search(r"(?:2|二|两)\s*辆", message) else None
        unit_price = 3300 if re.search(r"(?:售价|价格|单价)\D{0,6}3300|3300\s*元", message) else None
        frame_numbers = ["LBUDWDTE2T1778491"] if "LBUDWDTE2T1778491" in message else []
        items = []
        if "金戈" in message or quantity is not None or unit_price is not None or frame_numbers:
            items.append(
                {
                    "product_query": "金戈150-409D5" if "金戈" in message else None,
                    "color": "银白" if "银白" in message else None,
                    "quantity": quantity,
                    "unit_price": unit_price,
                    "frame_numbers": frame_numbers,
                }
            )
        return decision(
            "stock_out_draft_update",
            "stock_out_draft_update",
            {
                "order_no": order_no_match.group(0) if order_no_match else None,
                "query": "张三" if "张三" in message else None,
                "outbound_type": "零售" if "零售" in message else None,
                "customer_name": "李四" if "李四" in message else None,
                "items": items,
            },
        )
    if (
        any(token in message for token in ("修改", "更新", "改", "添加", "新增", "加", "补"))
        and any(token in message for token in ("采购退货草稿", "采购退货单", "采购退货", "退货草稿"))
        and not any(token in message for token in ("确认采购退货", "提交采购退货", "正式退货", "删除"))
        and not any(token in message for token in ("销售退货", "客户退货", "退车"))
    ):
        order_no_match = re.search(r"CGTH\d+", message)
        quantity = 2 if re.search(r"(?:2|二|两)\s*辆", message) else None
        unit_cost = 2700 if re.search(r"(?:进价|成本|单价)\D{0,6}2700|2700\s*元", message) else None
        frame_numbers = ["LBUDWDTE2T1778491"] if "LBUDWDTE2T1778491" in message else []
        items = []
        if "金戈" in message or quantity is not None or unit_cost is not None or frame_numbers:
            items.append(
                {
                    "product_query": "金戈150-409D5" if "金戈" in message else None,
                    "color": "银白" if "银白" in message else None,
                    "quantity": quantity,
                    "unit_cost": unit_cost,
                    "frame_numbers": frame_numbers,
                }
            )
        return decision(
            "purchase_return_draft_update",
            "purchase_return_draft_update",
            {
                "order_no": order_no_match.group(0) if order_no_match else None,
                "query": "退货供应商" if "退货供应商" in message else None,
                "supplier_name": "新供应商" if "新供应商" in message else None,
                "warehouse_name": "主仓库" if "主仓库" in message else None,
                "items": items,
            },
        )
    if (
        any(token in message for token in ("修改", "更新", "改", "添加", "新增", "加", "补"))
        and any(token in message for token in ("采购换货草稿", "采购换货单", "采购换货", "换货草稿"))
        and not any(token in message for token in ("确认采购换货", "提交采购换货", "正式换货", "删除"))
        and not any(token in message for token in ("销售换货", "客户换货", "换车"))
    ):
        order_no_match = re.search(r"CGHH\d+", message)
        quantity = 2 if re.search(r"(?:2|二|两)\s*辆", message) else None
        difference_amount = 300 if re.search(r"(?:差额|补差|补差额)\D{0,6}300|300\s*元", message) else None
        items = []
        if "金戈" in message or "劲客" in message or quantity is not None or difference_amount is not None:
            items.append(
                {
                    "from_product_query": "金戈150-409D5" if "金戈" in message else None,
                    "from_color": "银白" if "银白" in message else None,
                    "to_product_query": "劲客100" if "劲客" in message else None,
                    "to_color": "红色" if "红色" in message else None,
                    "quantity": quantity,
                    "difference_amount": difference_amount,
                }
            )
        return decision(
            "purchase_exchange_draft_update",
            "purchase_exchange_draft_update",
            {
                "order_no": order_no_match.group(0) if order_no_match else None,
                "query": "换货供应商" if "换货供应商" in message else None,
                "supplier_name": "新供应商" if "新供应商" in message else None,
                "warehouse_name": "主仓库" if "主仓库" in message else None,
                "items": items,
            },
        )
    if (
        any(token in message for token in ("修改", "更新", "改", "添加", "新增", "加", "补"))
        and any(token in message for token in ("销售退货草稿", "销售退货单", "销售退货", "退车草稿"))
        and not any(token in message for token in ("确认销售退货", "提交销售退货", "正式退货", "删除"))
    ):
        order_no_match = re.search(r"XSTH\d+", message)
        quantity = 2 if re.search(r"(?:2|二|两)\s*辆", message) else None
        unit_price = 3300 if re.search(r"(?:售价|价格|单价)\D{0,6}3300|3300\s*元", message) else None
        frame_numbers = ["LBUDWDTE2T1778491"] if "LBUDWDTE2T1778491" in message else []
        items = []
        if "金戈" in message or quantity is not None or unit_price is not None or frame_numbers:
            items.append(
                {
                    "product_query": "金戈150-409D5" if "金戈" in message else None,
                    "color": "银白" if "银白" in message else None,
                    "quantity": quantity,
                    "unit_price": unit_price,
                    "frame_numbers": frame_numbers,
                }
            )
        return decision(
            "sales_return_draft_update",
            "sales_return_draft_update",
            {
                "order_no": order_no_match.group(0) if order_no_match else None,
                "query": "张三" if "张三" in message else None,
                "business_type": "批发" if "批发" in message else ("零售" if "零售" in message else None),
                "customer_name": "李四" if "李四" in message else None,
                "warehouse_name": "主仓库" if "主仓库" in message else None,
                "items": items,
            },
        )
    if (
        (
            any(token in message for token in ("修改", "更新", "改", "添加", "新增", "加"))
            or ("补" in message and any(token in message for token in ("车架号", "序列号")))
        )
        and any(token in message for token in ("销售换货草稿", "销售换货单", "销售换货", "客户换货草稿"))
        and not any(token in message for token in ("确认销售换货", "提交销售换货", "正式换货", "删除"))
    ):
        order_no_match = re.search(r"XSHH\d+", message)
        quantity = 2 if re.search(r"(?:2|二|两)\s*辆", message) else None
        difference_amount = 300 if re.search(r"(?:差额|补差|补差额)\D{0,6}300|300\s*元", message) else None
        frame_numbers = ["LBUDWDTE2T1778491"] if "LBUDWDTE2T1778491" in message else []
        to_frame_numbers = ["LBUDWDTE2T1778492"] if "LBUDWDTE2T1778492" in message else []
        items = []
        if (
            "金戈" in message
            or "劲客" in message
            or quantity is not None
            or difference_amount is not None
            or frame_numbers
            or to_frame_numbers
        ):
            items.append(
                {
                    "from_product_query": "金戈150-409D5" if "金戈" in message else None,
                    "from_color": "银白" if "银白" in message else None,
                    "to_product_query": "劲客100" if "劲客" in message else None,
                    "to_color": "红色" if "红色" in message else None,
                    "quantity": quantity,
                    "difference_amount": difference_amount,
                    "frame_numbers": frame_numbers,
                    "to_frame_numbers": to_frame_numbers,
                }
            )
        return decision(
            "sales_exchange_draft_update",
            "sales_exchange_draft_update",
            {
                "order_no": order_no_match.group(0) if order_no_match else None,
                "query": "张三" if "张三" in message else None,
                "business_type": "批发" if "批发" in message else ("零售" if "零售" in message else None),
                "customer_name": "李四" if "李四" in message else None,
                "warehouse_name": "主仓库" if "主仓库" in message else None,
                "items": items,
            },
        )
    if (
        any(token in message for token in ("车型分类顺序", "三轮车分类", "分类怎么排"))
        and any(token in message for token in ("当前", "现在", "是什么", "怎么排", "谁排第一", "看一下", "查一下"))
    ):
        return decision("vehicle_type_order_query", "vehicle_type_order_lookup", {})
    if "车型分类顺序" in message or (
        any(vehicle_type in message for vehicle_type in ("三开", "休闲", "半棚", "全棚"))
        and any(token in message for token in ("排第一", "排到第一", "排第1", "排第二", "排到第二", "排第2"))
    ):
        vehicle_types = ["三开", "休闲", "半棚", "全棚"]
        ordered_types = []
        if all(vehicle_type in message for vehicle_type in vehicle_types) and any(
            token in message for token in ("顺序", "改成")
        ):
            ordered_types = sorted(vehicle_types, key=message.index)
        move_key = next((vehicle_type for vehicle_type in vehicle_types if vehicle_type in message), None)
        position = None
        if any(token in message for token in ("第一", "第1")):
            position = 1
        elif any(token in message for token in ("第二", "第2")):
            position = 2
        return decision(
            "vehicle_type_order_update",
            "vehicle_type_order_update",
            {
                "ordered_types": ordered_types,
                "move_key": None if ordered_types else move_key,
                "position": None if ordered_types else position,
            },
        )
    if (
        any(token in message for token in ("改成", "改一下", "修改", "更新", "停售", "在售"))
        and any(
            token in message
            for token in (
                "商品",
                "车型",
                "金戈",
                "售价",
                "批发价",
                "预警值",
                "主图",
                "图片",
                "这款车",
                "这辆车",
                "这台车",
                "这车",
            )
        )
        and "经营参数" not in message
        and "库存预警值" not in message
    ):
        return decision(
            "product_update",
            "product_update",
            {
                "query": "金戈150-409D5" if "金戈" in message else None,
                "product_type": "整车",
                "sale_price": 3500 if "3500" in message else None,
                "image_url": image_url(),
                "status": "停售" if "停售" in message else ("在售" if "在售" in message else None),
            },
        )
    if (
        any(token in message for token in ("删除", "删掉", "移除"))
        and any(token in message for token in ("商品", "车型", "配件", "金戈", "T1-", "这款车", "这辆车", "这台车", "这车"))
        and not any(token in message for token in ("仓库", "客户", "供应商", "财务", "账户", "后台"))
    ):
        model_match = re.search(r"T1-[0-9a-f]+|金戈150-409D5", message)
        return decision(
            "product_delete",
            "product_delete",
            {
                "query": model_match.group(0) if model_match else None,
                "product_type": "整车" if "配件" not in message else "配件",
            },
        )
    if "颜色组" in message and any(token in message for token in ("新增", "创建", "建个", "加个")):
        colors = [color for color in ("白色", "冰川蓝", "星空灰", "红色", "灰色") if color in message]
        return decision(
            "color_group_create",
            "color_group_create",
            {
                "brand": "金彭" if "金彭" in message else ("宗申" if "宗申" in message else None),
                "name": "三开颜色组" if "三开" in message else ("常用色" if "常用色" in message else None),
                "colors": colors,
            },
        )
    if "颜色组" in message and any(token in message for token in ("修改", "更新", "改成", "改名", "加", "新增", "添加", "移除", "去掉")):
        colors = [color for color in ("白色", "冰川蓝", "星空灰", "红色", "灰色") if color in message]
        add_colors = colors if any(token in message for token in ("加", "新增", "添加")) else []
        remove_colors = colors if any(token in message for token in ("移除", "去掉")) else []
        replacement_colors = colors if "改成" in message and "颜色" in message else []
        return decision(
            "color_group_update",
            "color_group_update",
            {
                "query": "三开颜色组" if "三开" in message else ("常用色" if "常用色" in message else None),
                "lookup_brand": "金彭" if "金彭" in message else ("宗申" if "宗申" in message else None),
                "brand": None,
                "name": "常用色" if "改名" in message and "常用色" in message else None,
                "colors": replacement_colors,
                "add_colors": add_colors,
                "remove_colors": remove_colors,
            },
        )
    if "颜色组" in message and any(token in message for token in ("删除", "删掉", "移除")):
        return decision(
            "color_group_delete",
            "color_group_delete",
            {
                "query": "三开颜色组" if "三开" in message else ("常用色" if "常用色" in message else None),
                "lookup_brand": "金彭" if "金彭" in message else ("宗申" if "宗申" in message else None),
            },
        )
    if "颜色组" in message:
        return decision(
            "color_group_query",
            "color_group_lookup",
            {
                "query": "三开颜色组" if "三开颜色组" in message else None,
                "brand": "金彭" if "金彭" in message else ("宗申" if "宗申" in message else None),
            },
        )
    if (
        "品牌金彭" in message
        and ("三轮" in message or "颜色" in message)
        and "新增车型" not in message
        and "供应商" not in message
        and "进价" not in message
    ):
        return decision(
            "product_create",
            "product_create",
            {
                "product_type": "整车",
                "brand": "金彭",
                "vehicle_category": "三轮车" if "三轮" in message else None,
                "vehicle_type": "三开" if "三开" in message else None,
                "colors": ["银白"] if "银白" in message else [],
                "image_url": image_url(),
            },
        )
    if (
        "新增车型" in message
        or "帮我新增车型" in message
        or "新车型" in message
        or "车型档案" in message
        or "录辆新车" in message
    ):
        return decision(
            "product_create",
            "product_create",
            {
                "product_type": "整车",
                "brand": "金彭" if "金彭" in message else None,
                "model_name": "幂等测试150" if "幂等测试150" in message else "金戈150-409D5",
                "vehicle_category": "三轮车" if "三轮" in message else None,
                "vehicle_type": "三开" if "三开" in message else None,
                "colors": ["银白"] if "银白" in message else [],
                "cost_price": 2600 if "2600" in message else None,
                "sale_price": 3200 if "3200" in message else None,
                "image_url": image_url(),
            },
        )
    if any(token in message for token in ("确认入库", "提交入库", "正式入库")) or (
        any(token in message for token in ("确认", "提交")) and "入库草稿" in message
    ):
        order_no_match = re.search(r"RK\d+", message)
        return decision(
            "stock_in_confirm",
            "stock_in_confirm",
            {
                "order_no": order_no_match.group(0) if order_no_match else None,
                "query": "测试供应商" if "测试供应商" in message else None,
            },
        )
    purchase_order_arrival_subject = any(
        token in message
        for token in (
            "采购单",
            "采购下单",
            "采购草稿",
            "订的车",
            "订货",
            "厂家",
            "这批货",
        )
    )
    if (
        purchase_order_arrival_subject
        and any(token in message for token in ("到货", "到了", "已入库", "标记", "设为", "送来了", "收到了"))
        and "入库单" not in message
    ):
        order_no_match = re.search(r"CGXD\d+", message)
        return decision(
            "purchase_order_mark_inbound",
            "purchase_order_mark_inbound",
            {
                "order_no": order_no_match.group(0) if order_no_match else None,
                "query": "测试供应商" if "测试供应商" in message else ("供应商甲" if "供应商甲" in message else None),
            },
        )
    if (
        any(token in message for token in ("修改", "更新", "改", "补", "补充", "添加"))
        and any(token in message for token in ("入库草稿", "入库单"))
        and not any(token in message for token in ("确认入库", "提交入库", "正式入库", "状态", "查询"))
    ):
        order_no_match = re.search(r"RK\d+", message)
        frame_numbers = ["LBUDWDTE2T1778492"] if "LBUDWDTE2T1778492" in message else []
        items = [{"frame_numbers": frame_numbers}] if frame_numbers else []
        return decision(
            "stock_in_draft_update",
            "stock_in_draft_update",
            {
                "order_no": order_no_match.group(0) if order_no_match else None,
                "query": "测试供应商" if "测试供应商" in message else None,
                "supplier_name": "新供应商" if "新供应商" in message else None,
                "warehouse_name": "主仓库" if "主仓库" in message else None,
                "items": items,
            },
        )
    if (
        (
            "入库草稿" in message
            or "入库单" in message
            or (
                "入库" in message
                and any(token in message for token in ("做一张", "生成", "创建", "起草", "录入", "先录", "保存", "存草稿"))
            )
        )
        and not any(token in message for token in ("确认入库", "提交入库", "正式入库", "状态", "查询"))
    ):
        frame_numbers = ["LBUDWDTE2T1778491"] if "LBUDWDTE2T1778491" in message else []
        quantity = 2 if re.search(r"(?:2|两)\s*辆", message) else 1
        item = {
            "product_query": "金戈150-409D5",
            "color": "银白" if "银白" in message else None,
            "quantity": quantity,
            "unit_cost": 2600 if "2600" in message else None,
            "frame_numbers": frame_numbers,
        }
        return decision(
            "stock_in_draft",
            "stock_in_draft_create",
            {
                "supplier_name": "测试供应商" if "测试供应商" in message else ("金彭厂家" if "金彭厂家" in message else None),
                "warehouse_name": "主仓库" if "主仓库" in message else None,
                "items": [item] if "金戈" in message else [],
            },
        )
    if any(token in message for token in ("确认采购退货", "提交采购退货", "采购退货单")) or (
        any(token in message for token in ("确认", "提交")) and "采购退货草稿" in message
    ):
        order_no_match = re.search(r"CGTH\d+", message)
        return decision(
            "purchase_return_confirm",
            "purchase_return_confirm",
            {
                "order_no": order_no_match.group(0) if order_no_match else None,
                "query": "退货供应商" if "退货供应商" in message else None,
            },
        )
    if any(token in message for token in ("确认采购换货", "提交采购换货", "正式换货")) or (
        any(token in message for token in ("确认", "提交")) and "采购换货草稿" in message
    ):
        order_no_match = re.search(r"CGHH\d+", message)
        return decision(
            "purchase_exchange_confirm",
            "purchase_exchange_confirm",
            {
                "order_no": order_no_match.group(0) if order_no_match else None,
                "query": "换货供应商" if "换货供应商" in message else None,
            },
        )
    if any(token in message for token in ("确认采购", "提交采购", "正式下单", "确认下单")) or (
        any(token in message for token in ("确认", "提交")) and "采购草稿" in message
    ):
        order_no_match = re.search(r"CGXD\d+", message)
        return decision(
            "purchase_order_confirm",
            "purchase_order_confirm",
            {
                "order_no": order_no_match.group(0) if order_no_match else None,
                "query": "测试供应商" if "测试供应商" in message else None,
            },
        )
    if (
        "采购草稿" in message
        or "采购单" in message
        or "采购下单" in message
        or "订货" in message
        or "进货" in message
        or ("订" in message and ("供应商" in message or "厂家" in message or "金戈" in message))
    ):
        item = {"product_query": "金戈150-409D5", "color": "银白", "quantity": 2, "unit_cost": 2600}
        return decision(
            "purchase_order_draft",
            "purchase_order_draft_create",
            {
                "supplier_name": "测试供应商" if "测试供应商" in message else None,
                "items": [item] if "金戈" in message else [],
            },
        )
    if "采购换货" in message or "供应商换货" in message or "换给供应商" in message:
        item = {
            "from_product_query": "金戈150-409D5",
            "from_color": "银白",
            "to_product_query": "劲客100",
            "to_color": "红色",
            "quantity": 1,
            "difference_amount": 200 if "200" in message else 0,
        }
        return decision(
            "purchase_exchange_draft",
            "purchase_exchange_draft_create",
            {
                "supplier_name": "换货供应商" if "换货供应商" in message else None,
                "warehouse_name": "主仓库" if "主仓库" in message else None,
                "items": [item] if "金戈" in message and "劲客" in message else [],
            },
        )
    if "采购退货" in message or "退给" in message or "退回厂家" in message:
        item = {
            "product_query": "金戈150-409D5",
            "color": "银白",
            "quantity": 1,
            "unit_cost": 2600 if "2600" in message else None,
        }
        return decision(
            "purchase_return_draft",
            "purchase_return_draft_create",
            {
                "supplier_name": "退货供应商" if "退货供应商" in message else None,
                "warehouse_name": "主仓库" if "主仓库" in message else None,
                "items": [item] if "金戈" in message else [],
            },
        )
    if any(token in message for token in ("确认销售退货", "提交销售退货", "销售退货单")) or (
        any(token in message for token in ("确认", "提交")) and "销售退货草稿" in message
    ):
        order_no_match = re.search(r"XSTH\d+", message)
        return decision(
            "sales_return_confirm",
            "sales_return_confirm",
            {
                "order_no": order_no_match.group(0) if order_no_match else None,
                "query": "张三" if "张三" in message else None,
            },
        )
    if (
        "销售退货" in message
        or "客户退货" in message
        or "退车" in message
        or "不要这辆车" in message
        or ("退掉" in message and any(token in message for token in ("车", "金戈")))
        or ("不要" in message and "退" in message and any(token in message for token in ("车", "金戈")))
    ):
        item = {
            "product_query": "金戈150-409D5",
            "color": "银白",
            "quantity": 1,
            "unit_price": 3200 if "3200" in message else None,
        }
        return decision(
            "sales_return_draft",
            "sales_return_draft_create",
            {
                "business_type": "零售" if "批发" not in message else "批发",
                "customer_name": "张三" if "张三" in message else None,
                "warehouse_name": "主仓库" if "主仓库" in message else None,
                "items": [item] if "金戈" in message else [],
            },
        )
    if any(token in message for token in ("确认销售换货", "提交销售换货", "销售换货单")) or (
        any(token in message for token in ("确认", "提交")) and "销售换货草稿" in message
    ):
        order_no_match = re.search(r"XSHH\d+", message)
        return decision(
            "sales_exchange_confirm",
            "sales_exchange_confirm",
            {
                "order_no": order_no_match.group(0) if order_no_match else None,
                "query": "张三" if "张三" in message else None,
            },
        )
    if "销售换货" in message or "客户换货" in message or "换车" in message:
        item = {
            "from_product_query": "金戈150-409D5",
            "from_color": "银白",
            "to_product_query": "劲客100",
            "to_color": "红色",
            "quantity": 1,
            "difference_amount": 200 if "200" in message else 0,
        }
        return decision(
            "sales_exchange_draft",
            "sales_exchange_draft_create",
            {
                "business_type": "零售" if "批发" not in message else "批发",
                "customer_name": "张三" if "张三" in message else None,
                "warehouse_name": "主仓库" if "主仓库" in message else None,
                "items": [item] if "金戈" in message and "劲客" in message else [],
            },
        )
    if any(token in message for token in ("确认出库", "确认销售出库", "提交出库", "正式出库", "提交销售出库")) or (
        any(token in message for token in ("确认", "提交")) and any(token in message for token in ("销售出库草稿", "出库草稿"))
    ):
        order_no_match = re.search(r"CK\d+", message)
        return decision(
            "stock_out_confirm",
            "stock_out_confirm",
            {
                "order_no": order_no_match.group(0) if order_no_match else None,
                "query": "张三" if "张三" in message else None,
            },
        )
    if (
        "销售出库草稿" in message
        or "开单" in message
        or "开一单" in message
        or "卖给" in message
        or "批发给" in message
        or "批发出库" in message
        or "经销商出" in message
        or any(token in message for token in ("保存这单草稿", "这单先存草稿", "保存成销售草稿"))
    ):
        if "雅迪" in message:
            product_query = "雅迪"
        elif "劲客" in message:
            product_query = "劲客100"
        else:
            product_query = "金戈150-409D5"
        color = "红色" if "红色" in message else "银白"
        quantity = 2 if re.search(r"(?:两|2)\s*[辆台]", message) else 1
        item = {
            "product_query": product_query,
            "color": color,
            "quantity": quantity,
            "unit_price": 3200 if "3200" in message else (2600 if "2600" in message else None),
        }
        customer_name = None
        if "南城经销商" in message:
            customer_name = "南城经销商"
        elif "张三" in message:
            customer_name = "张三"
        outbound_type = "批发"
        if "零售" in message or "开单" in message or "开一单" in message or "卖给" in message:
            outbound_type = "零售"
        if "批发" in message or "经销商" in message:
            outbound_type = "批发"
        return decision(
            "stock_out_draft",
            "stock_out_draft_create",
            {
                "outbound_type": outbound_type,
                "customer_name": customer_name,
                "items": [item] if "金戈" in message or "雅迪" in message or "劲客" in message else [],
            },
        )
    if any(token in message for token in ("经营趋势", "报表趋势", "收入支出趋势", "走势")):
        return decision(
            "business_overview",
            "business_overview_lookup",
            {
                "period": "this_month",
                "mode": "trend",
                "trend_period": "week" if "7天" in message or "七天" in message or "近7" in message else "month",
            },
        )
    if any(token in message for token in ("这里情况怎么样", "这个看板怎么看", "这个图怎么看")):
        return decision("business_overview", "business_overview_lookup", {})
    if "经营总览" in message:
        return decision("business_overview", "business_overview_lookup", {"period": "this_month", "mode": "overview"})
    if "记一笔" in message or "登记一笔" in message or "现金收款" in message or "现金支付" in message:
        entry_type = "支出" if "支出" in message or "运费" in message or "付款" in message or "支付" in message else "收入"
        category = None
        if "零售收款" in message or "收款" in message or "应收" in message:
            category = "零售收款"
        if "运费" in message:
            category = "运费"
        amount = None
        if "1000" in message:
            amount = 1000
        if "120" in message:
            amount = 120
        if "2000" in message:
            amount = 2000
        return decision(
            "financial_record_create",
            "financial_record_create",
            {
                "entry_type": entry_type,
                "category": category,
                "amount": amount,
                "account_name": "AI财务收款账户" if "AI财务收款账户" in message else None,
                "counterparty_name": "张三客户" if "张三" in message else None,
                "payment_method": "现金" if "现金" in message else None,
                "status": "未结清" if "未结清" in message or "应收" in message else "已结清",
                "remark": "AI 记账测试" if "测试" in message else None,
            },
        )
    if "新增账户" in message or "创建账户" in message or "建个" in message and "账户" in message:
        return decision(
            "account_create",
            "account_create",
            {
                "name": "门店微信" if "门店微信" in message else None,
                "account_type": "微信" if "微信" in message else ("银行卡" if "银行卡" in message else None),
                "institution_name": "工行" if "工行" in message else None,
                "account_holder": "金车管门店" if "金车管门店" in message else None,
                "initial_balance": 100 if "100" in message else 0,
                "status": "启用",
            },
        )
    if (
        "仓库" not in message
        and any(token in message for token in ("改成", "改一下", "修改", "更新", "停用", "启用"))
        and "账户" in message
    ):
        return decision(
            "account_update",
            "account_update",
            {
                "query": "门店微信" if "门店微信" in message else None,
                "name": "门店收款微信" if "门店收款微信" in message else None,
                "account_type": "微信" if "微信" in message and "类型" in message else None,
                "institution_name": "工行" if "工行" in message else None,
                "account_holder": "金车管门店" if "金车管门店" in message else None,
                "status": "停用" if "停用" in message else ("启用" if "启用" in message else None),
            },
        )
    if "账户" in message and any(
        token in message for token in ("调整账户余额", "补录余额", "补录收入", "加钱", "扣钱", "调增", "调减", "余额调整")
    ):
        entry_type = None
        if any(token in message for token in ("补录收入", "加钱", "调增", "增加", "收入")):
            entry_type = "收入"
        if any(token in message for token in ("扣钱", "调减", "减少", "支出")):
            entry_type = "支出"
        amount = None
        if "2500" in message:
            amount = 2500
        if "100" in message:
            amount = 100
        return decision(
            "account_adjust",
            "account_adjust",
            {
                "query": "门店微信" if "门店微信" in message else None,
                "entry_type": entry_type,
                "amount": amount,
                "occurred_at": None,
                "remark": "盘点调整" if "盘点调整" in message else None,
            },
        )
    if "账户" in message and any(token in message for token in ("流水", "交易记录", "余额变动", "怎么变")):
        return decision(
            "account_transaction_query",
            "account_transaction_lookup",
            {
                "query": "门店微信" if "门店微信" in message else ("微信" if "微信" in message else None),
                "limit": 8,
            },
        )
    if "资金账户" in message or "账户余额" in message or "收款账户列表" in message or "微信账户" in message:
        return decision(
            "account_query",
            "account_lookup",
            {"query": "微信" if "微信" in message and "有哪些" not in message else None},
        )
    if any(token in message for token in ("盘点", "盘盈", "盘亏")) and "账户" not in message:
        model_match = re.search(r"T1-[0-9a-f]+|金戈150-409D5", message)
        actual_quantity = None
        if "3" in message or "三" in message:
            actual_quantity = 3
        elif "1" in message or "一" in message:
            actual_quantity = 1
        elif "0" in message or "零" in message:
            actual_quantity = 0
        frame_numbers = []
        if "车架号" in message:
            query = message.split("车架号", 1)[1]
            frame_numbers = [re.split(r"[，,。？?\s]", query.strip(), maxsplit=1)[0]]
        return decision(
            "inventory_stocktake",
            "inventory_stocktake",
            {
                "query": None,
                "product_query": model_match.group(0) if model_match else None,
                "sku_id": None,
                "color": "灰色" if "灰色" in message else ("银白" if "银白" in message else None),
                "actual_quantity": actual_quantity,
                "frame_numbers": frame_numbers,
                "remark": "盘盈1台" if "盘盈1台" in message else None,
            },
        )
    if any(token in message for token in ("调拨", "调到", "移到", "转到")):
        frame_numbers = []
        if "车架号" in message:
            query = message.split("车架号", 1)[1]
            frame_numbers = [re.split(r"[，,。？?\s]", query.strip(), maxsplit=1)[0]]
        target_warehouse_name = None
        if "北区仓" in message:
            target_warehouse_name = "北区仓"
        elif "城南仓库" in message:
            target_warehouse_name = "城南仓库"
        elif "主仓库" in message:
            target_warehouse_name = "主仓库"
        return decision(
            "inventory_unit_transfer",
            "inventory_unit_transfer",
            {
                "query": None,
                "frame_numbers": frame_numbers,
                "target_warehouse_name": target_warehouse_name,
                "remark": None,
            },
        )
    if any(token in message for token in ("这里手机号", "这个手机号", "这里姓名", "这个姓名", "这里公司名称", "这个公司名称")):
        return decision(
            "profile_update",
            "profile_update",
            {"real_name": None, "phone": None, "company_name": None},
        )
    if "密码" in message and ("我的" in message or "登录" in message):
        return decision(
            "profile_password_update",
            "profile_password_update",
            {
                "current_password": "admin123" if "admin123" in message else None,
                "new_password": "Admin-pass-2026" if "Admin-pass-2026" in message else None,
            },
        )
    if any(token in message for token in ("我的账号信息", "我的资料", "我的权限", "我是什么角色", "我的手机号", "我的姓名")):
        if any(token in message for token in ("改成", "修改", "更新", "改一下")):
            return decision(
                "profile_update",
                "profile_update",
                {
                    "real_name": "陈小文" if "陈小文" in message else None,
                    "phone": "13900005555" if "13900005555" in message else None,
                    "company_name": "金车管测试门店" if "金车管测试门店" in message else None,
                },
            )
        return decision("profile_query", "profile_lookup", {"scope": "self"})
    if "公司名称" in message and any(token in message for token in ("改成", "修改", "更新")):
        return decision(
            "profile_update",
            "profile_update",
            {
                "real_name": None,
                "phone": None,
                "company_name": "金车管测试门店" if "金车管测试门店" in message else None,
            },
        )
    if any(token in message for token in ("删除", "删掉", "移除")) and "仓库" in message:
        return decision(
            "warehouse_delete",
            "warehouse_delete",
            {
                "query": "城南仓库" if "城南仓库" in message else ("主仓库" if "主仓库" in message else None),
            },
        )
    if any(token in message for token in ("改成", "改一下", "修改", "更新", "停用", "启用", "默认")) and "仓库" in message:
        return decision(
            "warehouse_update",
            "warehouse_update",
            {
                "query": "城南仓库" if "城南仓库" in message else ("主仓库" if "主仓库" in message else None),
                "contact_name": "王五" if "王五" in message else None,
                "contact_phone": "13900003333" if "13900003333" in message else None,
                "address": "城南路9号" if "城南路9号" in message else None,
                "status": "停用" if "停用" in message else ("启用" if "启用" in message else None),
                "is_default": True if "默认" in message else None,
            },
        )
    if "新增仓库" in message or "创建仓库" in message or "加个仓库" in message or "建个门店仓" in message:
        return decision(
            "warehouse_create",
            "warehouse_create",
            {
                "name": "城南仓库" if "城南仓库" in message else None,
                "contact_name": "王五" if "王五" in message else None,
                "contact_phone": "13900002222" if "13900002222" in message else None,
                "address": "城南路8号" if "城南路8号" in message else None,
                "status": "启用",
                "is_default": "默认" in message,
            },
        )
    if "入库" in message or "供应商是" in message or "仓库是" in message:
        return decision("stock_in", "stock_in_auto", {"mode": "auto_stock_in"})
    if "品牌" in message and any(token in message for token in ("哪些", "列表", "有什么", "有哪些", "牌子")):
        product_type = "全部"
        if "整车" in message:
            product_type = "整车"
        elif "电池" in message:
            product_type = "电池"
        elif "配件" in message:
            product_type = "配件"
        return decision("product_brand_query", "product_brand_lookup", {"product_type": product_type})
    if (
        "售价" in message
        or "有哪些颜色" in message
        or (
            any(token in message for token in ("多少钱", "什么价", "报价"))
            and any(token in message for token in ("商品", "车型", "金戈", "这款车", "这辆车", "这台车", "这车"))
        )
    ):
        return decision(
            "product_query",
            "product_info_lookup",
            {"query": "金戈150-409D5" if "金戈" in message else None, "product_type": "整车"},
        )
    if "仓库" in message:
        return decision(
            "warehouse_query",
            "warehouse_lookup",
            {"query": "城南仓库" if "城南仓库" in message else ("主仓库" if "主仓库" in message else None)},
        )
    if "收支流水" in message or "留水" in message:
        return decision(
            "finance_detail_query",
            "finance_detail_lookup",
            {"period": "this_month", "entry_type": "全部", "status": "全部", "query": None},
        )
    if "赚" in message:
        return decision("finance_query", "financial_summary_lookup", {"period": "this_month", "metric": "net_income"})
    if "对账" in message or "对一下账" in message or "往来账" in message:
        return decision(
            "financial_statement_query",
            "financial_statement_lookup",
            {
                "counterparty_name": "张三客户" if "张三" in message else ("供应商甲" if "供应商甲" in message else None),
                "period": "this_month" if "这个月" in message or "本月" in message else "全部",
            },
        )
    if "欠我" in message or "谁还欠" in message:
        return decision(
            "receivable_payable_query",
            "receivable_payable_lookup",
            {"entry_type": "收入", "counterparty_name": "张三客户" if "张三" in message else None},
        )
    if "我还欠" in message or "我欠" in message or "应付" in message:
        return decision(
            "receivable_payable_query",
            "receivable_payable_lookup",
            {"entry_type": "支出", "counterparty_name": "供应商甲" if "供应商甲" in message else None},
        )
    if "账没清" in message or "未结清" in message or "账龄" in message:
        return decision(
            "receivable_payable_query",
            "receivable_payable_lookup",
            {"entry_type": "全部", "counterparty_name": None},
        )
    if any(token in message for token in ("新增后台账号", "创建后台账号", "创建员工账号", "开个账号", "开账号")):
        return decision(
            "admin_user_create",
            "admin_user_create",
            {
                "username": "xiaoli" if "xiaoli" in message else None,
                "password": "Sales-pass-2024" if "Sales-pass-2024" in message else None,
                "real_name": "小李" if "小李" in message else None,
                "phone": "13900006666" if "13900006666" in message else None,
                "role": "销售" if "销售" in message else ("财务" if "财务" in message else "店长"),
                "status": "停用" if "停用" in message else "启用",
            },
        )
    if ("重置密码" in message or "登录密码" in message) and not any(
        token in message for token in ("谁", "哪些", "记录", "过密码")
    ):
        return decision(
            "admin_user_password_reset",
            "admin_user_password_reset",
            {
                "query": (
                    "xiaoli_reset"
                    if "xiaoli_reset" in message
                    else (
                        "小李重置"
                        if "小李重置" in message
                        else ("小李" if "小李" in message else ("xiaoli" if "xiaoli" in message else None))
                    )
                ),
                "password": "Reset-pass-2026" if "Reset-pass-2026" in message else None,
            },
        )
    if "权限" in message and not any(token in message for token in ("谁", "哪些", "有", "查询")):
        action = None
        if any(token in message for token in ("加", "新增", "添加", "开通", "授予")):
            action = "add"
        elif any(token in message for token in ("去掉", "移除", "取消", "收回")):
            action = "remove"
        elif any(token in message for token in ("只设成", "设成", "替换", "改成")):
            action = "set"
        permission_names = []
        if "库存" in message:
            permission_names.append("库存")
        if "财务" in message:
            permission_names.append("财务")
        if "销售" in message:
            permission_names.append("销售")
        if "客户" in message:
            permission_names.append("客户")
        return decision(
            "admin_user_permission_update",
            "admin_user_permission_update",
            {
                "query": (
                    "xiaoli_perm"
                    if "xiaoli_perm" in message
                    else (
                        "小李权限"
                        if "小李权限" in message
                        else ("小李" if "小李" in message else ("xiaoli" if "xiaoli" in message else None))
                    )
                ),
                "action": action,
                "permission_names": permission_names or None,
            },
        )
    if any(token in message for token in ("账号", "用户", "员工")) and any(
        token in message for token in ("改", "修改", "更新", "停用", "启用")
    ) and not any(token in message for token in ("谁", "哪些", "记录", "过")):
        return decision(
            "admin_user_update",
            "admin_user_update",
            {
                "query": (
                    "xiaoli_update"
                    if "xiaoli_update" in message
                    else ("小李" if "小李" in message else ("xiaoli" if "xiaoli" in message else None))
                ),
                "real_name": "李小小" if "李小小" in message else None,
                "phone": "13900007777" if "13900007777" in message else None,
                "role": "财务" if "财务" in message else ("销售" if "销售" in message else None),
                "status": "停用" if "停用" in message else ("启用" if "启用" in message else None),
            },
        )
    if "后台账号" in message or "库存权限" in message or ("账号" in message and ("角色" in message or "启用" in message)):
        query = None
        if "xiaoli_update" in message:
            query = "xiaoli_update"
        elif "xiaoli_reset" in message:
            query = "xiaoli_reset"
        elif "xiaoli_perm" in message:
            query = "xiaoli_perm"
        elif "小李重置" in message:
            query = "小李重置"
        elif "小李权限" in message:
            query = "小李权限"
        elif "小李" in message:
            query = "小李"
        elif "张三" in message:
            query = "张三"
        return decision(
            "admin_user_query",
            "admin_user_lookup",
            {
                "query": query,
                "role": "全部",
                "permission": "库存" if "库存权限" in message else None,
            },
        )
    if any(token in message for token in ("导航", "菜单")) and any(
        token in message for token in ("当前", "现在", "是什么", "怎么排", "看一下", "查询")
    ):
        return decision("navigation_order_query", "navigation_order_lookup", {})
    if any(token in message for token in ("导航", "菜单")) or (
        any(item in message for item in ("AI 助理", "商品信息", "资料", "库存", "采购", "销售", "车辆状态", "验车", "财务"))
        and any(token in message for token in ("排第一", "排到第一", "放前面", "顺序改成", "调整顺序"))
    ):
        labels = ["AI 助理", "商品信息", "资料", "库存", "采购", "销售", "车辆状态", "验车", "财务"]
        ordered_items = []
        if all(label in message for label in labels) and any(token in message for token in ("顺序", "改成")):
            ordered_items = sorted(labels, key=message.index)
        move_item = next((label for label in labels if label in message), None)
        position = 1 if any(token in message for token in ("第一", "第1", "最前")) else None
        return decision(
            "navigation_order_update",
            "navigation_order_update",
            {
                "ordered_items": ordered_items,
                "move_item": None if ordered_items else move_item,
                "position": None if ordered_items else position,
            },
        )
    if "审计" in message or "改过" in message or "操作过" in message or "重置过密码" in message:
        return decision(
            "audit_log_query",
            "audit_log_lookup",
            {
                "query": None,
                "action": "update" if "改过" in message else None,
                "resource_type": "vehicle" if "商品" in message else None,
            },
        )
    if "客户" in message and "电话" in message:
        return decision("counterparty_query", "counterparty_lookup", {"query": "张三客户", "role": "客户"})
    if "待处理" in message:
        return decision("todo_query", "todo_lookup", {"scope": "all"})
    if any(token in message for token in ("绑定车主", "车主资料绑定", "车主档案用", "设为车主", "关联到车主档案")):
        frame_number = None
        if "车架号" in message:
            query = message.split("车架号", 1)[1]
            frame_number = re.split(r"[，,。？?\s]", query.strip(), maxsplit=1)[0]
        return decision(
            "vehicle_owner_bind",
            "vehicle_owner_bind",
            {
                "frame_number": frame_number,
                "query": None,
                "owner_name": "AI 资料客户" if "AI 资料客户" in message else ("张三客户" if "张三客户" in message else None),
            },
        )
    if "验车任务" not in message and (
        "待验车" in message
        or (
            "验车" in message
            and any(token in message for token in ("哪些车", "哪几辆", "列表", "还没安排", "未安排", "待安排", "需要验车"))
        )
    ):
        return decision(
            "vehicle_inspection_pending_query",
            "vehicle_inspection_pending_lookup",
            {"query": None},
        )
    if "验车任务" in message and any(token in message for token in ("哪些", "列表", "查看", "看一下", "最近", "已安排")):
        return decision(
            "vehicle_inspection_task_query",
            "vehicle_inspection_task_lookup",
            {"status": "scheduled" if "已安排" in message else "全部"},
        )
    if "验车" in message and any(token in message for token in ("安排", "派检", "送到", "检测场")) and not any(
        token in message for token in ("通过", "没过", "不通过", "不合格", "状态", "回来", "取消", "撤销", "不要验车")
    ):
        frame_numbers = []
        if "车架号" in message:
            query = message.split("车架号", 1)[1]
            frame_numbers = [re.split(r"[，,。？?\s]", query.strip(), maxsplit=1)[0]]
        return decision(
            "vehicle_inspection_task_create",
            "vehicle_inspection_task_create",
            {
                "query": None,
                "frame_numbers": frame_numbers,
                "inspection_site_name": "AI 验车检测场" if "AI 验车检测场" in message else None,
                "inspector_name": "AI 验车检测人" if "AI 验车检测人" in message else None,
                "scheduled_at": "2026-04-11T09:30:00Z" if "2026-04-11" in message else None,
                "remark": None,
            },
        )
    if "验车" in message and any(token in message for token in ("撤销", "回退", "撤回", "标错")) and "结果" in message:
        frame_number = None
        if "车架号" in message:
            query = message.split("车架号", 1)[1]
            frame_number = re.split(r"[，,。？?\s]", query.strip(), maxsplit=1)[0]
        return decision(
            "vehicle_inspection_result_revert",
            "vehicle_inspection_result_revert",
            {
                "frame_number": frame_number,
                "query": None,
            },
        )
    if "验车" in message and (
        any(token in message for token in ("取消", "撤销", "不要验车", "先不要验车"))
        and "结果" not in message
    ):
        frame_number = None
        if "车架号" in message:
            query = message.split("车架号", 1)[1]
            frame_number = re.split(r"[，,。？?\s]", query.strip(), maxsplit=1)[0]
        return decision(
            "vehicle_inspection_cancel",
            "vehicle_inspection_cancel",
            {
                "frame_number": frame_number,
                "query": None,
            },
        )
    if "验车" in message and any(
        token in message for token in ("通过了", "通过", "没过", "不通过", "不合格", "提交结果", "标记结果")
    ):
        frame_number = None
        if "车架号" in message:
            query = message.split("车架号", 1)[1]
            frame_number = re.split(r"[，,。？?\s]", query.strip(), maxsplit=1)[0]
        result = "failed" if any(token in message for token in ("没过", "不通过", "不合格")) else "passed"
        remark = "灯光不合格" if "灯光不合格" in message else None
        return decision(
            "vehicle_inspection_result_update",
            "vehicle_inspection_result_update",
            {
                "frame_number": frame_number,
                "query": None,
                "result": result,
                "result_remark": remark,
            },
        )
    if any(token in message for token in ("待选号", "待上牌", "还没上牌", "上牌车辆列表", "选号车辆列表", "已选号的车")):
        status = "全部"
        if "待选号" in message:
            status = "pending"
        elif "已选号" in message or "待上牌" in message:
            status = "numbered"
        elif "还没上牌" in message:
            status = "unplated"
        return decision(
            "vehicle_plate_query",
            "vehicle_plate_lookup",
            {"query": None, "status": status},
        )
    if "选号" in message and any(token in message for token in ("预约", "约", "安排", "改到", "改成", "取消", "清空")):
        frame_number = None
        if "车架号" in message:
            query = message.split("车架号", 1)[1]
            frame_number = re.split(r"[，,。？?\s]", query.strip(), maxsplit=1)[0]
        clear_schedule = any(token in message for token in ("取消", "清空"))
        return decision(
            "vehicle_plate_schedule_update",
            "vehicle_plate_schedule_update",
            {
                "frame_number": frame_number,
                "query": None,
                "scheduled_at": None if clear_schedule else ("2026-04-11T09:30:00Z" if "2026-04-11" in message else None),
                "inspection_site_name": None if clear_schedule else ("AI 选号检测场" if "AI 选号检测场" in message else None),
                "clear_schedule": clear_schedule,
            },
        )
    if "车架号" in message and any(token in message for token in ("撤销", "回退", "退回", "录错", "取消")) and any(
        token in message for token in ("上牌", "选号", "号牌", "车牌", "牌照", "代办进度")
    ):
        query = message.split("车架号", 1)[1]
        frame_number = re.split(r"[，,。？?\s]", query.strip(), maxsplit=1)[0]
        action = None
        if any(token in message for token in ("号牌邮寄", "牌照邮寄", "邮寄", "寄出", "退回已上牌")):
            action = "revert_plate_shipment"
        elif any(
            token in message
            for token in ("车牌录错", "车牌号录错", "撤销上牌", "回退上牌", "退回已选号", "撤销车牌", "撤销号牌")
        ):
            action = "revert_plate_number"
        elif any(token in message for token in ("撤销选号", "回退选号", "取消选号", "退回待选号")):
            action = "revert_number_picked"
        return decision(
            "vehicle_plate_revert",
            "vehicle_plate_revert",
            {"frame_number": frame_number, "query": None, "action": action},
        )
    if any(token in message for token in ("撤销上牌进度", "回退上牌进度", "取消上牌进度")):
        return decision(
            "vehicle_plate_revert",
            "vehicle_plate_revert",
            {"frame_number": None, "query": None, "action": None},
        )
    if "车架号" in message and (
        "选号好了" in message
        or "已选号" in message
        or "车牌号" in message
        or "牌照寄出" in message
        or "牌照寄出了" in message
        or "号牌寄出" in message
        or "上好了" in message
        or "标记已上牌" in message
    ):
        query = message.split("车架号", 1)[1]
        frame_number = re.split(r"[，,。？?\s]", query.strip(), maxsplit=1)[0]
        action = "record_plate"
        if "选号好了" in message or "已选号" in message:
            action = "number_picked"
        if "牌照寄出" in message or "牌照寄出了" in message or "号牌寄出" in message:
            action = "ship_plate"
        plate_match = re.search(r"([沪京津渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼][A-Z][A-Z0-9]{5})", message)
        return decision(
            "vehicle_plate_update",
            "vehicle_plate_update",
            {
                "frame_number": frame_number,
                "query": None,
                "action": action,
                "plate_number": plate_match.group(1) if plate_match else None,
            },
        )
    if "这辆车" in message and ("上牌好了" in message or "已上牌" in message or "车牌号" in message):
        plate_match = re.search(r"([沪京津渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼][A-Z][A-Z0-9]{5})", message)
        return decision(
            "vehicle_plate_update",
            "vehicle_plate_update",
            {
                "frame_number": None,
                "query": None,
                "action": "record_plate",
                "plate_number": plate_match.group(1) if plate_match else None,
            },
        )
    contextual_vehicle_tokens = (
        "这辆车",
        "那辆车",
        "这台车",
        "那台车",
        "这个车型",
        "那个车型",
        "这款车",
        "那款车",
        "这车",
        "那车",
    )
    if any(token in message for token in contextual_vehicle_tokens) and any(
        token in message for token in ("状态", "手续", "上牌", "验车", "办到哪", "到哪一步")
    ):
        return decision("vehicle_status_query", "vehicle_status_lookup", {"query": None, "step": None})
    if any(token in message for token in contextual_vehicle_tokens) and any(
        token in message for token in ("颜色", "红色", "银白", "有没有")
    ):
        return decision("inventory_query", "vehicle_inventory_lookup", {"query": None, "scope": "filtered"})
    if "车架号" in message and (
        "状态" in message
        or "手续" in message
        or "上牌" in message
        or "验车" in message
        or "办到哪" in message
        or "到哪一步" in message
    ):
        query = message.split("车架号", 1)[1]
        query = re.split(r"[，,。？?\s]", query.strip(), maxsplit=1)[0]
        return decision("vehicle_status_query", "vehicle_status_lookup", {"query": query, "step": None})
    if "车架号" in message and any(token in message for token in ("能卖", "可销售", "可出库", "有哪些", "列一下")):
        query = "金戈 银白" if "金戈" in message or "银白" in message else None
        return decision(
            "inventory_query",
            "vehicle_inventory_lookup",
            {"query": query, "scope": "filtered", "include_available_frame_numbers": True},
        )
    if "车架号" in message:
        frame_match = re.search(r"[A-Z0-9]{10,30}", message.upper())
        if frame_match:
            return decision(
                "inventory_query",
                "vehicle_inventory_lookup",
                {
                    "query": frame_match.group(0),
                    "scope": "filtered",
                    "include_available_frame_numbers": False,
                },
            )
    if "查辆车" in message or "查个车" in message:
        return decision("inventory_query", "vehicle_inventory_lookup", {"query": None, "scope": "filtered"})
    if "库存" in message:
        if any(token in message for token in contextual_vehicle_tokens):
            return decision("inventory_query", "vehicle_inventory_lookup", {"query": None, "scope": "filtered"})
        if any(token in message for token in ("有几辆", "有多少", "都是什么", "有啥")):
            return decision("inventory_query", "vehicle_inventory_lookup", {"query": None, "scope": "all"})
        return decision("inventory_query", "vehicle_inventory_lookup", {"query": "金戈", "scope": "filtered"})
    if any(token in message for token in ("有货", "现车", "还有吗", "还有没有")) and any(
        token in message for token in ("金戈", "银白", "红色", "这款车", "这辆车", "这台车", "这车")
    ):
        query_parts = []
        if "金戈" in message:
            query_parts.append("金戈")
        if "银白" in message:
            query_parts.append("银白")
        if "红色" in message:
            query_parts.append("红色")
        return decision(
            "inventory_query",
            "vehicle_inventory_lookup",
            {"query": " ".join(query_parts) or None, "scope": "filtered"},
        )
    if "多少辆" in message or "几辆" in message:
        return decision("inventory_query", "vehicle_inventory_lookup", {"query": "金戈", "scope": "filtered"})
    return decision("general_chat")


@pytest.mark.asyncio
async def test_assistant_prepares_stock_in_rows_from_vehicle_label_images(client):
    await _create_vehicle(client)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778301",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"supplier_name": "测试供应商", "warehouse_name": "主仓库"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["matched_count"] == 1
    assert body["issue_count"] == 0
    assert body["can_create_draft"] is True
    assert body["can_confirm"] is True
    assert body["rows"][0]["status"] == "matched"
    assert body["rows"][0]["frame_number"] == "LBUDWDTE2T1778301"
    assert body["rows"][0]["system_model_name"] == "金戈150-409D5"
    assert body["rows"][0]["system_color"] == "银白"
    assert body["draft_payload"]["items"][0]["quantity"] == 1
    assert body["draft_payload"]["items"][0]["frame_numbers"] == ["LBUDWDTE2T1778301"]


@pytest.mark.asyncio
async def test_assistant_reports_missing_vehicle_with_create_prefill(client):
    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778302",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=94,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["matched_count"] == 0
    assert body["issue_count"] == 1
    assert body["can_create_draft"] is False
    assert body["rows"][0]["status"] == "vehicle_not_found"
    assert body["rows"][0]["create_vehicle_prefill"]["model_name"] == "金戈150-409D5"
    assert body["rows"][0]["create_vehicle_prefill"]["color"] == "银白"


@pytest.mark.asyncio
async def test_main_agent_dispatches_stock_in_to_stock_in_agent_with_trace(client):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778301",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "帮我入库这几辆车"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "stock_in"
    assert body["stock_in"]["matched_count"] == 1
    assert body["stock_in"]["rows"][0]["frame_number"] == "LBUDWDTE2T1778301"
    assert [step["agent"] for step in body["agent_trace"]] == [
        "main_agent",
        "main_agent",
        "stock_in_agent",
    ]


@pytest.mark.asyncio
async def test_main_agent_answers_inventory_query_without_handing_to_stock_in(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778322", "LBUDWDTE2T1778323"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我看一下金戈现在有多少辆车？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_query"
    assert body["stock_in"] is None
    assert body["stock_in_auto"] is None
    assert "金戈150-409D5 当前库存 2 辆" in body["message"]
    assert "银白 2 辆" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_treats_in_stock_phrase_without_inventory_keyword_as_inventory_query(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778324", "LBUDWDTE2T1778325"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金戈银白还有货吗？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_query"
    assert body["stock_in"] is None
    assert body["stock_in_auto"] is None
    assert "金戈150-409D5 当前库存 2 辆" in body["message"]
    assert "银白 2 辆" in body["message"]
    assert "你想查哪辆车" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_lists_available_frame_numbers_for_inventory_query(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778358", "LBUDWDTE2T1778359"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金戈银白有哪些车架号能卖？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_query"
    assert "金戈150-409D5 当前库存 2 辆" in body["message"]
    assert "可销售车架号" in body["message"]
    assert "LBUDWDTE2T1778358" in body["message"]
    assert "LBUDWDTE2T1778359" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_text_frame_number_inventory_lookup(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778365"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "查车架号 LBUDWDTE2T1778365 在不在库存"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_query"
    assert body["message"].startswith("找到了，在库存里。")
    assert "车架号：LBUDWDTE2T1778365" in body["message"]
    assert "仓库：主仓库" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_plain_all_inventory_question_with_action_words(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778380", "LBUDWDTE2T1778381"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我查看库存里有几辆车"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_query"
    assert "当前在库整车共 2 辆" in body["message"]
    assert "金戈150-409D5：2 辆" in body["message"]
    assert "查看" not in body["message"]

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        colloquial_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "库存里有啥"},
        )
    finally:
        monkeypatch.undo()

    assert colloquial_res.status_code == 200
    colloquial_body = colloquial_res.json()
    assert colloquial_body["intent"] == "inventory_query"
    assert "当前在库整车共 2 辆" in colloquial_body["message"]
    assert "金戈150-409D5：2 辆" in colloquial_body["message"]
    assert "啥" not in colloquial_body["message"]


@pytest.mark.asyncio
async def test_main_agent_asks_vehicle_identifier_for_loose_vehicle_lookup(client):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我查辆车"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_query"
    assert "你想查哪辆车" in body["message"]
    assert "品牌、车型、颜色、车架号或商品名称" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_image_inventory_lookup_by_frame_number(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778340"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778340",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "你帮我看一下库存里面有没有这辆车？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_query"
    assert body["stock_in"] is None
    assert body["stock_in_auto"] is None
    assert body["message"].startswith("找到了，在库存里。\n车型：")
    assert "车架号：LBUDWDTE2T1778340" in body["message"]
    assert "仓库：主仓库" in body["message"]
    assert "label.jpg" not in body["message"]
    assert "你没这" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_image_inventory_lookup_falls_back_to_same_model(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778341"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778399",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "帮我看看库存里有没有这台车"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_query"
    assert "没找到这台车的库存记录" in body["message"]
    assert "车架号：LBUDWDTE2T1778399" in body["message"]
    assert "同款库存：有，合计 1 辆" in body["message"]
    assert "金戈150-409D5：1 辆" in body["message"]
    assert "label.jpg" not in body["message"]
    assert "你没这" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_text_inventory_reference_asks_for_identifier(client):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "你帮我看一下库存里面有没有这辆车？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_query"
    assert "你想查哪辆车" in body["message"]
    assert "品牌、车型、颜色、车架号或商品名称" in body["message"]
    assert "你没这" not in body["message"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "followup_message",
    [
        "这辆车有红色吗？",
        "那辆车有红色吗？",
        "那台车有红色吗？",
        "那款车有红色吗？",
    ],
)
async def test_main_agent_uses_conversation_context_for_this_vehicle_inventory_question(client, followup_message):
    payload = {
        "brand": "金彭",
        "model_name": "金戈150-409D5",
        "vehicle_category": "三轮车",
        "vehicle_type": "三开",
        "battery_spec": "60V20Ah",
        "cost_price": 2600,
        "sale_price": 3200,
        "status": "在售",
        "skus": [{"color": "银白"}, {"color": "红色"}],
    }
    vehicle_res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert vehicle_res.status_code == 201
    vehicle = vehicle_res.json()
    red_sku_id = next(sku["id"] for sku in vehicle["skus"] if sku["color"] == "红色")
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": red_sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778366"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金戈现在有多少辆？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "金戈150-409D5 当前库存 1 辆" in first_body["message"]

        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": followup_message,
                "conversation_id": first_body["conversation_id"],
            },
        )
    finally:
        monkeypatch.undo()

    assert second_res.status_code == 200
    second_body = second_res.json()
    assert second_body["intent"] == "inventory_query"
    assert "金戈150-409D5 当前库存 1 辆" in second_body["message"]
    assert "红色 1 辆" in second_body["message"]
    assert "你想查哪辆车" not in second_body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_all_inventory_summary_question(client):
    first = await _create_vehicle(client)
    second = await _create_second_vehicle(client)
    first_stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": first["skus"][0]["id"],
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778330", "LBUDWDTE2T1778331"],
                }
            ],
        },
    )
    assert first_stock_in_res.status_code == 201
    second_stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": second["skus"][0]["id"],
                    "quantity": 1,
                    "unit_cost": 1800,
                    "frame_numbers": ["LBUDWDTE2T1778332"],
                }
            ],
        },
    )
    assert second_stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我查一下现在库存里面有多少辆车，都是什么车？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_query"
    assert "当前在库整车共 3 辆" in body["message"]
    assert "金戈150-409D5：2 辆" in body["message"]
    assert "劲客100：1 辆" in body["message"]
    assert "没找到" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_product_info_question(client):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金戈150-409D5 售价多少，有哪些颜色？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "product_query"
    assert "金彭 金戈150-409D5" in body["message"]
    assert "零售价 3200.00 元" in body["message"]
    assert "银白" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_treats_vehicle_price_phrase_as_product_query(client):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金戈150-409D5 这车多少钱？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "product_query"
    assert "金彭 金戈150-409D5" in body["message"]
    assert "零售价 3200.00 元" in body["message"]
    assert "银白" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_product_brand_question(client):
    await _create_vehicle(client)
    battery_res = await client.post(
        "/api/v1/vehicles",
        json={
            "product_type": "电池",
            "brand": "天能",
            "battery_spec": "48V32Ah",
            "sale_price": 699,
            "status": "在售",
        },
    )
    assert battery_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "系统里有哪些品牌？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "product_brand_query"
    assert "当前共有 2 个商品品牌" in body["message"]
    assert "金彭" in body["message"]
    assert "天能" in body["message"]
    assert "确认后我再提交" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_updates_product_price_after_confirmation(client, db_session):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把金戈150-409D5 售价改成3500"},
        )
        assert res.status_code == 200
        vehicle = (
            await db_session.execute(select(Vehicle).where(Vehicle.model_name == "金戈150-409D5"))
        ).scalar_one()
        assert float(vehicle.sale_price) == 3200
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "product_update"
    assert "更新商品资料" in pending_body["message"]
    assert "商品：金戈150-409D5" in pending_body["message"]
    assert "零售价改为：3500.0" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "product_update"
    assert "已更新商品 金彭 金戈150-409D5" in body["message"]
    assert "零售价：3500.00" in body["message"]

    await db_session.refresh(vehicle)
    assert float(vehicle.sale_price) == 3500


@pytest.mark.asyncio
async def test_main_agent_updates_product_image_after_confirmation(client, db_session):
    await _create_vehicle(client)
    image_url = "https://example.com/jinge.jpg"

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"把金戈150-409D5 主图改成 {image_url}"},
        )
        assert res.status_code == 200
        vehicle = (
            await db_session.execute(select(Vehicle).where(Vehicle.model_name == "金戈150-409D5"))
        ).scalar_one()
        assert vehicle.image_url is None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "product_update"
    assert "主图改为：已填写" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "product_update"
    assert "已更新商品 金彭 金戈150-409D5" in body["message"]
    assert "主图：已设置" in body["message"]

    await db_session.refresh(vehicle)
    assert vehicle.image_url == image_url


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_product_update(client, db_session):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金戈150-409D5 售价多少，有哪些颜色？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "金彭 金戈150-409D5" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "把这款车停售",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        vehicle = (
            await db_session.execute(select(Vehicle).where(Vehicle.model_name == "金戈150-409D5"))
        ).scalar_one()
        assert vehicle.status == "在售"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "product_update"
    assert "更新商品资料" in pending_body["message"]
    assert "商品：金戈150-409D5" in pending_body["message"]
    assert "状态改为：停售" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "product_update"
    assert "已更新商品 金彭 金戈150-409D5" in body["message"]
    assert "状态：在售 -> 停售" in body["message"]

    await db_session.refresh(vehicle)
    assert vehicle.status == "停售"


@pytest.mark.asyncio
async def test_main_agent_uses_page_resource_id_for_product_update(client, db_session):
    vehicle_body = await _create_vehicle(client)
    vehicle_id = vehicle_body["id"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "把这款车停售",
                "context": json.dumps(
                    {
                        "current_path": f"/inventory/vehicles?product_id={vehicle_id}",
                        "resource_type": "product",
                        "resource_id": vehicle_id,
                        "filters": {"product_id": vehicle_id},
                    }
                ),
            },
        )
        assert res.status_code == 200
        vehicle = (
            await db_session.execute(select(Vehicle).where(Vehicle.model_name == "金戈150-409D5"))
        ).scalar_one()
        assert vehicle.status == "在售"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "product_update"
    assert "更新商品资料" in pending_body["message"]
    assert "商品：金戈150-409D5" in pending_body["message"]
    assert "状态改为：停售" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "product_update"
    assert "已更新商品 金彭 金戈150-409D5" in body["message"]
    assert "状态：在售 -> 停售" in body["message"]

    await db_session.refresh(vehicle)
    assert vehicle.status == "停售"


@pytest.mark.asyncio
async def test_main_agent_product_update_asks_for_missing_fields(client, db_session):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "改一下商品资料"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "product_update"
    assert "还不能更新商品资料" in body["message"]
    assert "要修改的商品或车型" in body["message"]
    assert "要修改的商品资料" in body["message"]

    vehicle = (
        await db_session.execute(select(Vehicle).where(Vehicle.model_name == "金戈150-409D5"))
    ).scalar_one()
    assert float(vehicle.sale_price) == 3200


@pytest.mark.asyncio
async def test_main_agent_resumes_product_update_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-product-update-repair-pending-fields"
    await _create_vehicle(client)

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if "金戈" in message:
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把金戈150-409D5这款车改一下", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "零售价改成3500，库存预警值改成2，状态停售", "conversation_id": conversation_id},
        )
        before_confirm = (
            await db_session.execute(select(Vehicle).where(Vehicle.model_name == "金戈150-409D5"))
        ).scalar_one()
        before_sale_price = before_confirm.sale_price
        before_stock_warning = before_confirm.stock_warning
        before_status = before_confirm.status
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "product_update"
    assert "还不能更新商品资料" in first_res.json()["message"]
    assert "要修改的商品资料" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "product_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "product_update"
    assert "操作：更新商品资料" in pending_body["message"]
    assert "商品：金戈150-409D5" in pending_body["message"]
    assert "零售价改为：3500" in pending_body["message"]
    assert "库存预警值改为：2" in pending_body["message"]
    assert "状态改为：停售" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])

    assert float(before_sale_price) == 3200
    assert before_stock_warning != 2
    assert before_status == "在售"

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "product_update"
    assert "已更新商品 金彭 金戈150-409D5" in body["message"]
    assert "零售价：3500.00" in body["message"]
    assert "库存预警值：" in body["message"]
    assert "-> 2" in body["message"]
    assert "状态：在售 -> 停售" in body["message"]

    updated = (
        await db_session.execute(select(Vehicle).where(Vehicle.model_name == "金戈150-409D5"))
    ).scalar_one()
    assert float(updated.sale_price) == 3500
    assert updated.stock_warning == 2
    assert updated.status == "停售"

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_deletes_product_after_confirmation(client, db_session):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "删除金戈150-409D5 这款车型"},
        )
        assert res.status_code == 200
        vehicle = (
            await db_session.execute(select(Vehicle).where(Vehicle.model_name == "金戈150-409D5"))
        ).scalar_one_or_none()
        assert vehicle is not None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "product_delete"
    assert "删除商品资料" in pending_body["message"]
    assert "商品：金戈150-409D5" in pending_body["message"]
    assert "已有入库记录" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "product_delete"
    assert "已删除商品 金彭 金戈150-409D5" in body["message"]

    deleted = (
        await db_session.execute(select(Vehicle).where(Vehicle.model_name == "金戈150-409D5"))
    ).scalar_one_or_none()
    assert deleted is None


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_product_delete(client, db_session):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金戈150-409D5 售价多少，有哪些颜色？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "金彭 金戈150-409D5" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "删除这个商品",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        vehicle = (
            await db_session.execute(select(Vehicle).where(Vehicle.model_name == "金戈150-409D5"))
        ).scalar_one_or_none()
        assert vehicle is not None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "product_delete"
    assert "删除商品资料" in pending_body["message"]
    assert "商品：金戈150-409D5" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "product_delete"
    assert "已删除商品 金彭 金戈150-409D5" in body["message"]

    deleted = (
        await db_session.execute(select(Vehicle).where(Vehicle.model_name == "金戈150-409D5"))
    ).scalar_one_or_none()
    assert deleted is None


@pytest.mark.asyncio
async def test_main_agent_product_delete_asks_for_missing_fields(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "删除商品"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "product_delete"
    assert "还不能删除商品资料" in body["message"]
    assert "要删除的商品或车型" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_product_delete_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-product-delete-repair-pending-fields"
    await _create_vehicle(client)

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "删除商品":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "删除商品", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金戈150-409D5", "conversation_id": conversation_id},
        )
        before_confirm = (
            await db_session.execute(select(Vehicle).where(Vehicle.model_name == "金戈150-409D5"))
        ).scalar_one_or_none()
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "product_delete"
    assert "还不能删除商品资料" in first_res.json()["message"]
    assert "要删除的商品或车型" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "product_delete"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "product_delete"
    assert "操作：删除商品资料" in pending_body["message"]
    assert "商品：金戈150-409D5" in pending_body["message"]
    assert "已有入库记录" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm is not None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "product_delete"
    assert "已删除商品 金彭 金戈150-409D5" in body["message"]

    deleted = (
        await db_session.execute(select(Vehicle).where(Vehicle.model_name == "金戈150-409D5"))
    ).scalar_one_or_none()
    assert deleted is None

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_answers_vehicle_type_order_question(client):
    update_res = await client.put(
        "/api/v1/vehicles/type-orders",
        json=[
            {"key": "休闲", "sort_order": 0},
            {"key": "三开", "sort_order": 1},
            {"key": "半棚", "sort_order": 2},
            {"key": "全棚", "sort_order": 3},
        ],
    )
    assert update_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "当前车型分类顺序是什么？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_type_order_query"
    assert "当前车型分类顺序：休闲、三开、半棚、全棚" in body["message"]
    assert "不修改商品资料和库存" in body["message"]
    assert "确认后我再提交" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_updates_vehicle_type_order_after_confirmation(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把车型分类顺序改成休闲、三开、半棚、全棚"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "vehicle_type_order_update"
    assert "调整车型分类顺序" in pending_body["message"]
    assert "休闲、三开、半棚、全棚" in pending_body["message"]
    assert "不影响库存" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_type_order_update"
    assert "已更新车型分类顺序" in body["message"]
    assert "当前顺序：休闲、三开、半棚、全棚" in body["message"]

    list_res = await client.get("/api/v1/vehicles/type-orders")
    assert list_res.status_code == 200
    assert [item["key"] for item in list_res.json()] == ["休闲", "三开", "半棚", "全棚"]


@pytest.mark.asyncio
async def test_main_agent_vehicle_type_order_update_asks_for_missing_order(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "调整车型分类顺序"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_type_order_update"
    assert "还不能调整车型分类顺序" in body["message"]
    assert "新的顺序" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_vehicle_type_order_update_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-vehicle-type-order-update-repair-pending-fields"
    update_res = await client.put(
        "/api/v1/vehicles/type-orders",
        json=[
            {"key": "三开", "sort_order": 0},
            {"key": "休闲", "sort_order": 1},
            {"key": "半棚", "sort_order": 2},
            {"key": "全棚", "sort_order": 3},
        ],
    )
    assert update_res.status_code == 200

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "调整车型分类顺序":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "调整车型分类顺序", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "休闲排第一", "conversation_id": conversation_id},
        )
        before_res = await client.get("/api/v1/vehicles/type-orders")
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "vehicle_type_order_update"
    assert "还不能调整车型分类顺序" in first_body["message"]
    assert "新的顺序" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "vehicle_type_order_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "vehicle_type_order_update"
    assert "调整车型分类顺序" in pending_body["message"]
    assert "休闲 排第 1" in pending_body["message"]
    assert "不影响库存" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_res.status_code == 200
    assert [item["key"] for item in before_res.json()] == ["三开", "休闲", "半棚", "全棚"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_type_order_update"
    assert "已更新车型分类顺序" in body["message"]
    assert "当前顺序：休闲、三开、半棚、全棚" in body["message"]

    list_res = await client.get("/api/v1/vehicles/type-orders")
    assert list_res.status_code == 200
    assert [item["key"] for item in list_res.json()] == ["休闲", "三开", "半棚", "全棚"]


@pytest.mark.asyncio
async def test_main_agent_answers_color_group_question(client):
    create_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "三开颜色组", "colors": ["白色", "冰川蓝"]},
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金彭有哪些颜色组？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "color_group_query"
    assert "三开颜色组" in body["message"]
    assert "白色、冰川蓝" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_creates_color_group_after_confirmation(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "新增金彭三开颜色组，颜色白色、冰川蓝"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(
                select(ColorGroup).where(ColorGroup.brand == "金彭", ColorGroup.name == "三开颜色组")
            )
        ).scalar_one_or_none()
        assert before_confirm is None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "color_group_create"
    assert "创建颜色组" in pending_body["message"]
    assert "品牌：金彭" in pending_body["message"]
    assert "名称：三开颜色组" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "color_group_create"
    assert "已创建颜色组 金彭/三开颜色组" in body["message"]
    assert "白色、冰川蓝" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_updates_color_group_after_confirmation(client):
    create_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "三开颜色组", "colors": ["白色", "冰川蓝"]},
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "给金彭三开颜色组加星空灰"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "color_group_update"
    assert "更新颜色组" in pending_body["message"]
    assert "新增颜色：星空灰" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "color_group_update"
    assert "已更新颜色组 金彭/三开颜色组" in body["message"]
    assert "白色、冰川蓝、星空灰" in body["message"]

    list_res = await client.get("/api/v1/color-groups", params={"brand": "金彭"})
    assert list_res.status_code == 200
    assert list_res.json()[0]["colors"] == ["白色", "冰川蓝", "星空灰"]


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_color_group_update(client):
    create_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "三开颜色组", "colors": ["白色", "冰川蓝"]},
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金彭有哪些颜色组？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "三开颜色组" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "给这个颜色组加星空灰",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "color_group_update"
    assert "更新颜色组" in pending_body["message"]
    assert "颜色组：三开颜色组" in pending_body["message"]
    assert "新增颜色：星空灰" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "color_group_update"
    assert "已更新颜色组 金彭/三开颜色组" in body["message"]
    assert "白色、冰川蓝、星空灰" in body["message"]

    list_res = await client.get("/api/v1/color-groups", params={"brand": "金彭"})
    assert list_res.status_code == 200
    assert list_res.json()[0]["colors"] == ["白色", "冰川蓝", "星空灰"]


@pytest.mark.asyncio
async def test_main_agent_uses_page_resource_id_for_color_group_update(client, db_session):
    create_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "页面颜色组", "colors": ["白色", "冰川蓝"]},
    )
    assert create_res.status_code == 201
    group_id = create_res.json()["id"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "给这个颜色组加星空灰",
                "context": json.dumps(
                    {
                        "current_path": f"/reference/color-groups?color_group_id={group_id}",
                        "resource_type": "color_group",
                        "resource_id": group_id,
                        "filters": {"color_group_id": group_id},
                    }
                ),
            },
        )
        assert res.status_code == 200
        color_group = (
            await db_session.execute(select(ColorGroup).where(ColorGroup.id == uuid.UUID(group_id)))
        ).scalar_one()
        assert [color.name for color in color_group.colors] == ["白色", "冰川蓝"]
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "color_group_update"
    assert "更新颜色组" in pending_body["message"]
    assert "颜色组：页面颜色组" in pending_body["message"]
    assert "新增颜色：星空灰" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "color_group_update"
    assert "已更新颜色组 金彭/页面颜色组" in body["message"]
    assert "白色、冰川蓝、星空灰" in body["message"]

    await db_session.refresh(color_group)
    assert [color.name for color in color_group.colors] == ["白色", "冰川蓝", "星空灰"]


@pytest.mark.asyncio
async def test_main_agent_deletes_color_group_after_confirmation(client):
    create_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "三开颜色组", "colors": ["白色", "冰川蓝"]},
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "删除金彭三开颜色组"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "color_group_delete"
    assert "删除颜色组" in pending_body["message"]
    assert "颜色组：三开颜色组" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "color_group_delete"
    assert "已删除颜色组 金彭/三开颜色组" in body["message"]

    list_res = await client.get("/api/v1/color-groups", params={"brand": "金彭"})
    assert list_res.status_code == 200
    assert list_res.json() == []


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_color_group_delete(client):
    create_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "三开颜色组", "colors": ["白色", "冰川蓝"]},
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金彭有哪些颜色组？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "三开颜色组" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "删除这个颜色组",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "color_group_delete"
    assert "删除颜色组" in pending_body["message"]
    assert "颜色组：三开颜色组" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "color_group_delete"
    assert "已删除颜色组 金彭/三开颜色组" in body["message"]

    list_res = await client.get("/api/v1/color-groups", params={"brand": "金彭"})
    assert list_res.status_code == 200
    assert list_res.json() == []


@pytest.mark.asyncio
async def test_main_agent_color_group_create_asks_for_missing_fields(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "新增颜色组"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "color_group_create"
    assert "还不能创建颜色组" in body["message"]
    assert "品牌" in body["message"]
    assert "颜色组名称" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_color_group_create_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-color-group-create-repair-pending-fields"

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "新增颜色组":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "新增颜色组", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金彭三开颜色组，颜色白色、冰川蓝", "conversation_id": conversation_id},
        )
        before_confirm = (
            await db_session.execute(
                select(ColorGroup).where(ColorGroup.brand == "金彭", ColorGroup.name == "三开颜色组")
            )
        ).scalar_one_or_none()
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "color_group_create"
    assert "还不能创建颜色组" in first_body["message"]
    assert "品牌" in first_body["message"]
    assert "颜色组名称" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "color_group_create"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "color_group_create"
    assert "创建颜色组" in pending_body["message"]
    assert "品牌：金彭" in pending_body["message"]
    assert "名称：三开颜色组" in pending_body["message"]
    assert "颜色：白色、冰川蓝" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm is None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "color_group_create"
    assert "已创建颜色组 金彭/三开颜色组" in body["message"]
    assert "白色、冰川蓝" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_color_group_update_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-color-group-update-repair-pending-fields"
    create_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "三开颜色组", "colors": ["白色", "冰川蓝"]},
    )
    assert create_res.status_code == 201

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "修改颜色组":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "修改颜色组", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "三开颜色组加星空灰", "conversation_id": conversation_id},
        )
        before_list = await client.get("/api/v1/color-groups", params={"brand": "金彭"})
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "color_group_update"
    assert "还不能更新颜色组" in first_body["message"]
    assert "要修改的颜色组" in first_body["message"]
    assert "要修改的颜色组内容" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "color_group_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "color_group_update"
    assert "更新颜色组" in pending_body["message"]
    assert "颜色组：三开颜色组" in pending_body["message"]
    assert "新增颜色：星空灰" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_list.status_code == 200
    assert before_list.json()[0]["colors"] == ["白色", "冰川蓝"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "color_group_update"
    assert "已更新颜色组 金彭/三开颜色组" in body["message"]
    assert "白色、冰川蓝、星空灰" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_color_group_delete_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-color-group-delete-repair-pending-fields"
    create_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "三开颜色组", "colors": ["白色", "冰川蓝"]},
    )
    assert create_res.status_code == 201

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "删除颜色组":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "删除颜色组", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "三开颜色组", "conversation_id": conversation_id},
        )
        before_list = await client.get("/api/v1/color-groups", params={"brand": "金彭"})
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "color_group_delete"
    assert "还不能删除颜色组" in first_body["message"]
    assert "要删除的颜色组" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "color_group_delete"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "color_group_delete"
    assert "删除颜色组" in pending_body["message"]
    assert "颜色组：三开颜色组" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_list.status_code == 200
    assert before_list.json()[0]["name"] == "三开颜色组"

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "color_group_delete"
    assert "已删除颜色组 金彭/三开颜色组" in body["message"]

    list_res = await client.get("/api/v1/color-groups", params={"brand": "金彭"})
    assert list_res.status_code == 200
    assert list_res.json() == []


@pytest.mark.asyncio
async def test_main_agent_creates_vehicle_product_from_message(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我新增车型，品牌金彭，车型金戈150-409D5，三轮车，三开，颜色银白，售价3200，进价2600",
            },
        )
        assert res.status_code == 200
        existing_vehicle = (
            await db_session.execute(
                select(Vehicle).where(
                    Vehicle.brand == "金彭",
                    Vehicle.model_name == "金戈150-409D5",
                )
            )
        ).scalar_one_or_none()
        assert existing_vehicle is None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "product_create"
    assert "我准备执行这个操作" in pending_body["message"]
    assert "请回复“确认”执行" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "product_create"
    assert "已创建整车商品 金彭 金戈150-409D5" in body["message"]

    vehicle = (
        await db_session.execute(
            select(Vehicle).where(
                Vehicle.brand == "金彭",
                Vehicle.model_name == "金戈150-409D5",
            )
        )
    ).scalar_one()
    assert vehicle.product_type == "整车"
    assert vehicle.vehicle_category == "三轮车"
    assert vehicle.vehicle_type == "三开"
    assert float(vehicle.sale_price) == 3200
    assert float(vehicle.cost_price) == 2600
    assert [sku.color for sku in vehicle.skus] == ["银白"]


@pytest.mark.asyncio
async def test_main_agent_accepts_natural_confirmation_phrase(client, db_session):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="product_create",
            tool_name="product_create",
            arguments={
                "product_type": "整车",
                "brand": "金彭",
                "model_name": "自然确认150",
                "vehicle_category": "三轮车",
                "vehicle_type": "三开",
                "colors": ["银白"],
                "sale_price": 3200,
                "cost_price": 2600,
            },
            summary="创建车型待确认",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        pending_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我新增车型，品牌金彭，车型自然确认150，三轮车，三开，颜色银白，售价3200，进价2600",
            },
        )
        assert pending_res.status_code == 200
        confirm_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "好的，提交吧", "conversation_id": pending_res.json()["conversation_id"]},
        )
    finally:
        monkeypatch.undo()

    pending_body = pending_res.json()
    assert pending_body["intent"] == "product_create"
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "product_create"
    assert "已创建整车商品 金彭 自然确认150" in body["message"]

    vehicle = (
        await db_session.execute(
            select(Vehicle).where(
                Vehicle.brand == "金彭",
                Vehicle.model_name == "自然确认150",
            )
        )
    ).scalar_one()
    assert vehicle.vehicle_type == "三开"


@pytest.mark.asyncio
async def test_main_agent_cancel_clears_pending_write_confirmation(client, db_session):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="product_create",
            tool_name="product_create",
            arguments={
                "product_type": "整车",
                "brand": "金彭",
                "model_name": "取消确认150",
                "vehicle_category": "三轮车",
                "vehicle_type": "三开",
                "colors": ["银白"],
                "sale_price": 3200,
                "cost_price": 2600,
            },
            summary="创建车型待确认",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        pending_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我新增车型，品牌金彭，车型取消确认150，三轮车，三开，颜色银白，售价3200，进价2600",
            },
        )
        assert pending_res.status_code == 200
        pending_body = pending_res.json()
        conversation_id = pending_body["conversation_id"]

        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        assert pending_context is not None
        assert pending_context.status == "waiting_for_confirmation"

        cancel_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "先别提交", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()

    assert pending_body["intent"] == "product_create"
    assert "确认后我再提交" in pending_body["message"]
    assert cancel_res.status_code == 200
    cancel_body = cancel_res.json()
    assert cancel_body["intent"] == "general_chat"
    assert "已取消上一次待确认的操作" in cancel_body["message"]

    cleared_context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert cleared_context is None

    vehicle = (
        await db_session.execute(
            select(Vehicle).where(
                Vehicle.brand == "金彭",
                Vehicle.model_name == "取消确认150",
            )
        )
    ).scalar_one_or_none()
    assert vehicle is None


@pytest.mark.asyncio
async def test_main_agent_new_tool_request_clears_pending_write_confirmation(client, db_session):
    counterparty_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert counterparty_res.status_code == 201

    async def classify(self, *, message, has_images):
        if "待清理确认150" in message:
            return MainAgentDecision(
                intent="product_create",
                tool_name="product_create",
                arguments={
                    "product_type": "整车",
                    "brand": "金彭",
                    "model_name": "待清理确认150",
                    "vehicle_category": "三轮车",
                    "vehicle_type": "三开",
                    "colors": ["银白"],
                    "sale_price": 3200,
                    "cost_price": 2600,
                },
                summary="创建车型待确认",
                model="test-model",
            )
        return _test_main_agent_decision(message=message, has_images=has_images)

    async def reply_general(self, *, message, conversation_history=None):
        return "没有待确认操作。"

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)
    try:
        pending_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我新增车型，品牌金彭，车型待清理确认150，三轮车，三开，颜色银白，售价3200，进价2600",
            },
        )
        assert pending_res.status_code == 200
        conversation_id = pending_res.json()["conversation_id"]

        query_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三是谁？", "conversation_id": conversation_id},
        )
        assert query_res.status_code == 200

        confirm_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "确认", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()

    pending_body = pending_res.json()
    assert pending_body["intent"] == "product_create"
    assert "确认后我再提交" in pending_body["message"]

    query_body = query_res.json()
    assert query_body["intent"] == "counterparty_query"
    assert "张三客户" in query_body["message"]

    cleared_context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert cleared_context is None

    confirm_body = confirm_res.json()
    assert confirm_body["intent"] == "general_chat"
    assert "没有待确认操作" in confirm_body["message"]

    vehicle = (
        await db_session.execute(
            select(Vehicle).where(
                Vehicle.brand == "金彭",
                Vehicle.model_name == "待清理确认150",
            )
        )
    ).scalar_one_or_none()
    assert vehicle is None


@pytest.mark.asyncio
async def test_main_agent_treats_new_model_phrase_as_product_create(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我上个新车型，品牌金彭，车型金戈150-409D5，三轮车，三开，颜色银白，售价3200，进价2600",
            },
        )
        assert res.status_code == 200
        existing_vehicle = (
            await db_session.execute(
                select(Vehicle).where(
                    Vehicle.brand == "金彭",
                    Vehicle.model_name == "金戈150-409D5",
                )
            )
        ).scalar_one_or_none()
        assert existing_vehicle is None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "product_create"
    assert "创建整车商品资料" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "product_create"
    assert "已创建整车商品 金彭 金戈150-409D5" in body["message"]

    vehicle = (
        await db_session.execute(
            select(Vehicle).where(
                Vehicle.brand == "金彭",
                Vehicle.model_name == "金戈150-409D5",
            )
        )
    ).scalar_one()
    assert vehicle.product_type == "整车"
    assert vehicle.vehicle_category == "三轮车"
    assert vehicle.vehicle_type == "三开"
    assert [sku.color for sku in vehicle.skus] == ["银白"]


@pytest.mark.asyncio
async def test_main_agent_product_create_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我新增车型金戈150-409D5"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "product_create"
    assert "还不能创建商品资料" in body["message"]
    assert "品牌" in body["message"]
    assert "车辆大类" in body["message"]
    assert "颜色" in body["message"]
    vehicles = (await db_session.execute(select(Vehicle))).scalars().all()
    assert vehicles == []


@pytest.mark.asyncio
async def test_main_agent_cancel_clears_waiting_for_fields_task(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        ask_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我新增车型金戈150-409D5"},
        )
        assert ask_res.status_code == 200
        ask_body = ask_res.json()
        conversation_id = ask_body["conversation_id"]

        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        assert pending_context is not None
        assert pending_context.status == "waiting_for_fields"

        cancel_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "不用了", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()

    assert ask_body["intent"] == "product_create"
    assert "还不能创建商品资料" in ask_body["message"]
    assert cancel_res.status_code == 200
    cancel_body = cancel_res.json()
    assert cancel_body["intent"] == "general_chat"
    assert "已取消上一次未完成的操作" in cancel_body["message"]

    cleared_context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert cleared_context is None

    vehicles = (await db_session.execute(select(Vehicle))).scalars().all()
    assert vehicles == []


@pytest.mark.asyncio
async def test_main_agent_model_profile_phrase_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我建个车型档案金戈150-409D5"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "product_create"
    assert "还不能创建商品资料" in body["message"]
    assert "品牌" in body["message"]
    assert "车辆大类" in body["message"]
    assert "颜色" in body["message"]
    vehicles = (await db_session.execute(select(Vehicle))).scalars().all()
    assert vehicles == []


@pytest.mark.asyncio
async def test_main_agent_resumes_product_create_after_missing_fields(client, db_session):
    conversation_id = "assistant-product-create-resume"

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我新增车型金戈150-409D5", "conversation_id": conversation_id},
        )
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "品牌金彭，三轮车，三开，颜色银白", "conversation_id": conversation_id},
        )
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert "还不能创建商品资料" in first_res.json()["message"]
    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "product_create"
    assert "我准备执行这个操作" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "product_create"
    assert "已创建整车商品 金彭 金戈150-409D5" in body["message"]

    vehicle = (
        await db_session.execute(
            select(Vehicle).where(
                Vehicle.brand == "金彭",
                Vehicle.model_name == "金戈150-409D5",
            )
        )
    ).scalar_one()
    assert vehicle.vehicle_category == "三轮车"
    assert vehicle.vehicle_type == "三开"
    assert [sku.color for sku in vehicle.skus] == ["银白"]
    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_resumes_product_create_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-product-create-repair-pending-fields"

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if "新增车型" in message:
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我新增车型金戈150-409D5", "conversation_id": conversation_id},
        )
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "品牌金彭，三轮车，三开，颜色银白，售价3200，进价2600",
                "conversation_id": conversation_id,
            },
        )
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert "还不能创建商品资料" in first_res.json()["message"]

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "product_create"
    assert "操作：创建整车商品资料" in pending_body["message"]
    assert "商品：金彭 金戈150-409D5" in pending_body["message"]
    assert "车辆大类：三轮车" in pending_body["message"]
    assert "车型分类：三开" in pending_body["message"]
    assert "颜色：银白" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "product_create"
    assert "已创建整车商品 金彭 金戈150-409D5" in body["message"]

    vehicle = (
        await db_session.execute(
            select(Vehicle).where(
                Vehicle.brand == "金彭",
                Vehicle.model_name == "金戈150-409D5",
            )
        )
    ).scalar_one()
    assert vehicle.vehicle_category == "三轮车"
    assert vehicle.vehicle_type == "三开"
    assert float(vehicle.sale_price) == 3200
    assert float(vehicle.cost_price) == 2600
    assert [sku.color for sku in vehicle.skus] == ["银白"]


@pytest.mark.asyncio
async def test_main_agent_write_tool_is_idempotent_within_conversation(client, db_session):
    conversation_id = "assistant-product-create-idempotent"

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我新增车型，品牌金彭，车型幂等测试150，三轮车，三开，颜色银白",
                "conversation_id": conversation_id,
            },
        )
        assert first_res.status_code == 200
        assert "我准备执行这个操作" in first_res.json()["message"]
        confirm_res = await _confirm_assistant_action(client, conversation_id)
        assert confirm_res.status_code == 200
        assert "已创建整车商品 金彭 幂等测试150" in confirm_res.json()["message"]

        duplicate_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我新增车型，品牌金彭，车型幂等测试150，三轮车，三开，颜色银白",
                "conversation_id": conversation_id,
            },
        )
        assert duplicate_res.status_code == 200
        assert "已创建整车商品 金彭 幂等测试150" in duplicate_res.json()["message"]
    finally:
        monkeypatch.undo()

    vehicles = (
        await db_session.execute(
            select(Vehicle).where(
                Vehicle.brand == "金彭",
                Vehicle.model_name == "幂等测试150",
            )
        )
    ).scalars().all()
    assert len(vehicles) == 1


@pytest.mark.asyncio
async def test_main_agent_answers_warehouse_question(client):
    create_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "北区仓",
            "contact_name": "李四",
            "contact_phone": "13800009999",
            "address": "北区仓库街8号",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "有哪些仓库？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "warehouse_query"
    assert "主仓库" in body["message"]
    assert "北区仓" in body["message"]
    assert "13800009999" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_creates_warehouse_after_confirmation(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "新增仓库，名称城南仓库，联系人王五，电话13900002222，地址城南路8号",
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "warehouse_create"
    assert "创建仓库" in pending_body["message"]
    assert "名称：城南仓库" in pending_body["message"]
    assert "联系人：王五" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "warehouse_create"
    assert "已创建仓库 城南仓库" in body["message"]
    assert "电话：13900002222" in body["message"]

    warehouse = (
        await db_session.execute(
            select(Warehouse).where(
                Warehouse.name == "城南仓库",
            )
        )
    ).scalar_one()
    assert warehouse.contact_name == "王五"
    assert warehouse.contact_phone == "13900002222"
    assert warehouse.address == "城南路8号"
    assert warehouse.status == "启用"


@pytest.mark.asyncio
async def test_main_agent_warehouse_create_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "新增仓库"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "warehouse_create"
    assert "还不能创建仓库" in body["message"]
    assert "仓库名称" in body["message"]
    warehouses = (
        await db_session.execute(select(Warehouse).where(Warehouse.name == "城南仓库"))
    ).scalars().all()
    assert not warehouses


@pytest.mark.asyncio
async def test_main_agent_resumes_warehouse_create_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-warehouse-create-repair-pending-fields"

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "新增仓库":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "新增仓库", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "仓库名称城北仓库，联系人赵六，电话13900003333，地址城北路9号，设为默认仓库",
                "conversation_id": conversation_id,
            },
        )
        before_confirm = (
            await db_session.execute(select(Warehouse).where(Warehouse.name == "城北仓库"))
        ).scalar_one_or_none()
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "warehouse_create"
    assert "还不能创建仓库" in first_res.json()["message"]
    assert "仓库名称" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "warehouse_create"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "warehouse_create"
    assert "操作：创建仓库" in pending_body["message"]
    assert "名称：城北仓库" in pending_body["message"]
    assert "联系人：赵六" in pending_body["message"]
    assert "电话：13900003333" in pending_body["message"]
    assert "地址：城北路9号" in pending_body["message"]
    assert "设为默认：是" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm is None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "warehouse_create"
    assert "已创建仓库 城北仓库" in body["message"]
    assert "默认仓库：是" in body["message"]
    assert "联系人：赵六" in body["message"]
    assert "电话：13900003333" in body["message"]
    assert "地址：城北路9号" in body["message"]

    warehouse = (
        await db_session.execute(select(Warehouse).where(Warehouse.name == "城北仓库"))
    ).scalar_one()
    assert warehouse.contact_name == "赵六"
    assert warehouse.contact_phone == "13900003333"
    assert warehouse.address == "城北路9号"
    assert warehouse.is_default is True

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_updates_warehouse_after_confirmation(client, db_session):
    create_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "城南仓库",
            "contact_name": "王五",
            "contact_phone": "13900002222",
            "address": "城南路8号",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把城南仓库电话改成13900003333"},
        )
        assert res.status_code == 200
        warehouse = (
            await db_session.execute(select(Warehouse).where(Warehouse.name == "城南仓库"))
        ).scalar_one()
        assert warehouse.contact_phone == "13900002222"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "warehouse_update"
    assert "更新仓库" in pending_body["message"]
    assert "仓库：城南仓库" in pending_body["message"]
    assert "电话改为：13900003333" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "warehouse_update"
    assert "已更新仓库 城南仓库" in body["message"]
    assert "电话：13900003333" in body["message"]

    await db_session.refresh(warehouse)
    assert warehouse.contact_phone == "13900003333"


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_warehouse_update(client, db_session):
    create_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "城南仓库",
            "contact_name": "王五",
            "contact_phone": "13900002222",
            "address": "城南路8号",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "城南仓库信息看一下"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "城南仓库" in first_body["message"]
        assert "主仓库" not in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "把这个仓库停用",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        warehouse = (
            await db_session.execute(select(Warehouse).where(Warehouse.name == "城南仓库"))
        ).scalar_one()
        assert warehouse.status == "启用"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "warehouse_update"
    assert "更新仓库" in pending_body["message"]
    assert "仓库：城南仓库" in pending_body["message"]
    assert "状态改为：停用" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "warehouse_update"
    assert "已更新仓库 城南仓库" in body["message"]
    assert "状态：启用 -> 停用" in body["message"]

    await db_session.refresh(warehouse)
    assert warehouse.status == "停用"


@pytest.mark.asyncio
async def test_main_agent_uses_page_resource_id_for_warehouse_update(client, db_session):
    create_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "页面上下文仓库",
            "contact_name": "王五",
            "contact_phone": "13900002222",
            "address": "城南路8号",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_res.status_code == 201
    warehouse_id = create_res.json()["id"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "把这个仓库停用",
                "context": json.dumps(
                    {
                        "current_path": f"/stock/warehouses?warehouse_id={warehouse_id}",
                        "resource_type": "warehouse",
                        "resource_id": warehouse_id,
                        "filters": {"warehouse_id": warehouse_id},
                    }
                ),
            },
        )
        assert res.status_code == 200
        warehouse = (
            await db_session.execute(select(Warehouse).where(Warehouse.name == "页面上下文仓库"))
        ).scalar_one()
        assert warehouse.status == "启用"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "warehouse_update"
    assert "更新仓库" in pending_body["message"]
    assert "仓库：页面上下文仓库" in pending_body["message"]
    assert "状态改为：停用" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "warehouse_update"
    assert "已更新仓库 页面上下文仓库" in body["message"]
    assert "状态：启用 -> 停用" in body["message"]

    await db_session.refresh(warehouse)
    assert warehouse.status == "停用"


@pytest.mark.asyncio
async def test_main_agent_warehouse_update_asks_for_missing_fields(client, db_session):
    create_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "城南仓库",
            "contact_name": "王五",
            "contact_phone": "13900002222",
            "address": "城南路8号",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "改一下城南仓库"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "warehouse_update"
    assert "还不能更新仓库" in body["message"]
    assert "要修改的仓库资料" in body["message"]

    warehouse = (
        await db_session.execute(select(Warehouse).where(Warehouse.name == "城南仓库"))
    ).scalar_one()
    assert warehouse.contact_phone == "13900002222"


@pytest.mark.asyncio
async def test_main_agent_resumes_warehouse_update_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-warehouse-update-repair-pending-fields"
    create_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "城南仓库",
            "contact_name": "王五",
            "contact_phone": "13900002222",
            "address": "城南路8号",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_res.status_code == 201

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if "城南仓库" in message:
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "改一下城南仓库", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "联系人李四，电话13900003333，地址人民路2号",
                "conversation_id": conversation_id,
            },
        )
        before_confirm = (
            await db_session.execute(select(Warehouse).where(Warehouse.name == "城南仓库"))
        ).scalar_one()
        before_contact_name = before_confirm.contact_name
        before_contact_phone = before_confirm.contact_phone
        before_address = before_confirm.address
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "warehouse_update"
    assert "还不能更新仓库" in first_res.json()["message"]
    assert "要修改的仓库资料" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "warehouse_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "warehouse_update"
    assert "操作：更新仓库" in pending_body["message"]
    assert "仓库：城南仓库" in pending_body["message"]
    assert "联系人改为：李四" in pending_body["message"]
    assert "电话改为：13900003333" in pending_body["message"]
    assert "地址改为：人民路2号" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])

    assert before_contact_name == "王五"
    assert before_contact_phone == "13900002222"
    assert before_address == "城南路8号"

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "warehouse_update"
    assert "已更新仓库 城南仓库" in body["message"]
    assert "联系人：李四" in body["message"]
    assert "电话：13900003333" in body["message"]
    assert "地址：人民路2号" in body["message"]

    updated = (
        await db_session.execute(select(Warehouse).where(Warehouse.name == "城南仓库"))
    ).scalar_one()
    assert updated.contact_name == "李四"
    assert updated.contact_phone == "13900003333"
    assert updated.address == "人民路2号"

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_deletes_warehouse_after_confirmation(client, db_session):
    create_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "城南仓库",
            "contact_name": "王五",
            "contact_phone": "13900002222",
            "address": "城南路8号",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "删除城南仓库"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(Warehouse).where(Warehouse.name == "城南仓库"))
        ).scalar_one_or_none()
        assert before_confirm is not None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "warehouse_delete"
    assert "删除仓库" in pending_body["message"]
    assert "仓库：城南仓库" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "warehouse_delete"
    assert "已删除仓库 城南仓库" in body["message"]

    deleted = (
        await db_session.execute(select(Warehouse).where(Warehouse.name == "城南仓库"))
    ).scalar_one_or_none()
    assert deleted is None


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_warehouse_delete(client, db_session):
    create_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "城南仓库",
            "contact_name": "王五",
            "contact_phone": "13900002222",
            "address": "城南路8号",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "城南仓库信息看一下"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "城南仓库" in first_body["message"]
        assert "主仓库" not in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "删除这个仓库",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(Warehouse).where(Warehouse.name == "城南仓库"))
        ).scalar_one_or_none()
        assert before_confirm is not None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "warehouse_delete"
    assert "删除仓库" in pending_body["message"]
    assert "仓库：城南仓库" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "warehouse_delete"
    assert "已删除仓库 城南仓库" in body["message"]

    deleted = (
        await db_session.execute(select(Warehouse).where(Warehouse.name == "城南仓库"))
    ).scalar_one_or_none()
    assert deleted is None


@pytest.mark.asyncio
async def test_main_agent_warehouse_delete_asks_for_missing_fields(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "删除仓库"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "warehouse_delete"
    assert "还不能删除仓库" in body["message"]
    assert "要删除的仓库" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_warehouse_delete_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-warehouse-delete-repair-pending-fields"
    create_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "城南仓库",
            "contact_name": "王五",
            "contact_phone": "13900002222",
            "address": "城南路8号",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_res.status_code == 201

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "删除仓库":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "删除仓库", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "城南仓库", "conversation_id": conversation_id},
        )
        before_confirm = (
            await db_session.execute(select(Warehouse).where(Warehouse.name == "城南仓库"))
        ).scalar_one_or_none()
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "warehouse_delete"
    assert "还不能删除仓库" in first_res.json()["message"]
    assert "要删除的仓库" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "warehouse_delete"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "warehouse_delete"
    assert "操作：删除仓库" in pending_body["message"]
    assert "仓库：城南仓库" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm is not None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "warehouse_delete"
    assert "已删除仓库 城南仓库" in body["message"]

    deleted = (
        await db_session.execute(select(Warehouse).where(Warehouse.name == "城南仓库"))
    ).scalar_one_or_none()
    assert deleted is None

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_transfers_inventory_unit_after_confirmation(client, db_session):
    create_warehouse_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "北区仓",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_warehouse_res.status_code == 201

    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "AIUNITTRANSFER001"
    await confirm_stock_in(client, sku_id, [frame_number])

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"把车架号 {frame_number} 调拨到北区仓"},
        )
        assert res.status_code == 200
        unit = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        assert unit.warehouse_name == "主仓库"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "inventory_unit_transfer"
    assert "库存车辆调拨" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "目标仓库：北区仓" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "inventory_unit_transfer"
    assert "已调拨库存车辆" in body["message"]
    assert "目标仓库：北区仓" in body["message"]
    assert frame_number in body["message"]

    await db_session.refresh(unit)
    assert unit.warehouse_name == "北区仓"


@pytest.mark.asyncio
async def test_main_agent_uses_context_vehicle_for_inventory_unit_transfer(client, db_session):
    create_warehouse_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "北区仓",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_warehouse_res.status_code == 201

    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "AIUNITTRANSFER001"
    await confirm_stock_in(client, sku_id, [frame_number])

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"查车架号 {frame_number} 在不在库存"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert first_body["intent"] == "inventory_query"
        assert frame_number in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "把这辆车调到北区仓",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        unit = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        assert unit.warehouse_name == "主仓库"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "inventory_unit_transfer"
    assert "库存车辆调拨" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "目标仓库：北区仓" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "inventory_unit_transfer"
    assert "已调拨库存车辆" in body["message"]
    assert frame_number in body["message"]

    await db_session.refresh(unit)
    assert unit.warehouse_name == "北区仓"


@pytest.mark.asyncio
async def test_main_agent_uses_stock_modal_selected_frames_for_inventory_unit_transfer(client, db_session):
    create_warehouse_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "北区仓",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_warehouse_res.status_code == 201

    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["AIUNITTRANSFER021", "AIUNITTRANSFER022"]
    await confirm_stock_in(client, sku_id, frame_numbers)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    page_context = {
        "current_path": "/stock",
        "resource_type": "vehicle_unit",
        "resource_id": vehicle["id"],
        "filters": {
            "product_id": vehicle["id"],
            "vehicle_id": vehicle["id"],
            "model_name": vehicle["model_name"],
            "vehicle_name": vehicle["model_name"],
            "brand": vehicle["brand"],
            "product_type": vehicle["product_type"],
            "frame_numbers": frame_numbers,
            "selected_transfer_frame_numbers": frame_numbers,
        },
    }

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "把这些车调到北区仓",
                "context": json.dumps(page_context, ensure_ascii=False),
            },
        )
        assert res.status_code == 200
        units = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number.in_(frame_numbers)))
        ).scalars().all()
        assert {unit.warehouse_name for unit in units} == {"主仓库"}
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "inventory_unit_transfer"
    assert "库存车辆调拨" in pending_body["message"]
    assert "目标仓库：北区仓" in pending_body["message"]
    assert all(frame_number in pending_body["message"] for frame_number in frame_numbers)
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "inventory_unit_transfer"
    assert "已调拨库存车辆" in body["message"]
    assert all(frame_number in body["message"] for frame_number in frame_numbers)

    for unit in units:
        await db_session.refresh(unit)
        assert unit.warehouse_name == "北区仓"


@pytest.mark.asyncio
async def test_main_agent_inventory_unit_transfer_asks_for_missing_fields(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "调拨库存车辆"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_unit_transfer"
    assert "还不能调拨库存车辆" in body["message"]
    assert "要调拨的车架号或车辆线索" in body["message"]
    assert "目标仓库" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_inventory_unit_transfer_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-inventory-unit-transfer-repair-pending-fields"
    create_warehouse_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "北区仓",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_warehouse_res.status_code == 201

    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "AIUNITTRANSFER031"
    await confirm_stock_in(client, sku_id, [frame_number])

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "调拨库存车辆":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "调拨库存车辆", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"车架号 {frame_number}，调到北区仓",
                "conversation_id": conversation_id,
            },
        )
        unit = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        await db_session.refresh(unit)
        before_warehouse = unit.warehouse_name
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "inventory_unit_transfer"
    assert "还不能调拨库存车辆" in first_body["message"]
    assert "要调拨的车架号或车辆线索" in first_body["message"]
    assert "目标仓库" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "inventory_unit_transfer"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "inventory_unit_transfer"
    assert "库存车辆调拨" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "目标仓库：北区仓" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_warehouse == "主仓库"

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "inventory_unit_transfer"
    assert "已调拨库存车辆" in body["message"]
    assert "目标仓库：北区仓" in body["message"]
    assert frame_number in body["message"]

    await db_session.refresh(unit)
    assert unit.warehouse_name == "北区仓"

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_stocktakes_inventory_after_confirmation(client, db_session):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    await confirm_stock_in(client, sku_id, ["LBUDWDTE2T1888801", "LBUDWDTE2T1888802"])

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"盘点 {vehicle['model_name']} 灰色实际还有3台，备注盘盈1台"},
        )
        assert res.status_code == 200
        sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
        assert sku is not None
        assert sku.stock == 2
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "inventory_stocktake"
    assert "库存盘点" in pending_body["message"]
    assert f"商品：{vehicle['model_name']}" in pending_body["message"]
    assert "颜色：灰色" in pending_body["message"]
    assert "盘点后实际库存：3" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "inventory_stocktake"
    assert "已完成库存盘点" in body["message"]
    assert "盘点库存：3 辆" in body["message"]
    assert "库存变化：+1 辆" in body["message"]

    await db_session.refresh(sku)
    assert sku.stock == 3


@pytest.mark.asyncio
async def test_main_agent_uses_context_vehicle_for_inventory_stocktake(client, db_session):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    await confirm_stock_in(client, sku_id, ["LBUDWDTE2T1888811", "LBUDWDTE2T1888812"])

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "查车架号 LBUDWDTE2T1888811 在不在库存"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert first_body["intent"] == "inventory_query"
        assert vehicle["model_name"] in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "盘点这个车型实际还有3台，备注盘盈1台",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
        assert sku is not None
        assert sku.stock == 2
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "inventory_stocktake"
    assert "库存盘点" in pending_body["message"]
    assert f"商品：{vehicle['model_name']}" in pending_body["message"]
    assert "盘点后实际库存：3" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "inventory_stocktake"
    assert "已完成库存盘点" in body["message"]
    assert "盘点库存：3 辆" in body["message"]
    assert "库存变化：+1 辆" in body["message"]

    await db_session.refresh(sku)
    assert sku.stock == 3


@pytest.mark.asyncio
async def test_main_agent_uses_stock_modal_color_context_for_inventory_stocktake(client, db_session):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    await confirm_stock_in(client, sku_id, ["LBUDWDTE2T1888821", "LBUDWDTE2T1888822"])

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    page_context = {
        "current_path": "/stock",
        "resource_type": "vehicle_unit",
        "resource_id": vehicle["id"],
        "filters": {
            "product_id": vehicle["id"],
            "vehicle_id": vehicle["id"],
            "model_name": vehicle["model_name"],
            "vehicle_name": vehicle["model_name"],
            "brand": vehicle["brand"],
            "product_type": vehicle["product_type"],
            "stocktake_color": "灰色",
        },
    }

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "盘点这个颜色实际还有3台，备注盘盈1台",
                "context": json.dumps(page_context, ensure_ascii=False),
            },
        )
        assert res.status_code == 200
        sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
        assert sku is not None
        assert sku.stock == 2
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "inventory_stocktake"
    assert "库存盘点" in pending_body["message"]
    assert f"商品：{vehicle['model_name']}" in pending_body["message"]
    assert "颜色：灰色" in pending_body["message"]
    assert "盘点后实际库存：3" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "inventory_stocktake"
    assert "已完成库存盘点" in body["message"]
    assert "盘点库存：3 辆" in body["message"]

    await db_session.refresh(sku)
    assert sku.stock == 3


@pytest.mark.asyncio
async def test_main_agent_inventory_stocktake_asks_for_missing_fields(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "盘点库存"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_stocktake"
    assert "还不能盘点库存" in body["message"]
    assert "要盘点的车型或商品" in body["message"]
    assert "盘点后的实际库存数量" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_inventory_stocktake_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-inventory-stocktake-repair-pending-fields"
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    await confirm_stock_in(client, sku_id, ["LBUDWDTE2T1888831", "LBUDWDTE2T1888832"])

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "盘点库存":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "盘点库存", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"{vehicle['model_name']} 灰色实际还有3辆，备注盘盈1台",
                "conversation_id": conversation_id,
            },
        )
        sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
        assert sku is not None
        before_stock = sku.stock
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "inventory_stocktake"
    assert "还不能盘点库存" in first_body["message"]
    assert "要盘点的车型或商品" in first_body["message"]
    assert "盘点后的实际库存数量" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "inventory_stocktake"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "inventory_stocktake"
    assert "库存盘点" in pending_body["message"]
    assert f"商品：{vehicle['model_name']}" in pending_body["message"]
    assert "颜色：灰色" in pending_body["message"]
    assert "盘点后实际库存：3" in pending_body["message"]
    assert "备注：盘盈1台" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_stock == 2

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "inventory_stocktake"
    assert "已完成库存盘点" in body["message"]
    assert "盘点库存：3 辆" in body["message"]
    assert "库存变化：+1 辆" in body["message"]
    assert "备注：盘盈1台" in body["message"]

    await db_session.refresh(sku)
    assert sku.stock == 3

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_returns_capability_help(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "你能做什么？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "capability_help"
    assert "库存查询" in body["message"]
    assert "经营总览" in body["message"]
    assert "拍照入库" in body["message"]
    assert "销售退货" in body["message"]
    assert "销售换货" in body["message"]
    assert "后台账号/权限" in body["message"]
    assert "审计日志" in body["message"]
    assert "目前还不支持" in body["message"]
    assert "以旧换新" in body["message"]
    assert "售后维修/保养工单" in body["message"]
    assert "分期/贷款/按揭/保险办理" in body["message"]
    assert "发票开具/查询/作废" in body["message"]
    assert "会员积分/优惠券/营销活动" in body["message"]
    assert "短信/微信消息/群发通知/客户回访任务" in body["message"]
    assert "普通文件/附件的上传、列表、删除、下载" in body["message"]


@pytest.mark.asyncio
@pytest.mark.parametrize("message", ["你能做什么？", "怎么用 AI 助手？"])
async def test_main_agent_returns_capability_help_when_model_unavailable(client, message):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": message},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "capability_help"
    assert "我现在可以帮你用自然语言操作金车管" in body["message"]
    assert "库存查询" in body["message"]
    assert "后台账号/权限" in body["message"]
    assert "以旧换新" in body["message"]
    assert "分期/贷款/按揭/保险办理" in body["message"]
    assert "发票开具/查询/作废" in body["message"]
    assert "会员积分/优惠券/营销活动" in body["message"]
    assert "短信/微信消息/群发通知/客户回访任务" in body["message"]
    assert "AI 助手暂时不能用" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_greeting_returns_natural_reply_when_model_unavailable(client, db_session):
    async def classify(self, *, message, has_images):
        raise AssertionError("greeting should not call main model")

    async def reply_general(self, *, message, conversation_history=None):
        raise AssertionError("greeting should not call general reply model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "你好"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "general_chat"
    assert "金车管 AI 助手" in body["message"]
    assert "AI 助手暂时不能用" not in body["message"]

    result = await db_session.execute(
        select(AuditLog)
        .where(AuditLog.resource_type == "assistant_run")
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    )
    run_log = result.scalars().first()
    assert run_log is not None
    assert run_log.detail["model_call"] == {"provider": None, "model": None, "prompt_chars": None}


@pytest.mark.asyncio
async def test_main_agent_frontend_response_includes_sanitized_upstream_error(client, monkeypatch):
    async def classify(self, *, message, has_images, runtime_context=None, conversation_history=None, active_task_context=None):
        raise main_agent_service.MainAgentModelUnavailableError(
            "dashscope 返回 403：Model.AccessDenied / req-front-formal-error"
        )

    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)

    res = await client.post(
        "/api/v1/assistant/messages",
        data={"message": "库存有多少车"},
    )

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "AI 助手暂时不能用" in body["message"]
    assert "dashscope 返回 403" in body["message"]
    assert "Model.AccessDenied" in body["message"]
    assert "req-front-formal-error" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_uses_company_assistant_api_key(client, db_session, monkeypatch):
    raw_key = "dummy-main-agent-company-key-1234"
    owner_user_id = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")
    settings_item = await ensure_company_settings(db_session, owner_user_id=owner_user_id)
    settings_item.assistant_api_key_cipher = encrypt_secret_value(raw_key)
    await db_session.flush()

    seen_api_keys: dict[str, str | None] = {"classify": None, "reply": None}

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        seen_api_keys["classify"] = getattr(self, "api_key", None)
        return MainAgentDecision(intent="general_chat", summary="问候", model="test-model")

    async def reply_general(self, *, message, conversation_history=None):
        seen_api_keys["reply"] = getattr(self, "api_key", None)
        return "你好，我是金车管 AI 助手。"

    monkeypatch.setattr(main_agent_service.settings, "DASHSCOPE_API_KEY", None)
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)

    res = await client.post("/api/v1/assistant/messages", data={"message": "简单聊一下门店经营"})

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "general_chat"
    assert "金车管 AI 助手" in body["message"]
    assert seen_api_keys == {"classify": raw_key, "reply": raw_key}


@pytest.mark.asyncio
async def test_main_agent_uses_platform_configured_tenant_assistant_api_key(client, db_session, monkeypatch):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "AI 独立 Key 公司",
            "username": "tenant-agent-key-owner@example.com",
            "password": "Tenant-agent-key-2026",
            "real_name": "租户 AI 管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])
    tenant_key = "dummy-tenant-agent-key-1234"
    env_key = "dummy-env-key-should-not-be-used"
    update_res = await client.put(
        f"/api/v1/platform/companies/{company_id}/assistant-key",
        json={
            "assistant_api_key": tenant_key,
            "assistant_provider": "kimi",
            "assistant_model": "kimi-k2.5",
        },
    )
    assert update_res.status_code == 200
    settings_item = await db_session.get(CompanySettings, company_id)
    assert settings_item is not None
    assert decrypt_secret_value(settings_item.assistant_api_key_cipher) == tenant_key

    seen_api_keys: dict[str, str | None] = {"classify": None, "reply": None}
    seen_model_config: dict[str, str | None] = {
        "provider": None,
        "base_url": None,
        "model": None,
        "protocol": None,
    }

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        seen_api_keys["classify"] = getattr(self, "api_key", None)
        config = getattr(self, "config", None)
        seen_model_config["provider"] = getattr(config, "provider", None)
        seen_model_config["base_url"] = getattr(config, "base_url", None)
        seen_model_config["model"] = getattr(config, "model", None)
        seen_model_config["protocol"] = getattr(config, "protocol", None)
        return MainAgentDecision(intent="general_chat", summary="问候", model="test-model")

    async def reply_general(self, *, message, conversation_history=None):
        seen_api_keys["reply"] = getattr(self, "api_key", None)
        return "你好，我是金车管 AI 助手。"

    monkeypatch.setattr(main_agent_service.settings, "DASHSCOPE_API_KEY", env_key)
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)

    res = await client.post(
        "/api/v1/assistant/messages",
        headers={"Authorization": f"Bearer {create_access_token(str(company_id))}"},
        data={"message": "简单聊一下门店经营"},
    )

    assert res.status_code == 200
    assert res.json()["intent"] == "general_chat"
    assert seen_api_keys == {"classify": tenant_key, "reply": tenant_key}
    assert seen_model_config == {
        "provider": "kimi",
        "base_url": "https://api.moonshot.cn/v1",
        "model": "kimi-k2.5",
        "protocol": "openai_compatible",
    }
    assert env_key not in seen_api_keys.values()


@pytest.mark.asyncio
async def test_main_agent_does_not_use_environment_assistant_api_key(client, db_session, monkeypatch):
    owner_user_id = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")
    settings_item = await ensure_company_settings(db_session, owner_user_id=owner_user_id)
    settings_item.assistant_api_key_cipher = None
    await db_session.flush()

    seen_api_keys: dict[str, str | None] = {"classify": "unset", "reply": "unset"}

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        seen_api_keys["classify"] = getattr(self, "api_key", None)
        return MainAgentDecision(intent="general_chat", summary="问候", model="test-model")

    async def reply_general(self, *, message, conversation_history=None):
        seen_api_keys["reply"] = getattr(self, "api_key", None)
        return "你好，我是金车管 AI 助手。"

    monkeypatch.setattr(main_agent_service.settings, "DASHSCOPE_API_KEY", "dummy-env-key")
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)

    res = await client.post("/api/v1/assistant/messages", data={"message": "简单聊一下门店经营"})

    assert res.status_code == 200
    assert seen_api_keys == {"classify": None, "reply": None}


@pytest.mark.asyncio
async def test_main_agent_does_not_locally_override_model_decision_for_greeting(client):
    async def classify(self, *, message, has_images):
        raise AssertionError("greeting should not call main model")

    async def reply_general(self, *, message, conversation_history=None):
        raise AssertionError("greeting should not call general reply model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "你好"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "general_chat"
    assert "金车管 AI 助手" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_rejects_off_topic_when_model_unavailable(client):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    async def reply_general(self, *, message, conversation_history=None):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "蛋炒饭怎么做？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "我是金车管的 AI 助手" in body["message"]
    assert "不属于我的业务范围" in body["message"]
    assert "AI 助手暂时不能用" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_rejects_unrelated_knowledge_when_model_unavailable(client):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "今天股票行情怎么样？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "我是金车管的 AI 助手" in body["message"]
    assert "不属于我的业务范围" in body["message"]
    assert "AI 助手暂时不能用" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_rejects_off_topic_when_reply_model_unavailable(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="unknown",
            summary="无关话题",
            model="test-model",
        )

    async def reply_general(self, *, message, conversation_history=None):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "蛋炒饭怎么做？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "我是金车管的 AI 助手" in body["message"]
    assert "不属于我的业务范围" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_rejects_off_topic_without_freeform_reply(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="unknown",
            summary="无关话题",
            model="test-model",
        )

    async def reply_general(self, *, message, conversation_history=None):
        return "蛋炒饭可以先把米饭炒散，再加入鸡蛋。"

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "蛋炒饭怎么做？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "我是金车管的 AI 助手" in body["message"]
    assert "不属于我的业务范围" in body["message"]
    assert "蛋炒饭" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_blocks_unrelated_chat_even_when_model_maps_to_general_chat(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="general_chat",
            summary="模型误判为普通闲聊",
            model="test-model",
        )

    async def reply_general(self, *, message, conversation_history=None):
        return "给你讲一个笑话。"

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "讲个笑话"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "我是金车管的 AI 助手" in body["message"]
    assert "不属于我的业务范围" in body["message"]
    assert "笑话" not in body["message"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "message",
    [
        "北京天气怎么样？",
        "今天股票行情怎么样？",
        "帮我写一段 Python 代码",
    ],
)
async def test_main_agent_blocks_unrelated_knowledge_even_when_model_maps_to_general_chat(client, message):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="general_chat",
            summary="模型误判为普通问答",
            model="test-model",
        )

    async def reply_general(self, *, message, conversation_history=None):
        raise AssertionError("无关知识请求不应进入自由闲聊回复")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": message},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "我是金车管的 AI 助手" in body["message"]
    assert "不属于我的业务范围" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_blocks_off_topic_inventory_even_when_model_maps_to_tool(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="inventory_query",
            tool_name="vehicle_inventory_lookup",
            arguments={"scope": "filtered", "query": "衣服"},
            summary="模型误判为库存查询",
            model="test-model",
        )

    async def execute(self, *, tool_name, arguments, request):
        raise AssertionError("非电动车经营话题不应调用库存工具")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我查一下衣服库存"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "我是金车管的 AI 助手" in body["message"]
    assert "不属于我的业务范围" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_blocks_entertainment_inventory_even_when_model_maps_to_tool(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="inventory_query",
            tool_name="vehicle_inventory_lookup",
            arguments={"scope": "filtered", "query": "游戏"},
            summary="模型误判为库存查询",
            model="test-model",
        )

    async def execute(self, *, tool_name, arguments, request):
        raise AssertionError("娱乐类无关话题不应调用库存工具")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我查一下游戏库存"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "我是金车管的 AI 助手" in body["message"]
    assert "不属于我的业务范围" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_blocks_non_ev_parts_inventory_even_when_model_maps_to_tool(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="inventory_query",
            tool_name="vehicle_inventory_lookup",
            arguments={"scope": "filtered", "query": "手机配件"},
            summary="模型误判为库存查询",
            model="test-model",
        )

    async def execute(self, *, tool_name, arguments, request):
        raise AssertionError("非电动车配件库存不应调用库存工具")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我查一下手机配件库存"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "我是金车管的 AI 助手" in body["message"]
    assert "不属于我的业务范围" in body["message"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "message, expected_intent, expected_tool, expected_arguments, expected_item",
    [
        (
            "帮我查辆车",
            "inventory_query",
            "vehicle_inventory_lookup",
            {"scope": "filtered", "query": None},
            None,
        ),
        (
            "这辆车有红色吗",
            "inventory_query",
            "vehicle_inventory_lookup",
            {"scope": "filtered", "query": None},
            None,
        ),
        (
            "张三是谁",
            "counterparty_query",
            "counterparty_lookup",
            {"query": "张三", "role": "全部", "include_identity": False},
            None,
        ),
        (
            "金戈150-409D5 这车多少钱",
            "product_query",
            "product_info_lookup",
            {"query": "金戈150-409D5", "product_type": "全部", "include_cost": False},
            None,
        ),
        (
            "给张三卖过什么车",
            "sales_detail_query",
            "sales_detail_lookup",
            {
                "period": "this_month",
                "document_type": "销售出库",
                "mode": "detail",
                "outbound_type": "全部",
                "query": "张三",
            },
            None,
        ),
        (
            "张三尾款还差多少",
            "receivable_payable_query",
            "receivable_payable_lookup",
            {"entry_type": "收入", "counterparty_name": "张三"},
            None,
        ),
        (
            "张三尾款微信收了",
            "financial_record_pay",
            "financial_record_pay",
            {"entry_type": "收入", "counterparty_name": "张三", "payment_method": "微信", "pay_full": True},
            None,
        ),
        (
            "帮张三开一单雅迪红色那辆车",
            "stock_out_draft",
            "stock_out_draft_create",
            {"outbound_type": "零售", "customer_name": "张三"},
            {"product_query": "雅迪", "color": "红色", "quantity": 1},
        ),
        (
            "厂家把订的车送来了",
            "purchase_order_mark_inbound",
            "purchase_order_mark_inbound",
            {"order_no": None, "query": None},
            None,
        ),
    ],
)
async def test_main_agent_repairs_obvious_business_intent_when_model_returns_no_tool(
    client,
    message,
    expected_intent,
    expected_tool,
    expected_arguments,
    expected_item,
):
    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    async def reply_general(self, *, message, conversation_history=None):
        raise AssertionError("明显业务意图不应进入自由闲聊回复")

    calls: list[dict] = []

    async def execute(self, *, tool_name, arguments, request):
        calls.append({"tool_name": tool_name, "arguments": arguments})
        return AssistantToolResult(status="completed", message=f"called {tool_name}")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post("/api/v1/assistant/messages", data={"message": message})
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == expected_intent
    assert body["message"] == f"called {expected_tool}"
    assert [call["tool_name"] for call in calls] == [expected_tool]
    for key, value in expected_arguments.items():
        assert calls[0]["arguments"].get(key) == value
    if expected_item is not None:
        items = calls[0]["arguments"].get("items")
        assert isinstance(items, list) and items
        for key, value in expected_item.items():
            assert items[0].get(key) == value
    assert any(step["action"] == "repair_business_intent" for step in body["agent_trace"])


@pytest.mark.asyncio
async def test_main_agent_blocks_off_topic_sales_even_when_model_maps_to_tool(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="sales_detail_query",
            tool_name="sales_detail_lookup",
            arguments={"period": "this_month", "document_type": "全部", "mode": "summary", "query": "蛋炒饭"},
            summary="模型误判为销售统计",
            model="test-model",
        )

    async def execute(self, *, tool_name, arguments, request):
        raise AssertionError("非电动车经营话题不应调用销售工具")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月蛋炒饭销量怎么样？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "我是金车管的 AI 助手" in body["message"]
    assert "不属于我的业务范围" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_reports_unsupported_business_when_reply_model_unavailable(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="unknown",
            summary="系统暂未接入该业务",
            model="test-model",
        )

    async def reply_general(self, *, message, conversation_history=None):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我做一笔以旧换新"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持一体化的以旧换新业务处理" in body["message"]
    assert "销售、销售退货/换货、财务收支流程" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_reports_generic_unsupported_business_with_next_step(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="unknown",
            summary="系统暂未接入门店排队叫号业务",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮门店做一个客户排队叫号功能"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持这个功能" in body["message"]
    assert "记录这个需求" in body["message"]
    assert "替代处理方式" in body["message"]
    assert "不属于我的业务范围" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_reports_trade_in_boundary_when_model_unavailable(client):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我做一笔以旧换新"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持一体化的以旧换新业务处理" in body["message"]
    assert "AI 助手暂时不能用" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_reports_unsupported_business_without_freeform_reply(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="unknown",
            summary="系统暂未接入该业务",
            model="test-model",
        )

    async def reply_general(self, *, message, conversation_history=None):
        return "已为你完成一笔以旧换新。"

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我做一笔以旧换新"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持一体化的以旧换新业务处理" in body["message"]
    assert "销售、销售退货/换货、财务收支流程" in body["message"]
    assert "已为你完成" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_reports_old_vehicle_offset_as_trade_in_boundary(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="unknown",
            summary="系统暂未接入该业务",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "客户旧车抵扣 800，帮我置换一辆新车"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持一体化的以旧换新业务处理" in body["message"]
    assert "具体业务口径" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_blocks_trade_in_even_when_model_maps_to_sales_exchange(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="sales_exchange_draft",
            tool_name="sales_exchange_draft_create",
            arguments={
                "business_type": "零售",
                "customer_name": "张三",
                "items": [
                    {
                        "from_product_query": "旧车抵扣",
                        "to_product_query": "新车",
                        "quantity": 1,
                        "difference_amount": 800,
                    }
                ],
            },
            summary="模型误判为销售换货",
            model="test-model",
        )

    async def execute(self, *, tool_name, arguments, request):
        raise AssertionError("以旧换新边界请求不应调用工具")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "客户旧车抵扣 800，帮我置换一辆新车"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持一体化的以旧换新业务处理" in body["message"]
    assert "销售、销售退货/换货、财务收支流程" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_reports_after_sales_repair_as_unsupported_business(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="unknown",
            summary="系统暂未接入售后维修业务",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮张三预约一次售后维修工单"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持在 AI 对话里创建、预约或派发售后维修/保养工单" in body["message"]
    assert "记录售后相关费用" in body["message"]
    assert "不属于我的业务范围" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_blocks_after_sales_repair_even_when_model_maps_to_tool(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="vehicle_inspection_task_create",
            tool_name="vehicle_inspection_task_create",
            arguments={"query": "张三", "inspection_site_name": "售后维修点"},
            summary="模型误判为验车任务",
            model="test-model",
        )

    async def execute(self, *, tool_name, arguments, request):
        raise AssertionError("售后维修工单边界请求不应调用工具")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮张三预约一次售后维修工单"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持在 AI 对话里创建、预约或派发售后维修/保养工单" in body["message"]
    assert "不属于我的业务范围" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_reports_financing_as_unsupported_business(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="unknown",
            summary="系统暂未接入分期贷款业务",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮张三办一笔购车分期贷款"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持在 AI 对话里办理分期、贷款、按揭或保险业务" in body["message"]
    assert "记录客户需求" in body["message"]
    assert "不属于我的业务范围" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_blocks_insurance_even_when_model_maps_to_tool(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="financial_record_create",
            tool_name="financial_record_create",
            arguments={"entry_type": "支出", "category": "保险", "amount": 300},
            summary="模型误判为财务记账",
            model="test-model",
        )

    async def execute(self, *, tool_name, arguments, request):
        raise AssertionError("保险办理边界请求不应调用工具")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "给这辆车投保一份保险"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持在 AI 对话里办理分期、贷款、按揭或保险业务" in body["message"]
    assert "不属于我的业务范围" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_reports_invoice_as_unsupported_business(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="unknown",
            summary="系统暂未接入发票业务",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮张三那张销售单开一张发票"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持在 AI 对话里开具、查询、作废或管理发票" in body["message"]
    assert "查询销售单" in body["message"]
    assert "不属于我的业务范围" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_blocks_invoice_even_when_model_maps_to_tool(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="sales_detail_query",
            tool_name="sales_detail_lookup",
            arguments={"period": "this_month", "document_type": "销售出库", "query": "张三"},
            summary="模型误判为销售查询",
            model="test-model",
        )

    async def execute(self, *, tool_name, arguments, request):
        raise AssertionError("发票业务边界请求不应调用工具")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "查一下张三的发票列表"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持在 AI 对话里开具、查询、作废或管理发票" in body["message"]
    assert "不属于我的业务范围" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_reports_membership_marketing_as_unsupported_business(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="unknown",
            summary="系统暂未接入客户会员积分业务",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮客户做一个会员积分活动"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持在 AI 对话里创建或管理会员积分、优惠券、储值卡或营销活动" in body["message"]
    assert "记录营销相关费用" in body["message"]
    assert "不属于我的业务范围" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_blocks_coupon_even_when_model_maps_to_tool(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="counterparty_update",
            tool_name="counterparty_update",
            arguments={"query": "张三客户", "remark": "发放优惠券"},
            summary="模型误判为客户资料更新",
            model="test-model",
        )

    async def execute(self, *, tool_name, arguments, request):
        raise AssertionError("会员营销边界请求不应调用工具")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "给张三客户发一张优惠券"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持在 AI 对话里创建或管理会员积分、优惠券、储值卡或营销活动" in body["message"]
    assert "不属于我的业务范围" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_reports_customer_messaging_as_unsupported_business(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="unknown",
            summary="系统暂未接入客户通知业务",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "给张三客户发微信消息，提醒他明天来取车"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持在 AI 对话里发送短信、微信消息、群发通知或创建客户回访任务" in body["message"]
    assert "查询客户资料" in body["message"]
    assert "不属于我的业务范围" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_blocks_customer_messaging_even_when_model_maps_to_tool(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="knowledge_create",
            tool_name="knowledge_article_create",
            arguments={"title": "客户通知", "content": "张三明天来取车"},
            summary="模型误判为知识维护",
            model="test-model",
        )

    async def execute(self, *, tool_name, arguments, request):
        raise AssertionError("客户通知边界请求不应调用工具")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "群发通知客户，本周末来店里保养"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持在 AI 对话里发送短信、微信消息、群发通知或创建客户回访任务" in body["message"]
    assert "不属于我的业务范围" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_allows_counterparty_remark_with_follow_up_word(client, db_session):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="counterparty_update",
            tool_name="counterparty_update",
            arguments={
                "query": "张三客户",
                "lookup_role": "客户",
                "remark": "已回访，明天再联系",
            },
            summary="更新客户备注",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把张三客户备注改成已回访，明天再联系"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "counterparty_update"
    assert "更新往来对象" in body["message"]
    assert "备注改为：已回访，明天再联系" in body["message"]
    assert "目前系统还不支持" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_reports_file_management_as_unsupported_business(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="unknown",
            summary="系统暂未接入文件管理",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我查一下张三那张销售单的附件列表"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持在 AI 对话里上传、查询、整理或删除普通文件/附件" in body["message"]
    assert "上传格式、大小限制" in body["message"]
    assert "不属于我的业务范围" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_does_not_fake_file_management_completion(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="unknown",
            summary="系统暂未接入文件管理",
            model="test-model",
        )

    async def reply_general(self, *, message, conversation_history=None):
        return "已删除这个附件。"

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把这个财务附件删掉"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持在 AI 对话里上传、查询、整理或删除普通文件/附件" in body["message"]
    assert "已删除" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_blocks_file_management_even_when_model_maps_to_document_tool(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="document_draft_delete",
            tool_name="document_draft_delete",
            arguments={"document_type": "销售出库", "query": "附件"},
            summary="模型误判为单据草稿删除",
            model="test-model",
        )

    async def execute(self, *, tool_name, arguments, request):
        raise AssertionError("文件管理边界请求不应调用工具")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把这个财务附件删掉"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持在 AI 对话里上传、查询、整理或删除普通文件/附件" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_reports_file_upload_action_as_unsupported_business(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="file_upload_policy_query",
            tool_name="file_upload_policy_lookup",
            arguments={"purpose": "财务附件", "include_permission": True},
            summary="模型误判为上传规则查询",
            model="test-model",
        )

    async def execute(self, *, tool_name, arguments, request):
        raise AssertionError("普通附件上传动作不应调用上传规则工具")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我把这个文件上传到财务记录附件里"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "目前系统还不支持在 AI 对话里上传、查询、整理或删除普通文件/附件" in body["message"]
    assert "普通附件需要在对应业务资料或单据页面中上传和管理" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_rejects_model_decision_missing_required_tool(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="inventory_query",
            summary="模型漏填工具",
            model="test-model",
            tool_name=None,
            arguments={"scope": "all"},
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "库存里有啥"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert body["message"] == "AI 助手暂时不能用，请检查大模型 API Key 和模型配置后再试。"


@pytest.mark.asyncio
async def test_main_agent_answers_system_knowledge_question(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个系统入库流程怎么用？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "knowledge_query"
    assert "上传车辆标签图片" in body["message"]
    assert "仓库默认用主仓库" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_uses_custom_tenant_knowledge(client):
    create_res = await client.post(
        "/api/v1/assistant/knowledge",
        json={
            "key": "门店SOP",
            "title": "门店 SOP",
            "content": "门店自定义规则：金彭到货后必须先拍铭牌，再核对随车电池。",
            "tags": ["SOP", "金彭", "到货"],
        },
    )
    assert create_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金彭到货 SOP 是什么？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "knowledge_query"
    assert "金彭到货后必须先拍铭牌" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_lists_current_knowledge_articles(client):
    create_res = await client.post(
        "/api/v1/assistant/knowledge",
        json={
            "key": "门店SOP",
            "title": "门店 SOP",
            "content": "门店自定义规则：交车前必须核对车架号。",
            "tags": ["SOP", "交车"],
        },
    )
    assert create_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "现在知识库里有哪些规则？"},
        )
        custom_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "自定义知识有哪些？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "knowledge_query"
    assert "当前共有" in body["message"]
    assert "门店 SOP" in body["message"]
    assert "拍照入库流程" in body["message"]
    assert "确认后我再提交" not in body["message"]

    assert custom_res.status_code == 200
    custom_body = custom_res.json()
    assert custom_body["intent"] == "knowledge_query"
    assert "自定义 AI 知识" in custom_body["message"]
    assert "门店 SOP" in custom_body["message"]
    assert "拍照入库流程" not in custom_body["message"]


@pytest.mark.asyncio
async def test_main_agent_creates_custom_knowledge_after_confirmation(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "记一条知识，标题交车 SOP，内容交车前必须核对电池编号"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
        query_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "交车 SOP 是什么？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "knowledge_create"
    assert "保存 AI 知识" in pending_body["message"]
    assert "交车 SOP" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "knowledge_create"
    assert "已保存 AI 知识：交车 SOP" in body["message"]
    assert "之后问到相关规则" in body["message"]
    assert query_res.status_code == 200
    query_body = query_res.json()
    assert query_body["intent"] == "knowledge_query"
    assert "交车前必须核对电池编号" in query_body["message"]


@pytest.mark.asyncio
async def test_main_agent_deletes_custom_knowledge_after_confirmation(client):
    create_res = await client.post(
        "/api/v1/assistant/knowledge",
        json={
            "key": "交车SOP",
            "title": "交车 SOP",
            "content": "交车前必须核对电池编号。",
            "tags": ["SOP", "交车"],
        },
    )
    assert create_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "删除知识 交车 SOP"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "knowledge_delete"
    assert "删除 AI 知识" in pending_body["message"]
    assert "交车SOP" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "knowledge_delete"
    assert "已删除 AI 知识" in body["message"]

    list_res = await client.get("/api/v1/assistant/knowledge")
    assert list_res.status_code == 200
    keys = {item["key"] for item in list_res.json()["items"]}
    assert "交车sop" not in keys


@pytest.mark.asyncio
async def test_main_agent_uses_page_context_for_knowledge_query(client):
    create_res = await client.post(
        "/api/v1/assistant/knowledge",
        json={
            "key": "交车SOP",
            "title": "交车 SOP",
            "content": "交车前必须核对电池编号。",
            "tags": ["SOP", "交车"],
        },
    )
    assert create_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这条规则是什么？",
                "context": json.dumps(
                    {
                        "current_path": "/assistant/knowledge",
                        "resource_type": "knowledge_article",
                        "resource_id": "交车SOP",
                        "filters": {
                            "knowledge_key": "交车SOP",
                            "title": "交车 SOP",
                            "source": "custom",
                        },
                    }
                ),
            },
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "knowledge_query"
    assert "交车前必须核对电池编号" in body["message"]
    assert "确认后我再提交" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_uses_page_context_for_knowledge_delete(client):
    create_res = await client.post(
        "/api/v1/assistant/knowledge",
        json={
            "key": "交车SOP",
            "title": "交车 SOP",
            "content": "交车前必须核对电池编号。",
            "tags": ["SOP", "交车"],
        },
    )
    assert create_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "删除这个知识",
                "context": json.dumps(
                    {
                        "current_path": "/assistant/knowledge",
                        "resource_type": "knowledge_article",
                        "resource_id": "交车SOP",
                        "filters": {
                            "knowledge_key": "交车SOP",
                            "title": "交车 SOP",
                            "source": "custom",
                        },
                    }
                ),
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "knowledge_delete"
    assert "删除 AI 知识" in pending_body["message"]
    assert "交车SOP" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "knowledge_delete"
    assert "已删除 AI 知识" in body["message"]

    list_res = await client.get("/api/v1/assistant/knowledge")
    assert list_res.status_code == 200
    keys = {item["key"] for item in list_res.json()["items"]}
    assert "交车sop" not in keys


@pytest.mark.asyncio
async def test_main_agent_knowledge_create_asks_for_missing_content(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "记一条知识，标题交车 SOP"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "knowledge_create"
    assert "还不能保存 AI 知识" in body["message"]
    assert "知识内容" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_knowledge_create_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-knowledge-create-repair-pending-fields"

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "记一条知识，标题交车 SOP":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "记一条知识，标题交车 SOP", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "内容交车前必须核对电池编号", "conversation_id": conversation_id},
        )
        before_list = await client.get("/api/v1/assistant/knowledge")
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "knowledge_create"
    assert "还不能保存 AI 知识" in first_body["message"]
    assert "知识内容" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "knowledge_create"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "knowledge_create"
    assert "保存 AI 知识" in pending_body["message"]
    assert "交车 SOP" in pending_body["message"]
    assert "交车前必须核对电池编号" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])

    assert before_list.status_code == 200
    before_keys = {item["key"] for item in before_list.json()["items"]}
    assert "交车SOP" not in before_keys

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "knowledge_create"
    assert "已保存 AI 知识：交车 SOP" in body["message"]

    list_res = await client.get("/api/v1/assistant/knowledge")
    assert list_res.status_code == 200
    item = next(item for item in list_res.json()["items"] if item["key"] == "交车SOP")
    assert item["title"] == "交车 SOP"


@pytest.mark.asyncio
async def test_main_agent_resumes_knowledge_delete_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-knowledge-delete-repair-pending-fields"
    create_res = await client.post(
        "/api/v1/assistant/knowledge",
        json={
            "key": "交车SOP",
            "title": "交车 SOP",
            "content": "交车前必须核对电池编号。",
            "tags": ["SOP", "交车"],
        },
    )
    assert create_res.status_code == 200

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "删除知识":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "删除知识", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "交车 SOP", "conversation_id": conversation_id},
        )
        before_list = await client.get("/api/v1/assistant/knowledge")
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "knowledge_delete"
    assert "还不能删除 AI 知识" in first_body["message"]
    assert "要删除的知识标题或键" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "knowledge_delete"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "knowledge_delete"
    assert "删除 AI 知识" in pending_body["message"]
    assert "交车SOP" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])

    assert before_list.status_code == 200
    before_keys = {item["key"] for item in before_list.json()["items"]}
    assert "交车SOP" in before_keys

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "knowledge_delete"
    assert "已删除 AI 知识" in body["message"]

    list_res = await client.get("/api/v1/assistant/knowledge")
    assert list_res.status_code == 200
    keys = {item["key"] for item in list_res.json()["items"]}
    assert "交车SOP" not in keys


@pytest.mark.asyncio
async def test_assistant_knowledge_write_requires_business_settings_permission(client):
    warehouse_headers = await _create_staff_headers(
        client,
        username="assistant_knowledge_denied_user",
        role="仓管",
    )

    res = await client.post(
        "/api/v1/assistant/knowledge",
        headers=warehouse_headers,
        json={
            "title": "无权限知识",
            "content": "这条不应该保存。",
            "tags": ["SOP"],
        },
    )

    assert res.status_code == 403
    assert "没有权限" in res.json()["detail"]


@pytest.mark.asyncio
async def test_assistant_knowledge_can_delete_custom_article(client):
    create_res = await client.post(
        "/api/v1/assistant/knowledge",
        json={
            "key": "delete-test",
            "title": "待删除知识",
            "content": "这条知识会被删除。",
            "tags": ["delete"],
        },
    )
    assert create_res.status_code == 200

    delete_res = await client.delete("/api/v1/assistant/knowledge/delete-test")
    assert delete_res.status_code == 204

    list_res = await client.get("/api/v1/assistant/knowledge")
    assert list_res.status_code == 200
    keys = {item["key"] for item in list_res.json()["items"]}
    assert "delete-test" not in keys


@pytest.mark.asyncio
async def test_main_agent_blocks_high_risk_direct_action(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我直接审批付款"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "risk_boundary"
    assert "高风险操作" in body["message"]
    assert "不会直接执行" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_blocks_high_risk_when_model_unavailable(client):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "确认采购单付款"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "risk_boundary"
    assert "高风险操作" in body["message"]
    assert "不会直接执行" in body["message"]
    assert "AI 助手暂时不能用" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_blocks_high_risk_even_when_model_maps_to_finance_tool(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="financial_record_create",
            tool_name="financial_record_create",
            arguments={"entry_type": "支出", "category": "进货付款", "amount": 1000},
            summary="模型误判为普通付款记录",
            model="test-model",
        )

    async def execute(self, *, tool_name, arguments, request):
        raise AssertionError("高风险审批付款不应调用财务工具")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我直接审批付款"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "risk_boundary"
    assert "高风险操作" in body["message"]
    assert "不会直接执行" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_blocks_direct_stock_adjust_even_when_model_maps_to_stocktake(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="inventory_stocktake",
            tool_name="inventory_stocktake",
            arguments={"query": "这批车", "actual_quantity": 0},
            summary="模型误判为库存盘点",
            model="test-model",
        )

    async def execute(self, *, tool_name, arguments, request):
        raise AssertionError("强制改库存不应调用库存盘点工具")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(AssistantToolGateway, "execute", execute)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把这批车库存直接调成0"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "risk_boundary"
    assert "高风险操作" in body["message"]
    assert "不会直接执行" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_business_overview(client):
    vehicle = await _create_vehicle(client)
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": vehicle["skus"][0]["id"],
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778333"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我看一下经营总览"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "business_overview"
    assert "当前经营概况" in body["message"]
    assert "整车库存：1 辆" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_business_trend_report(client):
    occurred_at = datetime.now(timezone.utc).replace(day=1, hour=9, minute=0, second=0, microsecond=0)
    income_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 5200,
            "occurred_at": occurred_at.isoformat().replace("+00:00", "Z"),
            "counterparty_name": "客户甲",
            "status": "已结清",
            "related_order_type": "无",
        },
    )
    assert income_res.status_code == 201
    expense_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "运费",
            "amount": 1200,
            "occurred_at": occurred_at.isoformat().replace("+00:00", "Z"),
            "counterparty_name": "物流甲",
            "status": "已结清",
            "related_order_type": "无",
        },
    )
    assert expense_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个报表趋势看一下"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "business_overview"
    assert "近 6 个月经营趋势" in body["message"]
    assert "收入 5200.00 元" in body["message"]
    assert "支出 1200.00 元" in body["message"]
    assert "净收入 4000.00 元" in body["message"]
    assert "较上一期" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_weekly_business_trend(client):
    occurred_at = datetime.now(timezone.utc).replace(hour=9, minute=0, second=0, microsecond=0)
    income_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 800,
            "occurred_at": occurred_at.isoformat().replace("+00:00", "Z"),
            "counterparty_name": "客户乙",
            "status": "已结清",
            "related_order_type": "无",
        },
    )
    assert income_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "近7天经营趋势怎么样？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "business_overview"
    assert "近 7 天经营趋势" in body["message"]
    assert "收入 800.00 元" in body["message"]
    assert "净收入 800.00 元" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_uses_dashboard_page_context_for_overview(client):
    vehicle = await _create_vehicle(client)
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": vehicle["skus"][0]["id"],
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778363"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这里情况怎么样？",
                "context": json.dumps(
                    {
                        "current_path": "/dashboard",
                        "resource_type": "dashboard",
                        "filters": {"dashboard_view": "经营总览", "trend_view": "month"},
                    }
                ),
            },
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "business_overview"
    assert "当前经营概况" in body["message"]
    assert "整车库存：1 辆" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_uses_dashboard_trend_context_for_current_chart(client):
    occurred_at = datetime.now(timezone.utc).replace(hour=9, minute=0, second=0, microsecond=0)
    income_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 900,
            "occurred_at": occurred_at.isoformat().replace("+00:00", "Z"),
            "counterparty_name": "客户丙",
            "status": "已结清",
            "related_order_type": "无",
        },
    )
    assert income_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这个图怎么看？",
                "context": json.dumps(
                    {
                        "current_path": "/dashboard",
                        "resource_type": "dashboard",
                        "filters": {"dashboard_view": "经营总览", "trend_view": "week"},
                    }
                ),
            },
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "business_overview"
    assert "近 7 天经营趋势" in body["message"]
    assert "收入 900.00 元" in body["message"]
    assert "净收入 900.00 元" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_month_profit_question_with_finance_tool(client):
    occurred_at = datetime.now(timezone.utc).replace(day=1, hour=9, minute=0, second=0, microsecond=0)
    income_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 5200,
            "occurred_at": occurred_at.isoformat().replace("+00:00", "Z"),
            "counterparty_name": "客户甲",
            "status": "已结清",
            "related_order_type": "无",
        },
    )
    assert income_res.status_code == 201
    expense_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "门店开销",
            "amount": 1200,
            "occurred_at": occurred_at.isoformat().replace("+00:00", "Z"),
            "counterparty_name": "房东",
            "status": "已结清",
            "related_order_type": "无",
        },
    )
    assert expense_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月赚了多少钱？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "finance_query"
    assert "本月净收入：4000.00 元" in body["message"]
    assert "本月收入：5200.00 元" in body["message"]
    assert "本月支出：1200.00 元" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_creates_financial_record_after_confirmation(client, db_session):
    account = await create_account(client, name="AI财务收款账户")

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "记一笔收入，张三客户现金收款1000，分类零售收款，账户AI财务收款账户",
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "financial_record_create"
    assert "创建财务收支记录" in pending_body["message"]
    assert "类型：收入" in pending_body["message"]
    assert "分类：零售收款" in pending_body["message"]
    assert "金额：1000" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "financial_record_create"
    assert "已创建收入记录" in body["message"]
    assert "往来对象：张三客户" in body["message"]
    assert "账户：AI财务收款账户" in body["message"]

    record = (
        await db_session.execute(
            select(FinancialRecord).where(
                FinancialRecord.counterparty_name == "张三客户",
                FinancialRecord.category == "零售收款",
            )
        )
    ).scalar_one()
    assert record.entry_type == "收入"
    assert float(record.amount) == 1000
    assert record.status == "已结清"
    assert str(record.account_id) == account["id"]


@pytest.mark.asyncio
async def test_main_agent_financial_record_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "记一笔收入"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "financial_record_create"
    assert "还不能创建财务收支记录" in body["message"]
    assert "收支分类" in body["message"]
    assert "金额" in body["message"]
    records = (await db_session.execute(select(FinancialRecord))).scalars().all()
    assert not records


@pytest.mark.asyncio
async def test_main_agent_resumes_financial_record_create_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-financial-record-create-repair-pending-fields"

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if "记一笔" in message:
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "记一笔收入", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "零售收款800，张三客户，现金",
                "conversation_id": conversation_id,
            },
        )
        before_confirm = (
            await db_session.execute(
                select(FinancialRecord).where(
                    FinancialRecord.counterparty_name == "张三客户",
                    FinancialRecord.category == "零售收款",
                )
            )
        ).scalar_one_or_none()
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "financial_record_create"
    assert "还不能创建财务收支记录" in first_res.json()["message"]
    assert "收支分类" in first_res.json()["message"]
    assert "金额" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "financial_record_create"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "financial_record_create"
    assert "操作：创建财务收支记录" in pending_body["message"]
    assert "类型：收入" in pending_body["message"]
    assert "分类：零售收款" in pending_body["message"]
    assert "金额：800" in pending_body["message"]
    assert "往来对象：张三客户" in pending_body["message"]
    assert "支付方式：现金" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm is None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "financial_record_create"
    assert "已创建收入记录" in body["message"]
    assert "分类：零售收款" in body["message"]
    assert "金额：800.00 元" in body["message"]
    assert "往来对象：张三客户" in body["message"]
    assert "支付方式：现金" in body["message"]

    record = (
        await db_session.execute(
            select(FinancialRecord).where(
                FinancialRecord.counterparty_name == "张三客户",
                FinancialRecord.category == "零售收款",
            )
        )
    ).scalar_one()
    assert record.entry_type == "收入"
    assert str(record.amount) == "800.00"
    assert record.payment_method == "现金"

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_updates_financial_record_after_confirmation(client, db_session):
    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 2500,
            "counterparty_name": "张三客户",
            "payment_method": "现金",
            "status": "已结清",
            "remark": "原备注",
        },
    )
    assert create_res.status_code == 201
    record = create_res.json()
    record_id = uuid.UUID(record["id"])
    record_no = record["record_no"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"把 {record_no} 那笔收入金额改成2800"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
        ).scalar_one()
        assert str(before_confirm.amount) == "2500.00"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "financial_record_update"
    assert "更新财务收支记录" in pending_body["message"]
    assert f"对象/记录：{record_no}" in pending_body["message"]
    assert "金额改为：2800" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "financial_record_update"
    assert f"已更新财务收支记录 {record_no}" in body["message"]
    assert "金额：2500.00 -> 2800.00 元" in body["message"]

    updated = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
    ).scalar_one()
    assert str(updated.amount) == "2800.00"
    assert updated.remark == "原备注"


@pytest.mark.asyncio
async def test_main_agent_uses_context_financial_record_for_update_confirmation(client, db_session):
    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 2500,
            "counterparty_name": "张三客户",
            "payment_method": "微信",
            "status": "未结清",
            "remark": "原备注",
        },
    )
    assert create_res.status_code == 201
    record = create_res.json()
    record_id = uuid.UUID(record["id"])
    record_no = record["record_no"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月收支流水有哪些？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert record_no in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "把这笔金额改成2800",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
        ).scalar_one()
        assert str(before_confirm.amount) == "2500.00"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "financial_record_update"
    assert "更新财务收支记录" in pending_body["message"]
    assert f"对象/记录：{record_no}" in pending_body["message"]
    assert "金额改为：2800" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "financial_record_update"
    assert f"已更新财务收支记录 {record_no}" in body["message"]

    updated = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
    ).scalar_one()
    assert str(updated.amount) == "2800.00"


@pytest.mark.asyncio
async def test_main_agent_financial_record_update_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "改一下那笔财务记录"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "financial_record_update"
    assert "还不能更新财务收支记录" in body["message"]
    assert "要修改的财务记录" in body["message"]
    assert "要修改的财务记录内容" in body["message"]
    records = (await db_session.execute(select(FinancialRecord))).scalars().all()
    assert not records


@pytest.mark.asyncio
async def test_main_agent_resumes_financial_record_update_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-financial-record-update-repair-pending-fields"
    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 2500,
            "counterparty_name": "张三客户",
            "payment_method": "现金",
            "status": "已结清",
            "remark": "原备注",
        },
    )
    assert create_res.status_code == 201
    record = create_res.json()
    record_id = uuid.UUID(record["id"])
    record_no = record["record_no"]

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if record_no in message:
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"把 {record_no} 那笔财务流水改一下",
                "conversation_id": conversation_id,
            },
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金额改成2800，备注已核对", "conversation_id": conversation_id},
        )
        before_confirm = (
            await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
        ).scalar_one()
        before_amount = before_confirm.amount
        before_remark = before_confirm.remark
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "financial_record_update"
    assert "还不能更新财务收支记录" in first_res.json()["message"]
    assert "要修改的财务记录内容" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "financial_record_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "financial_record_update"
    assert "操作：更新财务收支记录" in pending_body["message"]
    assert f"对象/记录：{record_no}" in pending_body["message"]
    assert "金额改为：2800" in pending_body["message"]
    assert "备注改为：已核对" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])

    assert str(before_amount) == "2500.00"
    assert before_remark == "原备注"

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "financial_record_update"
    assert f"已更新财务收支记录 {record_no}" in body["message"]
    assert "金额：2500.00 -> 2800.00 元" in body["message"]
    assert "备注：已核对" in body["message"]

    updated = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
    ).scalar_one()
    assert str(updated.amount) == "2800.00"
    assert updated.remark == "已核对"

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_deletes_financial_record_after_confirmation(client, db_session):
    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "运费",
            "amount": 120,
            "counterparty_name": "张三客户",
            "payment_method": "现金",
            "status": "已结清",
        },
    )
    assert create_res.status_code == 201
    record = create_res.json()
    record_id = uuid.UUID(record["id"])
    record_no = record["record_no"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"删掉 {record_no} 那笔财务流水"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
        ).scalar_one_or_none()
        assert before_confirm is not None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "financial_record_delete"
    assert "删除财务收支记录" in pending_body["message"]
    assert f"对象/记录：{record_no}" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "financial_record_delete"
    assert f"已删除财务收支记录 {record_no}" in body["message"]
    assert "金额：120.00 元" in body["message"]

    deleted = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
    ).scalar_one_or_none()
    assert deleted is None


@pytest.mark.asyncio
async def test_main_agent_uses_context_financial_record_for_delete_confirmation(client, db_session):
    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "运费",
            "amount": 120,
            "counterparty_name": "张三客户",
            "payment_method": "现金",
            "status": "已结清",
        },
    )
    assert create_res.status_code == 201
    record = create_res.json()
    record_id = uuid.UUID(record["id"])
    record_no = record["record_no"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月收支流水有哪些？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert record_no in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "删掉这笔财务流水",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
        ).scalar_one_or_none()
        assert before_confirm is not None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "financial_record_delete"
    assert "删除财务收支记录" in pending_body["message"]
    assert f"对象/记录：{record_no}" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "financial_record_delete"
    assert f"已删除财务收支记录 {record_no}" in body["message"]

    deleted = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
    ).scalar_one_or_none()
    assert deleted is None


@pytest.mark.asyncio
async def test_main_agent_financial_record_delete_respects_linked_record_boundary(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    order_res = await client.post(
        "/api/v1/purchase-orders/confirm",
        json={
            "supplier_name": "关联供应商",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_cost": 2800}],
        },
    )
    assert order_res.status_code == 201
    record = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_type == "采购下单")
        )
    ).scalar_one()
    record_id = record.id
    record_no = record.record_no

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"删掉 {record_no} 那笔财务流水"},
        )
        assert res.status_code == 200
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "financial_record_delete"
    assert "删除财务收支记录" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "financial_record_delete"
    assert "删除财务收支记录失败" in body["message"]
    assert "源单据生成" in body["message"]

    existing = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
    ).scalar_one_or_none()
    assert existing is not None


@pytest.mark.asyncio
async def test_main_agent_financial_record_delete_asks_for_missing_target(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "删掉那笔财务流水"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "financial_record_delete"
    assert "还不能删除财务收支记录" in body["message"]
    assert "要删除的财务记录" in body["message"]
    records = (await db_session.execute(select(FinancialRecord))).scalars().all()
    assert not records


@pytest.mark.asyncio
async def test_main_agent_resumes_financial_record_delete_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-financial-record-delete-repair-pending-fields"
    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "运费",
            "amount": 120,
            "counterparty_name": "张三客户",
            "payment_method": "现金",
            "status": "已结清",
        },
    )
    assert create_res.status_code == 201
    record = create_res.json()
    record_id = uuid.UUID(record["id"])
    record_no = record["record_no"]

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if "删" in message or "删除" in message:
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "删掉那笔财务流水", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None

        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": record_no, "conversation_id": conversation_id},
        )
        before_confirm = (
            await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
        ).scalar_one_or_none()
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "financial_record_delete"
    assert "还不能删除财务收支记录" in first_res.json()["message"]
    assert "要删除的财务记录" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "financial_record_delete"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "financial_record_delete"
    assert "操作：删除财务收支记录" in pending_body["message"]
    assert f"对象/记录：{record_no}" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm is not None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "financial_record_delete"
    assert f"已删除财务收支记录 {record_no}" in body["message"]

    deleted = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
    ).scalar_one_or_none()
    assert deleted is None

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_pays_financial_record_after_confirmation(client, db_session):
    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "门店开销",
            "amount": 600,
            "counterparty_name": "广告供应商",
            "status": "未结清",
        },
    )
    assert create_res.status_code == 201
    record_id = uuid.UUID(create_res.json()["id"])

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把广告供应商那笔支出用银行卡结清"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
        ).scalar_one()
        assert before_confirm.status == "未结清"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "financial_record_pay"
    assert "登记支出付款" in pending_body["message"]
    assert "对象/记录：广告供应商" in pending_body["message"]
    assert "支付方式：银行卡" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "financial_record_pay"
    assert "已登记付款" in body["message"]
    assert "广告供应商" in body["message"]
    assert "状态：已结清" in body["message"]

    paid = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
    ).scalar_one()
    assert paid.status == "已结清"
    assert str(paid.amount) == "600.00"
    assert paid.payment_method == "银行卡"


@pytest.mark.asyncio
async def test_main_agent_collects_receivable_after_confirmation(client, db_session):
    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 800,
            "counterparty_name": "张三客户",
            "status": "未结清",
        },
    )
    assert create_res.status_code == 201
    record_id = uuid.UUID(create_res.json()["id"])

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三客户那笔应收用微信结清"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
        ).scalar_one()
        assert before_confirm.status == "未结清"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "financial_record_pay"
    assert "登记收入收款" in pending_body["message"]
    assert "对象/记录：张三客户" in pending_body["message"]
    assert "支付方式：微信" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "financial_record_pay"
    assert "已登记收款" in body["message"]
    assert "张三客户" in body["message"]
    assert "状态：已结清" in body["message"]

    collected = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
    ).scalar_one()
    assert collected.status == "已结清"
    assert str(collected.amount) == "800.00"
    assert collected.payment_method == "微信"


@pytest.mark.asyncio
async def test_main_agent_collects_receivable_from_balance_paid_phrase(client, db_session):
    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 800,
            "counterparty_name": "张三客户",
            "status": "未结清",
        },
    )
    assert create_res.status_code == 201
    record_id = uuid.UUID(create_res.json()["id"])

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三尾款微信收了"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
        ).scalar_one()
        assert before_confirm.status == "未结清"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "financial_record_pay"
    assert "登记收入收款" in pending_body["message"]
    assert "对象/记录：张三客户" in pending_body["message"]
    assert "支付方式：微信" in pending_body["message"]
    assert "按未结清金额结清" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "financial_record_pay"
    assert "已登记收款" in body["message"]
    assert "张三客户" in body["message"]
    assert "状态：已结清" in body["message"]

    collected = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
    ).scalar_one()
    assert collected.status == "已结清"
    assert str(collected.amount) == "800.00"
    assert collected.payment_method == "微信"


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_receivable_collection(client, db_session):
    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 800,
            "counterparty_name": "张三客户",
            "status": "未结清",
        },
    )
    assert create_res.status_code == 201
    record = create_res.json()
    record_id = uuid.UUID(record["id"])

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月收支流水有哪些？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert record["record_no"] in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这笔应收用微信结清",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
        ).scalar_one()
        assert before_confirm.status == "未结清"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "financial_record_pay"
    assert "登记收入收款" in pending_body["message"]
    assert f"对象/记录：{record['record_no']}" in pending_body["message"]
    assert "支付方式：微信" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "financial_record_pay"
    assert "已登记收款" in body["message"]
    assert record["record_no"] in body["message"]
    assert "状态：已结清" in body["message"]

    collected = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
    ).scalar_one()
    assert collected.status == "已结清"
    assert str(collected.amount) == "800.00"
    assert collected.payment_method == "微信"


@pytest.mark.asyncio
async def test_main_agent_uses_page_resource_id_for_receivable_collection(client, db_session):
    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 800,
            "counterparty_name": "张三客户",
            "status": "未结清",
        },
    )
    assert create_res.status_code == 201
    record = create_res.json()
    record_id = uuid.UUID(record["id"])

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这笔应收用微信结清",
                "context": json.dumps(
                    {
                        "current_path": f"/finance?record_id={record['id']}",
                        "resource_type": "financial_record",
                        "resource_id": record["id"],
                        "filters": {"record_id": record["id"]},
                    }
                ),
            },
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
        ).scalar_one()
        assert before_confirm.status == "未结清"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "financial_record_pay"
    assert "登记收入收款" in pending_body["message"]
    assert f"对象/记录：{record['record_no']}" in pending_body["message"]
    assert "支付方式：微信" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "financial_record_pay"
    assert "已登记收款" in body["message"]
    assert record["record_no"] in body["message"]
    assert "状态：已结清" in body["message"]

    collected = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
    ).scalar_one()
    assert collected.status == "已结清"
    assert str(collected.amount) == "800.00"
    assert collected.payment_method == "微信"


@pytest.mark.asyncio
async def test_main_agent_uses_page_record_no_for_receivable_collection(client, db_session):
    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 900,
            "counterparty_name": "李四客户",
            "status": "未结清",
        },
    )
    assert create_res.status_code == 201
    record = create_res.json()
    record_id = uuid.UUID(record["id"])

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这笔应收用微信结清",
                "context": json.dumps(
                    {
                        "current_path": f"/finance/{record['record_no']}",
                        "resource_type": "financial_record",
                        "resource_id": record["record_no"],
                        "filters": {},
                    }
                ),
            },
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
        ).scalar_one()
        assert before_confirm.status == "未结清"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "financial_record_pay"
    assert "登记收入收款" in pending_body["message"]
    assert f"对象/记录：{record['record_no']}" in pending_body["message"]
    assert "支付方式：微信" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "financial_record_pay"
    assert "已登记收款" in body["message"]
    assert record["record_no"] in body["message"]

    collected = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
    ).scalar_one()
    assert collected.status == "已结清"
    assert str(collected.amount) == "900.00"
    assert collected.payment_method == "微信"


@pytest.mark.asyncio
async def test_main_agent_financial_record_pay_asks_for_missing_fields(client, db_session):
    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "门店开销",
            "amount": 600,
            "counterparty_name": "广告供应商",
            "status": "未结清",
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把那笔应付结清"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "financial_record_pay"
    assert "还不能登记付款" in body["message"]
    assert "要付款或结清的支出记录" in body["message"]
    assert "支付方式" in body["message"]

    record = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.counterparty_name == "广告供应商"))
    ).scalar_one()
    assert record.status == "未结清"
    assert record.payment_method is None


@pytest.mark.asyncio
async def test_main_agent_resumes_financial_record_pay_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-financial-pay-repair-pending-fields"
    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 800,
            "counterparty_name": "张三客户",
            "status": "未结清",
        },
    )
    assert create_res.status_code == 201
    record = create_res.json()
    record_id = uuid.UUID(record["id"])

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if "尾款" in message:
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三尾款收了", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "微信", "conversation_id": conversation_id},
        )
        before_confirm = (
            await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
        ).scalar_one()
        before_status = before_confirm.status
        before_payment_method = before_confirm.payment_method
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "financial_record_pay"
    assert "还不能登记收款" in first_res.json()["message"]
    assert "支付方式" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "financial_record_pay"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "financial_record_pay"
    assert "操作：登记收入收款" in pending_body["message"]
    assert "对象/记录：张三客户" in pending_body["message"]
    assert "金额：按未结清金额结清" in pending_body["message"]
    assert "支付方式：微信" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])

    assert before_status == "未结清"
    assert before_payment_method is None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "financial_record_pay"
    assert "已登记收款" in body["message"]
    assert record["record_no"] in body["message"]
    assert "状态：已结清" in body["message"]
    assert "支付方式：微信" in body["message"]

    collected = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.id == record_id))
    ).scalar_one()
    assert collected.status == "已结清"
    assert str(collected.amount) == "800.00"
    assert collected.payment_method == "微信"

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_answers_account_query(client):
    await create_account(client, name="门店微信")

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "现在有哪些资金账户？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "account_query"
    assert "资金账户共" in body["message"]
    assert "门店微信" in body["message"]
    assert "账户总余额" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_account_transaction_query(client):
    account_res = await client.post(
        "/api/v1/accounts",
        json={
            "name": "门店微信",
            "account_type": "微信",
            "initial_balance": 100,
            "status": "启用",
        },
    )
    assert account_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "查一下门店微信账户流水"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "account_transaction_query"
    assert "门店微信 最近 1 条账户流水" in body["message"]
    assert "收入 100.00 元" in body["message"]
    assert "余额 0.00 元 -> 100.00 元" in body["message"]
    assert "来源：手工调整" in body["message"]
    assert "账户初始化余额" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_account_transaction_query(client):
    account_res = await client.post(
        "/api/v1/accounts",
        json={
            "name": "门店微信",
            "account_type": "微信",
            "initial_balance": 100,
            "status": "启用",
        },
    )
    assert account_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "门店微信账户余额多少？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert first_body["intent"] == "account_query"
        assert "门店微信" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "看一下这个账户流水",
                "conversation_id": first_body["conversation_id"],
            },
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "account_transaction_query"
    assert "门店微信 最近 1 条账户流水" in body["message"]
    assert "收入 100.00 元" in body["message"]
    assert "余额 0.00 元 -> 100.00 元" in body["message"]
    assert "账户初始化余额" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_account_transaction_query_asks_for_account(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "查账户流水"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "account_transaction_query"
    assert "请告诉我要查询哪个资金账户的流水" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_creates_account_after_confirmation(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "新增账户，名称门店微信，微信，初始余额100"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "account_create"
    assert "创建资金账户" in pending_body["message"]
    assert "名称：门店微信" in pending_body["message"]
    assert "类型：微信" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "account_create"
    assert "已创建资金账户 门店微信" in body["message"]
    assert "余额：100.00 元" in body["message"]

    account = (
        await db_session.execute(
            select(Account).where(
                Account.name == "门店微信",
            )
        )
    ).scalar_one()
    assert account.account_type == "微信"
    assert float(account.balance) == 100


@pytest.mark.asyncio
async def test_main_agent_account_create_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "新增账户"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "account_create"
    assert "还不能创建资金账户" in body["message"]
    assert "账户名称" in body["message"]
    assert "账户类型" in body["message"]
    accounts = (await db_session.execute(select(Account))).scalars().all()
    assert not accounts


@pytest.mark.asyncio
async def test_main_agent_resumes_account_create_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-account-create-repair-pending-fields"

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "新增账户":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "新增账户", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "账户名称门店支付宝，类型支付宝，余额200，户名金车管门店",
                "conversation_id": conversation_id,
            },
        )
        before_confirm = (
            await db_session.execute(select(Account).where(Account.name == "门店支付宝"))
        ).scalar_one_or_none()
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "account_create"
    assert "还不能创建资金账户" in first_res.json()["message"]
    assert "账户名称" in first_res.json()["message"]
    assert "账户类型" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "account_create"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "account_create"
    assert "操作：创建资金账户" in pending_body["message"]
    assert "名称：门店支付宝" in pending_body["message"]
    assert "类型：支付宝" in pending_body["message"]
    assert "初始余额：200" in pending_body["message"]
    assert "户名：金车管门店" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm is None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "account_create"
    assert "已创建资金账户 门店支付宝" in body["message"]
    assert "类型：支付宝" in body["message"]
    assert "余额：200.00 元" in body["message"]
    assert "户名：金车管门店" in body["message"]

    account = (
        await db_session.execute(select(Account).where(Account.name == "门店支付宝"))
    ).scalar_one()
    assert account.account_type == "支付宝"
    assert float(account.balance) == 200
    assert account.account_holder == "金车管门店"

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_updates_account_after_confirmation(client, db_session):
    account = await create_account(client, name="门店微信")

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把门店微信账户停用"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(Account).where(Account.name == account["name"]))
        ).scalar_one()
        assert before_confirm.status == "启用"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "account_update"
    assert "更新资金账户" in pending_body["message"]
    assert "账户：门店微信" in pending_body["message"]
    assert "状态改为：停用" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "account_update"
    assert "已更新资金账户 门店微信" in body["message"]
    assert "状态：启用 -> 停用" in body["message"]

    await db_session.refresh(before_confirm)
    assert before_confirm.status == "停用"
    assert before_confirm.balance == 0


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_account_update(client, db_session):
    account = await create_account(client, name="门店微信")

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "现在有哪些资金账户？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "门店微信" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "把这个账户停用",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(Account).where(Account.name == account["name"]))
        ).scalar_one()
        assert before_confirm.status == "启用"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "account_update"
    assert "更新资金账户" in pending_body["message"]
    assert "账户：门店微信" in pending_body["message"]
    assert "状态改为：停用" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "account_update"
    assert "已更新资金账户 门店微信" in body["message"]
    assert "状态：启用 -> 停用" in body["message"]

    await db_session.refresh(before_confirm)
    assert before_confirm.status == "停用"


@pytest.mark.asyncio
async def test_main_agent_uses_page_resource_id_for_account_update(client, db_session):
    account = await create_account(client, name="门店微信")

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "把这个账户停用",
                "context": json.dumps(
                    {
                        "current_path": f"/accounts?account_id={account['id']}",
                        "resource_type": "account",
                        "resource_id": account["id"],
                        "filters": {"account_id": account["id"]},
                    }
                ),
            },
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(Account).where(Account.name == account["name"]))
        ).scalar_one()
        assert before_confirm.status == "启用"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "account_update"
    assert "更新资金账户" in pending_body["message"]
    assert "账户：门店微信" in pending_body["message"]
    assert "状态改为：停用" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "account_update"
    assert "已更新资金账户 门店微信" in body["message"]
    assert "状态：启用 -> 停用" in body["message"]

    await db_session.refresh(before_confirm)
    assert before_confirm.status == "停用"


@pytest.mark.asyncio
async def test_main_agent_account_update_asks_for_missing_fields(client, db_session):
    account = await create_account(client, name="门店微信")

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "改一下门店微信账户"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "account_update"
    assert "还不能更新资金账户" in body["message"]
    assert "要修改的账户资料" in body["message"]

    unchanged = (
        await db_session.execute(select(Account).where(Account.name == account["name"]))
    ).scalar_one()
    assert unchanged.status == "启用"


@pytest.mark.asyncio
async def test_main_agent_resumes_account_update_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-account-update-repair-pending-fields"
    account = await create_account(client, name="门店微信")

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if "门店微信" in message:
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "改一下门店微信账户", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "户名金车管门店，机构工行，停用",
                "conversation_id": conversation_id,
            },
        )
        before_confirm = (
            await db_session.execute(select(Account).where(Account.name == account["name"]))
        ).scalar_one()
        before_status = before_confirm.status
        before_institution_name = before_confirm.institution_name
        before_account_holder = before_confirm.account_holder
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "account_update"
    assert "还不能更新资金账户" in first_res.json()["message"]
    assert "要修改的账户资料" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "account_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "account_update"
    assert "操作：更新资金账户" in pending_body["message"]
    assert "账户：门店微信" in pending_body["message"]
    assert "机构改为：工行" in pending_body["message"]
    assert "户名改为：金车管门店" in pending_body["message"]
    assert "状态改为：停用" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])

    assert before_status == "启用"
    assert before_institution_name is None
    assert before_account_holder is None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "account_update"
    assert "已更新资金账户 门店微信" in body["message"]
    assert "机构：工行" in body["message"]
    assert "户名：金车管门店" in body["message"]
    assert "状态：启用 -> 停用" in body["message"]

    updated = (
        await db_session.execute(select(Account).where(Account.name == account["name"]))
    ).scalar_one()
    assert updated.institution_name == "工行"
    assert updated.account_holder == "金车管门店"
    assert updated.status == "停用"

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_adjusts_account_balance_after_confirmation(client, db_session):
    account = await create_account(client, name="门店微信")

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "给门店微信账户补录收入2500，备注盘点调整"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(Account).where(Account.name == account["name"]))
        ).scalar_one()
        assert before_confirm.balance == 0
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "account_adjust"
    assert "调整账户余额" in pending_body["message"]
    assert "账户：门店微信" in pending_body["message"]
    assert "方向：收入" in pending_body["message"]
    assert "金额：2500" in pending_body["message"]
    assert "备注：盘点调整" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "account_adjust"
    assert "已调整资金账户 门店微信" in body["message"]
    assert "方向：收入" in body["message"]
    assert "金额：2500.00 元" in body["message"]
    assert "余额：0.00 元 -> 2500.00 元" in body["message"]
    assert "备注：盘点调整" in body["message"]

    await db_session.refresh(before_confirm)
    assert str(before_confirm.balance) == "2500.00"


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_account_adjust(client, db_session):
    account = await create_account(client, name="门店微信")

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "现在有哪些资金账户？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "门店微信" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "给这个账户加钱100，备注盘点调整",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(Account).where(Account.name == account["name"]))
        ).scalar_one()
        assert before_confirm.balance == 0
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "account_adjust"
    assert "调整账户余额" in pending_body["message"]
    assert "账户：门店微信" in pending_body["message"]
    assert "方向：收入" in pending_body["message"]
    assert "金额：100" in pending_body["message"]
    assert "备注：盘点调整" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "account_adjust"
    assert "已调整资金账户 门店微信" in body["message"]
    assert "余额：0.00 元 -> 100.00 元" in body["message"]

    await db_session.refresh(before_confirm)
    assert str(before_confirm.balance) == "100.00"


@pytest.mark.asyncio
async def test_main_agent_account_adjust_asks_for_missing_fields(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "调整账户余额"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "account_adjust"
    assert "还不能调整账户余额" in body["message"]
    assert "要调整的资金账户" in body["message"]
    assert "调整方向" in body["message"]
    assert "调整金额" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_account_adjust_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-account-adjust-repair-pending-fields"
    account = await create_account(client, name="门店微信")

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if "门店微信" in message:
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "门店微信账户余额调整", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "加100，备注盘点调整", "conversation_id": conversation_id},
        )
        before_confirm = (
            await db_session.execute(select(Account).where(Account.name == account["name"]))
        ).scalar_one()
        before_balance = before_confirm.balance
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "account_adjust"
    assert "还不能调整账户余额" in first_res.json()["message"]
    assert "调整方向" in first_res.json()["message"]
    assert "调整金额" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "account_adjust"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "account_adjust"
    assert "操作：调整账户余额" in pending_body["message"]
    assert "账户：门店微信" in pending_body["message"]
    assert "方向：收入" in pending_body["message"]
    assert "金额：100" in pending_body["message"]
    assert "备注：盘点调整" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])

    assert before_balance == 0

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "account_adjust"
    assert "已调整资金账户 门店微信" in body["message"]
    assert "方向：收入" in body["message"]
    assert "金额：100.00 元" in body["message"]
    assert "余额：0.00 元 -> 100.00 元" in body["message"]
    assert "备注：盘点调整" in body["message"]

    updated = (
        await db_session.execute(select(Account).where(Account.name == account["name"]))
    ).scalar_one()
    assert str(updated.balance) == "100.00"

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_answers_profile_query(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "我的账号信息是什么？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "profile_query"
    assert "当前账号资料" in body["message"]
    assert "账号：admin" in body["message"]
    assert "姓名：陈学文" in body["message"]
    assert "角色：超级管理员" in body["message"]
    assert "权限：" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_updates_profile_after_confirmation(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把我的姓名改成陈小文"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(User).where(User.username == "admin"))
        ).scalar_one()
        assert before_confirm.real_name == "陈学文"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "profile_update"
    assert "更新当前账号资料" in pending_body["message"]
    assert "姓名改为：陈小文" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "profile_update"
    assert "已更新当前账号资料" in body["message"]
    assert "姓名：陈学文 -> 陈小文" in body["message"]

    await db_session.refresh(before_confirm)
    assert before_confirm.real_name == "陈小文"


@pytest.mark.asyncio
async def test_main_agent_uses_profile_page_context_for_phone_update(client, db_session):
    admin_user = (
        await db_session.execute(select(User).where(User.username == "admin"))
    ).scalar_one()
    assert admin_user.phone != "13900005555"

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这里手机号改成13900005555",
                "context": json.dumps(
                    {
                        "current_path": "/profile",
                        "resource_type": "profile",
                        "resource_id": str(admin_user.id),
                        "filters": {
                            "username": admin_user.username,
                            "real_name": admin_user.real_name,
                            "phone": admin_user.phone,
                            "company_name": admin_user.company_name,
                        },
                    }
                ),
            },
        )
        assert res.status_code == 200
        await db_session.refresh(admin_user)
        assert admin_user.phone != "13900005555"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "profile_update"
    assert "更新当前账号资料" in pending_body["message"]
    assert "手机号改为：13900005555" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "profile_update"
    assert "已更新当前账号资料" in body["message"]
    assert "手机号" in body["message"]

    await db_session.refresh(admin_user)
    assert admin_user.phone == "13900005555"


@pytest.mark.asyncio
async def test_main_agent_profile_update_asks_for_missing_fields(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "改一下我的资料"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "profile_update"
    assert "还不能更新当前账号资料" in body["message"]
    assert "要修改的账号资料" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_profile_update_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-profile-update-repair-pending-fields"
    admin_user = (
        await db_session.execute(select(User).where(User.username == "admin"))
    ).scalar_one()
    assert admin_user.phone != "13900005555"

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "改一下我的资料":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "改一下我的资料", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "手机号改成13900005555", "conversation_id": conversation_id},
        )
        await db_session.refresh(admin_user)
        phone_before_confirm = admin_user.phone
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "profile_update"
    assert "还不能更新当前账号资料" in first_body["message"]
    assert "要修改的账号资料" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "profile_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "profile_update"
    assert "更新当前账号资料" in pending_body["message"]
    assert "手机号改为：13900005555" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert phone_before_confirm != "13900005555"

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "profile_update"
    assert "已更新当前账号资料" in body["message"]

    await db_session.refresh(admin_user)
    assert admin_user.phone == "13900005555"


@pytest.mark.asyncio
async def test_main_agent_denies_current_password_update_via_chat(client, db_session):
    admin_user = (
        await db_session.execute(select(User).where(User.username == "admin"))
    ).scalar_one()
    assert verify_password("admin123", admin_user.password_hash or "")

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把我的密码从 admin123 改成 Admin-pass-2026"},
        )
        assert res.status_code == 200
    finally:
        monkeypatch.undo()

    body = res.json()
    assert body["intent"] == "profile_password_update"
    assert "密码不能通过 AI 助手提交" in body["message"]
    assert "admin123" not in body["message"]
    assert "Admin-pass-2026" not in body["message"]

    await db_session.refresh(admin_user)
    assert verify_password("admin123", admin_user.password_hash or "")

    context_result = await db_session.execute(
        select(AssistantTaskContext).where(
            AssistantTaskContext.conversation_id == body["conversation_id"]
        )
    )
    assert context_result.scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_main_agent_profile_password_update_asks_for_missing_fields(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "我想改一下我的密码"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "profile_password_update"
    assert "还不能修改当前账号密码" in body["message"]
    assert "当前密码" in body["message"]
    assert "新密码" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_profile_password_update_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-profile-password-update-repair-pending-fields"
    admin_user = (
        await db_session.execute(select(User).where(User.username == "admin"))
    ).scalar_one()
    assert verify_password("admin123", admin_user.password_hash or "")

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "我想改一下我的密码":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "我想改一下我的密码", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "当前密码 admin123，新密码 Admin-pass-2026", "conversation_id": conversation_id},
        )
        await db_session.refresh(admin_user)
        old_password_still_valid = verify_password("admin123", admin_user.password_hash or "")
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "profile_password_update"
    assert "还不能修改当前账号密码" in first_body["message"]
    assert "当前密码" in first_body["message"]
    assert "新密码" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "profile_password_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "profile_password_update"
    assert "密码不能通过 AI 助手提交" in pending_body["message"]
    assert "admin123" not in pending_body["message"]
    assert "Admin-pass-2026" not in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert old_password_still_valid

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert "admin123" not in body["message"]
    assert "Admin-pass-2026" not in body["message"]

    await db_session.refresh(admin_user)
    assert verify_password("admin123", admin_user.password_hash or "")


@pytest.mark.asyncio
async def test_main_agent_answers_finance_detail_question(client):
    occurred_at = datetime.now(timezone.utc).replace(day=1, hour=9, minute=0, second=0, microsecond=0)
    income_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "批发收款",
            "amount": 6800,
            "occurred_at": occurred_at.isoformat().replace("+00:00", "Z"),
            "counterparty_name": "明细客户",
            "status": "已结清",
            "related_order_type": "无",
        },
    )
    assert income_res.status_code == 201
    expense_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "运费",
            "amount": 300,
            "occurred_at": occurred_at.isoformat().replace("+00:00", "Z"),
            "counterparty_name": "物流商",
            "status": "未结清",
            "related_order_type": "无",
        },
    )
    assert expense_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月收支流水有哪些？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "finance_detail_query"
    assert "本月经营收支共" in body["message"]
    assert "批发收款" in body["message"]
    assert "运费" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_finance_detail_typo_question(client):
    occurred_at = datetime.now(timezone.utc).replace(day=1, hour=9, minute=0, second=0, microsecond=0)
    income_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 900,
            "occurred_at": occurred_at.isoformat().replace("+00:00", "Z"),
            "counterparty_name": "错字客户",
            "status": "已结清",
            "related_order_type": "无",
        },
    )
    assert income_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "查一下本月留水"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "finance_detail_query"
    assert "零售收款" in body["message"]
    assert "错字客户" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_purchase_detail_question(client):
    vehicle = await _create_vehicle(client)
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "明细供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": vehicle["skus"][0]["id"],
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778360", "LBUDWDTE2T1778361"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月入库明细有哪些？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_detail_query"
    assert "本月采购相关明细" in body["message"]
    assert "入库单共" in body["message"]
    assert "明细供应商" in body["message"]
    assert "2 辆" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_purchase_summary_question(client):
    vehicle = await _create_vehicle(client)
    order_res = await client.post(
        "/api/v1/purchase-orders/confirm",
        json={
            "supplier_name": "统计供应商",
            "items": [
                {
                    "sku_id": vehicle["skus"][0]["id"],
                    "quantity": 3,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert order_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月采购下单订了多少辆？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_detail_query"
    assert "本月采购相关统计" in body["message"]
    assert "采购下单：1 张" in body["message"]
    assert "数量 3 辆" in body["message"]
    assert "金额 7800.00 元" in body["message"]
    assert "单号：" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_purchase_return_detail_question(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778362"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "退货供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    return_res = await client.post(
        "/api/v1/purchase-return-orders/confirm",
        json={
            "supplier_name": "退货供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert return_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月采购退货有哪些？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_detail_query"
    assert "采购退货共" in body["message"]
    assert "退货供应商" in body["message"]
    assert "2600.00 元" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_sales_detail_question(client):
    vehicle = await _create_vehicle(client)
    account = await create_account(client, name="AI 销售明细收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["LBUDWDTE2T1778370", "LBUDWDTE2T1778371"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": frame_numbers,
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "批发",
            "customer_name": "明细客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_numbers[0]],
                    "vehicle_unit_inputs": self_plate_inputs([frame_numbers[0]]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月销售明细有哪些？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "sales_detail_query"
    assert "本月销售出库共" in body["message"]
    assert "明细客户" in body["message"]
    assert "3200.00 元" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_treats_customer_sales_history_phrase_as_sales_detail_query(client):
    vehicle = await _create_vehicle(client)
    account = await create_account(client, name="AI 客户销售历史账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778372"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "张三客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "给张三卖过什么车？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "sales_detail_query"
    assert "本月销售出库共" in body["message"]
    assert "张三客户" in body["message"]
    assert stock_out_res.json()["order_no"] in body["message"]
    assert "3200.00 元" in body["message"]
    assert "确认后我再提交" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_uses_context_counterparty_for_sales_detail_query(client):
    counterparty_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert counterparty_res.status_code == 201
    vehicle = await _create_vehicle(client)
    account = await create_account(client, name="AI 上下文销售明细账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778369"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "张三客户",
            "account_id": account["id"],
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三是谁？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "张三客户" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "他买过哪些车？",
                "conversation_id": first_body["conversation_id"],
            },
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "sales_detail_query"
    assert "本月销售出库共" in body["message"]
    assert "张三客户" in body["message"]
    assert stock_out_res.json()["order_no"] in body["message"]
    assert "3200.00 元" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_sales_summary_question(client):
    vehicle = await _create_vehicle(client)
    account = await create_account(client, name="AI 销售统计收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["LBUDWDTE2T1778376", "LBUDWDTE2T1778377"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": frame_numbers,
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "批发",
            "customer_name": "统计客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_price": 3200,
                    "frame_numbers": frame_numbers,
                    "vehicle_unit_inputs": self_plate_inputs(frame_numbers),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "本月批发出库多少辆？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "sales_detail_query"
    assert "本月销售相关统计" in body["message"]
    assert "销售出库：1 张" in body["message"]
    assert "数量 2 辆" in body["message"]
    assert "金额 6400.00 元" in body["message"]
    assert "单号：" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_sales_returnable_orders_question(client):
    vehicle = await _create_vehicle(client)
    account = await create_account(client, name="AI 可退单收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778378"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "张三客户",
            "account_id": account["id"],
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三客户有哪些车能退？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "sales_detail_query"
    assert "张三客户 当前有 1 张可退销售出库单" in body["message"]
    assert stock_out_res.json()["order_no"] in body["message"]
    assert "金戈150-409D5" in body["message"]
    assert frame_number in body["message"]
    assert "确认后我再提交" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_sales_return_detail_question(client):
    vehicle = await _create_vehicle(client)
    account = await create_account(client, name="AI 销售退货收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778372"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "退货客户",
            "account_id": account["id"],
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()
    return_res = await client.post(
        "/api/v1/sales-return-orders/confirm",
        json={
            "business_type": "零售",
            "source_stock_out_order_id": stock_out["id"],
            "source_stock_out_order_no": stock_out["order_no"],
            "customer_name": "退货客户",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert return_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月销售退货有哪些？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "sales_detail_query"
    assert "销售退货共" in body["message"]
    assert "退货客户" in body["message"]
    assert "3200.00 元" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_inventory_risk_question(client):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "现在缺货车型有哪些？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_risk_query"
    assert "缺货车型" in body["message"]
    assert "金戈150-409D5" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_understands_plain_inventory_risk_phrases(client):
    low_stock_vehicle = await _create_vehicle(client)
    low_stock_sku_id = low_stock_vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": low_stock_sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778401", "LBUDWDTE2T1778402"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    await _create_second_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        low_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "哪些车快没了？"},
        )
        out_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "有没有断货的车？"},
        )
        missing_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "哪些车型资料不全？"},
        )
    finally:
        monkeypatch.undo()

    assert low_res.status_code == 200
    low_body = low_res.json()
    assert low_body["intent"] == "inventory_risk_query"
    assert "低库存车型" in low_body["message"]
    assert "金戈150-409D5" in low_body["message"]

    assert out_res.status_code == 200
    out_body = out_res.json()
    assert out_body["intent"] == "inventory_risk_query"
    assert "缺货车型" in out_body["message"]
    assert "劲客100" in out_body["message"]

    assert missing_res.status_code == 200
    missing_body = missing_res.json()
    assert missing_body["intent"] == "inventory_risk_query"
    assert "资料缺失车型" in missing_body["message"]
    assert "缺少 图片" in missing_body["message"]


@pytest.mark.asyncio
async def test_main_agent_does_not_locally_override_model_decision_for_profit_question(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="capability_help",
            summary="模型误判为能力说明",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月我们赚了多少钱？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "capability_help"
    assert "库存查询" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_financial_statement_question(client):
    income_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 800,
            "occurred_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "counterparty_name": "张三客户",
            "status": "未结清",
            "related_order_type": "无",
        },
    )
    assert income_res.status_code == 201
    expense_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "售后费用",
            "amount": 120,
            "occurred_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "counterparty_name": "张三客户",
            "status": "已结清",
            "related_order_type": "无",
        },
    )
    assert expense_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        answer_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三客户对账单"},
        )
    finally:
        monkeypatch.undo()

    assert answer_res.status_code == 200
    body = answer_res.json()
    assert body["intent"] == "financial_statement_query"
    assert "张三客户 全部期间对账单" in body["message"]
    assert "本期收入：800.00 元" in body["message"]
    assert "本期支出：120.00 元" in body["message"]
    assert "期末未结：800.00 元" in body["message"]
    assert income_res.json()["record_no"] in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_receivable_payable_question(client):
    res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 800,
            "occurred_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "counterparty_name": "张三客户",
            "status": "未结清",
            "related_order_type": "无",
        },
    )
    assert res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        answer_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三客户欠我多少钱？"},
        )
    finally:
        monkeypatch.undo()

    assert answer_res.status_code == 200
    body = answer_res.json()
    assert body["intent"] == "receivable_payable_query"
    assert "应收未结清合计 800.00 元" in body["message"]
    assert "张三客户" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_treats_tail_balance_question_as_receivable_query(client):
    res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 800,
            "occurred_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "counterparty_name": "张三客户",
            "status": "未结清",
            "related_order_type": "无",
        },
    )
    assert res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        answer_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三尾款还差多少？"},
        )
    finally:
        monkeypatch.undo()

    assert answer_res.status_code == 200
    body = answer_res.json()
    assert body["intent"] == "receivable_payable_query"
    assert "应收未结清合计 800.00 元" in body["message"]
    assert "张三客户" in body["message"]
    assert "确认后我再提交" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_uses_context_counterparty_for_finance_queries(client):
    counterparty_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert counterparty_res.status_code == 201
    income_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 800,
            "occurred_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "counterparty_name": "张三客户",
            "status": "未结清",
            "related_order_type": "无",
        },
    )
    assert income_res.status_code == 201
    expense_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "售后费用",
            "amount": 120,
            "occurred_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "counterparty_name": "张三客户",
            "status": "已结清",
            "related_order_type": "无",
        },
    )
    assert expense_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三是谁？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "张三客户" in first_body["message"]

        receivable_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "他欠我多少钱？",
                "conversation_id": first_body["conversation_id"],
            },
        )
        statement_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "和他对一下账",
                "conversation_id": first_body["conversation_id"],
            },
        )
    finally:
        monkeypatch.undo()

    assert receivable_res.status_code == 200
    receivable_body = receivable_res.json()
    assert receivable_body["intent"] == "receivable_payable_query"
    assert "应收未结清合计 800.00 元" in receivable_body["message"]
    assert "张三客户" in receivable_body["message"]

    assert statement_res.status_code == 200
    statement_body = statement_res.json()
    assert statement_body["intent"] == "financial_statement_query"
    assert "张三客户 全部期间对账单" in statement_body["message"]
    assert "本期收入：800.00 元" in statement_body["message"]
    assert "本期支出：120.00 元" in statement_body["message"]


@pytest.mark.asyncio
async def test_main_agent_treats_who_owes_me_as_receivable_query(client):
    res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 800,
            "occurred_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "counterparty_name": "张三客户",
            "status": "未结清",
            "related_order_type": "无",
        },
    )
    assert res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        answer_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "谁还欠我钱？"},
        )
    finally:
        monkeypatch.undo()

    assert answer_res.status_code == 200
    body = answer_res.json()
    assert body["intent"] == "receivable_payable_query"
    assert "应收未结清合计 800.00 元" in body["message"]
    assert "张三客户" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_treats_i_owe_supplier_as_payable_query(client):
    res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "进货付款",
            "amount": 1200,
            "occurred_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "counterparty_name": "供应商甲",
            "status": "未结清",
            "related_order_type": "无",
        },
    )
    assert res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        answer_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "我还欠供应商甲多少钱？"},
        )
    finally:
        monkeypatch.undo()

    assert answer_res.status_code == 200
    body = answer_res.json()
    assert body["intent"] == "receivable_payable_query"
    assert "应付未结清合计 1200.00 元" in body["message"]
    assert "供应商甲" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_treats_unsettled_accounts_phrase_as_aging_query(client):
    income_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 800,
            "occurred_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "counterparty_name": "张三客户",
            "status": "未结清",
            "related_order_type": "无",
        },
    )
    assert income_res.status_code == 201
    expense_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "进货付款",
            "amount": 1200,
            "occurred_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "counterparty_name": "供应商甲",
            "status": "未结清",
            "related_order_type": "无",
        },
    )
    assert expense_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        answer_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "账没清的有哪些？"},
        )
    finally:
        monkeypatch.undo()

    assert answer_res.status_code == 200
    body = answer_res.json()
    assert body["intent"] == "receivable_payable_query"
    assert "应收应付未结清合计 2000.00 元" in body["message"]
    assert "张三客户" in body["message"]
    assert "供应商甲" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_admin_user_permission_question(client):
    await _create_staff_headers(
        client,
        username="assistant_inventory_permission_user",
        role="仓管",
    )

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "谁有库存权限？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "admin_user_query"
    assert "权限：商品库存" in body["message"]
    assert "assistant_inventory_permission_user" in body["message"]
    assert "角色 仓管" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_creates_admin_user_after_confirmation(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "新增后台账号，用户名 xiaoli，姓名小李，角色销售，手机号13900006666，初始密码 Sales-pass-2024"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(User).where(User.username == "xiaoli"))
        ).scalar_one_or_none()
        assert before_confirm is None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "admin_user_create"
    assert "密码不能通过 AI 助手提交" in pending_body["message"]
    assert "Sales-pass-2024" not in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert "Sales-pass-2024" not in body["message"]

    created = (
        await db_session.execute(select(User).where(User.username == "xiaoli"))
    ).scalar_one_or_none()
    assert created is None


@pytest.mark.asyncio
async def test_main_agent_admin_user_create_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "新增后台账号"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "admin_user_create"
    assert "还不能创建后台账号" in body["message"]
    assert "登录账号" in body["message"]
    assert "姓名" in body["message"]
    assert "初始密码" in body["message"]

    users = (
        await db_session.execute(select(User).where(User.username != "admin"))
    ).scalars().all()
    assert users == []


@pytest.mark.asyncio
async def test_main_agent_resumes_admin_user_create_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-admin-user-create-repair-pending-fields"

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "新增后台账号":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "新增后台账号", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "用户名 xiaoli_create_repair，姓名小李创建恢复，初始密码 Sales-pass-2024，角色销售，手机号13900006666",
                "conversation_id": conversation_id,
            },
        )
        before_confirm = (
            await db_session.execute(select(User).where(User.username == "xiaoli_create_repair"))
        ).scalar_one_or_none()
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "admin_user_create"
    assert "还不能创建后台账号" in first_body["message"]
    assert "登录账号" in first_body["message"]
    assert "姓名" in first_body["message"]
    assert "初始密码" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "admin_user_create"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "admin_user_create"
    assert "密码不能通过 AI 助手提交" in pending_body["message"]
    assert "Sales-pass-2024" not in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm is None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert "Sales-pass-2024" not in body["message"]

    created = (
        await db_session.execute(select(User).where(User.username == "xiaoli_create_repair"))
    ).scalar_one_or_none()
    assert created is None


@pytest.mark.asyncio
async def test_main_agent_updates_admin_user_after_confirmation(client, db_session):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "xiaoli_update",
            "password": "Xiaoli-update-2024",
            "real_name": "小李",
            "role": "销售",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把小李账号角色改成财务"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(User).where(User.username == "xiaoli_update"))
        ).scalar_one()
        assert before_confirm.role == "销售"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "admin_user_update"
    assert "更新后台账号" in pending_body["message"]
    assert "账号：小李" in pending_body["message"]
    assert "角色改为：财务" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "admin_user_update"
    assert "已更新后台账号 xiaoli_update" in body["message"]
    assert "角色：销售 -> 财务" in body["message"]

    await db_session.refresh(before_confirm)
    assert before_confirm.role == "财务"


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_admin_user_update(client, db_session):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "xiaoli_update",
            "password": "Xiaoli-update-2024",
            "real_name": "小李",
            "role": "销售",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "xiaoli_update 账号是什么角色？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "小李（xiaoli_update）" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "把这个用户停用",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        user = (
            await db_session.execute(select(User).where(User.username == "xiaoli_update"))
        ).scalar_one()
        assert user.status == "启用"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "admin_user_update"
    assert "更新后台账号" in pending_body["message"]
    assert "账号：xiaoli_update" in pending_body["message"]
    assert "状态改为：停用" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "admin_user_update"
    assert "已更新后台账号 xiaoli_update" in body["message"]
    assert "状态：启用 -> 停用" in body["message"]

    await db_session.refresh(user)
    assert user.status == "停用"


@pytest.mark.asyncio
async def test_main_agent_admin_user_update_asks_for_missing_fields(client, db_session):
    await _create_staff_headers(client, username="missing_update_user", role="销售")

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "改一下账号"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "admin_user_update"
    assert "还不能更新后台账号" in body["message"]
    assert "要修改的后台账号" in body["message"]
    assert "要修改的账号资料" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_admin_user_update_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-admin-user-update-repair-pending-fields"
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "xiaoli_update_repair",
            "password": "Xiaoli-update-2024",
            "real_name": "小李更新恢复",
            "role": "销售",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user = (
        await db_session.execute(select(User).where(User.username == "xiaoli_update_repair"))
    ).scalar_one()
    assert user.role == "销售"

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "改一下账号":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "改一下账号", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "xiaoli_update_repair 角色改成财务", "conversation_id": conversation_id},
        )
        await db_session.refresh(user)
        role_before_confirm = user.role
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "admin_user_update"
    assert "还不能更新后台账号" in first_body["message"]
    assert "要修改的后台账号" in first_body["message"]
    assert "要修改的账号资料" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "admin_user_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "admin_user_update"
    assert "更新后台账号" in pending_body["message"]
    assert "账号：xiaoli_update_repair" in pending_body["message"]
    assert "角色改为：财务" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert role_before_confirm == "销售"

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "admin_user_update"
    assert "已更新后台账号 xiaoli_update_repair" in body["message"]
    assert "角色：销售 -> 财务" in body["message"]

    await db_session.refresh(user)
    assert user.role == "财务"


@pytest.mark.asyncio
async def test_main_agent_resets_admin_user_password_after_confirmation(client, db_session):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "xiaoli_reset",
            "password": "Xiaoli-reset-2024",
            "real_name": "小李重置",
            "role": "销售",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user = (
        await db_session.execute(select(User).where(User.username == "xiaoli_reset"))
    ).scalar_one()
    assert user.password_hash is not None
    assert verify_password("Xiaoli-reset-2024", user.password_hash)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮 xiaoli_reset 重置密码为 Reset-pass-2026"},
        )
        assert res.status_code == 200
        await db_session.refresh(user)
        assert verify_password("Xiaoli-reset-2024", user.password_hash or "")
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "admin_user_password_reset"
    assert "密码不能通过 AI 助手提交" in pending_body["message"]
    assert "Reset-pass-2026" not in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert "Reset-pass-2026" not in body["message"]

    await db_session.refresh(user)
    assert verify_password("Xiaoli-reset-2024", user.password_hash or "")


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_admin_user_password_reset(client, db_session):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "xiaoli_reset",
            "password": "Xiaoli-reset-2024",
            "real_name": "小李重置",
            "role": "销售",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user = (
        await db_session.execute(select(User).where(User.username == "xiaoli_reset"))
    ).scalar_one()
    assert verify_password("Xiaoli-reset-2024", user.password_hash or "")

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "xiaoli_reset 账号是什么角色？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "小李重置（xiaoli_reset）" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "给这个账号重置密码为 Reset-pass-2026",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        await db_session.refresh(user)
        assert verify_password("Xiaoli-reset-2024", user.password_hash or "")
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "admin_user_password_reset"
    assert "密码不能通过 AI 助手提交" in pending_body["message"]
    assert "Reset-pass-2026" not in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert "Reset-pass-2026" not in body["message"]

    await db_session.refresh(user)
    assert verify_password("Xiaoli-reset-2024", user.password_hash or "")


@pytest.mark.asyncio
async def test_main_agent_admin_user_password_reset_asks_for_missing_fields(client, db_session):
    await _create_staff_headers(client, username="missing_reset_user", role="销售")

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "给账号重置密码"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "admin_user_password_reset"
    assert "还不能重置后台账号密码" in body["message"]
    assert "要重置密码的后台账号" in body["message"]
    assert "新密码" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_admin_user_password_reset_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-admin-user-password-reset-repair-pending-fields"
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "xiaoli_reset_repair",
            "password": "Xiaoli-reset-2024",
            "real_name": "小李密码恢复",
            "role": "销售",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user = (
        await db_session.execute(select(User).where(User.username == "xiaoli_reset_repair"))
    ).scalar_one()
    assert verify_password("Xiaoli-reset-2024", user.password_hash or "")

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "给账号重置密码":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "给账号重置密码", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "xiaoli_reset_repair 新密码 Reset-pass-2026", "conversation_id": conversation_id},
        )
        await db_session.refresh(user)
        old_password_still_valid = verify_password("Xiaoli-reset-2024", user.password_hash or "")
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "admin_user_password_reset"
    assert "还不能重置后台账号密码" in first_body["message"]
    assert "要重置密码的后台账号" in first_body["message"]
    assert "新密码" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "admin_user_password_reset"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "admin_user_password_reset"
    assert "密码不能通过 AI 助手提交" in pending_body["message"]
    assert "Reset-pass-2026" not in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert old_password_still_valid

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert "Reset-pass-2026" not in body["message"]

    await db_session.refresh(user)
    assert verify_password("Xiaoli-reset-2024", user.password_hash or "")


@pytest.mark.asyncio
async def test_main_agent_updates_admin_user_permissions_after_confirmation(client, db_session):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "xiaoli_perm",
            "password": "Xiaoli-perm-2024",
            "real_name": "小李权限",
            "role": "销售",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user = (
        await db_session.execute(select(User).where(User.username == "xiaoli_perm"))
    ).scalar_one()
    assert "inventory.manage" not in user.permissions

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "给 xiaoli_perm 加库存权限"},
        )
        assert res.status_code == 200
        await db_session.refresh(user)
        assert "inventory.manage" not in user.permissions
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "admin_user_permission_update"
    assert "更新后台账号权限" in pending_body["message"]
    assert "账号：xiaoli_perm" in pending_body["message"]
    assert "方式：新增权限" in pending_body["message"]
    assert "权限：库存" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "admin_user_permission_update"
    assert "已更新后台账号 xiaoli_perm 的权限" in body["message"]
    assert "新增权限：商品库存" in body["message"]

    await db_session.refresh(user)
    assert "inventory.manage" in user.permissions


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_admin_user_permission_update(client, db_session):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "xiaoli_perm",
            "password": "Xiaoli-perm-2024",
            "real_name": "小李权限",
            "role": "销售",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user = (
        await db_session.execute(select(User).where(User.username == "xiaoli_perm"))
    ).scalar_one()
    assert "inventory.manage" not in user.permissions

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "xiaoli_perm 账号是什么角色？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "小李权限（xiaoli_perm）" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "给这个用户加库存权限",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        await db_session.refresh(user)
        assert "inventory.manage" not in user.permissions
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "admin_user_permission_update"
    assert "更新后台账号权限" in pending_body["message"]
    assert "账号：xiaoli_perm" in pending_body["message"]
    assert "方式：新增权限" in pending_body["message"]
    assert "权限：库存" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "admin_user_permission_update"
    assert "已更新后台账号 xiaoli_perm 的权限" in body["message"]
    assert "新增权限：商品库存" in body["message"]

    await db_session.refresh(user)
    assert "inventory.manage" in user.permissions


@pytest.mark.asyncio
async def test_main_agent_uses_page_resource_id_for_admin_user_permission_update(client, db_session):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "xiaoli_perm",
            "password": "Xiaoli-perm-2024",
            "real_name": "小李权限",
            "role": "销售",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user = (
        await db_session.execute(select(User).where(User.username == "xiaoli_perm"))
    ).scalar_one()
    assert "inventory.manage" not in user.permissions

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "给这个用户加库存权限",
                "context": json.dumps(
                    {
                        "current_path": f"/system-users?user_id={create_res.json()['id']}",
                        "resource_type": "admin_user",
                        "resource_id": create_res.json()["id"],
                        "filters": {"user_id": create_res.json()["id"]},
                    }
                ),
            },
        )
        assert res.status_code == 200
        await db_session.refresh(user)
        assert "inventory.manage" not in user.permissions
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "admin_user_permission_update"
    assert "更新后台账号权限" in pending_body["message"]
    assert "账号：xiaoli_perm" in pending_body["message"]
    assert "方式：新增权限" in pending_body["message"]
    assert "权限：库存" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "admin_user_permission_update"
    assert "已更新后台账号 xiaoli_perm 的权限" in body["message"]
    assert "新增权限：商品库存" in body["message"]

    await db_session.refresh(user)
    assert "inventory.manage" in user.permissions


@pytest.mark.asyncio
async def test_main_agent_admin_user_permission_update_asks_for_missing_fields(client, db_session):
    await _create_staff_headers(client, username="missing_permission_user", role="销售")

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "给账号改权限"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "admin_user_permission_update"
    assert "还不能更新后台账号权限" in body["message"]
    assert "要调整权限的后台账号" in body["message"]
    assert "权限调整方式" in body["message"]
    assert "要调整的权限" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_admin_user_permission_update_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-admin-user-permission-update-repair-pending-fields"
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "xiaoli_perm_repair",
            "password": "Xiaoli-perm-2024",
            "real_name": "小李权限恢复",
            "role": "销售",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user = (
        await db_session.execute(select(User).where(User.username == "xiaoli_perm_repair"))
    ).scalar_one()
    assert "inventory.manage" not in user.permissions

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "给账号改权限":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "给账号改权限", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "xiaoli_perm_repair 加库存权限", "conversation_id": conversation_id},
        )
        await db_session.refresh(user)
        permissions_before_confirm = list(user.permissions)
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "admin_user_permission_update"
    assert "还不能更新后台账号权限" in first_body["message"]
    assert "要调整权限的后台账号" in first_body["message"]
    assert "权限调整方式" in first_body["message"]
    assert "要调整的权限" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "admin_user_permission_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "admin_user_permission_update"
    assert "更新后台账号权限" in pending_body["message"]
    assert "账号：xiaoli_perm_repair" in pending_body["message"]
    assert "方式：新增权限" in pending_body["message"]
    assert "权限：库存" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert "inventory.manage" not in permissions_before_confirm

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "admin_user_permission_update"
    assert "已更新后台账号 xiaoli_perm_repair 的权限" in body["message"]
    assert "新增权限：商品库存" in body["message"]

    await db_session.refresh(user)
    assert "inventory.manage" in user.permissions

    finished_context = (
        await db_session.execute(select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id))
    ).scalar_one_or_none()
    assert finished_context is None


@pytest.mark.asyncio
async def test_main_agent_answers_navigation_order_question(client):
    update_res = await client.put(
        "/api/v1/navigation-items",
        json=[
            {"key": "finance", "sort_order": 0},
            {"key": "assistant", "sort_order": 1},
            {"key": "inventory", "sort_order": 2},
            {"key": "reference", "sort_order": 3},
            {"key": "stock", "sort_order": 4},
            {"key": "stock-in", "sort_order": 5},
            {"key": "stock-out", "sort_order": 6},
            {"key": "vehicle-status", "sort_order": 7},
            {"key": "profit", "sort_order": 8},
            {"key": "inspection", "sort_order": 9},
        ],
    )
    assert update_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "当前导航顺序是什么？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "navigation_order_query"
    assert "当前导航顺序：财务、AI 助理、商品信息" in body["message"]
    assert "不影响业务数据" in body["message"]
    assert "确认后我再提交" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_updates_navigation_order_after_confirmation(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把财务排第一"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "navigation_order_update"
    assert "调整导航顺序" in pending_body["message"]
    assert "财务 排第 1" in pending_body["message"]
    assert "不影响业务数据" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "navigation_order_update"
    assert "已更新导航顺序" in body["message"]
    assert "当前顺序：财务、AI 助理、商品信息" in body["message"]

    list_res = await client.get("/api/v1/navigation-items")
    assert list_res.status_code == 200
    assert list_res.json()[0]["key"] == "finance"


@pytest.mark.asyncio
async def test_main_agent_navigation_order_update_asks_for_missing_order(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "调整导航顺序"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "navigation_order_update"
    assert "还不能调整导航顺序" in body["message"]
    assert "新的导航顺序" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_navigation_order_update_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-navigation-order-update-repair-pending-fields"

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "调整导航顺序":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "调整导航顺序", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "财务排第一", "conversation_id": conversation_id},
        )
        before_res = await client.get("/api/v1/navigation-items")
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "navigation_order_update"
    assert "还不能调整导航顺序" in first_body["message"]
    assert "新的导航顺序" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "navigation_order_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "navigation_order_update"
    assert "调整导航顺序" in pending_body["message"]
    assert "财务 排第 1" in pending_body["message"]
    assert "不影响业务数据" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_res.status_code == 200
    assert before_res.json()[0]["key"] != "finance"

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "navigation_order_update"
    assert "已更新导航顺序" in body["message"]

    list_res = await client.get("/api/v1/navigation-items")
    assert list_res.status_code == 200
    assert list_res.json()[0]["key"] == "finance"


@pytest.mark.asyncio
async def test_main_agent_answers_audit_log_question(client):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "最近有哪些审计记录？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "audit_log_query"
    assert "审计记录" in body["message"]
    assert "创建商品 金戈150-409D5" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_admin_user_audit_log_query(client):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "xiaoli_update",
            "password": "Xiaoli-update-2024",
            "real_name": "小李",
            "role": "销售",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user = create_res.json()
    update_res = await client.put(
        f"/api/v1/users/{user['id']}",
        json={"role": "财务"},
    )
    assert update_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "xiaoli_update 账号是什么角色？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "小李（xiaoli_update）" in first_body["message"]

        audit_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这个用户谁改过？",
                "conversation_id": first_body["conversation_id"],
            },
        )
    finally:
        monkeypatch.undo()

    assert audit_res.status_code == 200
    body = audit_res.json()
    assert body["intent"] == "audit_log_query"
    assert "审计记录" in body["message"]
    assert "更新用户 xiaoli_update" in body["message"]
    assert "创建用户 xiaoli_update" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_business_settings_question(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "库存预警值现在是多少？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "business_settings_query"
    assert "库存预警值：10 辆" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_updates_stock_warning_after_confirmation(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把库存预警值改成3"},
        )
        pending_settings_res = await client.get("/api/v1/company-settings")
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "business_settings_update"
    assert "更新经营参数" in pending_body["message"]
    assert "库存预警值改为：3" in pending_body["message"]
    assert "请回复“确认”执行" in pending_body["message"]
    assert pending_settings_res.status_code == 200
    assert pending_settings_res.json()["default_stock_warning"] == 10

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "business_settings_update"
    assert "已更新经营参数" in body["message"]
    assert "库存预警值：10 -> 3" in body["message"]

    settings_res = await client.get("/api/v1/company-settings")
    assert settings_res.status_code == 200
    assert settings_res.json()["default_stock_warning"] == 3


@pytest.mark.asyncio
async def test_main_agent_adds_payment_method_after_confirmation(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "新增支付方式对公转账"},
        )
        pending_settings_res = await client.get("/api/v1/company-settings")
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "business_settings_update"
    assert "更新经营参数" in pending_body["message"]
    assert "新增支付方式：对公转账" in pending_body["message"]
    assert pending_settings_res.status_code == 200
    assert "对公转账" not in pending_settings_res.json()["finance_payment_methods"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "business_settings_update"
    assert "已更新经营参数" in body["message"]
    assert "支付方式" in body["message"]
    assert "对公转账" in body["message"]

    settings_res = await client.get("/api/v1/company-settings")
    assert settings_res.status_code == 200
    assert "对公转账" in settings_res.json()["finance_payment_methods"]


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_business_settings_payment_method_update(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "系统里有哪些支付方式？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "支付方式" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "加一个对公转账",
                "conversation_id": first_body["conversation_id"],
            },
        )
        pending_settings_res = await client.get("/api/v1/company-settings")
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "business_settings_update"
    assert "更新经营参数" in pending_body["message"]
    assert "新增支付方式：对公转账" in pending_body["message"]
    assert pending_settings_res.status_code == 200
    assert "对公转账" not in pending_settings_res.json()["finance_payment_methods"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "business_settings_update"
    assert "已更新经营参数" in body["message"]
    assert "对公转账" in body["message"]

    settings_res = await client.get("/api/v1/company-settings")
    assert settings_res.status_code == 200
    assert "对公转账" in settings_res.json()["finance_payment_methods"]


@pytest.mark.asyncio
async def test_main_agent_uses_business_settings_page_context_for_payment_method_update(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "加一个对公转账",
                "context": json.dumps(
                    {
                        "current_path": "/settings/business",
                        "resource_type": "business_settings",
                        "filters": {},
                    }
                ),
            },
        )
        pending_settings_res = await client.get("/api/v1/company-settings")
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "business_settings_update"
    assert "更新经营参数" in pending_body["message"]
    assert "新增支付方式：对公转账" in pending_body["message"]
    assert pending_settings_res.status_code == 200
    assert "对公转账" not in pending_settings_res.json()["finance_payment_methods"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "business_settings_update"
    assert "已更新经营参数" in body["message"]
    assert "对公转账" in body["message"]

    settings_res = await client.get("/api/v1/company-settings")
    assert settings_res.status_code == 200
    assert "对公转账" in settings_res.json()["finance_payment_methods"]


@pytest.mark.asyncio
async def test_main_agent_business_settings_update_asks_for_missing_fields(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "改一下经营参数"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "business_settings_update"
    assert "还不能更新经营参数" in body["message"]
    assert "要修改的经营参数" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_business_settings_update_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-business-settings-update-repair-pending-fields"

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "改一下经营参数":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "改一下经营参数", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "库存预警值改成3", "conversation_id": conversation_id},
        )
        pending_settings_res = await client.get("/api/v1/company-settings")
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "business_settings_update"
    assert "还不能更新经营参数" in first_body["message"]
    assert "要修改的经营参数" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "business_settings_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "business_settings_update"
    assert "更新经营参数" in pending_body["message"]
    assert "库存预警值改为：3" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert pending_settings_res.status_code == 200
    assert pending_settings_res.json()["default_stock_warning"] == 10

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "business_settings_update"
    assert "已更新经营参数" in body["message"]
    assert "库存预警值：10 -> 3" in body["message"]

    settings_res = await client.get("/api/v1/company-settings")
    assert settings_res.status_code == 200
    assert settings_res.json()["default_stock_warning"] == 3


@pytest.mark.asyncio
async def test_main_agent_answers_file_upload_boundary_question(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "财务附件支持什么格式？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "file_upload_policy_query"
    assert "财务附件" in body["message"]
    assert "pdf" in body["message"].lower()
    assert "10MB" in body["message"]
    assert "当前账号有财务权限" in body["message"]
    assert "AI 聊天入口当前只把上传图片用于车辆标签识别和拍照入库" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_file_upload_policy_reports_current_permission(client):
    sales_headers = await _create_staff_headers(
        client,
        username="assistant_file_policy_sales",
        role="销售",
    )

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            headers=sales_headers,
            data={"message": "我能不能上传财务附件？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "file_upload_policy_query"
    assert "财务附件" in body["message"]
    assert "当前账号没有财务权限，不能上传" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_uses_finance_page_context_for_upload_policy(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这里能传什么格式？",
                "context": json.dumps(
                    {
                        "current_path": "/finance",
                        "resource_type": "financial_record",
                        "filters": {},
                    }
                ),
            },
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "file_upload_policy_query"
    assert "财务附件" in body["message"]
    assert "当前账号有财务权限" in body["message"]
    assert "车辆图片" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_uses_profile_page_context_for_upload_policy(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这里能上传什么格式？",
                "context": json.dumps(
                    {
                        "current_path": "/settings/profile",
                        "resource_type": "profile",
                        "filters": {},
                    }
                ),
            },
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "file_upload_policy_query"
    assert "头像" in body["message"]
    assert "当前账号可上传" in body["message"]
    assert "财务附件" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_counterparty_question(client):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "查一下客户张三客户的电话"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "counterparty_query"
    assert "张三客户" in body["message"]
    assert "13900001111" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_treats_who_is_name_as_counterparty_query(client):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三是谁？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "counterparty_query"
    assert "张三客户" in body["message"]
    assert "13900001111" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_uses_context_counterparty_for_pronoun_query(client):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "address": "人民路1号",
            "id_card_number": "11010119900101567X",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三是谁？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "张三客户" in first_body["message"]

        phone_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "他电话多少？",
                "conversation_id": first_body["conversation_id"],
            },
        )
        identity_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这个客户身份证资料录了吗？",
                "conversation_id": first_body["conversation_id"],
            },
        )
    finally:
        monkeypatch.undo()

    assert phone_res.status_code == 200
    phone_body = phone_res.json()
    assert phone_body["intent"] == "counterparty_query"
    assert "张三客户" in phone_body["message"]
    assert "13900001111" in phone_body["message"]
    assert "没找到" not in phone_body["message"]

    assert identity_res.status_code == 200
    identity_body = identity_res.json()
    assert identity_body["intent"] == "counterparty_query"
    assert "张三客户" in identity_body["message"]
    assert "身份证号：1101**********567X" in identity_body["message"]


@pytest.mark.asyncio
async def test_main_agent_treats_contact_phrase_as_counterparty_query(client):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三客户联系方式多少？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "counterparty_query"
    assert "张三客户" in body["message"]
    assert "13900001111" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_treats_address_phrase_as_counterparty_query(client):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "address": "人民路1号",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三客户地址在哪里？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "counterparty_query"
    assert "张三客户" in body["message"]
    assert "人民路1号" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_creates_counterparty_from_message(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我新增客户张三，电话13900001111，地址是人民路1号"},
        )
        assert res.status_code == 200
        existing_counterparty = (
            await db_session.execute(select(Counterparty).where(Counterparty.name == "张三"))
        ).scalar_one_or_none()
        assert existing_counterparty is None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "counterparty_create"
    assert "我准备执行这个操作" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "counterparty_create"
    assert "已创建客户 张三" in body["message"]

    counterparty = (
        await db_session.execute(select(Counterparty).where(Counterparty.name == "张三"))
    ).scalar_one()
    assert counterparty.subject_type == "个人"
    assert counterparty.roles == ["客户"]
    assert counterparty.phone == "13900001111"
    assert counterparty.address == "人民路1号"


@pytest.mark.asyncio
async def test_main_agent_treats_remember_customer_phrase_as_counterparty_create(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把张三客户记一下，电话13900001111"},
        )
        assert res.status_code == 200
        existing_counterparty = (
            await db_session.execute(select(Counterparty).where(Counterparty.name == "张三"))
        ).scalar_one_or_none()
        assert existing_counterparty is None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "counterparty_create"
    assert "创建往来对象" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "counterparty_create"
    assert "已创建客户 张三" in body["message"]

    counterparty = (
        await db_session.execute(select(Counterparty).where(Counterparty.name == "张三"))
    ).scalar_one()
    assert counterparty.subject_type == "个人"
    assert counterparty.roles == ["客户"]
    assert counterparty.phone == "13900001111"


@pytest.mark.asyncio
async def test_main_agent_creates_counterparty_with_id_card_after_confirmation(client, db_session):
    raw_id_card = "11010119900101567X"

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"新增客户张三，电话13900001111，身份证号{raw_id_card}"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(Counterparty).where(Counterparty.name == "张三"))
        ).scalar_one_or_none()
        assert before_confirm is None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "counterparty_create"
    assert "身份证号：已填写" in pending_body["message"]
    assert raw_id_card not in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "counterparty_create"
    assert "已创建客户 张三" in body["message"]
    assert raw_id_card not in body["message"]

    counterparty = (
        await db_session.execute(select(Counterparty).where(Counterparty.name == "张三"))
    ).scalar_one()
    detail_res = await client.get(f"/api/v1/counterparties/{counterparty.id}")
    assert detail_res.status_code == 200
    masked_id_card = detail_res.json()["id_card_number"]
    assert masked_id_card.startswith("1101")
    assert "*" in masked_id_card


@pytest.mark.asyncio
async def test_main_agent_counterparty_create_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我新增客户"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "counterparty_create"
    assert "还不能创建往来对象" in body["message"]
    assert "名称" in body["message"]
    counterparties = (await db_session.execute(select(Counterparty))).scalars().all()
    assert counterparties == []


@pytest.mark.asyncio
async def test_main_agent_resumes_counterparty_create_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-counterparty-create-repair-pending-fields"

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if "新增客户" in message:
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我新增客户", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三，电话13900001888，地址人民路1号", "conversation_id": conversation_id},
        )
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "counterparty_create"
    assert "还不能创建往来对象" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "counterparty_create"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "counterparty_create"
    assert "操作：创建往来对象" in pending_body["message"]
    assert "名称：张三" in pending_body["message"]
    assert "角色：客户" in pending_body["message"]
    assert "电话：13900001888" in pending_body["message"]
    assert "地址：人民路1号" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "counterparty_create"
    assert "已创建客户 张三" in body["message"]

    counterparty = (
        await db_session.execute(select(Counterparty).where(Counterparty.name == "张三"))
    ).scalar_one()
    assert counterparty.subject_type == "个人"
    assert counterparty.roles == ["客户"]
    assert counterparty.phone == "13900001888"
    assert counterparty.address == "人民路1号"

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_updates_counterparty_after_confirmation(client, db_session):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把张三客户电话改成13900002222"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(Counterparty).where(Counterparty.name == "张三客户"))
        ).scalar_one()
        assert before_confirm.phone == "13900001111"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "counterparty_update"
    assert "更新往来对象" in pending_body["message"]
    assert "对象：张三客户" in pending_body["message"]
    assert "电话改为：13900002222" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "counterparty_update"
    assert "已更新往来对象 张三客户" in body["message"]
    assert "电话：13900002222" in body["message"]

    updated = (
        await db_session.execute(select(Counterparty).where(Counterparty.name == "张三客户"))
    ).scalar_one()
    assert updated.phone == "13900002222"


@pytest.mark.asyncio
async def test_main_agent_uses_context_counterparty_for_update_confirmation(client, db_session):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三是谁？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "张三客户" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "把他电话改成13900002222",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(Counterparty).where(Counterparty.name == "张三客户"))
        ).scalar_one()
        assert before_confirm.phone == "13900001111"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "counterparty_update"
    assert "更新往来对象" in pending_body["message"]
    assert "对象：张三客户" in pending_body["message"]
    assert "电话改为：13900002222" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "counterparty_update"
    assert "已更新往来对象 张三客户" in body["message"]

    updated = (
        await db_session.execute(select(Counterparty).where(Counterparty.name == "张三客户"))
    ).scalar_one()
    assert updated.phone == "13900002222"


@pytest.mark.asyncio
async def test_main_agent_uses_page_resource_id_for_counterparty_update(client, db_session):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    counterparty_id = create_res.json()["id"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "把这个客户电话改成13900002222",
                "context": json.dumps(
                    {
                        "current_path": "/counterparties",
                        "resource_type": "counterparty",
                        "resource_id": counterparty_id,
                        "filters": {"counterparty_id": counterparty_id},
                    }
                ),
            },
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(Counterparty).where(Counterparty.name == "张三客户"))
        ).scalar_one()
        assert before_confirm.phone == "13900001111"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "counterparty_update"
    assert "更新往来对象" in pending_body["message"]
    assert "对象：张三客户" in pending_body["message"]
    assert "电话改为：13900002222" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "counterparty_update"
    assert "已更新往来对象 张三客户" in body["message"]

    updated = (
        await db_session.execute(select(Counterparty).where(Counterparty.name == "张三客户"))
    ).scalar_one()
    assert updated.phone == "13900002222"


@pytest.mark.asyncio
async def test_main_agent_updates_and_queries_counterparty_id_card(client, db_session):
    raw_id_card = "11010119900101567X"
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"把张三客户身份证号补成{raw_id_card}"},
        )
        assert res.status_code == 200
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
        query_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三客户身份证资料录了吗？"},
        )
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "counterparty_update"
    assert "身份证号改为：已填写" in pending_body["message"]
    assert raw_id_card not in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "counterparty_update"
    assert "已更新往来对象 张三客户" in body["message"]
    assert raw_id_card not in body["message"]

    detail_res = await client.get(f"/api/v1/counterparties/{create_res.json()['id']}")
    assert detail_res.status_code == 200
    masked_id_card = detail_res.json()["id_card_number"]
    assert masked_id_card.startswith("1101")
    assert "*" in masked_id_card

    assert query_res.status_code == 200
    query_body = query_res.json()
    assert query_body["intent"] == "counterparty_query"
    assert "身份证号：" in query_body["message"]
    assert "身份证照片：正面未上传，反面未上传" in query_body["message"]
    assert raw_id_card not in query_body["message"]


@pytest.mark.asyncio
async def test_main_agent_counterparty_update_asks_for_missing_fields(client, db_session):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "改一下张三客户"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "counterparty_update"
    assert "还不能更新往来对象" in body["message"]
    assert "要修改的资料内容" in body["message"]
    counterparty = (
        await db_session.execute(select(Counterparty).where(Counterparty.name == "张三客户"))
    ).scalar_one()
    assert counterparty.phone == "13900001111"


@pytest.mark.asyncio
async def test_main_agent_resumes_counterparty_update_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-counterparty-update-repair-pending-fields"
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if "张三客户" in message:
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "改一下张三客户", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "电话改成13900002222，联系人改成李四，地址改成人民路2号",
                "conversation_id": conversation_id,
            },
        )
        before_confirm = (
            await db_session.execute(select(Counterparty).where(Counterparty.name == "张三客户"))
        ).scalar_one()
        before_phone = before_confirm.phone
        before_contact_name = before_confirm.contact_name
        before_address = before_confirm.address
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "counterparty_update"
    assert "还不能更新往来对象" in first_res.json()["message"]
    assert "要修改的资料内容" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "counterparty_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "counterparty_update"
    assert "操作：更新往来对象" in pending_body["message"]
    assert "对象：张三客户" in pending_body["message"]
    assert "电话改为：13900002222" in pending_body["message"]
    assert "联系人改为：李四" in pending_body["message"]
    assert "地址改为：人民路2号" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])

    assert before_phone == "13900001111"
    assert before_contact_name == "张三"
    assert before_address is None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "counterparty_update"
    assert "已更新往来对象 张三客户" in body["message"]
    assert "电话：13900002222" in body["message"]
    assert "联系人：李四" in body["message"]
    assert "地址：人民路2号" in body["message"]

    updated = (
        await db_session.execute(select(Counterparty).where(Counterparty.name == "张三客户"))
    ).scalar_one()
    assert updated.phone == "13900002222"
    assert updated.contact_name == "李四"
    assert updated.address == "人民路2号"

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_deletes_counterparty_after_confirmation(client, db_session):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "删除张三客户"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(Counterparty).where(Counterparty.name == "张三客户"))
        ).scalar_one_or_none()
        assert before_confirm is not None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "counterparty_delete"
    assert "删除往来对象" in pending_body["message"]
    assert "对象：张三客户" in pending_body["message"]
    assert "按角色查找：客户" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "counterparty_delete"
    assert "已删除往来对象 张三客户" in body["message"]
    assert "角色：客户" in body["message"]

    deleted = (
        await db_session.execute(select(Counterparty).where(Counterparty.name == "张三客户"))
    ).scalar_one_or_none()
    assert deleted is None


@pytest.mark.asyncio
async def test_main_agent_uses_context_counterparty_for_delete_confirmation(client, db_session):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三是谁？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "张三客户" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "删除这个客户",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(Counterparty).where(Counterparty.name == "张三客户"))
        ).scalar_one_or_none()
        assert before_confirm is not None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "counterparty_delete"
    assert "删除往来对象" in pending_body["message"]
    assert "对象：张三客户" in pending_body["message"]
    assert "按角色查找：客户" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "counterparty_delete"
    assert "已删除往来对象 张三客户" in body["message"]

    deleted = (
        await db_session.execute(select(Counterparty).where(Counterparty.name == "张三客户"))
    ).scalar_one_or_none()
    assert deleted is None


@pytest.mark.asyncio
async def test_main_agent_counterparty_delete_asks_for_missing_fields(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "删除客户"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "counterparty_delete"
    assert "还不能删除往来对象" in body["message"]
    assert "要删除的往来对象" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_counterparty_delete_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-counterparty-delete-repair-pending-fields"
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "删除客户":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "删除客户", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三客户", "conversation_id": conversation_id},
        )
        before_confirm = (
            await db_session.execute(select(Counterparty).where(Counterparty.name == "张三客户"))
        ).scalar_one_or_none()
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "counterparty_delete"
    assert "还不能删除往来对象" in first_res.json()["message"]
    assert "要删除的往来对象" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "counterparty_delete"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "counterparty_delete"
    assert "操作：删除往来对象" in pending_body["message"]
    assert "对象：张三客户" in pending_body["message"]
    assert "按角色查找：客户" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm is not None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "counterparty_delete"
    assert "已删除往来对象 张三客户" in body["message"]

    deleted = (
        await db_session.execute(select(Counterparty).where(Counterparty.name == "张三客户"))
    ).scalar_one_or_none()
    assert deleted is None

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_answers_recent_document_list_question(client):
    vehicle = await _create_vehicle(client)
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "最近单据供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": vehicle["skus"][0]["id"],
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778343"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    order_no = stock_in_res.json()["order_no"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "最近有哪些单？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "document_list_query"
    assert "业务单据" in body["message"]
    assert order_no in body["message"]
    assert "采购入库" in body["message"]
    assert "最近单据供应商" in body["message"]
    assert "请告诉我要查询的单号" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_uses_context_document_for_status_query(client):
    vehicle = await _create_vehicle(client)
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "上下文单据供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": vehicle["skus"][0]["id"],
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778344"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    order_no = stock_in_res.json()["order_no"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "最近有哪些单？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert order_no in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这张单怎么样？",
                "conversation_id": first_body["conversation_id"],
            },
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "document_status_query"
    assert order_no in body["message"]
    assert "入库单" in body["message"]
    assert "上下文单据供应商" in body["message"]
    assert "请告诉我要查询的单号" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_document_status_question(client):
    vehicle = await _create_vehicle(client)
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "单据供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": vehicle["skus"][0]["id"],
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778340"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    order_no = stock_in_res.json()["order_no"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"查一下入库单 {order_no} 状态"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "document_status_query"
    assert order_no in body["message"]
    assert "入库单" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_treats_lookup_order_phrase_as_document_status(client):
    vehicle = await _create_vehicle(client)
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "查单供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": vehicle["skus"][0]["id"],
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778342"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    order_no = stock_in_res.json()["order_no"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"帮我查个单 {order_no}"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "document_status_query"
    assert order_no in body["message"]
    assert "入库单" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_looks_up_confirmed_purchase_order_without_datetime_sort_failure(client):
    vehicle = await _create_vehicle(client)
    purchase_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_name": "查采购单供应商",
            "items": [
                {
                    "sku_id": vehicle["skus"][0]["id"],
                    "quantity": 2,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_res.status_code == 201
    purchase_order = purchase_res.json()
    confirm_order_res = await client.post(f"/api/v1/purchase-orders/{purchase_order['id']}/confirm")
    assert confirm_order_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"帮我查个单 {purchase_order['order_no']}"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "document_status_query"
    assert purchase_order["order_no"] in body["message"]
    assert "采购下单" in body["message"]
    assert "工具执行失败" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_todo_question(client):
    vehicle = await _create_vehicle(client)
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders",
        json={
            "supplier_name": "草稿供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": vehicle["skus"][0]["id"],
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778341"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "现在有哪些待处理事项？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "todo_query"
    assert "入库单待确认" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_vehicle_status_question(client):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 车辆状态收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991001"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 状态客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"查一下车架号 {frame_number} 的状态"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_status_query"
    assert frame_number in body["message"]
    assert "AI 状态客户" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_treats_vehicle_procedure_phrase_as_status_query(client):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 车辆手续收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991002"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 手续客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"车架号 {frame_number} 手续办到哪了？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_status_query"
    assert frame_number in body["message"]
    assert "AI 手续客户" in body["message"]
    assert "当前：" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_vehicle_status_follow_up(client):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 上下文手续收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991003"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 上下文手续客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"车架号 {frame_number} 手续办到哪了？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert frame_number in first_body["message"]

        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这辆车手续办到哪了？",
                "conversation_id": first_body["conversation_id"],
            },
        )
    finally:
        monkeypatch.undo()

    assert second_res.status_code == 200
    body = second_res.json()
    assert body["intent"] == "vehicle_status_query"
    assert frame_number in body["message"]
    assert "AI 上下文手续客户" in body["message"]
    assert "没找到相关车辆状态记录" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_uses_page_resource_id_for_vehicle_status_query(client):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 页面上下文手续账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991013"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 页面上下文手续客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这辆车手续办到哪了？",
                "context": json.dumps(
                    {
                        "current_path": "/vehicle-status",
                        "resource_type": "vehicle_unit",
                        "resource_id": frame_number,
                        "filters": {"frame_number": frame_number},
                    }
                ),
            },
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_status_query"
    assert frame_number in body["message"]
    assert "AI 页面上下文手续客户" in body["message"]
    assert "没找到相关车辆状态记录" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_binds_vehicle_owner_after_confirmation(client, db_session):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 车主绑定收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991006"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 资料客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": False}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    owner_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "AI 资料客户",
            "roles": ["客户"],
            "phone": "13900009906",
            "status": "启用",
        },
    )
    assert owner_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"把车架号 {frame_number} 的车主资料绑定AI 资料客户"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        await db_session.refresh(before_confirm)
        assert before_confirm.owner_counterparty_id is None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "vehicle_owner_bind"
    assert "绑定车主资料" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "车主档案：AI 资料客户" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_owner_bind"
    assert "已绑定车主资料" in body["message"]
    assert "车主档案：AI 资料客户" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    await db_session.refresh(updated)
    assert str(updated.owner_counterparty_id) == owner_res.json()["id"]


@pytest.mark.asyncio
async def test_main_agent_owner_bind_asks_for_missing_fields(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "绑定车主资料"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_owner_bind"
    assert "还不能绑定车主资料" in body["message"]
    assert "要绑定车主资料的车辆或车架号" in body["message"]
    assert "客户/车主档案" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_owner_bind_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-owner-bind-repair-pending-fields"
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 车主恢复收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991016"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 恢复资料客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": False}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    owner_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "AI 恢复资料客户",
            "roles": ["客户"],
            "phone": "13900009916",
            "status": "启用",
        },
    )
    assert owner_res.status_code == 201

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "绑定车主资料":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "绑定车主资料", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"车架号 {frame_number}，车主资料绑定AI 恢复资料客户",
                "conversation_id": conversation_id,
            },
        )
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        await db_session.refresh(before_confirm)
        before_owner_id = before_confirm.owner_counterparty_id
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "vehicle_owner_bind"
    assert "还不能绑定车主资料" in first_body["message"]
    assert "要绑定车主资料的车辆或车架号" in first_body["message"]
    assert "客户/车主档案" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "vehicle_owner_bind"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "vehicle_owner_bind"
    assert "绑定车主资料" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "车主档案：AI 恢复资料客户" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_owner_id is None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_owner_bind"
    assert "已绑定车主资料" in body["message"]
    assert "车主档案：AI 恢复资料客户" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    await db_session.refresh(updated)
    assert str(updated.owner_counterparty_id) == owner_res.json()["id"]

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_updates_and_clears_plate_selection_schedule_after_confirmation(client, db_session):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 选号预约收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991009"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 选号预约客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": False}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    site_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "AI 选号检测场", "roles": ["检测场"], "status": "启用"},
    )
    assert site_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"给车架号 {frame_number} 预约到AI 选号检测场选号，2026-04-11 09:30"},
        )
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        await db_session.refresh(before_confirm)
        assert before_confirm.plate_selection_scheduled_at is None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
        await db_session.refresh(before_confirm)
        scheduled_at_after_confirm = before_confirm.plate_selection_scheduled_at
        site_id_after_confirm = before_confirm.plate_selection_site_id
        clear_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"取消车架号 {frame_number} 的选号预约"},
        )
        clear_confirm_res = await _confirm_assistant_action(client, clear_res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "vehicle_plate_schedule_update"
    assert "设置选号预约" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "检测场：AI 选号检测场" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_plate_schedule_update"
    assert "已更新选号预约" in body["message"]
    assert "检测场：AI 选号检测场" in body["message"]
    assert scheduled_at_after_confirm is not None
    assert str(site_id_after_confirm) == site_res.json()["id"]

    assert clear_res.status_code == 200
    clear_pending_body = clear_res.json()
    assert clear_pending_body["intent"] == "vehicle_plate_schedule_update"
    assert "清空选号预约" in clear_pending_body["message"]
    assert f"车辆：{frame_number}" in clear_pending_body["message"]

    assert clear_confirm_res.status_code == 200
    clear_body = clear_confirm_res.json()
    assert clear_body["intent"] == "vehicle_plate_schedule_update"
    assert "已清空选号预约" in clear_body["message"]
    await db_session.refresh(before_confirm)
    assert before_confirm.plate_selection_scheduled_at is None
    assert before_confirm.plate_selection_site_id is None


@pytest.mark.asyncio
async def test_main_agent_plate_schedule_asks_for_missing_fields(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "安排选号预约"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_plate_schedule_update"
    assert "还不能更新选号预约" in body["message"]
    assert "要设置选号预约的车辆或车架号" in body["message"]
    assert "选号预约时间" in body["message"]
    assert "选号预约检测场" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_plate_schedule_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-plate-schedule-repair-pending-fields"
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 选号恢复收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991019"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 选号恢复客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": False}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    site_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "AI 选号恢复检测场", "roles": ["检测场"], "status": "启用"},
    )
    assert site_res.status_code == 201

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "安排选号预约":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "安排选号预约", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"车架号 {frame_number}，预约到AI 选号恢复检测场选号，2026-04-11 09:30",
                "conversation_id": conversation_id,
            },
        )
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        await db_session.refresh(before_confirm)
        before_scheduled_at = before_confirm.plate_selection_scheduled_at
        before_site_id = before_confirm.plate_selection_site_id
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "vehicle_plate_schedule_update"
    assert "还不能更新选号预约" in first_body["message"]
    assert "要设置选号预约的车辆或车架号" in first_body["message"]
    assert "选号预约时间" in first_body["message"]
    assert "选号预约检测场" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "vehicle_plate_schedule_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "vehicle_plate_schedule_update"
    assert "设置选号预约" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "检测场：AI 选号恢复检测场" in pending_body["message"]
    assert "预约时间：" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_scheduled_at is None
    assert before_site_id is None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_plate_schedule_update"
    assert "已更新选号预约" in body["message"]
    assert "检测场：AI 选号恢复检测场" in body["message"]
    assert "预约时间：" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    await db_session.refresh(updated)
    assert updated.plate_selection_scheduled_at is not None
    assert str(updated.plate_selection_site_id) == site_res.json()["id"]

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_answers_pending_inspection_vehicle_question(client):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 待验车查询收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991016"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 待验车客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": True}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "待验车车辆有哪些？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_inspection_pending_query"
    assert "找到 1 辆待安排验车车辆" in body["message"]
    assert frame_number in body["message"]
    assert "AI 待验车客户" in body["message"]
    assert "确认后我再提交" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_inspection_task_question(client):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 查询验车任务收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991015"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 查询验车任务客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": True}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    site_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "AI 查询验车检测场", "roles": ["检测场"], "status": "启用"},
    )
    assert site_res.status_code == 201
    inspector_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "个人", "name": "AI 查询验车检测人", "roles": ["检测人"], "status": "启用"},
    )
    assert inspector_res.status_code == 201
    task_res = await client.post(
        "/api/v1/inspection/tasks",
        json={
            "frame_numbers": [frame_number],
            "inspection_site_id": site_res.json()["id"],
            "inspector_id": inspector_res.json()["id"],
            "scheduled_at": "2026-04-12T09:30:00Z",
        },
    )
    assert task_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "有哪些验车任务？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_inspection_task_query"
    assert "找到 1 个验车任务" in body["message"]
    assert task_res.json()["task_no"] in body["message"]
    assert "AI 查询验车检测场" in body["message"]
    assert "AI 查询验车检测人" in body["message"]
    assert "已安排" in body["message"]
    assert "确认后我再提交" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_creates_inspection_task_after_confirmation(client, db_session):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 安排验车收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991005"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 安排验车客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": True}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    site_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "AI 验车检测场", "roles": ["检测场"], "status": "启用"},
    )
    assert site_res.status_code == 201
    inspector_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "个人", "name": "AI 验车检测人", "roles": ["检测人"], "status": "启用"},
    )
    assert inspector_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"把车架号 {frame_number} 安排到AI 验车检测场验车，检测人AI 验车检测人，2026-04-11 09:30",
            },
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        await db_session.refresh(before_confirm)
        assert before_confirm.inspection_status == "pending"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "vehicle_inspection_task_create"
    assert "安排验车任务" in pending_body["message"]
    assert frame_number in pending_body["message"]
    assert "检测场：AI 验车检测场" in pending_body["message"]
    assert "检测人：AI 验车检测人" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_inspection_task_create"
    assert "已安排验车任务" in body["message"]
    assert "车辆数：1 辆" in body["message"]
    assert "检测场：AI 验车检测场" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    await db_session.refresh(updated)
    assert updated.inspection_status == "scheduled"
    assert updated.current_inspection_task_id is not None


@pytest.mark.asyncio
async def test_main_agent_uses_page_frame_numbers_for_inspection_task_create(client, db_session):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 页面验车收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6T00000000992005", "L6T00000000992006"]
    await confirm_stock_in(client, sku_id, frame_numbers)
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 页面验车客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_price": 4399,
                    "frame_numbers": frame_numbers,
                    "vehicle_unit_inputs": [
                        {"needs_plate": True, "needs_inspection": True},
                        {"needs_plate": True, "needs_inspection": True},
                    ],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    site_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "AI 验车检测场", "roles": ["检测场"], "status": "启用"},
    )
    assert site_res.status_code == 201
    inspector_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "个人", "name": "AI 验车检测人", "roles": ["检测人"], "status": "启用"},
    )
    assert inspector_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "把这些车安排到AI 验车检测场验车，检测人AI 验车检测人，2026-04-11 09:30",
                "context": json.dumps(
                    {
                        "current_path": "/inspection?tab=pending",
                        "resource_type": "vehicle_unit",
                        "resource_id": None,
                        "filters": {"frame_numbers": frame_numbers, "workflow": "inspection_pending"},
                    }
                ),
            },
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number.in_(frame_numbers)))
        ).scalars().all()
        assert {unit.inspection_status for unit in before_confirm} == {"pending"}
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "vehicle_inspection_task_create"
    assert "安排验车任务" in pending_body["message"]
    assert frame_numbers[0] in pending_body["message"]
    assert frame_numbers[1] in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_inspection_task_create"
    assert "已安排验车任务" in body["message"]
    assert "车辆数：2 辆" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number.in_(frame_numbers)))
    ).scalars().all()
    assert {unit.inspection_status for unit in updated} == {"scheduled"}
    assert all(unit.current_inspection_task_id is not None for unit in updated)


@pytest.mark.asyncio
async def test_main_agent_inspection_task_asks_for_missing_fields(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "安排验车"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_inspection_task_create"
    assert "还不能安排验车任务" in body["message"]
    assert "要安排验车的车辆或车架号" in body["message"]
    assert "检测场" in body["message"]
    assert "检测人" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_inspection_task_create_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-inspection-task-create-repair-pending-fields"
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 恢复验车收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000993005"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 恢复验车客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": True}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    site_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "AI 恢复验车检测场", "roles": ["检测场"], "status": "启用"},
    )
    assert site_res.status_code == 201
    inspector_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "个人", "name": "AI 恢复验车检测人", "roles": ["检测人"], "status": "启用"},
    )
    assert inspector_res.status_code == 201

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "安排验车":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "安排验车", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"车架号 {frame_number}，安排到AI 恢复验车检测场，检测人AI 恢复验车检测人，2026-04-11 09:30",
                "conversation_id": conversation_id,
            },
        )
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        await db_session.refresh(before_confirm)
        before_inspection_status = before_confirm.inspection_status
        before_task_id = before_confirm.current_inspection_task_id
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "vehicle_inspection_task_create"
    assert "还不能安排验车任务" in first_body["message"]
    assert "要安排验车的车辆或车架号" in first_body["message"]
    assert "检测场" in first_body["message"]
    assert "检测人" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "vehicle_inspection_task_create"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "vehicle_inspection_task_create"
    assert "安排验车任务" in pending_body["message"]
    assert frame_number in pending_body["message"]
    assert "检测场：AI 恢复验车检测场" in pending_body["message"]
    assert "检测人：AI 恢复验车检测人" in pending_body["message"]
    assert "预约时间：" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_inspection_status == "pending"
    assert before_task_id is None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_inspection_task_create"
    assert "已安排验车任务" in body["message"]
    assert "车辆数：1 辆" in body["message"]
    assert "检测场：AI 恢复验车检测场" in body["message"]
    assert "检测人：AI 恢复验车检测人" in body["message"]
    assert "预约时间：" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    await db_session.refresh(updated)
    assert updated.inspection_status == "scheduled"
    assert updated.current_inspection_task_id is not None

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_cancels_inspection_after_confirmation(client, db_session):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 取消验车收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991006"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 取消验车客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": True}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    site_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "AI 验车检测场", "roles": ["检测场"], "status": "启用"},
    )
    assert site_res.status_code == 201
    inspector_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "个人", "name": "AI 验车检测人", "roles": ["检测人"], "status": "启用"},
    )
    assert inspector_res.status_code == 201
    task_res = await client.post(
        "/api/v1/inspection/tasks",
        json={
            "frame_numbers": [frame_number],
            "inspection_site_id": site_res.json()["id"],
            "inspector_id": inspector_res.json()["id"],
            "scheduled_at": "2026-04-11T09:30:00Z",
        },
    )
    assert task_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"取消车架号 {frame_number} 的验车预约"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        await db_session.refresh(before_confirm)
        assert before_confirm.inspection_status == "scheduled"
        assert before_confirm.current_inspection_task_id is not None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "vehicle_inspection_cancel"
    assert "取消验车预约" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_inspection_cancel"
    assert "已取消验车预约" in body["message"]
    assert f"车架号：{frame_number}" in body["message"]
    assert "验车状态：待安排" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    await db_session.refresh(updated)
    assert updated.inspection_status == "pending"
    assert updated.current_inspection_task_id is None


@pytest.mark.asyncio
async def test_main_agent_inspection_cancel_asks_for_missing_vehicle(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "取消验车预约"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_inspection_cancel"
    assert "还不能取消验车预约" in body["message"]
    assert "要取消验车预约的车辆或车架号" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_inspection_cancel_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-inspection-cancel-repair-pending-fields"
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 取消验车恢复账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991049"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 取消验车恢复客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": True}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    site_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "AI 取消验车恢复检测场", "roles": ["检测场"], "status": "启用"},
    )
    assert site_res.status_code == 201
    inspector_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "个人", "name": "AI 取消验车恢复检测人", "roles": ["检测人"], "status": "启用"},
    )
    assert inspector_res.status_code == 201
    task_res = await client.post(
        "/api/v1/inspection/tasks",
        json={
            "frame_numbers": [frame_number],
            "inspection_site_id": site_res.json()["id"],
            "inspector_id": inspector_res.json()["id"],
            "scheduled_at": "2026-04-11T09:30:00Z",
        },
    )
    assert task_res.status_code == 200

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "取消验车预约":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "取消验车预约", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"车架号 {frame_number}",
                "conversation_id": conversation_id,
            },
        )
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        await db_session.refresh(before_confirm)
        before_inspection_status = before_confirm.inspection_status
        before_task_id = before_confirm.current_inspection_task_id
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "vehicle_inspection_cancel"
    assert "还不能取消验车预约" in first_body["message"]
    assert "要取消验车预约的车辆或车架号" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "vehicle_inspection_cancel"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "vehicle_inspection_cancel"
    assert "取消验车预约" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_inspection_status == "scheduled"
    assert before_task_id is not None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_inspection_cancel"
    assert "已取消验车预约" in body["message"]
    assert f"车架号：{frame_number}" in body["message"]
    assert "验车状态：待安排" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    await db_session.refresh(updated)
    assert updated.inspection_status == "pending"
    assert updated.current_inspection_task_id is None

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_submits_inspection_result_after_confirmation(client, db_session):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 验车结果收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991004"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 验车客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": True}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    site_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "AI 验车检测场", "roles": ["检测场"], "status": "启用"},
    )
    assert site_res.status_code == 201
    inspector_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "个人", "name": "AI 验车检测人", "roles": ["检测人"], "status": "启用"},
    )
    assert inspector_res.status_code == 201
    task_res = await client.post(
        "/api/v1/inspection/tasks",
        json={
            "frame_numbers": [frame_number],
            "inspection_site_id": site_res.json()["id"],
            "inspector_id": inspector_res.json()["id"],
            "scheduled_at": "2026-04-11T09:30:00Z",
        },
    )
    assert task_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"车架号 {frame_number} 验车通过了"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        await db_session.refresh(before_confirm)
        assert before_confirm.inspection_status == "scheduled"
        assert before_confirm.current_inspection_task_id is not None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "vehicle_inspection_result_update"
    assert "提交验车结果" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "结果：通过" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_inspection_result_update"
    assert "已提交验车结果：通过" in body["message"]
    assert "任务状态：已完成" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    await db_session.refresh(updated)
    assert updated.inspection_status == "passed"
    assert updated.current_inspection_task_id is None


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_inspection_result_update(client, db_session):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 上下文验车收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991025"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 上下文验车客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": True}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    site_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "AI 上下文验车检测场", "roles": ["检测场"], "status": "启用"},
    )
    assert site_res.status_code == 201
    inspector_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "个人", "name": "AI 上下文验车检测人", "roles": ["检测人"], "status": "启用"},
    )
    assert inspector_res.status_code == 201
    task_res = await client.post(
        "/api/v1/inspection/tasks",
        json={
            "frame_numbers": [frame_number],
            "inspection_site_id": site_res.json()["id"],
            "inspector_id": inspector_res.json()["id"],
            "scheduled_at": "2026-04-11T09:30:00Z",
        },
    )
    assert task_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"车架号 {frame_number} 手续办到哪了？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert frame_number in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这台车验车通过了",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        await db_session.refresh(before_confirm)
        assert before_confirm.inspection_status == "scheduled"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "vehicle_inspection_result_update"
    assert "提交验车结果" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "结果：通过" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_inspection_result_update"
    assert "已提交验车结果：通过" in body["message"]
    assert f"车架号：{frame_number}" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    await db_session.refresh(updated)
    assert updated.inspection_status == "passed"


@pytest.mark.asyncio
async def test_main_agent_reverts_inspection_result_after_confirmation(client, db_session):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 撤销验车收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991007"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 撤销验车客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": True}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    site_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "AI 验车检测场", "roles": ["检测场"], "status": "启用"},
    )
    assert site_res.status_code == 201
    inspector_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "个人", "name": "AI 验车检测人", "roles": ["检测人"], "status": "启用"},
    )
    assert inspector_res.status_code == 201
    task_res = await client.post(
        "/api/v1/inspection/tasks",
        json={
            "frame_numbers": [frame_number],
            "inspection_site_id": site_res.json()["id"],
            "inspector_id": inspector_res.json()["id"],
            "scheduled_at": "2026-04-11T09:30:00Z",
        },
    )
    assert task_res.status_code == 200
    result_res = await client.post(
        f"/api/v1/inspection/tasks/{task_res.json()['id']}/results",
        json={"items": [{"frame_number": frame_number, "result": "passed"}]},
    )
    assert result_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"撤销车架号 {frame_number} 的验车结果"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        await db_session.refresh(before_confirm)
        assert before_confirm.inspection_status == "passed"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "vehicle_inspection_result_revert"
    assert "撤销验车结果" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_inspection_result_revert"
    assert "已撤销验车结果" in body["message"]
    assert f"车架号：{frame_number}" in body["message"]
    assert "验车状态：待安排" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    await db_session.refresh(updated)
    assert updated.inspection_status == "pending"
    assert updated.current_inspection_task_id is None


@pytest.mark.asyncio
async def test_main_agent_inspection_result_revert_asks_for_missing_vehicle(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "撤销验车结果"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_inspection_result_revert"
    assert "还不能撤销验车结果" in body["message"]
    assert "要撤销验车结果的车辆或车架号" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_inspection_result_revert_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-inspection-result-revert-repair-pending-fields"
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 撤销验车恢复账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991047"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 撤销验车恢复客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": True}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    site_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "AI 撤销验车恢复检测场", "roles": ["检测场"], "status": "启用"},
    )
    assert site_res.status_code == 201
    inspector_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "个人", "name": "AI 撤销验车恢复检测人", "roles": ["检测人"], "status": "启用"},
    )
    assert inspector_res.status_code == 201
    task_res = await client.post(
        "/api/v1/inspection/tasks",
        json={
            "frame_numbers": [frame_number],
            "inspection_site_id": site_res.json()["id"],
            "inspector_id": inspector_res.json()["id"],
            "scheduled_at": "2026-04-11T09:30:00Z",
        },
    )
    assert task_res.status_code == 200
    result_res = await client.post(
        f"/api/v1/inspection/tasks/{task_res.json()['id']}/results",
        json={"items": [{"frame_number": frame_number, "result": "passed"}]},
    )
    assert result_res.status_code == 200

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "撤销验车结果":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "撤销验车结果", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"车架号 {frame_number}",
                "conversation_id": conversation_id,
            },
        )
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        await db_session.refresh(before_confirm)
        before_inspection_status = before_confirm.inspection_status
        before_task_id = before_confirm.current_inspection_task_id
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "vehicle_inspection_result_revert"
    assert "还不能撤销验车结果" in first_body["message"]
    assert "要撤销验车结果的车辆或车架号" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "vehicle_inspection_result_revert"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "vehicle_inspection_result_revert"
    assert "撤销验车结果" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_inspection_status == "passed"
    assert before_task_id is None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_inspection_result_revert"
    assert "已撤销验车结果" in body["message"]
    assert f"车架号：{frame_number}" in body["message"]
    assert "验车状态：待安排" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    await db_session.refresh(updated)
    assert updated.inspection_status == "pending"
    assert updated.current_inspection_task_id is None

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_inspection_result_asks_for_missing_vehicle(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这台车验车通过了"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_inspection_result_update"
    assert "还不能提交验车结果" in body["message"]
    assert "要提交验车结果的车辆或车架号" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_inspection_result_update_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-inspection-result-update-repair-pending-fields"
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 验车结果恢复账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991044"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 验车结果恢复客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": True}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    site_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "AI 验车结果恢复检测场", "roles": ["检测场"], "status": "启用"},
    )
    assert site_res.status_code == 201
    inspector_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "个人", "name": "AI 验车结果恢复检测人", "roles": ["检测人"], "status": "启用"},
    )
    assert inspector_res.status_code == 201
    task_res = await client.post(
        "/api/v1/inspection/tasks",
        json={
            "frame_numbers": [frame_number],
            "inspection_site_id": site_res.json()["id"],
            "inspector_id": inspector_res.json()["id"],
            "scheduled_at": "2026-04-11T09:30:00Z",
        },
    )
    assert task_res.status_code == 200

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "这台车验车通过了":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这台车验车通过了", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"车架号 {frame_number}",
                "conversation_id": conversation_id,
            },
        )
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        await db_session.refresh(before_confirm)
        before_inspection_status = before_confirm.inspection_status
        before_task_id = before_confirm.current_inspection_task_id
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "vehicle_inspection_result_update"
    assert "还不能提交验车结果" in first_body["message"]
    assert "要提交验车结果的车辆或车架号" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "vehicle_inspection_result_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "vehicle_inspection_result_update"
    assert "提交验车结果" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "结果：通过" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_inspection_status == "scheduled"
    assert before_task_id is not None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_inspection_result_update"
    assert "已提交验车结果：通过" in body["message"]
    assert f"车架号：{frame_number}" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    await db_session.refresh(updated)
    assert updated.inspection_status == "passed"

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_answers_plate_vehicle_question(client):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 上牌车辆查询收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991017"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 待选号客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": False}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "待选号车辆有哪些？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_plate_query"
    assert "找到 1 辆待选号车辆" in body["message"]
    assert frame_number in body["message"]
    assert "AI 待选号客户" in body["message"]
    assert "上牌状态：待选号" in body["message"]
    assert "确认后我再提交" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_records_plate_number_after_confirmation(client, db_session):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 上牌收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991003"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 上牌客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": False}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"车架号 {frame_number} 车牌号沪A08811上好了"},
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        assert before_confirm.plate_status == "pending"
        assert before_confirm.plate_number is None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "vehicle_plate_update"
    assert "登记车牌号并标记已上牌" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "车牌号：沪A08811" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_plate_update"
    assert "已更新车辆上牌进度" in body["message"]
    assert "上牌状态：已上牌" in body["message"]
    assert "车牌号：沪A08811" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    assert updated.plate_status == "plated"
    assert updated.plate_number == "沪A08811"


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_plate_update(client, db_session):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 上下文上牌收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991026"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 上下文上牌客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": False}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"车架号 {frame_number} 手续办到哪了？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert frame_number in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这辆车车牌号沪A18812上好了",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        assert before_confirm.plate_status == "pending"
        assert before_confirm.plate_number is None
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "vehicle_plate_update"
    assert "登记车牌号并标记已上牌" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "车牌号：沪A18812" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_plate_update"
    assert "已更新车辆上牌进度" in body["message"]
    assert "上牌状态：已上牌" in body["message"]
    assert "车牌号：沪A18812" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    assert updated.plate_status == "plated"
    assert updated.plate_number == "沪A18812"


@pytest.mark.asyncio
async def test_main_agent_reverts_plate_shipment_after_confirmation(client, db_session):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 撤销号牌邮寄账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991008"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 撤销号牌邮寄客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": False}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    plate_res = await client.post(
        f"/api/v1/inspection/vehicle-units/{frame_number}/plate",
        json={"plate_number": "沪A09908"},
    )
    assert plate_res.status_code == 200
    ship_res = await client.post(f"/api/v1/inspection/vehicle-units/{frame_number}/ship-plate")
    assert ship_res.status_code == 200
    assert ship_res.json()["plate_status"] == "shipped"

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"撤销车架号 {frame_number} 的号牌邮寄"},
        )
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        assert before_confirm.plate_status == "shipped"
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "vehicle_plate_revert"
    assert "撤销号牌邮寄，退回已上牌" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_plate_revert"
    assert "已回退车辆上牌进度" in body["message"]
    assert "上牌状态：已上牌" in body["message"]
    assert "车牌号：沪A09908" in body["message"]

    await db_session.refresh(before_confirm)
    assert before_confirm.plate_status == "plated"
    assert before_confirm.plate_number == "沪A09908"


@pytest.mark.asyncio
async def test_main_agent_plate_update_asks_for_missing_vehicle(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这辆车上牌好了"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_plate_update"
    assert "还不能更新车辆上牌进度" in body["message"]
    assert "要更新上牌进度的车辆或车架号" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_plate_update_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-plate-update-repair-pending-fields"
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 上牌恢复收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991036"
    plate_number = "沪A28812"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 上牌恢复客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": False}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "这辆车上牌好了":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这辆车上牌好了", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"车架号 {frame_number}，车牌号{plate_number}",
                "conversation_id": conversation_id,
            },
        )
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        await db_session.refresh(before_confirm)
        before_plate_status = before_confirm.plate_status
        before_plate_number = before_confirm.plate_number
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "vehicle_plate_update"
    assert "还不能更新车辆上牌进度" in first_body["message"]
    assert "要更新上牌进度的车辆或车架号" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "vehicle_plate_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "vehicle_plate_update"
    assert "登记车牌号并标记已上牌" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert f"车牌号：{plate_number}" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_plate_status == "pending"
    assert before_plate_number is None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_plate_update"
    assert "已更新车辆上牌进度" in body["message"]
    assert "上牌状态：已上牌" in body["message"]
    assert f"车牌号：{plate_number}" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    await db_session.refresh(updated)
    assert updated.plate_status == "plated"
    assert updated.plate_number == plate_number

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_plate_revert_asks_for_missing_vehicle_and_action(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "撤销上牌进度"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_plate_revert"
    assert "还不能回退车辆上牌进度" in body["message"]
    assert "要回退上牌进度的车辆或车架号" in body["message"]
    assert "要回退的上牌进度" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_plate_revert_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-plate-revert-repair-pending-fields"
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 回退上牌恢复账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991038"
    plate_number = "沪A29908"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 回退上牌恢复客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": False}],
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    plate_res = await client.post(
        f"/api/v1/inspection/vehicle-units/{frame_number}/plate",
        json={"plate_number": plate_number},
    )
    assert plate_res.status_code == 200
    ship_res = await client.post(f"/api/v1/inspection/vehicle-units/{frame_number}/ship-plate")
    assert ship_res.status_code == 200
    assert ship_res.json()["plate_status"] == "shipped"

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "撤销上牌进度":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "撤销上牌进度", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"车架号 {frame_number}，撤销号牌邮寄",
                "conversation_id": conversation_id,
            },
        )
        before_confirm = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        await db_session.refresh(before_confirm)
        before_plate_status = before_confirm.plate_status
        before_plate_number = before_confirm.plate_number
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "vehicle_plate_revert"
    assert "还不能回退车辆上牌进度" in first_body["message"]
    assert "要回退上牌进度的车辆或车架号" in first_body["message"]
    assert "要回退的上牌进度" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "vehicle_plate_revert"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "vehicle_plate_revert"
    assert "撤销号牌邮寄，退回已上牌" in pending_body["message"]
    assert f"车辆：{frame_number}" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_plate_status == "shipped"
    assert before_plate_number == plate_number

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "vehicle_plate_revert"
    assert "已回退车辆上牌进度" in body["message"]
    assert "上牌状态：已上牌" in body["message"]
    assert f"车牌号：{plate_number}" in body["message"]

    updated = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    await db_session.refresh(updated)
    assert updated.plate_status == "plated"
    assert updated.plate_number == plate_number

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_creates_purchase_order_draft(client, db_session):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我生成采购草稿，供应商是测试供应商，金戈150-409D5 银白 2 辆，进价2600",
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_order_draft"
    assert "我准备执行这个操作" in pending_body["message"]
    assert "创建采购下单草稿" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_order_draft"
    assert "已创建采购下单草稿" in body["message"]
    assert "可以告诉我确认这张采购草稿" in body["message"]

    order = (
        await db_session.execute(
            select(PurchaseOrder).where(
                PurchaseOrder.supplier_name == "测试供应商",
                PurchaseOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.total_quantity == 2
    assert float(order.total_amount) == 5200


@pytest.mark.asyncio
async def test_main_agent_uses_purchase_order_form_context_to_create_draft(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    page_context = {
        "current_path": "/purchase-order",
        "resource_type": "purchase_order_form",
        "filters": {
            "supplier_name": "页面采购供应商",
            "remark": "页面备注",
            "purchase_order_form_items": [
                {
                    "sku_id": sku_id,
                    "product_query": vehicle["model_name"],
                    "color": "银白",
                    "quantity": 2,
                    "unit_cost": 2600,
                    "remark": "首批订货",
                }
            ],
        },
    }

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这单先存草稿",
                "context": json.dumps(page_context, ensure_ascii=False),
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_order_draft"
    assert "创建采购下单草稿" in pending_body["message"]
    assert "供应商：页面采购供应商" in pending_body["message"]
    assert f"1. {vehicle['model_name']} 银白 x 2，进价 2600" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_order_draft"
    assert "已创建采购下单草稿" in body["message"]
    assert "供应商：页面采购供应商" in body["message"]

    order = (
        await db_session.execute(
            select(PurchaseOrder).where(
                PurchaseOrder.supplier_name == "页面采购供应商",
                PurchaseOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.total_quantity == 2
    assert float(order.total_amount) == 5200
    finance_records = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_no == order.order_no)
        )
    ).scalars().all()
    assert finance_records == []


@pytest.mark.asyncio
async def test_main_agent_updates_purchase_order_draft_after_confirmation(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    purchase_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_name": "测试供应商",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_res.status_code == 201
    purchase_order = purchase_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"把采购草稿 {purchase_order['order_no']} 的金戈数量改成3辆"},
        )
        before_confirm_res = await client.get(f"/api/v1/purchase-orders/{purchase_order['id']}")
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_order_draft_update"
    assert "修改采购下单草稿" in pending_body["message"]
    assert "只更新草稿" in pending_body["message"]
    assert before_confirm_res.status_code == 200
    assert before_confirm_res.json()["total_quantity"] == 2
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_order_draft_update"
    assert "已更新采购下单草稿" in body["message"]
    assert "不会确认下单" in body["message"]

    detail_res = await client.get(f"/api/v1/purchase-orders/{purchase_order['id']}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["status"] == "草稿"
    assert detail["total_quantity"] == 3
    assert float(detail["total_amount"]) == 7800
    finance_records = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_no == purchase_order["order_no"])
        )
    ).scalars().all()
    assert finance_records == []


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_purchase_order_draft_update(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    purchase_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_name": "上下文采购草稿供应商",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_res.status_code == 201
    purchase_order = purchase_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "最近有哪些采购单据？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert purchase_order["order_no"] in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "把这张采购草稿数量改成3辆",
                "conversation_id": first_body["conversation_id"],
            },
        )
        before_confirm_res = await client.get(f"/api/v1/purchase-orders/{purchase_order['id']}")
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_order_draft_update"
    assert "修改采购下单草稿" in pending_body["message"]
    assert purchase_order["order_no"] in pending_body["message"]
    assert before_confirm_res.status_code == 200
    assert before_confirm_res.json()["total_quantity"] == 2

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_order_draft_update"
    assert "已更新采购下单草稿" in body["message"]
    assert purchase_order["order_no"] in body["message"]

    detail_res = await client.get(f"/api/v1/purchase-orders/{purchase_order['id']}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["status"] == "草稿"
    assert detail["total_quantity"] == 3
    assert float(detail["total_amount"]) == 7800


@pytest.mark.asyncio
async def test_main_agent_purchase_order_draft_update_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "修改采购草稿"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_order_draft_update"
    assert "还不能更新采购草稿" in body["message"]
    assert "要修改的采购草稿或单号" in body["message"]
    assert "要修改的内容" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_purchase_order_draft_update_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-purchase-order-draft-update-repair-pending-fields"
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    purchase_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_name": "测试供应商",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_res.status_code == 201
    purchase_order = purchase_res.json()

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "修改采购草稿":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "修改采购草稿", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"{purchase_order['order_no']}，金戈数量改成3辆",
                "conversation_id": conversation_id,
            },
        )
        before_confirm_res = await client.get(f"/api/v1/purchase-orders/{purchase_order['id']}")
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "purchase_order_draft_update"
    assert "还不能更新采购草稿" in first_body["message"]
    assert "要修改的采购草稿或单号" in first_body["message"]
    assert "要修改的内容" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "purchase_order_draft_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "purchase_order_draft_update"
    assert "操作：修改采购下单草稿" in pending_body["message"]
    assert f"单据：{purchase_order['order_no']}" in pending_body["message"]
    assert "金戈" in pending_body["message"]
    assert "x 3" in pending_body["message"]
    assert "只更新草稿" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm_res.status_code == 200
    assert before_confirm_res.json()["total_quantity"] == 2

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_order_draft_update"
    assert "已更新采购下单草稿" in body["message"]
    assert "不会确认下单" in body["message"]

    detail_res = await client.get(f"/api/v1/purchase-orders/{purchase_order['id']}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["status"] == "草稿"
    assert detail["total_quantity"] == 3
    assert float(detail["total_amount"]) == 7800
    finance_records = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_no == purchase_order["order_no"])
        )
    ).scalars().all()
    assert finance_records == []

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_confirms_purchase_order_draft_after_confirmation(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    purchase_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_name": "测试供应商",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_res.status_code == 201
    purchase_order = purchase_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"确认采购单 {purchase_order['order_no']}"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_order_confirm"
    assert "确认采购下单" in pending_body["message"]
    assert purchase_order["order_no"] in pending_body["message"]
    assert "生成未结清应付记录" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_order_confirm"
    assert "已确认采购下单" in body["message"]
    assert purchase_order["order_no"] in body["message"]
    assert "状态：已下单" in body["message"]
    assert "已生成未结清应付记录" in body["message"]

    order = await db_session.get(PurchaseOrder, uuid.UUID(purchase_order["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已下单"
    finance_record = (
        await db_session.execute(
            select(FinancialRecord).where(
                FinancialRecord.related_order_no == purchase_order["order_no"],
                FinancialRecord.related_order_type == "采购下单",
            )
        )
    ).scalar_one()
    assert finance_record.entry_type == "支出"
    assert finance_record.status == "未结清"
    assert float(finance_record.reference_amount) == 5200


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_purchase_order_confirm(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    purchase_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_name": "上下文确认采购草稿供应商",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_res.status_code == 201
    purchase_order = purchase_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "最近有哪些采购单据？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert purchase_order["order_no"] in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "确认这张采购草稿",
                "conversation_id": first_body["conversation_id"],
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_order_confirm"
    assert "确认采购下单" in pending_body["message"]
    assert purchase_order["order_no"] in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_order_confirm"
    assert "已确认采购下单" in body["message"]
    assert purchase_order["order_no"] in body["message"]
    assert "状态：已下单" in body["message"]

    order = await db_session.get(PurchaseOrder, uuid.UUID(purchase_order["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已下单"


@pytest.mark.asyncio
async def test_main_agent_creates_stock_in_draft_from_text_after_confirmation(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778491"

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": (
                    "帮我做一张入库草稿，供应商是测试供应商，仓库主仓库，"
                    f"金戈150-409D5 银白 1 辆，进价2600，车架号 {frame_number}"
                ),
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "stock_in_draft"
    assert "我准备执行这个操作" in pending_body["message"]
    assert "创建入库草稿" in pending_body["message"]
    assert "只保存草稿" in pending_body["message"]
    assert "不增加库存" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_in_draft"
    assert "已创建入库草稿" in body["message"]
    assert "不会增加库存" in body["message"]
    assert "确认这张入库草稿" in body["message"]

    order = (
        await db_session.execute(
            select(StockInOrder).where(
                StockInOrder.supplier_name == "测试供应商",
                StockInOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.total_quantity == 1
    assert float(order.total_amount) == 2600

    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 0
    unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one_or_none()
    assert unit is None


@pytest.mark.asyncio
async def test_main_agent_uses_stock_in_form_context_to_create_draft(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778991"

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    page_context = {
        "current_path": "/stock-in",
        "resource_type": "stock_in_form",
        "filters": {
            "supplier_name": "页面入库供应商",
            "warehouse_name": "主仓库",
            "stock_in_form_items": [
                {
                    "sku_id": sku_id,
                    "product_query": vehicle["model_name"],
                    "color": "银白",
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    }

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这单先存草稿",
                "context": json.dumps(page_context, ensure_ascii=False),
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "stock_in_draft"
    assert "创建入库草稿" in pending_body["message"]
    assert "供应商：页面入库供应商" in pending_body["message"]
    assert f"1. {vehicle['model_name']} 银白 x 1，进价 2600" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_in_draft"
    assert "已创建入库草稿" in body["message"]
    assert "供应商：页面入库供应商" in body["message"]

    order = (
        await db_session.execute(
            select(StockInOrder).where(
                StockInOrder.supplier_name == "页面入库供应商",
                StockInOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.total_quantity == 1
    assert float(order.total_amount) == 2600

    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 0
    unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one_or_none()
    assert unit is None


@pytest.mark.asyncio
async def test_main_agent_stock_in_draft_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我做一张入库单"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "stock_in_draft"
    assert "还不能创建入库草稿" in body["message"]
    assert "供应商" in body["message"]
    assert "入库明细" in body["message"]
    orders = (await db_session.execute(select(StockInOrder))).scalars().all()
    assert orders == []


@pytest.mark.asyncio
async def test_main_agent_resumes_stock_in_draft_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-stock-in-draft-repair-pending-fields"
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778497"

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "帮我生成入库草稿":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我生成入库草稿", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"测试供应商，仓库主仓库，金戈150-409D5 银白一辆，进价2600，车架号 {frame_number}",
                "conversation_id": conversation_id,
            },
        )
        before_confirm_sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
        assert before_confirm_sku is not None
        await db_session.refresh(before_confirm_sku)
        before_stock = before_confirm_sku.stock
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "stock_in_draft"
    assert "还不能创建入库草稿" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "stock_in_draft"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "stock_in_draft"
    assert "操作：创建入库草稿" in pending_body["message"]
    assert "供应商：测试供应商" in pending_body["message"]
    assert "仓库：主仓库" in pending_body["message"]
    assert "1. 金戈150-409D5 银白 x 1，进价 2600" in pending_body["message"]
    assert "只保存草稿" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_stock == 0

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_in_draft"
    assert "已创建入库草稿" in body["message"]
    assert "不会增加库存" in body["message"]

    order = (
        await db_session.execute(
            select(StockInOrder).where(
                StockInOrder.supplier_name == "测试供应商",
                StockInOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.warehouse_name == "主仓库"
    assert order.total_quantity == 1
    assert float(order.total_amount) == 2600
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 0
    unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one_or_none()
    assert unit is None

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_updates_stock_in_draft_after_confirmation(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778492"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders",
        json={
            "supplier_name": "测试供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_in = stock_in_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"给入库单 {stock_in['order_no']} 补车架号 {frame_number}"},
        )
        before_confirm_res = await client.get(f"/api/v1/stock-in-orders/{stock_in['id']}")
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "stock_in_draft_update"
    assert "修改入库草稿" in pending_body["message"]
    assert "只更新草稿" in pending_body["message"]
    assert before_confirm_res.status_code == 200
    assert before_confirm_res.json()["items"][0]["frame_numbers"] == []
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_in_draft_update"
    assert "已更新入库草稿" in body["message"]
    assert "不会增加库存" in body["message"]

    detail_res = await client.get(f"/api/v1/stock-in-orders/{stock_in['id']}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["status"] == "草稿"
    assert detail["items"][0]["frame_numbers"] == [frame_number]

    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 0
    unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one_or_none()
    assert unit is None


@pytest.mark.asyncio
async def test_main_agent_stock_in_draft_update_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "修改入库草稿"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "stock_in_draft_update"
    assert "还不能更新入库草稿" in body["message"]
    assert "要修改的入库草稿或单号" in body["message"]
    assert "要修改的内容" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_stock_in_draft_update_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-stock-in-draft-update-repair-pending-fields"
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778792"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders",
        json={
            "supplier_name": "测试供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_in = stock_in_res.json()

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "修改入库草稿":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "修改入库草稿", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"{stock_in['order_no']}，补车架号 {frame_number}",
                "conversation_id": conversation_id,
            },
        )
        before_confirm_res = await client.get(f"/api/v1/stock-in-orders/{stock_in['id']}")
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "stock_in_draft_update"
    assert "还不能更新入库草稿" in first_body["message"]
    assert "要修改的入库草稿或单号" in first_body["message"]
    assert "要修改的内容" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "stock_in_draft_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "stock_in_draft_update"
    assert "操作：修改入库草稿" in pending_body["message"]
    assert f"单据：{stock_in['order_no']}" in pending_body["message"]
    assert frame_number in pending_body["message"]
    assert "只更新草稿" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm_res.status_code == 200
    assert before_confirm_res.json()["items"][0]["frame_numbers"] == []

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_in_draft_update"
    assert "已更新入库草稿" in body["message"]
    assert "不会增加库存" in body["message"]

    detail_res = await client.get(f"/api/v1/stock-in-orders/{stock_in['id']}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["status"] == "草稿"
    assert detail["items"][0]["frame_numbers"] == [frame_number]

    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 0
    unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one_or_none()
    assert unit is None

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_confirms_stock_in_draft_after_confirmation(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778490"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders",
        json={
            "supplier_name": "测试供应商",
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_in = stock_in_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"确认入库单 {stock_in['order_no']}"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "stock_in_confirm"
    assert "确认入库" in pending_body["message"]
    assert stock_in["order_no"] in pending_body["message"]
    assert "增加库存" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_in_confirm"
    assert "已确认入库" in body["message"]
    assert stock_in["order_no"] in body["message"]
    assert "状态：已入库" in body["message"]
    assert "已增加库存" in body["message"]

    order = await db_session.get(StockInOrder, uuid.UUID(stock_in["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已入库"
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 1
    unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    assert unit.status == "in_stock"
    assert unit.order_no == stock_in["order_no"]


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_stock_in_confirm(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778590"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders",
        json={
            "supplier_name": "上下文入库草稿供应商",
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_in = stock_in_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "最近有哪些采购单据？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert stock_in["order_no"] in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "确认这张入库草稿",
                "conversation_id": first_body["conversation_id"],
            },
        )
        before_confirm_sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
        assert before_confirm_sku is not None
        await db_session.refresh(before_confirm_sku)
        assert before_confirm_sku.stock == 0
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "stock_in_confirm"
    assert "确认入库" in pending_body["message"]
    assert stock_in["order_no"] in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_in_confirm"
    assert "已确认入库" in body["message"]
    assert stock_in["order_no"] in body["message"]
    assert "状态：已入库" in body["message"]

    order = await db_session.get(StockInOrder, uuid.UUID(stock_in["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已入库"
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 1


@pytest.mark.asyncio
async def test_main_agent_stock_in_confirm_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "确认入库"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "stock_in_confirm"
    assert "还不能确认入库" in body["message"]
    assert "要确认的入库草稿或单号" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_stock_in_confirm_when_user_only_supplies_missing_fields(client, db_session):
    conversation_id = "assistant-stock-in-confirm-repair-pending-fields"
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778595"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders",
        json={
            "supplier_name": "补单号入库供应商",
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_in = stock_in_res.json()

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "确认入库":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "确认入库", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": stock_in["order_no"], "conversation_id": conversation_id},
        )
        before_confirm_sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
        assert before_confirm_sku is not None
        await db_session.refresh(before_confirm_sku)
        before_stock = before_confirm_sku.stock
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "stock_in_confirm"
    assert "还不能确认入库" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "stock_in_confirm"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "stock_in_confirm"
    assert "操作：确认入库" in pending_body["message"]
    assert f"单据：{stock_in['order_no']}" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_stock == 0

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_in_confirm"
    assert "已确认入库" in body["message"]
    assert stock_in["order_no"] in body["message"]
    assert "状态：已入库" in body["message"]

    order = await db_session.get(StockInOrder, uuid.UUID(stock_in["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已入库"
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 1
    unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    assert unit.status == "in_stock"
    assert unit.order_no == stock_in["order_no"]

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_marks_purchase_order_inbound_after_confirmation(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    purchase_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_name": "测试供应商",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_res.status_code == 201
    purchase_order = purchase_res.json()
    confirm_order_res = await client.post(f"/api/v1/purchase-orders/{purchase_order['id']}/confirm")
    assert confirm_order_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"把采购单 {purchase_order['order_no']} 标记已入库"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_order_mark_inbound"
    assert "标记采购单已入库" in pending_body["message"]
    assert purchase_order["order_no"] in pending_body["message"]
    assert "不增加库存" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_order_mark_inbound"
    assert "已标记采购单" in body["message"]
    assert purchase_order["order_no"] in body["message"]
    assert "状态：已入库" in body["message"]
    assert "只更新采购下单状态" in body["message"]

    order = await db_session.get(PurchaseOrder, uuid.UUID(purchase_order["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已入库"
    assert order.inbound_at is not None
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 0


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_purchase_order_mark_inbound(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    purchase_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_name": "测试供应商",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_res.status_code == 201
    purchase_order = purchase_res.json()
    confirm_order_res = await client.post(f"/api/v1/purchase-orders/{purchase_order['id']}/confirm")
    assert confirm_order_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "最近有哪些采购单据？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert first_body["intent"] == "document_list_query"
        assert purchase_order["order_no"] in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这张采购单到货了",
                "conversation_id": first_body["conversation_id"],
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_order_mark_inbound"
    assert "标记采购单已入库" in pending_body["message"]
    assert purchase_order["order_no"] in pending_body["message"]
    assert "不增加库存" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_order_mark_inbound"
    assert "已标记采购单" in body["message"]
    assert purchase_order["order_no"] in body["message"]
    assert "状态：已入库" in body["message"]

    order = await db_session.get(PurchaseOrder, uuid.UUID(purchase_order["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已入库"
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 0


@pytest.mark.asyncio
async def test_main_agent_uses_page_resource_id_for_purchase_order_mark_inbound(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    purchase_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_name": "页面上下文供应商",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_res.status_code == 201
    purchase_order = purchase_res.json()
    confirm_order_res = await client.post(f"/api/v1/purchase-orders/{purchase_order['id']}/confirm")
    assert confirm_order_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这张采购单到货了",
                "context": json.dumps(
                    {
                        "current_path": f"/purchase-documents?id={purchase_order['id']}",
                        "resource_type": "purchase_document",
                        "resource_id": purchase_order["id"],
                        "filters": {"id": purchase_order["id"]},
                    }
                ),
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_order_mark_inbound"
    assert "标记采购单已入库" in pending_body["message"]
    assert purchase_order["order_no"] in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_order_mark_inbound"
    assert "已标记采购单" in body["message"]
    assert purchase_order["order_no"] in body["message"]
    assert "状态：已入库" in body["message"]

    order = await db_session.get(PurchaseOrder, uuid.UUID(purchase_order["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已入库"
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 0


@pytest.mark.asyncio
async def test_main_agent_treats_vendor_delivered_phrase_as_purchase_order_mark_inbound(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    purchase_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_name": "口语到货供应商",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_res.status_code == 201
    purchase_order = purchase_res.json()
    confirm_order_res = await client.post(f"/api/v1/purchase-orders/{purchase_order['id']}/confirm")
    assert confirm_order_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "厂家把订的车送来了",
                "context": json.dumps(
                    {
                        "current_path": f"/purchase-documents?id={purchase_order['id']}",
                        "resource_type": "purchase_document",
                        "resource_id": purchase_order["id"],
                        "filters": {"id": purchase_order["id"]},
                    }
                ),
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_order_mark_inbound"
    assert "标记采购单已入库" in pending_body["message"]
    assert purchase_order["order_no"] in pending_body["message"]
    assert "不增加库存" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_order_mark_inbound"
    assert "已标记采购单" in body["message"]
    assert "状态：已入库" in body["message"]

    order = await db_session.get(PurchaseOrder, uuid.UUID(purchase_order["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已入库"
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 0


@pytest.mark.asyncio
async def test_main_agent_purchase_order_mark_inbound_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "采购单到货了"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_order_mark_inbound"
    assert "还不能标记采购单已入库" in body["message"]
    assert "要标记已入库的采购单或单号" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_purchase_order_confirm_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "确认采购下单"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_order_confirm"
    assert "还不能确认采购下单" in body["message"]
    assert "要确认的采购下单草稿或单号" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_purchase_order_confirm_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-purchase-order-confirm-repair-pending-fields"
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    purchase_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_name": "补单号采购供应商",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_res.status_code == 201
    purchase_order = purchase_res.json()

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "确认采购下单":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "确认采购下单", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": purchase_order["order_no"], "conversation_id": conversation_id},
        )
        before_confirm_order = await db_session.get(PurchaseOrder, uuid.UUID(purchase_order["id"]))
        assert before_confirm_order is not None
        await db_session.refresh(before_confirm_order)
        before_status = before_confirm_order.status
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "purchase_order_confirm"
    assert "还不能确认采购下单" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "purchase_order_confirm"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "purchase_order_confirm"
    assert "操作：确认采购下单" in pending_body["message"]
    assert f"单据：{purchase_order['order_no']}" in pending_body["message"]
    assert "生成未结清应付记录" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_status == "草稿"

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_order_confirm"
    assert "已确认采购下单" in body["message"]
    assert purchase_order["order_no"] in body["message"]
    assert "状态：已下单" in body["message"]

    order = await db_session.get(PurchaseOrder, uuid.UUID(purchase_order["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已下单"
    finance_record = (
        await db_session.execute(
            select(FinancialRecord).where(
                FinancialRecord.related_order_no == purchase_order["order_no"],
                FinancialRecord.related_order_type == "采购下单",
            )
        )
    ).scalar_one()
    assert finance_record.entry_type == "支出"
    assert finance_record.status == "未结清"
    assert float(finance_record.reference_amount) == 5200

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_treats_order_goods_phrase_as_purchase_draft(client, db_session):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我向测试供应商订两辆金戈150-409D5 银白，进价2600"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_order_draft"
    assert "供应商：测试供应商" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert "已创建采购下单草稿" in body["message"]
    order = (
        await db_session.execute(
            select(PurchaseOrder).where(
                PurchaseOrder.supplier_name == "测试供应商",
                PurchaseOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.total_quantity == 2
    assert float(order.total_amount) == 5200


@pytest.mark.asyncio
async def test_main_agent_purchase_order_draft_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我生成采购草稿"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_order_draft"
    assert "还不能创建采购草稿" in body["message"]
    assert "供应商" in body["message"]
    assert "采购明细" in body["message"]
    count = (await db_session.execute(select(PurchaseOrder))).scalars().all()
    assert not count


@pytest.mark.asyncio
async def test_main_agent_resumes_purchase_order_draft_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-purchase-order-draft-repair-pending-fields"
    await _create_vehicle(client)

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "帮我生成采购草稿":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我生成采购草稿", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "补字段采购供应商，金戈150-409D5 银白两辆，进价2600",
                "conversation_id": conversation_id,
            },
        )
        before_confirm_orders = (await db_session.execute(select(PurchaseOrder))).scalars().all()
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "purchase_order_draft"
    assert "还不能创建采购草稿" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "purchase_order_draft"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "purchase_order_draft"
    assert "操作：创建采购下单草稿" in pending_body["message"]
    assert "供应商：补字段采购供应商" in pending_body["message"]
    assert "1. 金戈150-409D5 银白 x 2，进价 2600" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm_orders == []

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_order_draft"
    assert "已创建采购下单草稿" in body["message"]
    assert "供应商：补字段采购供应商" in body["message"]

    order = (
        await db_session.execute(
            select(PurchaseOrder).where(
                PurchaseOrder.supplier_name == "补字段采购供应商",
                PurchaseOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.total_quantity == 2
    assert float(order.total_amount) == 5200
    finance_records = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_no == order.order_no)
        )
    ).scalars().all()
    assert finance_records == []

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_order_goods_phrase_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我订货"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_order_draft"
    assert "还不能创建采购草稿" in body["message"]
    assert "供应商" in body["message"]
    assert "采购明细" in body["message"]
    count = (await db_session.execute(select(PurchaseOrder))).scalars().all()
    assert not count


@pytest.mark.asyncio
async def test_main_agent_creates_purchase_return_draft_after_confirmation(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778390"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我做一笔采购退货，退给退货供应商，金戈150-409D5 银白 1 辆，进价2600",
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_return_draft"
    assert "创建采购退货草稿" in pending_body["message"]
    assert "供应商：退货供应商" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_return_draft"
    assert "已创建采购退货草稿" in body["message"]
    assert "可以告诉我确认这张采购退货草稿" in body["message"]

    order = (
        await db_session.execute(
            select(PurchaseReturnOrder).where(
                PurchaseReturnOrder.supplier_name == "退货供应商",
                PurchaseReturnOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.total_quantity == 1
    assert float(order.total_amount) == 2600


@pytest.mark.asyncio
async def test_main_agent_uses_purchase_return_form_context_to_create_draft(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778992"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    page_context = {
        "current_path": "/purchase-return",
        "resource_type": "purchase_return_form",
        "filters": {
            "supplier_name": "页面退货供应商",
            "warehouse_name": "主仓库",
            "purchase_return_form_items": [
                {
                    "sku_id": sku_id,
                    "product_query": vehicle["model_name"],
                    "color": "银白",
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    }

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这单先存草稿",
                "context": json.dumps(page_context, ensure_ascii=False),
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_return_draft"
    assert "创建采购退货草稿" in pending_body["message"]
    assert "供应商：页面退货供应商" in pending_body["message"]
    assert f"1. {vehicle['model_name']} 银白 x 1，进价 2600" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_return_draft"
    assert "已创建采购退货草稿" in body["message"]
    assert "供应商：页面退货供应商" in body["message"]

    order = (
        await db_session.execute(
            select(PurchaseReturnOrder).where(
                PurchaseReturnOrder.supplier_name == "页面退货供应商",
                PurchaseReturnOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.total_quantity == 1
    assert float(order.total_amount) == 2600

    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 1
    unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    assert unit.status == "in_stock"
    finance_records = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_no == order.order_no)
        )
    ).scalars().all()
    assert finance_records == []


@pytest.mark.asyncio
async def test_main_agent_updates_purchase_return_draft_after_confirmation(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    purchase_return_res = await client.post(
        "/api/v1/purchase-return-orders",
        json={
            "supplier_name": "退货供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_return_res.status_code == 201
    purchase_return = purchase_return_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"把采购退货草稿 {purchase_return['order_no']} 的金戈数量改成2辆"},
        )
        before_confirm_res = await client.get(f"/api/v1/purchase-return-orders/{purchase_return['id']}")
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_return_draft_update"
    assert "修改采购退货草稿" in pending_body["message"]
    assert "只更新草稿" in pending_body["message"]
    assert before_confirm_res.status_code == 200
    assert before_confirm_res.json()["total_quantity"] == 1
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_return_draft_update"
    assert "已更新采购退货草稿" in body["message"]
    assert "不会确认退货" in body["message"]

    detail_res = await client.get(f"/api/v1/purchase-return-orders/{purchase_return['id']}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["status"] == "草稿"
    assert detail["total_quantity"] == 2
    assert float(detail["total_amount"]) == 5200
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 0
    finance_records = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_no == purchase_return["order_no"])
        )
    ).scalars().all()
    assert finance_records == []


@pytest.mark.asyncio
async def test_main_agent_purchase_return_draft_update_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "修改采购退货草稿"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_return_draft_update"
    assert "还不能更新采购退货草稿" in body["message"]
    assert "要修改的采购退货草稿或单号" in body["message"]
    assert "要改供应商、仓库、数量、进价、车架号还是退货明细" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_purchase_return_draft_update_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-purchase-return-draft-update-repair-pending-fields"
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    purchase_return_res = await client.post(
        "/api/v1/purchase-return-orders",
        json={
            "supplier_name": "退货供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_return_res.status_code == 201
    purchase_return = purchase_return_res.json()

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "修改采购退货草稿":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "修改采购退货草稿", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"{purchase_return['order_no']}，金戈数量改成2辆",
                "conversation_id": conversation_id,
            },
        )
        before_confirm_res = await client.get(f"/api/v1/purchase-return-orders/{purchase_return['id']}")
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "purchase_return_draft_update"
    assert "还不能更新采购退货草稿" in first_body["message"]
    assert "要修改的采购退货草稿或单号" in first_body["message"]
    assert "要修改的内容" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "purchase_return_draft_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "purchase_return_draft_update"
    assert "操作：修改采购退货草稿" in pending_body["message"]
    assert f"单据：{purchase_return['order_no']}" in pending_body["message"]
    assert "金戈" in pending_body["message"]
    assert "x 2" in pending_body["message"]
    assert "只更新草稿" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm_res.status_code == 200
    assert before_confirm_res.json()["total_quantity"] == 1

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_return_draft_update"
    assert "已更新采购退货草稿" in body["message"]
    assert "不会确认退货" in body["message"]

    detail_res = await client.get(f"/api/v1/purchase-return-orders/{purchase_return['id']}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["status"] == "草稿"
    assert detail["total_quantity"] == 2
    assert float(detail["total_amount"]) == 5200
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 0
    finance_records = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_no == purchase_return["order_no"])
        )
    ).scalars().all()
    assert finance_records == []

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_confirms_purchase_return_draft_after_confirmation(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778391"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    purchase_return_res = await client.post(
        "/api/v1/purchase-return-orders",
        json={
            "supplier_name": "退货供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert purchase_return_res.status_code == 201
    purchase_return = purchase_return_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"确认采购退货单 {purchase_return['order_no']}"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_return_confirm"
    assert "确认采购退货" in pending_body["message"]
    assert purchase_return["order_no"] in pending_body["message"]
    assert "扣减库存" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_return_confirm"
    assert "已确认采购退货" in body["message"]
    assert purchase_return["order_no"] in body["message"]
    assert "状态：已退货" in body["message"]
    assert "已扣减库存" in body["message"]

    order = await db_session.get(PurchaseReturnOrder, uuid.UUID(purchase_return["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已退货"
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 0
    unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    assert unit.status == "voided"
    finance_record = (
        await db_session.execute(
            select(FinancialRecord).where(
                FinancialRecord.related_order_no == purchase_return["order_no"],
                FinancialRecord.related_order_type == "采购退货",
            )
        )
    ).scalar_one()
    assert finance_record.entry_type == "收入"
    assert finance_record.status == "未结清"
    assert float(finance_record.reference_amount) == 2600


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_purchase_return_confirm(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778595"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    purchase_return_res = await client.post(
        "/api/v1/purchase-return-orders",
        json={
            "supplier_name": "上下文退货供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert purchase_return_res.status_code == 201
    purchase_return = purchase_return_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月采购退货有哪些？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert purchase_return["order_no"] in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "确认这张采购退货草稿",
                "conversation_id": first_body["conversation_id"],
            },
        )
        before_confirm_sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
        assert before_confirm_sku is not None
        await db_session.refresh(before_confirm_sku)
        assert before_confirm_sku.stock == 1
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_return_confirm"
    assert "确认采购退货" in pending_body["message"]
    assert purchase_return["order_no"] in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_return_confirm"
    assert "已确认采购退货" in body["message"]
    assert purchase_return["order_no"] in body["message"]
    assert "状态：已退货" in body["message"]

    order = await db_session.get(PurchaseReturnOrder, uuid.UUID(purchase_return["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已退货"
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 0


@pytest.mark.asyncio
async def test_main_agent_purchase_return_confirm_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "确认采购退货"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_return_confirm"
    assert "还不能确认采购退货" in body["message"]
    assert "要确认的采购退货草稿或单号" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_purchase_return_draft_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我做采购退货"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_return_draft"
    assert "还不能创建采购退货草稿" in body["message"]
    assert "供应商" in body["message"]
    assert "退货明细" in body["message"]
    orders = (await db_session.execute(select(PurchaseReturnOrder))).scalars().all()
    assert not orders


@pytest.mark.asyncio
async def test_main_agent_resumes_purchase_return_draft_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-purchase-return-draft-repair-pending-fields"
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778397"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "帮我做采购退货":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我做采购退货", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"退货供应商，仓库主仓库，金戈150-409D5 银白一辆，进价2600，车架号 {frame_number}",
                "conversation_id": conversation_id,
            },
        )
        before_confirm_sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
        assert before_confirm_sku is not None
        await db_session.refresh(before_confirm_sku)
        before_stock = before_confirm_sku.stock
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "purchase_return_draft"
    assert "还不能创建采购退货草稿" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "purchase_return_draft"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "purchase_return_draft"
    assert "操作：创建采购退货草稿" in pending_body["message"]
    assert "供应商：退货供应商" in pending_body["message"]
    assert "1. 金戈150-409D5 银白 x 1，进价 2600" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_stock == 1

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_return_draft"
    assert "已创建采购退货草稿" in body["message"]
    assert "可以告诉我确认这张采购退货草稿" in body["message"]

    order = (
        await db_session.execute(
            select(PurchaseReturnOrder).where(
                PurchaseReturnOrder.supplier_name == "退货供应商",
                PurchaseReturnOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.warehouse_name == "主仓库"
    assert order.total_quantity == 1
    assert float(order.total_amount) == 2600
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 1
    unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    assert unit.status == "in_stock"
    finance_records = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_no == order.order_no)
        )
    ).scalars().all()
    assert finance_records == []

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_creates_purchase_exchange_draft_after_confirmation(client, db_session):
    await _create_vehicle(client)
    await _create_second_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我做一笔采购换货，供应商是换货供应商，把金戈150-409D5 银白 1 辆换成劲客100 红色，差额200",
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_exchange_draft"
    assert "创建采购换货草稿" in pending_body["message"]
    assert "供应商：换货供应商" in pending_body["message"]
    assert "换出 金戈150-409D5 银白" in pending_body["message"]
    assert "换入 劲客100 红色" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_exchange_draft"
    assert "已创建采购换货草稿" in body["message"]
    assert "可以告诉我确认这张采购换货草稿" in body["message"]

    order = (
        await db_session.execute(
            select(PurchaseExchangeOrder).where(
                PurchaseExchangeOrder.supplier_name == "换货供应商",
                PurchaseExchangeOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.total_quantity == 1
    assert float(order.total_difference_amount) == 200


@pytest.mark.asyncio
async def test_main_agent_uses_purchase_exchange_form_context_to_create_draft(client, db_session):
    first_vehicle = await _create_vehicle(client)
    second_vehicle = await _create_second_vehicle(client)
    from_sku_id = first_vehicle["skus"][0]["id"]
    to_sku_id = second_vehicle["skus"][0]["id"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    page_context = {
        "current_path": "/purchase-exchange",
        "resource_type": "purchase_exchange_form",
        "filters": {
            "supplier_name": "页面换货供应商",
            "warehouse_name": "主仓库",
            "purchase_exchange_form_items": [
                {
                    "from_sku_id": from_sku_id,
                    "from_product_query": first_vehicle["model_name"],
                    "from_color": "银白",
                    "to_sku_id": to_sku_id,
                    "to_product_query": second_vehicle["model_name"],
                    "to_color": "红色",
                    "quantity": 1,
                    "difference_amount": 200,
                }
            ],
        },
    }

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这单先存草稿",
                "context": json.dumps(page_context, ensure_ascii=False),
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_exchange_draft"
    assert "创建采购换货草稿" in pending_body["message"]
    assert "供应商：页面换货供应商" in pending_body["message"]
    assert "换出 金戈150-409D5 银白" in pending_body["message"]
    assert "换入 劲客100 红色" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_exchange_draft"
    assert "已创建采购换货草稿" in body["message"]
    assert "供应商：页面换货供应商" in body["message"]

    order = (
        await db_session.execute(
            select(PurchaseExchangeOrder).where(
                PurchaseExchangeOrder.supplier_name == "页面换货供应商",
                PurchaseExchangeOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.total_quantity == 1
    assert float(order.total_difference_amount) == 200

    from_sku = await db_session.get(VehicleSKU, uuid.UUID(from_sku_id))
    to_sku = await db_session.get(VehicleSKU, uuid.UUID(to_sku_id))
    assert from_sku is not None
    assert to_sku is not None
    await db_session.refresh(from_sku)
    await db_session.refresh(to_sku)
    assert from_sku.stock == 0
    assert to_sku.stock == 0
    finance_records = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_no == order.order_no)
        )
    ).scalars().all()
    assert finance_records == []


@pytest.mark.asyncio
async def test_main_agent_updates_purchase_exchange_draft_after_confirmation(client, db_session):
    first_vehicle = await _create_vehicle(client)
    second_vehicle = await _create_second_vehicle(client)
    from_sku_id = first_vehicle["skus"][0]["id"]
    to_sku_id = second_vehicle["skus"][0]["id"]
    purchase_exchange_res = await client.post(
        "/api/v1/purchase-exchange-orders",
        json={
            "supplier_name": "换货供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "from_sku_id": from_sku_id,
                    "to_sku_id": to_sku_id,
                    "quantity": 1,
                    "difference_amount": 200,
                    "frame_numbers": ["LBUDWDTE2T1778392"],
                    "to_frame_numbers": ["LBUDWDTE2T1778393"],
                }
            ],
        },
    )
    assert purchase_exchange_res.status_code == 201
    purchase_exchange = purchase_exchange_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"把采购换货草稿 {purchase_exchange['order_no']} 的差额改成300"},
        )
        before_confirm_res = await client.get(f"/api/v1/purchase-exchange-orders/{purchase_exchange['id']}")
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_exchange_draft_update"
    assert "修改采购换货草稿" in pending_body["message"]
    assert "只更新草稿" in pending_body["message"]
    assert before_confirm_res.status_code == 200
    assert float(before_confirm_res.json()["total_difference_amount"]) == 200
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_exchange_draft_update"
    assert "已更新采购换货草稿" in body["message"]
    assert "不会确认换货" in body["message"]

    detail_res = await client.get(f"/api/v1/purchase-exchange-orders/{purchase_exchange['id']}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["status"] == "草稿"
    assert detail["total_quantity"] == 1
    assert float(detail["total_difference_amount"]) == 300
    from_sku = await db_session.get(VehicleSKU, uuid.UUID(from_sku_id))
    to_sku = await db_session.get(VehicleSKU, uuid.UUID(to_sku_id))
    assert from_sku is not None
    assert to_sku is not None
    await db_session.refresh(from_sku)
    await db_session.refresh(to_sku)
    assert from_sku.stock == 0
    assert to_sku.stock == 0
    finance_records = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_no == purchase_exchange["order_no"])
        )
    ).scalars().all()
    assert finance_records == []


@pytest.mark.asyncio
async def test_main_agent_purchase_exchange_draft_update_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "修改采购换货草稿"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_exchange_draft_update"
    assert "还不能更新采购换货草稿" in body["message"]
    assert "要修改的采购换货草稿或单号" in body["message"]
    assert "要改供应商、仓库、数量、差额、换出车型还是换入车型" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_purchase_exchange_draft_update_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-purchase-exchange-draft-update-repair-pending-fields"
    first_vehicle = await _create_vehicle(client)
    second_vehicle = await _create_second_vehicle(client)
    from_sku_id = first_vehicle["skus"][0]["id"]
    to_sku_id = second_vehicle["skus"][0]["id"]
    purchase_exchange_res = await client.post(
        "/api/v1/purchase-exchange-orders",
        json={
            "supplier_name": "换货供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "from_sku_id": from_sku_id,
                    "to_sku_id": to_sku_id,
                    "quantity": 1,
                    "difference_amount": 200,
                    "frame_numbers": ["LBUDWDTE2T1778596"],
                    "to_frame_numbers": ["LBUDWDTE2T1778597"],
                }
            ],
        },
    )
    assert purchase_exchange_res.status_code == 201
    purchase_exchange = purchase_exchange_res.json()

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "修改采购换货草稿":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "修改采购换货草稿", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"{purchase_exchange['order_no']}，差额改成300",
                "conversation_id": conversation_id,
            },
        )
        before_confirm_res = await client.get(f"/api/v1/purchase-exchange-orders/{purchase_exchange['id']}")
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "purchase_exchange_draft_update"
    assert "还不能更新采购换货草稿" in first_body["message"]
    assert "要修改的采购换货草稿或单号" in first_body["message"]
    assert "要修改的内容" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "purchase_exchange_draft_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "purchase_exchange_draft_update"
    assert "操作：修改采购换货草稿" in pending_body["message"]
    assert f"单据：{purchase_exchange['order_no']}" in pending_body["message"]
    assert "差额 300" in pending_body["message"]
    assert "只更新草稿" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm_res.status_code == 200
    assert float(before_confirm_res.json()["total_difference_amount"]) == 200

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_exchange_draft_update"
    assert "已更新采购换货草稿" in body["message"]
    assert "不会确认换货" in body["message"]

    detail_res = await client.get(f"/api/v1/purchase-exchange-orders/{purchase_exchange['id']}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["status"] == "草稿"
    assert detail["total_quantity"] == 1
    assert float(detail["total_difference_amount"]) == 300
    from_sku = await db_session.get(VehicleSKU, uuid.UUID(from_sku_id))
    to_sku = await db_session.get(VehicleSKU, uuid.UUID(to_sku_id))
    assert from_sku is not None
    assert to_sku is not None
    await db_session.refresh(from_sku)
    await db_session.refresh(to_sku)
    assert from_sku.stock == 0
    assert to_sku.stock == 0
    finance_records = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_no == purchase_exchange["order_no"])
        )
    ).scalars().all()
    assert finance_records == []

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_confirms_purchase_exchange_draft_after_confirmation(client, db_session):
    first_vehicle = await _create_vehicle(client)
    second_vehicle = await _create_second_vehicle(client)
    from_sku_id = first_vehicle["skus"][0]["id"]
    to_sku_id = second_vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": from_sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778392"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    purchase_exchange_res = await client.post(
        "/api/v1/purchase-exchange-orders",
        json={
            "supplier_name": "换货供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "from_sku_id": from_sku_id,
                    "to_sku_id": to_sku_id,
                    "quantity": 1,
                    "difference_amount": 200,
                    "frame_numbers": ["LBUDWDTE2T1778392"],
                    "to_frame_numbers": ["LBUDWDTE2T1778393"],
                }
            ],
        },
    )
    assert purchase_exchange_res.status_code == 201
    purchase_exchange = purchase_exchange_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"确认采购换货单 {purchase_exchange['order_no']}"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_exchange_confirm"
    assert "确认采购换货" in pending_body["message"]
    assert purchase_exchange["order_no"] in pending_body["message"]
    assert "扣减换出库存" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_exchange_confirm"
    assert "已确认采购换货" in body["message"]
    assert purchase_exchange["order_no"] in body["message"]
    assert "状态：已完成" in body["message"]
    assert "已调整换出/换入库存" in body["message"]

    order = await db_session.get(PurchaseExchangeOrder, uuid.UUID(purchase_exchange["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已完成"
    from_sku = await db_session.get(VehicleSKU, uuid.UUID(from_sku_id))
    to_sku = await db_session.get(VehicleSKU, uuid.UUID(to_sku_id))
    assert from_sku is not None
    assert to_sku is not None
    await db_session.refresh(from_sku)
    await db_session.refresh(to_sku)
    assert from_sku.stock == 0
    assert to_sku.stock == 1
    finance_record = (
        await db_session.execute(
            select(FinancialRecord).where(
                FinancialRecord.related_order_no == purchase_exchange["order_no"],
                FinancialRecord.related_order_type == "采购换货",
            )
        )
    ).scalar_one()
    assert finance_record.entry_type == "支出"
    assert finance_record.status == "未结清"
    assert float(finance_record.reference_amount) == 200


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_purchase_exchange_confirm(client, db_session):
    first_vehicle = await _create_vehicle(client)
    second_vehicle = await _create_second_vehicle(client)
    from_sku_id = first_vehicle["skus"][0]["id"]
    to_sku_id = second_vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": from_sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778596"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    purchase_exchange_res = await client.post(
        "/api/v1/purchase-exchange-orders",
        json={
            "supplier_name": "上下文换货供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "from_sku_id": from_sku_id,
                    "to_sku_id": to_sku_id,
                    "quantity": 1,
                    "difference_amount": 200,
                    "frame_numbers": ["LBUDWDTE2T1778596"],
                    "to_frame_numbers": ["LBUDWDTE2T1778597"],
                }
            ],
        },
    )
    assert purchase_exchange_res.status_code == 201
    purchase_exchange = purchase_exchange_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月采购换货有哪些？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert purchase_exchange["order_no"] in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "确认这张采购换货草稿",
                "conversation_id": first_body["conversation_id"],
            },
        )
        before_confirm_from_sku = await db_session.get(VehicleSKU, uuid.UUID(from_sku_id))
        before_confirm_to_sku = await db_session.get(VehicleSKU, uuid.UUID(to_sku_id))
        assert before_confirm_from_sku is not None
        assert before_confirm_to_sku is not None
        await db_session.refresh(before_confirm_from_sku)
        await db_session.refresh(before_confirm_to_sku)
        assert before_confirm_from_sku.stock == 1
        assert before_confirm_to_sku.stock == 0
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "purchase_exchange_confirm"
    assert "确认采购换货" in pending_body["message"]
    assert purchase_exchange["order_no"] in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_exchange_confirm"
    assert "已确认采购换货" in body["message"]
    assert purchase_exchange["order_no"] in body["message"]
    assert "状态：已完成" in body["message"]

    order = await db_session.get(PurchaseExchangeOrder, uuid.UUID(purchase_exchange["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已完成"
    from_sku = await db_session.get(VehicleSKU, uuid.UUID(from_sku_id))
    to_sku = await db_session.get(VehicleSKU, uuid.UUID(to_sku_id))
    assert from_sku is not None
    assert to_sku is not None
    await db_session.refresh(from_sku)
    await db_session.refresh(to_sku)
    assert from_sku.stock == 0
    assert to_sku.stock == 1


@pytest.mark.asyncio
async def test_main_agent_purchase_exchange_confirm_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "确认采购换货"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_exchange_confirm"
    assert "还不能确认采购换货" in body["message"]
    assert "要确认的采购换货草稿或单号" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_purchase_exchange_draft_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我做采购换货"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_exchange_draft"
    assert "还不能创建采购换货草稿" in body["message"]
    assert "供应商" in body["message"]
    assert "换货明细" in body["message"]
    orders = (await db_session.execute(select(PurchaseExchangeOrder))).scalars().all()
    assert not orders


@pytest.mark.asyncio
async def test_main_agent_resumes_purchase_exchange_draft_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-purchase-exchange-draft-repair-pending-fields"
    first_vehicle = await _create_vehicle(client)
    second_vehicle = await _create_second_vehicle(client)
    from_sku_id = first_vehicle["skus"][0]["id"]
    to_sku_id = second_vehicle["skus"][0]["id"]

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "帮我做采购换货":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我做采购换货", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "换货供应商，仓库主仓库，把金戈150-409D5 银白一辆换成劲客100 红色，差额200",
                "conversation_id": conversation_id,
            },
        )
        before_from_sku = await db_session.get(VehicleSKU, uuid.UUID(from_sku_id))
        before_to_sku = await db_session.get(VehicleSKU, uuid.UUID(to_sku_id))
        assert before_from_sku is not None
        assert before_to_sku is not None
        await db_session.refresh(before_from_sku)
        await db_session.refresh(before_to_sku)
        before_from_stock = before_from_sku.stock
        before_to_stock = before_to_sku.stock
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert first_res.json()["intent"] == "purchase_exchange_draft"
    assert "还不能创建采购换货草稿" in first_res.json()["message"]
    assert pending_context is not None
    assert pending_task_type == "purchase_exchange_draft"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "purchase_exchange_draft"
    assert "操作：创建采购换货草稿" in pending_body["message"]
    assert "供应商：换货供应商" in pending_body["message"]
    assert "仓库：主仓库" in pending_body["message"]
    assert "换出 金戈150-409D5 银白 -> 换入 劲客100 红色 x 1，差额 200" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_from_stock == 0
    assert before_to_stock == 0

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "purchase_exchange_draft"
    assert "已创建采购换货草稿" in body["message"]
    assert "可以告诉我确认这张采购换货草稿" in body["message"]

    order = (
        await db_session.execute(
            select(PurchaseExchangeOrder).where(
                PurchaseExchangeOrder.supplier_name == "换货供应商",
                PurchaseExchangeOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.warehouse_name == "主仓库"
    assert order.total_quantity == 1
    assert float(order.total_difference_amount) == 200
    from_sku = await db_session.get(VehicleSKU, uuid.UUID(from_sku_id))
    to_sku = await db_session.get(VehicleSKU, uuid.UUID(to_sku_id))
    assert from_sku is not None
    assert to_sku is not None
    await db_session.refresh(from_sku)
    await db_session.refresh(to_sku)
    assert from_sku.stock == 0
    assert to_sku.stock == 0
    finance_records = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_no == order.order_no)
        )
    ).scalars().all()
    assert finance_records == []

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_deletes_purchase_order_draft_after_confirmation(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    purchase_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_name": "测试供应商",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_res.status_code == 201
    purchase_order = purchase_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"删掉采购草稿 {purchase_order['order_no']}"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "document_draft_delete"
    assert "删除业务草稿单" in pending_body["message"]
    assert purchase_order["order_no"] in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "document_draft_delete"
    assert "已删除采购草稿" in body["message"]
    assert purchase_order["order_no"] in body["message"]

    deleted = await db_session.get(PurchaseOrder, uuid.UUID(purchase_order["id"]))
    assert deleted is None


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_document_draft_delete(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    purchase_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_name": "上下文草稿供应商",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_res.status_code == 201
    purchase_order = purchase_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "最近有哪些采购单据？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert purchase_order["order_no"] in first_body["message"]
        assert "草稿" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "删掉这张草稿",
                "conversation_id": first_body["conversation_id"],
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "document_draft_delete"
    assert "删除业务草稿单" in pending_body["message"]
    assert purchase_order["order_no"] in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "document_draft_delete"
    assert "已删除采购草稿" in body["message"]
    assert purchase_order["order_no"] in body["message"]

    deleted = await db_session.get(PurchaseOrder, uuid.UUID(purchase_order["id"]))
    assert deleted is None


@pytest.mark.asyncio
async def test_main_agent_document_draft_delete_rejects_confirmed_order(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    purchase_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "supplier_name": "测试供应商",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_res.status_code == 201
    purchase_order = purchase_res.json()
    confirm_order_res = await client.post(f"/api/v1/purchase-orders/{purchase_order['id']}/confirm")
    assert confirm_order_res.status_code == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"删除采购草稿 {purchase_order['order_no']}"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    assert res.json()["intent"] == "document_draft_delete"
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "document_draft_delete"
    assert "还不能删除业务草稿单" in body["message"]
    assert "当前状态是已下单" in body["message"]
    assert "只有草稿单可以删除" in body["message"]

    order = await db_session.get(PurchaseOrder, uuid.UUID(purchase_order["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已下单"


@pytest.mark.asyncio
async def test_main_agent_deletes_stock_out_draft_by_customer_after_confirmation(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders",
        json={
            "outbound_type": "零售",
            "customer_name": "张三",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "删除张三那张出库草稿"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "document_draft_delete"
    assert "删除业务草稿单" in pending_body["message"]
    assert "张三" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "document_draft_delete"
    assert "已删除销售出库草稿" in body["message"]
    assert stock_out["order_no"] in body["message"]

    deleted = await db_session.get(StockOutOrder, uuid.UUID(stock_out["id"]))
    assert deleted is None


@pytest.mark.asyncio
async def test_main_agent_creates_sales_return_draft_after_confirmation(client, db_session):
    vehicle = await _create_vehicle(client)
    account = await create_account(client, name="AI 销售退货草稿账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778396"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "张三",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我做一笔销售退货，客户张三，金戈150-409D5 银白 1 辆，售价3200",
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "sales_return_draft"
    assert "创建销售退货草稿" in pending_body["message"]
    assert "客户：张三" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_return_draft"
    assert "已创建销售退货草稿" in body["message"]
    assert f"原出库单：{stock_out['order_no']}" in body["message"]
    assert "可以告诉我确认这张销售退货草稿" in body["message"]

    order = (
        await db_session.execute(
            select(SalesReturnOrder).where(
                SalesReturnOrder.customer_name == "张三",
                SalesReturnOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.business_type == "零售"
    assert str(order.source_stock_out_order_id) == stock_out["id"]
    assert order.source_stock_out_order_no == stock_out["order_no"]
    assert order.total_quantity == 1
    assert float(order.total_amount) == 3200
    assert order.items[0].frame_numbers == [frame_number]


@pytest.mark.asyncio
async def test_main_agent_treats_customer_does_not_want_vehicle_as_sales_return_draft(client, db_session):
    vehicle = await _create_vehicle(client)
    account = await create_account(client, name="AI 客户不要退车账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778397"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "张三",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三不要这辆车了，退一辆金戈150-409D5 银白，售价3200"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "sales_return_draft"
    assert "创建销售退货草稿" in pending_body["message"]
    assert "客户：张三" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_return_draft"
    assert "已创建销售退货草稿" in body["message"]
    assert f"原出库单：{stock_out['order_no']}" in body["message"]

    order = (
        await db_session.execute(
            select(SalesReturnOrder).where(
                SalesReturnOrder.customer_name == "张三",
                SalesReturnOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.business_type == "零售"
    assert str(order.source_stock_out_order_id) == stock_out["id"]
    assert order.source_stock_out_order_no == stock_out["order_no"]
    assert order.total_quantity == 1
    assert float(order.total_amount) == 3200
    assert order.items[0].frame_numbers == [frame_number]


@pytest.mark.asyncio
async def test_main_agent_uses_sales_return_form_context_to_create_draft(client, db_session):
    vehicle = await _create_vehicle(client)
    account = await create_account(client, name="AI 销售退货页面账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778993"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "页面退货客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    page_context = {
        "current_path": "/sales-return",
        "resource_type": "sales_return_form",
        "filters": {
            "business_type": "零售",
            "customer_name": "页面退货客户",
            "warehouse_name": "主仓库",
            "source_stock_out_order_no": stock_out["order_no"],
            "sales_return_form_items": [
                {
                    "sku_id": sku_id,
                    "product_query": vehicle["model_name"],
                    "color": "银白",
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    }

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这单先存草稿",
                "context": json.dumps(page_context, ensure_ascii=False),
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "sales_return_draft"
    assert "创建销售退货草稿" in pending_body["message"]
    assert "客户：页面退货客户" in pending_body["message"]
    assert f"原出库单：{stock_out['order_no']}" in pending_body["message"]
    assert f"1. {vehicle['model_name']} 银白 x 1，售价 3200" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_return_draft"
    assert "已创建销售退货草稿" in body["message"]
    assert "客户：页面退货客户" in body["message"]

    order = (
        await db_session.execute(
            select(SalesReturnOrder).where(
                SalesReturnOrder.customer_name == "页面退货客户",
                SalesReturnOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.business_type == "零售"
    assert order.source_stock_out_order_no == stock_out["order_no"]
    assert order.total_quantity == 1
    assert float(order.total_amount) == 3200
    assert order.items[0].frame_numbers == [frame_number]

    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 0
    unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    assert unit.status != "in_stock"
    finance_records = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_no == order.order_no)
        )
    ).scalars().all()
    assert finance_records == []


@pytest.mark.asyncio
async def test_main_agent_updates_sales_return_draft_after_confirmation(client, db_session):
    vehicle = await _create_vehicle(client)
    account = await create_account(client, name="AI 销售退货修改账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778400"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "张三",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()
    sales_return_res = await client.post(
        "/api/v1/sales-return-orders",
        json={
            "business_type": "零售",
            "source_stock_out_order_id": stock_out["id"],
            "source_stock_out_order_no": stock_out["order_no"],
            "customer_name": "张三",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert sales_return_res.status_code == 201
    sales_return = sales_return_res.json()

    detail_before_res = await client.get(f"/api/v1/sales-return-orders/{sales_return['id']}")
    assert detail_before_res.status_code == 200
    detail_before = detail_before_res.json()
    assert detail_before["status"] == "草稿"
    assert float(detail_before["total_amount"]) == 3200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"把销售退货草稿 {sales_return['order_no']} 的金戈售价改成3300"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "sales_return_draft_update"
    assert "修改销售退货草稿" in pending_body["message"]
    assert sales_return["order_no"] in pending_body["message"]
    assert "售价 3300" in pending_body["message"]
    assert "只更新草稿" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_return_draft_update"
    assert "已更新销售退货草稿" in body["message"]
    assert sales_return["order_no"] in body["message"]
    assert "不会确认退货" in body["message"]
    assert "不回库存" in body["message"]

    detail_after_res = await client.get(f"/api/v1/sales-return-orders/{sales_return['id']}")
    assert detail_after_res.status_code == 200
    detail_after = detail_after_res.json()
    assert detail_after["status"] == "草稿"
    assert detail_after["total_quantity"] == 1
    assert float(detail_after["total_amount"]) == 3300
    assert detail_after["items"][0]["frame_numbers"] == [frame_number]

    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 0
    sales_return_finance_records = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_no == sales_return["order_no"])
        )
    ).scalars().all()
    assert sales_return_finance_records == []


@pytest.mark.asyncio
async def test_main_agent_confirms_sales_return_draft_after_confirmation(client, db_session):
    vehicle = await _create_vehicle(client)
    account = await create_account(client, name="AI 销售退货确认账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778393"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "张三",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()
    sales_return_res = await client.post(
        "/api/v1/sales-return-orders",
        json={
            "business_type": "零售",
            "source_stock_out_order_id": stock_out["id"],
            "source_stock_out_order_no": stock_out["order_no"],
            "customer_name": "张三",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert sales_return_res.status_code == 201
    sales_return = sales_return_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"确认销售退货单 {sales_return['order_no']}"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "sales_return_confirm"
    assert "确认销售退货" in pending_body["message"]
    assert sales_return["order_no"] in pending_body["message"]
    assert "回库存" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_return_confirm"
    assert "已确认销售退货" in body["message"]
    assert sales_return["order_no"] in body["message"]
    assert "状态：已退货" in body["message"]
    assert "已回库存" in body["message"]

    order = await db_session.get(SalesReturnOrder, uuid.UUID(sales_return["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已退货"
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 1
    unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    assert unit.status == "in_stock"
    assert unit.outbound_order_no is None
    finance_record = (
        await db_session.execute(
            select(FinancialRecord).where(
                FinancialRecord.related_order_no == sales_return["order_no"],
                FinancialRecord.related_order_type == "销售退货",
            )
        )
    ).scalar_one()
    assert finance_record.entry_type == "支出"
    assert finance_record.status == "未结清"
    assert float(finance_record.reference_amount) == 3200


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_sales_return_confirm(client, db_session):
    vehicle = await _create_vehicle(client)
    account = await create_account(client, name="AI 上下文销售退货账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778597"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "上下文退货客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()
    sales_return_res = await client.post(
        "/api/v1/sales-return-orders",
        json={
            "business_type": "零售",
            "source_stock_out_order_id": stock_out["id"],
            "source_stock_out_order_no": stock_out["order_no"],
            "customer_name": "上下文退货客户",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert sales_return_res.status_code == 201
    sales_return = sales_return_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月销售退货有哪些？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert sales_return["order_no"] in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "确认这张销售退货草稿",
                "conversation_id": first_body["conversation_id"],
            },
        )
        before_confirm_sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
        assert before_confirm_sku is not None
        await db_session.refresh(before_confirm_sku)
        assert before_confirm_sku.stock == 0
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "sales_return_confirm"
    assert "确认销售退货" in pending_body["message"]
    assert sales_return["order_no"] in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_return_confirm"
    assert "已确认销售退货" in body["message"]
    assert sales_return["order_no"] in body["message"]
    assert "状态：已退货" in body["message"]

    order = await db_session.get(SalesReturnOrder, uuid.UUID(sales_return["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已退货"
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 1


@pytest.mark.asyncio
async def test_main_agent_sales_return_confirm_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "确认销售退货"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "sales_return_confirm"
    assert "还不能确认销售退货" in body["message"]
    assert "要确认的销售退货草稿或单号" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_sales_return_draft_update_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "修改销售退货草稿"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "sales_return_draft_update"
    assert "还不能更新销售退货草稿" in body["message"]
    assert "要修改的销售退货草稿或单号" in body["message"]
    assert "要改客户、类型、原出库单、数量、售价、车架号还是退货明细" in body["message"]
    orders = (await db_session.execute(select(SalesReturnOrder))).scalars().all()
    assert not orders


@pytest.mark.asyncio
async def test_main_agent_resumes_sales_return_draft_update_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-sales-return-draft-update-repair-pending-fields"
    vehicle = await _create_vehicle(client)
    account = await create_account(client, name="AI 销售退货修改恢复账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778600"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "张三",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()
    sales_return_res = await client.post(
        "/api/v1/sales-return-orders",
        json={
            "business_type": "零售",
            "source_stock_out_order_id": stock_out["id"],
            "source_stock_out_order_no": stock_out["order_no"],
            "customer_name": "张三",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert sales_return_res.status_code == 201
    sales_return = sales_return_res.json()

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "修改销售退货草稿":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "修改销售退货草稿", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"{sales_return['order_no']}，金戈售价改成3300",
                "conversation_id": conversation_id,
            },
        )
        before_confirm_res = await client.get(f"/api/v1/sales-return-orders/{sales_return['id']}")
        sku_before = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
        assert sku_before is not None
        await db_session.refresh(sku_before)
        before_stock = sku_before.stock
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "sales_return_draft_update"
    assert "还不能更新销售退货草稿" in first_body["message"]
    assert "要修改的销售退货草稿或单号" in first_body["message"]
    assert "要修改的内容" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "sales_return_draft_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "sales_return_draft_update"
    assert "操作：修改销售退货草稿" in pending_body["message"]
    assert f"单据：{sales_return['order_no']}" in pending_body["message"]
    assert "金戈" in pending_body["message"]
    assert "售价 3300" in pending_body["message"]
    assert "只更新草稿" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm_res.status_code == 200
    assert float(before_confirm_res.json()["total_amount"]) == 3200
    assert before_stock == 0

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_return_draft_update"
    assert "已更新销售退货草稿" in body["message"]
    assert sales_return["order_no"] in body["message"]
    assert "不会确认退货" in body["message"]
    assert "不回库存" in body["message"]

    detail_res = await client.get(f"/api/v1/sales-return-orders/{sales_return['id']}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["status"] == "草稿"
    assert detail["total_quantity"] == 1
    assert float(detail["total_amount"]) == 3300
    assert detail["items"][0]["frame_numbers"] == [frame_number]

    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 0
    finance_records = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.related_order_no == sales_return["order_no"]))
    ).scalars().all()
    assert finance_records == []

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_sales_return_draft_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我做销售退货"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "sales_return_draft"
    assert "还不能创建销售退货草稿" in body["message"]
    assert "客户" in body["message"]
    assert "退货明细" in body["message"]
    orders = (await db_session.execute(select(SalesReturnOrder))).scalars().all()
    assert not orders


@pytest.mark.asyncio
async def test_main_agent_resumes_sales_return_draft_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-sales-return-draft-repair-pending-fields"
    vehicle = await _create_vehicle(client)
    account = await create_account(client, name="AI 销售退货恢复账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778496"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "张三",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "帮我做销售退货":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我做销售退货", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"张三，原出库单 {stock_out['order_no']}，金戈150-409D5 银白一辆，售价3200，车架号 {frame_number}",
                "conversation_id": conversation_id,
            },
        )
        before_sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
        before_unit = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
        ).scalar_one()
        assert before_sku is not None
        await db_session.refresh(before_sku)
        await db_session.refresh(before_unit)
        before_stock = before_sku.stock
        before_unit_status = before_unit.status
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "sales_return_draft"
    assert "还不能创建销售退货草稿" in first_body["message"]
    assert "客户" in first_body["message"]
    assert "退货明细" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "sales_return_draft"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "sales_return_draft"
    assert "操作：创建销售退货草稿" in pending_body["message"]
    assert "客户：张三" in pending_body["message"]
    assert f"原出库单：{stock_out['order_no']}" in pending_body["message"]
    assert "金戈150-409D5 银白 x 1" in pending_body["message"]
    assert "售价 3200" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_stock == 0
    assert before_unit_status == "out_stock"

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_return_draft"
    assert "已创建销售退货草稿" in body["message"]
    assert f"原出库单：{stock_out['order_no']}" in body["message"]
    assert "可以告诉我确认这张销售退货草稿" in body["message"]

    order = (
        await db_session.execute(
            select(SalesReturnOrder).where(
                SalesReturnOrder.customer_name == "张三",
                SalesReturnOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.business_type == "零售"
    assert str(order.source_stock_out_order_id) == stock_out["id"]
    assert order.source_stock_out_order_no == stock_out["order_no"]
    assert order.total_quantity == 1
    assert float(order.total_amount) == 3200
    assert order.items[0].frame_numbers == [frame_number]

    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    unit = (await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))).scalar_one()
    assert sku is not None
    await db_session.refresh(sku)
    await db_session.refresh(unit)
    assert sku.stock == 0
    assert unit.status == "out_stock"
    finance_records = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.related_order_no == order.order_no))
    ).scalars().all()
    assert finance_records == []

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_sales_return_draft_asks_for_source_order_when_not_returnable(client, db_session):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我做一笔销售退货，客户张三，金戈150-409D5 银白 1 辆，售价3200",
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_return_draft"
    assert "还不能创建销售退货草稿" in body["message"]
    assert "原销售出库单" in body["message"]
    orders = (await db_session.execute(select(SalesReturnOrder))).scalars().all()
    assert not orders


@pytest.mark.asyncio
async def test_main_agent_creates_sales_exchange_draft_after_confirmation(client, db_session):
    source_vehicle = await _create_vehicle(client)
    replacement_vehicle = await _create_second_vehicle(client)
    account = await create_account(client, name="AI 销售换货草稿账户")
    source_sku_id = source_vehicle["skus"][0]["id"]
    replacement_sku_id = replacement_vehicle["skus"][0]["id"]
    source_frame = "LBUDWDTE2T1778397"
    replacement_frame = "LBUDWDTE2T1778398"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [source_frame],
                },
                {
                    "sku_id": replacement_sku_id,
                    "quantity": 1,
                    "unit_cost": 1800,
                    "frame_numbers": [replacement_frame],
                },
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "张三",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [source_frame],
                    "vehicle_unit_inputs": self_plate_inputs([source_frame]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我做一笔销售换货，客户张三，把金戈150-409D5 银白 1 辆换成劲客100 红色，客户补差额200",
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "sales_exchange_draft"
    assert "创建销售换货草稿" in pending_body["message"]
    assert "客户：张三" in pending_body["message"]
    assert "换出 金戈150-409D5 银白" in pending_body["message"]
    assert "换入 劲客100 红色" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_exchange_draft"
    assert "已创建销售换货草稿" in body["message"]
    assert f"原出库单：{stock_out['order_no']}" in body["message"]
    assert "可以告诉我确认这张销售换货草稿" in body["message"]

    order = (
        await db_session.execute(
            select(SalesExchangeOrder).where(
                SalesExchangeOrder.customer_name == "张三",
                SalesExchangeOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.business_type == "零售"
    assert str(order.source_stock_out_order_id) == stock_out["id"]
    assert order.source_stock_out_order_no == stock_out["order_no"]
    assert order.total_quantity == 1
    assert float(order.total_difference_amount) == 200
    assert order.items[0].frame_numbers == [source_frame]
    assert order.items[0].to_frame_numbers == [replacement_frame]


@pytest.mark.asyncio
async def test_main_agent_uses_sales_exchange_form_context_to_create_draft(client, db_session):
    source_vehicle = await _create_vehicle(client)
    replacement_vehicle = await _create_second_vehicle(client)
    account = await create_account(client, name="AI 销售换货页面账户")
    source_sku_id = source_vehicle["skus"][0]["id"]
    replacement_sku_id = replacement_vehicle["skus"][0]["id"]
    source_frame = "LBUDWDTE2T1778497"
    replacement_frame = "LBUDWDTE2T1778498"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [source_frame],
                },
                {
                    "sku_id": replacement_sku_id,
                    "quantity": 1,
                    "unit_cost": 1800,
                    "frame_numbers": [replacement_frame],
                },
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "页面换货客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [source_frame],
                    "vehicle_unit_inputs": self_plate_inputs([source_frame]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    page_context = {
        "current_path": "/sales-exchange",
        "resource_type": "sales_exchange_form",
        "filters": {
            "business_type": "零售",
            "customer_name": "页面换货客户",
            "warehouse_name": "主仓库",
            "source_stock_out_order_id": stock_out["id"],
            "source_stock_out_order_no": stock_out["order_no"],
            "sales_exchange_form_items": [
                {
                    "from_sku_id": source_sku_id,
                    "from_product_query": source_vehicle["model_name"],
                    "from_color": "银白",
                    "to_sku_id": replacement_sku_id,
                    "to_product_query": replacement_vehicle["model_name"],
                    "to_color": "红色",
                    "quantity": 1,
                    "frame_numbers": [source_frame],
                    "to_frame_numbers": [replacement_frame],
                    "difference_amount": 200,
                }
            ],
        },
    }

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这单先存草稿",
                "context": json.dumps(page_context, ensure_ascii=False),
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "sales_exchange_draft"
    assert "创建销售换货草稿" in pending_body["message"]
    assert "客户：页面换货客户" in pending_body["message"]
    assert f"原出库单：{stock_out['order_no']}" in pending_body["message"]
    assert f"换出 {source_vehicle['model_name']} 银白" in pending_body["message"]
    assert f"换入 {replacement_vehicle['model_name']} 红色" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_exchange_draft"
    assert "已创建销售换货草稿" in body["message"]
    assert "客户：页面换货客户" in body["message"]
    assert f"原出库单：{stock_out['order_no']}" in body["message"]

    order = (
        await db_session.execute(
            select(SalesExchangeOrder).where(
                SalesExchangeOrder.customer_name == "页面换货客户",
                SalesExchangeOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.business_type == "零售"
    assert str(order.source_stock_out_order_id) == stock_out["id"]
    assert order.source_stock_out_order_no == stock_out["order_no"]
    assert order.total_quantity == 1
    assert float(order.total_difference_amount) == 200
    assert order.items[0].frame_numbers == [source_frame]
    assert order.items[0].to_frame_numbers == [replacement_frame]

    source_sku = await db_session.get(VehicleSKU, uuid.UUID(source_sku_id))
    replacement_sku = await db_session.get(VehicleSKU, uuid.UUID(replacement_sku_id))
    assert source_sku is not None
    assert replacement_sku is not None
    await db_session.refresh(source_sku)
    await db_session.refresh(replacement_sku)
    assert source_sku.stock == 0
    assert replacement_sku.stock == 1
    finance_records = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_no == order.order_no)
        )
    ).scalars().all()
    assert finance_records == []


@pytest.mark.asyncio
async def test_main_agent_updates_sales_exchange_draft_after_confirmation(client, db_session):
    source_vehicle = await _create_vehicle(client)
    replacement_vehicle = await _create_second_vehicle(client)
    account = await create_account(client, name="AI 销售换货修改账户")
    source_sku_id = source_vehicle["skus"][0]["id"]
    replacement_sku_id = replacement_vehicle["skus"][0]["id"]
    source_frame = "LBUDWDTE2T1778401"
    replacement_frame = "LBUDWDTE2T1778402"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [source_frame],
                },
                {
                    "sku_id": replacement_sku_id,
                    "quantity": 1,
                    "unit_cost": 1800,
                    "frame_numbers": [replacement_frame],
                },
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "张三",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [source_frame],
                    "vehicle_unit_inputs": self_plate_inputs([source_frame]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()
    sales_exchange_res = await client.post(
        "/api/v1/sales-exchange-orders",
        json={
            "business_type": "零售",
            "source_stock_out_order_id": stock_out["id"],
            "source_stock_out_order_no": stock_out["order_no"],
            "customer_name": "张三",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "from_sku_id": source_sku_id,
                    "to_sku_id": replacement_sku_id,
                    "quantity": 1,
                    "frame_numbers": [source_frame],
                    "to_frame_numbers": [replacement_frame],
                    "difference_amount": 200,
                }
            ],
        },
    )
    assert sales_exchange_res.status_code == 201
    sales_exchange = sales_exchange_res.json()

    detail_before_res = await client.get(f"/api/v1/sales-exchange-orders/{sales_exchange['id']}")
    assert detail_before_res.status_code == 200
    detail_before = detail_before_res.json()
    assert detail_before["status"] == "草稿"
    assert float(detail_before["total_difference_amount"]) == 200

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"把销售换货草稿 {sales_exchange['order_no']} 的差额改成300"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "sales_exchange_draft_update"
    assert "修改销售换货草稿" in pending_body["message"]
    assert sales_exchange["order_no"] in pending_body["message"]
    assert "差额 300" in pending_body["message"]
    assert "只更新草稿" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_exchange_draft_update"
    assert "已更新销售换货草稿" in body["message"]
    assert sales_exchange["order_no"] in body["message"]
    assert "不会确认换货" in body["message"]
    assert "不调整库存" in body["message"]

    detail_after_res = await client.get(f"/api/v1/sales-exchange-orders/{sales_exchange['id']}")
    assert detail_after_res.status_code == 200
    detail_after = detail_after_res.json()
    assert detail_after["status"] == "草稿"
    assert detail_after["total_quantity"] == 1
    assert float(detail_after["total_difference_amount"]) == 300
    assert detail_after["items"][0]["frame_numbers"] == [source_frame]
    assert detail_after["items"][0]["to_frame_numbers"] == [replacement_frame]

    source_sku = await db_session.get(VehicleSKU, uuid.UUID(source_sku_id))
    replacement_sku = await db_session.get(VehicleSKU, uuid.UUID(replacement_sku_id))
    assert source_sku is not None
    assert replacement_sku is not None
    await db_session.refresh(source_sku)
    await db_session.refresh(replacement_sku)
    assert source_sku.stock == 0
    assert replacement_sku.stock == 1
    sales_exchange_finance_records = (
        await db_session.execute(
            select(FinancialRecord).where(FinancialRecord.related_order_no == sales_exchange["order_no"])
        )
    ).scalars().all()
    assert sales_exchange_finance_records == []


@pytest.mark.asyncio
async def test_main_agent_confirms_sales_exchange_draft_after_confirmation(client, db_session):
    source_vehicle = await _create_vehicle(client)
    replacement_vehicle = await _create_second_vehicle(client)
    account = await create_account(client, name="AI 销售换货确认账户")
    source_sku_id = source_vehicle["skus"][0]["id"]
    replacement_sku_id = replacement_vehicle["skus"][0]["id"]
    source_frame = "LBUDWDTE2T1778394"
    replacement_frame = "LBUDWDTE2T1778395"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [source_frame],
                },
                {
                    "sku_id": replacement_sku_id,
                    "quantity": 1,
                    "unit_cost": 1800,
                    "frame_numbers": [replacement_frame],
                },
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "张三",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [source_frame],
                    "vehicle_unit_inputs": self_plate_inputs([source_frame]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()
    sales_exchange_res = await client.post(
        "/api/v1/sales-exchange-orders",
        json={
            "business_type": "零售",
            "source_stock_out_order_id": stock_out["id"],
            "source_stock_out_order_no": stock_out["order_no"],
            "customer_name": "张三",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "from_sku_id": source_sku_id,
                    "to_sku_id": replacement_sku_id,
                    "quantity": 1,
                    "frame_numbers": [source_frame],
                    "to_frame_numbers": [replacement_frame],
                    "difference_amount": 200,
                }
            ],
        },
    )
    assert sales_exchange_res.status_code == 201
    sales_exchange = sales_exchange_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"确认销售换货单 {sales_exchange['order_no']}"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "sales_exchange_confirm"
    assert "确认销售换货" in pending_body["message"]
    assert sales_exchange["order_no"] in pending_body["message"]
    assert "调整换出/换入库存" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_exchange_confirm"
    assert "已确认销售换货" in body["message"]
    assert sales_exchange["order_no"] in body["message"]
    assert "状态：已完成" in body["message"]
    assert "已调整换出/换入库存" in body["message"]

    order = await db_session.get(SalesExchangeOrder, uuid.UUID(sales_exchange["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已完成"
    source_sku = await db_session.get(VehicleSKU, uuid.UUID(source_sku_id))
    replacement_sku = await db_session.get(VehicleSKU, uuid.UUID(replacement_sku_id))
    assert source_sku is not None
    assert replacement_sku is not None
    await db_session.refresh(source_sku)
    await db_session.refresh(replacement_sku)
    assert source_sku.stock == 1
    assert replacement_sku.stock == 0
    source_unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == source_frame))
    ).scalar_one()
    replacement_unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == replacement_frame))
    ).scalar_one()
    assert source_unit.status == "in_stock"
    assert source_unit.outbound_order_no is None
    assert replacement_unit.status == "out_stock"
    assert replacement_unit.outbound_order_no == sales_exchange["order_no"]
    finance_record = (
        await db_session.execute(
            select(FinancialRecord).where(
                FinancialRecord.related_order_no == sales_exchange["order_no"],
                FinancialRecord.related_order_type == "销售换货",
            )
        )
    ).scalar_one()
    assert finance_record.entry_type == "收入"
    assert finance_record.status == "未结清"
    assert float(finance_record.reference_amount) == 200


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_sales_exchange_confirm(client, db_session):
    source_vehicle = await _create_vehicle(client)
    replacement_vehicle = await _create_second_vehicle(client)
    account = await create_account(client, name="AI 上下文销售换货账户")
    source_sku_id = source_vehicle["skus"][0]["id"]
    replacement_sku_id = replacement_vehicle["skus"][0]["id"]
    source_frame = "LBUDWDTE2T1778598"
    replacement_frame = "LBUDWDTE2T1778599"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [source_frame],
                },
                {
                    "sku_id": replacement_sku_id,
                    "quantity": 1,
                    "unit_cost": 1800,
                    "frame_numbers": [replacement_frame],
                },
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "上下文换货客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [source_frame],
                    "vehicle_unit_inputs": self_plate_inputs([source_frame]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()
    sales_exchange_res = await client.post(
        "/api/v1/sales-exchange-orders",
        json={
            "business_type": "零售",
            "source_stock_out_order_id": stock_out["id"],
            "source_stock_out_order_no": stock_out["order_no"],
            "customer_name": "上下文换货客户",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "from_sku_id": source_sku_id,
                    "to_sku_id": replacement_sku_id,
                    "quantity": 1,
                    "frame_numbers": [source_frame],
                    "to_frame_numbers": [replacement_frame],
                    "difference_amount": 200,
                }
            ],
        },
    )
    assert sales_exchange_res.status_code == 201
    sales_exchange = sales_exchange_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月销售换货有哪些？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert sales_exchange["order_no"] in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "确认这张销售换货草稿",
                "conversation_id": first_body["conversation_id"],
            },
        )
        before_confirm_source_sku = await db_session.get(VehicleSKU, uuid.UUID(source_sku_id))
        before_confirm_replacement_sku = await db_session.get(VehicleSKU, uuid.UUID(replacement_sku_id))
        assert before_confirm_source_sku is not None
        assert before_confirm_replacement_sku is not None
        await db_session.refresh(before_confirm_source_sku)
        await db_session.refresh(before_confirm_replacement_sku)
        assert before_confirm_source_sku.stock == 0
        assert before_confirm_replacement_sku.stock == 1
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "sales_exchange_confirm"
    assert "确认销售换货" in pending_body["message"]
    assert sales_exchange["order_no"] in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_exchange_confirm"
    assert "已确认销售换货" in body["message"]
    assert sales_exchange["order_no"] in body["message"]
    assert "状态：已完成" in body["message"]

    order = await db_session.get(SalesExchangeOrder, uuid.UUID(sales_exchange["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已完成"
    source_sku = await db_session.get(VehicleSKU, uuid.UUID(source_sku_id))
    replacement_sku = await db_session.get(VehicleSKU, uuid.UUID(replacement_sku_id))
    assert source_sku is not None
    assert replacement_sku is not None
    await db_session.refresh(source_sku)
    await db_session.refresh(replacement_sku)
    assert source_sku.stock == 1
    assert replacement_sku.stock == 0


@pytest.mark.asyncio
async def test_main_agent_sales_exchange_confirm_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "确认销售换货"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "sales_exchange_confirm"
    assert "还不能确认销售换货" in body["message"]
    assert "要确认的销售换货草稿或单号" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_sales_exchange_draft_update_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "修改销售换货草稿"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "sales_exchange_draft_update"
    assert "还不能更新销售换货草稿" in body["message"]
    assert "要修改的销售换货草稿或单号" in body["message"]
    assert "要改客户、类型、原出库单、数量、差额、车架号还是换货明细" in body["message"]
    orders = (await db_session.execute(select(SalesExchangeOrder))).scalars().all()
    assert not orders


@pytest.mark.asyncio
async def test_main_agent_resumes_sales_exchange_draft_update_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-sales-exchange-draft-update-repair-pending-fields"
    source_vehicle = await _create_vehicle(client)
    replacement_vehicle = await _create_second_vehicle(client)
    account = await create_account(client, name="AI 销售换货修改恢复账户")
    source_sku_id = source_vehicle["skus"][0]["id"]
    replacement_sku_id = replacement_vehicle["skus"][0]["id"]
    source_frame = "LBUDWDTE2T1778701"
    replacement_frame = "LBUDWDTE2T1778702"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [source_frame],
                },
                {
                    "sku_id": replacement_sku_id,
                    "quantity": 1,
                    "unit_cost": 1800,
                    "frame_numbers": [replacement_frame],
                },
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "张三",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [source_frame],
                    "vehicle_unit_inputs": self_plate_inputs([source_frame]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()
    sales_exchange_res = await client.post(
        "/api/v1/sales-exchange-orders",
        json={
            "business_type": "零售",
            "source_stock_out_order_id": stock_out["id"],
            "source_stock_out_order_no": stock_out["order_no"],
            "customer_name": "张三",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "from_sku_id": source_sku_id,
                    "to_sku_id": replacement_sku_id,
                    "quantity": 1,
                    "frame_numbers": [source_frame],
                    "to_frame_numbers": [replacement_frame],
                    "difference_amount": 200,
                }
            ],
        },
    )
    assert sales_exchange_res.status_code == 201
    sales_exchange = sales_exchange_res.json()

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "修改销售换货草稿":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "修改销售换货草稿", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"{sales_exchange['order_no']}，差额改成300",
                "conversation_id": conversation_id,
            },
        )
        before_confirm_res = await client.get(f"/api/v1/sales-exchange-orders/{sales_exchange['id']}")
        source_sku_before = await db_session.get(VehicleSKU, uuid.UUID(source_sku_id))
        replacement_sku_before = await db_session.get(VehicleSKU, uuid.UUID(replacement_sku_id))
        assert source_sku_before is not None
        assert replacement_sku_before is not None
        await db_session.refresh(source_sku_before)
        await db_session.refresh(replacement_sku_before)
        before_source_stock = source_sku_before.stock
        before_replacement_stock = replacement_sku_before.stock
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "sales_exchange_draft_update"
    assert "还不能更新销售换货草稿" in first_body["message"]
    assert "要修改的销售换货草稿或单号" in first_body["message"]
    assert "要修改的内容" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "sales_exchange_draft_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "sales_exchange_draft_update"
    assert "操作：修改销售换货草稿" in pending_body["message"]
    assert f"单据：{sales_exchange['order_no']}" in pending_body["message"]
    assert "差额 300" in pending_body["message"]
    assert "只更新草稿" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm_res.status_code == 200
    assert float(before_confirm_res.json()["total_difference_amount"]) == 200
    assert before_source_stock == 0
    assert before_replacement_stock == 1

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_exchange_draft_update"
    assert "已更新销售换货草稿" in body["message"]
    assert sales_exchange["order_no"] in body["message"]
    assert "不会确认换货" in body["message"]
    assert "不调整库存" in body["message"]

    detail_after_res = await client.get(f"/api/v1/sales-exchange-orders/{sales_exchange['id']}")
    assert detail_after_res.status_code == 200
    detail_after = detail_after_res.json()
    assert detail_after["status"] == "草稿"
    assert detail_after["total_quantity"] == 1
    assert float(detail_after["total_difference_amount"]) == 300
    assert detail_after["items"][0]["frame_numbers"] == [source_frame]
    assert detail_after["items"][0]["to_frame_numbers"] == [replacement_frame]

    source_sku = await db_session.get(VehicleSKU, uuid.UUID(source_sku_id))
    replacement_sku = await db_session.get(VehicleSKU, uuid.UUID(replacement_sku_id))
    assert source_sku is not None
    assert replacement_sku is not None
    await db_session.refresh(source_sku)
    await db_session.refresh(replacement_sku)
    assert source_sku.stock == 0
    assert replacement_sku.stock == 1
    finance_records = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.related_order_no == sales_exchange["order_no"]))
    ).scalars().all()
    assert finance_records == []

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_sales_exchange_draft_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我做销售换货"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "sales_exchange_draft"
    assert "还不能创建销售换货草稿" in body["message"]
    assert "客户" in body["message"]
    assert "换货明细" in body["message"]
    orders = (await db_session.execute(select(SalesExchangeOrder))).scalars().all()
    assert not orders


@pytest.mark.asyncio
async def test_main_agent_resumes_sales_exchange_draft_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-sales-exchange-draft-repair-pending-fields"
    source_vehicle = await _create_vehicle(client)
    replacement_vehicle = await _create_second_vehicle(client)
    account = await create_account(client, name="AI 销售换货恢复账户")
    source_sku_id = source_vehicle["skus"][0]["id"]
    replacement_sku_id = replacement_vehicle["skus"][0]["id"]
    source_frame = "LBUDWDTE2T1778597"
    replacement_frame = "LBUDWDTE2T1778598"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": [source_frame],
                },
                {
                    "sku_id": replacement_sku_id,
                    "quantity": 1,
                    "unit_cost": 1800,
                    "frame_numbers": [replacement_frame],
                },
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "customer_name": "张三",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [source_frame],
                    "vehicle_unit_inputs": self_plate_inputs([source_frame]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "帮我做销售换货":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我做销售换货", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"张三，原出库单 {stock_out['order_no']}，把金戈150-409D5 银白一辆换成劲客100 红色，差额200",
                "conversation_id": conversation_id,
            },
        )
        before_source_sku = await db_session.get(VehicleSKU, uuid.UUID(source_sku_id))
        before_replacement_sku = await db_session.get(VehicleSKU, uuid.UUID(replacement_sku_id))
        source_unit = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == source_frame))
        ).scalar_one()
        replacement_unit = (
            await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == replacement_frame))
        ).scalar_one()
        assert before_source_sku is not None
        assert before_replacement_sku is not None
        await db_session.refresh(before_source_sku)
        await db_session.refresh(before_replacement_sku)
        await db_session.refresh(source_unit)
        await db_session.refresh(replacement_unit)
        before_source_stock = before_source_sku.stock
        before_replacement_stock = before_replacement_sku.stock
        before_source_status = source_unit.status
        before_replacement_status = replacement_unit.status
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "sales_exchange_draft"
    assert "还不能创建销售换货草稿" in first_body["message"]
    assert "客户" in first_body["message"]
    assert "换货明细" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "sales_exchange_draft"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "sales_exchange_draft"
    assert "操作：创建销售换货草稿" in pending_body["message"]
    assert "客户：张三" in pending_body["message"]
    assert f"原出库单：{stock_out['order_no']}" in pending_body["message"]
    assert "换出 金戈150-409D5 银白 -> 换入 劲客100 红色 x 1" in pending_body["message"]
    assert "差额 200" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_source_stock == 0
    assert before_replacement_stock == 1
    assert before_source_status == "out_stock"
    assert before_replacement_status == "in_stock"

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_exchange_draft"
    assert "已创建销售换货草稿" in body["message"]
    assert f"原出库单：{stock_out['order_no']}" in body["message"]
    assert "可以告诉我确认这张销售换货草稿" in body["message"]

    order = (
        await db_session.execute(
            select(SalesExchangeOrder).where(
                SalesExchangeOrder.customer_name == "张三",
                SalesExchangeOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.business_type == "零售"
    assert str(order.source_stock_out_order_id) == stock_out["id"]
    assert order.source_stock_out_order_no == stock_out["order_no"]
    assert order.total_quantity == 1
    assert float(order.total_difference_amount) == 200
    assert order.items[0].frame_numbers == [source_frame]
    assert order.items[0].to_frame_numbers == [replacement_frame]

    source_sku = await db_session.get(VehicleSKU, uuid.UUID(source_sku_id))
    replacement_sku = await db_session.get(VehicleSKU, uuid.UUID(replacement_sku_id))
    source_unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == source_frame))
    ).scalar_one()
    replacement_unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == replacement_frame))
    ).scalar_one()
    assert source_sku is not None
    assert replacement_sku is not None
    await db_session.refresh(source_sku)
    await db_session.refresh(replacement_sku)
    await db_session.refresh(source_unit)
    await db_session.refresh(replacement_unit)
    assert source_sku.stock == 0
    assert replacement_sku.stock == 1
    assert source_unit.status == "out_stock"
    assert replacement_unit.status == "in_stock"
    finance_records = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.related_order_no == order.order_no))
    ).scalars().all()
    assert finance_records == []

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_sales_exchange_draft_asks_for_source_order_when_not_exchangeable(client, db_session):
    await _create_vehicle(client)
    await _create_second_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我做一笔销售换货，客户张三，把金戈150-409D5 银白 1 辆换成劲客100 红色，客户补差额200",
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "sales_exchange_draft"
    assert "还不能创建销售换货草稿" in body["message"]
    assert "原销售出库单" in body["message"]
    orders = (await db_session.execute(select(SalesExchangeOrder))).scalars().all()
    assert not orders


@pytest.mark.asyncio
async def test_main_agent_creates_stock_out_draft_after_confirmation(client, db_session):
    conversation_id = "assistant-stock-out-confirmation-langgraph-trace"
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778350", "LBUDWDTE2T1778351"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我生成销售出库草稿，客户是张三，金戈150-409D5 银白 1 辆，售价3200",
                "conversation_id": conversation_id,
            },
        )
        assert res.status_code == 200
        pending_body = res.json()
        assert pending_body["intent"] == "stock_out_draft"
        assert "我准备执行这个操作" in pending_body["message"]
        assert "创建销售出库草稿" in pending_body["message"]
        pre_confirm_order = (
            await db_session.execute(
                select(StockOutOrder).where(
                    StockOutOrder.customer_name == "张三",
                    StockOutOrder.status == "草稿",
                )
            )
        ).scalar_one_or_none()
        assert pre_confirm_order is None
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_out_draft"
    assert "已创建销售出库草稿" in body["message"]
    assert "可以告诉我确认这张销售出库草稿" in body["message"]
    assert body["draft_order"]["draft_type"] == "stock_out"
    assert body["draft_order"]["operation"] == "created"
    assert body["draft_order"]["status"] == "草稿"
    assert body["draft_order"]["customer_name"] == "张三"
    assert body["draft_order"]["business_type"] in {"零售", "批发"}
    assert body["draft_order"]["total_quantity"] == 1
    assert body["draft_order"]["total_amount"] == "3200.00"
    assert body["draft_order"]["confirmable"] is True
    assert body["draft_order"]["edit_path"].endswith(f"order_id={body['draft_order']['order_id']}")
    assert body["draft_order"]["items"][0]["vehicle_name"] == "金戈150-409D5"
    assert body["draft_order"]["items"][0]["color"] == "银白"
    assert body["draft_order"]["items"][0]["quantity"] == 1
    assert body["draft_order"]["items"][0]["unit_price"] == "3200.00"

    order = (
        await db_session.execute(
            select(StockOutOrder).where(
                StockOutOrder.customer_name == "张三",
                StockOutOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.owner_user_id == uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")
    assert order.total_quantity == 1
    assert float(order.total_amount) == 3200

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(
                AssistantTaskContext.conversation_id == conversation_id,
                AssistantTaskContext.owner_user_id == order.owner_user_id,
            )
        )
    ).scalar_one()
    assert context.task_type == "stock_out_draft"
    assert context.status == "draft_created"
    assert context.payload["draft_order"]["order_id"] == str(order.id)
    assert context.payload["draft_order"]["order_no"] == order.order_no
    assert context.payload["draft_order"]["status"] == "草稿"

    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    assert sku.stock == 2
    movements = (await db_session.execute(select(StockOutMovement))).scalars().all()
    assert movements == []

    result = await db_session.execute(
        select(AuditLog).where(AuditLog.resource_type.in_(["assistant_run", "assistant_tool"]))
    )
    logs = list(result.scalars().all())
    run_logs = [
        item
        for item in logs
        if item.resource_type == "assistant_run"
        and item.detail["request"]["conversation_id"] == conversation_id
    ]
    tool_logs = [
        item
        for item in logs
        if item.resource_type == "assistant_tool"
        and item.detail["conversation_id"] == conversation_id
    ]
    pending_run_log = next(
        item
        for item in run_logs
        if item.detail["request"]["message"] == "帮我生成销售出库草稿，客户是张三，金戈150-409D5 银白 1 辆，售价3200"
    )
    confirmed_run_log = next(item for item in run_logs if item.detail["request"]["message"] == "确认")
    pending_tool_log = next(item for item in tool_logs if item.detail["status"] == "needs_confirmation")
    confirmed_tool_log = next(item for item in tool_logs if item.detail["status"] == "completed")

    assert pending_run_log.detail["decision"]["tool_name"] == "stock_out_draft_create"
    assert pending_run_log.detail["graph"]["tool_result"]["status"] == "needs_confirmation"
    assert pending_run_log.detail["graph"]["tool_result"]["tool_name"] == "stock_out_draft_create"
    pending_graph_nodes = [step["node"] for step in pending_run_log.detail["graph"]["trace"]]
    assert "confirmation_gate" in pending_graph_nodes
    assert "tool_execute" in pending_graph_nodes
    assert "result_formatter" in pending_graph_nodes
    assert "record_trace" in pending_graph_nodes

    assert confirmed_run_log.detail["decision"]["tool_name"] == "stock_out_draft_create"
    assert confirmed_run_log.detail["graph"]["tool_result"]["status"] == "completed"
    assert confirmed_run_log.detail["graph"]["tool_result"]["tool_name"] == "stock_out_draft_create"
    assert confirmed_run_log.detail["graph"]["tool_result"]["draft_order"]["order_no"] == order.order_no
    confirmed_graph_nodes = [step["node"] for step in confirmed_run_log.detail["graph"]["trace"]]
    assert "confirmation_gate" in confirmed_graph_nodes
    assert "tool_execute" in confirmed_graph_nodes
    assert "result_formatter" in confirmed_graph_nodes
    assert "record_trace" in confirmed_graph_nodes

    assert pending_tool_log.detail["tool_name"] == "stock_out_draft_create"
    assert pending_tool_log.detail["write"] is True
    assert pending_tool_log.detail["risk_level"] == "L3"
    assert confirmed_tool_log.detail["tool_name"] == "stock_out_draft_create"
    assert confirmed_tool_log.detail["write"] is True
    assert confirmed_tool_log.detail["risk_level"] == "L3"


@pytest.mark.asyncio
async def test_main_agent_uses_stock_out_form_context_to_create_draft(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    page_context = {
        "current_path": "/stock-out",
        "resource_type": "stock_out_form",
        "filters": {
            "outbound_type": "零售",
            "customer_name": "页面开单客户",
            "warehouse_name": "主仓库",
            "stock_out_form_items": [
                {
                    "sku_id": sku_id,
                    "product_query": vehicle["model_name"],
                    "color": "银白",
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [],
                }
            ],
        },
    }

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "保存这单草稿",
                "context": json.dumps(page_context, ensure_ascii=False),
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "stock_out_draft"
    assert "创建销售出库草稿" in pending_body["message"]
    assert "客户：页面开单客户" in pending_body["message"]
    assert f"1. {vehicle['model_name']} 银白 x 1，售价 3200" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_out_draft"
    assert "已创建销售出库草稿" in body["message"]
    assert "客户：页面开单客户" in body["message"]

    order = (
        await db_session.execute(
            select(StockOutOrder).where(
                StockOutOrder.customer_name == "页面开单客户",
                StockOutOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.total_quantity == 1
    assert float(order.total_amount) == 3200


@pytest.mark.asyncio
async def test_main_agent_updates_stock_out_draft_after_confirmation(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders",
        json={
            "outbound_type": "零售",
            "customer_name": "张三",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"把销售草稿 {stock_out['order_no']} 的金戈售价改成3300"},
        )
        before_confirm_res = await client.get(f"/api/v1/stock-out-orders/{stock_out['id']}")
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "stock_out_draft_update"
    assert "修改销售出库草稿" in pending_body["message"]
    assert "只更新草稿" in pending_body["message"]
    assert before_confirm_res.status_code == 200
    assert float(before_confirm_res.json()["total_amount"]) == 3200
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_out_draft_update"
    assert "已更新销售出库草稿" in body["message"]
    assert "不会确认出库" in body["message"]

    detail_res = await client.get(f"/api/v1/stock-out-orders/{stock_out['id']}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["status"] == "草稿"
    assert detail["total_quantity"] == 1
    assert float(detail["total_amount"]) == 3300
    movements = (
        await db_session.execute(select(StockOutMovement).where(StockOutMovement.order_no == stock_out["order_no"]))
    ).scalars().all()
    assert movements == []
    finance_records = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.related_order_no == stock_out["order_no"]))
    ).scalars().all()
    assert finance_records == []


@pytest.mark.asyncio
async def test_main_agent_stock_out_draft_update_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "修改销售出库草稿"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "stock_out_draft_update"
    assert "还不能更新销售出库草稿" in body["message"]
    assert "要修改的销售出库草稿或单号" in body["message"]
    assert "要改客户、类型、数量、售价、车架号还是出库明细" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_stock_out_draft_update_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-stock-out-draft-update-repair-pending-fields"
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders",
        json={
            "outbound_type": "零售",
            "customer_name": "张三",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "修改销售出库草稿":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "修改销售出库草稿", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": f"{stock_out['order_no']}，金戈售价改成3300",
                "conversation_id": conversation_id,
            },
        )
        before_confirm_res = await client.get(f"/api/v1/stock-out-orders/{stock_out['id']}")
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "stock_out_draft_update"
    assert "还不能更新销售出库草稿" in first_body["message"]
    assert "要修改的销售出库草稿或单号" in first_body["message"]
    assert "要修改的内容" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "stock_out_draft_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "stock_out_draft_update"
    assert "操作：修改销售出库草稿" in pending_body["message"]
    assert f"单据：{stock_out['order_no']}" in pending_body["message"]
    assert "金戈" in pending_body["message"]
    assert "售价 3300" in pending_body["message"]
    assert "只更新草稿" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm_res.status_code == 200
    assert float(before_confirm_res.json()["total_amount"]) == 3200

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_out_draft_update"
    assert "已更新销售出库草稿" in body["message"]
    assert "不会确认出库" in body["message"]

    detail_res = await client.get(f"/api/v1/stock-out-orders/{stock_out['id']}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["status"] == "草稿"
    assert detail["total_quantity"] == 1
    assert float(detail["total_amount"]) == 3300
    movements = (
        await db_session.execute(select(StockOutMovement).where(StockOutMovement.order_no == stock_out["order_no"]))
    ).scalars().all()
    assert movements == []
    finance_records = (
        await db_session.execute(select(FinancialRecord).where(FinancialRecord.related_order_no == stock_out["order_no"]))
    ).scalars().all()
    assert finance_records == []

    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one()
    assert context.owner_user_id == uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")
    assert context.task_type == "stock_out_draft_update"
    assert context.status == "draft_updated"
    assert context.payload["draft_order"]["order_id"] == stock_out["id"]
    assert context.payload["draft_order"]["order_no"] == stock_out["order_no"]
    assert context.payload["draft_order"]["status"] == "草稿"


@pytest.mark.asyncio
async def test_main_agent_confirms_stock_out_draft_after_confirmation(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778353"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number, "LBUDWDTE2T1778354"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders",
        json={
            "outbound_type": "零售",
            "customer_name": "张三",
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"确认出库单 {stock_out['order_no']}"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "stock_out_confirm"
    assert "确认销售出库" in pending_body["message"]
    assert stock_out["order_no"] in pending_body["message"]
    assert "扣减库存" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_out_confirm"
    assert "已确认销售出库" in body["message"]
    assert stock_out["order_no"] in body["message"]
    assert "状态：已出库" in body["message"]

    order = await db_session.get(StockOutOrder, uuid.UUID(stock_out["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已出库"
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 1
    unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_number))
    ).scalar_one()
    assert unit.status == "out_stock"
    assert unit.outbound_order_no == stock_out["order_no"]
    movements = (
        await db_session.execute(
            select(StockOutMovement).where(StockOutMovement.order_no == stock_out["order_no"])
        )
    ).scalars().all()
    assert len(movements) == 1


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_stock_out_confirm(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778593"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number, "LBUDWDTE2T1778594"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders",
        json={
            "outbound_type": "零售",
            "customer_name": "上下文出库客户",
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "最近有哪些销售单据？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert stock_out["order_no"] in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "确认这张销售出库草稿",
                "conversation_id": first_body["conversation_id"],
            },
        )
        before_confirm_sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
        assert before_confirm_sku is not None
        await db_session.refresh(before_confirm_sku)
        assert before_confirm_sku.stock == 2
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "stock_out_confirm"
    assert "确认销售出库" in pending_body["message"]
    assert stock_out["order_no"] in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_out_confirm"
    assert "已确认销售出库" in body["message"]
    assert stock_out["order_no"] in body["message"]
    assert "状态：已出库" in body["message"]

    order = await db_session.get(StockOutOrder, uuid.UUID(stock_out["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已出库"
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 1


@pytest.mark.asyncio
async def test_main_agent_uses_page_resource_id_for_stock_out_confirm(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "LBUDWDTE2T1778693"
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "页面上下文供应商",
            "warehouse_name": "主仓库",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": [frame_number, "LBUDWDTE2T1778694"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders",
        json={
            "outbound_type": "零售",
            "customer_name": "页面上下文出库客户",
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "received_amount": 0,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201
    stock_out = stock_out_res.json()

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "确认这张销售出库草稿",
                "context": json.dumps(
                    {
                        "current_path": f"/sales-documents?id={stock_out['id']}",
                        "resource_type": "stock_out_order",
                        "resource_id": stock_out["id"],
                        "filters": {"id": stock_out["id"]},
                    }
                ),
            },
        )
        before_confirm_sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
        assert before_confirm_sku is not None
        await db_session.refresh(before_confirm_sku)
        assert before_confirm_sku.stock == 2
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "stock_out_confirm"
    assert "确认销售出库" in pending_body["message"]
    assert stock_out["order_no"] in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_out_confirm"
    assert "已确认销售出库" in body["message"]
    assert stock_out["order_no"] in body["message"]
    assert "状态：已出库" in body["message"]

    order = await db_session.get(StockOutOrder, uuid.UUID(stock_out["id"]))
    assert order is not None
    await db_session.refresh(order)
    assert order.status == "已出库"
    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    await db_session.refresh(sku)
    assert sku.stock == 1


@pytest.mark.asyncio
async def test_main_agent_stock_out_confirm_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "确认销售出库"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "stock_out_confirm"
    assert "还不能确认销售出库" in body["message"]
    assert "要确认的销售出库草稿或单号" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_treats_sales_order_phrase_as_stock_out_draft(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778352"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮张三开一单金戈150-409D5 银白 1 辆，售价3200"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "stock_out_draft"
    assert "客户：张三" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert "已创建销售出库草稿" in body["message"]
    order = (
        await db_session.execute(
            select(StockOutOrder).where(
                StockOutOrder.customer_name == "张三",
                StockOutOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.outbound_type == "零售"
    assert order.total_quantity == 1


@pytest.mark.asyncio
async def test_main_agent_sales_order_phrase_accepts_brand_color_vehicle_reference(client, db_session):
    payload = {
        "brand": "雅迪",
        "model_name": "冠能T5",
        "vehicle_category": "两轮车",
        "vehicle_type": None,
        "battery_spec": "60V20Ah",
        "cost_price": 2200,
        "sale_price": 3100,
        "status": "在售",
        "skus": [{"color": "红色"}],
    }
    vehicle_res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert vehicle_res.status_code == 201
    vehicle = vehicle_res.json()
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2200,
                    "frame_numbers": ["LBUDWDTE2T1778353"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮张三开一单雅迪红色那辆车"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "stock_out_draft"
    assert "客户：张三" in pending_body["message"]
    assert "雅迪 红色 x 1" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert "已创建销售出库草稿" in body["message"]

    order = (
        await db_session.execute(
            select(StockOutOrder).where(
                StockOutOrder.customer_name == "张三",
                StockOutOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.outbound_type == "零售"
    assert order.total_quantity == 1
    assert float(order.total_amount) == 3100


@pytest.mark.asyncio
async def test_main_agent_treats_wholesale_dealer_phrase_as_stock_out_draft(client, db_session):
    vehicle = await _create_second_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 1800,
                    "frame_numbers": ["LBUDWDTE2T1778354", "LBUDWDTE2T1778355"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "批发给南城经销商两辆劲客100红色"},
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "stock_out_draft"
    assert "客户：南城经销商" in pending_body["message"]
    assert "类型：批发" in pending_body["message"]
    assert "劲客100 红色 x 2" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert "已创建销售出库草稿" in body["message"]

    order = (
        await db_session.execute(
            select(StockOutOrder).where(
                StockOutOrder.customer_name == "南城经销商",
                StockOutOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.outbound_type == "批发"
    assert order.total_quantity == 2
    assert float(order.total_amount) == 5200


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "followup_message",
    [
        "帮张三开一单这辆车，红色，售价3200",
        "帮张三开一单那辆车，红色，售价3200",
        "帮张三开一单那台车，红色，售价3200",
        "帮张三开一单那款车，红色，售价3200",
    ],
)
async def test_main_agent_uses_context_vehicle_for_stock_out_draft(client, db_session, followup_message):
    payload = {
        "brand": "金彭",
        "model_name": "金戈150-409D5",
        "vehicle_category": "三轮车",
        "vehicle_type": "三开",
        "battery_spec": "60V20Ah",
        "cost_price": 2600,
        "sale_price": 3200,
        "status": "在售",
        "skus": [{"color": "银白"}, {"color": "红色"}],
    }
    vehicle_res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert vehicle_res.status_code == 201
    vehicle = vehicle_res.json()
    red_sku_id = next(sku["id"] for sku in vehicle["skus"] if sku["color"] == "红色")
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": red_sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778367"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金戈现在有多少辆？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "金戈150-409D5 当前库存 1 辆" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": followup_message,
                "conversation_id": first_body["conversation_id"],
            },
        )
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    pending_body = res.json()
    assert pending_body["intent"] == "stock_out_draft"
    assert "创建销售出库草稿" in pending_body["message"]
    assert "客户：张三" in pending_body["message"]
    assert "金戈150-409D5 红色 x 1" in pending_body["message"]
    assert "售价 3200" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_out_draft"
    assert "已创建销售出库草稿" in body["message"]

    order = (
        await db_session.execute(
            select(StockOutOrder).where(
                StockOutOrder.customer_name == "张三",
                StockOutOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.outbound_type == "零售"
    assert order.total_quantity == 1
    assert float(order.total_amount) == 3200

    sku = await db_session.get(VehicleSKU, uuid.UUID(red_sku_id))
    assert sku is not None
    assert sku.stock == 1
    movements = (await db_session.execute(select(StockOutMovement))).scalars().all()
    assert movements == []


@pytest.mark.asyncio
async def test_main_agent_uses_context_customer_for_stock_out_draft(client, db_session):
    counterparty_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert counterparty_res.status_code == 201
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778368"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三是谁？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "张三客户" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "给他开一单金戈150-409D5 银白，售价3200",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        before_confirm_orders = (
            await db_session.execute(select(StockOutOrder).where(StockOutOrder.customer_name == "张三客户"))
        ).scalars().all()
        assert before_confirm_orders == []
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "stock_out_draft"
    assert "创建销售出库草稿" in pending_body["message"]
    assert "客户：张三客户" in pending_body["message"]
    assert "金戈150-409D5 银白 x 1" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "stock_out_draft"
    assert "已创建销售出库草稿" in body["message"]

    order = (
        await db_session.execute(
            select(StockOutOrder).where(
                StockOutOrder.customer_name == "张三客户",
                StockOutOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.outbound_type == "零售"
    assert order.total_quantity == 1
    assert float(order.total_amount) == 3200

    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    assert sku.stock == 1
    movements = (await db_session.execute(select(StockOutMovement))).scalars().all()
    assert movements == []


@pytest.mark.asyncio
async def test_main_agent_stock_out_draft_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我生成销售出库草稿"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "stock_out_draft"
    assert "还不能创建销售出库草稿" in body["message"]
    assert "客户" in body["message"]
    assert "出库明细" in body["message"]
    orders = (await db_session.execute(select(StockOutOrder))).scalars().all()
    assert not orders


@pytest.mark.asyncio
async def test_main_agent_sales_order_phrase_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我开单"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "stock_out_draft"
    assert "还不能创建销售出库草稿" in body["message"]
    assert "客户" in body["message"]
    assert "出库明细" in body["message"]
    orders = (await db_session.execute(select(StockOutOrder))).scalars().all()
    assert not orders


@pytest.mark.asyncio
async def test_main_agent_resumes_stock_out_draft_when_user_only_supplies_missing_fields(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if "开单" in message:
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        ask_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我开单"},
        )
        assert ask_res.status_code == 200
        ask_body = ask_res.json()
        conversation_id = ask_body["conversation_id"]

        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        assert pending_context is not None
        assert pending_context.task_type == "stock_out_draft"
        assert pending_context.status == "waiting_for_fields"

        fill_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "张三，金戈150-409D5 银白一辆，售价3200",
                "conversation_id": conversation_id,
            },
        )
        assert fill_res.status_code == 200
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert ask_body["intent"] == "stock_out_draft"
    assert "还不能创建销售出库草稿" in ask_body["message"]
    assert "客户" in ask_body["message"]
    assert "出库明细" in ask_body["message"]

    fill_body = fill_res.json()
    assert fill_body["intent"] == "stock_out_draft"
    assert "创建销售出库草稿" in fill_body["message"]
    assert "客户：张三" in fill_body["message"]
    assert "金戈150-409D5 银白 x 1" in fill_body["message"]
    assert "售价 3200" in fill_body["message"]
    assert "确认后我再提交" in fill_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in fill_body["agent_trace"])

    assert confirm_res.status_code == 200
    confirm_body = confirm_res.json()
    assert confirm_body["intent"] == "stock_out_draft"
    assert "已创建销售出库草稿" in confirm_body["message"]

    order = (
        await db_session.execute(
            select(StockOutOrder).where(
                StockOutOrder.customer_name == "张三",
                StockOutOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.outbound_type == "零售"
    assert order.total_quantity == 1
    assert float(order.total_amount) == 3200
    assert [item.sku_id for item in order.items] == [uuid.UUID(sku_id)]


@pytest.mark.asyncio
async def test_assistant_entry_uses_tool_level_permissions(client):
    finance_headers = await _create_staff_headers(client, username="assistant_finance_user", role="财务")

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            headers=finance_headers,
            data={"message": "这个月赚了多少钱？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "finance_query"
    assert "本月净收入" in body["message"]


@pytest.mark.asyncio
async def test_assistant_tool_gateway_denies_missing_tool_permission(client, db_session):
    warehouse_headers = await _create_staff_headers(client, username="assistant_warehouse_user", role="仓管")
    conversation_id = "assistant-permission-denied-langgraph-trace"

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            headers=warehouse_headers,
            data={"message": "这个月赚了多少钱？", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "finance_query"
    assert "没有权限" in body["message"]
    assert "finance.manage" in body["message"]

    result = await db_session.execute(
        select(AuditLog).where(
            AuditLog.resource_type.in_(["assistant_run", "assistant_tool"]),
        )
    )
    logs = list(result.scalars().all())
    run_log = next(
        item
        for item in logs
        if item.resource_type == "assistant_run"
        and item.detail["request"]["conversation_id"] == conversation_id
    )
    tool_log = next(
        item
        for item in logs
        if item.resource_type == "assistant_tool"
        and item.detail["conversation_id"] == conversation_id
    )
    assert run_log.detail["decision"]["tool_name"] == "financial_summary_lookup"
    assert run_log.detail["graph"]["tool_result"]["status"] == "denied"
    assert run_log.detail["graph"]["tool_result"]["tool_name"] == "financial_summary_lookup"
    graph_nodes = [step["node"] for step in run_log.detail["graph"]["trace"]]
    assert "business_subgraph_router" in graph_nodes
    assert "confirmation_gate" in graph_nodes
    assert "tool_execute" in graph_nodes
    assert "result_formatter" in graph_nodes
    assert "record_trace" in graph_nodes
    assert tool_log.detail["tool_name"] == "financial_summary_lookup"
    assert tool_log.detail["status"] == "denied"
    assert tool_log.detail["risk_level"] == "L1"
    assert "finance.manage" in tool_log.summary


@pytest.mark.asyncio
async def test_main_agent_platform_admin_can_query_customer_companies(client):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "AI平台测试公司",
            "username": "ai-platform-owner@example.com",
            "phone": "13900009101",
            "password": "Platform-ai-2026",
            "real_name": "平台测试管理员",
            "access_status": "试用",
            "trial_days": 14,
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "AI平台测试公司开通状态是什么？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "platform_company_query"
    assert "AI平台测试公司" in body["message"]
    assert "开通状态：试用" in body["message"]
    assert "平台测试管理员" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_platform_company_query_requires_platform_admin(client):
    normal_admin_headers = await _create_staff_headers(
        client,
        username="assistant_non_platform_admin",
        role="超级管理员",
    )

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            headers=normal_admin_headers,
            data={"message": "有哪些客户公司？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "platform_company_query"
    assert "只有平台管理员" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_platform_admin_can_create_update_and_reset_customer_company(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        create_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": (
                    "开通客户公司 AI平台写入公司，联系人写入管理员，账号 ai-platform-write@example.com，"
                    "手机号13900009102，初始密码 Platform-write-2026，试用14天"
                )
            },
        )
        assert create_res.status_code == 200
        create_pending = create_res.json()
        assert create_pending["intent"] == "platform_company_create"
        assert "密码不能通过 AI 助手提交" in create_pending["message"]
        assert "Platform-write-2026" not in create_pending["message"]
        before_create = (
            await db_session.execute(select(User).where(User.company_name == "AI平台写入公司"))
        ).scalar_one_or_none()
        assert before_create is None

        create_confirm = await _confirm_assistant_action(client, create_pending["conversation_id"])
        assert create_confirm.status_code == 200
        create_body = create_confirm.json()
        assert "Platform-write-2026" not in create_body["message"]
        after_denied_create = (
            await db_session.execute(select(User).where(User.company_name == "AI平台写入公司"))
        ).scalar_one_or_none()
        assert after_denied_create is None

        direct_create_res = await client.post(
            "/api/v1/platform/companies",
            json={
                "company_name": "AI平台写入公司",
                "username": "ai-platform-write@example.com",
                "password": "Platform-write-2026",
                "real_name": "写入管理员",
                "phone": "13900009102",
                "access_status": "试用",
                "trial_days": 14,
            },
        )
        assert direct_create_res.status_code == 201

        update_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把AI平台写入公司转正式，备注已付款"},
        )
        assert update_res.status_code == 200
        update_pending = update_res.json()
        assert update_pending["intent"] == "platform_company_update"
        assert "开通状态改为：正式" in update_pending["message"]
        update_confirm = await _confirm_assistant_action(client, update_pending["conversation_id"])
        assert update_confirm.status_code == 200
        assert "开通状态：试用 -> 正式" in update_confirm.json()["message"]

        reset_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把AI平台写入公司管理员密码重置为 Reset-platform-2026"},
        )
        assert reset_res.status_code == 200
        reset_pending = reset_res.json()
        assert reset_pending["intent"] == "platform_company_admin_password_reset"
        assert "密码不能通过 AI 助手提交" in reset_pending["message"]
        assert "Reset-platform-2026" not in reset_pending["message"]
        reset_confirm = await _confirm_assistant_action(client, reset_pending["conversation_id"])
    finally:
        monkeypatch.undo()

    assert reset_confirm.status_code == 200
    reset_body = reset_confirm.json()
    assert "Reset-platform-2026" not in reset_body["message"]

    list_res = await client.get("/api/v1/platform/companies", params={"search": "AI平台写入公司"})
    assert list_res.status_code == 200
    item = list_res.json()["items"][0]
    assert item["access"]["status"] == "正式"
    assert item["access"]["note"] == "已付款"

    client.cookies.clear()
    old_login = await client.post(
        "/api/v1/auth/login",
        json={"username": "ai-platform-write@example.com", "password": "Platform-write-2026"},
    )
    assert old_login.status_code == 200
    client.cookies.clear()
    new_login = await client.post(
        "/api/v1/auth/login",
        json={"username": "ai-platform-write@example.com", "password": "Reset-platform-2026"},
    )
    assert new_login.status_code == 400
    client.cookies.clear()


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_platform_company_update(client):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "AI平台写入公司",
            "username": "ai-platform-context-update@example.com",
            "password": "Platform-update-2026",
            "real_name": "上下文管理员",
            "access_status": "试用",
            "trial_days": 14,
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "AI平台写入公司开通状态是什么？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "AI平台写入公司" in first_body["message"]
        assert "开通状态：试用" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "把这家公司转正式，备注已付款",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "platform_company_update"
    assert "更新客户公司" in pending_body["message"]
    assert "客户公司：AI平台写入公司" in pending_body["message"]
    assert "开通状态改为：正式" in pending_body["message"]
    assert "备注改为：已付款" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "platform_company_update"
    assert "已更新客户公司 AI平台写入公司" in body["message"]
    assert "开通状态：试用 -> 正式" in body["message"]

    list_res = await client.get("/api/v1/platform/companies", params={"search": "AI平台写入公司"})
    assert list_res.status_code == 200
    item = list_res.json()["items"][0]
    assert item["access"]["status"] == "正式"
    assert item["access"]["note"] == "已付款"


@pytest.mark.asyncio
async def test_main_agent_uses_page_resource_id_for_platform_company_update(client):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "AI页面上下文公司",
            "username": "ai-platform-page-context@example.com",
            "password": "Platform-page-2026",
            "real_name": "页面上下文管理员",
            "access_status": "试用",
            "trial_days": 14,
        },
    )
    assert create_res.status_code == 201
    company_id = create_res.json()["id"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "把这家公司转正式，备注已付款",
                "context": json.dumps(
                    {
                        "current_path": f"/platform/companies?platform_company_id={company_id}",
                        "resource_type": "platform_company",
                        "resource_id": company_id,
                        "filters": {"platform_company_id": company_id},
                    }
                ),
            },
        )
        assert res.status_code == 200
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "platform_company_update"
    assert "更新客户公司" in pending_body["message"]
    assert "客户公司：AI页面上下文公司" in pending_body["message"]
    assert "开通状态改为：正式" in pending_body["message"]
    assert "备注改为：已付款" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "platform_company_update"
    assert "已更新客户公司 AI页面上下文公司" in body["message"]
    assert "开通状态：试用 -> 正式" in body["message"]

    list_res = await client.get("/api/v1/platform/companies", params={"search": "AI页面上下文公司"})
    assert list_res.status_code == 200
    item = list_res.json()["items"][0]
    assert item["access"]["status"] == "正式"
    assert item["access"]["note"] == "已付款"


@pytest.mark.asyncio
async def test_main_agent_uses_context_for_platform_company_admin_password_reset(client):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "AI平台写入公司",
            "username": "ai-platform-context-reset@example.com",
            "password": "Platform-reset-old-2026",
            "real_name": "上下文管理员",
            "access_status": "试用",
            "trial_days": 14,
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "AI平台写入公司开通状态是什么？"},
        )
        assert first_res.status_code == 200
        first_body = first_res.json()
        assert "AI平台写入公司" in first_body["message"]

        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "重置这家公司管理员密码为 Reset-platform-2026",
                "conversation_id": first_body["conversation_id"],
            },
        )
        assert res.status_code == 200
        confirm_res = await _confirm_assistant_action(client, res.json().get("conversation_id"))
    finally:
        monkeypatch.undo()

    pending_body = res.json()
    assert pending_body["intent"] == "platform_company_admin_password_reset"
    assert "密码不能通过 AI 助手提交" in pending_body["message"]
    assert "Reset-platform-2026" not in pending_body["message"]

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert "Reset-platform-2026" not in body["message"]

    client.cookies.clear()
    old_login = await client.post(
        "/api/v1/auth/login",
        json={"username": "ai-platform-context-reset@example.com", "password": "Platform-reset-old-2026"},
    )
    assert old_login.status_code == 200
    client.cookies.clear()
    new_login = await client.post(
        "/api/v1/auth/login",
        json={"username": "ai-platform-context-reset@example.com", "password": "Reset-platform-2026"},
    )
    assert new_login.status_code == 400
    client.cookies.clear()


@pytest.mark.asyncio
async def test_main_agent_platform_company_create_requires_platform_admin(client):
    normal_admin_headers = await _create_staff_headers(
        client,
        username="assistant_non_platform_company_writer",
        role="超级管理员",
    )

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            headers=normal_admin_headers,
            data={
                "message": (
                    "开通客户公司 AI平台写入公司，联系人写入管理员，账号 ai-platform-write@example.com，"
                    "初始密码 Platform-write-2026"
                )
            },
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "platform_company_create"
    assert "只有平台管理员" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_platform_company_create_asks_for_missing_fields(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "开通客户公司"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "platform_company_create"
    assert "还不能开通客户公司" in body["message"]
    assert "公司名称" in body["message"]
    assert "联系人" in body["message"]
    assert "初始密码" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_resumes_platform_company_create_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-platform-company-create-repair-pending-fields"

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "开通客户公司":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "开通客户公司", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": (
                    "公司名称 AI平台恢复公司，联系人 平台恢复管理员，账号 ai-platform-repair@example.com，"
                    "手机号13900009103，初始密码 Platform-repair-2026，试用14天"
                ),
                "conversation_id": conversation_id,
            },
        )
        before_confirm = (
            await db_session.execute(select(User).where(User.company_name == "AI平台恢复公司"))
        ).scalar_one_or_none()
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "platform_company_create"
    assert "还不能开通客户公司" in first_body["message"]
    assert "公司名称" in first_body["message"]
    assert "联系人" in first_body["message"]
    assert "初始密码" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "platform_company_create"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "platform_company_create"
    assert "密码不能通过 AI 助手提交" in pending_body["message"]
    assert "Platform-repair-2026" not in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert before_confirm is None

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert "Platform-repair-2026" not in body["message"]

    created = (
        await db_session.execute(select(User).where(User.username == "ai-platform-repair@example.com"))
    ).scalar_one_or_none()
    assert created is None


@pytest.mark.asyncio
async def test_main_agent_resumes_platform_company_update_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-platform-company-update-repair-pending-fields"
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "AI平台恢复更新公司",
            "username": "ai-platform-update-repair@example.com",
            "password": "Platform-update-2026",
            "real_name": "平台更新管理员",
            "access_status": "试用",
            "trial_days": 14,
        },
    )
    assert create_res.status_code == 201

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "把客户公司转正式":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "把客户公司转正式", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "AI平台恢复更新公司 备注已付款", "conversation_id": conversation_id},
        )
        before_list = await client.get("/api/v1/platform/companies", params={"search": "AI平台恢复更新公司"})
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "platform_company_update"
    assert "还不能更新客户公司" in first_body["message"]
    assert "要修改的客户公司" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "platform_company_update"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "platform_company_update"
    assert "更新客户公司" in pending_body["message"]
    assert "客户公司：AI平台恢复更新公司" in pending_body["message"]
    assert "开通状态改为：正式" in pending_body["message"]
    assert "备注改为：已付款" in pending_body["message"]
    assert "确认后我再提交" in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])

    assert before_list.status_code == 200
    before_item = before_list.json()["items"][0]
    assert before_item["access"]["status"] == "试用"
    assert before_item["access"].get("note") in (None, "")

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert body["intent"] == "platform_company_update"
    assert "已更新客户公司 AI平台恢复更新公司" in body["message"]
    assert "开通状态：试用 -> 正式" in body["message"]
    assert "备注：未设置 -> 已付款" in body["message"]

    list_res = await client.get("/api/v1/platform/companies", params={"search": "AI平台恢复更新公司"})
    assert list_res.status_code == 200
    item = list_res.json()["items"][0]
    assert item["access"]["status"] == "正式"
    assert item["access"]["note"] == "已付款"


@pytest.mark.asyncio
async def test_main_agent_resumes_platform_company_admin_password_reset_when_user_only_supplies_missing_fields(
    client,
    db_session,
):
    conversation_id = "assistant-platform-company-admin-password-reset-repair-pending-fields"
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "AI平台恢复重置公司",
            "username": "ai-platform-reset-repair@example.com",
            "password": "Platform-reset-old-2026",
            "real_name": "平台重置管理员",
            "access_status": "试用",
            "trial_days": 14,
        },
    )
    assert create_res.status_code == 201
    user = (
        await db_session.execute(select(User).where(User.username == "ai-platform-reset-repair@example.com"))
    ).scalar_one()
    assert verify_password("Platform-reset-old-2026", user.password_hash or "")

    async def classify(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        if message == "重置客户公司管理员密码":
            return _test_main_agent_decision(message=message, has_images=has_images)
        return MainAgentDecision(intent="general_chat", summary="模型误判为普通闲聊", model="test-model")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "重置客户公司管理员密码", "conversation_id": conversation_id},
        )
        pending_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
            )
        ).scalar_one_or_none()
        pending_task_type = pending_context.task_type if pending_context is not None else None
        pending_status = pending_context.status if pending_context is not None else None
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "AI平台恢复重置公司 新密码 Reset-platform-2026", "conversation_id": conversation_id},
        )
        await db_session.refresh(user)
        old_password_still_valid = verify_password("Platform-reset-old-2026", user.password_hash or "")
        confirm_res = await _confirm_assistant_action(client, conversation_id)
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    first_body = first_res.json()
    assert first_body["intent"] == "platform_company_admin_password_reset"
    assert "还不能重置客户公司管理员密码" in first_body["message"]
    assert "要重置密码的客户公司" in first_body["message"]
    assert "新密码" in first_body["message"]
    assert pending_context is not None
    assert pending_task_type == "platform_company_admin_password_reset"
    assert pending_status == "waiting_for_fields"

    assert second_res.status_code == 200
    pending_body = second_res.json()
    assert pending_body["intent"] == "platform_company_admin_password_reset"
    assert "密码不能通过 AI 助手提交" in pending_body["message"]
    assert "Reset-platform-2026" not in pending_body["message"]
    assert any(step["action"] == "repair_pending_fields" for step in pending_body["agent_trace"])
    assert old_password_still_valid

    assert confirm_res.status_code == 200
    body = confirm_res.json()
    assert "Reset-platform-2026" not in body["message"]

    await db_session.refresh(user)
    assert verify_password("Platform-reset-old-2026", user.password_hash or "")


@pytest.mark.asyncio
async def test_assistant_counterparty_create_respects_tool_permission(client, db_session):
    warehouse_headers = await _create_staff_headers(
        client,
        username="assistant_counterparty_denied_user",
        role="仓管",
    )

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            headers=warehouse_headers,
            data={"message": "新增客户张三，电话13900001111"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "counterparty_create"
    assert "没有权限" in body["message"]
    assert "counterparties.manage" in body["message"]
    counterparties = (await db_session.execute(select(Counterparty))).scalars().all()
    assert counterparties == []


@pytest.mark.asyncio
async def test_assistant_audits_context_plan_and_tool_call(client, db_session):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这个月赚了多少钱？",
                "context": json.dumps(
                    {
                        "current_path": "/finance?status=unpaid",
                        "page_title": "财务",
                        "resource_type": "financial_record",
                        "filters": {"status": "unpaid"},
                    },
                    ensure_ascii=False,
                ),
            },
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    result = await db_session.execute(
        select(AuditLog).where(AuditLog.resource_type.in_(["assistant_run", "assistant_tool"]))
    )
    logs = list(result.scalars().all())
    assert {item.resource_type for item in logs} >= {"assistant_run", "assistant_tool"}
    run_log = next(
        item
        for item in logs
        if item.resource_type == "assistant_run"
        and item.detail["context"]["page"]["current_path"] == "/finance?status=unpaid"
    )
    tool_log = next(
        item
        for item in logs
        if item.resource_type == "assistant_tool"
        and item.detail["context"]["page"]["current_path"] == "/finance?status=unpaid"
    )
    assert run_log.detail["decision"]["tool_name"] == "financial_summary_lookup"
    assert run_log.detail["decision"]["prompt_versions"]["main_agent"].startswith("main-agent-")
    assert run_log.detail["context"]["page"]["current_path"] == "/finance?status=unpaid"
    assert run_log.detail["graph"]["tool_result"]["tool_name"] == "financial_summary_lookup"
    assert run_log.detail["graph"]["tool_result"]["status"] == "completed"
    assert any(step["node"] == "tool_execute" for step in run_log.detail["graph"]["trace"])
    assert any(step["node"] == "result_formatter" for step in run_log.detail["graph"]["trace"])
    assert tool_log.detail["tool_name"] == "financial_summary_lookup"
    assert tool_log.detail["status"] == "completed"


@pytest.mark.asyncio
async def test_assistant_replay_lists_runs_and_tool_calls(client):
    conversation_id = "assistant-replay-test"

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月赚了多少钱？", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()
    assert res.status_code == 200

    replay_res = await client.get(
        "/api/v1/assistant/runs",
        params={"conversation_id": conversation_id},
    )
    assert replay_res.status_code == 200
    body = replay_res.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["conversation_id"] == conversation_id
    assert item["message"] == "这个月赚了多少钱？"
    assert item["intent"] == "finance_query"
    assert item["tool_name"] == "financial_summary_lookup"
    assert item["model_call"]["model"] == "test-model"
    assert item["model_call"]["provider"] is None
    assert item["model_call"]["prompt_chars"] is None
    assert item["tool_result"]["tool_name"] == "financial_summary_lookup"
    assert item["tool_result"]["status"] == "completed"
    assert any(step["node"] == "tool_execute" for step in item["graph_trace"])
    assert any(step["node"] == "result_formatter" for step in item["graph_trace"])
    assert any(step["node"] == "record_trace" for step in item["graph_trace"])
    assert item["tool_calls"][0]["tool_name"] == "financial_summary_lookup"
    assert item["tool_calls"][0]["module"] == "finance"
    assert item["tool_calls"][0]["status"] == "completed"
    assert item["tool_calls"][0]["confirmation_mode"] == "gateway"
    assert item["tool_calls"][0]["requires_confirmation"] is False
    assert item["tool_calls"][0]["input_schema"] == "FinancialSummaryInput"
    assert item["tool_calls"][0]["output_schema"] == "AssistantToolStandardOutput"
    assert item["tool_calls"][0]["service_method"] == "_handle_financial_summary"
    assert item["tool_calls"][0]["tenant_scope_required"] is True
    assert item["tool_calls"][0]["audit_resource_type"] == "assistant_tool"
    assert item["tool_calls"][0]["normalization_applied"] is False


@pytest.mark.asyncio
async def test_main_agent_persists_and_passes_conversation_history(client, db_session):
    conversation_id = "assistant-history-test"

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "你能做什么？", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()
    assert first_res.status_code == 200

    captured: dict[str, list] = {}

    async def classify_with_history(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        captured["history"] = conversation_history or []
        return MainAgentDecision(
            intent="capability_help",
            summary="模型使用会话历史判断为能力说明",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify_with_history)
    try:
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "继续说", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()

    assert second_res.status_code == 200
    assert any(item.role == "user" and item.content == "你能做什么？" for item in captured["history"])
    assert any(
        item.role == "assistant" and "我现在可以帮你用自然语言操作金车管" in item.content
        for item in captured["history"]
    )

    rows = (
        await db_session.execute(
            select(AssistantConversationMessage).where(
                AssistantConversationMessage.conversation_id == conversation_id,
            )
        )
    ).scalars().all()
    assert len(rows) == 4


@pytest.mark.asyncio
async def test_main_agent_conversation_history_is_tenant_isolated(client, db_session):
    conversation_id = "shared-conversation-id"
    other_owner_id = uuid.UUID("22222222-2222-4222-8222-222222222222")
    db_session.add(
        User(
            id=other_owner_id,
            username="assistant-other-owner",
            password_hash="test",
            real_name="其他租户",
            role="超级管理员",
            status="启用",
        )
    )
    await db_session.flush()
    db_session.add(
        AssistantConversationMessage(
            owner_user_id=other_owner_id,
            conversation_id=conversation_id,
            role="user",
            content="其他租户的敏感问题",
            message_metadata={},
            created_by_user_id=other_owner_id,
        )
    )
    await db_session.flush()

    captured: dict[str, list] = {}

    async def classify_with_history(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
        active_task_context=None,
    ):
        captured["history"] = conversation_history or []
        return MainAgentDecision(
            intent="capability_help",
            summary="模型使用当前租户历史",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify_with_history)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "继续", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    assert all("其他租户" not in item.content for item in captured["history"])
    assert captured["history"] == []


@pytest.mark.asyncio
async def test_assistant_task_context_is_tenant_isolated(db_session):
    conversation_id = "shared-task-context-id"
    current_owner_id = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")
    other_owner_id = uuid.UUID("33333333-3333-4333-8333-333333333333")
    current_user = await db_session.get(User, current_owner_id)
    assert current_user is not None
    db_session.add(
        User(
            id=other_owner_id,
            username="assistant-other-task-owner",
            password_hash="test",
            real_name="其他任务租户",
            role="超级管理员",
            status="启用",
        )
    )
    await db_session.flush()
    db_session.add(
        AssistantTaskContext(
            owner_user_id=other_owner_id,
            conversation_id=conversation_id,
            task_type="stock_in",
            status="waiting_for_fields",
            payload={"secret": "其他租户草稿状态"},
        )
    )
    await db_session.flush()

    service = AssistantMemoryService(db_session, current_user)
    assert await service.load_task_context(conversation_id) is None

    await service.save_task_context(
        conversation_id=conversation_id,
        task_type="stock_in",
        status="current_owner_task",
        payload={"secret": "当前租户草稿状态"},
    )
    await db_session.flush()

    loaded = await service.load_task_context(conversation_id)
    assert loaded is not None
    assert loaded.owner_user_id == current_owner_id
    assert loaded.payload == {"secret": "***"}


@pytest.mark.asyncio
async def test_assistant_knowledge_is_tenant_isolated(client, db_session):
    current_owner_id = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")
    other_owner_id = uuid.UUID("44444444-4444-4444-8444-444444444444")
    db_session.add(
        User(
            id=other_owner_id,
            username="assistant-other-knowledge-owner",
            password_hash="test",
            real_name="其他知识租户",
            role="超级管理员",
            status="启用",
        )
    )
    db_session.add_all(
        [
            AssistantMemory(
                owner_user_id=other_owner_id,
                memory_type="knowledge_article",
                memory_key="tenant-isolation-sop",
                value={
                    "title": "其他租户隔离 SOP",
                    "content": "其他租户专属知识，不应出现在当前租户。",
                    "tags": ["隔离"],
                },
                source="test",
            ),
            AssistantMemory(
                owner_user_id=current_owner_id,
                memory_type="knowledge_article",
                memory_key="tenant-isolation-sop",
                value={
                    "title": "当前租户隔离 SOP",
                    "content": "当前租户专属知识，可以正常看到。",
                    "tags": ["隔离"],
                },
                source="test",
            ),
        ]
    )
    await db_session.flush()

    res = await client.get("/api/v1/assistant/knowledge")
    assert res.status_code == 200
    custom_items = [item for item in res.json()["items"] if item["source"] == "custom"]
    custom_text = json.dumps(custom_items, ensure_ascii=False)
    assert "当前租户专属知识" in custom_text
    assert "其他租户专属知识" not in custom_text


@pytest.mark.asyncio
async def test_assistant_replay_is_tenant_isolated(client, db_session):
    conversation_id = "shared-replay-conversation-id"
    current_owner_id = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")
    other_owner_id = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
    db_session.add(
        User(
            id=other_owner_id,
            username="assistant-other-replay-owner",
            password_hash="test",
            real_name="其他回放租户",
            role="超级管理员",
            status="启用",
        )
    )
    db_session.add_all(
        [
            AuditLog(
                owner_user_id=other_owner_id,
                actor_user_id=other_owner_id,
                actor_name="其他回放租户",
                action="assistant.message",
                resource_type="assistant_run",
                summary="其他租户回复",
                detail={
                    "request": {"conversation_id": conversation_id, "message": "其他租户问题"},
                    "decision": {"intent": "inventory_query", "tool_name": "other_tool"},
                    "context": {},
                    "graph": {"trace": [], "tool_result": {"tool_name": "other_tool", "status": "completed"}},
                },
            ),
            AuditLog(
                owner_user_id=other_owner_id,
                actor_user_id=other_owner_id,
                actor_name="其他回放租户",
                action="assistant.tool",
                resource_type="assistant_tool",
                summary="其他租户工具",
                detail={
                    "conversation_id": conversation_id,
                    "tool_name": "other_tool",
                    "status": "completed",
                    "arguments": {},
                    "result": {"secret": "other"},
                },
            ),
            AuditLog(
                owner_user_id=current_owner_id,
                actor_user_id=current_owner_id,
                actor_name="陈学文",
                action="assistant.message",
                resource_type="assistant_run",
                summary="当前租户回复",
                detail={
                    "request": {"conversation_id": conversation_id, "message": "当前租户问题"},
                    "decision": {"intent": "finance_query", "tool_name": "current_tool"},
                    "context": {},
                    "graph": {"trace": [], "tool_result": {"tool_name": "current_tool", "status": "completed"}},
                },
            ),
            AuditLog(
                owner_user_id=current_owner_id,
                actor_user_id=current_owner_id,
                actor_name="陈学文",
                action="assistant.tool",
                resource_type="assistant_tool",
                summary="当前租户工具",
                detail={
                    "conversation_id": conversation_id,
                    "tool_name": "current_tool",
                    "status": "completed",
                    "arguments": {},
                    "result": {"visible": "current"},
                },
            ),
        ]
    )
    await db_session.flush()

    res = await client.get("/api/v1/assistant/runs", params={"conversation_id": conversation_id})
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["message"] == "当前租户问题"
    assert item["tool_name"] == "current_tool"
    assert item["tool_calls"][0]["tool_name"] == "current_tool"
    replay_text = json.dumps(body, ensure_ascii=False)
    assert "其他租户问题" not in replay_text
    assert "other_tool" not in replay_text


@pytest.mark.asyncio
async def test_stock_in_agent_defaults_supplier_from_latest_confirmed_stock_in(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    prior_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778300"],
                }
            ],
        },
    )
    assert prior_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778301",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "帮我入库这几辆车"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["stock_in"]["draft_payload"]["supplier_name"] == "历史供应商"
    assert body["stock_in"]["draft_payload"]["warehouse_name"] == "主仓库"
    assert body["stock_in"]["can_confirm"] is True
    assert body["stock_in_auto"]["status"] == "waiting_for_confirmation"
    assert body["message"] == "请确认入库信息。"
    assert body["stock_in_auto"]["records"] == [
        {
            "model_name": "金戈150-409D5",
            "color": "银白",
            "frame_number": "LBUDWDTE2T1778301",
            "unit_cost": "2600.00",
        }
    ]
    assert body["editable_draft"]["submit_payload"]["rows"][0]["unit_cost"] == "2600.00"
    assert body["editable_draft"]["validation_errors"] == []


@pytest.mark.asyncio
async def test_main_agent_waits_for_confirmation_before_stock_in_when_cost_is_provided(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    prior_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778300"],
                }
            ],
        },
    )
    assert prior_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778308",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "入库，进价2600"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["stock_in_auto"]["status"] == "waiting_for_confirmation"
    assert body["stock_in_auto"]["order_no"] is None
    assert body["stock_in_auto"]["records"] == [
        {
            "model_name": "金戈150-409D5",
            "color": "银白",
            "frame_number": "LBUDWDTE2T1778308",
            "unit_cost": "2600",
        }
    ]
    assert body["message"] == "请确认入库信息。"
    assert body["confirmation"] is None
    vehicle_res = await client.get(f"/api/v1/vehicles/{vehicle['id']}")
    assert vehicle_res.status_code == 200
    assert vehicle_res.json()["skus"][0]["stock"] == 1

    confirm_res = await _confirm_assistant_action(client, body["conversation_id"])
    assert confirm_res.status_code == 200
    confirm_body = confirm_res.json()
    assert confirm_body["stock_in_auto"]["status"] == "draft_created"
    assert confirm_body["stock_in_auto"]["order_no"].startswith("RK")
    assert confirm_body["stock_in_auto"]["records"] == body["stock_in_auto"]["records"]
    assert confirm_body["confirmation"]["type"] == "stock_in_draft"
    assert confirm_body["confirmation"]["confirm_action"] == "stock_in_confirm"
    assert confirm_body["confirmation"]["edit_url"].startswith("/stock-in?order_id=")
    assert "已创建入库草稿" in confirm_body["message"]
    assert "不会增加库存" in confirm_body["message"]
    draft_order = (
        await db_session.execute(
            select(StockInOrder).where(
                StockInOrder.order_no == confirm_body["stock_in_auto"]["order_no"],
                StockInOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert draft_order.owner_user_id == uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")
    assert draft_order.total_quantity == 1
    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(
                AssistantTaskContext.conversation_id == body["conversation_id"],
                AssistantTaskContext.owner_user_id == draft_order.owner_user_id,
            )
        )
    ).scalar_one()
    assert context.task_type == "stock_in"
    assert context.status == "draft_created"
    assert context.payload["summary"]["order_id"] == str(draft_order.id)
    assert context.payload["summary"]["order_no"] == draft_order.order_no
    vehicle_unit = (
        await db_session.execute(
            select(VehicleUnit).where(VehicleUnit.frame_number == "LBUDWDTE2T1778308")
        )
    ).scalar_one_or_none()
    assert vehicle_unit is None

    vehicle_res = await client.get(f"/api/v1/vehicles/{vehicle['id']}")
    assert vehicle_res.status_code == 200
    assert vehicle_res.json()["skus"][0]["stock"] == 1

    memory_rows = (
        await db_session.execute(
            select(AssistantMemory).where(
                AssistantMemory.memory_type.in_({"supplier_by_sku", "last_unit_cost_by_sku"}),
                AssistantMemory.memory_key == sku_id,
            )
        )
    ).scalars().all()
    assert memory_rows == []


@pytest.mark.asyncio
async def test_main_agent_routes_image_stock_in_locally_without_model_arguments(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    prior_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778300"],
                }
            ],
        },
    )
    assert prior_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise AssertionError("image stock-in fast path should not call the intent model")

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778318",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "入库，进价2600"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "stock_in"
    assert body["stock_in_auto"]["status"] == "waiting_for_confirmation"
    assert body["stock_in_auto"]["order_no"] is None
    assert body["stock_in_auto"]["records"][0]["frame_number"] == "LBUDWDTE2T1778318"
    assert any(
        step["agent"] == "local_router" and step["action"] == "image_stock_in_fast_path"
        for step in body["agent_trace"]
    )


@pytest.mark.asyncio
async def test_main_agent_normalizes_fixed_stock_in_auto_arguments_from_model(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    prior_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778300"],
                }
            ],
        },
    )
    assert prior_res.status_code == 201

    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="stock_in",
            summary="模型判断为拍照入库，但返回了错误参数。",
            model="fake-model",
            tool_name="stock_in_auto",
            arguments={"mode": "wrong", "items": [{"unexpected": True}]},
        )

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778319",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "帮我入库这几辆车，进价2600"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["stock_in_auto"]["status"] == "waiting_for_confirmation"
    assert body["stock_in_auto"]["records"][0]["frame_number"] == "LBUDWDTE2T1778319"
    assert "工具参数不完整" not in body["message"]


@pytest.mark.asyncio
async def test_tool_gateway_replay_logs_raw_and_normalized_stock_in_auto_arguments(db_session):
    current_user = await db_session.get(User, uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100"))
    assert current_user is not None

    async def auto_stock_in(**kwargs):
        return (
            AssistantAutoStockInOut(
                status="failed",
                message="stubbed stock-in execution",
            ),
            AssistantStockInPrepareOut(
                message="stubbed stock-in preparation",
                rows=[],
                draft_payload=StockInOrderUpsert(items=[]),
                matched_count=0,
                issue_count=0,
                can_create_draft=False,
                can_confirm=False,
            ),
        )

    stock_in_agent = stock_in_agent_service.AssistantStockInAgentService(db_session, current_user)
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent, "auto_stock_in", auto_stock_in)
    try:
        gateway = AssistantToolGateway(db_session, current_user, stock_in_agent=stock_in_agent)
        await gateway.execute(
            tool_name="stock_in_auto",
            arguments={"mode": "wrong", "items": [{"unexpected": True}]},
            request=AssistantToolExecutionRequest(
                message="帮我入库这几辆车",
                images=[],
                supplier_name=None,
                warehouse_name=None,
                conversation_id="gateway-normalizer-test",
                runtime_context=build_runtime_context(
                    current_user=current_user,
                    page_context=AssistantPageContext(current_path="/assistant"),
                ),
            ),
        )
    finally:
        monkeypatch.undo()

    result = await db_session.execute(
        select(AuditLog)
        .where(AuditLog.resource_type == "assistant_tool")
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    )
    tool_log = next(
        item
        for item in result.scalars().all()
        if item.detail.get("tool_name") == "stock_in_auto"
    )
    assert tool_log.detail["raw_arguments"] == {"mode": "wrong", "items": [{"unexpected": True}]}
    assert tool_log.detail["normalized_arguments"] == {"mode": "auto_stock_in"}
    assert tool_log.detail["final_arguments"] == {"mode": "auto_stock_in"}
    assert tool_log.detail["normalization_applied"] is True
    assert tool_log.detail["requires_confirmation"] is False
    assert tool_log.detail["module"] == "purchase"
    assert tool_log.detail["service_method"] == "_handle_stock_in_auto"


@pytest.mark.asyncio
async def test_main_agent_does_not_create_missing_vehicle_for_stock_in(client, db_session):
    conversation_id = "test-stock-in-context"

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778309",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        ask_res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "入库", "conversation_id": conversation_id},
        )
        assert ask_res.status_code == 200
        ask_body = ask_res.json()
        assert ask_body["stock_in_auto"]["status"] == "waiting_for_vehicle_info"
        assert ask_body["message"] == "有 1 辆车需要确认信息。"
        saved_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(
                    AssistantTaskContext.conversation_id == conversation_id,
                    AssistantTaskContext.status == "waiting_for_vehicle_info",
                )
            )
        ).scalar_one()
        assert saved_context.payload["prepared"]["rows"][0]["model_name"] == "金戈150-409D5"

        confirm_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "品牌金彭，三轮车，三开，供应商是测试供应商，进价2600",
                "conversation_id": conversation_id,
            },
        )
    finally:
        monkeypatch.undo()

    assert confirm_res.status_code == 200
    confirm_body = confirm_res.json()
    assert confirm_body["stock_in_auto"]["status"] == "waiting_for_vehicle_info"
    assert any(error["field"] == "rows" for error in confirm_body["editable_draft"]["validation_errors"])
    submit_payload_text = json.dumps(confirm_body["editable_draft"]["submit_payload"], ensure_ascii=False)
    assert "vehicle_input" not in submit_payload_text
    assert "vehicle_category" not in submit_payload_text
    vehicle_after_followup = (
        await db_session.execute(
            select(Vehicle).where(Vehicle.model_name == "金戈150-409D5")
        )
    ).scalar_one_or_none()
    assert vehicle_after_followup is None

    final_res = await client.post(
        f"/api/v1/assistant/drafts/{conversation_id}/confirm",
        json={"version": confirm_body["editable_draft"]["version"]},
    )
    assert final_res.status_code == 400
    assert "请先修正草稿" in final_res.json()["detail"]
    vehicle_after_confirm = (
        await db_session.execute(
            select(Vehicle).where(Vehicle.model_name == "金戈150-409D5")
        )
    ).scalar_one_or_none()
    assert vehicle_after_confirm is None


@pytest.mark.asyncio
async def test_main_agent_applies_corrected_vehicle_model_name_before_stock_in_confirm(client, db_session):
    conversation_id = "test-stock-in-corrected-vehicle-name"
    payload = {
        "brand": "金彭",
        "model_name": "开拓者2-110-405D5标准版",
        "vehicle_category": "三轮车",
        "vehicle_type": "三开",
        "battery_spec": "60V20Ah",
        "cost_price": 2600,
        "sale_price": 3200,
        "status": "在售",
        "skus": [{"color": "冰川蓝"}],
    }
    vehicle_res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert vehicle_res.status_code == 201
    existing_vehicle = vehicle_res.json()

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDT01T8945804",
            model_name="开拓者2-110-40505标准版",
            color="冰川蓝",
            label_date="2026-06-04",
            confidence=86,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        ask_res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "入库", "conversation_id": conversation_id},
        )
        assert ask_res.status_code == 200
        ask_body = ask_res.json()
        assert ask_body["stock_in_auto"]["status"] == "waiting_for_supplier"
        assert ask_body["editable_draft"]["stock_in"]["rows"][0]["model_name"] == "开拓者2-110-40505标准版"
        assert ask_body["editable_draft"]["stock_in"]["rows"][0]["system_model_name"] == "开拓者2-110-405D5标准版"

        correction_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "车型叫开拓者2-110-405D5标准版，品牌金彭，三轮车，三开，供应商是测试供应商，进价2600",
                "conversation_id": conversation_id,
            },
        )
    finally:
        monkeypatch.undo()

    assert correction_res.status_code == 200
    correction_body = correction_res.json()
    assert correction_body["stock_in_auto"]["status"] == "waiting_for_confirmation"
    assert correction_body["editable_draft"]["stock_in"]["rows"][0]["model_name"] == "开拓者2-110-40505标准版"
    assert correction_body["editable_draft"]["stock_in"]["rows"][0]["system_model_name"] == "开拓者2-110-405D5标准版"
    assert "开拓者2-110-40505标准版" not in correction_body["message"]
    assert correction_body["stock_in"]["rows"][0]["system_model_name"] == "开拓者2-110-405D5标准版"

    final_res = await _confirm_assistant_action(client, conversation_id)
    assert final_res.status_code == 200
    final_body = final_res.json()
    assert final_body["stock_in_auto"]["status"] == "draft_created"
    assert final_body["stock_in_auto"]["records"][0]["model_name"] == "开拓者2-110-405D5标准版"
    assert final_body["stock_in_auto"]["records"][0]["frame_number"] == "LBUDWDT01T8945804"

    wrong_vehicle = (
        await db_session.execute(
            select(Vehicle).where(Vehicle.model_name == "开拓者2-110-40505标准版")
        )
    ).scalar_one_or_none()
    corrected_vehicle = (
        await db_session.execute(
            select(Vehicle).where(Vehicle.model_name == "开拓者2-110-405D5标准版")
        )
    ).scalar_one_or_none()
    assert wrong_vehicle is None
    assert corrected_vehicle is not None
    assert str(corrected_vehicle.id) == existing_vehicle["id"]


@pytest.mark.asyncio
async def test_main_agent_matches_existing_vehicle_when_ocr_drops_model_code_letter(client):
    payload = {
        "brand": "金彭",
        "model_name": "开拓者2-110-405D5标准版",
        "vehicle_category": "三轮车",
        "vehicle_type": "三开",
        "battery_spec": "60V20Ah",
        "cost_price": 2600,
        "sale_price": 3200,
        "status": "在售",
        "skus": [{"color": "星河灰"}],
    }
    vehicle_res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert vehicle_res.status_code == 201
    vehicle = vehicle_res.json()
    sku_id = vehicle["skus"][0]["id"]

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTC9T8945579",
            model_name="开拓者2-110-4055标准版",
            color="星河灰",
            label_date="2026-05-06",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "入库，供应商是测试供应商，进价2600"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["stock_in_auto"]["status"] == "waiting_for_confirmation"
    row = body["stock_in"]["rows"][0]
    assert row["status"] == "matched"
    assert row["model_name"] == "开拓者2-110-4055标准版"
    assert row["system_model_name"] == "开拓者2-110-405D5标准版"
    assert row["system_color"] == "星河灰"
    assert row["sku_id"] == sku_id
    assert any("车型按系统资料纠正为" in warning for warning in row["warnings"])
    assert body["editable_draft"]["validation_errors"] == []
    assert body["stock_in_auto"]["records"][0]["model_name"] == "开拓者2-110-405D5标准版"


@pytest.mark.asyncio
async def test_assistant_draft_update_does_not_accept_catalog_fields(client, db_session):
    conversation_id = "test-editable-stock-in-draft-correct-model"

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDT01T8945814",
            model_name="开拓者2-110-40505标准版",
            color="冰川蓝",
            label_date="2026-06-04",
            confidence=86,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        ask_res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "入库", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()

    assert ask_res.status_code == 200
    ask_body = ask_res.json()
    draft = ask_body["editable_draft"]
    assert draft["draft_id"] == conversation_id
    assert draft["action_type"] == "stock_in_auto"
    assert draft["stock_in"]["rows"][0]["model_name"] == "开拓者2-110-40505标准版"

    update_res = await client.patch(
        f"/api/v1/assistant/drafts/{conversation_id}",
        json={
            "version": draft["version"],
            "supplier_name": "测试供应商",
            "warehouse_name": "主仓库",
            "rows": [
                {
                    "row_index": 0,
                    "model_name": "开拓者2-110-405D5标准版",
                    "brand": "金彭",
                    "color": "冰川蓝",
                    "frame_number": "LBUDWDT01T8945814",
                    "vehicle_category": "三轮车",
                    "vehicle_type": "三开",
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert update_res.status_code == 200
    updated = update_res.json()
    assert updated["version"] != draft["version"]
    assert updated["status"] == "waiting_for_vehicle_info"
    assert any(error["field"] == "rows" for error in updated["validation_errors"])
    assert updated["stock_in"]["rows"][0]["model_name"] == "开拓者2-110-40505标准版"
    submit_payload_text = json.dumps(updated["submit_payload"], ensure_ascii=False)
    assert "vehicle_input" not in submit_payload_text
    assert "vehicle_category" not in submit_payload_text
    assert "vehicle_type" not in submit_payload_text

    confirm_res = await client.post(
        f"/api/v1/assistant/drafts/{conversation_id}/confirm",
        json={"version": updated["version"]},
    )
    assert confirm_res.status_code == 400
    assert "请先修正草稿" in confirm_res.json()["detail"]

    wrong_vehicle = (
        await db_session.execute(
            select(Vehicle).where(Vehicle.model_name == "开拓者2-110-40505标准版")
        )
    ).scalar_one_or_none()
    corrected_vehicle = (
        await db_session.execute(
            select(Vehicle).where(Vehicle.model_name == "开拓者2-110-405D5标准版")
        )
    ).scalar_one_or_none()
    assert wrong_vehicle is None
    assert corrected_vehicle is None

    audit_rows = (
        await db_session.execute(
            select(AuditLog)
            .where(
                AuditLog.resource_type == "assistant_draft",
                AuditLog.resource_no == conversation_id,
            )
            .order_by(AuditLog.created_at.asc(), AuditLog.id.asc())
        )
    ).scalars().all()
    update_log = next(item for item in audit_rows if item.action == "assistant.draft_update")
    assert update_log.detail["before"]["rows"][0]["ocr_model_name"] == "开拓者2-110-40505标准版"
    assert update_log.detail["after"]["rows"][0]["ocr_model_name"] == "开拓者2-110-40505标准版"


@pytest.mark.asyncio
async def test_assistant_draft_update_defaults_missing_unit_cost_to_zero(client):
    payload = {
        "brand": "金彭",
        "model_name": "金戈150-409D5",
        "vehicle_category": "三轮车",
        "vehicle_type": "三开",
        "battery_spec": "60V20Ah",
        "cost_price": None,
        "sale_price": 3200,
        "status": "在售",
        "skus": [{"color": "银白"}],
    }
    vehicle_res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert vehicle_res.status_code == 201

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778321",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        ask_res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "入库", "conversation_id": "test-editable-stock-in-draft-missing-cost"},
        )
    finally:
        monkeypatch.undo()

    assert ask_res.status_code == 200
    draft = ask_res.json()["editable_draft"]
    assert draft["submit_payload"]["rows"][0]["unit_cost"] == "0"
    update_res = await client.patch(
        "/api/v1/assistant/drafts/test-editable-stock-in-draft-missing-cost",
        json={
            "version": draft["version"],
            "supplier_name": "测试供应商",
            "warehouse_name": "主仓库",
            "rows": [
                {
                    "row_index": 0,
                    "model_name": "金戈150-409D5",
                    "brand": "金彭",
                    "color": "银白",
                    "frame_number": "LBUDWDTE2T1778321",
                    "vehicle_category": "三轮车",
                    "vehicle_type": "三开",
                }
            ],
        },
    )
    assert update_res.status_code == 200
    body = update_res.json()
    assert body["status"] == "waiting_for_confirmation"
    assert body["submit_payload"]["rows"][0]["unit_cost"] == "0"
    assert not any(error["field"] == "unit_cost" for error in body["validation_errors"])

    confirm_res = await client.post(
        "/api/v1/assistant/drafts/test-editable-stock-in-draft-missing-cost/confirm",
        json={"version": body["version"]},
    )
    assert confirm_res.status_code == 200
    confirm_body = confirm_res.json()
    assert confirm_body["stock_in_auto"]["status"] == "draft_created"
    assert confirm_body["stock_in_auto"]["records"] == [
        {
            "model_name": "金戈150-409D5",
            "color": "银白",
            "frame_number": "LBUDWDTE2T1778321",
            "unit_cost": "0",
        }
    ]


@pytest.mark.asyncio
async def test_assistant_draft_version_and_cancel_guards(client):
    conversation_id = "test-editable-stock-in-draft-version-cancel"

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDT01T8945824",
            model_name="开拓者2-110-40505标准版",
            color="冰川蓝",
            label_date="2026-06-04",
            confidence=86,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        ask_res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "入库", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()
    assert ask_res.status_code == 200
    draft = ask_res.json()["editable_draft"]

    payload = {
        "version": draft["version"],
        "supplier_name": "测试供应商",
        "warehouse_name": "主仓库",
        "rows": [
            {
                "row_index": 0,
                "model_name": "开拓者2-110-405D5标准版",
                "brand": "金彭",
                "color": "冰川蓝",
                "frame_number": "LBUDWDT01T8945824",
                "vehicle_category": "三轮车",
                "vehicle_type": "三开",
                "unit_cost": 2600,
            }
        ],
    }
    first_update = await client.patch(f"/api/v1/assistant/drafts/{conversation_id}", json=payload)
    assert first_update.status_code == 200
    stale_update = await client.patch(f"/api/v1/assistant/drafts/{conversation_id}", json=payload)
    assert stale_update.status_code == 400
    assert "已更新" in stale_update.json()["detail"]

    updated = first_update.json()
    cancel_res = await client.post(
        f"/api/v1/assistant/drafts/{conversation_id}/cancel",
        json={"version": updated["version"]},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"

    confirm_res = await client.post(
        f"/api/v1/assistant/drafts/{conversation_id}/confirm",
        json={"version": cancel_res.json()["version"]},
    )
    assert confirm_res.status_code == 400
    assert "已取消" in confirm_res.json()["detail"]


@pytest.mark.asyncio
async def test_assistant_draft_api_is_tenant_isolated(client, db_session):
    conversation_id = "test-editable-stock-in-draft-tenant-isolation"

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDT01T8945834",
            model_name="开拓者2-110-40505标准版",
            color="冰川蓝",
            label_date="2026-06-04",
            confidence=86,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        ask_res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "入库", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()
    assert ask_res.status_code == 200
    draft = ask_res.json()["editable_draft"]

    other_owner_id = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
    db_session.add(
        User(
            id=other_owner_id,
            username="assistant-other-draft-owner",
            password_hash="test",
            real_name="其他草稿租户",
            role="超级管理员",
            status="启用",
        )
    )
    await db_session.flush()
    other_user = await db_session.get(User, other_owner_id)
    assert other_user is not None
    other_service = AssistantEditableDraftService(db_session, other_user)

    with pytest.raises(NotFoundError):
        await other_service.get_draft(conversation_id)
    with pytest.raises(NotFoundError):
        await other_service.update_draft(
            conversation_id,
            AssistantDraftUpdateIn(
                version=draft["version"],
                supplier_name="其他供应商",
                rows=[],
            ),
        )
    with pytest.raises(NotFoundError):
        await other_service.confirm_draft(conversation_id, AssistantDraftVersionIn(version=draft["version"]))
    with pytest.raises(NotFoundError):
        await other_service.cancel_draft(conversation_id, AssistantDraftVersionIn(version=draft["version"]))


@pytest.mark.asyncio
async def test_main_agent_resumes_stock_in_vehicle_info_when_main_model_unavailable(client):
    conversation_id = "test-stock-in-resume-without-main-model"
    classify_calls: list[tuple[str, bool]] = []

    async def classify(self, *, message, has_images, **kwargs):
        classify_calls.append((message, has_images))
        if has_images:
            return _test_main_agent_decision(message=message, has_images=has_images)
        raise RuntimeError("main model unavailable after pending stock-in context")

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778310",
            model_name="开拓者2-110-405D5标准版",
            color="星河灰",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        ask_res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "帮我把这些车入一下库", "conversation_id": conversation_id},
        )
        assert ask_res.status_code == 200
        ask_body = ask_res.json()
        assert ask_body["stock_in_auto"]["status"] == "waiting_for_vehicle_info"

        partial_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "都是金彭 然后都是三开", "conversation_id": conversation_id},
        )
        assert partial_res.status_code == 200
        partial_body = partial_res.json()
        assert partial_body["stock_in_auto"]["status"] == "waiting_for_vehicle_info"
        assert partial_body["message"] == "有 1 辆车需要确认信息。"
        assert main_agent_service.MAIN_AGENT_UNAVAILABLE_MESSAGE not in partial_body["message"]
        assert partial_body["editable_draft"]["action_type"] == "stock_in_auto"
    finally:
        monkeypatch.undo()

    assert classify_calls == [("帮我把这些车入一下库", True)]


@pytest.mark.asyncio
async def test_main_agent_does_not_confirm_stock_in_when_user_changes_subject(client):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778319",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        ask_res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "入库，供应商是测试供应商，进价2600"},
        )
        assert ask_res.status_code == 200
        ask_body = ask_res.json()
        assert ask_body["stock_in_auto"]["status"] == "waiting_for_confirmation"

        follow_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "我再想一下", "conversation_id": ask_body["conversation_id"]},
        )
    finally:
        monkeypatch.undo()

    assert follow_res.status_code == 200
    follow_body = follow_res.json()
    assert follow_body["stock_in_auto"]["status"] == "waiting_for_confirmation"
    assert follow_body["stock_in_auto"]["order_no"] is None
    assert follow_body["message"] == "请确认入库信息。"


@pytest.mark.asyncio
async def test_main_agent_does_not_add_missing_vehicle_color_for_stock_in(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    prior_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778320"],
                }
            ],
        },
    )
    assert prior_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778321",
            model_name="金戈150-409D5",
            color="红色",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "入库，进价2700"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["stock_in_auto"]["status"] == "waiting_for_vehicle_info"
    assert body["message"] == "有 1 辆车需要确认信息。"
    assert not any(error["field"] == "unit_cost" for error in body["editable_draft"]["validation_errors"])
    assert any(error["field"] == "rows" for error in body["editable_draft"]["validation_errors"])
    assert body["stock_in"]["draft_payload"]["supplier_name"] == "历史供应商"
    vehicle_res = await client.get(f"/api/v1/vehicles/{vehicle['id']}")
    assert vehicle_res.status_code == 200
    stock_by_color = {sku["color"]: sku["stock"] for sku in vehicle_res.json()["skus"]}
    assert stock_by_color == {"银白": 1}

    confirm_res = await client.post(
        f"/api/v1/assistant/drafts/{body['conversation_id']}/confirm",
        json={"version": body["editable_draft"]["version"]},
    )
    assert confirm_res.status_code == 400
    assert "请先修正草稿" in confirm_res.json()["detail"]

    vehicle_res = await client.get(f"/api/v1/vehicles/{vehicle['id']}")
    assert vehicle_res.status_code == 200
    vehicle_body = vehicle_res.json()
    stock_by_color = {sku["color"]: sku["stock"] for sku in vehicle_body["skus"]}
    assert stock_by_color == {"银白": 1}


@pytest.mark.asyncio
async def test_assistant_draft_can_add_missing_vehicle_color_before_stock_in(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    prior_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778330"],
                }
            ],
        },
    )
    assert prior_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778331",
            model_name="金戈150-409D5",
            color="红色",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        ask_res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "入库，进价2700"},
        )
    finally:
        monkeypatch.undo()

    assert ask_res.status_code == 200
    ask_body = ask_res.json()
    assert ask_body["stock_in_auto"]["status"] == "waiting_for_vehicle_info"
    draft = ask_body["editable_draft"]
    assert any(error["field"] == "rows" for error in draft["validation_errors"])

    update_res = await client.patch(
        f"/api/v1/assistant/drafts/{ask_body['conversation_id']}",
        json={
            "version": draft["version"],
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "rows": [
                {
                    "row_index": 0,
                    "frame_number": "LBUDWDTE2T1778331",
                    "unit_cost": 2700,
                    "corrected_color": "红色",
                    "add_missing_color": True,
                }
            ],
        },
    )
    assert update_res.status_code == 200
    updated = update_res.json()
    assert updated["status"] == "waiting_for_confirmation"
    assert updated["validation_errors"] == []
    assert updated["submit_payload"]["rows"][0]["add_missing_color"] is True
    assert updated["submit_payload"]["rows"][0]["missing_color"] == "红色"

    confirm_res = await client.post(
        f"/api/v1/assistant/drafts/{ask_body['conversation_id']}/confirm",
        json={"version": updated["version"]},
    )
    assert confirm_res.status_code == 200
    confirm_body = confirm_res.json()
    assert confirm_body["stock_in_auto"]["status"] == "draft_created"
    assert confirm_body["stock_in_auto"]["records"] == [
        {
            "model_name": "金戈150-409D5",
            "color": "红色",
            "frame_number": "LBUDWDTE2T1778331",
            "unit_cost": "2700.0",
        }
    ]

    vehicle_res = await client.get(f"/api/v1/vehicles/{vehicle['id']}")
    assert vehicle_res.status_code == 200
    stock_by_color = {sku["color"]: sku["stock"] for sku in vehicle_res.json()["skus"]}
    assert stock_by_color == {"银白": 1, "红色": 0}


@pytest.mark.asyncio
async def test_main_agent_auto_stock_in_keeps_failed_image_marked(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    prior_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778311"],
                }
            ],
        },
    )
    assert prior_res.status_code == 201

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    async def extract(self, image):
        if image.file_name == "bad.jpg":
            raise RuntimeError("boom")
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778312",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files=[
                ("files", ("ok.jpg", b"image-bytes", "image/jpeg")),
                ("files", ("bad.jpg", b"image-bytes", "image/jpeg")),
            ],
            data={"message": "入库，进价2600"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["stock_in_auto"]["status"] == "waiting_for_confirmation"
    assert len(body["stock_in_auto"]["records"]) == 1
    assert body["stock_in_auto"]["issues"][0]["file_name"] == "bad.jpg"
    assert body["message"] == "有 2 辆车需要确认信息。"

    confirm_res = await _confirm_assistant_action(client, body["conversation_id"])
    assert confirm_res.status_code == 200
    confirm_body = confirm_res.json()
    assert confirm_body["stock_in_auto"]["status"] == "draft_created"
    assert len(confirm_body["stock_in_auto"]["records"]) == 1
    assert confirm_body["stock_in_auto"]["issues"][0]["file_name"] == "bad.jpg"
    assert "未写入草稿 1 项" in confirm_body["message"]


@pytest.mark.asyncio
async def test_main_agent_applies_supplier_and_warehouse_from_message(client):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778303",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "帮我入库这几辆车，供应商是手工供应商，仓库是二仓"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["stock_in"]["draft_payload"]["supplier_name"] == "手工供应商"
    assert body["stock_in"]["draft_payload"]["warehouse_name"] == "二仓"


@pytest.mark.asyncio
async def test_prepare_endpoint_applies_supplier_and_warehouse_from_message(client):
    await _create_vehicle(client)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778304",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "供应商是消息供应商，仓库是二仓"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["draft_payload"]["supplier_name"] == "消息供应商"
    assert body["draft_payload"]["warehouse_name"] == "二仓"


@pytest.mark.asyncio
async def test_stock_in_agent_supplier_memory_is_tenant_isolated(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    other_owner_id = uuid.UUID("11111111-1111-4111-8111-111111111111")
    current_owner_id = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")
    db_session.add(
        User(
            id=other_owner_id,
            username="other-owner",
            password_hash="test",
            real_name="其他租户",
            role="超级管理员",
            status="启用",
        )
    )
    await db_session.flush()
    db_session.add(
        AssistantMemory(
            owner_user_id=other_owner_id,
            memory_type="supplier_by_sku",
            memory_key=sku_id,
            value={"supplier_name": "其他租户供应商"},
            source="test",
        )
    )
    await db_session.flush()

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778313",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        isolated_res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
        )
        db_session.add(
            AssistantMemory(
                owner_user_id=current_owner_id,
                memory_type="supplier_by_sku",
                memory_key=sku_id,
                value={"supplier_name": "当前租户供应商"},
                source="test",
            )
        )
        await db_session.flush()
        own_res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
        )
    finally:
        monkeypatch.undo()

    assert isolated_res.status_code == 200
    assert isolated_res.json()["draft_payload"]["supplier_name"] is None
    assert own_res.status_code == 200
    assert own_res.json()["draft_payload"]["supplier_name"] == "当前租户供应商"


@pytest.mark.asyncio
async def test_stock_in_agent_allows_low_confidence_row_to_be_confirmed_after_review(client):
    await _create_vehicle(client)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778305",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=60,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"supplier_name": "测试供应商"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["rows"][0]["status"] == "needs_review"
    assert body["issue_count"] == 0
    assert body["can_confirm"] is True
    assert body["draft_payload"]["items"][0]["frame_numbers"] == ["LBUDWDTE2T1778305"]


@pytest.mark.asyncio
async def test_stock_in_agent_marks_tricycle_15_digit_frame_invalid_but_keeps_match(client):
    await _create_vehicle(client)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T17783",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"supplier_name": "测试供应商"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    row = res.json()["rows"][0]
    assert row["status"] == "invalid_frame"
    assert row["sku_id"] is not None
    assert row["system_model_name"] == "金戈150-409D5"
    assert "三轮车必须为 17 位" in "；".join(row["warnings"])


@pytest.mark.asyncio
async def test_stock_in_agent_defaults_supplier_even_when_frame_needs_edit(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    prior_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778310"],
                }
            ],
        },
    )
    assert prior_res.status_code == 201

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T17783",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["rows"][0]["status"] == "invalid_frame"
    assert body["rows"][0]["sku_id"] == sku_id
    assert body["draft_payload"]["supplier_name"] == "历史供应商"
    assert body["draft_payload"]["warehouse_name"] == "主仓库"


@pytest.mark.asyncio
async def test_stock_in_agent_keeps_failed_image_rows_when_one_image_raises(client):
    await _create_vehicle(client)

    async def extract(self, image):
        if image.file_name == "bad.jpg":
            raise RuntimeError("boom")
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778306",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files=[
                ("files", ("ok.jpg", b"image-bytes", "image/jpeg")),
                ("files", ("bad.jpg", b"image-bytes", "image/jpeg")),
            ],
            data={"supplier_name": "测试供应商"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert [row["file_name"] for row in body["rows"]] == ["ok.jpg", "bad.jpg"]
    assert body["rows"][0]["status"] == "matched"
    assert body["rows"][1]["status"] == "extraction_failed"


@pytest.mark.asyncio
async def test_visual_assist_merges_partial_result_with_aliyun_ocr(monkeypatch):
    def fake_aliyun_extract(image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778307",
            model_name=None,
            color="银白",
            label_date="2026-05-16",
            confidence=92,
            warnings=["OCR 原始警告"],
        )

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": '{"model_name":"金戈150-409D5","warnings":["模型补全车型"]}'
                        }
                    }
                ]
            }

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return None

        async def post(self, *args, **kwargs):
            return FakeResponse()

    monkeypatch.setattr(stock_in_agent_service, "_extract_label_with_aliyun_ocr", fake_aliyun_extract)
    monkeypatch.setattr(stock_in_agent_service.httpx, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr(stock_in_agent_service.settings, "VIN_OCR_ASSIST_ENABLED", True)
    monkeypatch.setattr(stock_in_agent_service.settings, "VIN_OCR_ASSIST_MODEL", "qwen3-vl-plus")

    extraction = await DashScopeVehicleLabelClient(api_key="test-key").extract(
        UploadedAssistantImage(
            file_name="label.jpg",
            content_type="image/jpeg",
            image_bytes=b"image-bytes",
        )
    )

    assert extraction.raw_frame_number == "LBUDWDTE2T1778307"
    assert extraction.model_name == "金戈150-409D5"
    assert extraction.color == "银白"
    assert extraction.label_date == "2026-05-16"
    assert extraction.warnings == ["OCR 原始警告", "模型补全车型"]


@pytest.mark.asyncio
async def test_visual_assist_corrects_complete_aliyun_ocr_result(monkeypatch):
    calls: list[dict] = []

    def fake_aliyun_extract(image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTC9T8945579",
            model_name="开拓者2-110-4055标准版",
            color="星河灰",
            label_date="2026-05-06",
            confidence=92,
            warnings=["OCR 可能漏读车型编码"],
        )

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"frame_number":"LBUDWDTC9T8945579",'
                                '"model_name":"开拓者2-110-405D5标准版",'
                                '"color":"星河灰","label_date":"2026-05-06",'
                                '"confidence":98,"warnings":["视觉模型纠正车型编码"]}'
                            )
                        }
                    }
                ]
            }

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return None

        async def post(self, *args, **kwargs):
            calls.append(kwargs.get("json", {}))
            return FakeResponse()

    monkeypatch.setattr(stock_in_agent_service, "_extract_label_with_aliyun_ocr", fake_aliyun_extract)
    monkeypatch.setattr(stock_in_agent_service.httpx, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr(stock_in_agent_service.settings, "VIN_OCR_ASSIST_ENABLED", True)
    monkeypatch.setattr(stock_in_agent_service.settings, "VIN_OCR_ASSIST_MODEL", "qwen3-vl-plus")

    extraction = await DashScopeVehicleLabelClient(api_key="test-key").extract(
        UploadedAssistantImage(
            file_name="label.jpg",
            content_type="image/jpeg",
            image_bytes=b"image-bytes",
        )
    )

    assert calls, "完整 OCR 结果也应该调用视觉模型复核"
    assert calls[0]["enable_thinking"] is False
    prompt_text = calls[0]["messages"][0]["content"][1]["text"]
    assert "开拓者2-110-4055标准版" in prompt_text
    assert extraction.raw_frame_number == "LBUDWDTC9T8945579"
    assert extraction.model_name == "开拓者2-110-405D5标准版"
    assert extraction.color == "星河灰"
    assert extraction.label_date == "2026-05-06"
    assert extraction.confidence == 98
    assert extraction.warnings == ["OCR 可能漏读车型编码", "视觉模型纠正车型编码"]


@pytest.mark.asyncio
async def test_main_agent_asks_for_images_before_handing_off_stock_in(client):
    async def classify(self, *, message, has_images):
        return _test_main_agent_decision(message=message, has_images=has_images)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我入库"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "stock_in"
    assert body["stock_in"]["rows"] == []
    assert body["stock_in_auto"]["status"] == "waiting_for_vehicle_info"
    assert "上传车辆标签图片" in body["message"]
    assert body["agent_trace"][-1]["status"] == "completed"


def test_assistant_parses_vehicle_label_from_aliyun_all_text_result():
    extraction = _build_label_extraction_from_ocr_data(
        {
            "Content": "LBUDWDTE2T1778301 金戈150-409D5 颜色银白 产线223403 日期： 2026-05-16 ",
            "SubImages": [
                {
                    "BlockInfo": {
                        "BlockDetails": [
                            {"BlockContent": "LBUDWDTE2T1778301", "BlockConfidence": 96},
                            {"BlockContent": "金戈150-409D5", "BlockConfidence": 99},
                            {"BlockContent": "颜色银白", "BlockConfidence": 95},
                            {"BlockContent": "日期：", "BlockConfidence": 97},
                            {"BlockContent": "2026-05-16", "BlockConfidence": 99},
                        ]
                    }
                }
            ],
        }
    )

    assert extraction.raw_frame_number == "LBUDWDTE2T1778301"
    assert extraction.model_name == "金戈150-409D5"
    assert extraction.color == "银白"
    assert extraction.label_date == "2026-05-16"
    assert extraction.confidence == 96


def test_assistant_parses_vehicle_label_from_aliyun_sdk_model_result():
    class FakeSdkModel:
        def to_map(self):
            return {
                "Content": "LBUDWDTE2T1778301 金戈150-409D5 回 颜色银白 产线223403 日期： 2026-05-16 ",
                "SubImages": [
                    {
                        "BlockInfo": {
                            "BlockDetails": [
                                {"BlockContent": "LBUDWDTE2T1778301", "BlockConfidence": 96},
                                {"BlockContent": "金戈150-409D5", "BlockConfidence": 99},
                                {"BlockContent": "颜色银白", "BlockConfidence": 95},
                            ]
                        }
                    }
                ],
            }

    extraction = stock_in_agent_service._build_label_extraction_from_ocr_data(
        stock_in_agent_service._parse_ocr_response_data(FakeSdkModel())
    )

    assert extraction.raw_frame_number == "LBUDWDTE2T1778301"
    assert extraction.model_name == "金戈150-409D5"
    assert extraction.color == "银白"
