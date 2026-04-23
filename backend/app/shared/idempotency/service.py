import hashlib
import json
import uuid
from datetime import date, datetime, time, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Awaitable, Callable, TypeVar

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.web.exceptions import BadRequestError
from app.shared.idempotency.request_model import IdempotencyRequest

T = TypeVar("T")

MAX_IDEMPOTENCY_KEY_LENGTH = 120


def _json_default(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, date):
        return datetime.combine(value, time.min, tzinfo=timezone.utc).isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json", exclude_none=True)
    raise TypeError(f"unsupported idempotency fingerprint value: {type(value)!r}")


def _request_fingerprint(payload: Any) -> str:
    if hasattr(payload, "model_dump"):
        payload = payload.model_dump(mode="json", exclude_none=True)
    serialized = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=_json_default,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _normalize_idempotency_key(idempotency_key: str) -> str:
    normalized = idempotency_key.strip()
    if not normalized:
        raise BadRequestError("Idempotency-Key 不能为空")
    if len(normalized) > MAX_IDEMPOTENCY_KEY_LENGTH:
        raise BadRequestError("Idempotency-Key 过长")
    return normalized


async def execute_idempotent_request(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
    operation: str,
    idempotency_key: str | None,
    request_payload: Any,
    execute: Callable[[], Awaitable[T]],
    load_existing: Callable[[uuid.UUID], Awaitable[T]],
) -> T:
    if idempotency_key is None:
        return await execute()

    bind = db.get_bind()
    if bind is None:
        raise RuntimeError("database bind is not available")

    dialect = bind.dialect.name
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    elif dialect == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        raise RuntimeError(f"unsupported database dialect for idempotency: {dialect}")

    normalized_key = _normalize_idempotency_key(idempotency_key)
    fingerprint = _request_fingerprint(request_payload)

    await db.execute(
        insert(IdempotencyRequest)
        .values(
            owner_user_id=owner_user_id,
            operation=operation,
            idempotency_key=normalized_key,
            request_fingerprint=fingerprint,
        )
        .on_conflict_do_nothing(
            index_elements=["owner_user_id", "operation", "idempotency_key"]
        )
    )

    result = await db.execute(
        select(IdempotencyRequest)
        .where(
            IdempotencyRequest.owner_user_id == owner_user_id,
            IdempotencyRequest.operation == operation,
            IdempotencyRequest.idempotency_key == normalized_key,
        )
        .with_for_update()
    )
    record = result.scalar_one()

    if record.request_fingerprint != fingerprint:
        raise BadRequestError("同一个 Idempotency-Key 不能用于不同请求")

    if record.resource_id is not None:
        return await load_existing(record.resource_id)

    response = await execute()
    resource_id = getattr(response, "id", None)
    if isinstance(resource_id, str):
        resource_id = uuid.UUID(resource_id)
    if not isinstance(resource_id, uuid.UUID):
        raise RuntimeError("idempotent request result is missing a UUID id")

    record.resource_id = resource_id
    record.completed_at = datetime.now(timezone.utc)
    await db.flush()
    return response
