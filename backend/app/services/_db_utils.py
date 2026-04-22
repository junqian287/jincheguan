import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Iterable, TypeVar

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account, AccountTransaction
from app.models.counterparty import Counterparty, CounterpartyRoleAssignment
from app.models.document_sequence import DocumentSequence
from app.models.stock_in import VehicleUnit
from app.models.vehicle import Vehicle, VehicleSKU

T = TypeVar("T")


def _unique_sorted(values: Iterable[uuid.UUID | str]) -> list[uuid.UUID | str]:
    return sorted(set(values), key=str)


def utc_day_bounds(reference: datetime | None = None) -> tuple[datetime, datetime]:
    current = reference.astimezone(timezone.utc) if reference else datetime.now(timezone.utc)
    start = current.replace(hour=0, minute=0, second=0, microsecond=0)
    return start, start + timedelta(days=1)


def utc_month_bounds(reference: datetime | None = None) -> tuple[datetime, datetime]:
    current = reference.astimezone(timezone.utc) if reference else datetime.now(timezone.utc)
    start = current.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    return start, end


async def count_rows(db: AsyncSession, stmt) -> int:
    result = await db.execute(
        select(func.count()).select_from(stmt.order_by(None).limit(None).offset(None).subquery())
    )
    return int(result.scalar_one())


async def paginate_scalars(
    db: AsyncSession,
    stmt,
    *,
    skip: int = 0,
    limit: int | None = 100,
) -> list[T]:
    paged_stmt = stmt.offset(skip)
    if limit is not None:
        paged_stmt = paged_stmt.limit(limit)
    result = await db.execute(paged_stmt)
    return list(result.scalars().all())


async def list_counterparty_names_by_roles(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
    roles: Iterable[str],
    enabled_only: bool = True,
) -> list[str]:
    normalized_roles = sorted({role.strip() for role in roles if role and role.strip()})
    if not normalized_roles:
        return []

    stmt = (
        select(Counterparty.name)
        .select_from(CounterpartyRoleAssignment)
        .join(Counterparty, CounterpartyRoleAssignment.counterparty_id == Counterparty.id)
        .where(
            Counterparty.owner_user_id == owner_user_id,
            CounterpartyRoleAssignment.owner_user_id == owner_user_id,
            CounterpartyRoleAssignment.role.in_(normalized_roles),
        )
        .distinct()
        .order_by(Counterparty.name)
    )
    if enabled_only:
        stmt = stmt.where(Counterparty.status == "启用")

    result = await db.execute(stmt)
    return list(result.scalars().all())


async def list_counterparty_names_by_role_rules(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
    include_roles: Iterable[str],
    exclude_roles: Iterable[str] | None = None,
    enabled_only: bool = True,
) -> list[str]:
    normalized_include_roles = sorted({role.strip() for role in include_roles if role and role.strip()})
    normalized_exclude_roles = sorted(
        {role.strip() for role in (exclude_roles or []) if role and role.strip()}
    )
    if not normalized_include_roles:
        return []

    include_exists = exists(
        select(1).where(
            CounterpartyRoleAssignment.counterparty_id == Counterparty.id,
            CounterpartyRoleAssignment.owner_user_id == owner_user_id,
            CounterpartyRoleAssignment.role.in_(normalized_include_roles),
        )
    )
    stmt = (
        select(Counterparty.name)
        .where(
            Counterparty.owner_user_id == owner_user_id,
            include_exists,
        )
        .distinct()
        .order_by(Counterparty.name)
    )

    if normalized_exclude_roles:
        exclude_exists = exists(
            select(1).where(
                CounterpartyRoleAssignment.counterparty_id == Counterparty.id,
                CounterpartyRoleAssignment.owner_user_id == owner_user_id,
                CounterpartyRoleAssignment.role.in_(normalized_exclude_roles),
            )
        )
        stmt = stmt.where(~exclude_exists)

    if enabled_only:
        stmt = stmt.where(Counterparty.status == "启用")

    result = await db.execute(stmt)
    return list(result.scalars().all())


async def next_prefixed_number(
    db: AsyncSession,
    *,
    namespace: str,
    prefix: str,
    digits: int = 3,
) -> str:
    bind = db.get_bind()
    if bind is None:
        raise RuntimeError("database bind is not available")

    dialect = bind.dialect.name
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    elif dialect == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        raise RuntimeError(f"unsupported database dialect for document sequences: {dialect}")

    await db.execute(
        insert(DocumentSequence)
        .values(namespace=namespace, prefix=prefix, last_value=0)
        .on_conflict_do_nothing(index_elements=["namespace", "prefix"])
    )
    result = await db.execute(
        select(DocumentSequence)
        .where(DocumentSequence.namespace == namespace, DocumentSequence.prefix == prefix)
        .with_for_update()
    )
    sequence = result.scalar_one()
    sequence.last_value += 1
    await db.flush()
    return f"{prefix}{sequence.last_value:0{digits}d}"


async def lock_owned_skus(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
    sku_ids: Iterable[uuid.UUID],
) -> dict[uuid.UUID, VehicleSKU]:
    normalized_ids = _unique_sorted(sku_ids)
    if not normalized_ids:
        return {}

    result = await db.execute(
        select(VehicleSKU)
        .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
        .where(VehicleSKU.id.in_(normalized_ids), Vehicle.owner_user_id == owner_user_id)
        .order_by(VehicleSKU.id.asc())
        .with_for_update()
    )
    rows = list(result.scalars().all())
    return {row.id: row for row in rows}


async def lock_vehicle_units_by_frame_numbers(
    db: AsyncSession,
    frame_numbers: Iterable[str],
    *,
    status: str | None = None,
) -> dict[str, VehicleUnit]:
    normalized_frames = _unique_sorted(frame_numbers)
    if not normalized_frames:
        return {}

    stmt = (
        select(VehicleUnit)
        .where(VehicleUnit.frame_number.in_(normalized_frames))
        .order_by(VehicleUnit.frame_number.asc())
        .with_for_update()
    )
    if status is not None:
        stmt = stmt.where(VehicleUnit.status == status)

    result = await db.execute(stmt)
    rows = list(result.scalars().all())
    return {row.frame_number: row for row in rows}


async def lock_vehicle_units_by_skus(
    db: AsyncSession,
    sku_ids: Iterable[uuid.UUID],
    *,
    status: str | None = None,
) -> dict[uuid.UUID, list[VehicleUnit]]:
    normalized_ids = _unique_sorted(sku_ids)
    if not normalized_ids:
        return {}

    stmt = (
        select(VehicleUnit)
        .where(VehicleUnit.sku_id.in_(normalized_ids))
        .order_by(VehicleUnit.sku_id.asc(), VehicleUnit.inbound_at.asc(), VehicleUnit.frame_number.asc())
        .with_for_update()
    )
    if status is not None:
        stmt = stmt.where(VehicleUnit.status == status)

    result = await db.execute(stmt)
    grouped: dict[uuid.UUID, list[VehicleUnit]] = defaultdict(list)
    for row in result.scalars().all():
        grouped[row.sku_id].append(row)
    return dict(grouped)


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
