import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import distinct, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import BadRequestError, NotFoundError
from app.models.stock_in import StockInOrder, StockInOrderItem, StockMovement
from app.models.vehicle import Vehicle, VehicleSKU
from app.schemas.stock_in import (
    StockInMetaOut,
    StockInOrderDetailOut,
    StockInOrderItemInput,
    StockInOrderListResponse,
    StockInOrderSummaryOut,
    StockInOrderUpsert,
    StockInProductOption,
    StockInStatsOut,
)


class StockInService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_orders(
        self,
        status: str | None = None,
        supplier_name: str | None = None,
        search: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> StockInOrderListResponse:
        stmt = (
            select(StockInOrder)
            .options(selectinload(StockInOrder.items))
            .order_by(StockInOrder.inbound_at.desc(), StockInOrder.created_at.desc())
        )

        if status and status != "全部":
            stmt = stmt.where(StockInOrder.status == status)
        if supplier_name and supplier_name != "全部":
            stmt = stmt.where(StockInOrder.supplier_name == supplier_name)
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    StockInOrder.order_no.ilike(like),
                    StockInOrder.supplier_name.ilike(like),
                )
            )
        if start_date:
            stmt = stmt.where(StockInOrder.inbound_at >= start_date)
        if end_date:
            stmt = stmt.where(StockInOrder.inbound_at <= end_date)

        result = await self.db.execute(stmt)
        rows = list(result.scalars().all())
        total = len(rows)
        items = rows[skip : skip + limit]
        return StockInOrderListResponse(
            total=total,
            items=[StockInOrderSummaryOut.model_validate(row) for row in items],
        )

    async def get_order(self, order_id: uuid.UUID) -> StockInOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        return StockInOrderDetailOut.model_validate(order)

    async def create_draft(self, data: StockInOrderUpsert) -> StockInOrderDetailOut:
        order = StockInOrder(order_no=await self._generate_order_no())
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data, require_complete=False)
        await self.db.flush()
        return StockInOrderDetailOut.model_validate(await self._get_order_or_404(order.id))

    async def update_draft(
        self, order_id: uuid.UUID, data: StockInOrderUpsert
    ) -> StockInOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以编辑")
        await self._apply_upsert(order, data, require_complete=False)
        await self.db.flush()
        return StockInOrderDetailOut.model_validate(await self._get_order_or_404(order.id))

    async def confirm_new(self, data: StockInOrderUpsert) -> StockInOrderDetailOut:
        order = StockInOrder(order_no=await self._generate_order_no())
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data, require_complete=True)
        await self._confirm_order(order)
        await self.db.flush()
        return StockInOrderDetailOut.model_validate(await self._get_order_or_404(order.id))

    async def confirm_existing(
        self, order_id: uuid.UUID, data: StockInOrderUpsert | None = None
    ) -> StockInOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以确认入库")
        if data is not None:
            await self._apply_upsert(order, data, require_complete=True)
        else:
            self._ensure_confirmable(order)
        await self._confirm_order(order)
        await self.db.flush()
        return StockInOrderDetailOut.model_validate(await self._get_order_or_404(order.id))

    async def delete_draft(self, order_id: uuid.UUID) -> None:
        order = await self._get_order_or_404(order_id)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以删除")
        await self.db.delete(order)
        await self.db.flush()

    async def void_order(self, order_id: uuid.UUID) -> StockInOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        if order.status == "已作废":
            raise BadRequestError("该入库单已作废")

        if order.status == "草稿":
            order.status = "已作废"
            order.voided_at = datetime.now(timezone.utc)
            await self.db.flush()
            return StockInOrderDetailOut.model_validate(await self._get_order_or_404(order.id))

        sku_map = await self._load_current_skus([item.sku_id for item in order.items])
        for item in order.items:
            sku = sku_map.get(item.sku_id)
            if sku is None:
                raise BadRequestError("存在已失效的 SKU，无法作废该入库单")
            if sku.stock < item.quantity:
                raise BadRequestError(
                    f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 当前库存不足，无法回滚作废"
                )

        for item in order.items:
            sku = sku_map[item.sku_id]
            before = sku.stock
            sku.stock -= item.quantity
            self.db.add(
                StockMovement(
                    order_id=order.id,
                    order_no=order.order_no,
                    movement_type="入库作废",
                    vehicle_id=item.vehicle_id,
                    sku_id=item.sku_id,
                    vehicle_name=item.vehicle_name,
                    sku_color=item.sku_color,
                    quantity_before=before,
                    quantity_change=-item.quantity,
                    quantity_after=sku.stock,
                    unit_cost=item.unit_cost,
                    supplier_name=order.supplier_name,
                    handler_name=order.handler_name,
                    remark=item.remark or "入库单作废回滚库存",
                )
            )

        order.status = "已作废"
        order.voided_at = datetime.now(timezone.utc)
        await self.db.flush()
        return StockInOrderDetailOut.model_validate(await self._get_order_or_404(order.id))

    async def get_stats(self) -> StockInStatsOut:
        result = await self.db.execute(select(StockInOrder).options(selectinload(StockInOrder.items)))
        orders = list(result.scalars().all())
        now = datetime.now(timezone.utc)
        today = now.date()
        month_start = (now.year, now.month)

        today_confirmed_count = 0
        month_confirmed_quantity = 0
        draft_count = 0
        month_confirmed_amount = Decimal("0")

        for order in orders:
            if order.status == "草稿":
                draft_count += 1
                continue
            if order.status != "已入库":
                continue

            business_date = self._as_utc(order.inbound_at).date()
            if business_date == today:
                today_confirmed_count += 1
            if (business_date.year, business_date.month) == month_start:
                month_confirmed_quantity += order.total_quantity
                month_confirmed_amount += Decimal(str(order.total_amount))

        return StockInStatsOut(
            today_confirmed_count=today_confirmed_count,
            month_confirmed_quantity=month_confirmed_quantity,
            draft_count=draft_count,
            month_confirmed_amount=month_confirmed_amount,
        )

    async def get_meta(self) -> StockInMetaOut:
        supplier_result = await self.db.execute(
            select(distinct(StockInOrder.supplier_name))
            .where(StockInOrder.supplier_name.is_not(None))
            .order_by(StockInOrder.supplier_name)
        )
        handler_result = await self.db.execute(
            select(distinct(StockInOrder.handler_name))
            .where(StockInOrder.handler_name.is_not(None))
            .order_by(StockInOrder.handler_name)
        )
        vehicle_result = await self.db.execute(
            select(Vehicle).options(selectinload(Vehicle.skus)).order_by(Vehicle.brand, Vehicle.model_name)
        )
        vehicles = list(vehicle_result.scalars().all())

        product_options: list[StockInProductOption] = []
        for vehicle in vehicles:
            for sku in vehicle.skus:
                label = vehicle.model_name
                if sku.color:
                    label = f"{label} · {sku.color}"
                product_options.append(
                    StockInProductOption(
                        sku_id=sku.id,
                        vehicle_id=vehicle.id,
                        label=label,
                        brand=vehicle.brand,
                        model_name=vehicle.model_name,
                        vehicle_category=vehicle.vehicle_category,
                        vehicle_type=vehicle.vehicle_type,
                        battery_spec=vehicle.battery_spec,
                        color=sku.color,
                        current_stock=sku.stock,
                        default_unit_cost=vehicle.cost_price,
                    )
                )

        return StockInMetaOut(
            suppliers=[row for row in supplier_result.scalars().all() if row],
            handlers=[row for row in handler_result.scalars().all() if row],
            warehouses=["主仓库"],
            product_options=product_options,
        )

    async def _apply_upsert(
        self, order: StockInOrder, data: StockInOrderUpsert, require_complete: bool
    ) -> None:
        inbound_at = data.inbound_at or order.inbound_at or datetime.now(timezone.utc)
        order.inbound_at = self._as_utc(inbound_at)
        order.supplier_name = self._normalize_optional_text(data.supplier_name)
        order.handler_name = self._normalize_optional_text(data.handler_name)
        order.warehouse_name = data.warehouse_name or order.warehouse_name or "主仓库"
        order.remark = self._normalize_optional_text(data.remark)
        await self._replace_items(order, data.items)
        self._refresh_order_totals(order)
        if require_complete:
            self._ensure_confirmable(order)

    async def _replace_items(
        self, order: StockInOrder, items: list[StockInOrderItemInput]
    ) -> None:
        order.items.clear()
        await self.db.flush()

        if not items:
            return

        sku_ids = [item.sku_id for item in items]
        product_map = await self._load_product_snapshot_map(sku_ids)
        for index, item in enumerate(items):
            product = product_map.get(item.sku_id)
            if product is None:
                raise BadRequestError("存在无效的 SKU，无法保存入库单")

            unit_cost = item.unit_cost
            if unit_cost is None:
                unit_cost = product["default_unit_cost"]
            unit_cost = Decimal(str(unit_cost or 0))
            line_total = unit_cost * item.quantity
            frame_numbers = self._normalize_frame_numbers(item.frame_numbers)
            if frame_numbers and len(frame_numbers) != item.quantity:
                raise BadRequestError(
                    f"{product['vehicle_name']} 的车架号数量需与入库数量一致"
                )

            order.items.append(
                StockInOrderItem(
                    vehicle_id=product["vehicle_id"],
                    sku_id=item.sku_id,
                    vehicle_name=product["vehicle_name"],
                    brand=product["brand"],
                    vehicle_category=product["vehicle_category"],
                    vehicle_type=product["vehicle_type"],
                    battery_spec=product["battery_spec"],
                    sku_color=product["sku_color"],
                    quantity=item.quantity,
                    unit_cost=unit_cost,
                    line_total=line_total,
                    frame_numbers=frame_numbers,
                    remark=self._normalize_optional_text(item.remark),
                    sort_order=index,
                )
            )

    def _refresh_order_totals(self, order: StockInOrder) -> None:
        order.total_vehicle_types = len({item.vehicle_id for item in order.items})
        order.total_quantity = sum(item.quantity for item in order.items)
        order.total_amount = sum(
            (Decimal(str(item.line_total)) for item in order.items),
            start=Decimal("0"),
        )

    def _ensure_confirmable(self, order: StockInOrder) -> None:
        if not order.supplier_name:
            raise BadRequestError("确认入库前必须填写供应商")
        if not order.handler_name:
            raise BadRequestError("确认入库前必须填写经办人")
        if not order.items:
            raise BadRequestError("确认入库前至少需要一条明细")

    async def _confirm_order(self, order: StockInOrder) -> None:
        self._ensure_confirmable(order)
        sku_map = await self._load_current_skus([item.sku_id for item in order.items])
        for item in order.items:
            sku = sku_map.get(item.sku_id)
            if sku is None:
                raise BadRequestError("存在已失效的 SKU，无法确认入库")

        for item in order.items:
            sku = sku_map[item.sku_id]
            before = sku.stock
            sku.stock += item.quantity
            self.db.add(
                StockMovement(
                    order_id=order.id,
                    order_no=order.order_no,
                    movement_type="入库确认",
                    vehicle_id=item.vehicle_id,
                    sku_id=item.sku_id,
                    vehicle_name=item.vehicle_name,
                    sku_color=item.sku_color,
                    quantity_before=before,
                    quantity_change=item.quantity,
                    quantity_after=sku.stock,
                    unit_cost=item.unit_cost,
                    supplier_name=order.supplier_name,
                    handler_name=order.handler_name,
                    remark=item.remark or "确认入库",
                )
            )

        order.status = "已入库"
        order.confirmed_at = datetime.now(timezone.utc)
        order.voided_at = None

    async def _load_product_snapshot_map(self, sku_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
        result = await self.db.execute(
            select(VehicleSKU, Vehicle)
            .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
            .where(VehicleSKU.id.in_(sku_ids))
        )
        rows = result.all()
        return {
            sku.id: {
                "vehicle_id": vehicle.id,
                "vehicle_name": vehicle.model_name,
                "brand": vehicle.brand,
                "vehicle_category": vehicle.vehicle_category,
                "vehicle_type": vehicle.vehicle_type,
                "battery_spec": vehicle.battery_spec,
                "sku_color": sku.color,
                "default_unit_cost": vehicle.cost_price,
            }
            for sku, vehicle in rows
        }

    async def _load_current_skus(self, sku_ids: list[uuid.UUID]) -> dict[uuid.UUID, VehicleSKU]:
        result = await self.db.execute(select(VehicleSKU).where(VehicleSKU.id.in_(sku_ids)))
        rows = list(result.scalars().all())
        return {row.id: row for row in rows}

    async def _get_order_or_404(self, order_id: uuid.UUID) -> StockInOrder:
        result = await self.db.execute(
            select(StockInOrder)
            .options(selectinload(StockInOrder.items), selectinload(StockInOrder.movements))
            .where(StockInOrder.id == order_id)
        )
        order = result.scalar_one_or_none()
        if not order:
            raise NotFoundError("入库单")
        return order

    async def _generate_order_no(self) -> str:
        prefix = f"RK{datetime.now(timezone.utc):%Y%m%d}"
        result = await self.db.execute(
            select(StockInOrder.order_no)
            .where(StockInOrder.order_no.like(f"{prefix}%"))
            .order_by(StockInOrder.order_no.desc())
            .limit(1)
        )
        latest = result.scalar_one_or_none()
        if not latest:
            return f"{prefix}001"
        serial = int(latest[-3:]) + 1
        return f"{prefix}{serial:03d}"

    @staticmethod
    def _normalize_optional_text(value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @staticmethod
    def _normalize_frame_numbers(values: list[str] | None) -> list[str]:
        if not values:
            return []
        normalized: list[str] = []
        seen: set[str] = set()
        for value in values:
            stripped = value.strip()
            if not stripped:
                continue
            if stripped in seen:
                raise BadRequestError(f"车架号重复：{stripped}")
            seen.add(stripped)
            normalized.append(stripped)
        return normalized

    @staticmethod
    def _as_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
