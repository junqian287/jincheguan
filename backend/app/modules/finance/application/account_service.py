import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.web.exceptions import BadRequestError, NotFoundError
from app.modules.finance.domain.account import Account, AccountTransaction
from app.modules.finance.domain.finance import FinancialRecord
from app.modules.identity.domain.user import User
from app.modules.finance.contracts.account import (
    AccountAdjustInput,
    AccountListResponse,
    AccountOut,
    AccountStatsOut,
    AccountTransactionListResponse,
    AccountTransactionOut,
    AccountUpsert,
)
from app.shared.db.query_utils import (
    count_rows,
    next_prefixed_number,
    paginate_scalars,
    utc_month_bounds,
)
from app.modules.finance.application.account_locks import (
    lock_account_for_update,
    lock_account_transactions,
)
from app.modules.audit.application.audit_log_service import log_audit_event

ACCOUNT_TYPES = ["银行卡", "微信", "支付宝", "现金", "其他"]


class AccountService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def list_accounts(
        self, search: str | None = None, skip: int = 0, limit: int = 100
    ) -> AccountListResponse:
        stmt = select(Account).where(Account.owner_user_id == self.owner_user_id).order_by(
            Account.status.asc(), Account.created_at.desc()
        )
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    Account.name.ilike(like),
                    Account.account_type.ilike(like),
                    Account.institution_name.ilike(like),
                    Account.account_holder.ilike(like),
                )
            )
        total = await count_rows(self.db, stmt)
        items = await paginate_scalars(self.db, stmt, skip=skip, limit=limit)
        return AccountListResponse(total=total, items=[AccountOut.model_validate(item) for item in items])

    async def list_transactions(
        self, account_id: uuid.UUID, skip: int = 0, limit: int = 50
    ) -> AccountTransactionListResponse:
        await self._get_account_or_404(account_id)
        stmt = (
            select(AccountTransaction)
            .where(
                AccountTransaction.account_id == account_id,
                AccountTransaction.owner_user_id == self.owner_user_id,
            )
            .order_by(AccountTransaction.occurred_at.desc(), AccountTransaction.created_at.desc())
        )
        total = await count_rows(self.db, stmt)
        rows = await paginate_scalars(self.db, stmt, skip=skip, limit=limit)
        return AccountTransactionListResponse(
            total=total,
            items=[AccountTransactionOut.model_validate(item) for item in rows],
        )

    async def create_account(self, data: AccountUpsert) -> AccountOut:
        name = data.name.strip()
        if not name:
            raise BadRequestError("账户名称不能为空")
        await self._ensure_name_unique(None, name)
        item = Account(
            owner_user_id=self.owner_user_id,
            account_no=await self._generate_account_no(),
            name=name,
            account_type=data.account_type,
            institution_name=self._normalize_optional_text(data.institution_name),
            account_holder=self._normalize_optional_text(data.account_holder),
            balance=Decimal("0"),
            status=data.status,
            remark=self._normalize_optional_text(data.remark),
        )
        self.db.add(item)
        await self.db.flush()
        if Decimal(str(data.initial_balance)) > 0:
            await self._create_manual_transaction(
                account=item,
                entry_type="收入",
                amount=Decimal(str(data.initial_balance)),
                occurred_at=datetime.now(timezone.utc),
                remark="账户初始化余额",
            )
        await self.db.refresh(item)
        out = AccountOut.model_validate(item)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create",
            resource_type="account",
            resource_id=item.id,
            resource_no=item.account_no,
            resource_name=item.name,
            summary=f"创建账户 {item.name}",
            detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
        )
        return out

    async def update_account(self, account_id: uuid.UUID, data: AccountUpsert) -> AccountOut:
        item = await self._get_account_or_404(account_id)
        before = AccountOut.model_validate(item).model_dump(mode="json")
        name = data.name.strip()
        if not name:
            raise BadRequestError("账户名称不能为空")
        await self._ensure_name_unique(item.id, name)
        item.name = name
        item.account_type = data.account_type
        item.institution_name = self._normalize_optional_text(data.institution_name)
        item.account_holder = self._normalize_optional_text(data.account_holder)
        item.status = data.status
        item.remark = self._normalize_optional_text(data.remark)
        await self.db.flush()
        await self.db.refresh(item)
        out = AccountOut.model_validate(item)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update",
            resource_type="account",
            resource_id=item.id,
            resource_no=item.account_no,
            resource_name=item.name,
            summary=f"更新账户 {item.name}",
            detail={
                "changes": data.model_dump(mode="json"),
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def adjust_balance(self, account_id: uuid.UUID, data: AccountAdjustInput) -> AccountOut:
        account = await self._get_account_or_404(account_id)
        before_balance = str(account.balance)
        await self._create_manual_transaction(
            account=account,
            entry_type=data.entry_type,
            amount=Decimal(str(data.amount)),
            occurred_at=data.occurred_at or datetime.now(timezone.utc),
            remark=self._normalize_optional_text(data.remark),
        )
        await self.db.refresh(account)
        out = AccountOut.model_validate(account)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="adjust",
            resource_type="account",
            resource_id=account.id,
            resource_no=account.account_no,
            resource_name=account.name,
            summary=f"调整账户余额 {account.name}",
            detail={
                "request": data.model_dump(mode="json"),
                "before_balance": before_balance,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def get_stats(self) -> AccountStatsOut:
        month_start, next_month_start = utc_month_bounds()
        account_stats_result = await self.db.execute(
            select(
                func.coalesce(func.sum(Account.balance), 0),
                func.coalesce(func.sum(case((Account.status == "启用", 1), else_=0)), 0),
            ).where(Account.owner_user_id == self.owner_user_id)
        )
        total_balance, enabled_accounts = account_stats_result.one()

        month_window = and_(
            AccountTransaction.occurred_at >= month_start,
            AccountTransaction.occurred_at < next_month_start,
        )
        tx_stats_result = await self.db.execute(
            select(
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(month_window, AccountTransaction.entry_type == "收入"),
                                AccountTransaction.amount,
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
                                and_(month_window, AccountTransaction.entry_type == "支出"),
                                AccountTransaction.amount,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
            ).where(AccountTransaction.owner_user_id == self.owner_user_id)
        )
        month_income, month_expense = tx_stats_result.one()

        return AccountStatsOut(
            total_balance=Decimal(str(total_balance or 0)),
            enabled_accounts=int(enabled_accounts or 0),
            month_income=Decimal(str(month_income or 0)),
            month_expense=Decimal(str(month_expense or 0)),
        )

    async def validate_account(
        self, account_id: uuid.UUID | None, account_name: str | None = None
    ) -> tuple[uuid.UUID | None, str | None]:
        if account_id is None:
            return None, self._normalize_optional_text(account_name)

        result = await self.db.execute(
            select(Account).where(Account.id == account_id, Account.owner_user_id == self.owner_user_id)
        )
        account = result.scalar_one_or_none()
        if account is None:
            raise BadRequestError("所选账户不存在")
        return account.id, account.name

    async def sync_financial_record_transaction(self, record: FinancialRecord) -> None:
        existing = await self.db.execute(
            select(AccountTransaction).where(
                AccountTransaction.owner_user_id == self.owner_user_id,
                AccountTransaction.source_type == "经营收支",
                AccountTransaction.source_id == record.id,
            )
        )
        transaction = existing.scalar_one_or_none()
        previous_account_id = transaction.account_id if transaction else None

        should_post = self._should_post_financial_record(record)
        if not should_post:
            if transaction is not None:
                await self.db.delete(transaction)
                await self.db.flush()
                if previous_account_id is not None:
                    await self._rebalance_account(previous_account_id)
            return

        account = await self._get_account_or_404(record.account_id)
        if transaction is None:
            transaction = AccountTransaction(
                owner_user_id=self.owner_user_id,
                account_id=account.id,
                transaction_no=await self._generate_transaction_no(),
                source_type="经营收支",
                source_id=record.id,
                source_no=record.record_no,
                balance_before=Decimal("0"),
                balance_after=Decimal("0"),
            )
            self.db.add(transaction)

        transaction.account_id = account.id
        transaction.entry_type = record.entry_type
        transaction.amount = Decimal(str(record.amount))
        transaction.occurred_at = record.occurred_at
        transaction.source_no = record.record_no
        transaction.counterparty_name = record.counterparty_name
        transaction.remark = record.remark
        await self.db.flush()

        rebalance_ids = {account.id}
        if previous_account_id and previous_account_id != account.id:
            rebalance_ids.add(previous_account_id)
        for account_id in sorted(rebalance_ids, key=str):
            await self._rebalance_account(account_id)

    async def _create_manual_transaction(
        self,
        account: Account,
        entry_type: str,
        amount: Decimal,
        occurred_at: datetime,
        remark: str | None,
    ) -> None:
        locked_account = await self._get_account_or_404(account.id, for_update=True)
        if entry_type == "支出" and Decimal(str(locked_account.balance)) < amount:
            raise BadRequestError("账户余额不足，无法登记该笔支出")
        item = AccountTransaction(
            owner_user_id=self.owner_user_id,
            account_id=locked_account.id,
            transaction_no=await self._generate_transaction_no(),
            entry_type=entry_type,
            amount=amount,
            balance_before=Decimal("0"),
            balance_after=Decimal("0"),
            occurred_at=occurred_at,
            source_type="手工调整",
            source_no=account.account_no,
            remark=remark,
        )
        self.db.add(item)
        await self.db.flush()
        await self._rebalance_account(locked_account.id)

    async def _rebalance_account(self, account_id: uuid.UUID) -> None:
        account = await self._get_account_or_404(account_id, for_update=True)
        rows = await lock_account_transactions(
            self.db,
            owner_user_id=self.owner_user_id,
            account_id=account_id,
        )
        running = Decimal("0")
        for row in rows:
            amount = Decimal(str(row.amount))
            row.balance_before = running
            if row.entry_type == "收入":
                running += amount
            else:
                running -= amount
            row.balance_after = running
        if running < 0:
            raise BadRequestError(f"账户“{account.name}”余额不足，无法完成本次操作")
        account.balance = running
        await self.db.flush()

    async def _get_account_or_404(self, account_id: uuid.UUID, *, for_update: bool = False) -> Account:
        if for_update:
            item = await lock_account_for_update(
                self.db,
                owner_user_id=self.owner_user_id,
                account_id=account_id,
            )
        else:
            result = await self.db.execute(
                select(Account).where(Account.id == account_id, Account.owner_user_id == self.owner_user_id)
            )
            item = result.scalar_one_or_none()
        if item is None:
            raise NotFoundError("资金账户")
        return item

    async def _ensure_name_unique(self, account_id: uuid.UUID | None, name: str) -> None:
        stmt = select(Account).where(Account.owner_user_id == self.owner_user_id, func.lower(Account.name) == name.lower())
        if account_id is not None:
            stmt = stmt.where(Account.id != account_id)
        result = await self.db.execute(stmt)
        if result.scalar_one_or_none() is not None:
            raise BadRequestError("账户名称已存在")

    async def _generate_account_no(self) -> str:
        prefix = f"ACC{datetime.now(timezone.utc):%Y%m%d}"
        return await next_prefixed_number(
            self.db,
            namespace="account",
            prefix=prefix,
        )

    async def _generate_transaction_no(self) -> str:
        prefix = f"ACJY{datetime.now(timezone.utc):%Y%m%d}"
        return await next_prefixed_number(
            self.db,
            namespace="account_transaction",
            prefix=prefix,
        )

    @staticmethod
    def _should_post_financial_record(record: FinancialRecord) -> bool:
        if record.account_id is None:
            return False
        amount = Decimal(str(record.amount))
        if amount <= 0:
            return False
        if record.entry_type == "收入":
            return True
        if record.payment_method:
            return True
        return record.status == "已结清"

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
