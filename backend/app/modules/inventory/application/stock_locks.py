import uuid
from collections import defaultdict
from typing import Iterable

from sqlalchemy import select
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.procurement.domain.stock_in import VehicleUnit


def _unique_sorted(values: Iterable[uuid.UUID | str]) -> list[uuid.UUID | str]:
    return sorted(set(values), key=str)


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
    owner_user_id: uuid.UUID,
    status: str | None = None,
) -> dict[str, VehicleUnit]:
    normalized_frames = _unique_sorted(frame_numbers)
    if not normalized_frames:
        return {}

    stmt = (
        select(VehicleUnit)
        .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
        .where(
            VehicleUnit.frame_number.in_(normalized_frames),
            Vehicle.owner_user_id == owner_user_id,
        )
        .order_by(VehicleUnit.frame_number.asc())
        .with_for_update()
    )
    if status is not None:
        stmt = stmt.where(VehicleUnit.status == status)

    result = await db.execute(stmt)
    rows = list(result.scalars().all())
    return {row.frame_number: row for row in rows}


async def lock_frame_number_keys(
    db: AsyncSession,
    frame_numbers: Iterable[str],
) -> None:
    """Serialize operations for frame numbers even before rows exist.

    PostgreSQL row locks cannot lock a missing VehicleUnit row. Without this
    transaction-level advisory lock, two concurrent stock-in confirmations can
    both validate the same new frame number as available and only fail later on
    the primary-key insert.
    """
    normalized_frames = _unique_sorted(frame_numbers)
    if not normalized_frames:
        return

    bind = db.get_bind()
    if bind.dialect.name != "postgresql":
        return

    for frame_number in normalized_frames:
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:frame_number, 0))"),
            {"frame_number": str(frame_number)},
        )


async def lock_vehicle_units_by_skus(
    db: AsyncSession,
    sku_ids: Iterable[uuid.UUID],
    *,
    owner_user_id: uuid.UUID,
    status: str | None = None,
) -> dict[uuid.UUID, list[VehicleUnit]]:
    normalized_ids = _unique_sorted(sku_ids)
    if not normalized_ids:
        return {}

    stmt = (
        select(VehicleUnit)
        .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
        .where(
            VehicleUnit.sku_id.in_(normalized_ids),
            Vehicle.owner_user_id == owner_user_id,
        )
        .order_by(
            VehicleUnit.sku_id.asc(),
            VehicleUnit.inbound_at.asc(),
            VehicleUnit.frame_number.asc(),
        )
        .with_for_update()
    )
    if status is not None:
        stmt = stmt.where(VehicleUnit.status == status)

    result = await db.execute(stmt)
    grouped: dict[uuid.UUID, list[VehicleUnit]] = defaultdict(list)
    for row in result.scalars().all():
        grouped[row.sku_id].append(row)
    return dict(grouped)
