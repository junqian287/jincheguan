import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import and_, case, delete, distinct, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.shared.web.exceptions import BadRequestError, NotFoundError
from app.modules.finance.domain.account import Account
from app.modules.partners.domain.counterparty import Counterparty
from app.modules.finance.domain.finance import FinancialRecord
from app.modules.sales.domain.sales_exchange import SalesExchangeOrder
from app.modules.sales.domain.sales_return import SalesReturnOrder
from app.modules.procurement.domain.stock_in import VehicleUnit
from app.modules.sales.domain.stock_out import StockOutMovement, StockOutOrder, StockOutOrderItem
from app.modules.identity.domain.user import User
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.sales.contracts.stock_out import (
    StockOutAccountOption,
    StockOutFrameOptionsOut,
    StockOutMetaOut,
    StockOutOrderDetailOut,
    StockOutOrderItemInput,
    StockOutOrderListResponse,
    StockOutOrderSummaryOut,
    StockOutOrderUpsert,
    StockOutProductOption,
    StockOutStatsOut,
    StockOutVehicleOption,
    VehicleUnitOutboundFlags,
)
from app.shared.db.query_utils import (
    count_rows,
    next_prefixed_number,
    paginate_scalars,
    utc_day_bounds,
    utc_month_bounds,
)
from app.modules.audit.application.audit_log_service import log_audit_event
from app.modules.finance.application.account_service import AccountService
from app.modules.inventory.application.stock_locks import (
    lock_owned_skus,
    lock_vehicle_units_by_frame_numbers,
)
from app.modules.inventory.application.stock_balance_service import adjust_warehouse_stock
from app.modules.partners.application.query_helpers import list_counterparty_names_by_role_rules
from app.shared.idempotency.service import execute_idempotent_request
from app.modules.inventory.application.warehouse_service import (
    list_enabled_warehouse_names,
    resolve_warehouse_name,
)


def _normalize_stock_out_business_type(business_type: str | None) -> str | None:
    normalized = (business_type or "").strip()
    if normalized in {"零售", "批发"}:
        return normalized
    return None


def _counterparty_role_rules_for_stock_out_business_type(
    business_type: str | None,
) -> tuple[list[str], list[str]]:
    normalized = _normalize_stock_out_business_type(business_type)
    if normalized == "零售":
        return ["客户"], ["供应商", "经销商"]
    if normalized == "批发":
        return ["经销商"], []
    return ["客户", "经销商"], []


FRAME_TRACKED_CATEGORIES = {"两轮车", "三轮车"}


def _inventory_category(vehicle: Vehicle) -> str:
    return vehicle.vehicle_category or vehicle.product_type


def _requires_frame_tracking(vehicle_category: str | None) -> bool:
    return vehicle_category in FRAME_TRACKED_CATEGORIES


class StockOutService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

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
        base_stmt = (
            select(StockOutOrder)
            .where(StockOutOrder.owner_user_id == self.owner_user_id)
            .order_by(StockOutOrder.outbound_at.desc(), StockOutOrder.created_at.desc())
        )

        if status and status != "全部":
            base_stmt = base_stmt.where(StockOutOrder.status == status)
        if outbound_type and outbound_type != "全部":
            base_stmt = base_stmt.where(StockOutOrder.outbound_type == outbound_type)
        if customer_name and customer_name != "全部":
            base_stmt = base_stmt.where(StockOutOrder.customer_name == customer_name)
        if search:
            like = f"%{search.strip()}%"
            base_stmt = base_stmt.where(
                or_(
                    StockOutOrder.order_no.ilike(like),
                    StockOutOrder.customer_name.ilike(like),
                )
            )
        if start_date:
            base_stmt = base_stmt.where(StockOutOrder.outbound_at >= start_date)
        if end_date:
            base_stmt = base_stmt.where(StockOutOrder.outbound_at <= end_date)

        total = await count_rows(self.db, base_stmt)
        items = await paginate_scalars(
            self.db,
            base_stmt.options(selectinload(StockOutOrder.items)),
            skip=skip,
            limit=limit,
        )
        await self._attach_special_status(items)
        await self._attach_received_amounts(items)
        return StockOutOrderListResponse(
            total=total,
            items=[self._serialize_order_summary(row) for row in items],
        )

    async def get_order(self, order_id: uuid.UUID) -> StockOutOrderDetailOut:
        order = await self._get_order_or_404(order_id)
        await self._attach_special_status([order])
        await self._attach_frame_after_sales_status(order)
        await self._attach_received_amounts([order])
        return self._serialize_order(order)

    async def create_draft(self, data: StockOutOrderUpsert) -> StockOutOrderDetailOut:
        order = StockOutOrder(order_no=await self._generate_order_no(), owner_user_id=self.owner_user_id)
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data, require_complete=False)
        await self.db.flush()
        out = await self.get_order(order.id)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create_draft",
            resource_type="stock_out_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.customer_name,
            summary=f"创建出库草稿 {order.order_no}",
            detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
        )
        return out

    async def update_draft(
        self, order_id: uuid.UUID, data: StockOutOrderUpsert
    ) -> StockOutOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        before = self._serialize_order(order).model_dump(mode="json")
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以编辑")
        await self._apply_upsert(order, data, require_complete=False)
        await self.db.flush()
        out = await self.get_order(order.id)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update_draft",
            resource_type="stock_out_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.customer_name,
            summary=f"更新出库草稿 {order.order_no}",
            detail={
                "changes": data.model_dump(mode="json"),
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def confirm_new(
        self,
        data: StockOutOrderUpsert,
        *,
        idempotency_key: str | None = None,
    ) -> StockOutOrderDetailOut:
        async def action() -> StockOutOrderDetailOut:
            order = StockOutOrder(order_no=await self._generate_order_no(), owner_user_id=self.owner_user_id)
            self.db.add(order)
            await self.db.flush()
            await self._apply_upsert(order, data, require_complete=True)
            await self._confirm_order(order)
            await self.db.flush()
            out = await self.get_order(order.id)
            await log_audit_event(
                self.db,
                current_user=self.current_user,
                action="confirm",
                resource_type="stock_out_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.customer_name,
                summary=f"确认出库单 {order.order_no}",
                detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
            )
            return out

        return await execute_idempotent_request(
            self.db,
            owner_user_id=self.owner_user_id,
            operation="stock-out:confirm-new",
            idempotency_key=idempotency_key,
            request_payload=data,
            execute=action,
            load_existing=self.get_order,
        )

    async def confirm_existing(
        self,
        order_id: uuid.UUID,
        data: StockOutOrderUpsert | None = None,
        *,
        idempotency_key: str | None = None,
    ) -> StockOutOrderDetailOut:
        async def action() -> StockOutOrderDetailOut:
            order = await self._get_order_or_404(order_id, for_update=True)
            before = self._serialize_order(order).model_dump(mode="json")
            if order.status != "草稿":
                raise BadRequestError("只有草稿单可以确认出库")
            if data is not None:
                await self._apply_upsert(order, data, require_complete=True)
            else:
                self._ensure_confirmable(order)
            await self._confirm_order(order)
            await self.db.flush()
            out = await self.get_order(order.id)
            await log_audit_event(
                self.db,
                current_user=self.current_user,
                action="confirm",
                resource_type="stock_out_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.customer_name,
                summary=f"确认出库单 {order.order_no}",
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
            operation=f"stock-out:confirm-existing:{order_id}",
            idempotency_key=idempotency_key,
            request_payload=data,
            execute=action,
            load_existing=self.get_order,
        )

    async def delete_draft(self, order_id: uuid.UUID) -> None:
        order = await self._get_order_or_404(order_id, for_update=True)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以删除")
        snapshot = self._serialize_order(order).model_dump(mode="json")
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="delete_draft",
            resource_type="stock_out_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.customer_name,
            summary=f"删除出库草稿 {order.order_no}",
            detail={"before": snapshot},
        )
        await self.db.delete(order)
        await self.db.flush()

    async def void_confirmed(self, order_id: uuid.UUID) -> StockOutOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        if order.status != "已出库":
            raise BadRequestError("只有已出库单可以作废")
        finance_result = await self.db.execute(
            select(FinancialRecord.id)
            .where(
                FinancialRecord.owner_user_id == self.owner_user_id,
                FinancialRecord.related_order_type == "出库单",
                FinancialRecord.related_order_id == order.id,
            )
            .limit(1)
        )
        if finance_result.scalar_one_or_none() is not None:
            raise BadRequestError("该出库单已生成财务记录，请先按财务反向规则处理后再作废")

        units_by_sku = await self._load_outbound_units(order.id)
        for item in order.items:
            if not _requires_frame_tracking(item.vehicle_category):
                continue
            units = units_by_sku.get(item.sku_id, [])
            unit_map = {unit.frame_number: unit for unit in units}
            invalid_frame = next(
                (
                    frame_number
                    for frame_number in item.frame_numbers
                    if frame_number not in unit_map
                    or unit_map[frame_number].outbound_order_id != order.id
                    or unit_map[frame_number].status != "out_stock"
                ),
                None,
            )
            if invalid_frame:
                raise BadRequestError(f"车架号已发生退换货或后续业务，不能作废出库单：{invalid_frame}")

        sku_map = await lock_owned_skus(
            self.db,
            owner_user_id=self.owner_user_id,
            sku_ids=[item.sku_id for item in order.items],
        )
        now = datetime.now(timezone.utc)
        for item in order.items:
            sku = sku_map.get(item.sku_id)
            if sku is None:
                raise BadRequestError("存在已失效的 SKU，无法作废出库单")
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
                StockOutMovement(
                    order_id=order.id,
                    order_no=order.order_no,
                    movement_type="出库作废",
                    vehicle_id=item.vehicle_id,
                    sku_id=item.sku_id,
                    vehicle_name=item.vehicle_name,
                    sku_color=item.sku_color,
                    quantity_before=before,
                    quantity_change=item.quantity,
                    quantity_after=sku.stock,
                    unit_price=item.unit_price,
                    customer_name=order.customer_name,
                    handler_name=order.handler_name,
                    outbound_type=order.outbound_type,
                    remark="作废出库",
                )
            )
            for unit in units_by_sku.get(item.sku_id, []):
                if unit.frame_number not in item.frame_numbers:
                    continue
                unit.status = "in_stock"
                unit.outbound_order_id = None
                unit.outbound_order_no = None
                unit.outbound_type = None
                unit.customer_name = None
                unit.outbound_at = None
                unit.needs_plate = False
                unit.needs_inspection = False
                unit.inspection_status = "na"
                unit.plate_status = "na"
                unit.plate_number = None
                unit.current_inspection_task_id = None

        order.status = "已作废"
        order.voided_at = now
        await self.db.flush()
        from app.modules.reporting.application.profit_snapshot_service import ProfitSnapshotService

        await ProfitSnapshotService(self.db, self.owner_user_id).refresh_stock_out_order(order)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="void",
            resource_type="stock_out_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.customer_name,
            summary=f"作废出库单 {order.order_no}",
        )
        await self.db.refresh(order)
        return self._serialize_order(order)

    async def get_stats(self, business_type: str | None = None) -> StockOutStatsOut:
        today_start, tomorrow_start = utc_day_bounds()
        month_start, next_month_start = utc_month_bounds()
        normalized_business_type = _normalize_stock_out_business_type(business_type)
        stmt = select(
            func.coalesce(func.sum(case((StockOutOrder.status == "草稿", 1), else_=0)), 0),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                StockOutOrder.status == "已出库",
                                StockOutOrder.outbound_at >= today_start,
                                StockOutOrder.outbound_at < tomorrow_start,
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
                                StockOutOrder.status == "已出库",
                                StockOutOrder.outbound_at >= month_start,
                                StockOutOrder.outbound_at < next_month_start,
                            ),
                            StockOutOrder.total_quantity,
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
                                StockOutOrder.status == "已出库",
                                StockOutOrder.outbound_at >= month_start,
                                StockOutOrder.outbound_at < next_month_start,
                            ),
                            StockOutOrder.total_amount,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        ).where(StockOutOrder.owner_user_id == self.owner_user_id)
        if normalized_business_type:
            stmt = stmt.where(StockOutOrder.outbound_type == normalized_business_type)
        result = await self.db.execute(stmt)
        draft_count, today_confirmed_count, month_confirmed_quantity, month_confirmed_amount = result.one()

        return StockOutStatsOut(
            today_confirmed_count=int(today_confirmed_count or 0),
            month_confirmed_quantity=int(month_confirmed_quantity or 0),
            draft_count=int(draft_count or 0),
            month_confirmed_amount=Decimal(str(month_confirmed_amount or 0)),
        )

    async def get_meta(self, business_type: str | None = None) -> StockOutMetaOut:
        normalized_business_type = _normalize_stock_out_business_type(business_type)
        account_result = await self.db.execute(
            select(Account)
            .where(Account.owner_user_id == self.owner_user_id, Account.status == "启用")
            .order_by(Account.name)
        )
        handler_stmt = (
            select(distinct(StockOutOrder.handler_name))
            .where(
                StockOutOrder.owner_user_id == self.owner_user_id,
                StockOutOrder.handler_name.is_not(None),
            )
            .order_by(StockOutOrder.handler_name)
        )
        if normalized_business_type:
            handler_stmt = handler_stmt.where(StockOutOrder.outbound_type == normalized_business_type)
        handler_result = await self.db.execute(handler_stmt)

        accounts = [
            StockOutAccountOption(
                id=row.id,
                name=row.name,
                account_type=row.account_type,
                balance=row.balance,
            )
            for row in account_result.scalars().all()
        ]
        include_roles, exclude_roles = _counterparty_role_rules_for_stock_out_business_type(
            normalized_business_type
        )
        return StockOutMetaOut(
            accounts=accounts,
            customers=await list_counterparty_names_by_role_rules(
                self.db,
                owner_user_id=self.owner_user_id,
                include_roles=include_roles,
                exclude_roles=exclude_roles,
            ),
            handlers=[row for row in handler_result.scalars().all() if row],
            warehouses=await list_enabled_warehouse_names(self.db, owner_user_id=self.owner_user_id),
            outbound_types=[normalized_business_type] if normalized_business_type else ["批发", "零售", "其他"],
            product_options=[],
        )

    async def list_vehicle_options(
        self,
        *,
        search: str | None = None,
        limit: int = 80,
    ) -> list[StockOutVehicleOption]:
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
        vehicles = list(result.scalars().all())
        sku_ids = [sku.id for vehicle in vehicles for sku in vehicle.skus]
        available_counts = await self._load_available_unit_counts(sku_ids)
        return [self._build_vehicle_option(vehicle, available_counts=available_counts) for vehicle in vehicles]

    async def list_product_options(self, vehicle_id: uuid.UUID) -> list[StockOutProductOption]:
        vehicle = await self._get_vehicle_or_404(vehicle_id)
        available_counts = await self._load_available_unit_counts([sku.id for sku in vehicle.skus])
        return [
            self._build_product_option(vehicle, sku, tracked_stock=available_counts.get(sku.id, 0))
            for sku in vehicle.skus
        ]

    async def get_frame_options(
        self, sku_id: uuid.UUID, warehouse_name: str | None = None
    ) -> StockOutFrameOptionsOut:
        result = await self.db.execute(
            select(VehicleSKU, Vehicle)
            .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
            .where(VehicleSKU.id == sku_id, Vehicle.owner_user_id == self.owner_user_id)
        )
        row = result.one_or_none()
        if row is None:
            raise NotFoundError("商品")
        sku, vehicle = row
        if not _requires_frame_tracking(_inventory_category(vehicle)):
            return StockOutFrameOptionsOut(sku_id=sku.id, available_frame_numbers=[])
        resolved_warehouse_name = await resolve_warehouse_name(
            self.db,
            owner_user_id=self.owner_user_id,
            requested_name=warehouse_name,
        )
        units_by_sku = await self._load_available_units(
            [sku.id],
            warehouse_name=resolved_warehouse_name,
        )
        return StockOutFrameOptionsOut(
            sku_id=sku.id,
            available_frame_numbers=[unit.frame_number for unit in units_by_sku.get(sku.id, [])],
        )

    async def _apply_upsert(
        self, order: StockOutOrder, data: StockOutOrderUpsert, require_complete: bool
    ) -> None:
        outbound_at = data.outbound_at or order.outbound_at or datetime.now(timezone.utc)
        order.outbound_at = self._as_utc(outbound_at)
        order.outbound_type = data.outbound_type or order.outbound_type or "批发"
        order.customer_name = self._normalize_optional_text(data.customer_name)
        account_id, account_name = await self._account_service().validate_account(
            data.account_id, data.account_name
        )
        order.account_id = account_id
        order.account_name = account_name
        order.handler_name = self.current_user.real_name.strip()
        order.warehouse_name = await resolve_warehouse_name(
            self.db,
            owner_user_id=self.owner_user_id,
            requested_name=data.warehouse_name,
            existing_name=order.warehouse_name,
        )
        order.remark = self._normalize_optional_text(data.remark)
        order.manual_total_amount = data.total_amount
        await self._replace_items(order, data.items)
        self._refresh_order_totals(order)
        if data.received_amount is not None:
            order.received_amount = data.received_amount
        elif order.received_amount is None:
            order.received_amount = order.total_amount
        self._validate_amounts(order)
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
            requires_frame_tracking = _requires_frame_tracking(product["vehicle_category"])
            if frame_numbers and not requires_frame_tracking:
                raise BadRequestError(
                    f"{product['vehicle_name']}{f' · {product['sku_color']}' if product['sku_color'] else ''} 无需选择车架号"
                )
            duplicate_frame = next(
                (frame_number for frame_number in frame_numbers if frame_number in seen_frame_numbers),
                None,
            )
            if duplicate_frame:
                raise BadRequestError(f"车架号重复：{duplicate_frame}")
            seen_frame_numbers.update(frame_numbers)

            unit_inputs_raw = list(item.vehicle_unit_inputs or [])
            if requires_frame_tracking:
                if len(unit_inputs_raw) == 0:
                    unit_payload = [VehicleUnitOutboundFlags().model_dump(mode="json") for _ in frame_numbers]
                elif len(unit_inputs_raw) != len(frame_numbers):
                    raise BadRequestError(
                        f"{product['vehicle_name']}{f' · {product['sku_color']}' if product['sku_color'] else ''} "
                        "上牌/验车设置项数必须与车架号数量一致"
                    )
                else:
                    unit_payload = [u.model_dump(mode="json") for u in unit_inputs_raw]
            else:
                if unit_inputs_raw:
                    raise BadRequestError(
                        f"{product['vehicle_name']}{f' · {product['sku_color']}' if product['sku_color'] else ''} "
                        "非整车类无需填写单车上牌/验车信息"
                    )
                unit_payload = []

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
                    vehicle_unit_inputs=unit_payload,
                    remark=self._normalize_optional_text(item.remark),
                    sort_order=index,
                )
            )

    def _refresh_order_totals(self, order: StockOutOrder) -> None:
        order.total_vehicle_types = len({item.vehicle_id for item in order.items})
        order.total_quantity = sum(item.quantity for item in order.items)
        computed_total = self._get_computed_total_amount(order)
        order.total_amount = (
            Decimal(str(order.manual_total_amount))
            if order.manual_total_amount is not None
            else computed_total
        )

    def _get_computed_total_amount(self, order: StockOutOrder) -> Decimal:
        return sum(
            (Decimal(str(item.line_total)) for item in order.items),
            start=Decimal("0"),
        )

    def _get_received_amount(self, order: StockOutOrder) -> Decimal:
        if order.received_amount is None:
            return Decimal(str(order.total_amount))
        return Decimal(str(order.received_amount))

    def _validate_amounts(self, order: StockOutOrder) -> None:
        computed_total = self._get_computed_total_amount(order)
        final_total = Decimal(str(order.total_amount))
        received_amount = self._get_received_amount(order)
        if final_total > computed_total:
            raise BadRequestError("应付金额不能大于车型售价合计")
        if received_amount > final_total:
            raise BadRequestError("实付金额不能大于应付金额")

    def _ensure_confirmable(self, order: StockOutOrder) -> None:
        if not order.customer_name:
            raise BadRequestError("确认出库前必须填写客户")
        if self._get_received_amount(order) > Decimal("0") and not order.account_id:
            raise BadRequestError("确认出库前必须选择收款账户")
        if not order.handler_name:
            raise BadRequestError("确认出库前必须填写经办人")
        if not order.items:
            raise BadRequestError("确认出库前至少需要一条明细")
        self._ensure_plate_handling_selected(order)

    @staticmethod
    def _has_selected_plate_handling(flags: dict) -> bool:
        handling_type = flags.get("plate_handling_type")
        if handling_type in ("agency", "self"):
            return True
        return bool(flags.get("needs_plate")) or bool(flags.get("needs_inspection"))

    @staticmethod
    def _ensure_plate_handling_selected(order: StockOutOrder) -> None:
        for item in order.items:
            if not _requires_frame_tracking(item.vehicle_category):
                continue
            for index, frame_number in enumerate(item.frame_numbers or []):
                flags = StockOutService._get_unit_flags_from_item(item, index)
                if StockOutService._has_selected_plate_handling(flags):
                    continue
                label = item.vehicle_name
                if item.sku_color:
                    label = f"{label} · {item.sku_color}"
                raise BadRequestError(
                    f"{label} 车架号 {frame_number} 必须选择上牌方式（代办或自办）"
                )

    async def _confirm_order(self, order: StockOutOrder) -> None:
        self._ensure_confirmable(order)
        # 出库阶段只记录上牌办理方式和已掌握的车主资料；资料可后续补全。
        # 实际代办验车/上牌流程中的状态推进仍由 inspection 模块校验。
        sku_map = await lock_owned_skus(
            self.db,
            owner_user_id=self.owner_user_id,
            sku_ids=[item.sku_id for item in order.items],
        )
        frame_numbers = [frame_number for item in order.items for frame_number in item.frame_numbers]
        available_units_by_frame = await lock_vehicle_units_by_frame_numbers(
            self.db,
            frame_numbers,
            owner_user_id=self.owner_user_id,
            status="in_stock",
        )
        occupied_frames = await self._load_confirmed_frame_owners(
            frame_numbers,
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
            if _requires_frame_tracking(item.vehicle_category):
                if len(item.frame_numbers) != item.quantity:
                    raise BadRequestError(
                        f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 选择的车架号数量必须与出库数量一致"
                    )
                missing_frame = next(
                    (
                        frame_number
                        for frame_number in item.frame_numbers
                        if frame_number not in available_units_by_frame
                        or available_units_by_frame[frame_number].sku_id != item.sku_id
                        or available_units_by_frame[frame_number].warehouse_name
                        != order.warehouse_name
                    ),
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
            elif item.frame_numbers:
                raise BadRequestError(
                    f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 无需选择车架号"
                )

        requested_owner_counterparty_ids = self._collect_requested_owner_counterparty_ids(order)
        enabled_owner_counterparty_ids = await self._load_enabled_owner_counterparty_ids(
            requested_owner_counterparty_ids
        )
        if requested_owner_counterparty_ids - enabled_owner_counterparty_ids:
            raise BadRequestError("车主档案不存在或已停用")

        default_counterparty_id = await self._resolve_counterparty_id(order.customer_name)

        for item in order.items:
            sku = sku_map[item.sku_id]
            units = (
                [available_units_by_frame[frame_number] for frame_number in item.frame_numbers]
                if _requires_frame_tracking(item.vehicle_category)
                else []
            )
            before = sku.stock
            sku.stock -= item.quantity
            await adjust_warehouse_stock(
                self.db,
                owner_user_id=self.owner_user_id,
                sku_id=item.sku_id,
                warehouse_name=order.warehouse_name,
                quantity_delta=-item.quantity,
                product_label=f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''}",
            )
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
            for idx, unit in enumerate(units):
                flags = StockOutService._get_unit_flags_from_item(item, idx)
                needs_plate = bool(flags.get("needs_plate"))
                needs_insp = bool(flags.get("needs_inspection"))
                owner_id = self._parse_owner_counterparty_id(flags.get("owner_counterparty_id"))
                if owner_id is not None and owner_id not in enabled_owner_counterparty_ids:
                    raise BadRequestError("车主档案不存在或已停用")
                unit.status = "out_stock"
                unit.outbound_order_id = order.id
                unit.outbound_order_no = order.order_no
                unit.outbound_type = order.outbound_type
                unit.customer_name = order.customer_name
                unit.outbound_at = order.outbound_at
                unit.owner_counterparty_id = owner_id or default_counterparty_id
                unit.needs_plate = needs_plate
                unit.needs_inspection = needs_insp
                unit.inspection_status = "pending" if needs_insp else "na"
                unit.plate_status = "pending" if needs_plate else "na"
                unit.plate_number = None
                unit.current_inspection_task_id = None

        order.status = "已出库"
        order.confirmed_at = datetime.now(timezone.utc)
        order.voided_at = None
        await self._create_income_record(order)
        from app.modules.reporting.application.profit_snapshot_service import ProfitSnapshotService

        await ProfitSnapshotService(self.db, self.owner_user_id).refresh_stock_out_order(order)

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
                "vehicle_category": vehicle.vehicle_category or vehicle.product_type,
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
            .where(VehicleSKU.id.in_(sku_ids), Vehicle.owner_user_id == self.owner_user_id)
        )
        rows = list(result.scalars().all())
        return {row.id: row for row in rows}

    async def _load_available_units(
        self,
        sku_ids: list[uuid.UUID],
        *,
        warehouse_name: str | None = None,
    ) -> dict[uuid.UUID, list[VehicleUnit]]:
        if not sku_ids:
            return {}
        stmt = select(VehicleUnit).join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id).where(
            Vehicle.owner_user_id == self.owner_user_id,
            VehicleUnit.sku_id.in_(sku_ids),
            VehicleUnit.status == "in_stock",
        )
        if warehouse_name:
            stmt = stmt.where(VehicleUnit.warehouse_name == warehouse_name)
        result = await self.db.execute(
            stmt.order_by(VehicleUnit.inbound_at.asc(), VehicleUnit.frame_number.asc())
        )
        rows = list(result.scalars().all())
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in rows:
            grouped.setdefault(row.sku_id, []).append(row)
        return grouped

    async def _load_available_unit_counts(self, sku_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        if not sku_ids:
            return {}
        result = await self.db.execute(
            select(VehicleUnit.sku_id, func.count(VehicleUnit.frame_number))
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.sku_id.in_(sku_ids),
                VehicleUnit.status == "in_stock",
            )
            .group_by(VehicleUnit.sku_id)
        )
        return {sku_id: int(count) for sku_id, count in result.all()}

    async def _load_outbound_units(self, order_id: uuid.UUID) -> dict[uuid.UUID, list[VehicleUnit]]:
        result = await self.db.execute(
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.outbound_order_id == order_id,
                VehicleUnit.status == "out_stock",
            )
            .order_by(VehicleUnit.frame_number.asc())
        )
        rows = list(result.scalars().all())
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in rows:
            grouped.setdefault(row.sku_id, []).append(row)
        return grouped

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

    async def _get_sku_or_404(self, sku_id: uuid.UUID) -> VehicleSKU:
        result = await self.db.execute(
            select(VehicleSKU)
            .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
            .where(VehicleSKU.id == sku_id, Vehicle.owner_user_id == self.owner_user_id)
        )
        sku = result.scalar_one_or_none()
        if sku is None:
            raise NotFoundError("商品")
        return sku

    def _build_vehicle_option(
        self,
        vehicle: Vehicle,
        *,
        available_counts: dict[uuid.UUID, int],
    ) -> StockOutVehicleOption:
        inventory_category = _inventory_category(vehicle)
        if not vehicle.skus:
            return StockOutVehicleOption(
                vehicle_id=vehicle.id,
                label=vehicle.model_name,
                brand=vehicle.brand,
                model_name=vehicle.model_name,
                vehicle_category=inventory_category,
                vehicle_type=vehicle.vehicle_type,
                battery_spec=vehicle.battery_spec,
                default_unit_price=vehicle.wholesale_price or vehicle.sale_price,
                available=False,
                unavailable_reason="该车型未配置 SKU",
            )

        product_options = [
            self._build_product_option(vehicle, sku, tracked_stock=available_counts.get(sku.id, 0))
            for sku in vehicle.skus
        ]
        available = any(item.available for item in product_options)
        unavailable_reason = None
        if not available:
            if all(item.current_stock <= 0 for item in product_options):
                unavailable_reason = "当前库存为 0"
            elif _requires_frame_tracking(inventory_category):
                unavailable_reason = "暂无可出库车架号"

        return StockOutVehicleOption(
            vehicle_id=vehicle.id,
            label=vehicle.model_name,
            brand=vehicle.brand,
            model_name=vehicle.model_name,
            vehicle_category=inventory_category,
            vehicle_type=vehicle.vehicle_type,
            battery_spec=vehicle.battery_spec,
            default_unit_price=vehicle.wholesale_price or vehicle.sale_price,
            available=available,
            unavailable_reason=unavailable_reason,
        )

    def _build_product_option(
        self,
        vehicle: Vehicle,
        sku: VehicleSKU,
        *,
        tracked_stock: int,
    ) -> StockOutProductOption:
        inventory_category = _inventory_category(vehicle)
        label = vehicle.model_name
        if sku.color:
            label = f"{label} · {sku.color}"
        requires_frame_tracking = _requires_frame_tracking(inventory_category)
        available = sku.stock > 0 and (tracked_stock > 0 if requires_frame_tracking else True)
        unavailable_reason = None
        if sku.stock <= 0:
            unavailable_reason = "当前库存为 0"
        elif requires_frame_tracking and tracked_stock <= 0:
            unavailable_reason = "暂无可出库车架号"
        return StockOutProductOption(
            sku_id=sku.id,
            vehicle_id=vehicle.id,
            label=label,
            brand=vehicle.brand,
            model_name=vehicle.model_name,
            vehicle_category=inventory_category,
            vehicle_type=vehicle.vehicle_type,
            battery_spec=vehicle.battery_spec,
            color=sku.color,
            current_stock=sku.stock,
            tracked_stock=tracked_stock,
            available_frame_numbers=[],
            default_unit_price=vehicle.wholesale_price or vehicle.sale_price,
            available=available,
            unavailable_reason=unavailable_reason,
        )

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
                StockOutOrder.owner_user_id == self.owner_user_id,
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
                SalesReturnOrder.owner_user_id == self.owner_user_id,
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
                SalesExchangeOrder.owner_user_id == self.owner_user_id,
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

    async def _get_order_or_404(self, order_id: uuid.UUID, *, for_update: bool = False) -> StockOutOrder:
        stmt = (
            select(StockOutOrder)
            .options(selectinload(StockOutOrder.items), selectinload(StockOutOrder.movements))
            .where(StockOutOrder.id == order_id, StockOutOrder.owner_user_id == self.owner_user_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        order = result.scalar_one_or_none()
        if not order:
            raise NotFoundError("出库单")
        return order

    async def _create_income_record(self, order: StockOutOrder) -> None:
        counterparty_id = await self._resolve_counterparty_id(order.customer_name)
        received_amount = self._get_received_amount(order)
        final_total = Decimal(str(order.total_amount))
        finance_record = FinancialRecord(
            owner_user_id=self.owner_user_id,
            record_no=await self._generate_financial_record_no(),
            entry_type="收入",
            category=self._resolve_income_category(order.outbound_type),
            amount=received_amount,
            reference_amount=final_total,
            occurred_at=order.outbound_at,
            account_id=order.account_id if received_amount > Decimal("0") else None,
            account_name=order.account_name if received_amount > Decimal("0") else None,
            counterparty_id=counterparty_id,
            counterparty_name=order.customer_name,
            handler_name=order.handler_name,
            payment_method=None,
            status="已结清" if received_amount >= final_total else "未结清",
            related_order_type="出库单",
            related_order_id=order.id,
            related_order_no=order.order_no,
            remark=f"销售出库 {order.order_no} 自动生成收款",
        )
        self.db.add(finance_record)
        await self.db.flush()
        await self._account_service().sync_financial_record_transaction(finance_record)

    async def _resolve_counterparty_id(self, customer_name: str | None) -> uuid.UUID | None:
        if not customer_name:
            return None
        result = await self.db.execute(
            select(Counterparty).where(
                Counterparty.owner_user_id == self.owner_user_id,
                Counterparty.name == customer_name,
            )
        )
        counterparty = result.scalar_one_or_none()
        return counterparty.id if counterparty is not None else None

    def _collect_requested_owner_counterparty_ids(self, order: StockOutOrder) -> set[uuid.UUID]:
        owner_counterparty_ids: set[uuid.UUID] = set()
        for item in order.items:
            for index, _ in enumerate(item.frame_numbers or []):
                owner_id = self._parse_owner_counterparty_id(
                    self._get_unit_flags_from_item(item, index).get("owner_counterparty_id")
                )
                if owner_id is not None:
                    owner_counterparty_ids.add(owner_id)
        return owner_counterparty_ids

    async def _load_enabled_owner_counterparty_ids(
        self,
        owner_counterparty_ids: set[uuid.UUID],
    ) -> set[uuid.UUID]:
        if not owner_counterparty_ids:
            return set()
        result = await self.db.execute(
            select(Counterparty.id).where(
                Counterparty.id.in_(list(owner_counterparty_ids)),
                Counterparty.owner_user_id == self.owner_user_id,
                Counterparty.status == "启用",
            )
        )
        return set(result.scalars().all())

    @staticmethod
    def _parse_owner_counterparty_id(raw: object) -> uuid.UUID | None:
        if raw in (None, ""):
            return None
        if isinstance(raw, uuid.UUID):
            return raw
        try:
            return uuid.UUID(str(raw))
        except (AttributeError, TypeError, ValueError) as exc:
            raise BadRequestError("车主档案不存在或已停用") from exc

    @staticmethod
    def _get_unit_flags_from_item(item: StockOutOrderItem, index: int) -> dict:
        raw = item.vehicle_unit_inputs or []
        if index < 0 or index >= len(raw):
            return {}
        entry = raw[index]
        return entry if isinstance(entry, dict) else {}

    async def _attach_special_status(self, orders: list[StockOutOrder]) -> None:
        if not orders:
            return
        order_ids = [order.id for order in orders]
        return_result = await self.db.execute(
            select(SalesReturnOrder)
            .options(selectinload(SalesReturnOrder.items))
            .where(
                SalesReturnOrder.owner_user_id == self.owner_user_id,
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
                SalesExchangeOrder.owner_user_id == self.owner_user_id,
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

    async def _attach_frame_after_sales_status(self, order: StockOutOrder) -> None:
        source_frames = {
            frame_number
            for item in order.items
            for frame_number in (item.frame_numbers or [])
        }
        if not source_frames:
            for item in order.items:
                setattr(item, "frame_after_sales", [])
            return

        frame_status: dict[str, dict[str, object]] = {
            frame_number: {
                "frame_number": frame_number,
                "status": "可退",
                "sales_return_order_id": None,
                "sales_return_order_no": None,
                "sales_exchange_order_id": None,
                "sales_exchange_order_no": None,
                "replacement_frame_number": None,
            }
            for frame_number in source_frames
        }

        exchange_result = await self.db.execute(
            select(SalesExchangeOrder)
            .options(selectinload(SalesExchangeOrder.items))
            .where(
                SalesExchangeOrder.owner_user_id == self.owner_user_id,
                SalesExchangeOrder.status == "已完成",
                SalesExchangeOrder.source_stock_out_order_id == order.id,
            )
        )
        exchange_orders = list(exchange_result.scalars().all())
        exchange_ids = [exchange_order.id for exchange_order in exchange_orders]
        replacement_to_original: dict[tuple[uuid.UUID, str], str] = {}

        for exchange_order in exchange_orders:
            for item in exchange_order.items:
                replacement_frames = item.to_frame_numbers or []
                for index, frame_number in enumerate(item.frame_numbers or []):
                    if frame_number not in frame_status:
                        continue
                    replacement_frame = replacement_frames[index] if index < len(replacement_frames) else None
                    frame_status[frame_number].update(
                        {
                            "status": "已换",
                            "sales_exchange_order_id": exchange_order.id,
                            "sales_exchange_order_no": exchange_order.order_no,
                            "replacement_frame_number": replacement_frame,
                        }
                    )
                    if replacement_frame:
                        replacement_to_original[(exchange_order.id, replacement_frame)] = frame_number

        return_conditions = [SalesReturnOrder.source_stock_out_order_id == order.id]
        if exchange_ids:
            return_conditions.append(
                and_(
                    SalesReturnOrder.source_order_type == "sales_exchange",
                    SalesReturnOrder.source_order_id.in_(exchange_ids),
                )
            )
        return_result = await self.db.execute(
            select(SalesReturnOrder)
            .options(selectinload(SalesReturnOrder.items))
            .where(
                SalesReturnOrder.owner_user_id == self.owner_user_id,
                SalesReturnOrder.status == "已退货",
                or_(*return_conditions),
            )
        )
        for return_order in return_result.scalars().all():
            if return_order.source_order_type == "sales_exchange" and return_order.source_order_id is not None:
                for item in return_order.items:
                    for replacement_frame in item.frame_numbers or []:
                        original_frame = replacement_to_original.get((return_order.source_order_id, replacement_frame))
                        if original_frame not in frame_status:
                            continue
                        frame_status[original_frame].update(
                            {
                                "status": "换后已退",
                                "sales_return_order_id": return_order.id,
                                "sales_return_order_no": return_order.order_no,
                            }
                        )
                continue

            for item in return_order.items:
                for frame_number in item.frame_numbers or []:
                    if frame_number not in frame_status:
                        continue
                    frame_status[frame_number].update(
                        {
                            "status": "已退",
                            "sales_return_order_id": return_order.id,
                            "sales_return_order_no": return_order.order_no,
                        }
                    )

        for item in order.items:
            setattr(
                item,
                "frame_after_sales",
                [
                    frame_status[frame_number]
                    for frame_number in (item.frame_numbers or [])
                    if frame_number in frame_status
                ],
            )

    async def _attach_received_amounts(self, orders: list[StockOutOrder]) -> None:
        if not orders:
            return
        order_ids = [order.id for order in orders if order.id is not None]
        if not order_ids:
            return
        result = await self.db.execute(
            select(FinancialRecord)
            .where(
                FinancialRecord.owner_user_id == self.owner_user_id,
                FinancialRecord.related_order_type == "出库单",
                FinancialRecord.related_order_id.in_(order_ids),
            )
            .order_by(FinancialRecord.created_at.desc())
        )
        amount_map: dict[uuid.UUID, Decimal] = {}
        for record in result.scalars().all():
            if record.related_order_id is None or record.related_order_id in amount_map:
                continue
            amount_map[record.related_order_id] = Decimal(str(record.amount))
        for order in orders:
            received_amount = amount_map.get(order.id)
            if received_amount is not None:
                setattr(order, "received_amount", received_amount)
            elif order.received_amount is None:
                setattr(order, "received_amount", Decimal(str(order.total_amount)))

    async def _generate_order_no(self) -> str:
        prefix = f"CK{datetime.now(timezone.utc):%Y%m%d}"
        return await next_prefixed_number(
            self.db,
            namespace="stock_out_order",
            prefix=prefix,
        )

    async def _generate_financial_record_no(self) -> str:
        prefix = f"JY{datetime.now(timezone.utc):%Y%m%d}"
        return await next_prefixed_number(
            self.db,
            namespace="financial_record",
            prefix=prefix,
        )

    def _account_service(self) -> AccountService:
        return AccountService(self.db, self.current_user)

    @staticmethod
    def _resolve_income_category(outbound_type: str) -> str:
        if outbound_type == "零售":
            return "零售收款"
        if outbound_type == "批发":
            return "批发收款"
        return "其他收入"

    @staticmethod
    def _normalize_optional_text(value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @staticmethod
    def _quantize_decimal(value: Decimal | None) -> Decimal | None:
        if value is None:
            return None
        return Decimal(str(value)).quantize(Decimal("0.01"))

    def _serialize_order_summary(self, order: StockOutOrder) -> StockOutOrderSummaryOut:
        payload = StockOutOrderSummaryOut.model_validate(order).model_dump()
        payload["total_amount"] = self._quantize_decimal(payload["total_amount"])
        payload["manual_total_amount"] = self._quantize_decimal(payload["manual_total_amount"])
        payload["received_amount"] = self._quantize_decimal(payload["received_amount"])
        return StockOutOrderSummaryOut.model_validate(payload)

    def _serialize_order(self, order: StockOutOrder) -> StockOutOrderDetailOut:
        payload = StockOutOrderDetailOut.model_validate(order).model_dump()
        payload["total_amount"] = self._quantize_decimal(payload["total_amount"])
        payload["manual_total_amount"] = self._quantize_decimal(payload["manual_total_amount"])
        payload["received_amount"] = self._quantize_decimal(payload["received_amount"])
        return StockOutOrderDetailOut.model_validate(payload)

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
