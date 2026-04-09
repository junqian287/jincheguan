import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import distinct, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.models.counterparty import Counterparty
from app.models.finance import FinancialRecord
from app.models.stock_in import StockInOrder
from app.models.stock_out import StockOutOrder
from app.models.user import User
from app.schemas.finance import (
    FinancialCounterpartyOption,
    FinancialMetaOut,
    FinancialRecordListResponse,
    FinancialRecordOut,
    FinancialRecordUpsert,
    FinancialRelatedOrderOption,
    FinancialStatsOut,
)

INCOME_CATEGORIES = ["零售收款", "批发收款", "其他收入"]
EXPENSE_CATEGORIES = ["进货付款", "运费", "人工", "门店开销", "售后费用", "其他支出"]
PAYMENT_METHODS = ["现金", "银行转账", "微信", "支付宝", "银行卡", "其他"]


class FinanceService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user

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
        stmt = select(FinancialRecord).where(FinancialRecord.owner_user_id == self.current_user.id).order_by(
            FinancialRecord.occurred_at.desc(), FinancialRecord.created_at.desc()
        )
        if entry_type and entry_type != "全部":
            stmt = stmt.where(FinancialRecord.entry_type == entry_type)
        if category and category != "全部":
            stmt = stmt.where(FinancialRecord.category == category)
        if status and status != "全部":
            stmt = stmt.where(FinancialRecord.status == status)
        if counterparty_name and counterparty_name != "全部":
            stmt = stmt.where(FinancialRecord.counterparty_name == counterparty_name)
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    FinancialRecord.record_no.ilike(like),
                    FinancialRecord.counterparty_name.ilike(like),
                    FinancialRecord.related_order_no.ilike(like),
                    FinancialRecord.remark.ilike(like),
                )
            )
        if start_date:
            stmt = stmt.where(FinancialRecord.occurred_at >= start_date)
        if end_date:
            stmt = stmt.where(FinancialRecord.occurred_at <= end_date)

        result = await self.db.execute(stmt)
        rows = list(result.scalars().all())
        total = len(rows)
        items = rows[skip : skip + limit]
        return FinancialRecordListResponse(
            total=total, items=[FinancialRecordOut.model_validate(item) for item in items]
        )

    async def get_record(self, record_id: uuid.UUID) -> FinancialRecordOut:
        return FinancialRecordOut.model_validate(await self._get_or_404(record_id))

    async def create_record(self, data: FinancialRecordUpsert) -> FinancialRecordOut:
        payload = await self._build_payload(data)
        item = FinancialRecord(record_no=await self._generate_record_no(), **payload)
        item.owner_user_id = self.current_user.id
        self.db.add(item)
        await self.db.flush()
        return FinancialRecordOut.model_validate(item)

    async def update_record(
        self, record_id: uuid.UUID, data: FinancialRecordUpsert
    ) -> FinancialRecordOut:
        item = await self._get_or_404(record_id)
        payload = await self._build_payload(data)
        for field, value in payload.items():
            setattr(item, field, value)
        await self.db.flush()
        return FinancialRecordOut.model_validate(item)

    async def delete_record(self, record_id: uuid.UUID) -> None:
        item = await self._get_or_404(record_id)
        await self.db.delete(item)
        await self.db.flush()

    async def get_stats(self) -> FinancialStatsOut:
        result = await self.db.execute(
            select(FinancialRecord).where(FinancialRecord.owner_user_id == self.current_user.id)
        )
        rows = list(result.scalars().all())
        now = datetime.now(timezone.utc)
        month_key = (now.year, now.month)
        month_income = Decimal("0")
        month_expense = Decimal("0")
        unsettled_amount = Decimal("0")

        for row in rows:
            amount = Decimal(str(row.amount))
            occurred = self._as_utc(row.occurred_at)
            if (occurred.year, occurred.month) == month_key:
                if row.entry_type == "收入":
                    month_income += amount
                else:
                    month_expense += amount
            if row.status == "未结清":
                unsettled_amount += amount

        return FinancialStatsOut(
            month_income=month_income,
            month_expense=month_expense,
            month_net=month_income - month_expense,
            unsettled_amount=unsettled_amount,
        )

    async def get_meta(self) -> FinancialMetaOut:
        counterparty_result = await self.db.execute(
            select(Counterparty)
            .where(Counterparty.owner_user_id == self.current_user.id, Counterparty.status == "启用")
            .order_by(Counterparty.name)
        )
        handler_result = await self.db.execute(
            select(distinct(FinancialRecord.handler_name))
            .where(
                FinancialRecord.owner_user_id == self.current_user.id,
                FinancialRecord.handler_name.is_not(None),
            )
            .order_by(FinancialRecord.handler_name)
        )
        inbound_result = await self.db.execute(
            select(StockInOrder)
            .where(
                StockInOrder.owner_user_id == self.current_user.id,
                StockInOrder.status == "已入库",
            )
            .order_by(StockInOrder.inbound_at.desc(), StockInOrder.created_at.desc())
        )
        outbound_result = await self.db.execute(
            select(StockOutOrder)
            .where(
                StockOutOrder.owner_user_id == self.current_user.id,
                StockOutOrder.status == "已出库",
            )
            .order_by(StockOutOrder.outbound_at.desc(), StockOutOrder.created_at.desc())
        )

        counterparties = [
            FinancialCounterpartyOption(id=item.id, name=item.name, roles=item.roles or [])
            for item in counterparty_result.scalars().all()
        ]
        related_order_options: list[FinancialRelatedOrderOption] = []
        for item in inbound_result.scalars().all():
            related_order_options.append(
                FinancialRelatedOrderOption(
                    id=item.id,
                    related_order_type="入库单",
                    order_no=item.order_no,
                    counterparty_name=item.supplier_name,
                    amount=item.total_amount,
                    occurred_at=item.inbound_at,
                )
            )
        for item in outbound_result.scalars().all():
            related_order_options.append(
                FinancialRelatedOrderOption(
                    id=item.id,
                    related_order_type="出库单",
                    order_no=item.order_no,
                    counterparty_name=item.customer_name,
                    amount=item.total_amount,
                    occurred_at=item.outbound_at,
                )
            )
        related_order_options.sort(key=lambda item: item.occurred_at, reverse=True)

        return FinancialMetaOut(
            counterparties=counterparties,
            handlers=[item for item in handler_result.scalars().all() if item],
            income_categories=INCOME_CATEGORIES,
            expense_categories=EXPENSE_CATEGORIES,
            payment_methods=PAYMENT_METHODS,
            statuses=["已结清", "未结清"],
            related_order_options=related_order_options[:120],
        )

    async def _build_payload(self, data: FinancialRecordUpsert) -> dict:
        category = data.category.strip()
        if not category:
            raise BadRequestError("收支分类不能为空")

        if data.entry_type == "收入" and category not in INCOME_CATEGORIES:
            raise BadRequestError("收入分类不合法")
        if data.entry_type == "支出" and category not in EXPENSE_CATEGORIES:
            raise BadRequestError("支出分类不合法")

        related_payload = await self._resolve_related_order(
            data.related_order_type, data.related_order_id
        )
        counterparty_id = data.counterparty_id
        counterparty_name = self._normalize_optional_text(data.counterparty_name)

        if counterparty_id is not None:
            result = await self.db.execute(
                select(Counterparty).where(
                    Counterparty.id == counterparty_id,
                    Counterparty.owner_user_id == self.current_user.id,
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
            "occurred_at": data.occurred_at or datetime.now(timezone.utc),
            "counterparty_id": counterparty_id,
            "counterparty_name": counterparty_name,
            "handler_name": self._normalize_optional_text(data.handler_name),
            "payment_method": self._normalize_optional_text(data.payment_method),
            "status": data.status,
            "related_order_type": related_payload["related_order_type"],
            "related_order_id": related_payload["related_order_id"],
            "related_order_no": related_payload["related_order_no"],
            "remark": self._normalize_optional_text(data.remark),
        }

    async def _resolve_related_order(
        self, related_order_type: str, related_order_id: uuid.UUID | None
    ) -> dict:
        if related_order_type == "无":
            if related_order_id is not None:
                raise BadRequestError("未选择关联单据类型时，不能传入关联单据")
            return {
                "related_order_type": "无",
                "related_order_id": None,
                "related_order_no": None,
                "default_counterparty_name": None,
            }

        if related_order_id is None:
            raise BadRequestError("请选择关联单据")

        if related_order_type == "入库单":
            result = await self.db.execute(
                select(StockInOrder).where(
                    StockInOrder.id == related_order_id,
                    StockInOrder.owner_user_id == self.current_user.id,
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
            }

        if related_order_type == "出库单":
            result = await self.db.execute(
                select(StockOutOrder).where(
                    StockOutOrder.id == related_order_id,
                    StockOutOrder.owner_user_id == self.current_user.id,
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
            }

        raise BadRequestError("关联单据类型不合法")

    async def _get_or_404(self, record_id: uuid.UUID) -> FinancialRecord:
        result = await self.db.execute(
            select(FinancialRecord).where(
                FinancialRecord.id == record_id,
                FinancialRecord.owner_user_id == self.current_user.id,
            )
        )
        item = result.scalar_one_or_none()
        if item is None:
            raise NotFoundError("经营收支记录")
        return item

    async def _generate_record_no(self) -> str:
        prefix = f"JY{datetime.now(timezone.utc):%Y%m%d}"
        result = await self.db.execute(
            select(FinancialRecord.record_no)
            .where(FinancialRecord.record_no.like(f"{prefix}%"))
            .order_by(FinancialRecord.record_no.desc())
            .limit(1)
        )
        latest = result.scalar_one_or_none()
        if not latest:
            return f"{prefix}001"
        return f"{prefix}{int(latest[-3:]) + 1:03d}"

    @staticmethod
    def _normalize_optional_text(value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @staticmethod
    def _as_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
