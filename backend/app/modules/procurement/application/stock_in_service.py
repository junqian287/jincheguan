import uuid
from datetime import datetime, timezone
from decimal import Decimal
import re

from sqlalchemy import and_, case, delete, distinct, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.shared.web.exceptions import BadRequestError, NotFoundError
from app.modules.procurement.domain.stock_in import StockInOrder, StockInOrderItem, StockMovement, VehicleUnit
from app.modules.identity.domain.user import User
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.procurement.contracts.stock_in import (
    StockInMetaOut,
    StockInOrderDetailOut,
    StockInOrderItemInput,
    StockInOrderListResponse,
    StockInOrderSummaryOut,
    StockInOrderUpsert,
    StockInProductOption,
    StockInStatsOut,
    StockInVehicleOption,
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
    lock_frame_number_keys,
    lock_owned_skus,
    lock_vehicle_units_by_frame_numbers,
)
from app.modules.inventory.application.stock_balance_service import adjust_warehouse_stock
from app.modules.partners.application.query_helpers import list_counterparty_names_by_roles
from app.shared.idempotency.service import execute_idempotent_request
from app.modules.inventory.application.warehouse_service import (
    list_enabled_warehouse_names,
    resolve_warehouse_name,
)
from app.shared.security.permissions import has_permission

FRAME_TRACKED_CATEGORIES = {"两轮车", "三轮车"}


def _inventory_category(vehicle: Vehicle) -> str:
    return vehicle.vehicle_category or vehicle.product_type


def _requires_frame_tracking(vehicle_category: str | None) -> bool:
    return vehicle_category in FRAME_TRACKED_CATEGORIES


class StockInService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    @property
    def _can_view_cost(self) -> bool:
        return has_permission(self.current_user.permissions, "cost.view")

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
        base_stmt = (
            select(StockInOrder)
            .where(StockInOrder.owner_user_id == self.owner_user_id)
            .order_by(StockInOrder.inbound_at.desc(), StockInOrder.created_at.desc())
        )

        if status and status != "全部":
            base_stmt = base_stmt.where(StockInOrder.status == status)
        if supplier_name and supplier_name != "全部":
            base_stmt = base_stmt.where(StockInOrder.supplier_name == supplier_name)
        if search:
            like = f"%{search.strip()}%"
            base_stmt = base_stmt.where(
                or_(
                    StockInOrder.order_no.ilike(like),
                    StockInOrder.supplier_name.ilike(like),
                )
            )
        if start_date:
            base_stmt = base_stmt.where(StockInOrder.inbound_at >= start_date)
        if end_date:
            base_stmt = base_stmt.where(StockInOrder.inbound_at <= end_date)

        total = await count_rows(self.db, base_stmt)
        items = await paginate_scalars(
            self.db,
            base_stmt.options(selectinload(StockInOrder.items)),
            skip=skip,
            limit=limit,
        )
        return StockInOrderListResponse(
            total=total,
            items=[self._serialize_order_summary(row) for row in items],
        )

    async def get_order(self, order_id: uuid.UUID) -> StockInOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        return self._serialize_order(order)

    async def create_draft(self, data: StockInOrderUpsert) -> StockInOrderDetailOut:
        order = StockInOrder(order_no=await self._generate_order_no(), owner_user_id=self.owner_user_id)
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data, require_complete=False)
        await self.db.flush()
        out = self._serialize_order(await self._get_order_or_404(order.id))
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create_draft",
            resource_type="stock_in_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"创建入库草稿 {order.order_no}",
            detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
        )
        return out

    async def update_draft(
        self, order_id: uuid.UUID, data: StockInOrderUpsert
    ) -> StockInOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        before = self._serialize_order(order).model_dump(mode="json")
        if order.status not in {"草稿", "已驳回"}:
            raise BadRequestError("只有草稿或已驳回入库单可以编辑")
        await self._apply_upsert(order, data, require_complete=False)
        await self.db.flush()
        out = self._serialize_order(await self._get_order_or_404(order.id))
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update_draft",
            resource_type="stock_in_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"更新入库草稿 {order.order_no}",
            detail={
                "changes": data.model_dump(mode="json"),
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def submit_for_approval(self, order_id: uuid.UUID) -> StockInOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        before = self._serialize_order(order).model_dump(mode="json")
        if order.status not in {"草稿", "已驳回"}:
            raise BadRequestError("只有草稿或已驳回入库单可以提交审核")
        self._ensure_submittable(order)
        await self._validate_order_frame_numbers(order)
        now = datetime.now(timezone.utc)
        order.status = "待审核"
        order.submitted_at = now
        order.reviewed_at = None
        order.reviewer_name = None
        order.reject_reason = None
        await self.db.flush()
        out = self._serialize_order(await self._get_order_or_404(order.id))
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="submit_approval",
            resource_type="stock_in_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"提交入库单审核 {order.order_no}",
            detail={"before": before, "after": out.model_dump(mode="json")},
        )
        return out

    async def approve_pending(
        self,
        order_id: uuid.UUID,
        data: StockInOrderUpsert,
        *,
        idempotency_key: str | None = None,
    ) -> StockInOrderDetailOut:
        if not self._can_view_cost:
            raise BadRequestError("审核入库前必须拥有成本查看权限")

        async def action() -> StockInOrderDetailOut:
            order = await self._get_order_or_404(order_id, for_update=True)
            before = self._serialize_order(order).model_dump(mode="json")
            if order.status != "待审核":
                raise BadRequestError("只有待审核入库单可以审核")
            await self._apply_upsert(
                order,
                data,
                require_complete=True,
                require_unit_cost=True,
                preserve_handler=True,
            )
            await self._confirm_order(order)
            order.reviewed_at = datetime.now(timezone.utc)
            order.reviewer_name = self.current_user.real_name.strip()
            order.reject_reason = None
            await self.db.flush()
            out = self._serialize_order(await self._get_order_or_404(order.id))
            await log_audit_event(
                self.db,
                current_user=self.current_user,
                action="approve",
                resource_type="stock_in_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.supplier_name,
                summary=f"审核确认入库单 {order.order_no}",
                detail={
                    "changes": data.model_dump(mode="json"),
                    "before": before,
                    "after": out.model_dump(mode="json"),
                },
            )
            return out

        return await execute_idempotent_request(
            self.db,
            owner_user_id=self.owner_user_id,
            operation=f"stock-in:approve:{order_id}",
            idempotency_key=idempotency_key,
            request_payload=data,
            execute=action,
            load_existing=self.get_order,
        )

    async def reject_pending(self, order_id: uuid.UUID, reason: str) -> StockInOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        before = self._serialize_order(order).model_dump(mode="json")
        if order.status != "待审核":
            raise BadRequestError("只有待审核入库单可以驳回")
        order.status = "已驳回"
        order.reviewed_at = datetime.now(timezone.utc)
        order.reviewer_name = self.current_user.real_name.strip()
        order.reject_reason = reason.strip()
        await self.db.flush()
        out = self._serialize_order(await self._get_order_or_404(order.id))
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="reject",
            resource_type="stock_in_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"驳回入库单 {order.order_no}",
            detail={"reason": reason, "before": before, "after": out.model_dump(mode="json")},
        )
        return out

    async def confirm_new(
        self,
        data: StockInOrderUpsert,
        *,
        idempotency_key: str | None = None,
    ) -> StockInOrderDetailOut:
        if not self._can_view_cost:
            raise BadRequestError("确认入库前必须拥有成本查看权限")

        async def action() -> StockInOrderDetailOut:
            order = StockInOrder(order_no=await self._generate_order_no(), owner_user_id=self.owner_user_id)
            self.db.add(order)
            await self.db.flush()
            await self._apply_upsert(order, data, require_complete=True)
            await self._confirm_order(order)
            await self.db.flush()
            out = self._serialize_order(await self._get_order_or_404(order.id))
            await log_audit_event(
                self.db,
                current_user=self.current_user,
                action="confirm",
                resource_type="stock_in_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.supplier_name,
                summary=f"确认入库单 {order.order_no}",
                detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
            )
            return out

        return await execute_idempotent_request(
            self.db,
            owner_user_id=self.owner_user_id,
            operation="stock-in:confirm-new",
            idempotency_key=idempotency_key,
            request_payload=data,
            execute=action,
            load_existing=self.get_order,
        )

    async def confirm_existing(
        self,
        order_id: uuid.UUID,
        data: StockInOrderUpsert | None = None,
        *,
        idempotency_key: str | None = None,
    ) -> StockInOrderDetailOut:
        if not self._can_view_cost:
            raise BadRequestError("确认入库前必须拥有成本查看权限")

        async def action() -> StockInOrderDetailOut:
            order = await self._get_order_or_404(order_id, for_update=True)
            before = self._serialize_order(order).model_dump(mode="json")
            if order.status != "草稿":
                raise BadRequestError("只有草稿单可以确认入库")
            if data is not None:
                await self._apply_upsert(order, data, require_complete=True)
            else:
                self._ensure_confirmable(order)
            await self._confirm_order(order)
            await self.db.flush()
            out = self._serialize_order(await self._get_order_or_404(order.id))
            await log_audit_event(
                self.db,
                current_user=self.current_user,
                action="confirm",
                resource_type="stock_in_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.supplier_name,
                summary=f"确认入库单 {order.order_no}",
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
            operation=f"stock-in:confirm-existing:{order_id}",
            idempotency_key=idempotency_key,
            request_payload=data,
            execute=action,
            load_existing=self.get_order,
        )

    async def delete_draft(self, order_id: uuid.UUID) -> None:
        order = await self._get_order_or_404(order_id, for_update=True)
        if order.status not in {"草稿", "已驳回"}:
            raise BadRequestError("只有草稿或已驳回入库单可以删除")
        snapshot = self._serialize_order(order).model_dump(mode="json")
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="delete_draft",
            resource_type="stock_in_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"删除入库草稿 {order.order_no}",
            detail={"before": snapshot},
        )
        await self.db.delete(order)
        await self.db.flush()

    async def void_confirmed(self, order_id: uuid.UUID) -> StockInOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        if order.status != "已入库":
            raise BadRequestError("只有已入库单可以作废")
        units_by_sku = await self._load_units_for_order(order.id, for_update=True)
        for item in order.items:
            if not _requires_frame_tracking(item.vehicle_category):
                continue
            units = units_by_sku.get(item.sku_id, [])
            unit_map = {unit.frame_number: unit for unit in units}
            invalid_frame = next(
                (
                    frame_number
                    for frame_number in item.frame_numbers
                    if frame_number not in unit_map or unit_map[frame_number].status != "in_stock"
                ),
                None,
            )
            if invalid_frame:
                raise BadRequestError(f"车架号已发生后续业务，不能作废入库单：{invalid_frame}")

        sku_map = await lock_owned_skus(
            self.db,
            owner_user_id=self.owner_user_id,
            sku_ids=[item.sku_id for item in order.items],
        )
        now = datetime.now(timezone.utc)
        for item in order.items:
            sku = sku_map.get(item.sku_id)
            if sku is None:
                raise BadRequestError("存在已失效的 SKU，无法作废入库单")
            before = sku.stock
            sku.stock -= item.quantity
            if sku.stock < 0:
                raise BadRequestError(
                    f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 当前库存不足，不能作废入库单"
                )
            await adjust_warehouse_stock(
                self.db,
                owner_user_id=self.owner_user_id,
                sku_id=item.sku_id,
                warehouse_name=order.warehouse_name,
                quantity_delta=-item.quantity,
                product_label=f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''}",
            )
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
                    remark="作废入库",
                )
            )
            for unit in units_by_sku.get(item.sku_id, []):
                if unit.frame_number in item.frame_numbers:
                    unit.status = "voided"
                    unit.voided_at = now

        order.status = "已作废"
        order.voided_at = now
        await self.db.flush()
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="void",
            resource_type="stock_in_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"作废入库单 {order.order_no}",
        )
        await self.db.refresh(order)
        return self._serialize_order(order)

    async def get_stats(self) -> StockInStatsOut:
        today_start, tomorrow_start = utc_day_bounds()
        month_start, next_month_start = utc_month_bounds()
        result = await self.db.execute(
            select(
                func.coalesce(func.sum(case((StockInOrder.status == "草稿", 1), else_=0)), 0),
                func.coalesce(func.sum(case((StockInOrder.status == "待审核", 1), else_=0)), 0),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    StockInOrder.status == "已入库",
                                    StockInOrder.inbound_at >= today_start,
                                    StockInOrder.inbound_at < tomorrow_start,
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
                                    StockInOrder.status == "已入库",
                                    StockInOrder.inbound_at >= month_start,
                                    StockInOrder.inbound_at < next_month_start,
                                ),
                                StockInOrder.total_quantity,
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
                                    StockInOrder.status == "已入库",
                                    StockInOrder.inbound_at >= month_start,
                                    StockInOrder.inbound_at < next_month_start,
                                ),
                                StockInOrder.total_amount,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
            ).where(StockInOrder.owner_user_id == self.owner_user_id)
        )
        (
            draft_count,
            pending_approval_count,
            today_confirmed_count,
            month_confirmed_quantity,
            month_confirmed_amount,
        ) = result.one()

        return StockInStatsOut(
            today_confirmed_count=int(today_confirmed_count or 0),
            month_confirmed_quantity=int(month_confirmed_quantity or 0),
            draft_count=int(draft_count or 0),
            pending_approval_count=int(pending_approval_count or 0),
            month_confirmed_amount=(
                Decimal(str(month_confirmed_amount or 0)) if self._can_view_cost else None
            ),
        )

    async def get_meta(self) -> StockInMetaOut:
        handler_result = await self.db.execute(
            select(distinct(StockInOrder.handler_name))
            .where(
                StockInOrder.owner_user_id == self.owner_user_id,
                StockInOrder.handler_name.is_not(None),
            )
            .order_by(StockInOrder.handler_name)
        )
        return StockInMetaOut(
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
    ) -> list[StockInVehicleOption]:
        stmt = (
            select(Vehicle)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
            )
            .options(selectinload(Vehicle.skus))
            .order_by(Vehicle.brand, Vehicle.model_name)
            .limit(limit)
        )
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    Vehicle.brand.ilike(like),
                    Vehicle.model_name.ilike(like),
                    Vehicle.product_type.ilike(like),
                    Vehicle.compatible_model.ilike(like),
                    Vehicle.vehicle_category.ilike(like),
                    Vehicle.vehicle_type.ilike(like),
                    Vehicle.battery_spec.ilike(like),
                )
            )

        result = await self.db.execute(stmt)
        return [
            self._build_vehicle_option(vehicle, include_cost=self._can_view_cost)
            for vehicle in result.scalars().all()
        ]

    async def list_product_options(self, vehicle_id: uuid.UUID) -> list[StockInProductOption]:
        vehicle = await self._get_vehicle_or_404(vehicle_id)
        return [
            self._build_product_option(vehicle, sku, include_cost=self._can_view_cost)
            for sku in vehicle.skus
        ]

    async def _apply_upsert(
        self,
        order: StockInOrder,
        data: StockInOrderUpsert,
        require_complete: bool,
        *,
        require_unit_cost: bool = False,
        preserve_handler: bool = False,
    ) -> None:
        inbound_at = data.inbound_at or order.inbound_at or datetime.now(timezone.utc)
        order.inbound_at = self._as_utc(inbound_at)
        order.supplier_name = self._normalize_optional_text(data.supplier_name)
        if not preserve_handler or not order.handler_name:
            order.handler_name = self.current_user.real_name.strip()
        order.warehouse_name = await resolve_warehouse_name(
            self.db,
            owner_user_id=self.owner_user_id,
            requested_name=data.warehouse_name,
            existing_name=order.warehouse_name,
        )
        await self._replace_items(
            order,
            data.items,
            require_complete=require_complete,
            require_unit_cost=require_unit_cost,
        )
        self._refresh_order_totals(order)
        if require_complete:
            self._ensure_confirmable(order)

    async def _replace_items(
        self,
        order: StockInOrder,
        items: list[StockInOrderItemInput],
        require_complete: bool,
        *,
        require_unit_cost: bool = False,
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
            if require_unit_cost and unit_cost is None:
                raise BadRequestError("审核入库前必须填写进价")
            if unit_cost is None and require_complete:
                unit_cost = product["default_unit_cost"]
            if unit_cost is None:
                unit_cost = 0
            unit_cost = Decimal(str(unit_cost or 0))
            line_total = unit_cost * item.quantity
            frame_numbers = self._normalize_frame_numbers(item.frame_numbers)
            requires_frame_tracking = _requires_frame_tracking(product["vehicle_category"])
            if frame_numbers and not requires_frame_tracking:
                raise BadRequestError(f"{product['vehicle_name']} 无需录入车架号")
            if require_complete and requires_frame_tracking and not frame_numbers:
                raise BadRequestError(
                    f"{product['vehicle_name']} 必须录入车架号后才能确认入库"
                )
            if frame_numbers and requires_frame_tracking:
                self._validate_frame_numbers(
                    frame_numbers=frame_numbers,
                    vehicle_name=product["vehicle_name"],
                    vehicle_category=product["vehicle_category"],
                )
            if require_complete and requires_frame_tracking and len(frame_numbers) != item.quantity:
                raise BadRequestError(
                    f"{product['vehicle_name']} 的车架号数量需与入库数量一致"
                )
            if not require_complete and requires_frame_tracking and len(frame_numbers) > item.quantity:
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

    def _ensure_submittable(self, order: StockInOrder) -> None:
        if not order.supplier_name:
            raise BadRequestError("提交审核前必须填写供应商")
        if not order.handler_name:
            raise BadRequestError("提交审核前必须填写经办人")
        if not order.items:
            raise BadRequestError("提交审核前至少需要一条明细")

    async def _confirm_order(self, order: StockInOrder) -> None:
        self._ensure_confirmable(order)
        frame_numbers = [frame_number for item in order.items for frame_number in item.frame_numbers]
        await lock_frame_number_keys(self.db, frame_numbers)
        existing_units_by_frame = await lock_vehicle_units_by_frame_numbers(
            self.db,
            frame_numbers,
            owner_user_id=self.owner_user_id,
        )
        await self._validate_order_frame_numbers(order, existing_units_by_frame=existing_units_by_frame)
        sku_map = await lock_owned_skus(
            self.db,
            owner_user_id=self.owner_user_id,
            sku_ids=[item.sku_id for item in order.items],
        )
        for item in order.items:
            sku = sku_map.get(item.sku_id)
            if sku is None:
                raise BadRequestError("存在已失效的 SKU，无法确认入库")

        for item in order.items:
            sku = sku_map[item.sku_id]
            before = sku.stock
            sku.stock += item.quantity
            await adjust_warehouse_stock(
                self.db,
                owner_user_id=self.owner_user_id,
                sku_id=item.sku_id,
                warehouse_name=order.warehouse_name,
                quantity_delta=item.quantity,
                product_label=f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''}",
            )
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
                    remark="确认入库",
                )
            )

        await self._upsert_vehicle_units(order, existing_units_by_frame)
        order.status = "已入库"
        order.confirmed_at = datetime.now(timezone.utc)
        order.voided_at = None

    async def _load_product_snapshot_map(self, sku_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
        result = await self.db.execute(
            select(VehicleSKU, Vehicle)
            .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
            .where(VehicleSKU.id.in_(sku_ids), Vehicle.owner_user_id == self.owner_user_id)
        )
        rows = result.all()
        return {
            sku.id: {
                "vehicle_id": vehicle.id,
                "vehicle_name": vehicle.model_name,
                "brand": vehicle.brand,
                "vehicle_category": vehicle.vehicle_category or vehicle.product_type,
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
            .where(VehicleSKU.id.in_(sku_ids), Vehicle.owner_user_id == self.owner_user_id)
        )
        rows = list(result.scalars().all())
        return {row.id: row for row in rows}

    async def _load_units_for_order(
        self, order_id: uuid.UUID, *, for_update: bool = False
    ) -> dict[uuid.UUID, list[VehicleUnit]]:
        stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.order_id == order_id,
            )
            .order_by(VehicleUnit.frame_number.asc())
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in result.scalars().all():
            grouped.setdefault(row.sku_id, []).append(row)
        return grouped

    async def _get_vehicle_or_404(self, vehicle_id: uuid.UUID) -> Vehicle:
        result = await self.db.execute(
            select(Vehicle)
            .where(Vehicle.id == vehicle_id, Vehicle.owner_user_id == self.owner_user_id)
            .options(selectinload(Vehicle.skus))
        )
        vehicle = result.scalar_one_or_none()
        if not vehicle:
            raise NotFoundError("车型")
        return vehicle

    async def _get_order_or_404(self, order_id: uuid.UUID, *, for_update: bool = False) -> StockInOrder:
        stmt = (
            select(StockInOrder)
            .options(selectinload(StockInOrder.items), selectinload(StockInOrder.movements))
            .where(StockInOrder.id == order_id, StockInOrder.owner_user_id == self.owner_user_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        order = result.scalar_one_or_none()
        if not order:
            raise NotFoundError("入库单")
        return order

    async def _generate_order_no(self) -> str:
        prefix = f"RK{datetime.now(timezone.utc):%Y%m%d}"
        return await next_prefixed_number(
            self.db,
            namespace="stock_in_order",
            prefix=prefix,
        )

    @staticmethod
    def _build_vehicle_option(vehicle: Vehicle, *, include_cost: bool = True) -> StockInVehicleOption:
        inventory_category = _inventory_category(vehicle)
        return StockInVehicleOption(
            vehicle_id=vehicle.id,
            label=vehicle.model_name,
            brand=vehicle.brand,
            model_name=vehicle.model_name,
            vehicle_category=inventory_category,
            vehicle_type=vehicle.vehicle_type,
            battery_spec=vehicle.battery_spec,
            product_type=vehicle.product_type,
            requires_frame_tracking=_requires_frame_tracking(inventory_category),
            compatible_model=vehicle.compatible_model,
            default_unit_cost=vehicle.cost_price if include_cost else None,
            available=len(vehicle.skus) > 0,
            unavailable_reason=None if vehicle.skus else "该车型未配置 SKU",
        )

    @staticmethod
    def _build_product_option(
        vehicle: Vehicle, sku: VehicleSKU, *, include_cost: bool = True
    ) -> StockInProductOption:
        inventory_category = _inventory_category(vehicle)
        label = vehicle.model_name
        if sku.color:
            label = f"{label} · {sku.color}"
        return StockInProductOption(
            sku_id=sku.id,
            vehicle_id=vehicle.id,
            label=label,
            brand=vehicle.brand,
            model_name=vehicle.model_name,
            vehicle_category=inventory_category,
            vehicle_type=vehicle.vehicle_type,
            battery_spec=vehicle.battery_spec,
            product_type=vehicle.product_type,
            requires_frame_tracking=_requires_frame_tracking(inventory_category),
            compatible_model=vehicle.compatible_model,
            color=sku.color,
            current_stock=sku.stock,
            default_unit_cost=vehicle.cost_price if include_cost else None,
        )

    @staticmethod
    def _normalize_optional_text(value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    def _serialize_order_summary(self, order: StockInOrder) -> StockInOrderSummaryOut:
        out = StockInOrderSummaryOut.model_validate(order)
        if not self._can_view_cost:
            out.total_amount = None
        return out

    def _serialize_order(self, order: StockInOrder) -> StockInOrderDetailOut:
        out = StockInOrderDetailOut.model_validate(order)
        if not self._can_view_cost:
            out.total_amount = None
            for item in out.items:
                item.unit_cost = None
                item.line_total = None
        return out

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

        allowed_lengths = (
            {17}
            if vehicle_category == "三轮车"
            else {15, 17}
            if vehicle_category == "两轮车"
            else None
        )
        for frame_number in frame_numbers:
            if re.fullmatch(r"[A-Z0-9]+", frame_number) is None:
                raise BadRequestError(f"{vehicle_name} 的车架号只能包含英文字母和数字")
            if allowed_lengths is not None and len(frame_number) not in allowed_lengths:
                expected_lengths_text = " 或 ".join(str(length) for length in sorted(allowed_lengths))
                raise BadRequestError(
                    f"{vehicle_name} 的车架号长度不正确：{vehicle_category}必须为 {expected_lengths_text} 位"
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

        pending_stmt = (
            select(StockInOrderItem, StockInOrder)
            .join(StockInOrder, StockInOrder.id == StockInOrderItem.order_id)
            .where(
                StockInOrder.owner_user_id == self.owner_user_id,
                StockInOrder.status == "待审核",
            )
        )
        if exclude_order_id is not None:
            pending_stmt = pending_stmt.where(StockInOrder.id != exclude_order_id)

        pending_result = await self.db.execute(pending_stmt)
        for item, order in pending_result.all():
            duplicate = next(
                (
                    frame_number
                    for frame_number in (item.frame_numbers or [])
                    if frame_number in frame_numbers
                ),
                None,
            )
            if duplicate:
                raise BadRequestError(f"车架号已存在于待审核入库单 {order.order_no}：{duplicate}")

    async def _validate_order_frame_numbers(
        self,
        order: StockInOrder,
        *,
        existing_units_by_frame: dict[str, VehicleUnit] | None = None,
    ) -> None:
        frame_numbers_seen: set[str] = set()
        for item in order.items:
            if not _requires_frame_tracking(item.vehicle_category):
                if item.frame_numbers:
                    raise BadRequestError(f"{item.vehicle_name} 无需录入车架号")
                continue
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

        if existing_units_by_frame is None:
            await self._ensure_frame_numbers_unique(
                frame_numbers=frame_numbers_seen,
                exclude_order_id=order.id,
            )
            return

        for row in existing_units_by_frame.values():
            if order.id is not None and row.order_id == order.id:
                continue
            raise BadRequestError(f"车架号已存在：{row.frame_number}")

    async def _upsert_vehicle_units(
        self,
        order: StockInOrder,
        existing_units: dict[str, VehicleUnit] | None = None,
    ) -> None:
        existing_units = existing_units or {}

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
                            source_order_type="stock_in",
                            source_order_id=order.id,
                            source_order_no=order.order_no,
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
                existing.source_order_type = "stock_in"
                existing.source_order_id = order.id
                existing.source_order_no = order.order_no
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
