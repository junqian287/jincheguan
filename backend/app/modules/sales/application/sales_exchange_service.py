import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import and_, case, delete, distinct, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.shared.web.exceptions import BadRequestError, NotFoundError
from app.modules.sales.domain.sales_exchange import SalesExchangeOrder, SalesExchangeOrderItem
from app.modules.procurement.domain.stock_in import VehicleUnit
from app.modules.sales.domain.stock_out import StockOutOrder
from app.modules.identity.domain.user import User
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.finance.domain.finance import FinancialRecord
from app.modules.finance.application.finance_service import FinanceService
from app.modules.partners.domain.counterparty import Counterparty
from app.modules.sales.contracts.sales_exchange import (
    SalesExchangeFrameOptionsOut,
    SalesExchangeMetaOut,
    SalesExchangeOrderDetailOut,
    SalesExchangeOrderItemInput,
    SalesExchangeOrderListResponse,
    SalesExchangeOrderSummaryOut,
    SalesExchangeOrderUpsert,
    SalesExchangeProductOption,
    SalesExchangeStatsOut,
    SalesExchangeVehicleOption,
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
from app.modules.inventory.application.stock_balance_service import adjust_warehouse_stock
from app.modules.partners.application.query_helpers import list_counterparty_names_by_role_rules
from app.modules.inventory.application.warehouse_service import (
    list_enabled_warehouse_names,
    resolve_warehouse_name,
)
from app.shared.idempotency.service import execute_idempotent_request


def _normalize_sales_business_type(business_type: str | None) -> str | None:
    normalized = (business_type or "").strip()
    if normalized in {"零售", "批发"}:
        return normalized
    return None


def _customer_role_rules_for_sales_business_type(
    business_type: str | None,
) -> tuple[list[str], list[str]]:
    normalized = _normalize_sales_business_type(business_type)
    if normalized == "零售":
        return ["客户"], ["供应商", "经销商"]
    if normalized == "批发":
        return ["经销商"], []
    return ["客户", "经销商"], []


class SalesExchangeService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def list_orders(
        self,
        status: str | None = None,
        business_type: str | None = None,
        customer_name: str | None = None,
        search: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> SalesExchangeOrderListResponse:
        normalized_business_type = _normalize_sales_business_type(business_type)
        base_stmt = (
            select(SalesExchangeOrder)
            .where(SalesExchangeOrder.owner_user_id == self.owner_user_id)
            .order_by(SalesExchangeOrder.exchange_at.desc(), SalesExchangeOrder.created_at.desc())
        )
        if normalized_business_type:
            base_stmt = base_stmt.where(SalesExchangeOrder.business_type == normalized_business_type)
        if status and status != "全部":
            base_stmt = base_stmt.where(SalesExchangeOrder.status == status)
        if customer_name and customer_name != "全部":
            base_stmt = base_stmt.where(SalesExchangeOrder.customer_name == customer_name)
        if search:
            like = f"%{search.strip()}%"
            base_stmt = base_stmt.where(
                or_(
                    SalesExchangeOrder.order_no.ilike(like),
                    SalesExchangeOrder.customer_name.ilike(like),
                )
            )
        if start_date:
            base_stmt = base_stmt.where(SalesExchangeOrder.exchange_at >= start_date)
        if end_date:
            base_stmt = base_stmt.where(SalesExchangeOrder.exchange_at <= end_date)
        total = await count_rows(self.db, base_stmt)
        rows = await paginate_scalars(
            self.db,
            base_stmt.options(selectinload(SalesExchangeOrder.items)),
            skip=skip,
            limit=limit,
        )
        return SalesExchangeOrderListResponse(
            total=total,
            items=[SalesExchangeOrderSummaryOut.model_validate(row) for row in rows],
        )

    async def get_order(self, order_id: uuid.UUID) -> SalesExchangeOrderDetailOut:
        return SalesExchangeOrderDetailOut.model_validate(await self._get_order_or_404(order_id))

    async def create_draft(self, data: SalesExchangeOrderUpsert) -> SalesExchangeOrderDetailOut:
        order = SalesExchangeOrder(order_no=await self._generate_order_no(), owner_user_id=self.owner_user_id)
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data)
        await self.db.flush()
        out = await self.get_order(order.id)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create_draft",
            resource_type="sales_exchange_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.customer_name,
            summary=f"创建销售换货草稿 {order.order_no}",
            detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
        )
        return out

    async def update_draft(self, order_id: uuid.UUID, data: SalesExchangeOrderUpsert) -> SalesExchangeOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        before = SalesExchangeOrderDetailOut.model_validate(order).model_dump(mode="json")
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以编辑")
        await self._apply_upsert(order, data)
        await self.db.flush()
        out = await self.get_order(order.id)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update_draft",
            resource_type="sales_exchange_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.customer_name,
            summary=f"更新销售换货草稿 {order.order_no}",
            detail={
                "changes": data.model_dump(mode="json"),
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def confirm_new(
        self,
        data: SalesExchangeOrderUpsert,
        *,
        idempotency_key: str | None = None,
    ) -> SalesExchangeOrderDetailOut:
        async def action() -> SalesExchangeOrderDetailOut:
            order = SalesExchangeOrder(order_no=await self._generate_order_no(), owner_user_id=self.owner_user_id)
            self.db.add(order)
            await self.db.flush()
            await self._apply_upsert(order, data)
            await self._confirm_order(order)
            await self.db.flush()
            out = await self.get_order(order.id)
            await log_audit_event(
                self.db,
                current_user=self.current_user,
                action="confirm",
                resource_type="sales_exchange_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.customer_name,
                summary=f"确认销售换货单 {order.order_no}",
                detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
            )
            return out

        return await execute_idempotent_request(
            self.db,
            owner_user_id=self.owner_user_id,
            operation="sales-exchange:confirm-new",
            idempotency_key=idempotency_key,
            request_payload=data,
            execute=action,
            load_existing=self.get_order,
        )

    async def confirm_existing(
        self,
        order_id: uuid.UUID,
        data: SalesExchangeOrderUpsert | None = None,
        *,
        idempotency_key: str | None = None,
    ) -> SalesExchangeOrderDetailOut:
        async def action() -> SalesExchangeOrderDetailOut:
            order = await self._get_order_or_404(order_id, for_update=True)
            before = SalesExchangeOrderDetailOut.model_validate(order).model_dump(mode="json")
            if order.status != "草稿":
                raise BadRequestError("只有草稿单可以确认换货")
            if data is not None:
                await self._apply_upsert(order, data)
            self._ensure_confirmable(order)
            await self._confirm_order(order)
            await self.db.flush()
            out = await self.get_order(order.id)
            await log_audit_event(
                self.db,
                current_user=self.current_user,
                action="confirm",
                resource_type="sales_exchange_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.customer_name,
                summary=f"确认销售换货单 {order.order_no}",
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
            operation=f"sales-exchange:confirm-existing:{order_id}",
            idempotency_key=idempotency_key,
            request_payload=data,
            execute=action,
            load_existing=self.get_order,
        )

    async def delete_draft(self, order_id: uuid.UUID) -> None:
        order = await self._get_order_or_404(order_id, for_update=True)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以删除")
        snapshot = SalesExchangeOrderDetailOut.model_validate(order).model_dump(mode="json")
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="delete_draft",
            resource_type="sales_exchange_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.customer_name,
            summary=f"删除销售换货草稿 {order.order_no}",
            detail={"before": snapshot},
        )
        await self.db.delete(order)
        await self.db.flush()

    async def void_confirmed(self, order_id: uuid.UUID) -> SalesExchangeOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        before = SalesExchangeOrderDetailOut.model_validate(order).model_dump(mode="json")
        if order.status != "已完成":
            raise BadRequestError("只有已确认销售换货单可以作废")

        sku_map = await lock_owned_skus(
            self.db,
            owner_user_id=self.owner_user_id,
            sku_ids=[sku_id for item in order.items for sku_id in (item.from_sku_id, item.to_sku_id)],
        )
        source_frames = [frame for item in order.items for frame in item.frame_numbers]
        target_frames = [frame for item in order.items for frame in item.to_frame_numbers]
        source_units_by_frame = await lock_vehicle_units_by_frame_numbers(
            self.db,
            source_frames,
            owner_user_id=self.owner_user_id,
            status="in_stock",
        )
        target_units_by_frame = await lock_vehicle_units_by_frame_numbers(
            self.db,
            target_frames,
            owner_user_id=self.owner_user_id,
            status="out_stock",
        )

        for item in order.items:
            if item.from_sku_id not in sku_map or item.to_sku_id not in sku_map:
                raise BadRequestError("存在已失效的 SKU，无法作废销售换货单")
            source_missing = next(
                (
                    frame
                    for frame in item.frame_numbers
                    if frame not in source_units_by_frame
                    or source_units_by_frame[frame].sku_id != item.from_sku_id
                    or source_units_by_frame[frame].outbound_order_id is not None
                ),
                None,
            )
            if source_missing:
                raise BadRequestError(f"换回车架号已有后续流转，不能作废：{source_missing}")
            target_missing = next(
                (
                    frame
                    for frame in item.to_frame_numbers
                    if frame not in target_units_by_frame
                    or target_units_by_frame[frame].sku_id != item.to_sku_id
                    or target_units_by_frame[frame].outbound_order_id != order.id
                ),
                None,
            )
            if target_missing:
                raise BadRequestError(f"换出车架号已有后续流转，不能作废：{target_missing}")

        source_order = await self.db.get(StockOutOrder, order.source_stock_out_order_id)
        if source_order is None or source_order.owner_user_id != self.owner_user_id:
            raise BadRequestError("来源销售出库单不存在")

        for item in order.items:
            from_sku = sku_map[item.from_sku_id]
            to_sku = sku_map[item.to_sku_id]
            from_sku.stock -= item.quantity
            await adjust_warehouse_stock(
                self.db,
                owner_user_id=self.owner_user_id,
                sku_id=item.from_sku_id,
                warehouse_name=order.warehouse_name,
                quantity_delta=-item.quantity,
                product_label=f"{item.from_vehicle_name}{f' · {item.from_sku_color}' if item.from_sku_color else ''}",
            )
            to_sku.stock += item.quantity
            await adjust_warehouse_stock(
                self.db,
                owner_user_id=self.owner_user_id,
                sku_id=item.to_sku_id,
                warehouse_name=order.warehouse_name,
                quantity_delta=item.quantity,
                product_label=f"{item.to_vehicle_name}{f' · {item.to_sku_color}' if item.to_sku_color else ''}",
            )
            for frame in item.frame_numbers:
                unit = source_units_by_frame[frame]
                unit.status = "out_stock"
                unit.outbound_order_id = source_order.id
                unit.outbound_order_no = source_order.order_no
                unit.outbound_type = source_order.outbound_type
                unit.customer_name = order.customer_name
                unit.outbound_at = source_order.outbound_at
            for frame in item.to_frame_numbers:
                unit = target_units_by_frame[frame]
                unit.status = "in_stock"
                unit.warehouse_name = order.warehouse_name
                unit.outbound_order_id = None
                unit.outbound_order_no = None
                unit.outbound_type = None
                unit.customer_name = None
                unit.outbound_at = None

        order.status = "已作废"
        order.voided_at = datetime.now(timezone.utc)
        await FinanceService(self.db, self.current_user).reverse_source_records(
            related_order_type="销售换货",
            related_order_id=order.id,
            occurred_at=order.exchange_at,
            handler_name=order.handler_name,
            reason=f"销售换货单 {order.order_no} 作废",
        )
        from app.modules.reporting.application.profit_snapshot_service import ProfitSnapshotService

        await ProfitSnapshotService(self.db, self.owner_user_id).refresh_sales_exchange_order(order)
        await self.db.flush()
        out = await self.get_order(order.id)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="void",
            resource_type="sales_exchange_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.customer_name,
            summary=f"作废销售换货单 {order.order_no}",
            detail={"before": before, "after": out.model_dump(mode="json")},
        )
        return out

    async def get_stats(self, business_type: str | None = None) -> SalesExchangeStatsOut:
        today_start, tomorrow_start = utc_day_bounds()
        month_start, next_month_start = utc_month_bounds()
        normalized_business_type = _normalize_sales_business_type(business_type)
        stmt = select(
            func.coalesce(func.sum(case((SalesExchangeOrder.status == "草稿", 1), else_=0)), 0),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                SalesExchangeOrder.status == "已完成",
                                SalesExchangeOrder.exchange_at >= today_start,
                                SalesExchangeOrder.exchange_at < tomorrow_start,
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
                                SalesExchangeOrder.status == "已完成",
                                SalesExchangeOrder.exchange_at >= month_start,
                                SalesExchangeOrder.exchange_at < next_month_start,
                            ),
                            SalesExchangeOrder.total_quantity,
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
                                SalesExchangeOrder.status == "已完成",
                                SalesExchangeOrder.exchange_at >= month_start,
                                SalesExchangeOrder.exchange_at < next_month_start,
                            ),
                            SalesExchangeOrder.total_difference_amount,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        ).where(SalesExchangeOrder.owner_user_id == self.owner_user_id)
        if normalized_business_type:
            stmt = stmt.where(SalesExchangeOrder.business_type == normalized_business_type)
        result = await self.db.execute(stmt)
        draft_count, today_exchange_count, month_exchange_quantity, month_difference_amount = result.one()
        return SalesExchangeStatsOut(
            today_exchange_count=int(today_exchange_count or 0),
            month_exchange_quantity=int(month_exchange_quantity or 0),
            draft_count=int(draft_count or 0),
            month_difference_amount=Decimal(str(month_difference_amount or 0)),
        )

    async def get_meta(self, business_type: str | None = None) -> SalesExchangeMetaOut:
        normalized_business_type = _normalize_sales_business_type(business_type)
        handler_stmt = (
            select(distinct(SalesExchangeOrder.handler_name))
            .where(
                SalesExchangeOrder.owner_user_id == self.owner_user_id,
                SalesExchangeOrder.handler_name.is_not(None),
            )
            .order_by(SalesExchangeOrder.handler_name)
        )
        if normalized_business_type:
            handler_stmt = handler_stmt.where(SalesExchangeOrder.business_type == normalized_business_type)
        handler_result = await self.db.execute(handler_stmt)
        include_roles, exclude_roles = _customer_role_rules_for_sales_business_type(
            normalized_business_type
        )
        return SalesExchangeMetaOut(
            customers=await list_counterparty_names_by_role_rules(
                self.db,
                owner_user_id=self.owner_user_id,
                include_roles=include_roles,
                exclude_roles=exclude_roles,
            ),
            handlers=[row for row in handler_result.scalars().all() if row],
            warehouses=await list_enabled_warehouse_names(self.db, owner_user_id=self.owner_user_id),
            product_options=[],
        )

    async def list_target_vehicle_options(
        self,
        *,
        search: str | None = None,
        limit: int = 200,
    ) -> list[SalesExchangeVehicleOption]:
        stmt = (
            select(Vehicle)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                Vehicle.product_type == "整车",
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
                )
            )
        result = await self.db.execute(stmt)
        vehicles = list(result.scalars().all())
        return [self._build_target_vehicle_option(vehicle) for vehicle in vehicles]

    async def list_target_product_options(self, vehicle_id: uuid.UUID) -> list[SalesExchangeProductOption]:
        vehicle = await self._get_vehicle_or_404(vehicle_id)
        available_counts = await self._load_available_unit_counts([sku.id for sku in vehicle.skus])
        return [
            self._build_target_product_option(vehicle, sku, available_count=available_counts.get(sku.id, 0))
            for sku in vehicle.skus
        ]

    async def get_target_frame_options(self, sku_id: uuid.UUID) -> SalesExchangeFrameOptionsOut:
        sku = await self._get_sku_or_404(sku_id)
        units = await self._load_available_units([sku.id])
        return SalesExchangeFrameOptionsOut(
            sku_id=sku.id,
            available_frame_numbers=[unit.frame_number for unit in units.get(sku.id, [])],
        )

    async def _apply_upsert(self, order: SalesExchangeOrder, data: SalesExchangeOrderUpsert) -> None:
        exchange_at = data.exchange_at or order.exchange_at or datetime.now(timezone.utc)
        requested_business_type = _normalize_sales_business_type(data.business_type)
        current_business_type = _normalize_sales_business_type(order.business_type)
        order.exchange_at = self._as_utc(exchange_at)
        order.business_type = requested_business_type or current_business_type or "零售"
        order.source_stock_out_order_id = data.source_stock_out_order_id
        order.source_stock_out_order_no = self._normalize_optional_text(data.source_stock_out_order_no)
        order.customer_name = self._normalize_optional_text(data.customer_name)
        order.handler_name = self.current_user.real_name.strip()
        order.warehouse_name = await resolve_warehouse_name(
            self.db,
            owner_user_id=self.owner_user_id,
            requested_name=data.warehouse_name,
            existing_name=order.warehouse_name,
        )
        order.remark = self._normalize_optional_text(data.remark)
        source_order: StockOutOrder | None = None
        if order.source_stock_out_order_id is not None:
            source_order = await self.db.get(StockOutOrder, order.source_stock_out_order_id)
            if source_order is None or source_order.owner_user_id != self.owner_user_id:
                raise BadRequestError("关联的销售出库单不存在")
            if requested_business_type and source_order.outbound_type != requested_business_type:
                raise BadRequestError(f"所选销售出库单不是{requested_business_type}业务")
            order.source_stock_out_order_no = source_order.order_no
            order.business_type = source_order.outbound_type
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
        sku_map = await lock_owned_skus(
            self.db,
            owner_user_id=self.owner_user_id,
            sku_ids=[sku_id for item in order.items for sku_id in (item.from_sku_id, item.to_sku_id)],
        )
        source_frame_numbers = [frame for item in order.items for frame in item.frame_numbers]
        source_units_by_frame = await lock_vehicle_units_by_frame_numbers(
            self.db,
            source_frame_numbers,
            owner_user_id=self.owner_user_id,
            status="out_stock",
        )
        target_frame_numbers = [frame for item in order.items for frame in item.to_frame_numbers]
        target_units_by_frame = await lock_vehicle_units_by_frame_numbers(
            self.db,
            target_frame_numbers,
            owner_user_id=self.owner_user_id,
            status="in_stock",
        )

        for item in order.items:
            from_sku = sku_map.get(item.from_sku_id)
            to_sku = sku_map.get(item.to_sku_id)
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
                if unit.warehouse_name != order.warehouse_name:
                    raise BadRequestError(f"换出序列号不属于所选仓库：{frame_number}")

        for item in order.items:
            from_sku = sku_map[item.from_sku_id]
            to_sku = sku_map[item.to_sku_id]
            from_sku.stock += item.quantity
            await adjust_warehouse_stock(
                self.db,
                owner_user_id=self.owner_user_id,
                sku_id=item.from_sku_id,
                warehouse_name=order.warehouse_name,
                quantity_delta=item.quantity,
                product_label=f"{item.from_vehicle_name}{f' · {item.from_sku_color}' if item.from_sku_color else ''}",
            )
            selected_target_units = [target_units_by_frame[frame] for frame in item.to_frame_numbers]
            to_sku.stock -= item.quantity
            await adjust_warehouse_stock(
                self.db,
                owner_user_id=self.owner_user_id,
                sku_id=item.to_sku_id,
                warehouse_name=order.warehouse_name,
                quantity_delta=-item.quantity,
                product_label=f"{item.to_vehicle_name}{f' · {item.to_sku_color}' if item.to_sku_color else ''}",
            )

            for frame_number in item.frame_numbers:
                unit = source_units_by_frame[frame_number]
                unit.status = "in_stock"
                unit.warehouse_name = order.warehouse_name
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
        await self._create_difference_financial_record(order)
        from app.modules.reporting.application.profit_snapshot_service import ProfitSnapshotService

        await ProfitSnapshotService(self.db, self.owner_user_id).refresh_sales_exchange_order(order)

    async def _create_difference_financial_record(self, order: SalesExchangeOrder) -> None:
        difference_amount = Decimal(str(order.total_difference_amount or 0))
        reference_amount = abs(difference_amount)
        if reference_amount <= 0:
            return
        is_receivable = difference_amount > 0
        finance_record = FinancialRecord(
            owner_user_id=self.owner_user_id,
            record_no=await self._generate_financial_record_no(),
            entry_type="收入" if is_receivable else "支出",
            category=self._resolve_income_category(order.business_type) if is_receivable else "售后费用",
            amount=Decimal("0"),
            reference_amount=reference_amount,
            occurred_at=order.exchange_at,
            counterparty_id=await self._resolve_counterparty_id(order.customer_name),
            counterparty_name=order.customer_name,
            handler_name=order.handler_name,
            payment_method=None,
            status="未结清",
            related_order_type="销售换货",
            related_order_id=order.id,
            related_order_no=order.order_no,
            remark=f"销售换货 {order.order_no} 自动生成补退差额",
        )
        self.db.add(finance_record)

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

    @staticmethod
    def _resolve_income_category(business_type: str | None) -> str:
        return "批发收款" if business_type == "批发" else "零售收款"

    async def _load_product_map(self, sku_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
        result = await self.db.execute(
            select(VehicleSKU, Vehicle)
            .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
            .where(VehicleSKU.id.in_(sku_ids), Vehicle.owner_user_id == self.owner_user_id)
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
            .where(VehicleSKU.id.in_(sku_ids), Vehicle.owner_user_id == self.owner_user_id)
        )
        rows = list(result.scalars().all())
        return {row.id: row for row in rows}

    async def _load_available_units(self, sku_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[VehicleUnit]]:
        result = await self.db.execute(
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.sku_id.in_(sku_ids),
                VehicleUnit.status == "in_stock",
            )
            .order_by(VehicleUnit.inbound_at.asc(), VehicleUnit.frame_number.asc())
        )
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in result.scalars().all():
            grouped.setdefault(row.sku_id, []).append(row)
        return grouped

    async def _load_all_available_units_by_sku(self) -> dict[uuid.UUID, list[VehicleUnit]]:
        result = await self.db.execute(
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.status == "in_stock",
            )
            .order_by(VehicleUnit.inbound_at.asc(), VehicleUnit.frame_number.asc())
        )
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in result.scalars().all():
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

    async def _load_units_by_frame_numbers(self, frame_numbers: list[str]) -> dict[str, VehicleUnit]:
        if not frame_numbers:
            return {}
        result = await self.db.execute(
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.frame_number.in_(frame_numbers),
            )
        )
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

    async def _get_order_or_404(
        self, order_id: uuid.UUID, *, for_update: bool = False
    ) -> SalesExchangeOrder:
        stmt = (
            select(SalesExchangeOrder)
            .options(selectinload(SalesExchangeOrder.items))
            .where(SalesExchangeOrder.id == order_id, SalesExchangeOrder.owner_user_id == self.owner_user_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        order = result.scalar_one_or_none()
        if not order:
            raise NotFoundError("销售换货单")
        return order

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
            raise NotFoundError("SKU")
        return sku

    async def _generate_order_no(self) -> str:
        prefix = f"XSHH{datetime.now(timezone.utc):%Y%m%d}"
        return await next_prefixed_number(
            self.db,
            namespace="sales_exchange_order",
            prefix=prefix,
        )

    async def _generate_financial_record_no(self) -> str:
        prefix = f"JY{datetime.now(timezone.utc):%Y%m%d}"
        return await next_prefixed_number(
            self.db,
            namespace="financial_record",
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
            if stripped in seen:
                raise BadRequestError(f"车架号重复：{stripped}")
            seen.add(stripped)
            normalized.append(stripped)
        return normalized

    @staticmethod
    def _build_target_vehicle_option(vehicle: Vehicle) -> SalesExchangeVehicleOption:
        return SalesExchangeVehicleOption(
            vehicle_id=vehicle.id,
            label=vehicle.model_name,
            brand=vehicle.brand,
            model_name=vehicle.model_name,
        )

    @staticmethod
    def _build_target_product_option(
        vehicle: Vehicle,
        sku: VehicleSKU,
        *,
        available_count: int,
    ) -> SalesExchangeProductOption:
        return SalesExchangeProductOption(
            sku_id=sku.id,
            vehicle_id=vehicle.id,
            label=f"{vehicle.model_name}{f' · {sku.color}' if sku.color else ''}",
            brand=vehicle.brand,
            model_name=vehicle.model_name,
            color=sku.color,
            current_stock=available_count,
            available_frame_numbers=[],
        )

    @staticmethod
    def _as_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
