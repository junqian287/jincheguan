import uuid
from typing import Iterable

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.partners.domain.counterparty import Counterparty, CounterpartyRoleAssignment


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
    normalized_include_roles = sorted(
        {role.strip() for role in include_roles if role and role.strip()}
    )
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
