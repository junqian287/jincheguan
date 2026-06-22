import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.identity.domain.user import User
from app.modules.inventory.application.stock_locks import (
    lock_vehicle_units_by_frame_numbers,
    lock_vehicle_units_by_skus,
)
from app.modules.procurement.domain.stock_in import VehicleUnit


async def _add_vehicle_unit(
    db_session: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
    frame_number: str,
) -> VehicleUnit:
    vehicle = Vehicle(
        owner_user_id=owner_user_id,
        brand="跨租户测试",
        model_name=f"租户车-{owner_user_id.hex[:8]}",
        model_name_normalized=f"租户车-{owner_user_id.hex[:8]}",
        vehicle_category="三轮车",
        vehicle_type="三开",
        battery_spec="60V45Ah",
        status="在售",
    )
    db_session.add(vehicle)
    await db_session.flush()
    sku = VehicleSKU(vehicle_id=vehicle.id, color="灰色", stock=1)
    db_session.add(sku)
    await db_session.flush()
    unit = VehicleUnit(
        frame_number=frame_number,
        vehicle_id=vehicle.id,
        sku_id=sku.id,
        order_id=None,
        order_no="TEST-LOCK",
        source_order_type="stock_in",
        source_order_id=None,
        source_order_no="TEST-LOCK",
        vehicle_name=vehicle.model_name,
        sku_color=sku.color,
        supplier_name="测试供应商",
        handler_name="测试员",
        warehouse_name="主仓库",
        inbound_at=datetime.now(timezone.utc),
        status="in_stock",
    )
    db_session.add(unit)
    await db_session.flush()
    return unit


@pytest.mark.asyncio
async def test_lock_vehicle_units_by_frame_numbers_ignores_foreign_company_units(
    db_session: AsyncSession,
):
    current_owner_id = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")
    foreign_owner_id = uuid.uuid4()
    db_session.add(
        User(
            id=foreign_owner_id,
            username=f"foreign-lock-{foreign_owner_id.hex[:8]}",
            real_name="外部公司",
            role="超级管理员",
            status="启用",
        )
    )
    await _add_vehicle_unit(
        db_session,
        owner_user_id=foreign_owner_id,
        frame_number="LOCKFOREIGN000001",
    )

    units = await lock_vehicle_units_by_frame_numbers(
        db_session,
        ["LOCKFOREIGN000001"],
        owner_user_id=current_owner_id,
    )

    assert units == {}


@pytest.mark.asyncio
async def test_lock_vehicle_units_by_skus_ignores_foreign_company_units(
    db_session: AsyncSession,
):
    current_owner_id = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")
    foreign_owner_id = uuid.uuid4()
    db_session.add(
        User(
            id=foreign_owner_id,
            username=f"foreign-sku-lock-{foreign_owner_id.hex[:8]}",
            real_name="外部公司",
            role="超级管理员",
            status="启用",
        )
    )
    foreign_unit = await _add_vehicle_unit(
        db_session,
        owner_user_id=foreign_owner_id,
        frame_number="LOCKFOREIGN000002",
    )

    units = await lock_vehicle_units_by_skus(
        db_session,
        [foreign_unit.sku_id],
        owner_user_id=current_owner_id,
    )

    assert units == {}
