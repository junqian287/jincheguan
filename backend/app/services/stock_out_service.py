import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import delete, distinct, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.core.exceptions import BadRequestError, NotFoundError
from app.models.counterparty import Counterparty
from app.models.sales_exchange import SalesExchangeOrder
from app.models.sales_return import SalesReturnOrder
from app.models.stock_in import VehicleUnit
from app.models.stock_out import StockOutMovement, StockOutOrder, StockOutOrderItem
from app.models.user import User
from app.models.vehicle import Vehicle, VehicleSKU
from app.schemas.stock_out import (
    StockOutMetaOut,
    StockOutOrderDetailOut,
    StockOutOrderItemInput,
    StockOutOrderListResponse,
    StockOutOrderSummaryOut,
    StockOutOrderUpsert,
    StockOutProductOption,
    StockOutStatsOut,
)


class StockOutService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user

    async def list_orders(
        self,
        status: str | None = None,
        outbound_type: str | None = None,
        customer_name: str | None = None,
        search: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> StockOutOrderListResponse:
        stmt = (
            select(StockOutOrder)
            .options(selectinload(StockOutOrder.items))
            .where(StockOutOrder.owner_user_id == self.current_user.id)
            .order_by(StockOutOrder.outbound_at.desc(), StockOutOrder.created_at.desc())
        )

        if status and status != "全部":
            stmt = stmt.where(StockOutOrder.status == status)
        if outbound_type and outbound_type != "全部":
            stmt = stmt.where(StockOutOrder.outbound_type == outbound_type)
        if customer_name and customer_name != "全部":
            stmt = stmt.where(StockOutOrder.customer_name == customer_name)
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    StockOutOrder.order_no.ilike(like),
                    StockOutOrder.customer_name.ilike(like),
                )
            )
        if start_date:
            stmt = stmt.where(StockOutOrder.outbound_at >= start_date)
        if end_date:
            stmt = stmt.where(StockOutOrder.outbound_at <= end_date)

        result = await self.db.execute(stmt)
        rows = list(result.scalars().all())
        await self._attach_special_status(rows)
        total = len(rows)
        items = rows[skip : skip + limit]
        return StockOutOrderListResponse(
            total=total,
            items=[StockOutOrderSummaryOut.model_validate(row) for row in items],
        )

    async def get_order(self, order_id: uuid.UUID) -> StockOutOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        await self._attach_special_status([order])
        return StockOutOrderDetailOut.model_validate(order)

    async def create_draft(self, data: StockOutOrderUpsert) -> StockOutOrderDetailOut:
        order = StockOutOrder(order_no=await self._generate_order_no(), owner_user_id=self.current_user.id)
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data, require_complete=False)
        await self.db.flush()
        return await self.get_order(order.id)

    async def update_draft(
        self, order_id: uuid.UUID, data: StockOutOrderUpsert
    ) -> StockOutOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以编辑")
        await self._apply_upsert(order, data, require_complete=False)
        await self.db.flush()
        return await self.get_order(order.id)

    async def confirm_new(self, data: StockOutOrderUpsert) -> StockOutOrderDetailOut:
        order = StockOutOrder(order_no=await self._generate_order_no(), owner_user_id=self.current_user.id)
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data, require_complete=True)
        await self._confirm_order(order)
        await self.db.flush()
        return await self.get_order(order.id)

    async def confirm_existing(
        self, order_id: uuid.UUID, data: StockOutOrderUpsert | None = None
    ) -> StockOutOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以确认出库")
        if data is not None:
            await self._apply_upsert(order, data, require_complete=True)
        else:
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

    async def void_order(self, order_id: uuid.UUID) -> StockOutOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        if order.status == "已作废":
            raise BadRequestError("该出库单已作废")

        if order.status == "草稿":
            order.status = "已作废"
            order.voided_at = datetime.now(timezone.utc)
            await self.db.flush()
            return await self.get_order(order.id)
        raise BadRequestError("已出库单不允许直接作废，请通过销售退货或销售换货处理")

    async def get_stats(self) -> StockOutStatsOut:
        result = await self.db.execute(
            select(StockOutOrder)
            .where(StockOutOrder.owner_user_id == self.current_user.id)
            .options(selectinload(StockOutOrder.items))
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
            if order.status != "已出库":
                continue

            business_date = self._as_utc(order.outbound_at).date()
            if business_date == today:
                today_confirmed_count += 1
            if (business_date.year, business_date.month) == month_start:
                month_confirmed_quantity += order.total_quantity
                month_confirmed_amount += Decimal(str(order.total_amount))

        return StockOutStatsOut(
            today_confirmed_count=today_confirmed_count,
            month_confirmed_quantity=month_confirmed_quantity,
            draft_count=draft_count,
            month_confirmed_amount=month_confirmed_amount,
        )

    async def get_meta(self) -> StockOutMetaOut:
        customer_result = await self.db.execute(
            select(Counterparty)
            .where(Counterparty.owner_user_id == self.current_user.id, Counterparty.status == "启用")
            .order_by(Counterparty.name)
        )
        handler_result = await self.db.execute(
            select(distinct(StockOutOrder.handler_name))
            .where(
                StockOutOrder.owner_user_id == self.current_user.id,
                StockOutOrder.handler_name.is_not(None),
            )
            .order_by(StockOutOrder.handler_name)
        )
        vehicle_result = await self.db.execute(
            select(Vehicle)
            .where(Vehicle.owner_user_id == self.current_user.id)
            .options(selectinload(Vehicle.skus))
            .order_by(Vehicle.brand, Vehicle.model_name)
        )
        vehicles = list(vehicle_result.scalars().all())

        available_units = await self._load_available_units_by_sku()
        product_options: list[StockOutProductOption] = []
        for vehicle in vehicles:
            for sku in vehicle.skus:
                label = vehicle.model_name
                if sku.color:
                    label = f"{label} · {sku.color}"
                current_stock = sku.stock
                sku_units = available_units.get(sku.id, [])
                tracked_stock = len(sku_units)
                available = current_stock > 0 and tracked_stock > 0
                unavailable_reason = None
                if current_stock <= 0:
                    unavailable_reason = "当前库存为 0"
                elif tracked_stock <= 0:
                    unavailable_reason = "暂无可出库车架号"
                product_options.append(
                    StockOutProductOption(
                        sku_id=sku.id,
                        vehicle_id=vehicle.id,
                        label=label,
                        brand=vehicle.brand,
                        model_name=vehicle.model_name,
                        vehicle_category=vehicle.vehicle_category,
                        vehicle_type=vehicle.vehicle_type,
                        battery_spec=vehicle.battery_spec,
                        color=sku.color,
                        current_stock=current_stock,
                        tracked_stock=tracked_stock,
                        available_frame_numbers=[unit.frame_number for unit in sku_units],
                        default_unit_price=vehicle.wholesale_price or vehicle.sale_price,
                        available=available,
                        unavailable_reason=unavailable_reason,
                    )
                )

        customers = {
            row.name
            for row in customer_result.scalars().all()
            if "客户" in (row.roles or []) or "经销商" in (row.roles or [])
        }

        return StockOutMetaOut(
            customers=sorted(customers),
            handlers=[row for row in handler_result.scalars().all() if row],
            warehouses=["主仓库"],
            outbound_types=["批发", "零售", "其他"],
            product_options=product_options,
        )

    async def _apply_upsert(
        self, order: StockOutOrder, data: StockOutOrderUpsert, require_complete: bool
    ) -> None:
        outbound_at = data.outbound_at or order.outbound_at or datetime.now(timezone.utc)
        order.outbound_at = self._as_utc(outbound_at)
        order.outbound_type = data.outbound_type or order.outbound_type or "批发"
        order.customer_name = self._normalize_optional_text(data.customer_name)
        order.handler_name = self._normalize_optional_text(data.handler_name)
        order.warehouse_name = data.warehouse_name or order.warehouse_name or "主仓库"
        order.remark = self._normalize_optional_text(data.remark)
        await self._replace_items(order, data.items)
        self._refresh_order_totals(order)
        if require_complete:
            self._ensure_confirmable(order)

    async def _replace_items(
        self, order: StockOutOrder, items: list[StockOutOrderItemInput]
    ) -> None:
        if order.id is not None:
            await self.db.execute(delete(StockOutOrderItem).where(StockOutOrderItem.order_id == order.id))
            await self.db.flush()

        set_committed_value(order, "items", [])

        if not items:
            return

        sku_ids = [item.sku_id for item in items]
        product_map = await self._load_product_snapshot_map(sku_ids)
        seen_sku_ids: set[uuid.UUID] = set()
        seen_frame_numbers: set[str] = set()
        for index, item in enumerate(items):
            product = product_map.get(item.sku_id)
            if product is None:
                raise BadRequestError("存在无效的 SKU，无法保存出库单")
            if item.sku_id in seen_sku_ids:
                raise BadRequestError(
                    f"{product['vehicle_name']}{f' · {product['sku_color']}' if product['sku_color'] else ''} 重复出现在同一张出库单中"
                )
            seen_sku_ids.add(item.sku_id)
            frame_numbers = self._normalize_frame_numbers(item.frame_numbers)
            duplicate_frame = next(
                (frame_number for frame_number in frame_numbers if frame_number in seen_frame_numbers),
                None,
            )
            if duplicate_frame:
                raise BadRequestError(f"车架号重复：{duplicate_frame}")
            seen_frame_numbers.update(frame_numbers)

            unit_price = Decimal(str(item.unit_price or product["default_unit_price"] or 0))
            line_total = unit_price * item.quantity
            order.items.append(
                StockOutOrderItem(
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
                    line_total=line_total,
                    frame_numbers=frame_numbers,
                    remark=self._normalize_optional_text(item.remark),
                    sort_order=index,
                )
            )

    def _refresh_order_totals(self, order: StockOutOrder) -> None:
        order.total_vehicle_types = len({item.vehicle_id for item in order.items})
        order.total_quantity = sum(item.quantity for item in order.items)
        order.total_amount = sum(
            (Decimal(str(item.line_total)) for item in order.items),
            start=Decimal("0"),
        )

    def _ensure_confirmable(self, order: StockOutOrder) -> None:
        if not order.customer_name:
            raise BadRequestError("确认出库前必须填写客户")
        if not order.handler_name:
            raise BadRequestError("确认出库前必须填写经办人")
        if not order.items:
            raise BadRequestError("确认出库前至少需要一条明细")

    async def _confirm_order(self, order: StockOutOrder) -> None:
        self._ensure_confirmable(order)
        sku_map = await self._load_current_skus([item.sku_id for item in order.items])
        units_by_sku = await self._load_available_units([item.sku_id for item in order.items])
        occupied_frames = await self._load_confirmed_frame_owners(
            [frame_number for item in order.items for frame_number in item.frame_numbers],
            exclude_order_id=order.id,
        )

        for item in order.items:
            sku = sku_map.get(item.sku_id)
            if sku is None:
                raise BadRequestError("存在已失效的 SKU，无法确认出库")
            if sku.stock < item.quantity:
                raise BadRequestError(
                    f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 当前库存不足"
                )
            if len(item.frame_numbers) != item.quantity:
                raise BadRequestError(
                    f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 选择的车架号数量必须与出库数量一致"
                )
            units = units_by_sku.get(item.sku_id, [])
            available_units_map = {unit.frame_number: unit for unit in units}
            missing_frame = next(
                (frame_number for frame_number in item.frame_numbers if frame_number not in available_units_map),
                None,
            )
            if missing_frame:
                raise BadRequestError(
                    f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 车架号不可出库：{missing_frame}"
                )
            occupied_frame = next(
                (frame_number for frame_number in item.frame_numbers if frame_number in occupied_frames),
                None,
            )
            if occupied_frame:
                raise BadRequestError(
                    f"车架号已被其他销售出库单占用：{occupied_frame}（{occupied_frames[occupied_frame]}）"
                )

        for item in order.items:
            sku = sku_map[item.sku_id]
            available_units_map = {
                unit.frame_number: unit for unit in units_by_sku.get(item.sku_id, [])
            }
            units = [available_units_map[frame_number] for frame_number in item.frame_numbers]
            before = sku.stock
            sku.stock -= item.quantity
            self.db.add(
                StockOutMovement(
                    order_id=order.id,
                    order_no=order.order_no,
                    movement_type="出库确认",
                    vehicle_id=item.vehicle_id,
                    sku_id=item.sku_id,
                    vehicle_name=item.vehicle_name,
                    sku_color=item.sku_color,
                    quantity_before=before,
                    quantity_change=-item.quantity,
                    quantity_after=sku.stock,
                    unit_price=item.unit_price,
                    customer_name=order.customer_name,
                    handler_name=order.handler_name,
                    outbound_type=order.outbound_type,
                    remark=item.remark or "确认出库",
                )
            )
            for unit in units:
                unit.status = "out_stock"
                unit.outbound_order_id = order.id
                unit.outbound_order_no = order.order_no
                unit.outbound_type = order.outbound_type
                unit.customer_name = order.customer_name
                unit.outbound_at = order.outbound_at

        order.status = "已出库"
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

    async def _load_available_units(self, sku_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[VehicleUnit]]:
        result = await self.db.execute(
            select(VehicleUnit)
            .where(VehicleUnit.sku_id.in_(sku_ids), VehicleUnit.status == "in_stock")
            .order_by(VehicleUnit.inbound_at.asc(), VehicleUnit.frame_number.asc())
        )
        rows = list(result.scalars().all())
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in rows:
            grouped.setdefault(row.sku_id, []).append(row)
        return grouped

    async def _load_outbound_units(self, order_id: uuid.UUID) -> dict[uuid.UUID, list[VehicleUnit]]:
        result = await self.db.execute(
            select(VehicleUnit)
            .where(VehicleUnit.outbound_order_id == order_id, VehicleUnit.status == "out_stock")
            .order_by(VehicleUnit.frame_number.asc())
        )
        rows = list(result.scalars().all())
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in rows:
            grouped.setdefault(row.sku_id, []).append(row)
        return grouped

    async def _load_available_units_by_sku(self) -> dict[uuid.UUID, list[VehicleUnit]]:
        result = await self.db.execute(
            select(VehicleUnit)
            .where(VehicleUnit.status == "in_stock")
            .order_by(VehicleUnit.inbound_at.asc(), VehicleUnit.frame_number.asc())
        )
        rows = list(result.scalars().all())
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in rows:
            grouped.setdefault(row.sku_id, []).append(row)
        return grouped

    async def _load_confirmed_frame_owners(
        self, frame_numbers: list[str], exclude_order_id: uuid.UUID | None = None
    ) -> dict[str, str]:
        normalized = self._normalize_frame_numbers(frame_numbers)
        if not normalized:
            return {}
        stmt = (
            select(StockOutOrder)
            .options(selectinload(StockOutOrder.items))
            .where(
                StockOutOrder.owner_user_id == self.current_user.id,
                StockOutOrder.status == "已出库",
            )
        )
        if exclude_order_id is not None:
            stmt = stmt.where(StockOutOrder.id != exclude_order_id)
        result = await self.db.execute(stmt)
        target_frames = set(normalized)
        candidate_orders = list(result.scalars().all())
        if not candidate_orders:
            return {}

        candidate_order_ids = [order.id for order in candidate_orders]
        frame_to_order_id: dict[str, uuid.UUID] = {}
        for order in candidate_orders:
            for item in order.items:
                for frame_number in item.frame_numbers or []:
                    if frame_number in target_frames:
                        frame_to_order_id[frame_number] = order.id

        released_frames_by_order: dict[uuid.UUID, set[str]] = {}
        return_result = await self.db.execute(
            select(SalesReturnOrder)
            .options(selectinload(SalesReturnOrder.items))
            .where(
                SalesReturnOrder.owner_user_id == self.current_user.id,
                SalesReturnOrder.status == "已退货",
                or_(
                    SalesReturnOrder.source_stock_out_order_id.in_(candidate_order_ids),
                    SalesReturnOrder.source_stock_out_order_id.is_(None),
                ),
            )
        )
        for return_order in return_result.scalars().all():
            if return_order.source_stock_out_order_id is None:
                for item in return_order.items:
                    for frame_number in item.frame_numbers or []:
                        matched_order_id = frame_to_order_id.get(frame_number)
                        if matched_order_id is not None:
                            released_frames_by_order.setdefault(matched_order_id, set()).add(frame_number)
                continue
            frame_set = released_frames_by_order.setdefault(return_order.source_stock_out_order_id, set())
            for item in return_order.items:
                frame_set.update(item.frame_numbers or [])

        exchange_result = await self.db.execute(
            select(SalesExchangeOrder)
            .options(selectinload(SalesExchangeOrder.items))
            .where(
                SalesExchangeOrder.owner_user_id == self.current_user.id,
                SalesExchangeOrder.status == "已完成",
                or_(
                    SalesExchangeOrder.source_stock_out_order_id.in_(candidate_order_ids),
                    SalesExchangeOrder.source_stock_out_order_id.is_(None),
                ),
            )
        )
        for exchange_order in exchange_result.scalars().all():
            if exchange_order.source_stock_out_order_id is None:
                for item in exchange_order.items:
                    for frame_number in item.frame_numbers or []:
                        matched_order_id = frame_to_order_id.get(frame_number)
                        if matched_order_id is not None:
                            released_frames_by_order.setdefault(matched_order_id, set()).add(frame_number)
                continue
            frame_set = released_frames_by_order.setdefault(exchange_order.source_stock_out_order_id, set())
            for item in exchange_order.items:
                frame_set.update(item.frame_numbers or [])

        owners: dict[str, str] = {}
        for order in candidate_orders:
            released_frames = released_frames_by_order.get(order.id, set())
            for item in order.items:
                for frame_number in item.frame_numbers or []:
                    if frame_number in target_frames and frame_number not in released_frames:
                        owners[frame_number] = order.order_no
        return owners

    async def _get_order_or_404(self, order_id: uuid.UUID) -> StockOutOrder:
        result = await self.db.execute(
            select(StockOutOrder)
            .options(selectinload(StockOutOrder.items), selectinload(StockOutOrder.movements))
            .where(StockOutOrder.id == order_id, StockOutOrder.owner_user_id == self.current_user.id)
        )
        order = result.scalar_one_or_none()
        if not order:
            raise NotFoundError("出库单")
        return order

    async def _attach_special_status(self, orders: list[StockOutOrder]) -> None:
        if not orders:
            return
        order_ids = [order.id for order in orders]
        return_result = await self.db.execute(
            select(SalesReturnOrder)
            .options(selectinload(SalesReturnOrder.items))
            .where(
                SalesReturnOrder.owner_user_id == self.current_user.id,
                SalesReturnOrder.status == "已退货",
                or_(
                    SalesReturnOrder.source_stock_out_order_id.in_(order_ids),
                    SalesReturnOrder.source_stock_out_order_id.is_(None),
                ),
            )
        )
        exchange_result = await self.db.execute(
            select(SalesExchangeOrder)
            .options(selectinload(SalesExchangeOrder.items))
            .where(
                SalesExchangeOrder.owner_user_id == self.current_user.id,
                SalesExchangeOrder.status == "已完成",
                or_(
                    SalesExchangeOrder.source_stock_out_order_id.in_(order_ids),
                    SalesExchangeOrder.source_stock_out_order_id.is_(None),
                ),
            )
        )
        return_orders = list(return_result.scalars().all())
        exchange_orders = list(exchange_result.scalars().all())
        returned_frames_by_order: dict[uuid.UUID, set[str]] = {}
        exchanged_frames_by_order: dict[uuid.UUID, set[str]] = {}
        frame_to_order_id: dict[str, uuid.UUID] = {}
        for order in orders:
            for item in order.items:
                for frame_number in item.frame_numbers or []:
                    frame_to_order_id[frame_number] = order.id
        for return_order in return_orders:
            if return_order.source_stock_out_order_id is None:
                for item in return_order.items:
                    for frame_number in item.frame_numbers or []:
                        matched_order_id = frame_to_order_id.get(frame_number)
                        if matched_order_id is None:
                            continue
                        returned_frames_by_order.setdefault(matched_order_id, set()).add(frame_number)
                continue
            frame_numbers = returned_frames_by_order.setdefault(return_order.source_stock_out_order_id, set())
            for item in return_order.items:
                frame_numbers.update(item.frame_numbers or [])
        for exchange_order in exchange_orders:
            if exchange_order.source_stock_out_order_id is None:
                for item in exchange_order.items:
                    for frame_number in item.frame_numbers or []:
                        matched_order_id = frame_to_order_id.get(frame_number)
                        if matched_order_id is None:
                            continue
                        exchanged_frames_by_order.setdefault(matched_order_id, set()).add(frame_number)
                continue
            frame_numbers = exchanged_frames_by_order.setdefault(exchange_order.source_stock_out_order_id, set())
            for item in exchange_order.items:
                frame_numbers.update(item.frame_numbers or [])

        for order in orders:
            if order.status != "已出库":
                setattr(order, "special_status", "无")
                continue
            source_frames = {
                frame_number
                for item in order.items
                for frame_number in (item.frame_numbers or [])
            }
            returned_frames = returned_frames_by_order.get(order.id, set())
            exchanged_frames = exchanged_frames_by_order.get(order.id, set())
            affected_frames = returned_frames | exchanged_frames
            if not affected_frames:
                setattr(order, "special_status", "无")
            elif returned_frames and exchanged_frames:
                setattr(order, "special_status", "已退换" if source_frames and affected_frames >= source_frames else "部分退换")
            elif returned_frames:
                setattr(order, "special_status", "已退货" if source_frames and returned_frames >= source_frames else "部分退货")
            else:
                setattr(order, "special_status", "已换货" if source_frames and exchanged_frames >= source_frames else "部分换货")

    async def _generate_order_no(self) -> str:
        prefix = f"CK{datetime.now(timezone.utc):%Y%m%d}"
        result = await self.db.execute(
            select(StockOutOrder.order_no)
            .where(StockOutOrder.order_no.like(f"{prefix}%"))
            .order_by(StockOutOrder.order_no.desc())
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
