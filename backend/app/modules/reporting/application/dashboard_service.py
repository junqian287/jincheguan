from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import and_, case, func, literal, or_, select, union_all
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
    DashboardSalesTrendPointOut,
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
        sales_monthly_trend = await self._build_sales_monthly_trend()
        sales_weekly_trend, sales_week_period_label = await self._build_sales_weekly_trend()
        current_month_start, _ = utc_month_bounds()
        current_day_start, current_day_end = utc_day_bounds()
        previous_day_start = current_day_start - timedelta(days=1)

        month_income = monthly_trend[-1].income if monthly_trend else ZERO_DECIMAL
        month_expense = monthly_trend[-1].expense if monthly_trend else ZERO_DECIMAL
        month_net = monthly_trend[-1].net if monthly_trend else ZERO_DECIMAL
        today_sales_amount = await self._get_sales_amount(current_day_start, current_day_end)
        yesterday_sales_amount = await self._get_sales_amount(previous_day_start, current_day_start)
        today_sales_change_rate = self._calc_change_rate(yesterday_sales_amount, today_sales_amount)
        today_income = weekly_trend[-1].income if weekly_trend else ZERO_DECIMAL
        today_expense = weekly_trend[-1].expense if weekly_trend else ZERO_DECIMAL
        today_net = weekly_trend[-1].net if weekly_trend else ZERO_DECIMAL
        yesterday_net = weekly_trend[-2].net if len(weekly_trend) > 1 else ZERO_DECIMAL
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
            today_sales_amount=today_sales_amount,
            yesterday_sales_amount=yesterday_sales_amount,
            today_sales_change_rate=today_sales_change_rate,
            today_income=today_income,
            today_expense=today_expense,
            today_net=today_net,
            yesterday_net=yesterday_net,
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
            sales_monthly_trend=sales_monthly_trend,
            sales_weekly_trend=sales_weekly_trend,
            sales_week_period_label=sales_week_period_label,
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
                                and_(
                                    Vehicle.product_type == "整车",
                                    total_stock_expr > 0,
                                    total_stock_expr <= Vehicle.stock_warning,
                                ),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    Vehicle.product_type == "整车",
                                    total_stock_expr == 0,
                                ),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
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
                "stock_in_pending_approval",
                "待审核入库单",
                StockInOrder,
                StockInOrder.status == "待审核",
                "/purchase-documents?kind=stock_in&status=待审核",
                "amber",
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

        financial_todo_def = (
            "financial_unsettled",
            "经营收支待结清",
            FinancialRecord,
            FinancialRecord.status == "未结清",
            "/finance",
            "red",
        )
        counts = await self._fetch_todo_counts([*doc_todo_defs, financial_todo_def])
        pending_document_count = sum(counts.get(key, 0) for key, *_rest in doc_todo_defs)
        todo_items: list[DashboardTodoItemOut] = []

        for key, label, _model, _condition, href, tone in doc_todo_defs:
            count = counts.get(key, 0)
            if count > 0:
                todo_items.append(
                    DashboardTodoItemOut(key=key, label=label, count=count, href=href, tone=tone)
                )

        unsettled_record_count = counts.get("financial_unsettled", 0)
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

    async def _fetch_todo_counts(self, definitions) -> dict[str, int]:
        statements = [
            select(
                literal(key).label("todo_key"),
                func.count().label("todo_count"),
            )
            .select_from(model)
            .where(model.owner_user_id == self.owner_user_id, condition)
            for key, _label, model, condition, _href, _tone in definitions
        ]
        if not statements:
            return {}
        result = await self.db.execute(union_all(*statements))
        return {str(key): int(count or 0) for key, count in result.all()}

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
        def recent_source(
            model,
            *,
            document_no,
            document_type: str,
            counterparty_name,
            amount,
            status,
            happened_at,
            href_base: str,
            kind: str,
            conditions,
        ):
            return (
                select(
                    model.id.label("id"),
                    document_no.label("document_no"),
                    literal(document_type).label("document_type"),
                    counterparty_name.label("counterparty_name"),
                    amount.label("amount"),
                    status.label("status"),
                    happened_at.label("happened_at"),
                    literal(href_base).label("href_base"),
                    literal(kind).label("kind"),
                )
                .select_from(model)
                .where(model.owner_user_id == self.owner_user_id, *conditions)
            )

        sources = [
            recent_source(
                PurchaseOrder,
                document_no=PurchaseOrder.order_no,
                document_type="采购下单",
                counterparty_name=PurchaseOrder.supplier_name,
                amount=PurchaseOrder.total_amount,
                status=PurchaseOrder.status,
                happened_at=PurchaseOrder.ordered_at,
                href_base="/purchase-documents",
                kind="purchase_order",
                conditions=(PurchaseOrder.status != "已作废",),
            ),
            recent_source(
                StockInOrder,
                document_no=StockInOrder.order_no,
                document_type="采购入库",
                counterparty_name=StockInOrder.supplier_name,
                amount=StockInOrder.total_amount,
                status=StockInOrder.status,
                happened_at=StockInOrder.inbound_at,
                href_base="/purchase-documents",
                kind="stock_in",
                conditions=(StockInOrder.status != "已作废",),
            ),
            recent_source(
                StockOutOrder,
                document_no=StockOutOrder.order_no,
                document_type="销售出库",
                counterparty_name=StockOutOrder.customer_name,
                amount=StockOutOrder.total_amount,
                status=StockOutOrder.status,
                happened_at=StockOutOrder.outbound_at,
                href_base="/sales-documents",
                kind="stock_out",
                conditions=(StockOutOrder.status != "已作废", StockOutOrder.outbound_type == "零售"),
            ),
            recent_source(
                StockOutOrder,
                document_no=StockOutOrder.order_no,
                document_type="批发出库",
                counterparty_name=StockOutOrder.customer_name,
                amount=StockOutOrder.total_amount,
                status=StockOutOrder.status,
                happened_at=StockOutOrder.outbound_at,
                href_base="/wholesale-documents",
                kind="stock_out",
                conditions=(StockOutOrder.status != "已作废", StockOutOrder.outbound_type == "批发"),
            ),
            recent_source(
                PurchaseReturnOrder,
                document_no=PurchaseReturnOrder.order_no,
                document_type="采购退货",
                counterparty_name=PurchaseReturnOrder.supplier_name,
                amount=PurchaseReturnOrder.total_amount,
                status=PurchaseReturnOrder.status,
                happened_at=PurchaseReturnOrder.return_at,
                href_base="/purchase-documents",
                kind="purchase_return",
                conditions=(PurchaseReturnOrder.status != "已作废",),
            ),
            recent_source(
                SalesReturnOrder,
                document_no=SalesReturnOrder.order_no,
                document_type="销售退货",
                counterparty_name=SalesReturnOrder.customer_name,
                amount=SalesReturnOrder.total_amount,
                status=SalesReturnOrder.status,
                happened_at=SalesReturnOrder.return_at,
                href_base="/sales-documents",
                kind="sales_return",
                conditions=(SalesReturnOrder.status != "已作废", SalesReturnOrder.business_type == "零售"),
            ),
            recent_source(
                SalesReturnOrder,
                document_no=SalesReturnOrder.order_no,
                document_type="批发退货",
                counterparty_name=SalesReturnOrder.customer_name,
                amount=SalesReturnOrder.total_amount,
                status=SalesReturnOrder.status,
                happened_at=SalesReturnOrder.return_at,
                href_base="/wholesale-documents",
                kind="sales_return",
                conditions=(SalesReturnOrder.status != "已作废", SalesReturnOrder.business_type == "批发"),
            ),
            recent_source(
                PurchaseExchangeOrder,
                document_no=PurchaseExchangeOrder.order_no,
                document_type="采购换货",
                counterparty_name=PurchaseExchangeOrder.supplier_name,
                amount=PurchaseExchangeOrder.total_difference_amount,
                status=PurchaseExchangeOrder.status,
                happened_at=PurchaseExchangeOrder.exchange_at,
                href_base="/purchase-documents",
                kind="purchase_exchange",
                conditions=(PurchaseExchangeOrder.status != "已作废",),
            ),
            recent_source(
                SalesExchangeOrder,
                document_no=SalesExchangeOrder.order_no,
                document_type="销售换货",
                counterparty_name=SalesExchangeOrder.customer_name,
                amount=SalesExchangeOrder.total_difference_amount,
                status=SalesExchangeOrder.status,
                happened_at=SalesExchangeOrder.exchange_at,
                href_base="/sales-documents",
                kind="sales_exchange",
                conditions=(SalesExchangeOrder.business_type == "零售",),
            ),
            recent_source(
                SalesExchangeOrder,
                document_no=SalesExchangeOrder.order_no,
                document_type="批发换货",
                counterparty_name=SalesExchangeOrder.customer_name,
                amount=SalesExchangeOrder.total_difference_amount,
                status=SalesExchangeOrder.status,
                happened_at=SalesExchangeOrder.exchange_at,
                href_base="/wholesale-documents",
                kind="sales_exchange",
                conditions=(SalesExchangeOrder.business_type == "批发",),
            ),
            recent_source(
                FinancialRecord,
                document_no=FinancialRecord.record_no,
                document_type="经营收支",
                counterparty_name=FinancialRecord.counterparty_name,
                amount=FinancialRecord.amount,
                status=FinancialRecord.status,
                happened_at=FinancialRecord.occurred_at,
                href_base="/finance",
                kind="",
                conditions=(),
            ),
        ]
        recent_documents = union_all(*sources).subquery("recent_documents")
        result = await self.db.execute(
            select(recent_documents)
            .order_by(recent_documents.c.happened_at.desc())
            .limit(8)
        )

        candidates = [
            _RecentDocumentCandidate(
                id=row.id,
                document_no=row.document_no,
                document_type=row.document_type,
                counterparty_name=row.counterparty_name,
                amount=self._to_decimal(row.amount),
                status=row.status,
                happened_at=self._as_utc(row.happened_at),
                href=(
                    f"{row.href_base}?kind={row.kind}&id={row.id}"
                    if row.kind
                    else row.href_base
                ),
            )
            for row in result.all()
        ]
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

    async def _build_sales_monthly_trend(self) -> list[DashboardSalesTrendPointOut]:
        month_ranges = self._current_year_month_ranges()
        start_at = month_ranges[0][1]
        end_at = month_ranges[-1][2]
        sales_rows = await self._fetch_sales_rows(start_at, end_at)

        totals = {(period_start.year, period_start.month): 0 for _, period_start, _ in month_ranges}
        for outbound_at, quantity, _amount in sales_rows:
            key = (outbound_at.year, outbound_at.month)
            if key in totals:
                totals[key] += quantity

        return [
            DashboardSalesTrendPointOut(
                label=label,
                period_start=period_start,
                period_end=period_end - timedelta(microseconds=1),
                sold_quantity=totals[(period_start.year, period_start.month)],
            )
            for label, period_start, period_end in month_ranges
        ]

    async def _build_sales_weekly_trend(self) -> tuple[list[DashboardSalesTrendPointOut], str]:
        day_ranges = self._current_week_day_ranges()
        start_at = day_ranges[0][1]
        end_at = day_ranges[-1][2]
        sales_rows = await self._fetch_sales_rows(start_at, end_at)

        totals = {period_start.date(): 0 for _, period_start, _ in day_ranges}
        for outbound_at, quantity, _amount in sales_rows:
            key = outbound_at.date()
            if key in totals:
                totals[key] += quantity

        today_start, _ = utc_day_bounds()
        week = today_start.isocalendar()
        period_label = f"{week.year} 年第 {week.week} 周"
        return (
            [
                DashboardSalesTrendPointOut(
                    label=label,
                    period_start=period_start,
                    period_end=period_end - timedelta(microseconds=1),
                    sold_quantity=totals[period_start.date()],
                )
                for label, period_start, period_end in day_ranges
            ],
            period_label,
        )

    async def _get_sales_amount(self, start_at: datetime, end_at: datetime) -> Decimal:
        result = await self.db.execute(
            select(func.coalesce(func.sum(StockOutOrder.total_amount), 0)).where(
                StockOutOrder.owner_user_id == self.owner_user_id,
                StockOutOrder.status == "已出库",
                StockOutOrder.outbound_at >= start_at,
                StockOutOrder.outbound_at < end_at,
            )
        )
        return self._to_decimal(result.scalar_one())

    async def _fetch_sales_rows(
        self, start_at: datetime, end_at: datetime
    ) -> list[tuple[datetime, int, Decimal]]:
        result = await self.db.execute(
            select(
                StockOutOrder.outbound_at,
                StockOutOrder.total_quantity,
                StockOutOrder.total_amount,
            )
            .where(
                StockOutOrder.owner_user_id == self.owner_user_id,
                StockOutOrder.status == "已出库",
                StockOutOrder.outbound_at >= start_at,
                StockOutOrder.outbound_at < end_at,
            )
            .order_by(StockOutOrder.outbound_at.asc())
        )
        return [
            (self._as_utc(outbound_at), int(total_quantity or 0), self._to_decimal(total_amount))
            for outbound_at, total_quantity, total_amount in result.all()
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

    def _current_year_month_ranges(self) -> list[tuple[str, datetime, datetime]]:
        today_start, _ = utc_day_bounds()
        year = today_start.year
        items: list[tuple[str, datetime, datetime]] = []
        for month in range(1, 13):
            period_start = datetime(year, month, 1, tzinfo=timezone.utc)
            period_end = (
                datetime(year + 1, 1, 1, tzinfo=timezone.utc)
                if month == 12
                else datetime(year, month + 1, 1, tzinfo=timezone.utc)
            )
            items.append((f"{month}月", period_start, period_end))
        return items

    def _current_week_day_ranges(self) -> list[tuple[str, datetime, datetime]]:
        today_start, _ = utc_day_bounds()
        week_start = today_start - timedelta(days=today_start.weekday())
        labels = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        items: list[tuple[str, datetime, datetime]] = []
        for offset, label in enumerate(labels):
            period_start = week_start + timedelta(days=offset)
            items.append((label, period_start, period_start + timedelta(days=1)))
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
