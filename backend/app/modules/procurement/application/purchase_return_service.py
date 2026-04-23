import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import and_, case, distinct, func, or_, select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.shared.web.exceptions import BadRequestError, NotFoundError
from app.modules.procurement.domain.purchase_return import PurchaseReturnOrder, PurchaseReturnOrderItem
from app.modules.identity.domain.user import User
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.procurement.contracts.purchase_return import (
    PurchaseReturnMetaOut,
    PurchaseReturnOrderDetailOut,
    PurchaseReturnOrderItemInput,
    PurchaseReturnOrderListResponse,
    PurchaseReturnOrderSummaryOut,
    PurchaseReturnOrderUpsert,
    PurchaseReturnProductOption,
    PurchaseReturnStatsOut,
    PurchaseReturnVehicleOption,
)
from app.shared.db.query_utils import (
    count_rows,
    next_prefixed_number,
    paginate_scalars,
    utc_day_bounds,
    utc_month_bounds,
)
from app.modules.audit.application.audit_log_service import log_audit_event
from app.modules.inventory.application.stock_locks import (
    lock_owned_skus,
    lock_vehicle_units_by_frame_numbers,
)
from app.modules.partners.application.query_helpers import list_counterparty_names_by_roles
from app.modules.inventory.application.warehouse_service import (
    list_enabled_warehouse_names,
    resolve_warehouse_name,
)
from app.shared.idempotency.service import execute_idempotent_request


class PurchaseReturnService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def list_orders(
        self,
        status: str | None = None,
        supplier_name: str | None = None,
        search: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> PurchaseReturnOrderListResponse:
        base_stmt = (
            select(PurchaseReturnOrder)
            .where(PurchaseReturnOrder.owner_user_id == self.owner_user_id)
            .order_by(PurchaseReturnOrder.return_at.desc(), PurchaseReturnOrder.created_at.desc())
        )
        if status and status != "全部":
            base_stmt = base_stmt.where(PurchaseReturnOrder.status == status)
        if supplier_name and supplier_name != "全部":
            base_stmt = base_stmt.where(PurchaseReturnOrder.supplier_name == supplier_name)
        if search:
            like = f"%{search.strip()}%"
            base_stmt = base_stmt.where(
                or_(
                    PurchaseReturnOrder.order_no.ilike(like),
                    PurchaseReturnOrder.supplier_name.ilike(like),
                )
            )
        if start_date:
            base_stmt = base_stmt.where(PurchaseReturnOrder.return_at >= start_date)
        if end_date:
            base_stmt = base_stmt.where(PurchaseReturnOrder.return_at <= end_date)

        total = await count_rows(self.db, base_stmt)
        items = await paginate_scalars(
            self.db,
            base_stmt.options(selectinload(PurchaseReturnOrder.items)),
            skip=skip,
            limit=limit,
        )
        return PurchaseReturnOrderListResponse(
            total=total,
            items=[PurchaseReturnOrderSummaryOut.model_validate(row) for row in items],
        )

    async def get_order(self, order_id: uuid.UUID) -> PurchaseReturnOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        return PurchaseReturnOrderDetailOut.model_validate(order)

    async def create_draft(self, data: PurchaseReturnOrderUpsert) -> PurchaseReturnOrderDetailOut:
        order = PurchaseReturnOrder(
            order_no=await self._generate_order_no(),
            owner_user_id=self.owner_user_id,
        )
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data)
        await self.db.flush()
        out = PurchaseReturnOrderDetailOut.model_validate(await self._get_order_or_404(order.id))
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create_draft",
            resource_type="purchase_return_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"创建采购退货草稿 {order.order_no}",
            detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
        )
        return out

    async def confirm_new(
        self,
        data: PurchaseReturnOrderUpsert,
        *,
        idempotency_key: str | None = None,
    ) -> PurchaseReturnOrderDetailOut:
        async def action() -> PurchaseReturnOrderDetailOut:
            order = PurchaseReturnOrder(
                order_no=await self._generate_order_no(),
                owner_user_id=self.owner_user_id,
            )
            self.db.add(order)
            await self.db.flush()
            await self._apply_upsert(order, data)
            await self._confirm_order(order)
            await self.db.flush()
            out = PurchaseReturnOrderDetailOut.model_validate(await self._get_order_or_404(order.id))
            await log_audit_event(
                self.db,
                current_user=self.current_user,
                action="confirm",
                resource_type="purchase_return_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.supplier_name,
                summary=f"确认采购退货单 {order.order_no}",
                detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
            )
            return out

        return await execute_idempotent_request(
            self.db,
            owner_user_id=self.owner_user_id,
            operation="purchase-return:confirm-new",
            idempotency_key=idempotency_key,
            request_payload=data,
            execute=action,
            load_existing=self.get_order,
        )

    async def update_draft(
        self, order_id: uuid.UUID, data: PurchaseReturnOrderUpsert
    ) -> PurchaseReturnOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        before = PurchaseReturnOrderDetailOut.model_validate(order).model_dump(mode="json")
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以编辑")
        await self._apply_upsert(order, data)
        await self.db.flush()
        out = PurchaseReturnOrderDetailOut.model_validate(await self._get_order_or_404(order.id))
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update_draft",
            resource_type="purchase_return_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"更新采购退货草稿 {order.order_no}",
            detail={
                "changes": data.model_dump(mode="json"),
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def confirm_existing(
        self,
        order_id: uuid.UUID,
        data: PurchaseReturnOrderUpsert | None = None,
        *,
        idempotency_key: str | None = None,
    ) -> PurchaseReturnOrderDetailOut:
        async def action() -> PurchaseReturnOrderDetailOut:
            order = await self._get_order_or_404(order_id, for_update=True)
            before = PurchaseReturnOrderDetailOut.model_validate(order).model_dump(mode="json")
            if order.status != "草稿":
                raise BadRequestError("只有草稿单可以确认退货")
            if data is not None:
                await self._apply_upsert(order, data)
            self._ensure_confirmable(order)
            await self._confirm_order(order)
            await self.db.flush()
            out = PurchaseReturnOrderDetailOut.model_validate(await self._get_order_or_404(order.id))
            await log_audit_event(
                self.db,
                current_user=self.current_user,
                action="confirm",
                resource_type="purchase_return_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.supplier_name,
                summary=f"确认采购退货单 {order.order_no}",
                detail={
                    "changes": data.model_dump(mode="json") if data is not None else None,
                    "before": before,
                    "after": out.model_dump(mode="json"),
                },
            )
            return out

        return await execute_idempotent_request(
            self.db,
            owner_user_id=self.owner_user_id,
            operation=f"purchase-return:confirm-existing:{order_id}",
            idempotency_key=idempotency_key,
            request_payload=data,
            execute=action,
            load_existing=self.get_order,
        )

    async def delete_draft(self, order_id: uuid.UUID) -> None:
        order = await self._get_order_or_404(order_id, for_update=True)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以删除")
        snapshot = PurchaseReturnOrderDetailOut.model_validate(order).model_dump(mode="json")
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="delete_draft",
            resource_type="purchase_return_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"删除采购退货草稿 {order.order_no}",
            detail={"before": snapshot},
        )
        await self.db.delete(order)
        await self.db.flush()

    async def void_order(self, order_id: uuid.UUID) -> PurchaseReturnOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        if order.status == "已作废":
            raise BadRequestError("该采购退货单已作废")

        if order.status == "草稿":
            order.status = "已作废"
            order.voided_at = datetime.now(timezone.utc)
            await self.db.flush()
            out = PurchaseReturnOrderDetailOut.model_validate(await self._get_order_or_404(order.id))
            await log_audit_event(
                self.db,
                current_user=self.current_user,
                action="void",
                resource_type="purchase_return_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.supplier_name,
                summary=f"作废采购退货单 {order.order_no}",
                detail={"result": out.model_dump(mode="json")},
            )
            return out

        sku_map = await lock_owned_skus(
            self.db,
            owner_user_id=self.owner_user_id,
            sku_ids=[item.sku_id for item in order.items],
        )
        units_by_frame = await lock_vehicle_units_by_frame_numbers(
            self.db,
            [frame_number for item in order.items for frame_number in item.frame_numbers]
        )

        for item in order.items:
            sku = sku_map.get(item.sku_id)
            if sku is None:
                raise BadRequestError("存在已失效的 SKU，无法作废该采购退货单")
            if len(item.frame_numbers) != item.quantity:
                raise BadRequestError(
                    f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 退货明细不完整，无法作废"
                )
            for frame_number in item.frame_numbers:
                unit = units_by_frame.get(frame_number)
                if unit is None or unit.sku_id != item.sku_id:
                    raise BadRequestError(
                        f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 车架号不存在：{frame_number}"
                    )
                if unit.status != "voided":
                    raise BadRequestError(
                        f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 车架号当前不可回滚：{frame_number}"
                    )

        for item in order.items:
            sku = sku_map[item.sku_id]
            sku.stock += item.quantity
            for frame_number in item.frame_numbers:
                unit = units_by_frame[frame_number]
                unit.status = "in_stock"
                unit.voided_at = None

        order.status = "已作废"
        order.voided_at = datetime.now(timezone.utc)
        await self.db.flush()
        out = PurchaseReturnOrderDetailOut.model_validate(await self._get_order_or_404(order.id))
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="void",
            resource_type="purchase_return_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"作废采购退货单 {order.order_no}",
            detail={"result": out.model_dump(mode="json")},
        )
        return out

    async def get_stats(self) -> PurchaseReturnStatsOut:
        today_start, tomorrow_start = utc_day_bounds()
        month_start, next_month_start = utc_month_bounds()
        result = await self.db.execute(
            select(
                func.coalesce(func.sum(case((PurchaseReturnOrder.status == "草稿", 1), else_=0)), 0),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    PurchaseReturnOrder.status == "已退货",
                                    PurchaseReturnOrder.return_at >= today_start,
                                    PurchaseReturnOrder.return_at < tomorrow_start,
                                ),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    PurchaseReturnOrder.status == "已退货",
                                    PurchaseReturnOrder.return_at >= month_start,
                                    PurchaseReturnOrder.return_at < next_month_start,
                                ),
                                PurchaseReturnOrder.total_quantity,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    PurchaseReturnOrder.status == "已退货",
                                    PurchaseReturnOrder.return_at >= month_start,
                                    PurchaseReturnOrder.return_at < next_month_start,
                                ),
                                PurchaseReturnOrder.total_amount,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
            ).where(PurchaseReturnOrder.owner_user_id == self.owner_user_id)
        )
        draft_count, today_return_count, month_return_quantity, month_return_amount = result.one()

        return PurchaseReturnStatsOut(
            today_return_count=int(today_return_count or 0),
            month_return_quantity=int(month_return_quantity or 0),
            draft_count=int(draft_count or 0),
            month_return_amount=Decimal(str(month_return_amount or 0)),
        )

    async def get_meta(self) -> PurchaseReturnMetaOut:
        handler_result = await self.db.execute(
            select(distinct(PurchaseReturnOrder.handler_name))
            .where(
                PurchaseReturnOrder.owner_user_id == self.owner_user_id,
                PurchaseReturnOrder.handler_name.is_not(None),
            )
            .order_by(PurchaseReturnOrder.handler_name)
        )
        return PurchaseReturnMetaOut(
            suppliers=await list_counterparty_names_by_roles(
                self.db,
                owner_user_id=self.owner_user_id,
                roles=["供应商"],
            ),
            handlers=[row for row in handler_result.scalars().all() if row],
            warehouses=await list_enabled_warehouse_names(self.db, owner_user_id=self.owner_user_id),
            product_options=[],
        )

    async def list_vehicle_options(
        self,
        *,
        search: str | None = None,
        limit: int = 300,
    ) -> list[PurchaseReturnVehicleOption]:
        stmt = (
            select(Vehicle)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                Vehicle.product_type == "整车",
            )
            .order_by(Vehicle.brand, Vehicle.model_name)
            .limit(limit)
        )
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    Vehicle.brand.ilike(like),
                    Vehicle.model_name.ilike(like),
                    Vehicle.vehicle_category.ilike(like),
                    Vehicle.vehicle_type.ilike(like),
                    Vehicle.battery_spec.ilike(like),
                )
            )

        result = await self.db.execute(stmt)
        return [self._build_vehicle_option(vehicle) for vehicle in result.scalars().all()]

    async def list_product_options(self, vehicle_id: uuid.UUID) -> list[PurchaseReturnProductOption]:
        vehicle = await self._get_vehicle_or_404(vehicle_id)
        return [self._build_product_option(vehicle, sku) for sku in vehicle.skus]

    async def _apply_upsert(self, order: PurchaseReturnOrder, data: PurchaseReturnOrderUpsert) -> None:
        return_at = data.return_at or order.return_at or datetime.now(timezone.utc)
        order.return_at = self._as_utc(return_at)
        order.supplier_name = self._normalize_optional_text(data.supplier_name)
        order.handler_name = self.current_user.real_name.strip()
        order.warehouse_name = await resolve_warehouse_name(
            self.db,
            owner_user_id=self.owner_user_id,
            requested_name=data.warehouse_name,
            existing_name=order.warehouse_name,
        )
        order.remark = self._normalize_optional_text(data.remark)
        await self._replace_items(order, data.items)
        self._refresh_order_totals(order)

    async def _replace_items(
        self, order: PurchaseReturnOrder, items: list[PurchaseReturnOrderItemInput]
    ) -> None:
        if order.id is not None:
            await self.db.execute(
                delete(PurchaseReturnOrderItem).where(PurchaseReturnOrderItem.order_id == order.id)
            )
            await self.db.flush()

        set_committed_value(order, "items", [])
        if not items:
            return

        product_map = await self._load_product_snapshot_map([item.sku_id for item in items])
        for index, item in enumerate(items):
            product = product_map.get(item.sku_id)
            if product is None:
                raise BadRequestError("存在无效的 SKU，无法保存采购退货单")

            unit_cost = Decimal(str(item.unit_cost or product["default_unit_cost"] or 0))
            frame_numbers = self._normalize_frame_numbers(item.frame_numbers)
            if len(frame_numbers) > item.quantity:
                raise BadRequestError(f"{product['vehicle_name']} 的车架号数量不能超过退货数量")

            order.items.append(
                PurchaseReturnOrderItem(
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
                    line_total=unit_cost * item.quantity,
                    frame_numbers=frame_numbers,
                    remark=self._normalize_optional_text(item.remark),
                    sort_order=index,
                )
            )

    def _refresh_order_totals(self, order: PurchaseReturnOrder) -> None:
        order.total_vehicle_types = len({item.vehicle_id for item in order.items})
        order.total_quantity = sum(item.quantity for item in order.items)
        order.total_amount = sum((Decimal(str(item.line_total)) for item in order.items), start=Decimal("0"))

    def _ensure_confirmable(self, order: PurchaseReturnOrder) -> None:
        if not order.supplier_name:
            raise BadRequestError("确认退货前必须填写供应商")
        if not order.handler_name:
            raise BadRequestError("确认退货前必须填写经办人")
        if not order.items:
            raise BadRequestError("确认退货前至少需要一条明细")

    async def _confirm_order(self, order: PurchaseReturnOrder) -> None:
        self._ensure_confirmable(order)
        sku_map = await lock_owned_skus(
            self.db,
            owner_user_id=self.owner_user_id,
            sku_ids=[item.sku_id for item in order.items],
        )
        frame_numbers = [frame_number for item in order.items for frame_number in item.frame_numbers]
        available_units_by_frame = await lock_vehicle_units_by_frame_numbers(
            self.db,
            frame_numbers,
            status="in_stock",
        )

        for item in order.items:
            sku = sku_map.get(item.sku_id)
            if sku is None:
                raise BadRequestError("存在已失效的 SKU，无法确认退货")
            if sku.stock < item.quantity:
                raise BadRequestError(
                    f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 当前库存不足"
                )
            if len(item.frame_numbers) != item.quantity:
                raise BadRequestError(
                    f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 选择的车架号数量必须与退货数量一致"
                )
            missing_frame = next(
                (
                    frame_number
                    for frame_number in item.frame_numbers
                    if frame_number not in available_units_by_frame
                    or available_units_by_frame[frame_number].sku_id != item.sku_id
                ),
                None,
            )
            if missing_frame:
                raise BadRequestError(
                    f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 车架号不可退货：{missing_frame}"
                )

        for item in order.items:
            sku = sku_map[item.sku_id]
            units = [available_units_by_frame[frame_number] for frame_number in item.frame_numbers]
            sku.stock -= item.quantity
            for unit in units:
                unit.status = "voided"
                unit.voided_at = datetime.now(timezone.utc)

        order.status = "已退货"
        order.confirmed_at = datetime.now(timezone.utc)
        order.voided_at = None

    async def _load_product_snapshot_map(self, sku_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
        result = await self.db.execute(
            select(VehicleSKU, Vehicle)
            .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
            .where(VehicleSKU.id.in_(sku_ids), Vehicle.owner_user_id == self.owner_user_id)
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
                "default_unit_cost": vehicle.cost_price,
            }
            for sku, vehicle in result.all()
        }

    async def _load_current_skus(self, sku_ids: list[uuid.UUID]) -> dict[uuid.UUID, VehicleSKU]:
        result = await self.db.execute(
            select(VehicleSKU)
            .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
            .where(VehicleSKU.id.in_(sku_ids), Vehicle.owner_user_id == self.owner_user_id)
        )
        rows = list(result.scalars().all())
        return {row.id: row for row in rows}

    async def _load_available_units(self, sku_ids: list[uuid.UUID]):
        from app.modules.procurement.domain.stock_in import VehicleUnit

        result = await self.db.execute(
            select(VehicleUnit)
            .where(VehicleUnit.sku_id.in_(sku_ids), VehicleUnit.status == "in_stock")
            .order_by(VehicleUnit.inbound_at.asc(), VehicleUnit.frame_number.asc())
        )
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in result.scalars().all():
            grouped.setdefault(row.sku_id, []).append(row)
        return grouped

    async def _load_units_by_frame_numbers(self, frame_numbers: list[str]):
        from app.modules.procurement.domain.stock_in import VehicleUnit

        if not frame_numbers:
            return {}

        result = await self.db.execute(
            select(VehicleUnit).where(VehicleUnit.frame_number.in_(frame_numbers))
        )
        rows = list(result.scalars().all())
        return {row.frame_number: row for row in rows}

    async def _get_vehicle_or_404(self, vehicle_id: uuid.UUID) -> Vehicle:
        result = await self.db.execute(
            select(Vehicle)
            .where(Vehicle.id == vehicle_id, Vehicle.owner_user_id == self.owner_user_id)
            .options(selectinload(Vehicle.skus))
        )
        vehicle = result.scalar_one_or_none()
        if vehicle is None:
            raise NotFoundError("车型")
        return vehicle

    async def _get_order_or_404(
        self, order_id: uuid.UUID, *, for_update: bool = False
    ) -> PurchaseReturnOrder:
        stmt = (
            select(PurchaseReturnOrder)
            .options(selectinload(PurchaseReturnOrder.items))
            .where(PurchaseReturnOrder.id == order_id, PurchaseReturnOrder.owner_user_id == self.owner_user_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        order = result.scalar_one_or_none()
        if not order:
            raise NotFoundError("采购退货单")
        return order

    async def _generate_order_no(self) -> str:
        prefix = f"CGTH{datetime.now(timezone.utc):%Y%m%d}"
        return await next_prefixed_number(
            self.db,
            namespace="purchase_return_order",
            prefix=prefix,
        )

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
            if re.fullmatch(r"[A-Z0-9]+", stripped) is None:
                raise BadRequestError(f"车架号只能包含英文字母和数字：{stripped}")
            if stripped in seen:
                raise BadRequestError(f"车架号重复：{stripped}")
            seen.add(stripped)
            normalized.append(stripped)
        return normalized

    @staticmethod
    def _build_vehicle_option(vehicle: Vehicle) -> PurchaseReturnVehicleOption:
        return PurchaseReturnVehicleOption(
            vehicle_id=vehicle.id,
            label=vehicle.model_name,
            brand=vehicle.brand,
            model_name=vehicle.model_name,
            vehicle_category=vehicle.vehicle_category,
            vehicle_type=vehicle.vehicle_type,
            battery_spec=vehicle.battery_spec,
            default_unit_cost=vehicle.cost_price,
        )

    @staticmethod
    def _build_product_option(vehicle: Vehicle, sku: VehicleSKU) -> PurchaseReturnProductOption:
        label = vehicle.model_name
        if sku.color:
            label = f"{label} · {sku.color}"
        return PurchaseReturnProductOption(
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

    @staticmethod
    def _as_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
