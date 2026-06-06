import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.inventory.domain.warehouse import WarehouseStockBalance
from app.modules.procurement.domain.stock_in import VehicleUnit
from app.shared.web.exceptions import BadRequestError


@dataclass(frozen=True)
class SkuStockConsistency:
    sku_id: uuid.UUID
    sku_stock: int
    warehouse_stock: int
    tracked_stock: int
    untracked_stock: int
    status: str
    note: str | None


async def adjust_warehouse_stock(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
    sku_id: uuid.UUID,
    warehouse_name: str,
    quantity_delta: int,
    product_label: str | None = None,
) -> WarehouseStockBalance:
    balance = await lock_warehouse_stock_balance(
        db,
        owner_user_id=owner_user_id,
        sku_id=sku_id,
        warehouse_name=warehouse_name,
    )
    if balance is None:
        balance = WarehouseStockBalance(
            owner_user_id=owner_user_id,
            sku_id=sku_id,
            warehouse_name=warehouse_name,
            quantity=0,
        )
        db.add(balance)

    next_quantity = int(balance.quantity or 0) + int(quantity_delta)
    if next_quantity < 0:
        label = product_label or "所选商品"
        raise BadRequestError(f"{label} 在 {warehouse_name} 的仓库库存不足")

    balance.quantity = next_quantity
    await db.flush()
    return balance


async def lock_warehouse_stock_balance(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
    sku_id: uuid.UUID,
    warehouse_name: str,
) -> WarehouseStockBalance | None:
    result = await db.execute(
        select(WarehouseStockBalance)
        .where(
            WarehouseStockBalance.owner_user_id == owner_user_id,
            WarehouseStockBalance.sku_id == sku_id,
            WarehouseStockBalance.warehouse_name == warehouse_name,
        )
        .with_for_update()
    )
    return result.scalar_one_or_none()


async def get_warehouse_stock_quantity(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
    sku_id: uuid.UUID,
    warehouse_name: str,
) -> int:
    result = await db.execute(
        select(WarehouseStockBalance.quantity).where(
            WarehouseStockBalance.owner_user_id == owner_user_id,
            WarehouseStockBalance.sku_id == sku_id,
            WarehouseStockBalance.warehouse_name == warehouse_name,
        )
    )
    return int(result.scalar_one_or_none() or 0)


async def get_sku_stock_consistency(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
    sku_id: uuid.UUID,
) -> SkuStockConsistency:
    result = await db.execute(
        select(VehicleSKU, Vehicle)
        .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
        .where(VehicleSKU.id == sku_id, Vehicle.owner_user_id == owner_user_id)
    )
    row = result.one_or_none()
    if row is None:
        raise BadRequestError("所选 SKU 不存在或已失效")
    sku, vehicle = row

    warehouse_stock = await get_total_warehouse_stock_quantity(
        db,
        owner_user_id=owner_user_id,
        sku_id=sku_id,
    )
    tracked_stock = await get_tracked_stock_quantity(
        db,
        owner_user_id=owner_user_id,
        sku_id=sku_id,
    )
    sku_stock = int(sku.stock or 0)
    untracked_stock = max(sku_stock - tracked_stock, 0)

    status = "ok"
    note = None
    if warehouse_stock != sku_stock:
        status = "warehouse_mismatch"
        note = f"SKU 总库存为 {sku_stock}，仓库库存合计为 {warehouse_stock}，需要对账。"
    elif untracked_stock > 0:
        status = "legacy_untracked"
        label = vehicle.model_name if vehicle.product_type == "整车" else vehicle.product_type
        note = f"{label} 有 {untracked_stock} 件库存未绑定车架号，仍计入 SKU 和仓库库存。"

    return SkuStockConsistency(
        sku_id=sku_id,
        sku_stock=sku_stock,
        warehouse_stock=warehouse_stock,
        tracked_stock=tracked_stock,
        untracked_stock=untracked_stock,
        status=status,
        note=note,
    )


async def get_total_warehouse_stock_quantity(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
    sku_id: uuid.UUID,
) -> int:
    result = await db.execute(
        select(func.coalesce(func.sum(WarehouseStockBalance.quantity), 0)).where(
            WarehouseStockBalance.owner_user_id == owner_user_id,
            WarehouseStockBalance.sku_id == sku_id,
        )
    )
    return int(result.scalar_one() or 0)


async def get_tracked_stock_quantity(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
    sku_id: uuid.UUID,
) -> int:
    result = await db.execute(
        select(func.count(VehicleUnit.frame_number))
        .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
        .where(
            Vehicle.owner_user_id == owner_user_id,
            VehicleUnit.sku_id == sku_id,
            VehicleUnit.status == "in_stock",
        )
    )
    return int(result.scalar_one() or 0)
