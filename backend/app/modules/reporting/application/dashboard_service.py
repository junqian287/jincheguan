from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.finance.domain.finance import FinancialRecord
from app.modules.procurement.domain.purchase_exchange import PurchaseExchangeOrder
from app.modules.procurement.domain.purchase_order import PurchaseOrder
from app.modules.procurement.domain.purchase_return import PurchaseReturnOrder
from app.modules.sales.domain.sales_exchange import SalesExchangeOrder
from app.modules.sales.domain.sales_return import SalesReturnOrder
from app.modules.procurement.domain.stock_in import StockInOrder
from app.modules.sales.domain.stock_out import StockOutOrder
from app.modules.identity.domain.user import User
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.reporting.contracts.dashboard import (
    DashboardHeroOut,
    DashboardKpisOut,
    DashboardOverviewOut,
    DashboardRecentDocumentOut,
    DashboardRiskItemOut,
    DashboardTodoItemOut,
    DashboardTrendPointOut,
)
from app.shared.db.query_utils import utc_day_bounds, utc_month_bounds

ZERO_DECIMAL = Decimal("0")


@dataclass(slots=True)
class _RecentDocumentCandidate:
    id: uuid.UUID
    document_no: str
    document_type: str
    counterparty_name: str | None
    amount: Decimal
    status: str
    happened_at: datetime
    href: str


class DashboardService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def get_overview(self) -> DashboardOverviewOut:
        monthly_trend = await self._build_monthly_trend()
        weekly_trend = await self._build_weekly_trend()
        current_month_start, _ = utc_month_bounds()
        current_day_end = utc_day_bounds()[1]

        month_income = monthly_trend[-1].income if monthly_trend else ZERO_DECIMAL
        month_expense = monthly_trend[-1].expense if monthly_trend else ZERO_DECIMAL
        month_net = monthly_trend[-1].net if monthly_trend else ZERO_DECIMAL
        previous_month_net = monthly_trend[-2].net if len(monthly_trend) > 1 else ZERO_DECIMAL
        net_change_amount = month_net - previous_month_net
        net_change_rate = self._calc_change_rate(previous_month_net, month_net)

        stock_snapshot = await self._get_stock_snapshot()
        pending_document_count, todo_items = await self._build_todo_items(
            missing_vehicle_profile_count=stock_snapshot["missing_vehicle_profile_count"]
        )
        unsettled_amount, unsettled_record_count = await self._get_unsettled_snapshot()
        risk_items = await self._get_risk_items()
        recent_documents = await self._get_recent_documents()

        hero = DashboardHeroOut(
            current_period_start=current_month_start,
            current_period_end=current_day_end - timedelta(microseconds=1),
            month_income=month_income,
            month_expense=month_expense,
            month_net=month_net,
            previous_month_net=previous_month_net,
            net_change_amount=net_change_amount,
            net_change_rate=net_change_rate,
        )

        kpis = DashboardKpisOut(
            total_stock=stock_snapshot["total_stock"],
            inventory_value=stock_snapshot["inventory_value"],
            pending_documents=pending_document_count,
            unsettled_amount=unsettled_amount,
            low_stock_models=stock_snapshot["low_stock_models"],
            out_of_stock_models=stock_snapshot["out_of_stock_models"],
            unsettled_record_count=unsettled_record_count,
            missing_vehicle_profile_count=stock_snapshot["missing_vehicle_profile_count"],
        )

        return DashboardOverviewOut(
            generated_at=datetime.now(timezone.utc),
            hero=hero,
            kpis=kpis,
            todo_items=todo_items,
            risk_items=risk_items,
            recent_documents=recent_documents,
            monthly_trend=monthly_trend,
            weekly_trend=weekly_trend,
        )

    async def _get_stock_snapshot(self) -> dict[str, int | Decimal]:
        stock_totals = (
            select(
                VehicleSKU.vehicle_id.label("vehicle_id"),
                func.coalesce(func.sum(VehicleSKU.stock), 0).label("total_stock"),
            )
            .group_by(VehicleSKU.vehicle_id)
            .subquery()
        )
        total_stock_expr = func.coalesce(stock_totals.c.total_stock, 0)

        result = await self.db.execute(
            select(
                func.coalesce(func.sum(total_stock_expr), 0),
                func.coalesce(func.sum(total_stock_expr * func.coalesce(Vehicle.cost_price, 0)), 0),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(total_stock_expr > 0, total_stock_expr <= Vehicle.stock_warning),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(func.sum(case((total_stock_expr == 0, 1), else_=0)), 0),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    Vehicle.status == "在售",
                                    or_(
                                        Vehicle.image_url.is_(None),
                                        Vehicle.cost_price.is_(None),
                                        Vehicle.sale_price.is_(None),
                                    ),
                                ),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
            )
            .select_from(Vehicle)
            .outerjoin(stock_totals, stock_totals.c.vehicle_id == Vehicle.id)
            .where(Vehicle.owner_user_id == self.owner_user_id)
        )
        total_stock, inventory_value, low_stock_models, out_of_stock_models, missing_profiles = result.one()
        return {
            "total_stock": int(total_stock or 0),
            "inventory_value": self._to_decimal(inventory_value),
            "low_stock_models": int(low_stock_models or 0),
            "out_of_stock_models": int(out_of_stock_models or 0),
            "missing_vehicle_profile_count": int(missing_profiles or 0),
        }

    async def _build_todo_items(
        self, *, missing_vehicle_profile_count: int
    ) -> tuple[int, list[DashboardTodoItemOut]]:
        doc_todo_defs = [
            (
                "purchase_order_draft",
                "采购下单待确认",
                PurchaseOrder,
                PurchaseOrder.status == "草稿",
                "/purchase-documents?kind=purchase_order&status=草稿",
                "blue",
            ),
            (
                "stock_in_draft",
                "入库单待确认",
                StockInOrder,
                StockInOrder.status == "草稿",
                "/purchase-documents?kind=stock_in&status=草稿",
                "blue",
            ),
            (
                "sales_stock_out_draft",
                "销售出库待确认",
                StockOutOrder,
                and_(StockOutOrder.status == "草稿", StockOutOrder.outbound_type == "零售"),
                "/sales-documents?kind=stock_out&status=草稿",
                "amber",
            ),
            (
                "wholesale_stock_out_draft",
                "批发出库待确认",
                StockOutOrder,
                and_(StockOutOrder.status == "草稿", StockOutOrder.outbound_type == "批发"),
                "/wholesale-documents?kind=stock_out&status=草稿",
                "amber",
            ),
            (
                "purchase_return_draft",
                "采购退货待处理",
                PurchaseReturnOrder,
                PurchaseReturnOrder.status == "草稿",
                "/purchase-documents?kind=purchase_return&status=草稿",
                "amber",
            ),
            (
                "sales_return_draft",
                "销售退货待处理",
                SalesReturnOrder,
                and_(SalesReturnOrder.status == "草稿", SalesReturnOrder.business_type == "零售"),
                "/sales-documents?kind=sales_return&status=草稿",
                "amber",
            ),
            (
                "wholesale_return_draft",
                "批发退货待处理",
                SalesReturnOrder,
                and_(SalesReturnOrder.status == "草稿", SalesReturnOrder.business_type == "批发"),
                "/wholesale-documents?kind=sales_return&status=草稿",
                "amber",
            ),
            (
                "purchase_exchange_draft",
                "采购换货待处理",
                PurchaseExchangeOrder,
                PurchaseExchangeOrder.status == "草稿",
                "/purchase-documents?kind=purchase_exchange&status=草稿",
                "amber",
            ),
            (
                "sales_exchange_draft",
                "销售换货待处理",
                SalesExchangeOrder,
                and_(SalesExchangeOrder.status == "草稿", SalesExchangeOrder.business_type == "零售"),
                "/sales-documents?kind=sales_exchange&status=草稿",
                "amber",
            ),
            (
                "wholesale_exchange_draft",
                "批发换货待处理",
                SalesExchangeOrder,
                and_(SalesExchangeOrder.status == "草稿", SalesExchangeOrder.business_type == "批发"),
                "/wholesale-documents?kind=sales_exchange&status=草稿",
                "amber",
            ),
        ]

        pending_document_count = 0
        todo_items: list[DashboardTodoItemOut] = []

        for key, label, model, condition, href, tone in doc_todo_defs:
            count = await self._count_rows(model, condition)
            pending_document_count += count
            if count > 0:
                todo_items.append(
                    DashboardTodoItemOut(key=key, label=label, count=count, href=href, tone=tone)
                )

        unsettled_record_count = await self._count_rows(
            FinancialRecord, FinancialRecord.status == "未结清"
        )
        if unsettled_record_count > 0:
            todo_items.append(
                DashboardTodoItemOut(
                    key="financial_unsettled",
                    label="经营收支待结清",
                    count=unsettled_record_count,
                    href="/finance",
                    tone="red",
                )
            )

        if missing_vehicle_profile_count > 0:
            todo_items.append(
                DashboardTodoItemOut(
                    key="vehicle_profile_missing",
                    label="车型资料待补充",
                    count=missing_vehicle_profile_count,
                    href="/inventory",
                    tone="slate",
                )
            )

        return pending_document_count, todo_items

    async def _get_unsettled_snapshot(self) -> tuple[Decimal, int]:
        source_related_order_types = (
            "采购下单",
            "出库单",
            "采购退货",
            "采购换货",
            "销售退货",
            "销售换货",
        )
        unsettled_base_amount = case(
            (
                and_(
                    FinancialRecord.related_order_type.in_(source_related_order_types),
                    FinancialRecord.reference_amount.is_not(None),
                    FinancialRecord.reference_amount > FinancialRecord.amount,
                ),
                FinancialRecord.reference_amount - FinancialRecord.amount,
            ),
            (
                and_(
                    FinancialRecord.related_order_type.in_(source_related_order_types),
                    FinancialRecord.reference_amount.is_not(None),
                    FinancialRecord.reference_amount <= FinancialRecord.amount,
                ),
                0,
            ),
            else_=FinancialRecord.amount,
        )
        result = await self.db.execute(
            select(
                func.coalesce(
                    func.sum(
                        case(
                            (FinancialRecord.status == "未结清", unsettled_base_amount),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(case((FinancialRecord.status == "未结清", 1), else_=0)),
                    0,
                ),
            ).where(FinancialRecord.owner_user_id == self.owner_user_id)
        )
        unsettled_amount, unsettled_count = result.one()
        return self._to_decimal(unsettled_amount), int(unsettled_count or 0)

    async def _get_risk_items(self) -> list[DashboardRiskItemOut]:
        stock_totals = (
            select(
                VehicleSKU.vehicle_id.label("vehicle_id"),
                func.coalesce(func.sum(VehicleSKU.stock), 0).label("total_stock"),
            )
            .group_by(VehicleSKU.vehicle_id)
            .subquery()
        )
        total_stock_expr = func.coalesce(stock_totals.c.total_stock, 0)

        result = await self.db.execute(
            select(
                Vehicle.id,
                Vehicle.brand,
                Vehicle.model_name,
                Vehicle.stock_warning,
                total_stock_expr.label("total_stock"),
            )
            .outerjoin(stock_totals, stock_totals.c.vehicle_id == Vehicle.id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                Vehicle.status == "在售",
                or_(total_stock_expr == 0, and_(total_stock_expr > 0, total_stock_expr <= Vehicle.stock_warning)),
            )
            .order_by(
                case((total_stock_expr == 0, 0), else_=1),
                total_stock_expr.asc(),
                Vehicle.stock_warning.desc(),
                Vehicle.updated_at.desc(),
            )
            .limit(4)
        )

        items: list[DashboardRiskItemOut] = []
        for vehicle_id, brand, model_name, stock_warning, current_stock in result.all():
            normalized_stock = int(current_stock or 0)
            normalized_warning = max(int(stock_warning or 0), 1)
            if normalized_stock == 0:
                status_label = "已缺货"
                tone = "red"
                progress = 0
            else:
                status_label = f"仅剩 {normalized_stock} 台"
                tone = "amber"
                progress = max(8, min(100, int((normalized_stock / normalized_warning) * 100)))
            items.append(
                DashboardRiskItemOut(
                    vehicle_id=vehicle_id,
                    vehicle_name=model_name,
                    brand=brand,
                    current_stock=normalized_stock,
                    stock_warning=normalized_warning,
                    status_label=status_label,
                    progress=progress,
                    href="/stock",
                    tone=tone,
                )
            )
        return items

    async def _get_recent_documents(self) -> list[DashboardRecentDocumentOut]:
        candidates: list[_RecentDocumentCandidate] = []

        async def append_rows(stmt, document_type: str, href: str, kind: str | None = None) -> None:
            result = await self.db.execute(stmt.limit(5))
            for row in result.all():
                row_href = f"{href}?kind={kind}&id={row.id}" if kind else href
                candidates.append(
                    _RecentDocumentCandidate(
                        id=row.id,
                        document_no=row.document_no,
                        document_type=document_type,
                        counterparty_name=row.counterparty_name,
                        amount=self._to_decimal(row.amount),
                        status=row.status,
                        happened_at=self._as_utc(row.happened_at),
                        href=row_href,
                    )
                )

        await append_rows(
            select(
                PurchaseOrder.id.label("id"),
                PurchaseOrder.order_no.label("document_no"),
                PurchaseOrder.supplier_name.label("counterparty_name"),
                PurchaseOrder.total_amount.label("amount"),
                PurchaseOrder.status.label("status"),
                PurchaseOrder.ordered_at.label("happened_at"),
            )
            .where(
                PurchaseOrder.owner_user_id == self.owner_user_id,
                PurchaseOrder.status != "已作废",
            )
            .order_by(PurchaseOrder.ordered_at.desc(), PurchaseOrder.created_at.desc()),
            "采购下单",
            "/purchase-documents",
            "purchase_order",
        )
        await append_rows(
            select(
                StockInOrder.id.label("id"),
                StockInOrder.order_no.label("document_no"),
                StockInOrder.supplier_name.label("counterparty_name"),
                StockInOrder.total_amount.label("amount"),
                StockInOrder.status.label("status"),
                StockInOrder.inbound_at.label("happened_at"),
            )
            .where(
                StockInOrder.owner_user_id == self.owner_user_id,
                StockInOrder.status != "已作废",
            )
            .order_by(StockInOrder.inbound_at.desc(), StockInOrder.created_at.desc()),
            "采购入库",
            "/purchase-documents",
            "stock_in",
        )
        await append_rows(
            select(
                StockOutOrder.id.label("id"),
                StockOutOrder.order_no.label("document_no"),
                StockOutOrder.customer_name.label("counterparty_name"),
                StockOutOrder.total_amount.label("amount"),
                StockOutOrder.status.label("status"),
                StockOutOrder.outbound_at.label("happened_at"),
            )
            .where(
                StockOutOrder.owner_user_id == self.owner_user_id,
                StockOutOrder.status != "已作废",
                StockOutOrder.outbound_type == "零售",
            )
            .order_by(StockOutOrder.outbound_at.desc(), StockOutOrder.created_at.desc()),
            "销售出库",
            "/sales-documents",
            "stock_out",
        )
        await append_rows(
            select(
                StockOutOrder.id.label("id"),
                StockOutOrder.order_no.label("document_no"),
                StockOutOrder.customer_name.label("counterparty_name"),
                StockOutOrder.total_amount.label("amount"),
                StockOutOrder.status.label("status"),
                StockOutOrder.outbound_at.label("happened_at"),
            )
            .where(
                StockOutOrder.owner_user_id == self.owner_user_id,
                StockOutOrder.status != "已作废",
                StockOutOrder.outbound_type == "批发",
            )
            .order_by(StockOutOrder.outbound_at.desc(), StockOutOrder.created_at.desc()),
            "批发出库",
            "/wholesale-documents",
            "stock_out",
        )
        await append_rows(
            select(
                PurchaseReturnOrder.id.label("id"),
                PurchaseReturnOrder.order_no.label("document_no"),
                PurchaseReturnOrder.supplier_name.label("counterparty_name"),
                PurchaseReturnOrder.total_amount.label("amount"),
                PurchaseReturnOrder.status.label("status"),
                PurchaseReturnOrder.return_at.label("happened_at"),
            )
            .where(
                PurchaseReturnOrder.owner_user_id == self.owner_user_id,
                PurchaseReturnOrder.status != "已作废",
            )
            .order_by(PurchaseReturnOrder.return_at.desc(), PurchaseReturnOrder.created_at.desc()),
            "采购退货",
            "/purchase-documents",
            "purchase_return",
        )
        await append_rows(
            select(
                SalesReturnOrder.id.label("id"),
                SalesReturnOrder.order_no.label("document_no"),
                SalesReturnOrder.customer_name.label("counterparty_name"),
                SalesReturnOrder.total_amount.label("amount"),
                SalesReturnOrder.status.label("status"),
                SalesReturnOrder.return_at.label("happened_at"),
            )
            .where(
                SalesReturnOrder.owner_user_id == self.owner_user_id,
                SalesReturnOrder.status != "已作废",
                SalesReturnOrder.business_type == "零售",
            )
            .order_by(SalesReturnOrder.return_at.desc(), SalesReturnOrder.created_at.desc()),
            "销售退货",
            "/sales-documents",
            "sales_return",
        )
        await append_rows(
            select(
                SalesReturnOrder.id.label("id"),
                SalesReturnOrder.order_no.label("document_no"),
                SalesReturnOrder.customer_name.label("counterparty_name"),
                SalesReturnOrder.total_amount.label("amount"),
                SalesReturnOrder.status.label("status"),
                SalesReturnOrder.return_at.label("happened_at"),
            )
            .where(
                SalesReturnOrder.owner_user_id == self.owner_user_id,
                SalesReturnOrder.status != "已作废",
                SalesReturnOrder.business_type == "批发",
            )
            .order_by(SalesReturnOrder.return_at.desc(), SalesReturnOrder.created_at.desc()),
            "批发退货",
            "/wholesale-documents",
            "sales_return",
        )
        await append_rows(
            select(
                PurchaseExchangeOrder.id.label("id"),
                PurchaseExchangeOrder.order_no.label("document_no"),
                PurchaseExchangeOrder.supplier_name.label("counterparty_name"),
                PurchaseExchangeOrder.total_difference_amount.label("amount"),
                PurchaseExchangeOrder.status.label("status"),
                PurchaseExchangeOrder.exchange_at.label("happened_at"),
            )
            .where(
                PurchaseExchangeOrder.owner_user_id == self.owner_user_id,
                PurchaseExchangeOrder.status != "已作废",
            )
            .order_by(PurchaseExchangeOrder.exchange_at.desc(), PurchaseExchangeOrder.created_at.desc()),
            "采购换货",
            "/purchase-documents",
            "purchase_exchange",
        )
        await append_rows(
            select(
                SalesExchangeOrder.id.label("id"),
                SalesExchangeOrder.order_no.label("document_no"),
                SalesExchangeOrder.customer_name.label("counterparty_name"),
                SalesExchangeOrder.total_difference_amount.label("amount"),
                SalesExchangeOrder.status.label("status"),
                SalesExchangeOrder.exchange_at.label("happened_at"),
            )
            .where(
                SalesExchangeOrder.owner_user_id == self.owner_user_id,
                SalesExchangeOrder.business_type == "零售",
            )
            .order_by(SalesExchangeOrder.exchange_at.desc(), SalesExchangeOrder.created_at.desc()),
            "销售换货",
            "/sales-documents",
            "sales_exchange",
        )
        await append_rows(
            select(
                SalesExchangeOrder.id.label("id"),
                SalesExchangeOrder.order_no.label("document_no"),
                SalesExchangeOrder.customer_name.label("counterparty_name"),
                SalesExchangeOrder.total_difference_amount.label("amount"),
                SalesExchangeOrder.status.label("status"),
                SalesExchangeOrder.exchange_at.label("happened_at"),
            )
            .where(
                SalesExchangeOrder.owner_user_id == self.owner_user_id,
                SalesExchangeOrder.business_type == "批发",
            )
            .order_by(SalesExchangeOrder.exchange_at.desc(), SalesExchangeOrder.created_at.desc()),
            "批发换货",
            "/wholesale-documents",
            "sales_exchange",
        )
        await append_rows(
            select(
                FinancialRecord.id.label("id"),
                FinancialRecord.record_no.label("document_no"),
                FinancialRecord.counterparty_name.label("counterparty_name"),
                FinancialRecord.amount.label("amount"),
                FinancialRecord.status.label("status"),
                FinancialRecord.occurred_at.label("happened_at"),
            )
            .where(FinancialRecord.owner_user_id == self.owner_user_id)
            .order_by(FinancialRecord.occurred_at.desc(), FinancialRecord.created_at.desc()),
            "经营收支",
            "/finance",
        )

        candidates.sort(key=lambda item: item.happened_at, reverse=True)
        return [
            DashboardRecentDocumentOut(
                id=item.id,
                document_no=item.document_no,
                document_type=item.document_type,
                counterparty_name=item.counterparty_name,
                amount=item.amount,
                status=item.status,
                happened_at=item.happened_at,
                href=item.href,
            )
            for item in candidates[:8]
        ]

    async def _build_monthly_trend(self) -> list[DashboardTrendPointOut]:
        month_ranges = self._recent_month_ranges(6)
        start_at = month_ranges[0][1]
        end_at = month_ranges[-1][2]
        finance_rows = await self._fetch_finance_rows(start_at, end_at)

        totals = {
            (period_start.year, period_start.month): {
                "income": ZERO_DECIMAL,
                "expense": ZERO_DECIMAL,
            }
            for _, period_start, _ in month_ranges
        }
        for occurred_at, entry_type, amount in finance_rows:
            key = (occurred_at.year, occurred_at.month)
            if key not in totals:
                continue
            bucket = totals[key]
            if entry_type == "收入":
                bucket["income"] += amount
            else:
                bucket["expense"] += amount

        return [
            DashboardTrendPointOut(
                label=label,
                period_start=period_start,
                period_end=period_end - timedelta(microseconds=1),
                income=totals[(period_start.year, period_start.month)]["income"],
                expense=totals[(period_start.year, period_start.month)]["expense"],
                net=totals[(period_start.year, period_start.month)]["income"]
                - totals[(period_start.year, period_start.month)]["expense"],
            )
            for label, period_start, period_end in month_ranges
        ]

    async def _build_weekly_trend(self) -> list[DashboardTrendPointOut]:
        day_ranges = self._recent_day_ranges(7)
        start_at = day_ranges[0][1]
        end_at = day_ranges[-1][2]
        finance_rows = await self._fetch_finance_rows(start_at, end_at)

        totals = {period_start.date(): {"income": ZERO_DECIMAL, "expense": ZERO_DECIMAL} for _, period_start, _ in day_ranges}
        for occurred_at, entry_type, amount in finance_rows:
            key = occurred_at.date()
            if key not in totals:
                continue
            bucket = totals[key]
            if entry_type == "收入":
                bucket["income"] += amount
            else:
                bucket["expense"] += amount

        return [
            DashboardTrendPointOut(
                label=label,
                period_start=period_start,
                period_end=period_end - timedelta(microseconds=1),
                income=totals[period_start.date()]["income"],
                expense=totals[period_start.date()]["expense"],
                net=totals[period_start.date()]["income"] - totals[period_start.date()]["expense"],
            )
            for label, period_start, period_end in day_ranges
        ]

    async def _fetch_finance_rows(
        self, start_at: datetime, end_at: datetime
    ) -> list[tuple[datetime, str, Decimal]]:
        result = await self.db.execute(
            select(
                FinancialRecord.occurred_at,
                FinancialRecord.entry_type,
                FinancialRecord.amount,
            )
            .where(
                FinancialRecord.owner_user_id == self.owner_user_id,
                FinancialRecord.occurred_at >= start_at,
                FinancialRecord.occurred_at < end_at,
            )
            .order_by(FinancialRecord.occurred_at.asc())
        )
        return [
            (self._as_utc(occurred_at), entry_type, self._to_decimal(amount))
            for occurred_at, entry_type, amount in result.all()
        ]

    async def _count_rows(self, model, *conditions) -> int:
        result = await self.db.execute(
            select(func.count())
            .select_from(model)
            .where(model.owner_user_id == self.owner_user_id, *conditions)
        )
        return int(result.scalar_one() or 0)

    def _recent_month_ranges(self, count: int) -> list[tuple[str, datetime, datetime]]:
        current_month_start, _ = utc_month_bounds()
        items: list[tuple[str, datetime, datetime]] = []
        for index in range(count - 1, -1, -1):
            period_start = self._shift_month(current_month_start, -index)
            period_end = self._shift_month(period_start, 1)
            items.append((f"{period_start.month}月", period_start, period_end))
        return items

    def _recent_day_ranges(self, count: int) -> list[tuple[str, datetime, datetime]]:
        today_start, tomorrow_start = utc_day_bounds()
        first_day = today_start - timedelta(days=count - 1)
        items: list[tuple[str, datetime, datetime]] = []
        for offset in range(count):
            period_start = first_day + timedelta(days=offset)
            period_end = period_start + timedelta(days=1)
            items.append((period_start.strftime("%m/%d"), period_start, period_end))
        items[-1] = (items[-1][0], items[-1][1], tomorrow_start)
        return items

    @staticmethod
    def _shift_month(reference: datetime, delta: int) -> datetime:
        month_index = (reference.year * 12 + (reference.month - 1)) + delta
        year = month_index // 12
        month = month_index % 12 + 1
        return reference.replace(year=year, month=month)

    @staticmethod
    def _calc_change_rate(previous: Decimal, current: Decimal) -> float | None:
        if previous == 0:
            return None
        return float(((current - previous) / abs(previous)) * Decimal("100"))

    @staticmethod
    def _to_decimal(value) -> Decimal:
        if value is None:
            return ZERO_DECIMAL
        if isinstance(value, Decimal):
            return value
        return Decimal(str(value))

    @staticmethod
    def _as_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
