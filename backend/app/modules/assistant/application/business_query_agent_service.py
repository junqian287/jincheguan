from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.application.company_settings_service import CompanySettingsService
from app.modules.admin.application.platform_service import PlatformService
from app.modules.audit.application.audit_log_service import AuditLogService
from app.modules.catalog.application.color_group_service import ColorGroupService
from app.modules.catalog.application.vehicle_service import VehicleService
from app.modules.finance.application.account_service import AccountService
from app.modules.finance.application.finance_service import FinanceService
from app.modules.finance.domain.finance import FinancialRecord
from app.modules.identity.domain.user import User
from app.modules.inspection.application.inspection_service import InspectionService
from app.modules.inventory.application.warehouse_service import WarehouseService
from app.modules.partners.application.counterparty_service import CounterpartyService
from app.modules.partners.domain.counterparty import Counterparty
from app.modules.procurement.application.document_service import PurchaseDocumentService
from app.modules.procurement.application.purchase_exchange_service import PurchaseExchangeService
from app.modules.procurement.application.purchase_order_service import PurchaseOrderService
from app.modules.procurement.application.purchase_return_service import PurchaseReturnService
from app.modules.procurement.application.stock_in_service import StockInService
from app.modules.procurement.domain.purchase_exchange import PurchaseExchangeOrder
from app.modules.procurement.domain.purchase_order import PurchaseOrder
from app.modules.procurement.domain.purchase_return import PurchaseReturnOrder
from app.modules.procurement.domain.stock_in import StockInOrder
from app.modules.reporting.application.dashboard_service import DashboardService
from app.modules.reporting.application.vehicle_status_service import VehicleStatusService
from app.modules.sales.application.document_service import SalesDocumentService
from app.modules.sales.application.sales_exchange_service import SalesExchangeService
from app.modules.sales.application.sales_return_service import SalesReturnService
from app.modules.sales.application.stock_out_service import StockOutService
from app.modules.sales.domain.sales_exchange import SalesExchangeOrder
from app.modules.sales.domain.sales_return import SalesReturnOrder
from app.modules.sales.domain.stock_out import StockOutOrder
from app.shared.db.query_utils import utc_day_bounds, utc_month_bounds
from app.shared.security.permissions import has_permission


@dataclass(frozen=True)
class _DocumentHit:
    document_type: str
    order_no: str
    status: str
    counterparty_name: str | None
    amount: Decimal
    quantity: int
    happened_at: datetime


class BusinessQueryAgentService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def answer_vehicle_status(self, *, query: str | None = None, step: str | None = None) -> str:
        response = await VehicleStatusService(self.db, self.current_user).list_vehicle_status(
            search=query,
            step=step if step in {"payment", "profile", "inspection_dispatch", "inspection_return", "plate_selection", "completion"} else None,
            limit=8,
        )
        if not response.items:
            return "没找到相关车辆状态记录。车辆状态只统计已经出库、进入后续交付流程的车辆。"
        if response.total == 1 and _looks_like_exact_frame_number(query):
            return _format_single_vehicle_status_answer(response.items[0])

        lines = [f"找到 {response.total} 条车辆状态记录。"]
        for index, item in enumerate(response.items[:8], start=1):
            current_step = next((step_item for step_item in item.steps if step_item.key == item.current_step_key), None)
            step_text = current_step.summary if current_step else "流程已完成或暂无待处理步骤"
            lines.extend(
                [
                    f"{index}. 车型：{item.vehicle_name or '未知车型'}",
                    f"   颜色：{item.sku_color or '未记录'}",
                    f"   车架号：{item.frame_number}",
                    f"   当前：{step_text}",
                ]
                )
            if item.customer_name:
                lines.append(f"   客户：{item.customer_name}")
        return "\n".join(lines)

    async def answer_pending_inspection_vehicles(self, *, query: str | None = None) -> str:
        normalized_query = _clean_business_query(query)
        response = await InspectionService(self.db, self.current_user).list_pending_vehicles(
            search=normalized_query,
            limit=20,
        )
        if not response.items:
            target = f"“{normalized_query}”相关的" if normalized_query else ""
            return f"当前没有{target}待安排验车车辆。"

        lines = [
            f"找到 {response.total} 辆待安排验车车辆，当前列出 {len(response.items)} 辆。"
        ]
        for index, item in enumerate(response.items[:10], start=1):
            outbound_at = item.outbound_at.strftime("%Y-%m-%d %H:%M") if item.outbound_at else "未记录"
            lines.extend(
                [
                    f"{index}. 车型：{item.vehicle_name or '未知车型'}",
                    f"   颜色：{item.sku_color or '未记录'}",
                    f"   车架号：{item.frame_number}",
                    f"   客户：{item.customer_name or '未填写'}",
                    f"   出库单：{item.outbound_order_no or '未记录'}",
                    f"   出库时间：{outbound_at}",
                ]
            )
        return "\n".join(lines)

    async def answer_plate_vehicles(self, *, query: str | None = None, status: str = "全部") -> str:
        normalized_query = _clean_business_query(query)
        response = await InspectionService(self.db, self.current_user).list_plate_vehicles(
            search=normalized_query,
            limit=100,
        )
        normalized_status = status if status in {"全部", "pending", "numbered", "plated", "unplated"} else "全部"
        items = [
            item
            for item in response.items
            if normalized_status == "全部"
            or (normalized_status == "unplated" and item.plate_status in {"pending", "numbered"})
            or item.plate_status == normalized_status
        ]
        label = _plate_status_filter_label(normalized_status)
        if not items:
            target = f"“{normalized_query}”相关的" if normalized_query else ""
            return f"当前没有{target}{label}车辆。"

        site_ids = {item.plate_selection_site_id for item in items if item.plate_selection_site_id}
        sites: dict[Any, str] = {}
        if site_ids:
            result = await self.db.execute(
                select(Counterparty).where(
                    Counterparty.owner_user_id == self.owner_user_id,
                    Counterparty.id.in_(site_ids),
                )
            )
            sites = {item.id: item.name for item in result.scalars().all()}

        lines = [f"找到 {len(items)} 辆{label}车辆，当前列出 {min(len(items), 10)} 辆。"]
        for index, item in enumerate(items[:10], start=1):
            scheduled_at = (
                item.plate_selection_scheduled_at.strftime("%Y-%m-%d %H:%M")
                if item.plate_selection_scheduled_at
                else "未设置"
            )
            lines.extend(
                [
                    f"{index}. 车型：{item.vehicle_name or '未知车型'}",
                    f"   颜色：{item.sku_color or '未记录'}",
                    f"   车架号：{item.frame_number}",
                    f"   客户：{item.customer_name or '未填写'}",
                    f"   出库单：{item.outbound_order_no or '未记录'}",
                    f"   上牌状态：{_plate_status_label(item.plate_status)}",
                    f"   选号预约：{scheduled_at}",
                    f"   选号检测场：{sites.get(item.plate_selection_site_id, '未设置')}",
                ]
            )
            if item.plate_number:
                lines.append(f"   车牌号：{item.plate_number}")
        return "\n".join(lines)

    async def answer_inspection_tasks(self, *, status: str = "全部") -> str:
        response = await InspectionService(self.db, self.current_user).list_tasks(limit=20)
        normalized_status = status if status in {"scheduled", "in_progress", "completed", "canceled"} else None
        items = [
            item
            for item in response.items
            if normalized_status is None or item.status == normalized_status
        ]
        label = f"{_inspection_task_status_label(normalized_status)}验车任务" if normalized_status else "验车任务"
        if not items:
            return f"当前没有{label}。"

        counterparty_ids = {item.inspection_site_id for item in items} | {item.inspector_id for item in items}
        counterparties: dict[Any, str] = {}
        if counterparty_ids:
            result = await self.db.execute(
                select(Counterparty).where(
                    Counterparty.owner_user_id == self.owner_user_id,
                    Counterparty.id.in_(counterparty_ids),
                )
            )
            counterparties = {item.id: item.name for item in result.scalars().all()}

        lines = [f"找到 {len(items)} 个{label}。"]
        for index, item in enumerate(items[:8], start=1):
            scheduled_at = item.scheduled_at.strftime("%Y-%m-%d %H:%M") if item.scheduled_at else "未设置"
            lines.extend(
                [
                    f"{index}. 任务：{item.task_no}",
                    f"   状态：{_inspection_task_status_label(item.status)}",
                    f"   检测场：{counterparties.get(item.inspection_site_id, '未找到')}",
                    f"   检测人：{counterparties.get(item.inspector_id, '未找到')}",
                    f"   预约时间：{scheduled_at}",
                ]
            )
            if item.remark:
                lines.append(f"   备注：{item.remark}")
        return "\n".join(lines)

    async def answer_counterparty(
        self,
        *,
        query: str | None = None,
        role: str | None = None,
        include_identity: bool = False,
    ) -> str:
        response = await CounterpartyService(self.db, self.current_user).list_counterparties(
            role=role if role in {"客户", "供应商", "经销商", "检测人", "检测场"} else None,
            search=query,
            limit=8,
        )
        label = role or "往来对象"
        if not response.items:
            return f"没找到相关{label}。"

        lines = [f"找到 {response.total} 个相关{label}。"]
        for index, item in enumerate(response.items[:8], start=1):
            roles = "、".join(item.roles) if item.roles else "未设置角色"
            contact = item.contact_name or "未设置联系人"
            phone = item.phone or "未设置电话"
            address = item.address or "未设置地址"
            lines.extend(
                [
                    f"{index}. 名称：{item.name}",
                    f"   类型：{item.subject_type}",
                    f"   角色：{roles}",
                    f"   联系人：{contact}",
                    f"   电话：{phone}",
                    f"   地址：{address}",
                    f"   状态：{item.status}",
                ]
            )
            if item.remark:
                lines.append(f"   备注：{item.remark}")
            if include_identity:
                lines.append(f"   身份证号：{item.id_card_number or '未填写'}")
                front_status = "已上传" if item.id_card_front_url else "未上传"
                back_status = "已上传" if item.id_card_back_url else "未上传"
                lines.append(f"   身份证照片：正面{front_status}，反面{back_status}")
        return "\n".join(lines)

    async def answer_product_info(
        self,
        *,
        query: str | None = None,
        product_type: str = "全部",
        include_cost: bool = False,
    ) -> str:
        response = await VehicleService(self.db, self.current_user).list_vehicles(
            product_type=product_type if product_type in {"全部", "整车", "电池", "配件"} else "全部",
            search=query,
            limit=8,
        )
        label = "商品" if product_type == "全部" else product_type
        if not response.items:
            target = f"“{query}”相关的" if query else ""
            return f"没找到{target}{label}资料。"

        lines = [f"找到 {response.total} 条相关{label}资料。"]
        for index, item in enumerate(response.items[:8], start=1):
            name = item.model_name if item.product_type == "整车" else item.compatible_model or item.model_name
            colors = "、".join(
                f"{sku.color or '未命名颜色'} {sku.stock} 辆" if item.product_type == "整车"
                else f"{sku.color or '默认规格'} {sku.stock} 件"
                for sku in item.skus
            ) or "未设置颜色/规格"
            specs = "，".join(
                part
                for part in (
                    item.vehicle_category,
                    item.vehicle_type,
                    f"电池 {item.battery_spec}" if item.battery_spec else None,
                    f"电机 {item.motor_power}W" if item.motor_power else None,
                )
                if part
            )
            price_parts = []
            if item.sale_price is not None:
                price_parts.append(f"零售价 {_format_money(Decimal(str(item.sale_price)))}")
            if item.wholesale_price is not None:
                price_parts.append(f"批发价 {_format_money(Decimal(str(item.wholesale_price)))}")
            if include_cost and item.cost_price is not None:
                price_parts.append(f"成本 {_format_money(Decimal(str(item.cost_price)))}")
            lines.extend(
                [
                    f"{index}. 商品：{item.brand} {name}",
                    f"   类型：{item.product_type}",
                    f"   状态：{item.status}",
                    f"   规格：{specs or '未设置'}",
                    f"   价格：{'，'.join(price_parts) or '未设置'}",
                    f"   颜色/规格：{colors}",
                    f"   主图：{'已设置' if item.image_url else '未设置'}",
                ]
            )
        return "\n".join(lines)

    async def answer_product_brands(self, *, product_type: str = "全部") -> str:
        normalized_type = product_type if product_type in {"全部", "整车", "电池", "配件"} else "全部"
        brands = await VehicleService(self.db, self.current_user).list_brands(
            product_type=normalized_type
        )
        label = "商品" if normalized_type == "全部" else normalized_type
        if not brands:
            return f"当前还没有{label}品牌。"
        return f"当前共有 {len(brands)} 个{label}品牌：{'、'.join(brands)}。"

    async def answer_warehouses(self, *, query: str | None = None) -> str:
        response = await WarehouseService(self.db, self.current_user).list_warehouses(
            search=query,
            limit=20,
        )
        if not response.items:
            target = f"“{query}”相关的" if query else ""
            return f"没找到{target}仓库。"

        lines = [f"共有 {response.total} 个仓库。"]
        for index, item in enumerate(response.items[:20], start=1):
            contact = item.contact_name or "未设置联系人"
            phone = item.contact_phone or "未设置电话"
            address = item.address or "未设置地址"
            lines.extend(
                [
                    f"{index}. 仓库：{item.name}",
                    f"   状态：{item.status}",
                    f"   默认：{'是' if item.is_default else '否'}",
                    f"   联系人：{contact}",
                    f"   电话：{phone}",
                    f"   地址：{address}",
                ]
            )
        return "\n".join(lines)

    async def answer_color_groups(self, *, query: str | None = None, brand: str | None = None) -> str:
        groups = await ColorGroupService(self.db, self.current_user).list_color_groups(brand=brand)
        normalized_query = _normalize_simple_match_text(query)
        if normalized_query:
            groups = [
                item
                for item in groups
                if normalized_query in _normalize_simple_match_text(item.brand)
                or normalized_query in _normalize_simple_match_text(item.name)
                or any(normalized_query in _normalize_simple_match_text(color) for color in item.colors)
            ]
        if not groups:
            target = brand or query
            return f"没找到“{target}”相关的颜色组。" if target else "还没有颜色组。"

        lines = [f"共有 {len(groups)} 个颜色组。"]
        for index, item in enumerate(groups[:20], start=1):
            colors_text = "、".join(item.colors) or "未设置颜色"
            lines.extend(
                [
                    f"{index}. 品牌：{item.brand}",
                    f"   颜色组：{item.name}",
                    f"   颜色：{colors_text}",
                ]
            )
        return "\n".join(lines)

    async def answer_purchase_detail(
        self,
        *,
        period: str = "this_month",
        document_type: str = "全部",
        mode: str = "detail",
        status: str | None = None,
        query: str | None = None,
    ) -> str:
        start_date, end_date, period_label = _period_bounds(period)
        normalized_query = _clean_business_query(query)
        normalized_status = status if status and status != "全部" else None
        if mode == "summary":
            return await self._answer_purchase_summary(
                start_date=start_date,
                end_date=end_date,
                period_label=period_label,
                document_type=document_type,
                status=normalized_status,
                query=normalized_query,
            )
        lines: list[str] = [f"{period_label}采购相关明细。"]
        has_rows = False

        if document_type in {"全部", "采购下单"}:
            response = await PurchaseOrderService(self.db, self.current_user).list_orders(
                status=normalized_status,
                search=normalized_query,
                start_date=start_date,
                end_date=end_date,
                limit=6,
            )
            if response.total:
                has_rows = True
                total_quantity = sum(item.total_quantity for item in response.items)
                total_amount = sum((Decimal(str(item.total_amount)) for item in response.items), Decimal("0"))
                lines.extend(
                    [
                        "",
                        f"采购下单共 {response.total} 张，当前列出 {len(response.items)} 张。",
                        f"数量：{total_quantity} 辆",
                        f"金额：{_format_money(total_amount)}",
                    ]
                )
                for item in response.items:
                    lines.extend(
                        [
                            f"- 单号：{item.order_no}",
                            f"  状态：{item.status}",
                            f"  供应商：{item.supplier_name or '未填写'}",
                            f"  数量：{item.total_quantity} 辆",
                            f"  金额：{_format_money(Decimal(str(item.total_amount)))}",
                        ]
                    )

        if document_type in {"全部", "入库单"}:
            response = await StockInService(self.db, self.current_user).list_orders(
                status=normalized_status,
                search=normalized_query,
                start_date=start_date,
                end_date=end_date,
                limit=6,
            )
            if response.total:
                has_rows = True
                total_quantity = sum(item.total_quantity for item in response.items)
                total_amount = sum((Decimal(str(item.total_amount)) for item in response.items), Decimal("0"))
                lines.extend(
                    [
                        "",
                        f"入库单共 {response.total} 张，当前列出 {len(response.items)} 张。",
                        f"数量：{total_quantity} 辆",
                        f"金额：{_format_money(total_amount)}",
                    ]
                )
                for item in response.items:
                    lines.extend(
                        [
                            f"- 单号：{item.order_no}",
                            f"  状态：{item.status}",
                            f"  供应商：{item.supplier_name or '未填写'}",
                            f"  仓库：{item.warehouse_name}",
                            f"  数量：{item.total_quantity} 辆",
                            f"  金额：{_format_money(Decimal(str(item.total_amount)))}",
                        ]
                    )

        if document_type in {"全部", "采购退货"}:
            response = await PurchaseReturnService(self.db, self.current_user).list_orders(
                status=normalized_status,
                search=normalized_query,
                start_date=start_date,
                end_date=end_date,
                limit=6,
            )
            if response.total:
                has_rows = True
                total_quantity = sum(item.total_quantity for item in response.items)
                total_amount = sum((Decimal(str(item.total_amount)) for item in response.items), Decimal("0"))
                lines.extend(
                    [
                        "",
                        f"采购退货共 {response.total} 张，当前列出 {len(response.items)} 张。",
                        f"数量：{total_quantity} 辆",
                        f"金额：{_format_money(total_amount)}",
                    ]
                )
                for item in response.items:
                    lines.extend(
                        [
                            f"- 单号：{item.order_no}",
                            f"  状态：{item.status}",
                            f"  供应商：{item.supplier_name or '未填写'}",
                            f"  仓库：{item.warehouse_name}",
                            f"  数量：{item.total_quantity} 辆",
                            f"  金额：{_format_money(Decimal(str(item.total_amount)))}",
                        ]
                    )

        if document_type in {"全部", "采购换货"}:
            response = await PurchaseExchangeService(self.db, self.current_user).list_orders(
                status=normalized_status,
                search=normalized_query,
                start_date=start_date,
                end_date=end_date,
                limit=6,
            )
            if response.total:
                has_rows = True
                total_quantity = sum(item.total_quantity for item in response.items)
                total_difference = sum(
                    (Decimal(str(item.total_difference_amount)) for item in response.items),
                    Decimal("0"),
                )
                lines.extend(
                    [
                        "",
                        f"采购换货共 {response.total} 张，当前列出 {len(response.items)} 张。",
                        f"数量：{total_quantity} 辆",
                        f"差额：{_format_money(total_difference)}",
                    ]
                )
                for item in response.items:
                    lines.extend(
                        [
                            f"- 单号：{item.order_no}",
                            f"  状态：{item.status}",
                            f"  供应商：{item.supplier_name or '未填写'}",
                            f"  仓库：{item.warehouse_name}",
                            f"  数量：{item.total_quantity} 辆",
                            f"  差额：{_format_money(Decimal(str(item.total_difference_amount)))}",
                        ]
                    )

        if not has_rows:
            target = f"“{normalized_query}”相关的" if normalized_query else ""
            return f"{period_label}没有找到{target}采购、入库、退货或换货明细。"
        return "\n".join(lines)

    async def answer_sales_detail(
        self,
        *,
        period: str = "this_month",
        status: str | None = None,
        outbound_type: str = "全部",
        document_type: str = "全部",
        mode: str = "detail",
        query: str | None = None,
    ) -> str:
        start_date, end_date, period_label = _period_bounds(period)
        normalized_query = _clean_business_query(query)
        normalized_status = status if status and status != "全部" else None
        normalized_outbound_type = outbound_type if outbound_type in {"批发", "零售", "其他"} else None
        if mode == "returnable":
            return await self._answer_sales_returnable_orders(
                customer_name=normalized_query,
                business_type=normalized_outbound_type,
            )
        if mode == "summary":
            return await self._answer_sales_summary(
                start_date=start_date,
                end_date=end_date,
                period_label=period_label,
                document_type=document_type,
                status=normalized_status,
                outbound_type=normalized_outbound_type,
                query=normalized_query,
            )
        lines: list[str] = [f"{period_label}销售相关明细。"]
        has_rows = False

        if document_type in {"全部", "销售出库"}:
            response = await StockOutService(self.db, self.current_user).list_orders(
                status=normalized_status,
                outbound_type=normalized_outbound_type,
                search=normalized_query,
                start_date=start_date,
                end_date=end_date,
                limit=10,
            )
            if response.total:
                has_rows = True
                total_quantity = sum(item.total_quantity for item in response.items)
                total_amount = sum((Decimal(str(item.total_amount)) for item in response.items), Decimal("0"))
                lines.extend(
                    [
                        "",
                        f"{period_label}销售出库共 {response.total} 张，当前列出 {len(response.items)} 张。",
                        f"数量：{total_quantity} 辆",
                        f"金额：{_format_money(total_amount)}",
                    ]
                )
                for item in response.items:
                    lines.extend(
                        [
                            f"- 单号：{item.order_no}",
                            f"  状态：{item.status}",
                            f"  类型：{item.outbound_type}",
                            f"  客户：{item.customer_name or '未填写'}",
                            f"  数量：{item.total_quantity} 辆",
                            f"  金额：{_format_money(Decimal(str(item.total_amount)))}",
                        ]
                    )
                    if item.received_amount is not None:
                        lines.append(f"  已收：{_format_money(Decimal(str(item.received_amount or 0)))}")

        if document_type in {"全部", "销售退货"}:
            response = await SalesReturnService(self.db, self.current_user).list_orders(
                status=normalized_status,
                business_type=normalized_outbound_type,
                search=normalized_query,
                start_date=start_date,
                end_date=end_date,
                limit=6,
            )
            if response.total:
                has_rows = True
                total_quantity = sum(item.total_quantity for item in response.items)
                total_amount = sum((Decimal(str(item.total_amount)) for item in response.items), Decimal("0"))
                lines.extend(
                    [
                        "",
                        f"销售退货共 {response.total} 张，当前列出 {len(response.items)} 张。",
                        f"数量：{total_quantity} 辆",
                        f"金额：{_format_money(total_amount)}",
                    ]
                )
                for item in response.items:
                    lines.extend(
                        [
                            f"- 单号：{item.order_no}",
                            f"  状态：{item.status}",
                            f"  类型：{item.business_type}",
                            f"  客户：{item.customer_name or '未填写'}",
                            f"  仓库：{item.warehouse_name}",
                            f"  数量：{item.total_quantity} 辆",
                            f"  金额：{_format_money(Decimal(str(item.total_amount)))}",
                        ]
                    )

        if document_type in {"全部", "销售换货"}:
            response = await SalesExchangeService(self.db, self.current_user).list_orders(
                status=normalized_status,
                business_type=normalized_outbound_type,
                search=normalized_query,
                start_date=start_date,
                end_date=end_date,
                limit=6,
            )
            if response.total:
                has_rows = True
                total_quantity = sum(item.total_quantity for item in response.items)
                total_difference = sum(
                    (Decimal(str(item.total_difference_amount)) for item in response.items),
                    Decimal("0"),
                )
                lines.extend(
                    [
                        "",
                        f"销售换货共 {response.total} 张，当前列出 {len(response.items)} 张。",
                        f"数量：{total_quantity} 辆",
                        f"差额：{_format_money(total_difference)}",
                    ]
                )
                for item in response.items:
                    lines.extend(
                        [
                            f"- 单号：{item.order_no}",
                            f"  状态：{item.status}",
                            f"  类型：{item.business_type}",
                            f"  客户：{item.customer_name or '未填写'}",
                            f"  仓库：{item.warehouse_name}",
                            f"  数量：{item.total_quantity} 辆",
                            f"  差额：{_format_money(Decimal(str(item.total_difference_amount)))}",
                        ]
                    )

        if not has_rows:
            target = f"“{normalized_query}”相关的" if normalized_query else ""
            return f"{period_label}没有找到{target}销售出库、退货或换货明细。"
        return "\n".join(lines)

    async def _answer_purchase_summary(
        self,
        *,
        start_date: datetime,
        end_date: datetime,
        period_label: str,
        document_type: str,
        status: str | None,
        query: str | None,
    ) -> str:
        lines = [f"{period_label}采购相关统计。"]
        has_rows = False

        if document_type in {"全部", "采购下单"}:
            total, items = await self._collect_paginated_items(
                lambda skip, limit: PurchaseOrderService(self.db, self.current_user).list_orders(
                    status=status,
                    search=query,
                    start_date=start_date,
                    end_date=end_date,
                    skip=skip,
                    limit=limit,
                )
            )
            if total:
                has_rows = True
                quantity = sum(item.total_quantity for item in items)
                amount = sum((Decimal(str(item.total_amount)) for item in items), Decimal("0"))
                lines.append(f"采购下单：{total} 张，数量 {quantity} 辆，金额 {_format_money(amount)}。")

        if document_type in {"全部", "入库单"}:
            total, items = await self._collect_paginated_items(
                lambda skip, limit: StockInService(self.db, self.current_user).list_orders(
                    status=status,
                    search=query,
                    start_date=start_date,
                    end_date=end_date,
                    skip=skip,
                    limit=limit,
                )
            )
            if total:
                has_rows = True
                quantity = sum(item.total_quantity for item in items)
                amount = sum((Decimal(str(item.total_amount)) for item in items), Decimal("0"))
                lines.append(f"入库单：{total} 张，数量 {quantity} 辆，金额 {_format_money(amount)}。")

        if document_type in {"全部", "采购退货"}:
            total, items = await self._collect_paginated_items(
                lambda skip, limit: PurchaseReturnService(self.db, self.current_user).list_orders(
                    status=status,
                    search=query,
                    start_date=start_date,
                    end_date=end_date,
                    skip=skip,
                    limit=limit,
                )
            )
            if total:
                has_rows = True
                quantity = sum(item.total_quantity for item in items)
                amount = sum((Decimal(str(item.total_amount)) for item in items), Decimal("0"))
                lines.append(f"采购退货：{total} 张，数量 {quantity} 辆，金额 {_format_money(amount)}。")

        if document_type in {"全部", "采购换货"}:
            total, items = await self._collect_paginated_items(
                lambda skip, limit: PurchaseExchangeService(self.db, self.current_user).list_orders(
                    status=status,
                    search=query,
                    start_date=start_date,
                    end_date=end_date,
                    skip=skip,
                    limit=limit,
                )
            )
            if total:
                has_rows = True
                quantity = sum(item.total_quantity for item in items)
                difference = sum(
                    (Decimal(str(item.total_difference_amount)) for item in items),
                    Decimal("0"),
                )
                lines.append(f"采购换货：{total} 张，数量 {quantity} 辆，差额 {_format_money(difference)}。")

        if not has_rows:
            target = f"“{query}”相关的" if query else ""
            return f"{period_label}没有找到{target}采购、入库、退货或换货统计数据。"
        return "\n".join(lines)

    async def _answer_sales_summary(
        self,
        *,
        start_date: datetime,
        end_date: datetime,
        period_label: str,
        document_type: str,
        status: str | None,
        outbound_type: str | None,
        query: str | None,
    ) -> str:
        lines = [f"{period_label}销售相关统计。"]
        has_rows = False

        if document_type in {"全部", "销售出库"}:
            total, items = await self._collect_paginated_items(
                lambda skip, limit: StockOutService(self.db, self.current_user).list_orders(
                    status=status,
                    outbound_type=outbound_type,
                    search=query,
                    start_date=start_date,
                    end_date=end_date,
                    skip=skip,
                    limit=limit,
                )
            )
            if total:
                has_rows = True
                quantity = sum(item.total_quantity for item in items)
                amount = sum((Decimal(str(item.total_amount)) for item in items), Decimal("0"))
                lines.append(f"销售出库：{total} 张，数量 {quantity} 辆，金额 {_format_money(amount)}。")

        if document_type in {"全部", "销售退货"}:
            total, items = await self._collect_paginated_items(
                lambda skip, limit: SalesReturnService(self.db, self.current_user).list_orders(
                    status=status,
                    business_type=outbound_type,
                    search=query,
                    start_date=start_date,
                    end_date=end_date,
                    skip=skip,
                    limit=limit,
                )
            )
            if total:
                has_rows = True
                quantity = sum(item.total_quantity for item in items)
                amount = sum((Decimal(str(item.total_amount)) for item in items), Decimal("0"))
                lines.append(f"销售退货：{total} 张，数量 {quantity} 辆，金额 {_format_money(amount)}。")

        if document_type in {"全部", "销售换货"}:
            total, items = await self._collect_paginated_items(
                lambda skip, limit: SalesExchangeService(self.db, self.current_user).list_orders(
                    status=status,
                    business_type=outbound_type,
                    search=query,
                    start_date=start_date,
                    end_date=end_date,
                    skip=skip,
                    limit=limit,
                )
            )
            if total:
                has_rows = True
                quantity = sum(item.total_quantity for item in items)
                difference = sum(
                    (Decimal(str(item.total_difference_amount)) for item in items),
                    Decimal("0"),
                )
                lines.append(f"销售换货：{total} 张，数量 {quantity} 辆，差额 {_format_money(difference)}。")

        if not has_rows:
            target = f"“{query}”相关的" if query else ""
            return f"{period_label}没有找到{target}销售出库、退货或换货统计数据。"
        return "\n".join(lines)

    async def _answer_sales_returnable_orders(
        self,
        *,
        customer_name: str | None,
        business_type: str | None,
    ) -> str:
        if not customer_name:
            return "\n".join(
                [
                    "还不能查询可退销售单。",
                    "缺少或无法确认：客户名称",
                    "请告诉我要查哪个客户还能退哪些车或哪些销售出库单。",
                ]
            )

        items = await SalesReturnService(self.db, self.current_user).list_returnable_orders(
            customer_name,
            business_type=business_type,
        )
        if not items:
            return f"没有找到 {customer_name} 当前可退的销售出库单。"

        type_text = f"{business_type}可退" if business_type else "可退"
        lines = [f"{customer_name} 当前有 {len(items)} 张{type_text}销售出库单。"]
        for index, item in enumerate(items[:8], start=1):
            lines.extend(
                [
                    f"{index}. 单号：{item.order_no}",
                    f"   原出库数量：{item.total_quantity} 辆",
                    f"   原出库金额：{_format_money(Decimal(str(item.total_amount)))}",
                ]
            )
            for returnable_item in item.items[:5]:
                frames = "、".join(returnable_item.frame_numbers) or "未记录车架号"
                lines.append(
                    f"   可退：{returnable_item.label}，单价 {_format_money(Decimal(str(returnable_item.unit_price)))}，车架号：{frames}"
                )
            if len(item.items) > 5:
                lines.append(f"   还有 {len(item.items) - 5} 个可退明细未显示。")
        if len(items) > 8:
            lines.append(f"还有 {len(items) - 8} 张可退销售出库单未显示。")
        return "\n".join(lines)

    async def _collect_paginated_items(self, fetch_page: Any) -> tuple[int, list[Any]]:
        items: list[Any] = []
        skip = 0
        limit = 200
        total = 0
        while True:
            response = await fetch_page(skip, limit)
            total = int(response.total or 0)
            page_items = list(response.items)
            items.extend(page_items)
            if not page_items or len(items) >= total:
                return total, items
            skip += limit

    async def answer_finance_detail(
        self,
        *,
        period: str = "this_month",
        entry_type: str = "全部",
        status: str = "全部",
        query: str | None = None,
    ) -> str:
        start_date, end_date, period_label = _period_bounds(period)
        normalized_query = _clean_business_query(query)
        response = await FinanceService(self.db, self.current_user).list_records(
            entry_type=entry_type if entry_type in {"收入", "支出"} else None,
            status=status if status in {"已结清", "未结清"} else None,
            search=normalized_query,
            start_date=start_date,
            end_date=end_date,
            limit=10,
        )
        if not response.total:
            target = f"“{normalized_query}”相关的" if normalized_query else ""
            return f"{period_label}没有找到{target}经营收支明细。"

        income = sum(
            (Decimal(str(item.amount)) for item in response.items if item.entry_type == "收入"),
            Decimal("0"),
        )
        expense = sum(
            (Decimal(str(item.amount)) for item in response.items if item.entry_type == "支出"),
            Decimal("0"),
        )
        lines = [
            f"{period_label}经营收支共 {response.total} 笔，当前列出 {len(response.items)} 笔。",
            f"收入：{_format_money(income)}",
            f"支出：{_format_money(expense)}",
            f"净额：{_format_money(income - expense)}",
        ]
        for item in response.items:
            lines.extend(
                [
                    f"- 单号：{item.record_no}",
                    f"  类型：{item.entry_type} / {item.category}",
                    f"  金额：{_format_money(Decimal(str(item.amount)))}",
                    f"  状态：{item.status}",
                ]
            )
            if item.counterparty_name:
                lines.append(f"  往来对象：{item.counterparty_name}")
            if item.related_order_no:
                lines.append(f"  关联单据：{item.related_order_type} {item.related_order_no}")
        return "\n".join(lines)

    async def answer_inventory_risk(self, *, scope: str = "all", query: str | None = None) -> str:
        stats = await VehicleService(self.db, self.current_user).get_stock_stats()
        normalized_query = _clean_business_query(query)
        lines = [
            "当前库存风险概况：",
            f"整车车型：{stats.total_models} 个",
            f"总库存：{stats.total_stock} 辆",
            f"低库存：{stats.low_stock_models} 个",
            f"缺货：{stats.out_of_stock_models} 个",
        ]

        scopes = {"low_stock", "out_of_stock", "missing_profile"} if scope == "all" else {scope}
        if "low_stock" in scopes:
            low_response = await VehicleService(self.db, self.current_user).list_vehicles(
                product_type="整车",
                search=normalized_query,
                limit=8,
                stock_risk="low_stock",
            )
            if low_response.items:
                lines.append("低库存车型：")
                lines.extend(_format_vehicle_stock_lines(low_response.items))
        if "out_of_stock" in scopes:
            out_response = await VehicleService(self.db, self.current_user).list_vehicles(
                product_type="整车",
                search=normalized_query,
                limit=8,
                stock_risk="out_of_stock",
            )
            if out_response.items:
                lines.append("缺货车型：")
                lines.extend(_format_vehicle_stock_lines(out_response.items))
        if "missing_profile" in scopes:
            all_response = await VehicleService(self.db, self.current_user).list_vehicles(
                product_type="整车",
                status="在售",
                search=normalized_query,
                limit=100,
            )
            missing_items = [
                item
                for item in all_response.items
                if item.image_url is None or item.cost_price is None or item.sale_price is None
            ][:8]
            if missing_items:
                lines.append("资料缺失车型：")
                for item in missing_items:
                    missing = "、".join(
                        label
                        for label, value in (
                            ("图片", item.image_url),
                            ("成本价", item.cost_price),
                            ("零售价", item.sale_price),
                        )
                        if value is None
                    )
                    lines.append(f"- {item.brand} {item.model_name}：缺少 {missing}。")

        if len(lines) == 1 and scope != "summary":
            lines.append("没有找到符合条件的库存风险明细。")
        return "\n".join(lines)

    async def answer_receivable_payable(
        self,
        *,
        entry_type: str = "全部",
        counterparty_name: str | None = None,
    ) -> str:
        aging = await FinanceService(self.db, self.current_user).get_aging(
            entry_type=entry_type if entry_type in {"全部", "收入", "支出"} else "全部",
            counterparty_name=counterparty_name,
        )
        direction = _aging_direction_label(aging.entry_type)
        if aging.summary.total_records == 0:
            target = f"“{counterparty_name}”的" if counterparty_name else ""
            return f"当前没有{target}{direction}未结清记录。"

        lines = [
            f"{direction}未结清合计 {_format_money(aging.summary.total_amount)}。",
            f"往来对象：{aging.summary.total_counterparties} 个",
            f"记录数：{aging.summary.total_records} 笔",
        ]
        for index, item in enumerate(aging.items[:8], start=1):
            type_label = "应收" if item.entry_type == "收入" else "应付"
            lines.extend(
                [
                    f"{index}. 往来对象：{item.counterparty_name}",
                    f"   类型：{type_label}",
                    f"   金额：{_format_money(item.total_amount)}",
                    f"   记录数：{item.record_count} 笔",
                    f"   最长账龄：{item.oldest_days} 天",
                ]
            )
        return "\n".join(lines)

    async def answer_financial_statement(
        self,
        *,
        counterparty_name: str | None = None,
        period: str = "this_month",
    ) -> str:
        normalized_counterparty = (counterparty_name or "").strip()
        if not normalized_counterparty:
            return "请告诉我要查询哪个客户或供应商的对账单。"
        if period == "全部":
            start_date = None
            end_date = None
            period_label = "全部期间"
        else:
            start_date, end_date, period_label = _period_bounds(period)
        statement = await FinanceService(self.db, self.current_user).get_statement(
            counterparty_name=normalized_counterparty,
            start_date=start_date,
            end_date=end_date,
        )
        summary = statement.summary
        if summary.record_count == 0:
            return f"{period_label}没有找到“{statement.counterparty_name}”的对账记录。"

        lines = [
            f"{statement.counterparty_name} {period_label}对账单：",
            f"期初未结：{_format_money(summary.opening_balance)}",
            f"本期收入：{_format_money(summary.period_income)}",
            f"本期支出：{_format_money(summary.period_expense)}",
            f"本期净额：{_format_money(summary.period_net)}",
            f"未结应收：{_format_money(summary.unsettled_income)}",
            f"未结应付：{_format_money(summary.unsettled_expense)}",
            f"期末未结：{_format_money(summary.closing_balance)}",
            f"记录数：{summary.record_count} 笔",
        ]
        for index, item in enumerate(statement.items[:8], start=1):
            lines.extend(
                [
                    f"{index}. 单号：{item.record_no}",
                    f"   日期：{item.occurred_at.strftime('%Y-%m-%d')}",
                    f"   类型：{item.entry_type} / {item.category}",
                    f"   金额：{_format_money(item.amount)}",
                    f"   未结：{_format_money(item.unsettled_amount)}",
                    f"   状态：{item.status}",
                ]
            )
            if item.related_order_no:
                lines.append(f"   关联单据：{item.related_order_type} {item.related_order_no}")
        return "\n".join(lines)

    async def answer_platform_companies(
        self,
        *,
        query: str | None = None,
        access_status: str = "全部",
    ) -> str:
        if not self.current_user.is_platform_admin:
            return "只有平台管理员可以查询客户公司列表。"

        normalized_query = (query or "").strip() or None
        normalized_status = access_status if access_status in {"全部", "正式", "停用"} else "全部"
        response = await PlatformService(self.db, self.current_user).list_companies(
            search=normalized_query,
            limit=100,
        )
        items = [
            item
            for item in response.items
            if normalized_status == "全部" or item.access.status == normalized_status
        ]
        if not items:
            target = f"“{normalized_query}”相关的" if normalized_query else ""
            status_label = "" if normalized_status == "全部" else normalized_status
            return f"没找到{target}{status_label}客户公司。"

        status_label = "" if normalized_status == "全部" else normalized_status
        lines = [f"找到 {len(items)} 个{status_label}客户公司，当前列出 {min(len(items), 10)} 个。"]
        for index, item in enumerate(items[:10], start=1):
            access = item.access
            service_expires_at = (
                access.service_expires_at.strftime("%Y-%m-%d")
                if access.service_expires_at
                else "未设置"
            )
            activated_at = access.activated_at.strftime("%Y-%m-%d") if access.activated_at else "未设置"
            suspended_at = access.suspended_at.strftime("%Y-%m-%d") if access.suspended_at else "未设置"
            lines.extend(
                [
                    f"{index}. 公司：{item.company_name or '未设置'}",
                    f"   管理员：{item.real_name}（账号 {item.username}）",
                    f"   电话：{item.phone or '未设置'}",
                    f"   开通状态：{access.status}",
                    f"   服务到期：{service_expires_at}",
                    f"   正式开通：{activated_at}",
                    f"   停用时间：{suspended_at}",
                    f"   账号状态：{item.user_status}",
                ]
            )
            if access.note:
                lines.append(f"   备注：{access.note}")
        return "\n".join(lines)

    async def answer_admin_users(
        self,
        *,
        query: str | None = None,
        role: str = "全部",
        permission: str | None = None,
    ) -> str:
        normalized_query = (query or "").strip() or None
        normalized_role = role if role in {"超级管理员", "店长", "销售", "财务", "仓管"} else None
        permission_code = _normalize_permission_query(permission or query)
        stmt = (
            select(User)
            .where(User.tenant_id == self.current_user.company_id)
            .order_by(User.created_at.desc(), User.id.desc())
        )
        if normalized_query:
            like = f"%{normalized_query}%"
            stmt = stmt.where(or_(User.username.ilike(like), User.real_name.ilike(like), User.phone.ilike(like)))
        if normalized_role:
            stmt = stmt.where(User.role == normalized_role)
        rows = (await self.db.execute(stmt.limit(50))).scalars().all()
        if permission_code:
            rows = [item for item in rows if has_permission(item.permissions, permission_code)]

        if not rows:
            return "没找到符合条件的后台用户或权限记录。"

        title_parts = ["后台用户"]
        if normalized_role:
            title_parts.append(f"角色：{normalized_role}")
        if permission_code:
            title_parts.append(f"权限：{_permission_label(permission_code)}")
        lines = [f"{'，'.join(title_parts)}共 {len(rows)} 个，当前列出 {min(len(rows), 10)} 个。"]
        for index, item in enumerate(rows[:10], start=1):
            permission_labels = [_permission_label(code) for code in item.permissions[:4]]
            extra_count = max(len(item.permissions) - 4, 0)
            extra_text = f"等 {len(item.permissions)} 项" if extra_count else ""
            permission_text = "、".join(permission_labels) + extra_text if permission_labels else "无"
            lines.append(
                f"{index}. {item.real_name}（{item.username}）：角色 {item.role}，状态 {item.status}，权限 {permission_text}。"
            )
        return "\n".join(lines)

    async def answer_audit_logs(
        self,
        *,
        query: str | None = None,
        action: str | None = None,
        resource_type: str | None = None,
    ) -> str:
        normalized_action = _normalize_audit_action(action) or _infer_audit_action(query)
        normalized_resource = _normalize_audit_resource(resource_type) or _infer_audit_resource(query)
        normalized_query = _clean_audit_query(query, action=normalized_action, resource_type=normalized_resource)
        response = await AuditLogService(self.db, self.current_user).list_logs(
            action=normalized_action,
            resource_type=normalized_resource,
            search=normalized_query,
            limit=8,
        )
        if not response.items:
            return "没找到符合条件的审计记录。"

        lines = [f"找到 {response.total} 条审计记录，当前列出 {len(response.items)} 条。"]
        for index, item in enumerate(response.items, start=1):
            happened_at = item.created_at.strftime("%Y-%m-%d %H:%M")
            target = item.resource_name or item.resource_no or item.resource_type
            summary = item.summary or f"{item.action} {target}"
            lines.append(f"{index}. {happened_at}，{item.actor_name}：{summary}。")
        return "\n".join(lines)

    async def answer_business_settings(self, *, scope: str = "all") -> str:
        settings = await CompanySettingsService(self.db, self.current_user).get_settings()
        normalized_scope = scope if scope in {"all", "stock_warning", "finance_categories", "payment_methods"} else "all"
        lines: list[str] = []
        if normalized_scope in {"all", "stock_warning"}:
            lines.append(f"库存预警值：{settings.default_stock_warning} 辆。")
        if normalized_scope in {"all", "finance_categories"}:
            lines.append(f"收入分类：{'、'.join(settings.finance_income_categories)}。")
            lines.append(f"支出分类：{'、'.join(settings.finance_expense_categories)}。")
        if normalized_scope in {"all", "payment_methods"}:
            lines.append(f"支付方式：{'、'.join(settings.finance_payment_methods)}。")
        return "\n".join(lines)

    async def answer_accounts(self, *, query: str | None = None) -> str:
        service = AccountService(self.db, self.current_user)
        response = await service.list_accounts(search=query, limit=8)
        if not response.items:
            target = f"“{query}”相关的" if query else ""
            return f"没找到{target}资金账户。"

        lines: list[str] = []
        if not query:
            stats = await service.get_stats()
            lines.extend(
                [
                    f"资金账户共 {response.total} 个，启用 {stats.enabled_accounts} 个。",
                    f"账户总余额：{stats.total_balance} 元。",
                ]
            )
        else:
            lines.append(f"找到 {response.total} 个相关资金账户。")

        for index, item in enumerate(response.items[:8], start=1):
            institution = f"，机构：{item.institution_name}" if item.institution_name else ""
            holder = f"，户名：{item.account_holder}" if item.account_holder else ""
            lines.append(
                f"{index}. {item.name}：类型 {item.account_type}，余额 {item.balance} 元，状态 {item.status}{institution}{holder}。"
            )
        return "\n".join(lines)

    async def answer_account_transactions(self, *, query: str | None = None, limit: int = 8) -> str:
        normalized_query = (query or "").strip()
        if not normalized_query:
            return "请告诉我要查询哪个资金账户的流水，可以说账户名称、账户类型或开户机构。"

        service = AccountService(self.db, self.current_user)
        response = await service.list_accounts(search=normalized_query, limit=10)
        if not response.items:
            return f"没找到“{normalized_query}”相关的资金账户。"

        normalized_target = _normalize_account_match_text(normalized_query)
        exact_matches = [
            item
            for item in response.items
            if _normalize_account_match_text(item.name) == normalized_target
            or _normalize_account_match_text(item.account_type) == normalized_target
            or _normalize_account_match_text(item.account_no) == normalized_target
            or _normalize_account_match_text(item.institution_name or "") == normalized_target
        ]
        if len(exact_matches) == 1:
            account = exact_matches[0]
        elif response.total == 1 and len(response.items) == 1:
            account = response.items[0]
        else:
            lines = [f"“{normalized_query}”匹配到多个资金账户，请再具体一点。"]
            for index, item in enumerate(response.items[:5], start=1):
                lines.append(f"{index}. {item.name}：类型 {item.account_type}，余额 {item.balance} 元，状态 {item.status}。")
            return "\n".join(lines)

        safe_limit = min(max(int(limit or 8), 1), 20)
        transactions = await service.list_transactions(account.id, limit=safe_limit)
        if not transactions.items:
            return f"{account.name} 暂无账户流水。当前余额：{account.balance} 元。"

        lines = [
            f"{account.name} 最近 {len(transactions.items)} 条账户流水（共 {transactions.total} 条），当前余额：{account.balance} 元。"
        ]
        for index, item in enumerate(transactions.items, start=1):
            happened_at = item.occurred_at.strftime("%Y-%m-%d %H:%M")
            source = item.source_type
            if item.source_no:
                source = f"{source} {item.source_no}"
            counterparty = f"，往来对象：{item.counterparty_name}" if item.counterparty_name else ""
            remark = f"，备注：{item.remark}" if item.remark else ""
            lines.append(
                f"{index}. {happened_at}，{item.entry_type} {_format_money(item.amount)}，"
                f"余额 {_format_money(item.balance_before)} -> {_format_money(item.balance_after)}，来源：{source}{counterparty}{remark}。"
            )
        return "\n".join(lines)

    async def answer_todos(self) -> str:
        overview = await DashboardService(self.db, self.current_user).get_overview()
        if not overview.todo_items:
            return "当前没有待处理事项。"
        lines = [f"当前共有 {overview.kpis.pending_documents} 个待处理单据。", "待办明细："]
        for index, item in enumerate(overview.todo_items, start=1):
            lines.append(f"{index}. {item.label}：{item.count} 个。")
        if overview.kpis.unsettled_record_count:
            lines.append(f"另有未结清经营收支 {overview.kpis.unsettled_record_count} 笔。")
        return "\n".join(lines)

    async def answer_document_list(
        self,
        *,
        scope: str = "全部",
        period: str = "this_month",
        status: str | None = None,
        query: str | None = None,
        business_type: str = "全部",
    ) -> str:
        start_date, end_date, period_label = _period_bounds(period)
        normalized_scope = scope if scope in {"全部", "采购", "销售"} else "全部"
        normalized_status = status if status and status != "全部" else None
        normalized_query = _clean_business_query(query)
        documents: list[_DocumentHit] = []
        total = 0

        if normalized_scope in {"全部", "采购"} and has_permission(self.current_user.permissions, "purchase.manage"):
            response = await PurchaseDocumentService(self.db, self.current_user).list_documents(
                status=normalized_status,
                search=normalized_query,
                start_date=start_date,
                end_date=end_date,
                limit=8,
            )
            total += response.total
            documents.extend(
                _DocumentHit(
                    document_type=item.document_type_label,
                    order_no=item.order_no,
                    status=item.status,
                    counterparty_name=item.counterparty_name,
                    amount=Decimal(str(item.amount or 0)),
                    quantity=item.total_quantity,
                    happened_at=item.business_at,
                )
                for item in response.items
            )

        if normalized_scope in {"全部", "销售"} and has_permission(self.current_user.permissions, "sales.manage"):
            sales_business_types = ("零售", "批发") if business_type == "全部" else (business_type,)
            for item_business_type in sales_business_types:
                if item_business_type not in {"零售", "批发"}:
                    continue
                response = await SalesDocumentService(self.db, self.current_user).list_documents(
                    business_type=item_business_type,
                    status=normalized_status,
                    search=normalized_query,
                    start_date=start_date,
                    end_date=end_date,
                    limit=8,
                )
                total += response.total
                documents.extend(
                    _DocumentHit(
                        document_type=item.document_type_label,
                        order_no=item.order_no,
                        status=item.status,
                        counterparty_name=item.counterparty_name,
                        amount=Decimal(str(item.amount or 0)),
                        quantity=item.total_quantity,
                        happened_at=item.business_at,
                    )
                    for item in response.items
                )

        documents.sort(key=_document_hit_sort_key, reverse=True)
        if not documents:
            target = f"“{normalized_query}”相关的" if normalized_query else ""
            scope_text = "" if normalized_scope == "全部" else normalized_scope
            return f"{period_label}没有找到{target}{scope_text}业务单据。"

        scope_text = "业务单据" if normalized_scope == "全部" else f"{normalized_scope}业务单据"
        lines = [f"{period_label}找到 {total} 张{scope_text}，当前列出 {min(len(documents), 10)} 张。"]
        for index, item in enumerate(documents[:10], start=1):
            happened_at = item.happened_at.strftime("%Y-%m-%d %H:%M")
            lines.extend(
                [
                    f"{index}. 单据：{item.document_type} {item.order_no}",
                    f"   状态：{item.status}",
                    f"   金额：{_format_money(item.amount)}",
                    f"   时间：{happened_at}",
                ]
            )
            if item.counterparty_name:
                lines.append(f"   往来对象：{item.counterparty_name}")
            if item.quantity:
                lines.append(f"   数量：{item.quantity}")
        return "\n".join(lines)

    async def answer_profile(self) -> str:
        user = self.current_user
        permissions = [_permission_label(code) for code in user.permissions]
        permission_text = "、".join(permissions[:8]) if permissions else "无"
        if len(permissions) > 8:
            permission_text = f"{permission_text}等 {len(permissions)} 项"

        return "\n".join(
            [
                "当前账号资料：",
                f"账号：{user.username}",
                f"姓名：{user.real_name}",
                f"角色：{user.role}",
                f"状态：{user.status}",
                f"公司：{user.company_name or '未设置'}",
                f"手机号：{user.phone or '未设置'}",
                f"权限：{permission_text}",
            ]
        )

    async def answer_document_status(self, *, query: str | None = None) -> str:
        normalized_query = _normalize_document_status_query(query)
        if not normalized_query:
            return "请告诉我要查询的单号、客户、供应商或单据关键词。"

        hits: list[_DocumentHit] = []
        if has_permission(self.current_user.permissions, "purchase.manage"):
            hits.extend(await self._query_purchase_documents(normalized_query))
        if has_permission(self.current_user.permissions, "sales.manage"):
            hits.extend(await self._query_sales_documents(normalized_query))
        if has_permission(self.current_user.permissions, "finance.manage"):
            hits.extend(await self._query_financial_documents(normalized_query))

        hits.sort(key=_document_hit_sort_key, reverse=True)
        if not hits:
            return f"没找到“{normalized_query}”相关的单据。"

        lines = [f"找到 {len(hits)} 张相关单据。"]
        for index, item in enumerate(hits[:10], start=1):
            lines.extend(
                [
                    f"{index}. 单据：{item.document_type} {item.order_no}",
                    f"   状态：{item.status}",
                    f"   金额：{_format_money(item.amount)}",
                ]
            )
            if item.counterparty_name:
                lines.append(f"   往来对象：{item.counterparty_name}")
            if item.quantity:
                lines.append(f"   数量：{item.quantity}")
        return "\n".join(lines)

    async def _query_purchase_documents(self, query: str) -> list[_DocumentHit]:
        hits: list[_DocumentHit] = []
        hits.extend(
            await self._query_model(
                PurchaseOrder,
                query,
                document_type="采购下单",
                date_attr="ordered_at",
                counterparty_attr="supplier_name",
                amount_attr="total_amount",
                quantity_attr="total_quantity",
            )
        )
        hits.extend(
            await self._query_model(
                StockInOrder,
                query,
                document_type="入库单",
                date_attr="inbound_at",
                counterparty_attr="supplier_name",
                amount_attr="total_amount",
                quantity_attr="total_quantity",
            )
        )
        hits.extend(
            await self._query_model(
                PurchaseReturnOrder,
                query,
                document_type="采购退货",
                date_attr="return_at",
                counterparty_attr="supplier_name",
                amount_attr="total_amount",
                quantity_attr="total_quantity",
            )
        )
        hits.extend(
            await self._query_model(
                PurchaseExchangeOrder,
                query,
                document_type="采购换货",
                date_attr="exchange_at",
                counterparty_attr="supplier_name",
                amount_attr="total_difference_amount",
                quantity_attr="total_quantity",
            )
        )
        return hits

    async def _query_sales_documents(self, query: str) -> list[_DocumentHit]:
        hits: list[_DocumentHit] = []
        for item in await self._query_model(
            StockOutOrder,
            query,
            document_type="出库单",
            date_attr="outbound_at",
            counterparty_attr="customer_name",
            amount_attr="total_amount",
            quantity_attr="total_quantity",
        ):
            hits.append(item)
        hits.extend(
            await self._query_model(
                SalesReturnOrder,
                query,
                document_type="销售退货",
                date_attr="return_at",
                counterparty_attr="customer_name",
                amount_attr="total_amount",
                quantity_attr="total_quantity",
            )
        )
        hits.extend(
            await self._query_model(
                SalesExchangeOrder,
                query,
                document_type="销售换货",
                date_attr="exchange_at",
                counterparty_attr="customer_name",
                amount_attr="total_difference_amount",
                quantity_attr="total_quantity",
            )
        )
        return hits

    async def _query_financial_documents(self, query: str) -> list[_DocumentHit]:
        like = f"%{query}%"
        result = await self.db.execute(
            select(FinancialRecord)
            .where(
                FinancialRecord.owner_user_id == self.owner_user_id,
                or_(
                    FinancialRecord.record_no.ilike(like),
                    FinancialRecord.counterparty_name.ilike(like),
                    FinancialRecord.related_order_no.ilike(like),
                    FinancialRecord.category.ilike(like),
                ),
            )
            .order_by(FinancialRecord.occurred_at.desc(), FinancialRecord.created_at.desc())
            .limit(10)
        )
        return [
            _DocumentHit(
                document_type=f"经营收支-{item.entry_type}",
                order_no=item.record_no,
                status=item.status,
                counterparty_name=item.counterparty_name,
                amount=Decimal(str(item.amount or 0)),
                quantity=0,
                happened_at=item.occurred_at,
            )
            for item in result.scalars().all()
        ]

    async def _query_model(
        self,
        model: type,
        query: str,
        *,
        document_type: str,
        date_attr: str,
        counterparty_attr: str,
        amount_attr: str,
        quantity_attr: str,
    ) -> list[_DocumentHit]:
        like = f"%{query}%"
        order_no_column = getattr(model, "order_no")
        counterparty_column = getattr(model, counterparty_attr)
        stmt = (
            select(model)
            .where(
                model.owner_user_id == self.owner_user_id,
                or_(order_no_column.ilike(like), counterparty_column.ilike(like)),
            )
            .order_by(getattr(model, date_attr).desc(), model.created_at.desc())
            .limit(10)
        )
        result = await self.db.execute(stmt)
        hits = []
        for item in result.scalars().all():
            hits.append(
                _DocumentHit(
                    document_type=document_type,
                    order_no=str(getattr(item, "order_no")),
                    status=str(getattr(item, "status")),
                    counterparty_name=getattr(item, counterparty_attr),
                    amount=Decimal(str(getattr(item, amount_attr) or 0)),
                    quantity=int(getattr(item, quantity_attr) or 0),
                    happened_at=getattr(item, date_attr),
                )
            )
        return hits


def _document_hit_sort_key(item: _DocumentHit) -> datetime:
    happened_at = item.happened_at
    if happened_at.tzinfo is None or happened_at.utcoffset() is None:
        return happened_at
    return happened_at.astimezone(timezone.utc).replace(tzinfo=None)


def _aging_direction_label(entry_type: str) -> str:
    if entry_type == "收入":
        return "应收"
    if entry_type == "支出":
        return "应付"
    return "应收应付"


_PERMISSION_LABELS: dict[str, str] = {
    "users.manage": "用户管理",
    "warehouses.manage": "仓库管理",
    "business_settings.manage": "业务设置",
    "audit.view": "审计查看",
    "inventory.manage": "商品库存",
    "counterparties.manage": "往来对象",
    "purchase.manage": "采购入库",
    "sales.manage": "销售出库",
    "finance.manage": "财务记录",
    "accounts.manage": "资金账户",
    "inspection.manage": "验车上牌",
}

_PERMISSION_QUERY_ALIASES: tuple[tuple[str, str], ...] = (
    ("用户", "users.manage"),
    ("账号", "users.manage"),
    ("仓库", "warehouses.manage"),
    ("业务设置", "business_settings.manage"),
    ("设置", "business_settings.manage"),
    ("审计", "audit.view"),
    ("库存", "inventory.manage"),
    ("商品", "inventory.manage"),
    ("往来", "counterparties.manage"),
    ("客户", "counterparties.manage"),
    ("供应商", "counterparties.manage"),
    ("采购", "purchase.manage"),
    ("入库", "purchase.manage"),
    ("销售", "sales.manage"),
    ("出库", "sales.manage"),
    ("财务", "finance.manage"),
    ("收支", "finance.manage"),
    ("账户", "accounts.manage"),
    ("验车", "inspection.manage"),
    ("上牌", "inspection.manage"),
)

_AUDIT_RESOURCE_ALIASES: tuple[tuple[str, str], ...] = (
    ("商品", "vehicle"),
    ("车型", "vehicle"),
    ("车辆", "vehicle"),
    ("用户", "user"),
    ("账号", "user"),
    ("仓库", "warehouse"),
    ("资金账户", "account"),
    ("账户", "account"),
    ("颜色组", "color_group"),
    ("客户公司", "platform_company"),
    ("门店公司", "platform_company"),
    ("客户", "counterparty"),
    ("供应商", "counterparty"),
    ("往来", "counterparty"),
    ("采购下单", "purchase_order"),
    ("采购单", "purchase_order"),
    ("入库", "stock_in_order"),
    ("销售", "stock_out_order"),
    ("出库", "stock_out_order"),
    ("财务", "financial_record"),
    ("收支", "financial_record"),
)

_AUDIT_ACTION_ALIASES: tuple[tuple[str, str], ...] = (
    ("重置过密码", "reset_password"),
    ("重置密码", "reset_password"),
    ("创建", "create"),
    ("新增", "create"),
    ("添加", "create"),
    ("修改", "update"),
    ("更新", "update"),
    ("改过", "update"),
    ("删过", "delete"),
    ("删除过", "delete"),
    ("删除", "delete"),
    ("作废", "void"),
    ("确认过", "confirm"),
    ("确认", "confirm"),
)


def _permission_label(code: str) -> str:
    return _PERMISSION_LABELS.get(code, code)


def _normalize_permission_query(value: str | None) -> str | None:
    text = (value or "").strip()
    if not text:
        return None
    if text in _PERMISSION_LABELS:
        return text
    for keyword, code in _PERMISSION_QUERY_ALIASES:
        if keyword in text:
            return code
    return None


def _normalize_audit_action(value: str | None) -> str | None:
    text = (value or "").strip()
    if not text or text == "全部":
        return None
    for keyword, action in _AUDIT_ACTION_ALIASES:
        if keyword in text or text == action:
            return action
    return text


def _infer_audit_action(value: str | None) -> str | None:
    return _normalize_audit_action(value)


def _normalize_audit_resource(value: str | None) -> str | None:
    text = (value or "").strip()
    if not text or text == "全部":
        return None
    for keyword, resource_type in _AUDIT_RESOURCE_ALIASES:
        if keyword in text or text == resource_type:
            return resource_type
    return text


def _infer_audit_resource(value: str | None) -> str | None:
    return _normalize_audit_resource(value)


def _clean_audit_query(
    value: str | None,
    *,
    action: str | None,
    resource_type: str | None,
) -> str | None:
    if not value:
        return None
    cleaned = re.sub(
        r"(帮我|帮忙|请|查询|查一下|查|看一下|看看|看|最近|审计|日志|记录|谁|操作过|操作|改过|修改|更新|创建|新增|"
        r"添加|删除|作废|确认|重置密码|商品资料|商品|车型|车辆|用户|账号|仓库|资金账户|账户|颜色组|客户公司|门店公司|客户|供应商|往来|采购下单|采购单|"
        r"入库单|入库|销售|出库单|出库|财务|收支|的|了|过|吗|？|\?)",
        " ",
        value,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ，,。；;、")
    if cleaned:
        return cleaned
    if action or resource_type:
        return None
    return value.strip() or None


def _normalize_document_status_query(query: str | None) -> str:
    text = (query or "").strip()
    if not text:
        return ""
    order_no_match = re.search(r"(?:RK|CK|CG|CW)\d{6,}", text, flags=re.IGNORECASE)
    if order_no_match:
        return order_no_match.group(0).upper()
    cleaned = re.sub(
        r"(帮我|麻烦|查一下|查下|查个|看一下|看看|这张|这个|单据|单子|单|状态|怎么样|如何|最近有哪些)",
        " ",
        text,
    )
    return re.sub(r"\s+", " ", cleaned).strip(" ，,。？?；;：:")


def _normalize_account_match_text(value: str | None) -> str:
    return re.sub(r"\s+", "", (value or "").strip()).casefold()


def _format_money(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01'))} 元"


def _inspection_task_status_label(status: str | None) -> str:
    return {
        "scheduled": "已安排",
        "in_progress": "进行中",
        "completed": "已完成",
        "canceled": "已取消",
    }.get(status or "", "验车任务")


def _looks_like_exact_frame_number(value: str | None) -> bool:
    if not value:
        return False
    compact = re.sub(r"[^0-9A-Za-z]", "", value).upper()
    return len(compact) >= 10 and bool(re.search(r"[A-Z]", compact)) and bool(re.search(r"\d", compact))


def _format_single_vehicle_status_answer(item: Any) -> str:
    current_step = next((step_item for step_item in item.steps if step_item.key == item.current_step_key), None)
    step_text = current_step.summary if current_step else "流程已完成或暂无待处理步骤"
    lines = [
        f"{item.vehicle_name or '未知车型'} {item.sku_color or '未记录颜色'}，车架号 {item.frame_number}。",
        f"当前步骤：{step_text}。",
    ]
    if current_step and current_step.detail:
        lines.append(f"说明：{current_step.detail}。")
    if item.outbound_order_no:
        lines.append(f"出库单：{item.outbound_order_no}。")
    if item.customer_name:
        lines.append(f"客户：{item.customer_name}。")
    return "\n".join(lines)


def _plate_status_label(status: str | None) -> str:
    return {
        "pending": "待选号",
        "numbered": "已选号",
        "plated": "已上牌",
        "shipped": "号牌已邮寄",
        "na": "无需上牌",
    }.get(status or "", "未知")


def _plate_status_filter_label(status: str) -> str:
    return {
        "pending": "待选号",
        "numbered": "已选号待上牌",
        "plated": "已上牌待寄牌",
        "unplated": "未上牌",
    }.get(status, "上牌流程")


def _period_bounds(period: str) -> tuple[datetime, datetime, str]:
    if period == "today":
        start, end = utc_day_bounds()
        return start, end, "今天"
    if period == "last_month":
        current_month_start, _ = utc_month_bounds()
        last_month_reference = current_month_start - timedelta(days=1)
        start, end = utc_month_bounds(last_month_reference)
        return start, end, "上月"
    start, end = utc_month_bounds()
    return start, end, "本月"


def _clean_business_query(value: str | None) -> str | None:
    if not value:
        return None
    value = (
        value.replace("留水", "流水")
        .replace("流谁", "流水")
        .replace("流氺", "流水")
        .replace("溜水", "流水")
    )
    cleaned = re.sub(
        r"(帮我|帮忙|请|查询|查一下|查|看一下|看看|看|这个月|本月|今天|上个月|上月|"
        r"采购|入库|销售|出库|退货|换货|财务|收支|流水|明细|记录|哪些|多少|情况|风险|库存|预警|低库存|"
        r"快没了|快没货|快断货|断货|没货|缺货|资料不全|资料缺失|缺资料|缺图片|没图片|缺价格|没价格|"
        r"成本价|零售价|车型|有|吗|？|\?)",
        "",
        value,
    ).strip(" ，,。；;、")
    cleaned = re.sub(r"^(有没有|有无)", "", cleaned).strip(" ，,。；;、")
    cleaned = re.sub(r"(的)?(车|车辆|商品)$", "", cleaned).strip(" ，,。；;、")
    if cleaned in {"车", "车辆", "商品", "的车", "没的车"}:
        return None
    return cleaned or None


def _normalize_simple_match_text(value: str | None) -> str:
    return re.sub(r"\s+", "", (value or "").strip()).casefold()


def _format_vehicle_stock_lines(items: list[Any]) -> list[str]:
    lines: list[str] = []
    for item in items:
        color_text = "、".join(
            f"{sku.color or '未命名颜色'} {sku.stock} 辆"
            for sku in item.skus
        ) or "未设置颜色"
        lines.append(
            f"- {item.brand} {item.model_name}：总库存 {item.total_stock} 辆，"
            f"预警值 {item.stock_warning}，颜色 {color_text}。"
        )
    return lines
