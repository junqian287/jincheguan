from __future__ import annotations

import uuid
from typing import Protocol

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class RLSUser(Protocol):
    id: uuid.UUID
    company_id: uuid.UUID
    auth_user_id: uuid.UUID | None


def _is_postgresql(session: AsyncSession) -> bool:
    bind = session.get_bind()
    return bool(bind is not None and bind.dialect.name == "postgresql")


async def set_rls_context(
    session: AsyncSession,
    *,
    current_user_id: uuid.UUID | None = None,
    tenant_id: uuid.UUID | None = None,
    auth_user_id: uuid.UUID | None = None,
    bypass: bool = False,
) -> None:
    if not _is_postgresql(session):
        return

    values = {
        "app.current_user_id": str(current_user_id or ""),
        "app.current_tenant_id": str(tenant_id or ""),
        "app.auth_user_id": str(auth_user_id or ""),
        "app.bypass_rls": "on" if bypass else "",
    }
    for key, value in values.items():
        await session.execute(text("SELECT set_config(:key, :value, true)").bindparams(key=key, value=value))


async def set_rls_context_for_user(session: AsyncSession, user: RLSUser) -> None:
    await set_rls_context(
        session,
        current_user_id=user.id,
        tenant_id=user.company_id,
        auth_user_id=user.auth_user_id,
    )
