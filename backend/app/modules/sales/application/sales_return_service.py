import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import and_, case, delete, distinct, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.shared.web.exceptions import BadRequestError, NotFoundError
from app.modules.sales.domain.sales_return import SalesReturnOrder, SalesReturnOrderItem
from app.modules.sales.domain.sales_exchange import SalesExchangeOrder
from app.modules.sales.domain.stock_out import StockOutOrder
from app.modules.procurement.domain.stock_in import VehicleUnit
from app.modules.identity.domain.user import User
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.finance.domain.finance import FinancialRecord
from app.modules.finance.application.finance_service import FinanceService
from app.modules.partners.domain.counterparty import Counterparty
from app.modules.sales.contracts.sales_return import (
    SalesReturnMetaOut,
    SalesReturnOrderDetailOut,
    SalesReturnOrderItemInput,
    SalesReturnOrderListResponse,
    SalesReturnOrderSummaryOut,
    SalesReturnSourceOrderOption,
    SalesReturnOrderUpsert,
    SalesReturnStatsOut,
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


class SalesReturnService:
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
    ) -> SalesReturnOrderListResponse:
        normalized_business_type = _normalize_sales_business_type(business_type)
        base_stmt = (
            select(SalesReturnOrder)
            .where(SalesReturnOrder.owner_user_id == self.owner_user_id)
            .order_by(SalesReturnOrder.return_at.desc(), SalesReturnOrder.created_at.desc())
        )
        if normalized_business_type:
            base_stmt = base_stmt.where(SalesReturnOrder.business_type == normalized_business_type)
        if status and status != "全部":
            base_stmt = base_stmt.where(SalesReturnOrder.status == status)
        if customer_name and customer_name != "全部":
            base_stmt = base_stmt.where(SalesReturnOrder.customer_name == customer_name)
        if search:
            like = f"%{search.strip()}%"
            base_stmt = base_stmt.where(
                or_(SalesReturnOrder.order_no.ilike(like), SalesReturnOrder.customer_name.ilike(like))
            )
        if start_date:
            base_stmt = base_stmt.where(SalesReturnOrder.return_at >= start_date)
        if end_date:
            base_stmt = base_stmt.where(SalesReturnOrder.return_at <= end_date)
        total = await count_rows(self.db, base_stmt)
        rows = await paginate_scalars(
            self.db,
            base_stmt.options(selectinload(SalesReturnOrder.items)),
            skip=skip,
            limit=limit,
        )
        return SalesReturnOrderListResponse(
            total=total,
            items=[SalesReturnOrderSummaryOut.model_validate(row) for row in rows],
        )

    async def get_order(self, order_id: uuid.UUID) -> SalesReturnOrderDetailOut:
        return SalesReturnOrderDetailOut.model_validate(await self._get_order_or_404(order_id))

    async def create_draft(self, data: SalesReturnOrderUpsert) -> SalesReturnOrderDetailOut:
        order = SalesReturnOrder(order_no=await self._generate_order_no(), owner_user_id=self.owner_user_id)
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data)
        await self.db.flush()
        out = await self.get_order(order.id)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create_draft",
            resource_type="sales_return_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.customer_name,
            summary=f"创建销售退货草稿 {order.order_no}",
            detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
        )
        return out

    async def confirm_new(
        self,
        data: SalesReturnOrderUpsert,
        *,
        idempotency_key: str | None = None,
    ) -> SalesReturnOrderDetailOut:
        async def action() -> SalesReturnOrderDetailOut:
            order = SalesReturnOrder(order_no=await self._generate_order_no(), owner_user_id=self.owner_user_id)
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
                resource_type="sales_return_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.customer_name,
                summary=f"确认销售退货单 {order.order_no}",
                detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
            )
            return out

        return await execute_idempotent_request(
            self.db,
            owner_user_id=self.owner_user_id,
            operation="sales-return:confirm-new",
            idempotency_key=idempotency_key,
            request_payload=data,
            execute=action,
            load_existing=self.get_order,
        )

    async def update_draft(self, order_id: uuid.UUID, data: SalesReturnOrderUpsert) -> SalesReturnOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        before = SalesReturnOrderDetailOut.model_validate(order).model_dump(mode="json")
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以编辑")
        await self._apply_upsert(order, data)
        await self.db.flush()
        out = await self.get_order(order.id)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update_draft",
            resource_type="sales_return_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.customer_name,
            summary=f"更新销售退货草稿 {order.order_no}",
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
        data: SalesReturnOrderUpsert | None = None,
        *,
        idempotency_key: str | None = None,
    ) -> SalesReturnOrderDetailOut:
        async def action() -> SalesReturnOrderDetailOut:
            order = await self._get_order_or_404(order_id, for_update=True)
            before = SalesReturnOrderDetailOut.model_validate(order).model_dump(mode="json")
            if order.status != "草稿":
                raise BadRequestError("只有草稿单可以确认退货")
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
                resource_type="sales_return_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.customer_name,
                summary=f"确认销售退货单 {order.order_no}",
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
            operation=f"sales-return:confirm-existing:{order_id}",
            idempotency_key=idempotency_key,
            request_payload=data,
            execute=action,
            load_existing=self.get_order,
        )

    async def delete_draft(self, order_id: uuid.UUID) -> None:
        order = await self._get_order_or_404(order_id, for_update=True)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以删除")
        snapshot = SalesReturnOrderDetailOut.model_validate(order).model_dump(mode="json")
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="delete_draft",
            resource_type="sales_return_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.customer_name,
            summary=f"删除销售退货草稿 {order.order_no}",
            detail={"before": snapshot},
        )
        await self.db.delete(order)
        await self.db.flush()

    async def void_confirmed(self, order_id: uuid.UUID) -> SalesReturnOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        before = SalesReturnOrderDetailOut.model_validate(order).model_dump(mode="json")
        if order.status != "已退货":
            raise BadRequestError("只有已确认销售退货单可以作废")

        sku_map = await lock_owned_skus(
            self.db,
            owner_user_id=self.owner_user_id,
            sku_ids=[item.sku_id for item in order.items],
        )
        frame_numbers = [frame_number for item in order.items for frame_number in item.frame_numbers]
        returned_units_by_frame = await lock_vehicle_units_by_frame_numbers(
            self.db,
            frame_numbers,
            owner_user_id=self.owner_user_id,
            status="in_stock",
        )
        source_context = await self._load_void_source_context(order)

        for item in order.items:
            sku = sku_map.get(item.sku_id)
            if sku is None:
                raise BadRequestError("存在已失效的 SKU，无法作废销售退货单")
            missing = next(
                (
                    frame_number
                    for frame_number in item.frame_numbers
                    if frame_number not in returned_units_by_frame
                    or returned_units_by_frame[frame_number].sku_id != item.sku_id
                    or returned_units_by_frame[frame_number].outbound_order_id is not None
                ),
                None,
            )
            if missing:
                raise BadRequestError(f"退货车架号已有后续流转，不能作废：{missing}")

        for item in order.items:
            sku = sku_map[item.sku_id]
            units = [returned_units_by_frame[frame_number] for frame_number in item.frame_numbers]
            sku.stock -= item.quantity
            await adjust_warehouse_stock(
                self.db,
                owner_user_id=self.owner_user_id,
                sku_id=item.sku_id,
                warehouse_name=order.warehouse_name,
                quantity_delta=-item.quantity,
                product_label=f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''}",
            )
            for unit in units:
                unit.status = "out_stock"
                unit.outbound_order_id = source_context["outbound_order_id"]
                unit.outbound_order_no = source_context["outbound_order_no"]
                unit.outbound_type = source_context["outbound_type"]
                unit.customer_name = order.customer_name
                unit.outbound_at = source_context["outbound_at"]

        order.status = "已作废"
        order.voided_at = datetime.now(timezone.utc)
        await FinanceService(self.db, self.current_user).reverse_source_records(
            related_order_type="销售退货",
            related_order_id=order.id,
            occurred_at=order.return_at,
            handler_name=order.handler_name,
            reason=f"销售退货单 {order.order_no} 作废",
        )
        from app.modules.reporting.application.profit_snapshot_service import ProfitSnapshotService

        await ProfitSnapshotService(self.db, self.owner_user_id).refresh_sales_return_order(order)
        await self.db.flush()
        out = await self.get_order(order.id)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="void",
            resource_type="sales_return_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.customer_name,
            summary=f"作废销售退货单 {order.order_no}",
            detail={"before": before, "after": out.model_dump(mode="json")},
        )
        return out

    async def get_stats(self, business_type: str | None = None) -> SalesReturnStatsOut:
        today_start, tomorrow_start = utc_day_bounds()
        month_start, next_month_start = utc_month_bounds()
        normalized_business_type = _normalize_sales_business_type(business_type)
        stmt = select(
            func.coalesce(func.sum(case((SalesReturnOrder.status == "草稿", 1), else_=0)), 0),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                SalesReturnOrder.status == "已退货",
                                SalesReturnOrder.return_at >= today_start,
                                SalesReturnOrder.return_at < tomorrow_start,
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
                                SalesReturnOrder.status == "已退货",
                                SalesReturnOrder.return_at >= month_start,
                                SalesReturnOrder.return_at < next_month_start,
                            ),
                            SalesReturnOrder.total_quantity,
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
                                SalesReturnOrder.status == "已退货",
                                SalesReturnOrder.return_at >= month_start,
                                SalesReturnOrder.return_at < next_month_start,
                            ),
                            SalesReturnOrder.total_amount,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        ).where(SalesReturnOrder.owner_user_id == self.owner_user_id)
        if normalized_business_type:
            stmt = stmt.where(SalesReturnOrder.business_type == normalized_business_type)
        result = await self.db.execute(stmt)
        draft_count, today_return_count, month_return_quantity, month_return_amount = result.one()
        return SalesReturnStatsOut(
            today_return_count=int(today_return_count or 0),
            month_return_quantity=int(month_return_quantity or 0),
            draft_count=int(draft_count or 0),
            month_return_amount=Decimal(str(month_return_amount or 0)),
        )

    async def get_meta(self, business_type: str | None = None) -> SalesReturnMetaOut:
        normalized_business_type = _normalize_sales_business_type(business_type)
        handler_stmt = (
            select(distinct(SalesReturnOrder.handler_name))
            .where(
                SalesReturnOrder.owner_user_id == self.owner_user_id,
                SalesReturnOrder.handler_name.is_not(None),
            )
            .order_by(SalesReturnOrder.handler_name)
        )
        if normalized_business_type:
            handler_stmt = handler_stmt.where(SalesReturnOrder.business_type == normalized_business_type)
        handler_result = await self.db.execute(handler_stmt)
        include_roles, exclude_roles = _customer_role_rules_for_sales_business_type(
            normalized_business_type
        )
        return SalesReturnMetaOut(
            customers=await list_counterparty_names_by_role_rules(
                self.db,
                owner_user_id=self.owner_user_id,
                include_roles=include_roles,
                exclude_roles=exclude_roles,
            ),
            handlers=[row for row in handler_result.scalars().all() if row],
            warehouses=await list_enabled_warehouse_names(self.db, owner_user_id=self.owner_user_id),
            product_options=[],
            returnable_orders=[],
        )

    async def list_returnable_orders(
        self,
        customer_name: str,
        business_type: str | None = None,
    ) -> list[SalesReturnSourceOrderOption]:
        normalized_customer_name = self._normalize_optional_text(customer_name)
        if not normalized_customer_name:
            return []
        return await self._load_returnable_orders(
            normalized_customer_name,
            business_type=_normalize_sales_business_type(business_type),
        )

    async def _load_current_returnable_units_by_sku(
        self, customer_name: str | None
    ) -> dict[uuid.UUID, list[VehicleUnit]]:
        stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.status == "out_stock",
            )
            .order_by(VehicleUnit.outbound_at.asc(), VehicleUnit.frame_number.asc())
        )
        if customer_name:
            stmt = stmt.where(VehicleUnit.customer_name == customer_name)
        result = await self.db.execute(stmt)
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in result.scalars().all():
            grouped.setdefault(row.sku_id, []).append(row)
        return grouped

    async def _load_returnable_orders(
        self,
        customer_name: str,
        *,
        business_type: str | None = None,
    ) -> list[SalesReturnSourceOrderOption]:
        stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.status == "out_stock",
                VehicleUnit.customer_name == customer_name,
                VehicleUnit.outbound_order_id.is_not(None),
            )
            .order_by(VehicleUnit.outbound_at.desc(), VehicleUnit.frame_number.asc())
        )
        if business_type:
            stmt = stmt.where(VehicleUnit.outbound_type == business_type)
        result = await self.db.execute(stmt)
        units = list(result.scalars().all())
        order_ids = {unit.outbound_order_id for unit in units if unit.outbound_order_id is not None}
        if not order_ids:
            return []
        order_stmt = (
            select(StockOutOrder)
            .options(selectinload(StockOutOrder.items))
            .where(
                StockOutOrder.owner_user_id == self.owner_user_id,
                StockOutOrder.id.in_(order_ids),
                StockOutOrder.status == "已出库",
            )
            .order_by(StockOutOrder.outbound_at.desc(), StockOutOrder.created_at.desc())
        )
        if business_type:
            order_stmt = order_stmt.where(StockOutOrder.outbound_type == business_type)
        order_result = await self.db.execute(order_stmt)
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
        requested_business_type = _normalize_sales_business_type(data.business_type)
        current_business_type = _normalize_sales_business_type(order.business_type)
        order.return_at = self._as_utc(return_at)
        order.business_type = requested_business_type or current_business_type or "零售"
        source_order_type = data.source_order_type or ("stock_out" if data.source_stock_out_order_id else order.source_order_type or "stock_out")
        order.source_order_type = source_order_type
        order.source_order_id = data.source_order_id or data.source_stock_out_order_id
        order.source_order_no = self._normalize_optional_text(data.source_order_no)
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
        if order.source_order_type == "stock_out" and order.source_order_id is not None:
            source_order = await self.db.get(StockOutOrder, order.source_order_id)
            if source_order is None or source_order.owner_user_id != self.owner_user_id:
                raise BadRequestError("关联的销售出库单不存在")
            if requested_business_type and source_order.outbound_type != requested_business_type:
                raise BadRequestError(f"所选销售出库单不是{requested_business_type}业务")
            order.source_order_id = source_order.id
            order.source_order_no = source_order.order_no
            order.source_stock_out_order_no = source_order.order_no
            order.source_stock_out_order_id = source_order.id
            order.business_type = source_order.outbound_type
            if source_order.customer_name and order.customer_name and source_order.customer_name != order.customer_name:
                raise BadRequestError("退货客户必须与销售出库单客户一致")
            order.customer_name = source_order.customer_name or order.customer_name
            self._validate_source_order_items(source_order, data.items)
        elif order.source_order_type == "sales_exchange" and order.source_order_id is not None:
            source_order = await self.db.get(SalesExchangeOrder, order.source_order_id)
            if source_order is None or source_order.owner_user_id != self.owner_user_id or source_order.status != "已完成":
                raise BadRequestError("关联的销售换货单不存在或未确认")
            if requested_business_type and source_order.business_type != requested_business_type:
                raise BadRequestError(f"所选销售换货单不是{requested_business_type}业务")
            order.source_order_id = source_order.id
            order.source_order_no = source_order.order_no
            order.source_stock_out_order_id = source_order.source_stock_out_order_id
            order.source_stock_out_order_no = source_order.source_stock_out_order_no
            order.business_type = source_order.business_type
            if source_order.customer_name and order.customer_name and source_order.customer_name != order.customer_name:
                raise BadRequestError("退货客户必须与销售换货单客户一致")
            order.customer_name = source_order.customer_name or order.customer_name
            self._validate_source_exchange_items(source_order, data.items)
        await self._replace_items(order, data.items)
        self._refresh_order_totals(order)

    def _validate_source_order_items(self, source_order: StockOutOrder, items: list[SalesReturnOrderItemInput]) -> None:
        source_frames_by_sku: dict[uuid.UUID, set[str]] = {}
        source_quantity_by_sku: dict[uuid.UUID, int] = {}
        for item in source_order.items:
            source_frames_by_sku.setdefault(item.sku_id, set()).update(item.frame_numbers or [])
            source_quantity_by_sku[item.sku_id] = source_quantity_by_sku.get(item.sku_id, 0) + item.quantity
        for item in items:
            allowed_frames = source_frames_by_sku.get(item.sku_id) or set()
            frame_numbers = self._normalize_frame_numbers(item.frame_numbers)
            if not allowed_frames and item.sku_id not in source_quantity_by_sku:
                raise BadRequestError("退货商品不属于所选销售出库单")
            if not frame_numbers:
                continue
            invalid = next((frame for frame in frame_numbers if frame not in allowed_frames), None)
            if invalid:
                raise BadRequestError(f"车架号不属于所选销售出库单：{invalid}")

    def _validate_source_exchange_items(
        self,
        source_order: SalesExchangeOrder,
        items: list[SalesReturnOrderItemInput],
    ) -> None:
        source_frames_by_sku: dict[uuid.UUID, set[str]] = {}
        for item in source_order.items:
            source_frames_by_sku.setdefault(item.to_sku_id, set()).update(item.to_frame_numbers or [])
        for item in items:
            allowed_frames = source_frames_by_sku.get(item.sku_id)
            if not allowed_frames:
                raise BadRequestError("退货商品不属于所选销售换货单")
            frame_numbers = self._normalize_frame_numbers(item.frame_numbers)
            invalid = next((frame for frame in frame_numbers if frame not in allowed_frames), None)
            if invalid:
                raise BadRequestError(f"车架号不属于所选销售换货单：{invalid}")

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
        if not (order.source_order_id or order.source_stock_out_order_id):
            raise BadRequestError("确认退货前必须选择销售出库单")
        if not order.customer_name:
            raise BadRequestError("确认退货前必须填写客户")
        if not order.handler_name:
            raise BadRequestError("确认退货前必须填写经办人")
        if not order.items:
            raise BadRequestError("确认退货前至少需要一条明细")

    async def _confirm_order(self, order: SalesReturnOrder) -> None:
        self._ensure_confirmable(order)
        sku_map = await lock_owned_skus(
            self.db,
            owner_user_id=self.owner_user_id,
            sku_ids=[item.sku_id for item in order.items],
        )
        frame_numbers = [frame_number for item in order.items for frame_number in item.frame_numbers]
        outbound_units_by_frame = await lock_vehicle_units_by_frame_numbers(
            self.db,
            frame_numbers,
            owner_user_id=self.owner_user_id,
            status="out_stock",
        )
        quantity_available_by_sku = await self._load_source_quantity_available(order)
        for item in order.items:
            sku = sku_map.get(item.sku_id)
            if sku is None:
                raise BadRequestError("存在已失效的 SKU，无法确认退货")
            requires_frame_tracking = self._requires_frame_tracking(item.vehicle_category)
            if requires_frame_tracking and len(item.frame_numbers) != item.quantity:
                raise BadRequestError(f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 选择的车架号数量必须与退货数量一致")
            if not requires_frame_tracking and item.frame_numbers:
                raise BadRequestError(f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 无需录入车架号")
            if not requires_frame_tracking and order.source_order_type == "sales_exchange":
                raise BadRequestError("销售换货单退货必须按车架号处理")
            if not requires_frame_tracking and item.quantity > quantity_available_by_sku.get(item.sku_id, 0):
                raise BadRequestError(f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 超过来源单可退数量")
            missing = next(
                (
                    frame_number
                    for frame_number in item.frame_numbers
                    if frame_number not in outbound_units_by_frame
                    or outbound_units_by_frame[frame_number].sku_id != item.sku_id
                ),
                None,
            )
            if missing:
                raise BadRequestError(f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''} 车架号不可退货：{missing}")
            if order.source_order_id or order.source_stock_out_order_id:
                expected_source_id = order.source_order_id or order.source_stock_out_order_id
                wrong_source = next(
                    (
                        frame_number
                        for frame_number in item.frame_numbers
                        if outbound_units_by_frame[frame_number].sku_id != item.sku_id
                        or outbound_units_by_frame[frame_number].outbound_order_id != expected_source_id
                        or (
                            order.source_order_type == "sales_exchange"
                            and outbound_units_by_frame[frame_number].outbound_type != "换货"
                        )
                    ),
                    None,
                )
                if wrong_source:
                    source_label = "销售换货单" if order.source_order_type == "sales_exchange" else "销售出库单"
                    raise BadRequestError(f"车架号不属于所选{source_label}：{wrong_source}")
        for item in order.items:
            sku = sku_map[item.sku_id]
            units = [outbound_units_by_frame[f] for f in item.frame_numbers]
            sku.stock += item.quantity
            await adjust_warehouse_stock(
                self.db,
                owner_user_id=self.owner_user_id,
                sku_id=item.sku_id,
                warehouse_name=order.warehouse_name,
                quantity_delta=item.quantity,
                product_label=f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''}",
            )
            for unit in units:
                unit.status = "in_stock"
                unit.warehouse_name = order.warehouse_name
                unit.outbound_order_id = None
                unit.outbound_order_no = None
                unit.outbound_type = None
                unit.customer_name = None
                unit.outbound_at = None
        order.status = "已退货"
        order.confirmed_at = datetime.now(timezone.utc)
        order.voided_at = None
        await self._create_refund_payable_record(order)
        from app.modules.reporting.application.profit_snapshot_service import ProfitSnapshotService

        await ProfitSnapshotService(self.db, self.owner_user_id).refresh_sales_return_order(order)

    async def _load_source_quantity_available(self, order: SalesReturnOrder) -> dict[uuid.UUID, int]:
        if order.source_order_type == "sales_exchange":
            return {}
        source_order_id = order.source_stock_out_order_id or order.source_order_id
        if source_order_id is None:
            return {}
        result = await self.db.execute(
            select(StockOutOrder)
            .options(selectinload(StockOutOrder.items))
            .where(
                StockOutOrder.id == source_order_id,
                StockOutOrder.owner_user_id == self.owner_user_id,
            )
        )
        source_order = result.scalar_one_or_none()
        if source_order is None:
            return {}
        source_quantity_by_sku: dict[uuid.UUID, int] = {}
        for item in source_order.items:
            source_quantity_by_sku[item.sku_id] = source_quantity_by_sku.get(item.sku_id, 0) + item.quantity
        if not source_quantity_by_sku:
            return {}
        stmt = (
            select(SalesReturnOrderItem.sku_id, func.coalesce(func.sum(SalesReturnOrderItem.quantity), 0))
            .join(SalesReturnOrder, SalesReturnOrder.id == SalesReturnOrderItem.order_id)
            .where(
                SalesReturnOrder.owner_user_id == self.owner_user_id,
                SalesReturnOrder.status == "已退货",
                SalesReturnOrderItem.sku_id.in_(list(source_quantity_by_sku)),
                or_(
                    SalesReturnOrder.source_order_id == source_order_id,
                    SalesReturnOrder.source_stock_out_order_id == source_order_id,
                ),
            )
            .group_by(SalesReturnOrderItem.sku_id)
        )
        if order.id is not None:
            stmt = stmt.where(SalesReturnOrder.id != order.id)
        used_result = await self.db.execute(stmt)
        used_by_sku = {sku_id: int(quantity or 0) for sku_id, quantity in used_result.all()}
        return {
            sku_id: max(quantity - used_by_sku.get(sku_id, 0), 0)
            for sku_id, quantity in source_quantity_by_sku.items()
        }

    async def _load_void_source_context(self, order: SalesReturnOrder) -> dict[str, object]:
        source_order_type = order.source_order_type or "stock_out"
        if source_order_type == "sales_exchange":
            if order.source_order_id is None:
                raise BadRequestError("销售退货单缺少来源销售换货单")
            source_order = await self.db.get(SalesExchangeOrder, order.source_order_id)
            if source_order is None or source_order.owner_user_id != self.owner_user_id:
                raise BadRequestError("来源销售换货单不存在")
            return {
                "outbound_order_id": source_order.id,
                "outbound_order_no": source_order.order_no,
                "outbound_type": "换货",
                "outbound_at": source_order.exchange_at,
            }

        source_stock_out_order_id = order.source_stock_out_order_id or order.source_order_id
        if source_stock_out_order_id is None:
            raise BadRequestError("销售退货单缺少来源销售出库单")
        source_order = await self.db.get(StockOutOrder, source_stock_out_order_id)
        if source_order is None or source_order.owner_user_id != self.owner_user_id:
            raise BadRequestError("来源销售出库单不存在")
        return {
            "outbound_order_id": source_order.id,
            "outbound_order_no": source_order.order_no,
            "outbound_type": source_order.outbound_type,
            "outbound_at": source_order.outbound_at,
        }

    async def _create_refund_payable_record(self, order: SalesReturnOrder) -> None:
        reference_amount = Decimal(str(order.total_amount or 0))
        if reference_amount <= 0:
            return
        finance_record = FinancialRecord(
            owner_user_id=self.owner_user_id,
            record_no=await self._generate_financial_record_no(),
            entry_type="支出",
            category="售后费用",
            amount=Decimal("0"),
            reference_amount=reference_amount,
            occurred_at=order.return_at,
            counterparty_id=await self._resolve_counterparty_id(order.customer_name),
            counterparty_name=order.customer_name,
            handler_name=order.handler_name,
            payment_method=None,
            status="未结清",
            related_order_type="销售退货",
            related_order_id=order.id,
            related_order_no=order.order_no,
            remark=f"销售退货 {order.order_no} 自动生成应退货款",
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

    async def _load_outbound_units(self, sku_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[VehicleUnit]]:
        result = await self.db.execute(
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.sku_id.in_(sku_ids),
                VehicleUnit.status == "out_stock",
            )
            .order_by(VehicleUnit.outbound_at.asc(), VehicleUnit.frame_number.asc())
        )
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for row in result.scalars().all():
            grouped.setdefault(row.sku_id, []).append(row)
        return grouped

    async def _load_outbound_units_by_sku(self) -> dict[uuid.UUID, list[VehicleUnit]]:
        result = await self.db.execute(
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.status == "out_stock",
            )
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
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.frame_number.in_(frame_numbers),
            )
        )
        rows = list(result.scalars().all())
        return {row.frame_number: row for row in rows}

    async def _get_order_or_404(
        self, order_id: uuid.UUID, *, for_update: bool = False
    ) -> SalesReturnOrder:
        stmt = (
            select(SalesReturnOrder)
            .options(selectinload(SalesReturnOrder.items))
            .where(SalesReturnOrder.id == order_id, SalesReturnOrder.owner_user_id == self.owner_user_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        order = result.scalar_one_or_none()
        if not order:
            raise NotFoundError("销售退货单")
        return order

    async def _generate_order_no(self) -> str:
        prefix = f"XSTH{datetime.now(timezone.utc):%Y%m%d}"
        return await next_prefixed_number(
            self.db,
            namespace="sales_return_order",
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
    def _requires_frame_tracking(vehicle_category: str | None) -> bool:
        return vehicle_category in {"两轮车", "三轮车"}

    @staticmethod
    def _as_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
