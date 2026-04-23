import json
import uuid
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.domain.audit_log import AuditLog
from app.modules.identity.domain.user import User
from app.modules.audit.contracts.audit_log import AuditLogListResponse, AuditLogOut
from app.shared.db.query_utils import count_rows, paginate_scalars


def _json_default(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json", exclude_none=True)
    raise TypeError(f"unsupported audit value type: {type(value)!r}")


def to_audit_detail(payload: Any) -> dict | list | str | int | float | bool | None:
    if payload is None:
        return None
    return json.loads(
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            default=_json_default,
        )
    )


async def log_audit_event(
    db: AsyncSession,
    *,
    current_user: User,
    action: str,
    resource_type: str,
    resource_id: uuid.UUID | None = None,
    resource_no: str | None = None,
    resource_name: str | None = None,
    summary: str | None = None,
    detail: Any = None,
    owner_user_id: uuid.UUID | None = None,
) -> None:
    db.add(
        AuditLog(
            owner_user_id=owner_user_id or current_user.scope_owner_user_id,
            actor_user_id=current_user.id,
            actor_name=current_user.real_name,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            resource_no=resource_no,
            resource_name=resource_name,
            summary=summary,
            detail=to_audit_detail(detail),
        )
    )


class AuditLogService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def list_logs(
        self,
        action: str | None = None,
        resource_type: str | None = None,
        search: str | None = None,
        start_at: datetime | None = None,
        end_at: datetime | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> AuditLogListResponse:
        stmt = (
            select(AuditLog)
            .where(AuditLog.owner_user_id == self.owner_user_id)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        )
        if action and action != "全部":
            stmt = stmt.where(AuditLog.action == action)
        if resource_type and resource_type != "全部":
            stmt = stmt.where(AuditLog.resource_type == resource_type)
        if search and search.strip():
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    AuditLog.actor_name.ilike(like),
                    AuditLog.resource_no.ilike(like),
                    AuditLog.resource_name.ilike(like),
                    AuditLog.summary.ilike(like),
                )
            )
        if start_at is not None:
            stmt = stmt.where(AuditLog.created_at >= start_at)
        if end_at is not None:
            stmt = stmt.where(AuditLog.created_at <= end_at)

        total = await count_rows(self.db, stmt)
        rows = await paginate_scalars(self.db, stmt, skip=skip, limit=limit)
        return AuditLogListResponse(total=total, items=[AuditLogOut.model_validate(item) for item in rows])
