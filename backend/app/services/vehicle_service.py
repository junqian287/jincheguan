import uuid
from typing import Literal

from sqlalchemy import distinct, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import BadRequestError, NotFoundError
from app.models.stock_in import StockInOrderItem
from app.models.vehicle import Vehicle, VehicleSKU, VehicleTypeOrder
from app.schemas.vehicle import (
    LOW_STOCK_THRESHOLD,
    VEHICLE_TYPE_OPTIONS,
    StockStatsOut,
    VehicleCreate,
    VehicleListResponse,
    VehicleOut,
    VehicleTypeOrderItem,
    VehicleTypeOrderUpdateItem,
    VehicleUpdate,
)

StockFilter = Literal["全部", "库存正常", "低库存", "缺货"]
StatusFilter = Literal["全部", "在售", "停售"]


class VehicleService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_vehicles(
        self,
        brand: str | None = None,
        status: StatusFilter = "全部",
        vehicle_category: str | None = None,
        vehicle_type: str | None = None,
        stock_status: StockFilter = "全部",
        search: str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> VehicleListResponse:
        stmt = select(Vehicle).options(selectinload(Vehicle.skus))

        if brand and brand != "全部":
            stmt = stmt.where(Vehicle.brand == brand)
        if status != "全部":
            stmt = stmt.where(Vehicle.status == status)
        if vehicle_category and vehicle_category != "全部":
            stmt = stmt.where(Vehicle.vehicle_category == vehicle_category)
        if vehicle_type and vehicle_type != "全部":
            stmt = stmt.where(Vehicle.vehicle_type == vehicle_type)
        if search:
            stmt = stmt.where(Vehicle.model_name.ilike(f"%{search}%"))

        result = await self.db.execute(stmt)
        all_rows: list[Vehicle] = list(result.scalars().all())

        # 库存状态过滤（基于所有 SKU 库存总和 + 车型预警值）
        if stock_status == "缺货":
            all_rows = [v for v in all_rows if sum(s.stock for s in v.skus) == 0]
        elif stock_status == "低库存":
            all_rows = [
                v for v in all_rows
                if 0 < sum(s.stock for s in v.skus) <= v.stock_warning
            ]
        elif stock_status == "库存正常":
            all_rows = [v for v in all_rows if sum(s.stock for s in v.skus) > v.stock_warning]

        total = len(all_rows)
        items = all_rows[skip: skip + limit]

        return VehicleListResponse(
            total=total,
            items=[VehicleOut.model_validate(v) for v in items],
        )

    async def get_vehicle(self, vehicle_id: uuid.UUID) -> VehicleOut:
        vehicle = await self._get_or_404(vehicle_id)
        return VehicleOut.model_validate(vehicle)

    async def create_vehicle(self, data: VehicleCreate) -> VehicleOut:
        vehicle = Vehicle(
            brand=data.brand,
            model_name=data.model_name,
            vehicle_category=data.vehicle_category,
            vehicle_type=data.vehicle_type,
            motor_power=data.motor_power,
            battery_spec=data.battery_spec,
            cost_price=data.cost_price,
            sale_price=data.sale_price,
            wholesale_price=data.wholesale_price,
            image_url=data.image_url,
            status=data.status,
        )
        self.db.add(vehicle)
        await self.db.flush()  # 获取 vehicle.id

        for sku_data in data.skus:
            sku = VehicleSKU(vehicle_id=vehicle.id, **sku_data.model_dump())
            self.db.add(sku)

        await self.db.flush()
        await self.db.refresh(vehicle)
        # 手动加载 skus（refresh 不自动 selectin）
        await self.db.execute(
            select(VehicleSKU).where(VehicleSKU.vehicle_id == vehicle.id)
        )
        return VehicleOut.model_validate(await self._get_or_404(vehicle.id))

    async def update_vehicle(
        self, vehicle_id: uuid.UUID, data: VehicleUpdate
    ) -> VehicleOut:
        vehicle = await self._get_or_404(vehicle_id)
        update_fields = data.model_dump(exclude_unset=True, exclude={"skus"})
        for field, value in update_fields.items():
            setattr(vehicle, field, value)

        # 传入 skus 则全量替换
        if data.skus is not None:
            await self._ensure_vehicle_skus_mutable(vehicle.id)
            for sku in list(vehicle.skus):
                await self.db.delete(sku)
            await self.db.flush()
            for sku_data in data.skus:
                sku = VehicleSKU(vehicle_id=vehicle.id, **sku_data.model_dump())
                self.db.add(sku)

        await self.db.flush()
        return VehicleOut.model_validate(await self._get_or_404(vehicle.id))

    async def delete_vehicle(self, vehicle_id: uuid.UUID) -> None:
        vehicle = await self._get_or_404(vehicle_id)
        await self._ensure_vehicle_deletable(vehicle.id)
        await self.db.delete(vehicle)
        await self.db.flush()

    async def get_stock_stats(self) -> StockStatsOut:
        stmt = select(Vehicle).options(selectinload(Vehicle.skus))
        result = await self.db.execute(stmt)
        vehicles: list[Vehicle] = list(result.scalars().all())

        total_models = len(vehicles)
        total_stock = 0
        low_stock_models = 0
        out_of_stock_models = 0

        for v in vehicles:
            stock = sum(s.stock for s in v.skus)
            total_stock += stock
            if stock == 0:
                out_of_stock_models += 1
            elif stock <= v.stock_warning:
                low_stock_models += 1

        return StockStatsOut(
            total_models=total_models,
            total_stock=total_stock,
            low_stock_models=low_stock_models,
            out_of_stock_models=out_of_stock_models,
        )

    async def adjust_stock(self, sku_id: uuid.UUID, delta: int) -> VehicleOut:
        result = await self.db.execute(
            select(VehicleSKU).where(VehicleSKU.id == sku_id)
        )
        sku = result.scalar_one_or_none()
        if not sku:
            raise NotFoundError("SKU")
        new_stock = sku.stock + delta
        if new_stock < 0:
            raise ValueError("库存不能为负数")
        sku.stock = new_stock
        await self.db.flush()
        return VehicleOut.model_validate(await self._get_or_404(sku.vehicle_id))

    async def list_brands(self) -> list[str]:
        result = await self.db.execute(
            select(distinct(Vehicle.brand)).order_by(Vehicle.brand)
        )
        return list(result.scalars().all())

    async def list_vehicle_type_orders(self) -> list[VehicleTypeOrderItem]:
        await self._ensure_vehicle_type_orders()
        result = await self.db.execute(
            select(VehicleTypeOrder).order_by(VehicleTypeOrder.sort_order, VehicleTypeOrder.key)
        )
        rows = list(result.scalars().all())
        return [
            VehicleTypeOrderItem(
                key=row.key,
                label=row.label,
                sort_order=row.sort_order,
            )
            for row in rows
        ]

    async def update_vehicle_type_orders(
        self, items: list[VehicleTypeOrderUpdateItem]
    ) -> list[VehicleTypeOrderItem]:
        await self._ensure_vehicle_type_orders()

        payload_by_key = {item.key: item.sort_order for item in items}
        if set(payload_by_key) != set(VEHICLE_TYPE_OPTIONS):
            raise ValueError("车型分类顺序配置不完整")

        result = await self.db.execute(select(VehicleTypeOrder))
        rows = {row.key: row for row in result.scalars().all()}
        for key, sort_order in payload_by_key.items():
            rows[key].sort_order = sort_order

        await self.db.flush()
        return await self.list_vehicle_type_orders()

    async def _ensure_vehicle_type_orders(self) -> None:
        result = await self.db.execute(select(VehicleTypeOrder))
        rows = {row.key: row for row in result.scalars().all()}
        changed = False

        for index, key in enumerate(VEHICLE_TYPE_OPTIONS):
            if key not in rows:
                self.db.add(
                    VehicleTypeOrder(key=key, label=key, sort_order=index)
                )
                changed = True

        if changed:
            await self.db.flush()

    async def _get_or_404(self, vehicle_id: uuid.UUID) -> Vehicle:
        result = await self.db.execute(
            select(Vehicle)
            .options(selectinload(Vehicle.skus))
            .where(Vehicle.id == vehicle_id)
        )
        vehicle = result.scalar_one_or_none()
        if not vehicle:
            raise NotFoundError("车型")
        return vehicle

    async def _ensure_vehicle_skus_mutable(self, vehicle_id: uuid.UUID) -> None:
        result = await self.db.execute(
            select(StockInOrderItem.id)
            .where(StockInOrderItem.vehicle_id == vehicle_id)
            .limit(1)
        )
        if result.scalar_one_or_none() is not None:
            raise BadRequestError("该车型已有入库记录，不能直接重建 SKU，请仅修改非 SKU 信息")

    async def _ensure_vehicle_deletable(self, vehicle_id: uuid.UUID) -> None:
        result = await self.db.execute(
            select(StockInOrderItem.id)
            .where(StockInOrderItem.vehicle_id == vehicle_id)
            .limit(1)
        )
        if result.scalar_one_or_none() is not None:
            raise BadRequestError("该车型已有入库记录，不能删除")
