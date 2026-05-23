from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assistant.application.knowledge_service import AssistantKnowledgeService
from app.modules.catalog.application.vehicle_service import VehicleService
from app.modules.finance.application.finance_service import FinanceService
from app.modules.finance.domain.finance import FinancialRecord
from app.modules.identity.domain.user import User
from app.modules.inventory.application.warehouse_service import WarehouseService
from app.modules.partners.application.counterparty_service import CounterpartyService
from app.modules.procurement.application.purchase_order_service import PurchaseOrderService
from app.modules.procurement.application.stock_in_service import StockInService
from app.modules.procurement.domain.purchase_exchange import PurchaseExchangeOrder
from app.modules.procurement.domain.purchase_order import PurchaseOrder
from app.modules.procurement.domain.purchase_return import PurchaseReturnOrder
from app.modules.procurement.domain.stock_in import StockInOrder
from app.modules.reporting.application.dashboard_service import DashboardService
from app.modules.reporting.application.vehicle_status_service import VehicleStatusService
from app.modules.sales.domain.sales_exchange import SalesExchangeOrder
from app.modules.sales.domain.sales_return import SalesReturnOrder
from app.modules.sales.application.stock_out_service import StockOutService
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

    async def answer_counterparty(self, *, query: str | None = None, role: str | None = None) -> str:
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
            lines.extend(
                [
                    f"{index}. 名称：{item.name}",
                    f"   角色：{roles}",
                    f"   联系人：{contact}",
                    f"   电话：{phone}",
                    f"   状态：{item.status}",
                ]
            )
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
                ]
            )
        return "\n".join(lines)

    async def answer_knowledge(self, *, query: str) -> str:
        return await AssistantKnowledgeService(self.db, self.current_user).answer(query=query)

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

    async def answer_purchase_detail(
        self,
        *,
        period: str = "this_month",
        document_type: str = "全部",
        status: str | None = None,
        query: str | None = None,
    ) -> str:
        start_date, end_date, period_label = _period_bounds(period)
        normalized_query = _clean_business_query(query)
        normalized_status = status if status and status != "全部" else None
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

        if not has_rows:
            target = f"“{normalized_query}”相关的" if normalized_query else ""
            return f"{period_label}没有找到{target}采购或入库明细。"
        return "\n".join(lines)

    async def answer_sales_detail(
        self,
        *,
        period: str = "this_month",
        status: str | None = None,
        outbound_type: str = "全部",
        query: str | None = None,
    ) -> str:
        start_date, end_date, period_label = _period_bounds(period)
        normalized_query = _clean_business_query(query)
        response = await StockOutService(self.db, self.current_user).list_orders(
            status=status if status and status != "全部" else None,
            outbound_type=outbound_type if outbound_type in {"批发", "零售", "其他"} else None,
            search=normalized_query,
            start_date=start_date,
            end_date=end_date,
            limit=10,
        )
        if not response.total:
            target = f"“{normalized_query}”相关的" if normalized_query else ""
            return f"{period_label}没有找到{target}销售出库明细。"

        total_quantity = sum(item.total_quantity for item in response.items)
        total_amount = sum((Decimal(str(item.total_amount)) for item in response.items), Decimal("0"))
        lines = [
            f"{period_label}销售出库共 {response.total} 张，当前列出 {len(response.items)} 张。",
            f"数量：{total_quantity} 辆",
            f"金额：{_format_money(total_amount)}",
        ]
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
        return "\n".join(lines)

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
                stock_status="低库存",
                search=normalized_query,
                limit=8,
            )
            if low_response.items:
                lines.append("低库存车型：")
                lines.extend(_format_vehicle_stock_lines(low_response.items))
        if "out_of_stock" in scopes:
            out_response = await VehicleService(self.db, self.current_user).list_vehicles(
                product_type="整车",
                stock_status="缺货",
                search=normalized_query,
                limit=8,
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

    async def answer_document_status(self, *, query: str | None = None) -> str:
        normalized_query = (query or "").strip()
        if not normalized_query:
            return "请告诉我要查询的单号、客户、供应商或单据关键词。"

        hits: list[_DocumentHit] = []
        if has_permission(self.current_user.permissions, "purchase.manage"):
            hits.extend(await self._query_purchase_documents(normalized_query))
        if has_permission(self.current_user.permissions, "sales.manage"):
            hits.extend(await self._query_sales_documents(normalized_query))
        if has_permission(self.current_user.permissions, "finance.manage"):
            hits.extend(await self._query_financial_documents(normalized_query))

        hits.sort(key=lambda item: item.happened_at, reverse=True)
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


def _aging_direction_label(entry_type: str) -> str:
    if entry_type == "收入":
        return "应收"
    if entry_type == "支出":
        return "应付"
    return "应收应付"


def _format_money(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01'))} 元"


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
        r"采购|入库|销售|出库|财务|收支|流水|明细|记录|哪些|多少|情况|风险|库存|预警|低库存|缺货|车型|有|吗|？|\?)",
        "",
        value,
    ).strip(" ，,。；;、")
    return cleaned or None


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
