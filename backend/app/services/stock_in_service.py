import uuid
from datetime import datetime, timezone
from decimal import Decimal
import re

from sqlalchemy import delete, distinct, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.core.exceptions import BadRequestError, NotFoundError
from app.models.counterparty import Counterparty
from app.models.stock_in import StockInOrder, StockInOrderItem, StockMovement, VehicleUnit
from app.models.user import User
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
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user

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
            .where(StockInOrder.owner_user_id == self.current_user.id)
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
        order = StockInOrder(order_no=await self._generate_order_no(), owner_user_id=self.current_user.id)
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
        order = StockInOrder(order_no=await self._generate_order_no(), owner_user_id=self.current_user.id)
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
        units_by_sku = await self._load_units_for_order(order.id)
        for item in order.items:
            sku = sku_map.get(item.sku_id)
            if sku is None:
                raise BadRequestError("存在已失效的 SKU，无法作废该入库单")
            order_units = units_by_sku.get(item.sku_id, [])
            if len(order_units) != item.quantity:
                raise BadRequestError(
                    f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 存在已出库或缺失的车辆，不能作废原入库单"
                )
            if any(unit.status != "in_stock" for unit in order_units):
                raise BadRequestError(
                    f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 存在已出库车辆，不能作废原入库单"
                )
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

        for units in units_by_sku.values():
            for unit in units:
                unit.status = "voided"
                unit.voided_at = datetime.now(timezone.utc)

        order.status = "已作废"
        order.voided_at = datetime.now(timezone.utc)
        await self.db.flush()
        return StockInOrderDetailOut.model_validate(await self._get_order_or_404(order.id))

    async def get_stats(self) -> StockInStatsOut:
        result = await self.db.execute(
            select(StockInOrder)
            .where(StockInOrder.owner_user_id == self.current_user.id)
            .options(selectinload(StockInOrder.items))
        )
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
            select(Counterparty)
            .where(Counterparty.owner_user_id == self.current_user.id, Counterparty.status == "启用")
            .order_by(Counterparty.name)
        )
        handler_result = await self.db.execute(
            select(distinct(StockInOrder.handler_name))
            .where(
                StockInOrder.owner_user_id == self.current_user.id,
                StockInOrder.handler_name.is_not(None),
            )
            .order_by(StockInOrder.handler_name)
        )
        vehicle_result = await self.db.execute(
            select(Vehicle)
            .where(Vehicle.owner_user_id == self.current_user.id)
            .options(selectinload(Vehicle.skus))
            .order_by(Vehicle.brand, Vehicle.model_name)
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

        suppliers = {
            row.name
            for row in supplier_result.scalars().all()
            if "供应商" in (row.roles or [])
        }

        return StockInMetaOut(
            suppliers=sorted(suppliers),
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
        order.attachments = [attachment.model_dump() for attachment in data.attachments]
        await self._replace_items(order, data.items, require_complete=require_complete)
        self._refresh_order_totals(order)
        if require_complete:
            self._ensure_confirmable(order)

    async def _replace_items(
        self,
        order: StockInOrder,
        items: list[StockInOrderItemInput],
        require_complete: bool,
    ) -> None:
        if order.id is not None:
            await self.db.execute(
                delete(StockInOrderItem).where(StockInOrderItem.order_id == order.id)
            )
            await self.db.flush()

        # Avoid async lazy-loading on a fresh order relationship.
        set_committed_value(order, "items", [])

        if not items:
            return

        sku_ids = [item.sku_id for item in items]
        product_map = await self._load_product_snapshot_map(sku_ids)
        seen_frame_numbers: set[str] = set()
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
            if require_complete and not frame_numbers:
                raise BadRequestError(
                    f"{product['vehicle_name']} 必须录入车架号后才能确认入库"
                )
            if frame_numbers:
                self._validate_frame_numbers(
                    frame_numbers=frame_numbers,
                    vehicle_name=product["vehicle_name"],
                    vehicle_category=product["vehicle_category"],
                )
            if require_complete and len(frame_numbers) != item.quantity:
                raise BadRequestError(
                    f"{product['vehicle_name']} 的车架号数量需与入库数量一致"
                )
            if not require_complete and len(frame_numbers) > item.quantity:
                raise BadRequestError(
                    f"{product['vehicle_name']} 的车架号数量不能超过入库数量"
                )
            duplicate_in_payload = next(
                (frame_number for frame_number in frame_numbers if frame_number in seen_frame_numbers),
                None,
            )
            if duplicate_in_payload:
                raise BadRequestError(f"车架号重复：{duplicate_in_payload}")
            seen_frame_numbers.update(frame_numbers)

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

        await self._ensure_frame_numbers_unique(
            frame_numbers=seen_frame_numbers,
            exclude_order_id=order.id,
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
        await self._validate_order_frame_numbers(order)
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

        await self._upsert_vehicle_units(order)
        order.status = "已入库"
        order.confirmed_at = datetime.now(timezone.utc)
        order.voided_at = None

    async def _load_product_snapshot_map(self, sku_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
        result = await self.db.execute(
            select(VehicleSKU, Vehicle)
            .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
            .where(VehicleSKU.id.in_(sku_ids), Vehicle.owner_user_id == self.current_user.id)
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
        result = await self.db.execute(
            select(VehicleSKU)
            .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
            .where(VehicleSKU.id.in_(sku_ids), Vehicle.owner_user_id == self.current_user.id)
        )
        rows = list(result.scalars().all())
        return {row.id: row for row in rows}

    async def _load_units_for_order(self, order_id: uuid.UUID) -> dict[uuid.UUID, list[VehicleUnit]]:
        result = await self.db.execute(
            select(VehicleUnit)
            .where(VehicleUnit.order_id == order_id)
            .order_by(VehicleUnit.frame_number.asc())
        )
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in result.scalars().all():
            grouped.setdefault(row.sku_id, []).append(row)
        return grouped

    async def _get_order_or_404(self, order_id: uuid.UUID) -> StockInOrder:
        result = await self.db.execute(
            select(StockInOrder)
            .options(selectinload(StockInOrder.items), selectinload(StockInOrder.movements))
            .where(StockInOrder.id == order_id, StockInOrder.owner_user_id == self.current_user.id)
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
            stripped = value.strip().upper()
            if not stripped:
                continue
            if stripped in seen:
                raise BadRequestError(f"车架号重复：{stripped}")
            seen.add(stripped)
            normalized.append(stripped)
        return normalized

    @staticmethod
    def _validate_frame_numbers(
        frame_numbers: list[str],
        vehicle_name: str,
        vehicle_category: str,
    ) -> None:
        if not frame_numbers:
            return

        expected_length = 17 if vehicle_category == "三轮车" else 15 if vehicle_category == "两轮车" else None
        for frame_number in frame_numbers:
            if re.fullmatch(r"[A-Z0-9]+", frame_number) is None:
                raise BadRequestError(f"{vehicle_name} 的车架号只能包含英文字母和数字")
            if expected_length is not None and len(frame_number) != expected_length:
                raise BadRequestError(
                    f"{vehicle_name} 的车架号长度不正确：{vehicle_category}必须为 {expected_length} 位"
                )

    async def _ensure_frame_numbers_unique(
        self,
        frame_numbers: set[str],
        exclude_order_id: uuid.UUID | None = None,
    ) -> None:
        if not frame_numbers:
            return

        stmt = select(VehicleUnit).where(VehicleUnit.frame_number.in_(frame_numbers))
        if exclude_order_id is not None:
            stmt = stmt.where(VehicleUnit.order_id != exclude_order_id)

        result = await self.db.execute(stmt)
        rows = list(result.scalars().all())
        for row in rows:
            raise BadRequestError(f"车架号已存在：{row.frame_number}")

    async def _validate_order_frame_numbers(self, order: StockInOrder) -> None:
        frame_numbers_seen: set[str] = set()
        for item in order.items:
            if not item.frame_numbers:
                raise BadRequestError(f"{item.vehicle_name} 确认入库前必须录入车架号")
            self._validate_frame_numbers(
                frame_numbers=item.frame_numbers,
                vehicle_name=item.vehicle_name,
                vehicle_category=item.vehicle_category,
            )
            if len(item.frame_numbers) != item.quantity:
                raise BadRequestError(f"{item.vehicle_name} 的车架号数量需与入库数量一致")
            duplicate = next(
                (frame_number for frame_number in item.frame_numbers if frame_number in frame_numbers_seen),
                None,
            )
            if duplicate:
                raise BadRequestError(f"车架号重复：{duplicate}")
            frame_numbers_seen.update(item.frame_numbers)

        await self._ensure_frame_numbers_unique(
            frame_numbers=frame_numbers_seen,
            exclude_order_id=order.id,
        )

    async def _upsert_vehicle_units(self, order: StockInOrder) -> None:
        frame_numbers = {
            frame_number
            for item in order.items
            for frame_number in item.frame_numbers
        }
        if not frame_numbers:
            return

        result = await self.db.execute(
            select(VehicleUnit).where(VehicleUnit.frame_number.in_(frame_numbers))
        )
        existing_units = {unit.frame_number: unit for unit in result.scalars().all()}

        for item in order.items:
            for frame_number in item.frame_numbers:
                existing = existing_units.get(frame_number)
                if existing is None:
                    self.db.add(
                        VehicleUnit(
                            frame_number=frame_number,
                            vehicle_id=item.vehicle_id,
                            sku_id=item.sku_id,
                            order_id=order.id,
                            order_no=order.order_no,
                            vehicle_name=item.vehicle_name,
                            sku_color=item.sku_color,
                            supplier_name=order.supplier_name,
                            handler_name=order.handler_name,
                            warehouse_name=order.warehouse_name,
                            inbound_at=order.inbound_at,
                            status="in_stock",
                            voided_at=None,
                        )
                    )
                    continue

                existing.vehicle_id = item.vehicle_id
                existing.sku_id = item.sku_id
                existing.order_id = order.id
                existing.order_no = order.order_no
                existing.vehicle_name = item.vehicle_name
                existing.sku_color = item.sku_color
                existing.supplier_name = order.supplier_name
                existing.handler_name = order.handler_name
                existing.warehouse_name = order.warehouse_name
                existing.inbound_at = order.inbound_at
                existing.status = "in_stock"
                existing.voided_at = None

    @staticmethod
    def _as_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
