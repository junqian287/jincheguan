from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.catalog.domain.vehicle import Vehicle
from app.modules.procurement.domain.stock_in import StockInOrder, VehicleUnit
from app.modules.reporting.domain.profit import ProfitLine
from app.modules.sales.domain.sales_exchange import SalesExchangeOrder, SalesExchangeOrderItem
from app.modules.sales.domain.sales_return import SalesReturnOrder, SalesReturnOrderItem
from app.modules.sales.domain.stock_out import StockOutOrder, StockOutOrderItem

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


@dataclass(frozen=True)
class CostInfo:
    cost_amount: Decimal
    cost_status: str
    stock_in_order_id: uuid.UUID | None = None
    stock_in_order_no: str | None = None
    inbound_at: datetime | None = None


def money(value: Decimal | int | float | str | None) -> Decimal:
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def allocate_amount(total: Decimal | int | float | str | None, weights: list[Decimal]) -> list[Decimal]:
    if not weights:
        return []
    total_amount = money(total)
    normalized = [Decimal(str(weight or 0)) for weight in weights]
    weight_total = sum(normalized, start=Decimal("0"))
    if weight_total <= 0:
        normalized = [Decimal("1") for _ in weights]
        weight_total = Decimal(len(weights))

    shares: list[Decimal] = []
    used = ZERO
    for weight in normalized[:-1]:
        share = money(total_amount * weight / weight_total)
        shares.append(share)
        used += share
    shares.append(money(total_amount - used))
    return shares


class ProfitSnapshotService:
    def __init__(self, db: AsyncSession, owner_user_id: uuid.UUID) -> None:
        self.db = db
        self.owner_user_id = owner_user_id

    async def refresh_stock_out_order(self, order: StockOutOrder) -> None:
        await self._delete_lines("stock_out", order.id)
        if order.status != "已出库":
            return

        sale_amount_by_frame = self._sale_amount_by_frame(order)
        frame_numbers = list(sale_amount_by_frame)
        cost_by_frame = await self._resolve_costs(frame_numbers)
        for item in order.items:
            if not item.frame_numbers:
                continue
            for frame_number in item.frame_numbers:
                cost = cost_by_frame.get(frame_number, CostInfo(ZERO, "missing"))
                sale_amount = sale_amount_by_frame.get(frame_number, ZERO)
                self.db.add(
                    self._build_line(
                        event_type="sale",
                        event_at=order.outbound_at,
                        business_type=order.outbound_type,
                        source_order_type="stock_out",
                        source_order_id=order.id,
                        source_order_no=order.order_no,
                        source_order_item_id=item.id,
                        related_stock_out_order_id=order.id,
                        related_stock_out_order_no=order.order_no,
                        frame_number=frame_number,
                        vehicle_id=item.vehicle_id,
                        sku_id=item.sku_id,
                        vehicle_name=item.vehicle_name,
                        brand=item.brand,
                        vehicle_category=item.vehicle_category,
                        vehicle_type=item.vehicle_type,
                        battery_spec=item.battery_spec,
                        sku_color=item.sku_color,
                        customer_name=order.customer_name,
                        handler_name=order.handler_name,
                        quantity_change=1,
                        sale_amount=sale_amount,
                        cost_amount=cost.cost_amount if cost.cost_status == "resolved" else ZERO,
                        cost=cost,
                    )
                )

    async def refresh_sales_return_order(self, order: SalesReturnOrder) -> None:
        await self._delete_lines("sales_return", order.id)
        if order.status != "已退货":
            return

        frame_numbers = [frame for item in order.items for frame in item.frame_numbers]
        cost_by_frame = await self._resolve_costs(frame_numbers)
        for item in order.items:
            if not item.frame_numbers:
                continue
            refunds = allocate_amount(item.line_total, [Decimal("1") for _ in item.frame_numbers])
            for frame_number, refund_amount in zip(item.frame_numbers, refunds):
                cost = cost_by_frame.get(frame_number, CostInfo(ZERO, "missing"))
                self.db.add(
                    self._build_line(
                        event_type="return",
                        event_at=order.return_at,
                        business_type=order.business_type,
                        source_order_type="sales_return",
                        source_order_id=order.id,
                        source_order_no=order.order_no,
                        source_order_item_id=item.id,
                        related_stock_out_order_id=order.source_stock_out_order_id,
                        related_stock_out_order_no=order.source_stock_out_order_no,
                        frame_number=frame_number,
                        vehicle_id=item.vehicle_id,
                        sku_id=item.sku_id,
                        vehicle_name=item.vehicle_name,
                        brand=item.brand,
                        vehicle_category=item.vehicle_category,
                        vehicle_type=item.vehicle_type,
                        battery_spec=item.battery_spec,
                        sku_color=item.sku_color,
                        customer_name=order.customer_name,
                        handler_name=order.handler_name,
                        quantity_change=-1,
                        sale_amount=-refund_amount,
                        cost_amount=-(cost.cost_amount if cost.cost_status == "resolved" else ZERO),
                        cost=cost,
                    )
                )

    async def refresh_sales_exchange_order(self, order: SalesExchangeOrder) -> None:
        await self._delete_lines("sales_exchange", order.id)
        if order.status != "已完成":
            return

        source_order = await self._load_stock_out_order(order.source_stock_out_order_id)
        source_sale_amounts = self._sale_amount_by_frame(source_order) if source_order else {}
        source_frames = [frame for item in order.items for frame in item.frame_numbers]
        target_frames = [frame for item in order.items for frame in item.to_frame_numbers]
        source_costs = await self._resolve_costs(source_frames)
        target_costs = await self._resolve_costs(target_frames)
        vehicle_snapshots = await self._load_vehicle_snapshots(
            [vehicle_id for item in order.items for vehicle_id in (item.from_vehicle_id, item.to_vehicle_id)]
        )

        for item in order.items:
            pair_count = min(len(item.frame_numbers), len(item.to_frame_numbers))
            if pair_count <= 0:
                continue
            difference_amounts = allocate_amount(item.difference_amount, [Decimal("1") for _ in range(pair_count)])
            for index in range(pair_count):
                source_frame = item.frame_numbers[index]
                target_frame = item.to_frame_numbers[index]
                original_sale_amount = source_sale_amounts.get(source_frame, ZERO)
                source_cost = source_costs.get(source_frame, CostInfo(ZERO, "missing"))
                target_cost = target_costs.get(target_frame, CostInfo(ZERO, "missing"))

                self.db.add(
                    self._build_exchange_line(
                        item=item,
                        order=order,
                        event_type="exchange_return",
                        frame_number=source_frame,
                        vehicle_id=item.from_vehicle_id,
                        sku_id=item.from_sku_id,
                        vehicle_name=item.from_vehicle_name,
                        sku_color=item.from_sku_color,
                        vehicle_snapshot=vehicle_snapshots.get(item.from_vehicle_id, {}),
                        quantity_change=-1,
                        sale_amount=-original_sale_amount,
                        cost_amount=-(source_cost.cost_amount if source_cost.cost_status == "resolved" else ZERO),
                        cost=source_cost,
                    )
                )
                self.db.add(
                    self._build_exchange_line(
                        item=item,
                        order=order,
                        event_type="exchange_sale",
                        frame_number=target_frame,
                        vehicle_id=item.to_vehicle_id,
                        sku_id=item.to_sku_id,
                        vehicle_name=item.to_vehicle_name,
                        sku_color=item.to_sku_color,
                        vehicle_snapshot=vehicle_snapshots.get(item.to_vehicle_id, {}),
                        quantity_change=1,
                        sale_amount=original_sale_amount + difference_amounts[index],
                        cost_amount=target_cost.cost_amount if target_cost.cost_status == "resolved" else ZERO,
                        cost=target_cost,
                    )
                )

    async def _load_stock_out_order(self, order_id: uuid.UUID | None) -> StockOutOrder | None:
        if order_id is None:
            return None
        result = await self.db.execute(
            select(StockOutOrder)
            .options(selectinload(StockOutOrder.items))
            .where(StockOutOrder.owner_user_id == self.owner_user_id, StockOutOrder.id == order_id)
        )
        return result.scalar_one_or_none()

    async def _delete_lines(self, source_order_type: str, source_order_id: uuid.UUID) -> None:
        await self.db.execute(
            delete(ProfitLine).where(
                ProfitLine.owner_user_id == self.owner_user_id,
                ProfitLine.source_order_type == source_order_type,
                ProfitLine.source_order_id == source_order_id,
            )
        )

    def _sale_amount_by_frame(self, order: StockOutOrder) -> dict[str, Decimal]:
        tracked_items = [item for item in order.items if item.frame_numbers]
        if not tracked_items:
            return {}
        item_shares = allocate_amount(
            order.total_amount,
            [Decimal(str(item.line_total or 0)) for item in tracked_items],
        )
        sale_amounts: dict[str, Decimal] = {}
        for item, item_share in zip(tracked_items, item_shares):
            frame_shares = allocate_amount(item_share, [Decimal("1") for _ in item.frame_numbers])
            sale_amounts.update(dict(zip(item.frame_numbers, frame_shares)))
        return sale_amounts

    async def _resolve_costs(self, frame_numbers: list[str]) -> dict[str, CostInfo]:
        normalized_frames = sorted({frame for frame in frame_numbers if frame})
        if not normalized_frames:
            return {}

        unit_result = await self.db.execute(
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.frame_number.in_(normalized_frames),
            )
        )
        units = {unit.frame_number: unit for unit in unit_result.scalars().all()}
        stock_in_order_ids = {unit.order_id for unit in units.values() if unit.order_id is not None}
        if not stock_in_order_ids:
            return {frame: CostInfo(ZERO, "missing") for frame in normalized_frames}

        order_result = await self.db.execute(
            select(StockInOrder)
            .options(selectinload(StockInOrder.items))
            .where(StockInOrder.id.in_(stock_in_order_ids), StockInOrder.owner_user_id == self.owner_user_id)
        )
        orders = {order.id: order for order in order_result.scalars().all()}
        costs: dict[str, CostInfo] = {}
        for frame in normalized_frames:
            unit = units.get(frame)
            order = orders.get(unit.order_id) if unit is not None and unit.order_id is not None else None
            matched_item = None
            if order is not None and unit is not None:
                matched_item = next(
                    (
                        item
                        for item in order.items
                        if item.sku_id == unit.sku_id and frame in (item.frame_numbers or [])
                    ),
                    None,
                )
            if order is None or matched_item is None:
                costs[frame] = CostInfo(ZERO, "missing")
                continue
            costs[frame] = CostInfo(
                cost_amount=money(matched_item.unit_cost),
                cost_status="resolved",
                stock_in_order_id=order.id,
                stock_in_order_no=order.order_no,
                inbound_at=order.inbound_at,
            )
        return costs

    async def _load_vehicle_snapshots(self, vehicle_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
        normalized_ids = sorted(set(vehicle_ids), key=str)
        if not normalized_ids:
            return {}
        result = await self.db.execute(
            select(Vehicle).where(Vehicle.owner_user_id == self.owner_user_id, Vehicle.id.in_(normalized_ids))
        )
        return {
            vehicle.id: {
                "brand": vehicle.brand,
                "vehicle_category": vehicle.vehicle_category,
                "vehicle_type": vehicle.vehicle_type,
                "battery_spec": vehicle.battery_spec,
            }
            for vehicle in result.scalars().all()
        }

    def _build_exchange_line(
        self,
        *,
        item: SalesExchangeOrderItem,
        order: SalesExchangeOrder,
        event_type: str,
        frame_number: str,
        vehicle_id: uuid.UUID,
        sku_id: uuid.UUID,
        vehicle_name: str,
        sku_color: str | None,
        vehicle_snapshot: dict,
        quantity_change: int,
        sale_amount: Decimal,
        cost_amount: Decimal,
        cost: CostInfo,
    ) -> ProfitLine:
        return self._build_line(
            event_type=event_type,
            event_at=order.exchange_at,
            business_type=order.business_type,
            source_order_type="sales_exchange",
            source_order_id=order.id,
            source_order_no=order.order_no,
            source_order_item_id=item.id,
            related_stock_out_order_id=order.source_stock_out_order_id,
            related_stock_out_order_no=order.source_stock_out_order_no,
            frame_number=frame_number,
            vehicle_id=vehicle_id,
            sku_id=sku_id,
            vehicle_name=vehicle_name,
            brand=vehicle_snapshot.get("brand") or "",
            vehicle_category=vehicle_snapshot.get("vehicle_category"),
            vehicle_type=vehicle_snapshot.get("vehicle_type"),
            battery_spec=vehicle_snapshot.get("battery_spec"),
            sku_color=sku_color,
            customer_name=order.customer_name,
            handler_name=order.handler_name,
            quantity_change=quantity_change,
            sale_amount=sale_amount,
            cost_amount=cost_amount,
            cost=cost,
        )

    def _build_line(
        self,
        *,
        event_type: str,
        event_at: datetime,
        business_type: str | None,
        source_order_type: str,
        source_order_id: uuid.UUID,
        source_order_no: str,
        source_order_item_id: uuid.UUID | None,
        related_stock_out_order_id: uuid.UUID | None,
        related_stock_out_order_no: str | None,
        frame_number: str,
        vehicle_id: uuid.UUID,
        sku_id: uuid.UUID,
        vehicle_name: str,
        brand: str,
        vehicle_category: str | None,
        vehicle_type: str | None,
        battery_spec: str | None,
        sku_color: str | None,
        customer_name: str | None,
        handler_name: str | None,
        quantity_change: int,
        sale_amount: Decimal,
        cost_amount: Decimal,
        cost: CostInfo,
    ) -> ProfitLine:
        normalized_sale_amount = money(sale_amount)
        normalized_cost_amount = money(cost_amount)
        return ProfitLine(
            owner_user_id=self.owner_user_id,
            event_type=event_type,
            event_at=event_at,
            business_type=business_type,
            source_order_type=source_order_type,
            source_order_id=source_order_id,
            source_order_no=source_order_no,
            source_order_item_id=source_order_item_id,
            related_stock_out_order_id=related_stock_out_order_id,
            related_stock_out_order_no=related_stock_out_order_no,
            frame_number=frame_number,
            vehicle_id=vehicle_id,
            sku_id=sku_id,
            vehicle_name=vehicle_name,
            brand=brand,
            vehicle_category=vehicle_category,
            vehicle_type=vehicle_type,
            battery_spec=battery_spec,
            sku_color=sku_color,
            customer_name=customer_name,
            handler_name=handler_name,
            quantity_change=quantity_change,
            sale_amount=normalized_sale_amount,
            cost_amount=normalized_cost_amount,
            gross_profit=money(normalized_sale_amount - normalized_cost_amount),
            cost_status=cost.cost_status,
            stock_in_order_id=cost.stock_in_order_id,
            stock_in_order_no=cost.stock_in_order_no,
            inbound_at=cost.inbound_at,
        )
