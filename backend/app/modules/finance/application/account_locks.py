import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.finance.domain.account import Account, AccountTransaction


async def lock_account_for_update(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
    account_id: uuid.UUID,
) -> Account | None:
    result = await db.execute(
        select(Account)
        .where(Account.id == account_id, Account.owner_user_id == owner_user_id)
        .with_for_update()
    )
    return result.scalar_one_or_none()


async def lock_account_transactions(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
    account_id: uuid.UUID,
) -> list[AccountTransaction]:
    result = await db.execute(
        select(AccountTransaction)
        .where(
            AccountTransaction.account_id == account_id,
            AccountTransaction.owner_user_id == owner_user_id,
        )
        .order_by(
            AccountTransaction.occurred_at.asc(),
            AccountTransaction.created_at.asc(),
            AccountTransaction.id.asc(),
        )
        .with_for_update()
    )
    return list(result.scalars().all())
