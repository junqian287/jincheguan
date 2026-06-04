from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.domain.user import User
from app.modules.reporting.contracts.profit import ProfitLineListResponse, ProfitLineOut, ProfitSummaryOut
from app.modules.reporting.domain.profit import ProfitLine
from app.shared.db.query_utils import count_rows, paginate_scalars

CENT = Decimal("0.01")


def money(value: object) -> Decimal:
    return Decimal(str(value or 0)).quantize(CENT)


class ProfitReportService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def get_summary(
        self,
        *,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        business_type: str | None = None,
        event_type: str | None = None,
        search: str | None = None,
    ) -> ProfitSummaryOut:
        filters = self._build_filters(
            start_date=start_date,
            end_date=end_date,
            business_type=business_type,
            event_type=event_type,
            search=search,
        )
        stmt = select(
            func.coalesce(func.sum(ProfitLine.sale_amount), 0),
            func.coalesce(func.sum(ProfitLine.cost_amount), 0),
            func.coalesce(func.sum(ProfitLine.gross_profit), 0),
            func.coalesce(
                func.sum(case((ProfitLine.quantity_change > 0, ProfitLine.quantity_change), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((ProfitLine.quantity_change < 0, -ProfitLine.quantity_change), else_=0)),
                0,
            ),
            func.coalesce(func.sum(ProfitLine.quantity_change), 0),
            func.coalesce(
                func.sum(case((ProfitLine.cost_status == "missing", 1), else_=0)),
                0,
            ),
        ).where(*filters)
        result = await self.db.execute(stmt)
        (
            net_sales_amount,
            cost_amount,
            gross_profit,
            sold_quantity,
            return_exchange_quantity,
            net_quantity,
            cost_missing_count,
        ) = result.one()
        net_sales = money(net_sales_amount)
        gross = money(gross_profit)
        gross_margin = None if net_sales == 0 else gross / net_sales
        return ProfitSummaryOut(
            period_start=start_date,
            period_end=end_date,
            net_sales_amount=net_sales,
            cost_amount=money(cost_amount),
            gross_profit=gross,
            gross_margin=gross_margin,
            sold_quantity=int(sold_quantity or 0),
            return_exchange_quantity=int(return_exchange_quantity or 0),
            net_quantity=int(net_quantity or 0),
            cost_missing_count=int(cost_missing_count or 0),
        )

    async def list_lines(
        self,
        *,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        business_type: str | None = None,
        event_type: str | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> ProfitLineListResponse:
        filters = self._build_filters(
            start_date=start_date,
            end_date=end_date,
            business_type=business_type,
            event_type=event_type,
            search=search,
        )
        stmt = (
            select(ProfitLine)
            .where(*filters)
            .order_by(ProfitLine.event_at.desc(), ProfitLine.created_at.desc(), ProfitLine.frame_number.asc())
        )
        total = await count_rows(self.db, stmt)
        rows = await paginate_scalars(self.db, stmt, skip=skip, limit=limit)
        return ProfitLineListResponse(total=total, items=[self._serialize_line(row) for row in rows])

    def _build_filters(
        self,
        *,
        start_date: datetime | None,
        end_date: datetime | None,
        business_type: str | None,
        event_type: str | None,
        search: str | None,
    ):
        filters = [ProfitLine.owner_user_id == self.owner_user_id]
        if start_date:
            filters.append(ProfitLine.event_at >= start_date)
        if end_date:
            filters.append(ProfitLine.event_at <= end_date)
        if business_type and business_type != "全部":
            filters.append(ProfitLine.business_type == business_type)
        if event_type and event_type != "全部":
            filters.append(ProfitLine.event_type == event_type)
        if search and search.strip():
            like = f"%{search.strip()}%"
            filters.append(
                or_(
                    ProfitLine.source_order_no.ilike(like),
                    ProfitLine.related_stock_out_order_no.ilike(like),
                    ProfitLine.frame_number.ilike(like),
                    ProfitLine.vehicle_name.ilike(like),
                    ProfitLine.brand.ilike(like),
                    ProfitLine.customer_name.ilike(like),
                )
            )
        return filters

    def _serialize_line(self, line: ProfitLine) -> ProfitLineOut:
        out = ProfitLineOut.model_validate(line)
        out.gross_margin = None if out.sale_amount == 0 else out.gross_profit / out.sale_amount
        return out
