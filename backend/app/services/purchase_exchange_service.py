import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import delete, distinct, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.core.exceptions import BadRequestError, NotFoundError
from app.models.counterparty import Counterparty
from app.models.purchase_exchange import PurchaseExchangeOrder, PurchaseExchangeOrderItem
from app.models.user import User
from app.models.vehicle import Vehicle, VehicleSKU
from app.schemas.purchase_exchange import (
    PurchaseExchangeMetaOut,
    PurchaseExchangeOrderDetailOut,
    PurchaseExchangeOrderItemInput,
    PurchaseExchangeOrderListResponse,
    PurchaseExchangeOrderSummaryOut,
    PurchaseExchangeOrderUpsert,
    PurchaseExchangeProductOption,
    PurchaseExchangeStatsOut,
)


class PurchaseExchangeService:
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
    ) -> PurchaseExchangeOrderListResponse:
        stmt = (
            select(PurchaseExchangeOrder)
            .options(selectinload(PurchaseExchangeOrder.items))
            .where(PurchaseExchangeOrder.owner_user_id == self.current_user.id)
            .order_by(PurchaseExchangeOrder.exchange_at.desc(), PurchaseExchangeOrder.created_at.desc())
        )
        if status and status != "全部":
            stmt = stmt.where(PurchaseExchangeOrder.status == status)
        if supplier_name and supplier_name != "全部":
            stmt = stmt.where(PurchaseExchangeOrder.supplier_name == supplier_name)
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    PurchaseExchangeOrder.order_no.ilike(like),
                    PurchaseExchangeOrder.supplier_name.ilike(like),
                )
            )
        if start_date:
            stmt = stmt.where(PurchaseExchangeOrder.exchange_at >= start_date)
        if end_date:
            stmt = stmt.where(PurchaseExchangeOrder.exchange_at <= end_date)
        result = await self.db.execute(stmt)
        rows = list(result.scalars().all())
        return PurchaseExchangeOrderListResponse(
            total=len(rows),
            items=[PurchaseExchangeOrderSummaryOut.model_validate(row) for row in rows[skip : skip + limit]],
        )

    async def get_order(self, order_id: uuid.UUID) -> PurchaseExchangeOrderDetailOut:
        return PurchaseExchangeOrderDetailOut.model_validate(await self._get_order_or_404(order_id))

    async def create_draft(self, data: PurchaseExchangeOrderUpsert) -> PurchaseExchangeOrderDetailOut:
        order = PurchaseExchangeOrder(
            order_no=await self._generate_order_no(),
            owner_user_id=self.current_user.id,
        )
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data)
        await self.db.flush()
        return await self.get_order(order.id)

    async def update_draft(
        self, order_id: uuid.UUID, data: PurchaseExchangeOrderUpsert
    ) -> PurchaseExchangeOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以编辑")
        await self._apply_upsert(order, data)
        await self.db.flush()
        return await self.get_order(order.id)

    async def confirm_new(self, data: PurchaseExchangeOrderUpsert) -> PurchaseExchangeOrderDetailOut:
        order = PurchaseExchangeOrder(
            order_no=await self._generate_order_no(),
            owner_user_id=self.current_user.id,
        )
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data)
        self._ensure_confirmable(order)
        order.status = "已完成"
        order.confirmed_at = datetime.now(timezone.utc)
        order.voided_at = None
        await self.db.flush()
        return await self.get_order(order.id)

    async def confirm_existing(
        self, order_id: uuid.UUID, data: PurchaseExchangeOrderUpsert | None = None
    ) -> PurchaseExchangeOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以确认换货")
        if data is not None:
            await self._apply_upsert(order, data)
        self._ensure_confirmable(order)
        order.status = "已完成"
        order.confirmed_at = datetime.now(timezone.utc)
        order.voided_at = None
        await self.db.flush()
        return await self.get_order(order.id)

    async def delete_draft(self, order_id: uuid.UUID) -> None:
        order = await self._get_order_or_404(order_id)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以删除")
        await self.db.delete(order)
        await self.db.flush()

    async def void_order(self, order_id: uuid.UUID) -> PurchaseExchangeOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        if order.status == "已作废":
            raise BadRequestError("该采购换货单已作废")
        order.status = "已作废"
        order.voided_at = datetime.now(timezone.utc)
        await self.db.flush()
        return await self.get_order(order.id)

    async def get_stats(self) -> PurchaseExchangeStatsOut:
        result = await self.db.execute(
            select(PurchaseExchangeOrder).where(PurchaseExchangeOrder.owner_user_id == self.current_user.id)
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
        return PurchaseExchangeStatsOut(
            today_exchange_count=today_exchange_count,
            month_exchange_quantity=month_exchange_quantity,
            draft_count=draft_count,
            month_difference_amount=month_difference_amount,
        )

    async def get_meta(self) -> PurchaseExchangeMetaOut:
        supplier_result = await self.db.execute(
            select(Counterparty)
            .where(Counterparty.owner_user_id == self.current_user.id, Counterparty.status == "启用")
            .order_by(Counterparty.name)
        )
        handler_result = await self.db.execute(
            select(distinct(PurchaseExchangeOrder.handler_name))
            .where(
                PurchaseExchangeOrder.owner_user_id == self.current_user.id,
                PurchaseExchangeOrder.handler_name.is_not(None),
            )
            .order_by(PurchaseExchangeOrder.handler_name)
        )
        vehicle_result = await self.db.execute(
            select(Vehicle)
            .where(Vehicle.owner_user_id == self.current_user.id)
            .options(selectinload(Vehicle.skus))
            .order_by(Vehicle.brand, Vehicle.model_name)
        )
        vehicles = list(vehicle_result.scalars().all())
        product_options: list[PurchaseExchangeProductOption] = []
        for vehicle in vehicles:
            for sku in vehicle.skus:
                product_options.append(
                    PurchaseExchangeProductOption(
                        sku_id=sku.id,
                        vehicle_id=vehicle.id,
                        label=f"{vehicle.model_name}{f' · {sku.color}' if sku.color else ''}",
                        brand=vehicle.brand,
                        model_name=vehicle.model_name,
                        color=sku.color,
                        current_stock=sku.stock,
                    )
                )
        suppliers = {
            row.name for row in supplier_result.scalars().all() if "供应商" in (row.roles or [])
        }
        return PurchaseExchangeMetaOut(
            suppliers=sorted(suppliers),
            handlers=[row for row in handler_result.scalars().all() if row],
            warehouses=["主仓库"],
            product_options=product_options,
        )

    async def _apply_upsert(self, order: PurchaseExchangeOrder, data: PurchaseExchangeOrderUpsert) -> None:
        exchange_at = data.exchange_at or order.exchange_at or datetime.now(timezone.utc)
        order.exchange_at = self._as_utc(exchange_at)
        order.supplier_name = self._normalize_optional_text(data.supplier_name)
        order.handler_name = self._normalize_optional_text(data.handler_name)
        order.warehouse_name = data.warehouse_name or order.warehouse_name or "主仓库"
        order.remark = self._normalize_optional_text(data.remark)
        await self._replace_items(order, data.items)
        self._refresh_order_totals(order)

    async def _replace_items(
        self, order: PurchaseExchangeOrder, items: list[PurchaseExchangeOrderItemInput]
    ) -> None:
        if order.id is not None:
            await self.db.execute(
                delete(PurchaseExchangeOrderItem).where(PurchaseExchangeOrderItem.order_id == order.id)
            )
            await self.db.flush()
        set_committed_value(order, "items", [])
        if not items:
            return
        product_map = await self._load_product_map(
            [sku_id for item in items for sku_id in (item.from_sku_id, item.to_sku_id)]
        )
        for index, item in enumerate(items):
            from_product = product_map.get(item.from_sku_id)
            to_product = product_map.get(item.to_sku_id)
            if from_product is None or to_product is None:
                raise BadRequestError("存在无效的 SKU，无法保存采购换货单")
            order.items.append(
                PurchaseExchangeOrderItem(
                    from_vehicle_id=from_product["vehicle_id"],
                    from_sku_id=item.from_sku_id,
                    from_vehicle_name=from_product["vehicle_name"],
                    from_sku_color=from_product["sku_color"],
                    to_vehicle_id=to_product["vehicle_id"],
                    to_sku_id=item.to_sku_id,
                    to_vehicle_name=to_product["vehicle_name"],
                    to_sku_color=to_product["sku_color"],
                    quantity=item.quantity,
                    difference_amount=item.difference_amount,
                    remark=self._normalize_optional_text(item.remark),
                    sort_order=index,
                )
            )

    def _refresh_order_totals(self, order: PurchaseExchangeOrder) -> None:
        order.total_items = len(order.items)
        order.total_quantity = sum(item.quantity for item in order.items)
        order.total_difference_amount = sum(
            (Decimal(str(item.difference_amount)) for item in order.items),
            start=Decimal("0"),
        )

    def _ensure_confirmable(self, order: PurchaseExchangeOrder) -> None:
        if not order.supplier_name:
            raise BadRequestError("确认换货前必须填写供应商")
        if not order.handler_name:
            raise BadRequestError("确认换货前必须填写经办人")
        if not order.items:
            raise BadRequestError("确认换货前至少需要一条明细")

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

    async def _get_order_or_404(self, order_id: uuid.UUID) -> PurchaseExchangeOrder:
        result = await self.db.execute(
            select(PurchaseExchangeOrder)
            .options(selectinload(PurchaseExchangeOrder.items))
            .where(PurchaseExchangeOrder.id == order_id, PurchaseExchangeOrder.owner_user_id == self.current_user.id)
        )
        order = result.scalar_one_or_none()
        if not order:
            raise NotFoundError("采购换货单")
        return order

    async def _generate_order_no(self) -> str:
        prefix = f"CGHH{datetime.now(timezone.utc):%Y%m%d}"
        result = await self.db.execute(
            select(PurchaseExchangeOrder.order_no)
            .where(PurchaseExchangeOrder.order_no.like(f"{prefix}%"))
            .order_by(PurchaseExchangeOrder.order_no.desc())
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
    def _as_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
