import json
import re
import uuid
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import false, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.domain.audit_log import AuditLog
from app.modules.identity.domain.user import User
from app.modules.audit.contracts.audit_log import AuditLogListResponse, AuditLogOut
from app.shared.db.query_utils import count_rows, paginate_scalars
from app.shared.db.rls import set_rls_context
from app.shared.security.pii_redaction import redact_embedded_pii


_REDACTED = "***"

# 完整剔除的字段名（值会被替换为 _REDACTED）。
_DROP_FIELDS = frozenset(
    {
        "password",
        "current_password",
        "new_password",
        "password_hash",
        "secret",
        "token",
        "api_key",
        "assistant_api_key",
        "dashscope_api_key",
        "access_token",
        "refresh_token",
    }
)

# 需要遮罩的字段（保留前后字符，便于业务核对）。
_MASK_FIELDS = frozenset(
    {
        "phone",
        "mobile",
        "id_card_number",
        "id_card",
        "card_number",
        "bank_account",
    }
)

# 附件类字段：长 URL/对象键不进入审计 detail，只保留长度信息。
_ATTACHMENT_FIELDS = frozenset(
    {
        "object_key",
        "id_card_front_key",
        "id_card_back_key",
        "id_card_front_url",
        "id_card_back_url",
        "image_url",
        "avatar_url",
        "access_url",
    }
)

_PHONE_PATTERN = re.compile(r"^1\d{10}$")
_ID_CARD_PATTERN = re.compile(r"^\d{17}[\dXx]$")
_PLATFORM_RESOURCE_TYPES = ("platform_company", "platform_company_assistant_key")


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


def _mask_text(value: str) -> str:
    stripped = value.strip()
    if len(stripped) < 4:
        return _REDACTED
    if len(stripped) < 8:
        return stripped[0] + "*" * (len(stripped) - 2) + stripped[-1]
    keep_head = 3 if _PHONE_PATTERN.match(stripped) else 4
    keep_tail = 4
    if len(stripped) <= keep_head + keep_tail:
        return _REDACTED
    return f"{stripped[:keep_head]}{'*' * (len(stripped) - keep_head - keep_tail)}{stripped[-keep_tail:]}"


def _redact_attachment(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    if not text:
        return None
    return f"<redacted:{len(text)}>"


def _looks_like_pii(value: str) -> bool:
    return bool(_PHONE_PATTERN.match(value) or _ID_CARD_PATTERN.match(value))


def _sanitize_node(value: Any, *, key: str | None = None) -> Any:
    lower_key = key.lower() if isinstance(key, str) else None

    if lower_key in _DROP_FIELDS:
        return _REDACTED if value is not None else None

    if isinstance(value, dict):
        return {k: _sanitize_node(v, key=k) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize_node(item, key=key) for item in value]

    if value is None or isinstance(value, (bool, int, float, Decimal)):
        return value

    if isinstance(value, str):
        if lower_key in _ATTACHMENT_FIELDS:
            return _redact_attachment(value)
        if lower_key in _MASK_FIELDS:
            return _mask_text(value) if value else value
        # 基于内容的兜底脱敏（即便字段名变化也能挡住明显的 PII）。
        if _looks_like_pii(value.strip()):
            return _mask_text(value)
        return redact_embedded_pii(value)

    return value


def to_audit_detail(payload: Any) -> dict | list | str | int | float | bool | None:
    if payload is None:
        return None
    raw = json.loads(
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            default=_json_default,
        )
    )
    return _sanitize_node(raw)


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

    async def list_platform_logs(
        self,
        action: str | None = None,
        resource_type: str | None = None,
        search: str | None = None,
        start_at: datetime | None = None,
        end_at: datetime | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> AuditLogListResponse:
        await set_rls_context(self.db, bypass=True)
        stmt = (
            select(AuditLog)
            .where(AuditLog.resource_type.in_(_PLATFORM_RESOURCE_TYPES))
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        )
        if action and action != "全部":
            stmt = stmt.where(AuditLog.action == action)
        if resource_type and resource_type != "全部":
            if resource_type not in _PLATFORM_RESOURCE_TYPES:
                stmt = stmt.where(false())
            else:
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
