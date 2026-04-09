import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import delete, distinct, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.core.exceptions import BadRequestError, NotFoundError
from app.models.counterparty import Counterparty
from app.models.sales_return import SalesReturnOrder, SalesReturnOrderItem
from app.models.stock_out import StockOutOrder
from app.models.stock_in import VehicleUnit
from app.models.user import User
from app.models.vehicle import Vehicle, VehicleSKU
from app.schemas.sales_return import (
    SalesReturnMetaOut,
    SalesReturnOrderDetailOut,
    SalesReturnOrderItemInput,
    SalesReturnOrderListResponse,
    SalesReturnOrderSummaryOut,
    SalesReturnSourceOrderOption,
    SalesReturnOrderUpsert,
    SalesReturnProductOption,
    SalesReturnStatsOut,
)


class SalesReturnService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user

    async def list_orders(
        self,
        status: str | None = None,
        customer_name: str | None = None,
        search: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> SalesReturnOrderListResponse:
        stmt = (
            select(SalesReturnOrder)
            .options(selectinload(SalesReturnOrder.items))
            .where(SalesReturnOrder.owner_user_id == self.current_user.id)
            .order_by(SalesReturnOrder.return_at.desc(), SalesReturnOrder.created_at.desc())
        )
        if status and status != "全部":
            stmt = stmt.where(SalesReturnOrder.status == status)
        if customer_name and customer_name != "全部":
            stmt = stmt.where(SalesReturnOrder.customer_name == customer_name)
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(SalesReturnOrder.order_no.ilike(like), SalesReturnOrder.customer_name.ilike(like))
            )
        if start_date:
            stmt = stmt.where(SalesReturnOrder.return_at >= start_date)
        if end_date:
            stmt = stmt.where(SalesReturnOrder.return_at <= end_date)
        result = await self.db.execute(stmt)
        rows = list(result.scalars().all())
        total = len(rows)
        return SalesReturnOrderListResponse(
            total=total,
            items=[SalesReturnOrderSummaryOut.model_validate(row) for row in rows[skip : skip + limit]],
        )

    async def get_order(self, order_id: uuid.UUID) -> SalesReturnOrderDetailOut:
        return SalesReturnOrderDetailOut.model_validate(await self._get_order_or_404(order_id))

    async def create_draft(self, data: SalesReturnOrderUpsert) -> SalesReturnOrderDetailOut:
        order = SalesReturnOrder(order_no=await self._generate_order_no(), owner_user_id=self.current_user.id)
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data)
        await self.db.flush()
        return await self.get_order(order.id)

    async def confirm_new(self, data: SalesReturnOrderUpsert) -> SalesReturnOrderDetailOut:
        order = SalesReturnOrder(order_no=await self._generate_order_no(), owner_user_id=self.current_user.id)
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data)
        await self._confirm_order(order)
        await self.db.flush()
        return await self.get_order(order.id)

    async def update_draft(self, order_id: uuid.UUID, data: SalesReturnOrderUpsert) -> SalesReturnOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以编辑")
        await self._apply_upsert(order, data)
        await self.db.flush()
        return await self.get_order(order.id)

    async def confirm_existing(
        self, order_id: uuid.UUID, data: SalesReturnOrderUpsert | None = None
    ) -> SalesReturnOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以确认退货")
        if data is not None:
            await self._apply_upsert(order, data)
        self._ensure_confirmable(order)
        await self._confirm_order(order)
        await self.db.flush()
        return await self.get_order(order.id)

    async def delete_draft(self, order_id: uuid.UUID) -> None:
        order = await self._get_order_or_404(order_id)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以删除")
        await self.db.delete(order)
        await self.db.flush()

    async def void_order(self, order_id: uuid.UUID) -> SalesReturnOrderDetailOut:
        raise BadRequestError("销售退货单不允许作废")

    async def get_stats(self) -> SalesReturnStatsOut:
        result = await self.db.execute(select(SalesReturnOrder).where(SalesReturnOrder.owner_user_id == self.current_user.id))
        orders = list(result.scalars().all())
        now = datetime.now(timezone.utc)
        today = now.date()
        month_start = (now.year, now.month)
        today_return_count = 0
        month_return_quantity = 0
        draft_count = 0
        month_return_amount = Decimal("0")
        for order in orders:
            if order.status == "草稿":
                draft_count += 1
                continue
            if order.status != "已退货":
                continue
            business_date = self._as_utc(order.return_at).date()
            if business_date == today:
                today_return_count += 1
            if (business_date.year, business_date.month) == month_start:
                month_return_quantity += order.total_quantity
                month_return_amount += Decimal(str(order.total_amount))
        return SalesReturnStatsOut(
            today_return_count=today_return_count,
            month_return_quantity=month_return_quantity,
            draft_count=draft_count,
            month_return_amount=month_return_amount,
        )

    async def get_meta(self, customer_name: str | None = None) -> SalesReturnMetaOut:
        customer_result = await self.db.execute(
            select(Counterparty)
            .where(Counterparty.owner_user_id == self.current_user.id, Counterparty.status == "启用")
            .order_by(Counterparty.name)
        )
        handler_result = await self.db.execute(
            select(distinct(SalesReturnOrder.handler_name))
            .where(SalesReturnOrder.owner_user_id == self.current_user.id, SalesReturnOrder.handler_name.is_not(None))
            .order_by(SalesReturnOrder.handler_name)
        )
        normalized_customer_name = self._normalize_optional_text(customer_name)
        available_units = (
            await self._load_current_returnable_units_by_sku(normalized_customer_name)
            if normalized_customer_name
            else await self._load_outbound_units_by_sku()
        )
        returnable_orders = (
            await self._load_returnable_orders(normalized_customer_name)
            if normalized_customer_name
            else []
        )
        vehicle_result = await self.db.execute(
            select(Vehicle)
            .where(Vehicle.owner_user_id == self.current_user.id)
            .options(selectinload(Vehicle.skus))
            .order_by(Vehicle.brand, Vehicle.model_name)
        )
        vehicles = list(vehicle_result.scalars().all())
        product_options: list[SalesReturnProductOption] = []
        for vehicle in vehicles:
            for sku in vehicle.skus:
                label = vehicle.model_name
                if sku.color:
                    label = f"{label} · {sku.color}"
                sku_units = available_units.get(sku.id, [])
                if normalized_customer_name and not sku_units:
                    continue
                product_options.append(
                    SalesReturnProductOption(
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
                        tracked_stock=len(sku_units),
                        available_frame_numbers=[unit.frame_number for unit in sku_units],
                        default_unit_price=vehicle.wholesale_price or vehicle.sale_price,
                    )
                )
        customers = {
            row.name
            for row in customer_result.scalars().all()
            if "客户" in (row.roles or []) or "经销商" in (row.roles or [])
        }
        return SalesReturnMetaOut(
            customers=sorted(customers),
            handlers=[row for row in handler_result.scalars().all() if row],
            warehouses=["主仓库"],
            product_options=product_options,
            returnable_orders=returnable_orders,
        )

    async def _load_current_returnable_units_by_sku(
        self, customer_name: str | None
    ) -> dict[uuid.UUID, list[VehicleUnit]]:
        stmt = (
            select(VehicleUnit)
            .where(VehicleUnit.status == "out_stock")
            .order_by(VehicleUnit.outbound_at.asc(), VehicleUnit.frame_number.asc())
        )
        if customer_name:
            stmt = stmt.where(VehicleUnit.customer_name == customer_name)
        result = await self.db.execute(stmt)
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in result.scalars().all():
            grouped.setdefault(row.sku_id, []).append(row)
        return grouped

    async def _load_returnable_orders(self, customer_name: str) -> list[SalesReturnSourceOrderOption]:
        result = await self.db.execute(
            select(VehicleUnit)
            .where(
                VehicleUnit.status == "out_stock",
                VehicleUnit.customer_name == customer_name,
                VehicleUnit.outbound_order_id.is_not(None),
            )
            .order_by(VehicleUnit.outbound_at.desc(), VehicleUnit.frame_number.asc())
        )
        units = list(result.scalars().all())
        order_ids = {unit.outbound_order_id for unit in units if unit.outbound_order_id is not None}
        if not order_ids:
            return []
        order_result = await self.db.execute(
            select(StockOutOrder)
            .options(selectinload(StockOutOrder.items))
            .where(
                StockOutOrder.owner_user_id == self.current_user.id,
                StockOutOrder.id.in_(order_ids),
                StockOutOrder.status == "已出库",
            )
            .order_by(StockOutOrder.outbound_at.desc(), StockOutOrder.created_at.desc())
        )
        orders = list(order_result.scalars().all())
        units_by_order_and_sku: dict[tuple[uuid.UUID, uuid.UUID], list[VehicleUnit]] = {}
        for unit in units:
            if unit.outbound_order_id is None:
                continue
            units_by_order_and_sku.setdefault((unit.outbound_order_id, unit.sku_id), []).append(unit)
        options: list[SalesReturnSourceOrderOption] = []
        for order in orders:
            returnable_items: list[SalesReturnSourceOrderOption.ReturnableItem] = []
            for item in order.items:
                current_units = units_by_order_and_sku.get((order.id, item.sku_id), [])
                if not current_units:
                    continue
                label = item.vehicle_name
                if item.sku_color:
                    label = f"{label} · {item.sku_color}"
                returnable_items.append(
                    SalesReturnSourceOrderOption.ReturnableItem(
                        vehicle_id=item.vehicle_id,
                        sku_id=item.sku_id,
                        vehicle_name=item.vehicle_name,
                        sku_color=item.sku_color,
                        label=label,
                        unit_price=Decimal(str(item.unit_price)),
                        frame_numbers=[unit.frame_number for unit in current_units],
                    )
                )
            if not returnable_items:
                continue
            options.append(
                SalesReturnSourceOrderOption(
                    id=order.id,
                    order_no=order.order_no,
                    outbound_at=order.outbound_at,
                    total_quantity=order.total_quantity,
                    total_amount=Decimal(str(order.total_amount)),
                    special_status="无",
                    items=returnable_items,
                )
            )
        return options

    async def _apply_upsert(self, order: SalesReturnOrder, data: SalesReturnOrderUpsert) -> None:
        return_at = data.return_at or order.return_at or datetime.now(timezone.utc)
        order.return_at = self._as_utc(return_at)
        order.source_stock_out_order_id = data.source_stock_out_order_id
        order.source_stock_out_order_no = self._normalize_optional_text(data.source_stock_out_order_no)
        order.customer_name = self._normalize_optional_text(data.customer_name)
        order.handler_name = self._normalize_optional_text(data.handler_name)
        order.warehouse_name = data.warehouse_name or order.warehouse_name or "主仓库"
        order.remark = self._normalize_optional_text(data.remark)
        if order.source_stock_out_order_id is not None:
            source_order = await self.db.get(StockOutOrder, order.source_stock_out_order_id)
            if source_order is None or source_order.owner_user_id != self.current_user.id:
                raise BadRequestError("关联的销售出库单不存在")
            order.source_stock_out_order_no = source_order.order_no
            if source_order.customer_name and order.customer_name and source_order.customer_name != order.customer_name:
                raise BadRequestError("退货客户必须与销售出库单客户一致")
            order.customer_name = source_order.customer_name or order.customer_name
            self._validate_source_order_items(source_order, data.items)
        await self._replace_items(order, data.items)
        self._refresh_order_totals(order)

    def _validate_source_order_items(self, source_order: StockOutOrder, items: list[SalesReturnOrderItemInput]) -> None:
        source_frames_by_sku: dict[uuid.UUID, set[str]] = {}
        for item in source_order.items:
            source_frames_by_sku.setdefault(item.sku_id, set()).update(item.frame_numbers or [])
        for item in items:
            allowed_frames = source_frames_by_sku.get(item.sku_id)
            if not allowed_frames:
                raise BadRequestError("退货商品不属于所选销售出库单")
            frame_numbers = self._normalize_frame_numbers(item.frame_numbers)
            invalid = next((frame for frame in frame_numbers if frame not in allowed_frames), None)
            if invalid:
                raise BadRequestError(f"车架号不属于所选销售出库单：{invalid}")

    async def _replace_items(self, order: SalesReturnOrder, items: list[SalesReturnOrderItemInput]) -> None:
        if order.id is not None:
            await self.db.execute(delete(SalesReturnOrderItem).where(SalesReturnOrderItem.order_id == order.id))
            await self.db.flush()
        set_committed_value(order, "items", [])
        if not items:
            return
        product_map = await self._load_product_snapshot_map([item.sku_id for item in items])
        seen_frame_numbers: set[str] = set()
        for index, item in enumerate(items):
            product = product_map.get(item.sku_id)
            if product is None:
                raise BadRequestError("存在无效的 SKU，无法保存销售退货单")
            frame_numbers = self._normalize_frame_numbers(item.frame_numbers)
            duplicate = next((x for x in frame_numbers if x in seen_frame_numbers), None)
            if duplicate:
                raise BadRequestError(f"车架号重复：{duplicate}")
            seen_frame_numbers.update(frame_numbers)
            unit_price = Decimal(str(item.unit_price or product["default_unit_price"] or 0))
            order.items.append(
                SalesReturnOrderItem(
                    vehicle_id=product["vehicle_id"],
                    sku_id=item.sku_id,
                    vehicle_name=product["vehicle_name"],
                    brand=product["brand"],
                    vehicle_category=product["vehicle_category"],
                    vehicle_type=product["vehicle_type"],
                    battery_spec=product["battery_spec"],
                    sku_color=product["sku_color"],
                    quantity=item.quantity,
                    unit_price=unit_price,
                    line_total=unit_price * item.quantity,
                    frame_numbers=frame_numbers,
                    remark=self._normalize_optional_text(item.remark),
                    sort_order=index,
                )
            )

    def _refresh_order_totals(self, order: SalesReturnOrder) -> None:
        order.total_vehicle_types = len({item.vehicle_id for item in order.items})
        order.total_quantity = sum(item.quantity for item in order.items)
        order.total_amount = sum((Decimal(str(item.line_total)) for item in order.items), start=Decimal("0"))

    def _ensure_confirmable(self, order: SalesReturnOrder) -> None:
        if not order.source_stock_out_order_id:
            raise BadRequestError("确认退货前必须选择销售出库单")
        if not order.customer_name:
            raise BadRequestError("确认退货前必须填写客户")
        if not order.handler_name:
            raise BadRequestError("确认退货前必须填写经办人")
        if not order.items:
            raise BadRequestError("确认退货前至少需要一条明细")

    async def _confirm_order(self, order: SalesReturnOrder) -> None:
        self._ensure_confirmable(order)
        sku_map = await self._load_current_skus([item.sku_id for item in order.items])
        units_by_sku = await self._load_outbound_units([item.sku_id for item in order.items])
        for item in order.items:
            sku = sku_map.get(item.sku_id)
            if sku is None:
                raise BadRequestError("存在已失效的 SKU，无法确认退货")
            if len(item.frame_numbers) != item.quantity:
                raise BadRequestError(f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 选择的车架号数量必须与退货数量一致")
            available_units_map = {unit.frame_number: unit for unit in units_by_sku.get(item.sku_id, [])}
            missing = next((f for f in item.frame_numbers if f not in available_units_map), None)
            if missing:
                raise BadRequestError(f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 车架号不可退货：{missing}")
            if order.source_stock_out_order_id is not None:
                wrong_source = next(
                    (
                        frame_number
                        for frame_number in item.frame_numbers
                        if available_units_map[frame_number].outbound_order_id != order.source_stock_out_order_id
                    ),
                    None,
                )
                if wrong_source:
                    raise BadRequestError(f"车架号不属于所选销售出库单：{wrong_source}")
        for item in order.items:
            sku = sku_map[item.sku_id]
            available_units_map = {unit.frame_number: unit for unit in units_by_sku.get(item.sku_id, [])}
            units = [available_units_map[f] for f in item.frame_numbers]
            sku.stock += item.quantity
            for unit in units:
                unit.status = "in_stock"
                unit.outbound_order_id = None
                unit.outbound_order_no = None
                unit.outbound_type = None
                unit.customer_name = None
                unit.outbound_at = None
        order.status = "已退货"
        order.confirmed_at = datetime.now(timezone.utc)
        order.voided_at = None

    async def _load_product_snapshot_map(self, sku_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
        result = await self.db.execute(
            select(VehicleSKU, Vehicle)
            .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
            .where(VehicleSKU.id.in_(sku_ids), Vehicle.owner_user_id == self.current_user.id)
        )
        return {
            sku.id: {
                "vehicle_id": vehicle.id,
                "vehicle_name": vehicle.model_name,
                "brand": vehicle.brand,
                "vehicle_category": vehicle.vehicle_category,
                "vehicle_type": vehicle.vehicle_type,
                "battery_spec": vehicle.battery_spec,
                "sku_color": sku.color,
                "default_unit_price": vehicle.wholesale_price or vehicle.sale_price,
            }
            for sku, vehicle in result.all()
        }

    async def _load_current_skus(self, sku_ids: list[uuid.UUID]) -> dict[uuid.UUID, VehicleSKU]:
        result = await self.db.execute(
            select(VehicleSKU)
            .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
            .where(VehicleSKU.id.in_(sku_ids), Vehicle.owner_user_id == self.current_user.id)
        )
        rows = list(result.scalars().all())
        return {row.id: row for row in rows}

    async def _load_outbound_units(self, sku_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[VehicleUnit]]:
        result = await self.db.execute(
            select(VehicleUnit)
            .where(VehicleUnit.sku_id.in_(sku_ids), VehicleUnit.status == "out_stock")
            .order_by(VehicleUnit.outbound_at.asc(), VehicleUnit.frame_number.asc())
        )
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in result.scalars().all():
            grouped.setdefault(row.sku_id, []).append(row)
        return grouped

    async def _load_outbound_units_by_sku(self) -> dict[uuid.UUID, list[VehicleUnit]]:
        result = await self.db.execute(
            select(VehicleUnit)
            .where(VehicleUnit.status == "out_stock")
            .order_by(VehicleUnit.outbound_at.asc(), VehicleUnit.frame_number.asc())
        )
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in result.scalars().all():
            grouped.setdefault(row.sku_id, []).append(row)
        return grouped

    async def _load_units_by_frame_numbers(self, frame_numbers: list[str]) -> dict[str, VehicleUnit]:
        if not frame_numbers:
            return {}

        result = await self.db.execute(
            select(VehicleUnit).where(VehicleUnit.frame_number.in_(frame_numbers))
        )
        rows = list(result.scalars().all())
        return {row.frame_number: row for row in rows}

    async def _get_order_or_404(self, order_id: uuid.UUID) -> SalesReturnOrder:
        result = await self.db.execute(
            select(SalesReturnOrder)
            .options(selectinload(SalesReturnOrder.items))
            .where(SalesReturnOrder.id == order_id, SalesReturnOrder.owner_user_id == self.current_user.id)
        )
        order = result.scalar_one_or_none()
        if not order:
            raise NotFoundError("销售退货单")
        return order

    async def _generate_order_no(self) -> str:
        prefix = f"XSTH{datetime.now(timezone.utc):%Y%m%d}"
        result = await self.db.execute(
            select(SalesReturnOrder.order_no)
            .where(SalesReturnOrder.order_no.like(f"{prefix}%"))
            .order_by(SalesReturnOrder.order_no.desc())
            .limit(1)
        )
        latest = result.scalar_one_or_none()
        if not latest:
            return f"{prefix}001"
        return f"{prefix}{int(latest[-3:]) + 1:03d}"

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
    def _as_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
