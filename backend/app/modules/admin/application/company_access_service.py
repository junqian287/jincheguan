from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.domain.company_access import CompanyAccess
from app.modules.identity.domain.user import User

ACTIVE_ACCESS_STATUS = "正式"
TRIAL_ACCESS_STATUS = "试用"
SUSPENDED_ACCESS_STATUS = "停用"


async def ensure_company_access_for_user(db: AsyncSession, user: User) -> CompanyAccess:
    return await ensure_company_access(db, owner_user_id=user.company_id)


async def ensure_company_access(db: AsyncSession, *, owner_user_id: uuid.UUID) -> CompanyAccess:
    result = await db.execute(
        select(CompanyAccess).where(CompanyAccess.owner_user_id == owner_user_id)
    )
    access = result.scalar_one_or_none()
    if access is not None:
        return access

    owner = await db.get(User, owner_user_id)
    now = datetime.now(timezone.utc)
    status = TRIAL_ACCESS_STATUS if owner and owner.trial_ends_at else ACTIVE_ACCESS_STATUS
    access = CompanyAccess(
        owner_user_id=owner_user_id,
        status=status,
        trial_started_at=owner.trial_started_at if owner else None,
        trial_ends_at=owner.trial_ends_at if owner else None,
        activated_at=None if status == TRIAL_ACCESS_STATUS else now,
    )
    db.add(access)
    await db.flush()
    await db.refresh(access)
    return access


def is_company_access_allowed(access: CompanyAccess, *, now: datetime | None = None) -> bool:
    if access.status == SUSPENDED_ACCESS_STATUS:
        return False
    if access.status == ACTIVE_ACCESS_STATUS:
        return True
    if access.status == TRIAL_ACCESS_STATUS:
        if access.trial_ends_at is None:
            return True
        current = _ensure_aware(now or datetime.now(timezone.utc))
        return _ensure_aware(access.trial_ends_at) > current
    return False


def company_access_denial_reason(access: CompanyAccess) -> str:
    if access.status == SUSPENDED_ACCESS_STATUS:
        return "公司账号已停用，请联系平台开通"
    if access.status == TRIAL_ACCESS_STATUS:
        return "免费试用已结束，请联系平台开通正式套餐"
    return "公司账号暂未开通，请联系平台处理"


def _ensure_aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value
