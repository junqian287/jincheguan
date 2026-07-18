from datetime import datetime

from sqlalchemy import func, literal, or_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.domain.user import User
from app.modules.procurement.contracts.documents import (
    PurchaseDocumentListResponse,
    PurchaseDocumentRowOut,
)
from app.modules.procurement.domain.purchase_exchange import PurchaseExchangeOrder
from app.modules.procurement.domain.purchase_order import PurchaseOrder
from app.modules.procurement.domain.purchase_return import PurchaseReturnOrder
from app.modules.procurement.domain.stock_in import StockInOrder
from app.shared.security.permissions import has_permission

PURCHASE_DOCUMENT_KINDS = {
    "purchase_order",
    "stock_in",
    "purchase_return",
    "purchase_exchange",
}


class PurchaseDocumentService:
    def __init__(self, db: AsyncSession, current_user: User):
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id
        self.can_manage_purchase = has_permission(current_user.permissions, "purchase.manage")
        self.can_view_cost = has_permission(current_user.permissions, "cost.view")

    async def list_documents(
        self,
        *,
        kind: str | None = None,
        status: str | None = None,
        counterparty_name: str | None = None,
        search: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> PurchaseDocumentListResponse:
        selected_kinds = self._selected_kinds(kind)
        selects = []
        if "purchase_order" in selected_kinds:
            selects.append(
                self._purchase_order_select(
                    status=status,
                    counterparty_name=counterparty_name,
                    search=search,
                    start_date=start_date,
                    end_date=end_date,
                )
            )
        if "stock_in" in selected_kinds:
            selects.append(
                self._stock_in_select(
                    status=status,
                    counterparty_name=counterparty_name,
                    search=search,
                    start_date=start_date,
                    end_date=end_date,
                )
            )
        if "purchase_return" in selected_kinds:
            selects.append(
                self._purchase_return_select(
                    status=status,
                    counterparty_name=counterparty_name,
                    search=search,
                    start_date=start_date,
                    end_date=end_date,
                )
            )
        if "purchase_exchange" in selected_kinds:
            selects.append(
                self._purchase_exchange_select(
                    status=status,
                    counterparty_name=counterparty_name,
                    search=search,
                    start_date=start_date,
                    end_date=end_date,
                )
            )
        if not selects:
            return PurchaseDocumentListResponse(total=0, items=[])

        documents = union_all(*selects).subquery("purchase_documents")
        total_result = await self.db.execute(select(func.count()).select_from(documents))
        total = int(total_result.scalar_one() or 0)
        rows_result = await self.db.execute(
            select(documents)
            .order_by(documents.c.business_at.desc(), documents.c.order_no.desc())
            .offset(skip)
            .limit(limit)
        )
        return PurchaseDocumentListResponse(
            total=total,
            items=[PurchaseDocumentRowOut(**row._mapping) for row in rows_result.all()],
        )

    def _selected_kinds(self, kind: str | None) -> set[str]:
        allowed_kinds = set(PURCHASE_DOCUMENT_KINDS) if self.can_manage_purchase else {"stock_in"}
        if not kind or kind == "全部" or kind == "all":
            return allowed_kinds
        if kind not in PURCHASE_DOCUMENT_KINDS:
            return set()
        return {kind} if kind in allowed_kinds else set()

    def _base_select(
        self,
        *,
        model,
        document_kind: str,
        document_type_label: str,
        counterparty_column,
        total_items_column,
        total_quantity_column,
        amount_column,
        business_at_column,
        source_order_no_column=None,
    ):
        source_order_no = source_order_no_column if source_order_no_column is not None else literal(None)
        visible_amount_column = amount_column if self.can_view_cost else literal(None)
        return select(
            model.id.label("id"),
            literal(document_kind).label("document_kind"),
            literal(document_type_label).label("document_type_label"),
            model.order_no.label("order_no"),
            counterparty_column.label("counterparty_name"),
            total_items_column.label("total_items"),
            total_quantity_column.label("total_quantity"),
            visible_amount_column.label("amount"),
            model.status.label("status"),
            business_at_column.label("business_at"),
            literal(None).label("business_type"),
            source_order_no.label("source_order_no"),
        ).where(model.owner_user_id == self.owner_user_id)

    def _apply_common_filters(
        self,
        stmt,
        *,
        model,
        counterparty_column,
        business_at_column,
        status: str | None,
        counterparty_name: str | None,
        search: str | None,
        start_date: datetime | None,
        end_date: datetime | None,
    ):
        if status and status != "全部":
            stmt = stmt.where(model.status == status)
        if counterparty_name and counterparty_name != "全部":
            stmt = stmt.where(counterparty_column == counterparty_name)
        if search and search.strip():
            like = f"%{search.strip()}%"
            stmt = stmt.where(or_(model.order_no.ilike(like), counterparty_column.ilike(like)))
        if start_date:
            stmt = stmt.where(business_at_column >= start_date)
        if end_date:
            stmt = stmt.where(business_at_column <= end_date)
        return stmt

    def _purchase_order_select(self, **filters):
        business_at = func.coalesce(PurchaseOrder.confirmed_at, PurchaseOrder.ordered_at)
        stmt = self._base_select(
            model=PurchaseOrder,
            document_kind="purchase_order",
            document_type_label="采购下单",
            counterparty_column=PurchaseOrder.supplier_name,
            total_items_column=PurchaseOrder.total_vehicle_types,
            total_quantity_column=PurchaseOrder.total_quantity,
            amount_column=PurchaseOrder.total_amount,
            business_at_column=business_at,
        )
        return self._apply_common_filters(
            stmt,
            model=PurchaseOrder,
            counterparty_column=PurchaseOrder.supplier_name,
            business_at_column=business_at,
            **filters,
        )

    def _stock_in_select(self, **filters):
        business_at = func.coalesce(StockInOrder.confirmed_at, StockInOrder.inbound_at)
        stmt = self._base_select(
            model=StockInOrder,
            document_kind="stock_in",
            document_type_label="采购入库",
            counterparty_column=StockInOrder.supplier_name,
            total_items_column=StockInOrder.total_vehicle_types,
            total_quantity_column=StockInOrder.total_quantity,
            amount_column=StockInOrder.total_amount,
            business_at_column=business_at,
        )
        return self._apply_common_filters(
            stmt,
            model=StockInOrder,
            counterparty_column=StockInOrder.supplier_name,
            business_at_column=business_at,
            **filters,
        )

    def _purchase_return_select(self, **filters):
        business_at = func.coalesce(PurchaseReturnOrder.confirmed_at, PurchaseReturnOrder.return_at)
        stmt = self._base_select(
            model=PurchaseReturnOrder,
            document_kind="purchase_return",
            document_type_label="采购退货",
            counterparty_column=PurchaseReturnOrder.supplier_name,
            total_items_column=PurchaseReturnOrder.total_vehicle_types,
            total_quantity_column=PurchaseReturnOrder.total_quantity,
            amount_column=PurchaseReturnOrder.total_amount,
            business_at_column=business_at,
        )
        return self._apply_common_filters(
            stmt,
            model=PurchaseReturnOrder,
            counterparty_column=PurchaseReturnOrder.supplier_name,
            business_at_column=business_at,
            **filters,
        )

    def _purchase_exchange_select(self, **filters):
        business_at = func.coalesce(PurchaseExchangeOrder.confirmed_at, PurchaseExchangeOrder.exchange_at)
        stmt = self._base_select(
            model=PurchaseExchangeOrder,
            document_kind="purchase_exchange",
            document_type_label="采购换货",
            counterparty_column=PurchaseExchangeOrder.supplier_name,
            total_items_column=PurchaseExchangeOrder.total_items,
            total_quantity_column=PurchaseExchangeOrder.total_quantity,
            amount_column=PurchaseExchangeOrder.total_difference_amount,
            business_at_column=business_at,
        )
        return self._apply_common_filters(
            stmt,
            model=PurchaseExchangeOrder,
            counterparty_column=PurchaseExchangeOrder.supplier_name,
            business_at_column=business_at,
            **filters,
        )
