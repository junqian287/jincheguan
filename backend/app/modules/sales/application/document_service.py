from datetime import datetime

from sqlalchemy import func, literal, or_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.domain.user import User
from app.modules.sales.contracts.documents import SalesDocumentListResponse, SalesDocumentRowOut
from app.modules.sales.domain.sales_exchange import SalesExchangeOrder
from app.modules.sales.domain.sales_return import SalesReturnOrder
from app.modules.sales.domain.stock_out import StockOutOrder

SALES_DOCUMENT_KINDS = {"stock_out", "sales_return", "sales_exchange"}


class SalesDocumentService:
    def __init__(self, db: AsyncSession, current_user: User):
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def list_documents(
        self,
        *,
        business_type: str,
        kind: str | None = None,
        status: str | None = None,
        counterparty_name: str | None = None,
        search: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> SalesDocumentListResponse:
        selected_kinds = self._selected_kinds(kind)
        selects = []
        if "stock_out" in selected_kinds:
            selects.append(
                self._stock_out_select(
                    business_type=business_type,
                    status=status,
                    counterparty_name=counterparty_name,
                    search=search,
                    start_date=start_date,
                    end_date=end_date,
                )
            )
        if "sales_return" in selected_kinds:
            selects.append(
                self._sales_return_select(
                    business_type=business_type,
                    status=status,
                    counterparty_name=counterparty_name,
                    search=search,
                    start_date=start_date,
                    end_date=end_date,
                )
            )
        if "sales_exchange" in selected_kinds:
            selects.append(
                self._sales_exchange_select(
                    business_type=business_type,
                    status=status,
                    counterparty_name=counterparty_name,
                    search=search,
                    start_date=start_date,
                    end_date=end_date,
                )
            )
        if not selects:
            return SalesDocumentListResponse(total=0, items=[])

        documents = union_all(*selects).subquery("sales_documents")
        total_result = await self.db.execute(select(func.count()).select_from(documents))
        total = int(total_result.scalar_one() or 0)
        rows_result = await self.db.execute(
            select(documents)
            .order_by(documents.c.business_at.desc(), documents.c.order_no.desc())
            .offset(skip)
            .limit(limit)
        )
        return SalesDocumentListResponse(
            total=total,
            items=[SalesDocumentRowOut(**row._mapping) for row in rows_result.all()],
        )

    def _selected_kinds(self, kind: str | None) -> set[str]:
        if not kind or kind == "全部" or kind == "all":
            return set(SALES_DOCUMENT_KINDS)
        if kind not in SALES_DOCUMENT_KINDS:
            return set()
        return {kind}

    def _type_label(self, business_type: str, suffix: str) -> str:
        return f"{'批发' if business_type == '批发' else '销售'}{suffix}"

    def _base_select(
        self,
        *,
        model,
        document_kind: str,
        document_type_label: str,
        business_type_column,
        counterparty_column,
        total_items_column,
        total_quantity_column,
        amount_column,
        business_at_column,
        source_order_no_column=None,
    ):
        source_order_no = source_order_no_column if source_order_no_column is not None else literal(None)
        return select(
            model.id.label("id"),
            literal(document_kind).label("document_kind"),
            literal(document_type_label).label("document_type_label"),
            model.order_no.label("order_no"),
            counterparty_column.label("counterparty_name"),
            total_items_column.label("total_items"),
            total_quantity_column.label("total_quantity"),
            amount_column.label("amount"),
            model.status.label("status"),
            business_at_column.label("business_at"),
            business_type_column.label("business_type"),
            source_order_no.label("source_order_no"),
        ).where(model.owner_user_id == self.owner_user_id)

    def _apply_common_filters(
        self,
        stmt,
        *,
        model,
        business_type_column,
        counterparty_column,
        business_at_column,
        source_order_no_column=None,
        business_type: str,
        status: str | None,
        counterparty_name: str | None,
        search: str | None,
        start_date: datetime | None,
        end_date: datetime | None,
    ):
        stmt = stmt.where(business_type_column == business_type)
        if status and status != "全部":
            stmt = stmt.where(model.status == status)
        if counterparty_name and counterparty_name != "全部":
            stmt = stmt.where(counterparty_column == counterparty_name)
        if search and search.strip():
            like = f"%{search.strip()}%"
            search_conditions = [model.order_no.ilike(like), counterparty_column.ilike(like)]
            if source_order_no_column is not None:
                search_conditions.append(source_order_no_column.ilike(like))
            stmt = stmt.where(or_(*search_conditions))
        if start_date:
            stmt = stmt.where(business_at_column >= start_date)
        if end_date:
            stmt = stmt.where(business_at_column <= end_date)
        return stmt

    def _stock_out_select(self, *, business_type: str, **filters):
        business_at = func.coalesce(StockOutOrder.confirmed_at, StockOutOrder.outbound_at)
        stmt = self._base_select(
            model=StockOutOrder,
            document_kind="stock_out",
            document_type_label=self._type_label(business_type, "出库"),
            business_type_column=StockOutOrder.outbound_type,
            counterparty_column=StockOutOrder.customer_name,
            total_items_column=StockOutOrder.total_vehicle_types,
            total_quantity_column=StockOutOrder.total_quantity,
            amount_column=StockOutOrder.total_amount,
            business_at_column=business_at,
        )
        return self._apply_common_filters(
            stmt,
            model=StockOutOrder,
            business_type_column=StockOutOrder.outbound_type,
            counterparty_column=StockOutOrder.customer_name,
            business_at_column=business_at,
            business_type=business_type,
            **filters,
        )

    def _sales_return_select(self, *, business_type: str, **filters):
        business_at = func.coalesce(SalesReturnOrder.confirmed_at, SalesReturnOrder.return_at)
        stmt = self._base_select(
            model=SalesReturnOrder,
            document_kind="sales_return",
            document_type_label=self._type_label(business_type, "退货"),
            business_type_column=SalesReturnOrder.business_type,
            counterparty_column=SalesReturnOrder.customer_name,
            total_items_column=SalesReturnOrder.total_vehicle_types,
            total_quantity_column=SalesReturnOrder.total_quantity,
            amount_column=SalesReturnOrder.total_amount,
            business_at_column=business_at,
            source_order_no_column=SalesReturnOrder.source_stock_out_order_no,
        )
        return self._apply_common_filters(
            stmt,
            model=SalesReturnOrder,
            business_type_column=SalesReturnOrder.business_type,
            counterparty_column=SalesReturnOrder.customer_name,
            business_at_column=business_at,
            source_order_no_column=SalesReturnOrder.source_stock_out_order_no,
            business_type=business_type,
            **filters,
        )

    def _sales_exchange_select(self, *, business_type: str, **filters):
        business_at = func.coalesce(SalesExchangeOrder.confirmed_at, SalesExchangeOrder.exchange_at)
        stmt = self._base_select(
            model=SalesExchangeOrder,
            document_kind="sales_exchange",
            document_type_label=self._type_label(business_type, "换货"),
            business_type_column=SalesExchangeOrder.business_type,
            counterparty_column=SalesExchangeOrder.customer_name,
            total_items_column=SalesExchangeOrder.total_items,
            total_quantity_column=SalesExchangeOrder.total_quantity,
            amount_column=SalesExchangeOrder.total_difference_amount,
            business_at_column=business_at,
            source_order_no_column=SalesExchangeOrder.source_stock_out_order_no,
        )
        return self._apply_common_filters(
            stmt,
            model=SalesExchangeOrder,
            business_type_column=SalesExchangeOrder.business_type,
            counterparty_column=SalesExchangeOrder.customer_name,
            business_at_column=business_at,
            source_order_no_column=SalesExchangeOrder.source_stock_out_order_no,
            business_type=business_type,
            **filters,
        )
