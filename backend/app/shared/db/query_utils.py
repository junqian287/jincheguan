from datetime import datetime, timedelta, timezone
from typing import TypeVar

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.documents.document_sequence import DocumentSequence

T = TypeVar("T")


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
