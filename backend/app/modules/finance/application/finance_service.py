import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import and_, case, distinct, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.web.exceptions import BadRequestError, NotFoundError
from app.modules.finance.domain.account import Account, AccountTransaction
from app.modules.partners.domain.counterparty import Counterparty
from app.modules.finance.domain.finance import FinancialRecord
from app.modules.procurement.domain.purchase_order import PurchaseOrder
from app.modules.procurement.domain.purchase_return import PurchaseReturnOrder
from app.modules.procurement.domain.purchase_exchange import PurchaseExchangeOrder
from app.modules.procurement.domain.stock_in import StockInOrder
from app.modules.sales.domain.sales_return import SalesReturnOrder
from app.modules.sales.domain.sales_exchange import SalesExchangeOrder
from app.modules.sales.domain.stock_out import StockOutOrder
from app.modules.identity.domain.user import User
from app.modules.finance.contracts.finance import (
    FinancialAccountOption,
    FinancialAgingBucketSummary,
    FinancialAgingCounterpartyItem,
    FinancialAgingOut,
    FinancialAgingSummary,
    FinancialAttachment,
    FinancialCounterpartyOption,
    FinancialMetaOut,
    FinancialRecordListResponse,
    FinancialRecordOut,
    FinancialRecordPaymentInput,
    FinancialStatementItem,
    FinancialStatementOut,
    FinancialStatementSummary,
    FinancialRecordUpsert,
    FinancialRelatedOrderOption,
    FinancialStatsOut,
)
from app.modules.admin.application.company_settings_service import CompanySettingsService
from app.modules.audit.application.audit_log_service import log_audit_event
from app.modules.finance.application.account_service import AccountService
from app.shared.db.query_utils import (
    count_rows,
    next_prefixed_number,
    paginate_scalars,
    utc_month_bounds,
)
from app.shared.storage.service import storage_service


SOURCE_RELATED_ORDER_TYPES = {
    "采购下单",
    "出库单",
    "采购退货",
    "采购换货",
    "销售退货",
    "销售换货",
}


class FinanceService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id
        self._aging_buckets = (
            ("current", "0-30 天", 0, 30),
            ("days_31_60", "31-60 天", 31, 60),
            ("days_61_90", "61-90 天", 61, 90),
            ("days_91_plus", "90+ 天", 91, None),
        )

    async def list_records(
        self,
        entry_type: str | None = None,
        category: str | None = None,
        status: str | None = None,
        counterparty_name: str | None = None,
        search: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> FinancialRecordListResponse:
        base_stmt = select(FinancialRecord).where(FinancialRecord.owner_user_id == self.owner_user_id).order_by(
            FinancialRecord.occurred_at.desc(), FinancialRecord.created_at.desc()
        )
        if entry_type and entry_type != "全部":
            base_stmt = base_stmt.where(FinancialRecord.entry_type == entry_type)
        if category and category != "全部":
            base_stmt = base_stmt.where(FinancialRecord.category == category)
        if status and status != "全部":
            base_stmt = base_stmt.where(FinancialRecord.status == status)
        if counterparty_name and counterparty_name != "全部":
            base_stmt = base_stmt.where(FinancialRecord.counterparty_name == counterparty_name)
        if search:
            like = f"%{search.strip()}%"
            base_stmt = base_stmt.where(
                or_(
                    FinancialRecord.record_no.ilike(like),
                    FinancialRecord.counterparty_name.ilike(like),
                    FinancialRecord.related_order_no.ilike(like),
                    FinancialRecord.remark.ilike(like),
                    FinancialRecord.account_name.ilike(like),
                )
            )
        if start_date:
            base_stmt = base_stmt.where(FinancialRecord.occurred_at >= start_date)
        if end_date:
            base_stmt = base_stmt.where(FinancialRecord.occurred_at <= end_date)

        total = await count_rows(self.db, base_stmt)
        items = await paginate_scalars(self.db, base_stmt, skip=skip, limit=limit)
        return FinancialRecordListResponse(
            total=total, items=[self._serialize_record(item) for item in items]
        )

    async def get_record(self, record_id: uuid.UUID) -> FinancialRecordOut:
        return self._serialize_record(await self._get_or_404(record_id))

    async def create_record(self, data: FinancialRecordUpsert) -> FinancialRecordOut:
        payload = await self._build_payload(data)
        item = FinancialRecord(record_no=await self._generate_record_no(), **payload)
        item.owner_user_id = self.owner_user_id
        self.db.add(item)
        await self.db.flush()
        await self._sync_account_transaction(item)
        await self.db.refresh(item)
        out = self._serialize_record(item)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create",
            resource_type="financial_record",
            resource_id=item.id,
            resource_no=item.record_no,
            resource_name=item.counterparty_name,
            summary=f"创建经营收支 {item.record_no}",
            detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
        )
        return out

    async def update_record(self, record_id: uuid.UUID, data: FinancialRecordUpsert) -> FinancialRecordOut:
        item = await self._get_or_404(record_id)
        before = self._serialize_record(item).model_dump(mode="json")
        self._ensure_editable_linked_fields(item, data)
        payload = await self._build_payload(data, existing_item=item)
        self._ensure_settlement_amount_within_reference(item, Decimal(str(payload["amount"])))
        if item.reference_amount is not None and payload["reference_amount"] is None:
            payload["reference_amount"] = item.reference_amount
        for field, value in payload.items():
            setattr(item, field, value)
        await self.db.flush()
        await self._sync_account_transaction(item)
        await self.db.refresh(item)
        out = self._serialize_record(item)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update",
            resource_type="financial_record",
            resource_id=item.id,
            resource_no=item.record_no,
            resource_name=item.counterparty_name,
            summary=f"更新经营收支 {item.record_no}",
            detail={
                "changes": data.model_dump(mode="json"),
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def pay_record(self, record_id: uuid.UUID, data: FinancialRecordPaymentInput) -> FinancialRecordOut:
        item = await self._get_or_404(record_id)
        before = self._serialize_record(item).model_dump(mode="json")
        action_label = "收款" if item.entry_type == "收入" else "付款"

        payment_method = self._normalize_optional_text(data.payment_method)
        if not payment_method:
            raise BadRequestError("请选择支付方式")
        _, _, payment_methods = await self._company_settings_service().get_finance_options()
        if payment_method not in payment_methods:
            raise BadRequestError("支付方式不合法")

        base_amount = Decimal(str(item.reference_amount if item.reference_amount is not None else item.amount))
        actual_amount = Decimal(str(data.amount))
        if actual_amount < 0:
            raise BadRequestError("付款金额不能小于 0")
        if (
            item.related_order_type in SOURCE_RELATED_ORDER_TYPES
            and item.reference_amount is not None
            and actual_amount > base_amount
        ):
            raise BadRequestError("结算金额不能大于源单据金额")

        if data.account_id is not None:
            account_id, account_name = await self._account_service().validate_account(data.account_id)
            item.account_id = account_id
            item.account_name = account_name

        item.amount = actual_amount
        item.payment_method = payment_method
        item.status = "已结清" if actual_amount >= base_amount else "未结清"
        if data.attachments is not None:
            item.attachments = self._normalize_attachment_payload(data.attachments)
        await self.db.flush()
        await self._sync_account_transaction(item)
        await self.db.refresh(item)
        out = self._serialize_record(item)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="pay",
            resource_type="financial_record",
            resource_id=item.id,
            resource_no=item.record_no,
            resource_name=item.counterparty_name,
            summary=f"登记{action_label} {item.record_no}",
            detail={
                "request": data.model_dump(mode="json"),
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def delete_record(self, record_id: uuid.UUID) -> None:
        item = await self._get_or_404(record_id)
        if item.related_order_type in SOURCE_RELATED_ORDER_TYPES and item.related_order_id is not None:
            raise BadRequestError("源单据生成的财务记录不能直接删除，请通过对应业务单据或结算动作处理")
        snapshot = self._serialize_record(item).model_dump(mode="json")
        result = await self.db.execute(
            select(AccountTransaction).where(
                AccountTransaction.owner_user_id == self.owner_user_id,
                AccountTransaction.source_type == "经营收支",
                AccountTransaction.source_id == item.id,
            )
        )
        transaction = result.scalar_one_or_none()
        account_id = transaction.account_id if transaction is not None else None
        if transaction is not None:
            await self.db.delete(transaction)
            await self.db.flush()
            if account_id is not None:
                await self._account_service()._rebalance_account(account_id)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="delete",
            resource_type="financial_record",
            resource_id=item.id,
            resource_no=item.record_no,
            resource_name=item.counterparty_name,
            summary=f"删除经营收支 {item.record_no}",
            detail={"before": snapshot},
        )
        await self.db.delete(item)
        await self.db.flush()

    async def get_statement(
        self,
        *,
        counterparty_name: str,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> FinancialStatementOut:
        normalized_counterparty_name = self._normalize_optional_text(counterparty_name)
        if not normalized_counterparty_name:
            raise BadRequestError("请先选择往来单位")
        if start_date and end_date and start_date > end_date:
            raise BadRequestError("开始时间不能晚于结束时间")

        base_stmt = select(FinancialRecord).where(
            FinancialRecord.owner_user_id == self.owner_user_id,
            FinancialRecord.counterparty_name == normalized_counterparty_name,
            FinancialRecord.reversal_status != "已冲销",
        )

        item_stmt = base_stmt.order_by(
            FinancialRecord.occurred_at.asc(),
            FinancialRecord.created_at.asc(),
        )
        if start_date:
            item_stmt = item_stmt.where(FinancialRecord.occurred_at >= start_date)
        if end_date:
            item_stmt = item_stmt.where(FinancialRecord.occurred_at <= end_date)

        opening_stmt = base_stmt
        if start_date:
            opening_stmt = opening_stmt.where(FinancialRecord.occurred_at < start_date)
        else:
            opening_stmt = opening_stmt.where(False)

        item_result = await self.db.execute(item_stmt)
        opening_result = await self.db.execute(opening_stmt)
        items = list(item_result.scalars().all())
        opening_items = list(opening_result.scalars().all())

        opening_balance = sum((self._get_signed_unsettled_amount(item) for item in opening_items), Decimal("0"))
        period_income = sum(
            (Decimal(str(item.amount)) for item in items if item.entry_type == "收入"),
            Decimal("0"),
        )
        period_expense = sum(
            (Decimal(str(item.amount)) for item in items if item.entry_type == "支出"),
            Decimal("0"),
        )
        unsettled_income = sum(
            (
                self._get_unsettled_amount(item)
                for item in items
                if item.entry_type == "收入" and item.status == "未结清"
            ),
            Decimal("0"),
        )
        unsettled_expense = sum(
            (
                self._get_unsettled_amount(item)
                for item in items
                if item.entry_type == "支出" and item.status == "未结清"
            ),
            Decimal("0"),
        )
        unsettled_balance = unsettled_income - unsettled_expense

        return FinancialStatementOut(
            company_name=(
                self.current_user.company_name
                or self.current_user.real_name
                or "经营主体"
            ),
            counterparty_name=normalized_counterparty_name,
            start_date=start_date,
            end_date=end_date,
            generated_at=datetime.now(timezone.utc),
            summary=FinancialStatementSummary(
                opening_balance=self._quantize_decimal(opening_balance),
                period_income=self._quantize_decimal(period_income),
                period_expense=self._quantize_decimal(period_expense),
                period_net=self._quantize_decimal(period_income - period_expense),
                unsettled_income=self._quantize_decimal(unsettled_income),
                unsettled_expense=self._quantize_decimal(unsettled_expense),
                unsettled_balance=self._quantize_decimal(unsettled_balance),
                closing_balance=self._quantize_decimal(opening_balance + unsettled_balance),
                record_count=len(items),
            ),
            items=[
                FinancialStatementItem(
                    id=item.id,
                    record_no=item.record_no,
                    occurred_at=item.occurred_at,
                    entry_type=item.entry_type,
                    category=item.category,
                    amount=self._quantize_decimal(Decimal(str(item.amount))),
                    unsettled_amount=self._quantize_decimal(self._get_unsettled_amount(item)),
                    status=item.status,
                    account_name=item.account_name,
                    payment_method=item.payment_method,
                    related_order_type=item.related_order_type,
                    related_order_no=item.related_order_no,
                    reversal_status=item.reversal_status,
                    reversal_of_record_id=item.reversal_of_record_id,
                    reversed_by_record_id=item.reversed_by_record_id,
                    reversed_at=item.reversed_at,
                    remark=item.remark,
                    attachment_count=len(item.attachments or []),
                )
                for item in items
            ],
        )

    async def get_aging(
        self,
        *,
        entry_type: str = "全部",
        counterparty_name: str | None = None,
        as_of_date: datetime | None = None,
    ) -> FinancialAgingOut:
        if entry_type not in {"全部", "收入", "支出"}:
            raise BadRequestError("账龄方向不合法")

        normalized_counterparty_name = self._normalize_optional_text(counterparty_name)
        cutoff = self._as_utc(as_of_date or datetime.now(timezone.utc))

        stmt = (
            select(FinancialRecord)
            .where(
                FinancialRecord.owner_user_id == self.owner_user_id,
                FinancialRecord.status == "未结清",
                FinancialRecord.reversal_status != "已冲销",
                FinancialRecord.occurred_at <= cutoff,
            )
            .order_by(FinancialRecord.occurred_at.asc(), FinancialRecord.created_at.asc())
        )
        if entry_type != "全部":
            stmt = stmt.where(FinancialRecord.entry_type == entry_type)
        if normalized_counterparty_name:
            stmt = stmt.where(FinancialRecord.counterparty_name == normalized_counterparty_name)

        result = await self.db.execute(stmt)
        records = list(result.scalars().all())

        bucket_totals = {key: Decimal("0") for key, _, _, _ in self._aging_buckets}
        grouped: dict[tuple[str, str], dict[str, object]] = {}
        distinct_counterparties: set[str] = set()
        total_amount = Decimal("0")
        total_records = 0
        max_aging_days = 0

        for item in records:
            unsettled_amount = self._get_unsettled_amount(item)
            if unsettled_amount <= 0:
                continue

            occurred_at = self._as_utc(item.occurred_at)
            aging_days = max(0, (cutoff.date() - occurred_at.date()).days)
            bucket_key = self._resolve_aging_bucket_key(aging_days)
            display_counterparty_name = item.counterparty_name or "未设置往来单位"
            group_key = (display_counterparty_name, item.entry_type)

            if group_key not in grouped:
                grouped[group_key] = {
                    "counterparty_name": display_counterparty_name,
                    "entry_type": item.entry_type,
                    "current": Decimal("0"),
                    "days_31_60": Decimal("0"),
                    "days_61_90": Decimal("0"),
                    "days_91_plus": Decimal("0"),
                    "total_amount": Decimal("0"),
                    "record_count": 0,
                    "oldest_days": 0,
                    "latest_occurred_at": None,
                }

            group = grouped[group_key]
            group[bucket_key] = Decimal(str(group[bucket_key])) + unsettled_amount
            group["total_amount"] = Decimal(str(group["total_amount"])) + unsettled_amount
            group["record_count"] = int(group["record_count"]) + 1
            group["oldest_days"] = max(int(group["oldest_days"]), aging_days)

            latest_occurred_at = group["latest_occurred_at"]
            if latest_occurred_at is None or occurred_at > latest_occurred_at:
                group["latest_occurred_at"] = occurred_at

            bucket_totals[bucket_key] += unsettled_amount
            distinct_counterparties.add(display_counterparty_name)
            total_amount += unsettled_amount
            total_records += 1
            max_aging_days = max(max_aging_days, aging_days)

        items = [
            FinancialAgingCounterpartyItem(
                counterparty_name=str(group["counterparty_name"]),
                entry_type=str(group["entry_type"]),
                current_amount=self._quantize_decimal(Decimal(str(group["current"]))),
                days_31_60_amount=self._quantize_decimal(Decimal(str(group["days_31_60"]))),
                days_61_90_amount=self._quantize_decimal(Decimal(str(group["days_61_90"]))),
                days_91_plus_amount=self._quantize_decimal(Decimal(str(group["days_91_plus"]))),
                total_amount=self._quantize_decimal(Decimal(str(group["total_amount"]))),
                record_count=int(group["record_count"]),
                oldest_days=int(group["oldest_days"]),
                latest_occurred_at=group["latest_occurred_at"],
            )
            for group in grouped.values()
        ]
        items.sort(
            key=lambda item: (
                Decimal(str(item.total_amount)),
                item.oldest_days,
                item.counterparty_name,
                item.entry_type,
            ),
            reverse=True,
        )

        return FinancialAgingOut(
            company_name=self.current_user.company_name or self.current_user.real_name or "经营主体",
            entry_type=entry_type,
            counterparty_name=normalized_counterparty_name,
            as_of_date=cutoff,
            generated_at=datetime.now(timezone.utc),
            summary=FinancialAgingSummary(
                total_amount=self._quantize_decimal(total_amount),
                total_counterparties=len(distinct_counterparties),
                total_records=total_records,
                max_aging_days=max_aging_days,
            ),
            buckets=[
                FinancialAgingBucketSummary(
                    key=key,
                    label=label,
                    total_amount=self._quantize_decimal(bucket_totals[key]),
                )
                for key, label, _, _ in self._aging_buckets
            ],
            items=items,
        )

    async def get_stats(self) -> FinancialStatsOut:
        month_start, next_month_start = utc_month_bounds()
        month_window = and_(
            FinancialRecord.occurred_at >= month_start,
            FinancialRecord.occurred_at < next_month_start,
        )
        unsettled_base_amount = case(
            (
                and_(
                    FinancialRecord.related_order_type.in_(SOURCE_RELATED_ORDER_TYPES),
                    FinancialRecord.reference_amount.is_not(None),
                    FinancialRecord.reference_amount > FinancialRecord.amount,
                ),
                FinancialRecord.reference_amount - FinancialRecord.amount,
            ),
            (
                and_(
                    FinancialRecord.related_order_type.in_(SOURCE_RELATED_ORDER_TYPES),
                    FinancialRecord.reference_amount.is_not(None),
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
                            (
                                and_(month_window, FinancialRecord.entry_type == "收入"),
                                FinancialRecord.amount,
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
                                and_(month_window, FinancialRecord.entry_type == "支出"),
                                FinancialRecord.amount,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (FinancialRecord.status == "未结清", unsettled_base_amount),
                            else_=0,
                        )
                    ),
                    0,
                ),
            ).where(
                FinancialRecord.owner_user_id == self.owner_user_id,
                FinancialRecord.reversal_status != "已冲销",
            )
        )
        month_income, month_expense, unsettled_amount = result.one()

        return FinancialStatsOut(
            month_income=Decimal(str(month_income or 0)),
            month_expense=Decimal(str(month_expense or 0)),
            month_net=Decimal(str((month_income or 0) - (month_expense or 0))),
            unsettled_amount=Decimal(str(unsettled_amount or 0)).quantize(Decimal("0.01")),
        )

    async def get_meta(self) -> FinancialMetaOut:
        account_result = await self.db.execute(
            select(Account)
            .where(Account.owner_user_id == self.owner_user_id, Account.status == "启用")
            .order_by(Account.name)
        )
        counterparty_result = await self.db.execute(
            select(Counterparty)
            .where(Counterparty.owner_user_id == self.owner_user_id, Counterparty.status == "启用")
            .order_by(Counterparty.name)
        )
        handler_result = await self.db.execute(
            select(distinct(FinancialRecord.handler_name))
            .where(
                FinancialRecord.owner_user_id == self.owner_user_id,
                FinancialRecord.handler_name.is_not(None),
            )
            .order_by(FinancialRecord.handler_name)
        )

        accounts = [
            FinancialAccountOption(
                id=item.id, name=item.name, account_type=item.account_type, balance=item.balance
            )
            for item in account_result.scalars().all()
        ]
        counterparties = [
            FinancialCounterpartyOption(id=item.id, name=item.name, roles=item.roles or [])
            for item in counterparty_result.scalars().all()
        ]

        income_categories, expense_categories, payment_methods = (
            await self._company_settings_service().get_finance_options()
        )

        return FinancialMetaOut(
            accounts=accounts,
            counterparties=counterparties,
            handlers=[item for item in handler_result.scalars().all() if item],
            income_categories=income_categories,
            expense_categories=expense_categories,
            payment_methods=payment_methods,
            statuses=["已结清", "未结清"],
            related_order_options=[],
        )

    async def list_related_order_options(
        self,
        *,
        related_order_type: str,
        search: str | None = None,
        limit: int = 50,
    ) -> list[FinancialRelatedOrderOption]:
        normalized_search = self._normalize_optional_text(search)

        if related_order_type == "入库单":
            stmt = (
                select(StockInOrder)
                .where(
                    StockInOrder.owner_user_id == self.owner_user_id,
                    StockInOrder.status == "已入库",
                )
                .order_by(StockInOrder.inbound_at.desc(), StockInOrder.created_at.desc())
                .limit(limit)
            )
            if normalized_search:
                like = f"%{normalized_search}%"
                stmt = stmt.where(
                    or_(
                        StockInOrder.order_no.ilike(like),
                        StockInOrder.supplier_name.ilike(like),
                    )
                )
            result = await self.db.execute(stmt)
            return [
                FinancialRelatedOrderOption(
                    id=item.id,
                    related_order_type="入库单",
                    order_no=item.order_no,
                    counterparty_name=item.supplier_name,
                    amount=item.total_amount,
                    occurred_at=item.inbound_at,
                )
                for item in result.scalars().all()
            ]

        if related_order_type == "出库单":
            stmt = (
                select(StockOutOrder)
                .where(
                    StockOutOrder.owner_user_id == self.owner_user_id,
                    StockOutOrder.status == "已出库",
                )
                .order_by(StockOutOrder.outbound_at.desc(), StockOutOrder.created_at.desc())
                .limit(limit)
            )
            if normalized_search:
                like = f"%{normalized_search}%"
                stmt = stmt.where(
                    or_(
                        StockOutOrder.order_no.ilike(like),
                        StockOutOrder.customer_name.ilike(like),
                    )
                )
            result = await self.db.execute(stmt)
            return [
                FinancialRelatedOrderOption(
                    id=item.id,
                    related_order_type="出库单",
                    order_no=item.order_no,
                    counterparty_name=item.customer_name,
                    amount=item.total_amount,
                    occurred_at=item.outbound_at,
                )
                for item in result.scalars().all()
            ]

        if related_order_type == "采购下单":
            stmt = (
                select(PurchaseOrder)
                .where(
                    PurchaseOrder.owner_user_id == self.owner_user_id,
                    PurchaseOrder.status == "已下单",
                )
                .order_by(PurchaseOrder.ordered_at.desc(), PurchaseOrder.created_at.desc())
                .limit(limit)
            )
            if normalized_search:
                like = f"%{normalized_search}%"
                stmt = stmt.where(
                    or_(
                        PurchaseOrder.order_no.ilike(like),
                        PurchaseOrder.supplier_name.ilike(like),
                    )
                )
            result = await self.db.execute(stmt)
            return [
                FinancialRelatedOrderOption(
                    id=item.id,
                    related_order_type="采购下单",
                    order_no=item.order_no,
                    counterparty_name=item.supplier_name,
                    amount=item.total_amount,
                    occurred_at=item.ordered_at,
                )
                for item in result.scalars().all()
            ]

        if related_order_type == "采购退货":
            stmt = (
                select(PurchaseReturnOrder)
                .where(
                    PurchaseReturnOrder.owner_user_id == self.owner_user_id,
                    PurchaseReturnOrder.status == "已退货",
                )
                .order_by(PurchaseReturnOrder.return_at.desc(), PurchaseReturnOrder.created_at.desc())
                .limit(limit)
            )
            if normalized_search:
                like = f"%{normalized_search}%"
                stmt = stmt.where(
                    or_(
                        PurchaseReturnOrder.order_no.ilike(like),
                        PurchaseReturnOrder.supplier_name.ilike(like),
                    )
                )
            result = await self.db.execute(stmt)
            return [
                FinancialRelatedOrderOption(
                    id=item.id,
                    related_order_type="采购退货",
                    order_no=item.order_no,
                    counterparty_name=item.supplier_name,
                    amount=item.total_amount,
                    occurred_at=item.return_at,
                )
                for item in result.scalars().all()
            ]

        if related_order_type == "采购换货":
            stmt = (
                select(PurchaseExchangeOrder)
                .where(
                    PurchaseExchangeOrder.owner_user_id == self.owner_user_id,
                    PurchaseExchangeOrder.status == "已完成",
                )
                .order_by(PurchaseExchangeOrder.exchange_at.desc(), PurchaseExchangeOrder.created_at.desc())
                .limit(limit)
            )
            if normalized_search:
                like = f"%{normalized_search}%"
                stmt = stmt.where(
                    or_(
                        PurchaseExchangeOrder.order_no.ilike(like),
                        PurchaseExchangeOrder.supplier_name.ilike(like),
                    )
                )
            result = await self.db.execute(stmt)
            return [
                FinancialRelatedOrderOption(
                    id=item.id,
                    related_order_type="采购换货",
                    order_no=item.order_no,
                    counterparty_name=item.supplier_name,
                    amount=abs(Decimal(str(item.total_difference_amount or 0))),
                    occurred_at=item.exchange_at,
                )
                for item in result.scalars().all()
            ]

        if related_order_type == "销售退货":
            stmt = (
                select(SalesReturnOrder)
                .where(
                    SalesReturnOrder.owner_user_id == self.owner_user_id,
                    SalesReturnOrder.status == "已退货",
                )
                .order_by(SalesReturnOrder.return_at.desc(), SalesReturnOrder.created_at.desc())
                .limit(limit)
            )
            if normalized_search:
                like = f"%{normalized_search}%"
                stmt = stmt.where(
                    or_(
                        SalesReturnOrder.order_no.ilike(like),
                        SalesReturnOrder.customer_name.ilike(like),
                    )
                )
            result = await self.db.execute(stmt)
            return [
                FinancialRelatedOrderOption(
                    id=item.id,
                    related_order_type="销售退货",
                    order_no=item.order_no,
                    counterparty_name=item.customer_name,
                    amount=item.total_amount,
                    occurred_at=item.return_at,
                )
                for item in result.scalars().all()
            ]

        if related_order_type == "销售换货":
            stmt = (
                select(SalesExchangeOrder)
                .where(
                    SalesExchangeOrder.owner_user_id == self.owner_user_id,
                    SalesExchangeOrder.status == "已完成",
                )
                .order_by(SalesExchangeOrder.exchange_at.desc(), SalesExchangeOrder.created_at.desc())
                .limit(limit)
            )
            if normalized_search:
                like = f"%{normalized_search}%"
                stmt = stmt.where(
                    or_(
                        SalesExchangeOrder.order_no.ilike(like),
                        SalesExchangeOrder.customer_name.ilike(like),
                    )
                )
            result = await self.db.execute(stmt)
            return [
                FinancialRelatedOrderOption(
                    id=item.id,
                    related_order_type="销售换货",
                    order_no=item.order_no,
                    counterparty_name=item.customer_name,
                    amount=abs(Decimal(str(item.total_difference_amount or 0))),
                    occurred_at=item.exchange_at,
                )
                for item in result.scalars().all()
            ]

        if related_order_type == "无":
            return []

        raise BadRequestError("关联单据类型不合法")

    async def reverse_source_records(
        self,
        *,
        related_order_type: str,
        related_order_id: uuid.UUID,
        occurred_at: datetime | None,
        handler_name: str | None,
        reason: str,
    ) -> None:
        result = await self.db.execute(
            select(FinancialRecord)
            .where(
                FinancialRecord.owner_user_id == self.owner_user_id,
                FinancialRecord.related_order_type == related_order_type,
                FinancialRecord.related_order_id == related_order_id,
                FinancialRecord.reversal_status == "正常",
                FinancialRecord.reversal_of_record_id.is_(None),
            )
            .with_for_update()
        )
        records = list(result.scalars().all())
        reversed_at = datetime.now(timezone.utc)
        for record in records:
            settled_amount = Decimal(str(record.amount or 0))
            record.reversal_status = "已冲销"
            record.reversed_at = reversed_at
            if settled_amount <= 0:
                continue

            reversal = FinancialRecord(
                owner_user_id=self.owner_user_id,
                record_no=await self._generate_record_no(),
                entry_type=self._opposite_entry_type(record.entry_type),
                category=self._reversal_category(record.entry_type),
                amount=Decimal("0"),
                reference_amount=settled_amount,
                occurred_at=occurred_at or reversed_at,
                counterparty_id=record.counterparty_id,
                counterparty_name=record.counterparty_name,
                handler_name=handler_name or record.handler_name,
                payment_method=None,
                status="未结清",
                related_order_type=record.related_order_type,
                related_order_id=record.related_order_id,
                related_order_no=record.related_order_no,
                reversal_status="冲销记录",
                reversal_of_record_id=record.id,
                remark=f"冲销 {record.record_no}: {reason}",
            )
            self.db.add(reversal)
            await self.db.flush()
            record.reversed_by_record_id = reversal.id

    async def _build_payload(
        self,
        data: FinancialRecordUpsert,
        *,
        existing_item: FinancialRecord | None = None,
    ) -> dict:
        category = data.category.strip()
        if not category:
            raise BadRequestError("收支分类不能为空")

        income_categories, expense_categories, payment_methods = (
            await self._company_settings_service().get_finance_options()
        )

        is_existing_source_category = (
            existing_item is not None
            and existing_item.related_order_type in SOURCE_RELATED_ORDER_TYPES
            and category == existing_item.category
        )
        if data.entry_type == "收入" and category not in income_categories and not is_existing_source_category:
            raise BadRequestError("收入分类不合法")
        if data.entry_type == "支出" and category not in expense_categories and not is_existing_source_category:
            raise BadRequestError("支出分类不合法")

        payment_method = self._normalize_optional_text(data.payment_method)
        is_existing_source_payment_method = (
            existing_item is not None
            and existing_item.related_order_type in SOURCE_RELATED_ORDER_TYPES
            and payment_method == self._normalize_optional_text(existing_item.payment_method)
        )
        if payment_method is not None and payment_method not in payment_methods and not is_existing_source_payment_method:
            raise BadRequestError("支付方式不合法")

        related_payload = await self._resolve_related_order(data.related_order_type, data.related_order_id)
        account_id, account_name = await self._account_service().validate_account(
            data.account_id, data.account_name
        )
        counterparty_id = data.counterparty_id
        counterparty_name = self._normalize_optional_text(data.counterparty_name)

        if counterparty_id is not None:
            result = await self.db.execute(
                select(Counterparty).where(
                    Counterparty.id == counterparty_id,
                    Counterparty.owner_user_id == self.owner_user_id,
                )
            )
            counterparty = result.scalar_one_or_none()
            if counterparty is None:
                raise BadRequestError("所选往来单位不存在")
            counterparty_name = counterparty.name

        if not counterparty_name:
            counterparty_name = related_payload["default_counterparty_name"]

        return {
            "entry_type": data.entry_type,
            "category": category,
            "amount": data.amount,
            "reference_amount": related_payload["default_reference_amount"],
            "occurred_at": data.occurred_at or datetime.now(timezone.utc),
            "account_id": account_id,
            "account_name": account_name,
            "counterparty_id": counterparty_id,
            "counterparty_name": counterparty_name,
            "handler_name": self._normalize_optional_text(data.handler_name),
            "payment_method": payment_method,
            "status": data.status,
            "related_order_type": related_payload["related_order_type"],
            "related_order_id": related_payload["related_order_id"],
            "related_order_no": related_payload["related_order_no"],
            "remark": self._normalize_optional_text(data.remark),
            "attachments": self._normalize_attachment_payload(data.attachments),
        }

    async def _resolve_related_order(self, related_order_type: str, related_order_id: uuid.UUID | None) -> dict:
        if related_order_type == "无":
            if related_order_id is not None:
                raise BadRequestError("未选择关联单据类型时，不能传入关联单据")
            return {
                "related_order_type": "无",
                "related_order_id": None,
                "related_order_no": None,
                "default_counterparty_name": None,
                "default_reference_amount": None,
            }

        if related_order_id is None:
            raise BadRequestError("请选择关联单据")

        if related_order_type == "入库单":
            result = await self.db.execute(
                select(StockInOrder).where(
                    StockInOrder.id == related_order_id,
                    StockInOrder.owner_user_id == self.owner_user_id,
                )
            )
            order = result.scalar_one_or_none()
            if order is None or order.status != "已入库":
                raise BadRequestError("关联入库单不存在或未确认")
            return {
                "related_order_type": "入库单",
                "related_order_id": order.id,
                "related_order_no": order.order_no,
                "default_counterparty_name": order.supplier_name,
                "default_reference_amount": None,
            }

        if related_order_type == "出库单":
            result = await self.db.execute(
                select(StockOutOrder).where(
                    StockOutOrder.id == related_order_id,
                    StockOutOrder.owner_user_id == self.owner_user_id,
                )
            )
            order = result.scalar_one_or_none()
            if order is None or order.status != "已出库":
                raise BadRequestError("关联出库单不存在或未确认")
            return {
                "related_order_type": "出库单",
                "related_order_id": order.id,
                "related_order_no": order.order_no,
                "default_counterparty_name": order.customer_name,
                "default_reference_amount": order.total_amount,
            }

        if related_order_type == "采购下单":
            result = await self.db.execute(
                select(PurchaseOrder).where(
                    PurchaseOrder.id == related_order_id,
                    PurchaseOrder.owner_user_id == self.owner_user_id,
                )
            )
            order = result.scalar_one_or_none()
            if order is None or order.status != "已下单":
                raise BadRequestError("关联采购下单不存在或未确认")
            return {
                "related_order_type": "采购下单",
                "related_order_id": order.id,
                "related_order_no": order.order_no,
                "default_counterparty_name": order.supplier_name,
                "default_reference_amount": order.total_amount,
            }

        if related_order_type == "采购退货":
            result = await self.db.execute(
                select(PurchaseReturnOrder).where(
                    PurchaseReturnOrder.id == related_order_id,
                    PurchaseReturnOrder.owner_user_id == self.owner_user_id,
                )
            )
            order = result.scalar_one_or_none()
            if order is None or order.status != "已退货":
                raise BadRequestError("关联采购退货单不存在或未确认")
            return {
                "related_order_type": "采购退货",
                "related_order_id": order.id,
                "related_order_no": order.order_no,
                "default_counterparty_name": order.supplier_name,
                "default_reference_amount": order.total_amount,
            }

        if related_order_type == "采购换货":
            result = await self.db.execute(
                select(PurchaseExchangeOrder).where(
                    PurchaseExchangeOrder.id == related_order_id,
                    PurchaseExchangeOrder.owner_user_id == self.owner_user_id,
                )
            )
            order = result.scalar_one_or_none()
            if order is None or order.status != "已完成":
                raise BadRequestError("关联采购换货单不存在或未确认")
            return {
                "related_order_type": "采购换货",
                "related_order_id": order.id,
                "related_order_no": order.order_no,
                "default_counterparty_name": order.supplier_name,
                "default_reference_amount": abs(Decimal(str(order.total_difference_amount or 0))),
            }

        if related_order_type == "销售退货":
            result = await self.db.execute(
                select(SalesReturnOrder).where(
                    SalesReturnOrder.id == related_order_id,
                    SalesReturnOrder.owner_user_id == self.owner_user_id,
                )
            )
            order = result.scalar_one_or_none()
            if order is None or order.status != "已退货":
                raise BadRequestError("关联销售退货单不存在或未确认")
            return {
                "related_order_type": "销售退货",
                "related_order_id": order.id,
                "related_order_no": order.order_no,
                "default_counterparty_name": order.customer_name,
                "default_reference_amount": order.total_amount,
            }

        if related_order_type == "销售换货":
            result = await self.db.execute(
                select(SalesExchangeOrder).where(
                    SalesExchangeOrder.id == related_order_id,
                    SalesExchangeOrder.owner_user_id == self.owner_user_id,
                )
            )
            order = result.scalar_one_or_none()
            if order is None or order.status != "已完成":
                raise BadRequestError("关联销售换货单不存在或未确认")
            return {
                "related_order_type": "销售换货",
                "related_order_id": order.id,
                "related_order_no": order.order_no,
                "default_counterparty_name": order.customer_name,
                "default_reference_amount": abs(Decimal(str(order.total_difference_amount or 0))),
            }

        raise BadRequestError("关联单据类型不合法")

    def _ensure_editable_linked_fields(self, item: FinancialRecord, data: FinancialRecordUpsert) -> None:
        if item.related_order_id is None or item.related_order_type not in SOURCE_RELATED_ORDER_TYPES:
            return

        if data.entry_type != item.entry_type:
            raise BadRequestError("源单据关联记录的收支类型不能修改")
        if data.category.strip() != item.category:
            raise BadRequestError("源单据关联记录的收支分类不能修改")
        if data.related_order_type != item.related_order_type:
            raise BadRequestError("源单据关联记录的关联单据类型不能修改")
        if data.related_order_id != item.related_order_id:
            raise BadRequestError("源单据关联记录的关联单据不能修改")
        if data.counterparty_id != item.counterparty_id:
            raise BadRequestError("源单据关联记录的往来单位不能修改")
        normalized_counterparty_name = self._normalize_optional_text(data.counterparty_name)
        if normalized_counterparty_name != item.counterparty_name:
            raise BadRequestError("源单据关联记录的往来单位不能修改")
        if self._as_utc(data.occurred_at or item.occurred_at) != self._as_utc(item.occurred_at):
            raise BadRequestError("源单据关联记录的日期绑定业务单据，不能修改")

        if Decimal(str(data.amount)) != Decimal(str(item.amount)):
            raise BadRequestError("采购下单关联记录的金额请在去付款中修改")
        if data.status != item.status:
            raise BadRequestError("采购下单关联记录的结清状态会随付款自动更新")

        normalized_payment_method = self._normalize_optional_text(data.payment_method)
        if normalized_payment_method != self._normalize_optional_text(item.payment_method):
            raise BadRequestError("采购下单关联记录的支付方式请在去付款中修改")
        if data.account_id != item.account_id:
            raise BadRequestError("采购下单关联记录的付款账户请在去付款中修改")

    def _ensure_settlement_amount_within_reference(self, item: FinancialRecord, amount: Decimal) -> None:
        if item.related_order_type not in SOURCE_RELATED_ORDER_TYPES or item.reference_amount is None:
            return
        reference_amount = Decimal(str(item.reference_amount))
        if amount > reference_amount:
            raise BadRequestError("结算金额不能大于源单据金额")

    @staticmethod
    def _get_unsettled_amount(item: FinancialRecord) -> Decimal:
        if item.reversal_status == "已冲销":
            return Decimal("0")
        if item.status != "未结清":
            return Decimal("0")
        amount = Decimal(str(item.amount))
        reference_amount = item.reference_amount
        if item.related_order_type in SOURCE_RELATED_ORDER_TYPES and reference_amount is not None:
            remaining = Decimal(str(reference_amount)) - amount
            return remaining if remaining > 0 else Decimal("0")
        return amount

    @classmethod
    def _get_signed_unsettled_amount(cls, item: FinancialRecord) -> Decimal:
        amount = cls._get_unsettled_amount(item)
        return amount if item.entry_type == "收入" else -amount

    async def _get_or_404(self, record_id: uuid.UUID) -> FinancialRecord:
        result = await self.db.execute(
            select(FinancialRecord).where(
                FinancialRecord.id == record_id,
                FinancialRecord.owner_user_id == self.owner_user_id,
            )
        )
        item = result.scalar_one_or_none()
        if item is None:
            raise NotFoundError("经营收支记录")
        return item

    async def _generate_record_no(self) -> str:
        prefix = f"JY{datetime.now(timezone.utc):%Y%m%d}"
        return await next_prefixed_number(
            self.db,
            namespace="financial_record",
            prefix=prefix,
        )

    async def _sync_account_transaction(self, item: FinancialRecord) -> None:
        await self._account_service().sync_financial_record_transaction(item)

    @staticmethod
    def _opposite_entry_type(entry_type: str) -> str:
        return "支出" if entry_type == "收入" else "收入"

    @staticmethod
    def _reversal_category(original_entry_type: str) -> str:
        return "售后费用" if original_entry_type == "收入" else "其他收入"

    def _account_service(self) -> AccountService:
        return AccountService(self.db, self.current_user)

    def _company_settings_service(self) -> CompanySettingsService:
        return CompanySettingsService(self.db, self.current_user)

    def _serialize_record(self, item: FinancialRecord) -> FinancialRecordOut:
        payload = FinancialRecordOut.model_validate(item).model_dump()
        payload["attachments"] = [
            attachment.model_dump(mode="python")
            for attachment in self._serialize_attachments(item.attachments)
        ]
        payload["unsettled_amount"] = self._quantize_decimal(self._get_unsettled_amount(item))
        return FinancialRecordOut.model_validate(payload)

    @staticmethod
    def _normalize_optional_text(value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    def _normalize_attachment_payload(
        self,
        attachments: list[FinancialAttachment] | None,
    ) -> list[dict[str, str | int | None]]:
        normalized: list[dict[str, str | int | None]] = []
        for attachment in attachments or []:
            object_key = storage_service.normalize_object_reference(
                attachment.object_key,
                expected_owner_user_id=self.owner_user_id,
            )
            if object_key is None:
                raise BadRequestError("附件对象标识无效")
            normalized.append(
                {
                    "object_key": object_key,
                    "file_name": attachment.file_name,
                    "content_type": attachment.content_type,
                    "file_size": attachment.file_size,
                }
            )
        return normalized

    def _serialize_attachments(
        self,
        attachments: list[dict[str, str | int | None]] | None,
    ) -> list[FinancialAttachment]:
        items: list[FinancialAttachment] = []
        for attachment in attachments or []:
            raw_key = str(attachment.get("object_key") or "")
            object_key = storage_service.normalize_object_reference(raw_key)
            if object_key is None:
                continue
            access_url = storage_service.resolve_access_url(
                object_key, expected_owner_user_id=self.owner_user_id
            )
            items.append(
                FinancialAttachment(
                    object_key=object_key,
                    access_url=access_url,
                    file_name=str(attachment.get("file_name") or object_key.rsplit("/", 1)[-1]),
                    content_type=self._normalize_optional_text(
                        attachment.get("content_type") if isinstance(attachment.get("content_type"), str) else None
                    ),
                    file_size=int(attachment["file_size"]) if attachment.get("file_size") is not None else None,
                )
            )
        return items

    @staticmethod
    def _quantize_decimal(value: Decimal) -> Decimal:
        return Decimal(str(value)).quantize(Decimal("0.01"))

    def _resolve_aging_bucket_key(self, aging_days: int) -> str:
        for key, _, min_days, max_days in self._aging_buckets:
            if aging_days < min_days:
                continue
            if max_days is None or aging_days <= max_days:
                return key
        return "days_91_plus"

    @staticmethod
    def _as_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
