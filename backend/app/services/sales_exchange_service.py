import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import delete, distinct, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.core.exceptions import BadRequestError, NotFoundError
from app.models.counterparty import Counterparty
from app.models.sales_exchange import SalesExchangeOrder, SalesExchangeOrderItem
from app.models.stock_in import VehicleUnit
from app.models.stock_out import StockOutOrder
from app.models.user import User
from app.models.vehicle import Vehicle, VehicleSKU
from app.schemas.sales_exchange import (
    SalesExchangeMetaOut,
    SalesExchangeOrderDetailOut,
    SalesExchangeOrderItemInput,
    SalesExchangeOrderListResponse,
    SalesExchangeOrderSummaryOut,
    SalesExchangeOrderUpsert,
    SalesExchangeProductOption,
    SalesExchangeStatsOut,
)


class SalesExchangeService:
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
    ) -> SalesExchangeOrderListResponse:
        stmt = (
            select(SalesExchangeOrder)
            .options(selectinload(SalesExchangeOrder.items))
            .where(SalesExchangeOrder.owner_user_id == self.current_user.id)
            .order_by(SalesExchangeOrder.exchange_at.desc(), SalesExchangeOrder.created_at.desc())
        )
        if status and status != "全部":
            stmt = stmt.where(SalesExchangeOrder.status == status)
        if customer_name and customer_name != "全部":
            stmt = stmt.where(SalesExchangeOrder.customer_name == customer_name)
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    SalesExchangeOrder.order_no.ilike(like),
                    SalesExchangeOrder.customer_name.ilike(like),
                )
            )
        if start_date:
            stmt = stmt.where(SalesExchangeOrder.exchange_at >= start_date)
        if end_date:
            stmt = stmt.where(SalesExchangeOrder.exchange_at <= end_date)
        result = await self.db.execute(stmt)
        rows = list(result.scalars().all())
        return SalesExchangeOrderListResponse(
            total=len(rows),
            items=[SalesExchangeOrderSummaryOut.model_validate(row) for row in rows[skip : skip + limit]],
        )

    async def get_order(self, order_id: uuid.UUID) -> SalesExchangeOrderDetailOut:
        return SalesExchangeOrderDetailOut.model_validate(await self._get_order_or_404(order_id))

    async def create_draft(self, data: SalesExchangeOrderUpsert) -> SalesExchangeOrderDetailOut:
        order = SalesExchangeOrder(order_no=await self._generate_order_no(), owner_user_id=self.current_user.id)
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data)
        await self.db.flush()
        return await self.get_order(order.id)

    async def update_draft(self, order_id: uuid.UUID, data: SalesExchangeOrderUpsert) -> SalesExchangeOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以编辑")
        await self._apply_upsert(order, data)
        await self.db.flush()
        return await self.get_order(order.id)

    async def confirm_new(self, data: SalesExchangeOrderUpsert) -> SalesExchangeOrderDetailOut:
        order = SalesExchangeOrder(order_no=await self._generate_order_no(), owner_user_id=self.current_user.id)
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data)
        await self._confirm_order(order)
        await self.db.flush()
        return await self.get_order(order.id)

    async def confirm_existing(
        self, order_id: uuid.UUID, data: SalesExchangeOrderUpsert | None = None
    ) -> SalesExchangeOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以确认换货")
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

    async def get_stats(self) -> SalesExchangeStatsOut:
        result = await self.db.execute(
            select(SalesExchangeOrder).where(SalesExchangeOrder.owner_user_id == self.current_user.id)
        )
        orders = list(result.scalars().all())
        now = datetime.now(timezone.utc)
        today = now.date()
        month_start = (now.year, now.month)
        today_exchange_count = 0
        month_exchange_quantity = 0
        draft_count = 0
        month_difference_amount = Decimal("0")
        for order in orders:
            if order.status == "草稿":
                draft_count += 1
                continue
            if order.status != "已完成":
                continue
            business_date = self._as_utc(order.exchange_at).date()
            if business_date == today:
                today_exchange_count += 1
            if (business_date.year, business_date.month) == month_start:
                month_exchange_quantity += order.total_quantity
                month_difference_amount += Decimal(str(order.total_difference_amount))
        return SalesExchangeStatsOut(
            today_exchange_count=today_exchange_count,
            month_exchange_quantity=month_exchange_quantity,
            draft_count=draft_count,
            month_difference_amount=month_difference_amount,
        )

    async def get_meta(self, customer_name: str | None = None) -> SalesExchangeMetaOut:
        customer_result = await self.db.execute(
            select(Counterparty)
            .where(Counterparty.owner_user_id == self.current_user.id, Counterparty.status == "启用")
            .order_by(Counterparty.name)
        )
        handler_result = await self.db.execute(
            select(distinct(SalesExchangeOrder.handler_name))
            .where(
                SalesExchangeOrder.owner_user_id == self.current_user.id,
                SalesExchangeOrder.handler_name.is_not(None),
            )
            .order_by(SalesExchangeOrder.handler_name)
        )
        vehicle_result = await self.db.execute(
            select(Vehicle)
            .where(Vehicle.owner_user_id == self.current_user.id)
            .options(selectinload(Vehicle.skus))
            .order_by(Vehicle.brand, Vehicle.model_name)
        )
        vehicles = list(vehicle_result.scalars().all())
        available_units = await self._load_all_available_units_by_sku()
        scoped_customer_name = self._normalize_optional_text(customer_name)
        scoped_source_skus: set[uuid.UUID] | None = None
        if scoped_customer_name:
            scoped_source_skus = await self._load_exchangeable_source_skus(scoped_customer_name)
        product_options: list[SalesExchangeProductOption] = []
        for vehicle in vehicles:
            for sku in vehicle.skus:
                if scoped_source_skus is not None and sku.id not in scoped_source_skus and sku.stock <= 0:
                    continue
                product_options.append(
                    SalesExchangeProductOption(
                        sku_id=sku.id,
                        vehicle_id=vehicle.id,
                        label=f"{vehicle.model_name}{f' · {sku.color}' if sku.color else ''}",
                        brand=vehicle.brand,
                        model_name=vehicle.model_name,
                        color=sku.color,
                        current_stock=sku.stock,
                        available_frame_numbers=[
                            unit.frame_number for unit in available_units.get(sku.id, [])
                        ],
                    )
                )
        customers = {
            row.name
            for row in customer_result.scalars().all()
            if "客户" in (row.roles or []) or "经销商" in (row.roles or [])
        }
        return SalesExchangeMetaOut(
            customers=sorted(customers),
            handlers=[row for row in handler_result.scalars().all() if row],
            warehouses=["主仓库"],
            product_options=product_options,
        )

    async def _load_exchangeable_source_skus(self, customer_name: str) -> set[uuid.UUID]:
        result = await self.db.execute(
            select(StockOutOrder)
            .options(selectinload(StockOutOrder.items))
            .where(
                StockOutOrder.owner_user_id == self.current_user.id,
                StockOutOrder.status == "已出库",
                StockOutOrder.customer_name == customer_name,
            )
        )
        return {
            item.sku_id
            for order in result.scalars().all()
            for item in order.items
            if item.frame_numbers
        }

    async def _apply_upsert(self, order: SalesExchangeOrder, data: SalesExchangeOrderUpsert) -> None:
        exchange_at = data.exchange_at or order.exchange_at or datetime.now(timezone.utc)
        order.exchange_at = self._as_utc(exchange_at)
        order.source_stock_out_order_id = data.source_stock_out_order_id
        order.source_stock_out_order_no = self._normalize_optional_text(data.source_stock_out_order_no)
        order.customer_name = self._normalize_optional_text(data.customer_name)
        order.handler_name = self._normalize_optional_text(data.handler_name)
        order.warehouse_name = data.warehouse_name or order.warehouse_name or "主仓库"
        order.remark = self._normalize_optional_text(data.remark)
        source_order: StockOutOrder | None = None
        if order.source_stock_out_order_id is not None:
            source_order = await self.db.get(StockOutOrder, order.source_stock_out_order_id)
            if source_order is None or source_order.owner_user_id != self.current_user.id:
                raise BadRequestError("关联的销售出库单不存在")
            order.source_stock_out_order_no = source_order.order_no
            if source_order.customer_name and order.customer_name and source_order.customer_name != order.customer_name:
                raise BadRequestError("换货客户必须与销售出库单客户一致")
            order.customer_name = source_order.customer_name or order.customer_name
            self._validate_source_order_items(source_order, data.items)
        await self._replace_items(order, data.items)
        self._refresh_order_totals(order)

    async def _replace_items(self, order: SalesExchangeOrder, items: list[SalesExchangeOrderItemInput]) -> None:
        if order.id is not None:
            await self.db.execute(delete(SalesExchangeOrderItem).where(SalesExchangeOrderItem.order_id == order.id))
            await self.db.flush()
        set_committed_value(order, "items", [])
        if not items:
            return
        product_map = await self._load_product_map(
            [sku_id for item in items for sku_id in (item.from_sku_id, item.to_sku_id)]
        )
        seen_frame_numbers: set[str] = set()
        seen_target_frame_numbers: set[str] = set()
        for index, item in enumerate(items):
            from_product = product_map.get(item.from_sku_id)
            to_product = product_map.get(item.to_sku_id)
            if from_product is None or to_product is None:
                raise BadRequestError("存在无效的 SKU，无法保存销售换货单")
            if item.from_sku_id == item.to_sku_id:
                raise BadRequestError("换出和换入商品不能相同")
            frame_numbers = self._normalize_frame_numbers(item.frame_numbers)
            to_frame_numbers = self._normalize_frame_numbers(item.to_frame_numbers)
            duplicate = next((f for f in frame_numbers if f in seen_frame_numbers), None)
            if duplicate:
                raise BadRequestError(f"车架号重复：{duplicate}")
            seen_frame_numbers.update(frame_numbers)
            target_duplicate = next((f for f in to_frame_numbers if f in seen_target_frame_numbers), None)
            if target_duplicate:
                raise BadRequestError(f"换出序列号重复：{target_duplicate}")
            seen_target_frame_numbers.update(to_frame_numbers)
            order.items.append(
                SalesExchangeOrderItem(
                    from_vehicle_id=from_product["vehicle_id"],
                    from_sku_id=item.from_sku_id,
                    from_vehicle_name=from_product["vehicle_name"],
                    from_sku_color=from_product["sku_color"],
                    to_vehicle_id=to_product["vehicle_id"],
                    to_sku_id=item.to_sku_id,
                    to_vehicle_name=to_product["vehicle_name"],
                    to_sku_color=to_product["sku_color"],
                    quantity=item.quantity,
                    frame_numbers=frame_numbers,
                    to_frame_numbers=to_frame_numbers,
                    difference_amount=item.difference_amount,
                    remark=self._normalize_optional_text(item.remark),
                    sort_order=index,
                )
            )

    def _refresh_order_totals(self, order: SalesExchangeOrder) -> None:
        order.total_items = len(order.items)
        order.total_quantity = sum(item.quantity for item in order.items)
        order.total_difference_amount = sum(
            (Decimal(str(item.difference_amount)) for item in order.items),
            start=Decimal("0"),
        )

    def _ensure_confirmable(self, order: SalesExchangeOrder) -> None:
        if not order.customer_name:
            raise BadRequestError("确认换货前必须填写客户")
        if not order.handler_name:
            raise BadRequestError("确认换货前必须填写经办人")
        if not order.source_stock_out_order_id:
            raise BadRequestError("确认换货前必须关联销售出库单")
        if not order.items:
            raise BadRequestError("确认换货前至少需要一条明细")

    async def _confirm_order(self, order: SalesExchangeOrder) -> None:
        self._ensure_confirmable(order)
        from_sku_map = await self._load_current_skus([item.from_sku_id for item in order.items])
        to_sku_map = await self._load_current_skus([item.to_sku_id for item in order.items])
        source_frame_numbers = [frame for item in order.items for frame in item.frame_numbers]
        source_units_by_frame = await self._load_units_by_frame_numbers(source_frame_numbers)
        target_frame_numbers = [frame for item in order.items for frame in item.to_frame_numbers]
        target_units_by_frame = await self._load_units_by_frame_numbers(target_frame_numbers)

        for item in order.items:
            from_sku = from_sku_map.get(item.from_sku_id)
            to_sku = to_sku_map.get(item.to_sku_id)
            if from_sku is None or to_sku is None:
                raise BadRequestError("存在已失效的 SKU，无法确认换货")
            if len(item.frame_numbers) != item.quantity:
                raise BadRequestError("换货车架号数量必须与数量一致")
            if len(item.to_frame_numbers) != item.quantity:
                raise BadRequestError("换出序列号数量必须与数量一致")
            for frame_number in item.frame_numbers:
                unit = source_units_by_frame.get(frame_number)
                if unit is None:
                    raise BadRequestError(f"车架号不存在：{frame_number}")
                if unit.sku_id != item.from_sku_id:
                    raise BadRequestError(f"车架号不属于换出商品：{frame_number}")
                if unit.status != "out_stock" or unit.outbound_order_id != order.source_stock_out_order_id:
                    raise BadRequestError(f"车架号不属于所选销售出库单：{frame_number}")
                if order.customer_name and unit.customer_name != order.customer_name:
                    raise BadRequestError(f"车架号客户不匹配：{frame_number}")
            for frame_number in item.to_frame_numbers:
                unit = target_units_by_frame.get(frame_number)
                if unit is None:
                    raise BadRequestError(f"换出序列号不存在：{frame_number}")
                if unit.sku_id != item.to_sku_id:
                    raise BadRequestError(f"换出序列号不属于所选换入商品：{frame_number}")
                if unit.status != "in_stock":
                    raise BadRequestError(f"换出序列号当前不可用：{frame_number}")

        for item in order.items:
            from_sku = from_sku_map[item.from_sku_id]
            to_sku = to_sku_map[item.to_sku_id]
            from_sku.stock += item.quantity
            selected_target_units = [target_units_by_frame[frame] for frame in item.to_frame_numbers]
            to_sku.stock -= item.quantity

            for frame_number in item.frame_numbers:
                unit = source_units_by_frame[frame_number]
                unit.status = "in_stock"
                unit.outbound_order_id = None
                unit.outbound_order_no = None
                unit.outbound_type = None
                unit.customer_name = None
                unit.outbound_at = None

            for unit in selected_target_units:
                unit.status = "out_stock"
                unit.outbound_order_id = order.id
                unit.outbound_order_no = order.order_no
                unit.outbound_type = "换货"
                unit.customer_name = order.customer_name
                unit.outbound_at = order.exchange_at

        order.status = "已完成"
        order.confirmed_at = datetime.now(timezone.utc)

    async def _load_product_map(self, sku_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
        result = await self.db.execute(
            select(VehicleSKU, Vehicle)
            .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
            .where(VehicleSKU.id.in_(sku_ids), Vehicle.owner_user_id == self.current_user.id)
        )
        return {
            sku.id: {
                "vehicle_id": vehicle.id,
                "vehicle_name": vehicle.model_name,
                "sku_color": sku.color,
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
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in result.scalars().all():
            grouped.setdefault(row.sku_id, []).append(row)
        return grouped

    async def _load_all_available_units_by_sku(self) -> dict[uuid.UUID, list[VehicleUnit]]:
        result = await self.db.execute(
            select(VehicleUnit)
            .where(VehicleUnit.status == "in_stock")
            .order_by(VehicleUnit.inbound_at.asc(), VehicleUnit.frame_number.asc())
        )
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in result.scalars().all():
            grouped.setdefault(row.sku_id, []).append(row)
        return grouped

    async def _load_units_by_frame_numbers(self, frame_numbers: list[str]) -> dict[str, VehicleUnit]:
        if not frame_numbers:
            return {}
        result = await self.db.execute(select(VehicleUnit).where(VehicleUnit.frame_number.in_(frame_numbers)))
        rows = list(result.scalars().all())
        return {row.frame_number: row for row in rows}

    def _validate_source_order_items(self, source_order: StockOutOrder, items: list[SalesExchangeOrderItemInput]) -> None:
        source_frames_by_sku: dict[uuid.UUID, set[str]] = {}
        for item in source_order.items:
            source_frames_by_sku.setdefault(item.sku_id, set()).update(item.frame_numbers or [])
        for item in items:
            allowed_frames = source_frames_by_sku.get(item.from_sku_id)
            if not allowed_frames:
                raise BadRequestError("换出商品不属于所选销售出库单")
            frame_numbers = self._normalize_frame_numbers(item.frame_numbers)
            invalid = next((frame for frame in frame_numbers if frame not in allowed_frames), None)
            if invalid:
                raise BadRequestError(f"车架号不属于所选销售出库单：{invalid}")

    async def _get_order_or_404(self, order_id: uuid.UUID) -> SalesExchangeOrder:
        result = await self.db.execute(
            select(SalesExchangeOrder)
            .options(selectinload(SalesExchangeOrder.items))
            .where(SalesExchangeOrder.id == order_id, SalesExchangeOrder.owner_user_id == self.current_user.id)
        )
        order = result.scalar_one_or_none()
        if not order:
            raise NotFoundError("销售换货单")
        return order

    async def _generate_order_no(self) -> str:
        prefix = f"XSHH{datetime.now(timezone.utc):%Y%m%d}"
        result = await self.db.execute(
            select(SalesExchangeOrder.order_no)
            .where(SalesExchangeOrder.order_no.like(f"{prefix}%"))
            .order_by(SalesExchangeOrder.order_no.desc())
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
