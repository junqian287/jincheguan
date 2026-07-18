import uuid
from datetime import datetime, timezone
from decimal import Decimal
import re

from sqlalchemy import and_, case, delete, distinct, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.shared.web.exceptions import BadRequestError, NotFoundError
from app.modules.procurement.domain.purchase_exchange import PurchaseExchangeOrder, PurchaseExchangeOrderItem
from app.modules.procurement.domain.stock_in import StockInOrder, StockInOrderItem, VehicleUnit
from app.modules.identity.domain.user import User
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.finance.domain.finance import FinancialRecord
from app.modules.finance.application.finance_service import FinanceService
from app.modules.partners.domain.counterparty import Counterparty
from app.modules.procurement.contracts.purchase_exchange import (
    PurchaseExchangeMetaOut,
    PurchaseExchangeOrderDetailOut,
    PurchaseExchangeOrderItemInput,
    PurchaseExchangeOrderListResponse,
    PurchaseExchangeOrderSummaryOut,
    PurchaseExchangeOrderUpsert,
    PurchaseExchangeProductOption,
    PurchaseExchangeSourceDetailOut,
    PurchaseExchangeSourceItemOut,
    PurchaseExchangeSourceStockInOrderOut,
    PurchaseExchangeStatsOut,
    PurchaseExchangeVehicleOption,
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
from app.modules.inventory.application.warehouse_service import (
    list_enabled_warehouse_names,
    resolve_warehouse_name,
)
from app.shared.idempotency.service import execute_idempotent_request


class PurchaseExchangeService:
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
    ) -> PurchaseExchangeOrderListResponse:
        base_stmt = (
            select(PurchaseExchangeOrder)
            .where(PurchaseExchangeOrder.owner_user_id == self.owner_user_id)
            .order_by(PurchaseExchangeOrder.exchange_at.desc(), PurchaseExchangeOrder.created_at.desc())
        )
        if status and status != "全部":
            base_stmt = base_stmt.where(PurchaseExchangeOrder.status == status)
        if supplier_name and supplier_name != "全部":
            base_stmt = base_stmt.where(PurchaseExchangeOrder.supplier_name == supplier_name)
        if search:
            like = f"%{search.strip()}%"
            base_stmt = base_stmt.where(
                or_(
                    PurchaseExchangeOrder.order_no.ilike(like),
                    PurchaseExchangeOrder.supplier_name.ilike(like),
                )
            )
        if start_date:
            base_stmt = base_stmt.where(PurchaseExchangeOrder.exchange_at >= start_date)
        if end_date:
            base_stmt = base_stmt.where(PurchaseExchangeOrder.exchange_at <= end_date)
        total = await count_rows(self.db, base_stmt)
        rows = await paginate_scalars(
            self.db,
            base_stmt.options(selectinload(PurchaseExchangeOrder.items)),
            skip=skip,
            limit=limit,
        )
        return PurchaseExchangeOrderListResponse(
            total=total,
            items=[PurchaseExchangeOrderSummaryOut.model_validate(row) for row in rows],
        )

    async def get_order(self, order_id: uuid.UUID) -> PurchaseExchangeOrderDetailOut:
        return PurchaseExchangeOrderDetailOut.model_validate(await self._get_order_or_404(order_id))

    async def create_draft(self, data: PurchaseExchangeOrderUpsert) -> PurchaseExchangeOrderDetailOut:
        order = PurchaseExchangeOrder(
            order_no=await self._generate_order_no(),
            owner_user_id=self.owner_user_id,
        )
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data)
        await self.db.flush()
        out = await self.get_order(order.id)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create_draft",
            resource_type="purchase_exchange_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"创建采购换货草稿 {order.order_no}",
            detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
        )
        return out

    async def update_draft(
        self, order_id: uuid.UUID, data: PurchaseExchangeOrderUpsert
    ) -> PurchaseExchangeOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        before = PurchaseExchangeOrderDetailOut.model_validate(order).model_dump(mode="json")
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以编辑")
        await self._apply_upsert(order, data)
        await self.db.flush()
        out = await self.get_order(order.id)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update_draft",
            resource_type="purchase_exchange_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"更新采购换货草稿 {order.order_no}",
            detail={
                "changes": data.model_dump(mode="json"),
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def confirm_new(
        self,
        data: PurchaseExchangeOrderUpsert,
        *,
        idempotency_key: str | None = None,
    ) -> PurchaseExchangeOrderDetailOut:
        async def action() -> PurchaseExchangeOrderDetailOut:
            order = PurchaseExchangeOrder(
                order_no=await self._generate_order_no(),
                owner_user_id=self.owner_user_id,
            )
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
                resource_type="purchase_exchange_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.supplier_name,
                summary=f"确认采购换货单 {order.order_no}",
                detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
            )
            return out

        return await execute_idempotent_request(
            self.db,
            owner_user_id=self.owner_user_id,
            operation="purchase-exchange:confirm-new",
            idempotency_key=idempotency_key,
            request_payload=data,
            execute=action,
            load_existing=self.get_order,
        )

    async def confirm_existing(
        self,
        order_id: uuid.UUID,
        data: PurchaseExchangeOrderUpsert | None = None,
        *,
        idempotency_key: str | None = None,
    ) -> PurchaseExchangeOrderDetailOut:
        async def action() -> PurchaseExchangeOrderDetailOut:
            order = await self._get_order_or_404(order_id, for_update=True)
            before = PurchaseExchangeOrderDetailOut.model_validate(order).model_dump(mode="json")
            if order.status != "草稿":
                raise BadRequestError("只有草稿单可以确认换货")
            if data is not None:
                await self._apply_upsert(order, data)
            await self._confirm_order(order)
            await self.db.flush()
            out = await self.get_order(order.id)
            await log_audit_event(
                self.db,
                current_user=self.current_user,
                action="confirm",
                resource_type="purchase_exchange_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.supplier_name,
                summary=f"确认采购换货单 {order.order_no}",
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
            operation=f"purchase-exchange:confirm-existing:{order_id}",
            idempotency_key=idempotency_key,
            request_payload=data,
            execute=action,
            load_existing=self.get_order,
        )

    async def delete_draft(self, order_id: uuid.UUID) -> None:
        order = await self._get_order_or_404(order_id, for_update=True)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以删除")
        snapshot = PurchaseExchangeOrderDetailOut.model_validate(order).model_dump(mode="json")
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="delete_draft",
            resource_type="purchase_exchange_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"删除采购换货草稿 {order.order_no}",
            detail={"before": snapshot},
        )
        await self.db.delete(order)
        await self.db.flush()

    async def void_confirmed(self, order_id: uuid.UUID) -> PurchaseExchangeOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        before = PurchaseExchangeOrderDetailOut.model_validate(order).model_dump(mode="json")
        if order.status != "已完成":
            raise BadRequestError("只有已确认采购换货单可以作废")

        sku_map = await lock_owned_skus(
            self.db,
            owner_user_id=self.owner_user_id,
            sku_ids=[sku_id for item in order.items for sku_id in (item.from_sku_id, item.to_sku_id)],
        )
        from_frames = [frame for item in order.items for frame in item.frame_numbers]
        to_frames = [frame for item in order.items for frame in item.to_frame_numbers]
        source_units_by_frame = await lock_vehicle_units_by_frame_numbers(
            self.db,
            from_frames,
            owner_user_id=self.owner_user_id,
            status="voided",
        )
        target_units_by_frame = await lock_vehicle_units_by_frame_numbers(
            self.db,
            to_frames,
            owner_user_id=self.owner_user_id,
            status="in_stock",
        )

        for item in order.items:
            if item.from_sku_id not in sku_map or item.to_sku_id not in sku_map:
                raise BadRequestError("存在已失效的 SKU，无法作废采购换货单")
            source_missing = next(
                (
                    frame
                    for frame in item.frame_numbers
                    if frame not in source_units_by_frame
                    or source_units_by_frame[frame].sku_id != item.from_sku_id
                    or source_units_by_frame[frame].source_order_id != order.source_stock_in_order_id
                ),
                None,
            )
            if source_missing:
                raise BadRequestError(f"换出车架号已有后续流转，不能作废：{source_missing}")
            target_missing = next(
                (
                    frame
                    for frame in item.to_frame_numbers
                    if frame not in target_units_by_frame
                    or target_units_by_frame[frame].sku_id != item.to_sku_id
                    or target_units_by_frame[frame].source_order_id != order.id
                ),
                None,
            )
            if target_missing:
                raise BadRequestError(f"换入车架号已有后续流转，不能作废：{target_missing}")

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
            to_sku.stock -= item.quantity
            await adjust_warehouse_stock(
                self.db,
                owner_user_id=self.owner_user_id,
                sku_id=item.to_sku_id,
                warehouse_name=order.warehouse_name,
                quantity_delta=-item.quantity,
                product_label=f"{item.to_vehicle_name}{f' · {item.to_sku_color}' if item.to_sku_color else ''}",
            )
            now = datetime.now(timezone.utc)
            for frame in item.frame_numbers:
                unit = source_units_by_frame[frame]
                unit.status = "in_stock"
                unit.voided_at = None
            for frame in item.to_frame_numbers:
                unit = target_units_by_frame[frame]
                unit.status = "voided"
                unit.voided_at = now

        order.status = "已作废"
        order.voided_at = datetime.now(timezone.utc)
        await FinanceService(self.db, self.current_user).reverse_source_records(
            related_order_type="采购换货",
            related_order_id=order.id,
            occurred_at=order.exchange_at,
            handler_name=order.handler_name,
            reason=f"采购换货单 {order.order_no} 作废",
        )
        await self.db.flush()
        out = await self.get_order(order.id)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="void",
            resource_type="purchase_exchange_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"作废采购换货单 {order.order_no}",
            detail={"before": before, "after": out.model_dump(mode="json")},
        )
        return out

    async def get_stats(self) -> PurchaseExchangeStatsOut:
        today_start, tomorrow_start = utc_day_bounds()
        month_start, next_month_start = utc_month_bounds()
        result = await self.db.execute(
            select(
                func.coalesce(func.sum(case((PurchaseExchangeOrder.status == "草稿", 1), else_=0)), 0),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    PurchaseExchangeOrder.status == "已完成",
                                    PurchaseExchangeOrder.exchange_at >= today_start,
                                    PurchaseExchangeOrder.exchange_at < tomorrow_start,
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
                                    PurchaseExchangeOrder.status == "已完成",
                                    PurchaseExchangeOrder.exchange_at >= month_start,
                                    PurchaseExchangeOrder.exchange_at < next_month_start,
                                ),
                                PurchaseExchangeOrder.total_quantity,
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
                                    PurchaseExchangeOrder.status == "已完成",
                                    PurchaseExchangeOrder.exchange_at >= month_start,
                                    PurchaseExchangeOrder.exchange_at < next_month_start,
                                ),
                                PurchaseExchangeOrder.total_difference_amount,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
            ).where(PurchaseExchangeOrder.owner_user_id == self.owner_user_id)
        )
        draft_count, today_exchange_count, month_exchange_quantity, month_difference_amount = result.one()
        return PurchaseExchangeStatsOut(
            today_exchange_count=int(today_exchange_count or 0),
            month_exchange_quantity=int(month_exchange_quantity or 0),
            draft_count=int(draft_count or 0),
            month_difference_amount=Decimal(str(month_difference_amount or 0)),
        )

    async def get_meta(self) -> PurchaseExchangeMetaOut:
        handler_result = await self.db.execute(
            select(distinct(PurchaseExchangeOrder.handler_name))
            .where(
                PurchaseExchangeOrder.owner_user_id == self.owner_user_id,
                PurchaseExchangeOrder.handler_name.is_not(None),
            )
            .order_by(PurchaseExchangeOrder.handler_name)
        )
        return PurchaseExchangeMetaOut(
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
    ) -> list[PurchaseExchangeVehicleOption]:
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
                )
            )
        result = await self.db.execute(stmt)
        return [self._build_vehicle_option(vehicle) for vehicle in result.scalars().all()]

    async def list_product_options(self, vehicle_id: uuid.UUID) -> list[PurchaseExchangeProductOption]:
        vehicle = await self._get_vehicle_or_404(vehicle_id)
        return [self._build_product_option(vehicle, sku) for sku in vehicle.skus]

    async def list_source_stock_in_orders(
        self,
        *,
        supplier_name: str | None = None,
        search: str | None = None,
        limit: int = 200,
    ) -> list[PurchaseExchangeSourceStockInOrderOut]:
        stmt = (
            select(StockInOrder)
            .where(
                StockInOrder.owner_user_id == self.owner_user_id,
                StockInOrder.status == "已入库",
            )
            .order_by(StockInOrder.inbound_at.desc(), StockInOrder.created_at.desc())
            .limit(limit)
        )
        if supplier_name and supplier_name != "全部":
            stmt = stmt.where(StockInOrder.supplier_name == supplier_name)
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    StockInOrder.order_no.ilike(like),
                    StockInOrder.supplier_name.ilike(like),
                    StockInOrder.warehouse_name.ilike(like),
                )
            )
        result = await self.db.execute(stmt)
        return [
            PurchaseExchangeSourceStockInOrderOut.model_validate(row)
            for row in result.scalars().all()
        ]

    async def get_source_stock_in_detail(self, source_order_id: uuid.UUID) -> PurchaseExchangeSourceDetailOut:
        source_order = await self._get_source_stock_in_order(source_order_id)
        units_by_sku = await self._load_source_available_units_by_sku(source_order.id)
        current_skus = await self._load_current_skus([item.sku_id for item in source_order.items])
        source_quantity_by_sku: dict[uuid.UUID, int] = {}
        first_item_by_sku: dict[uuid.UUID, StockInOrderItem] = {}
        for item in source_order.items:
            source_quantity_by_sku[item.sku_id] = source_quantity_by_sku.get(item.sku_id, 0) + item.quantity
            first_item_by_sku.setdefault(item.sku_id, item)
        items: list[PurchaseExchangeSourceItemOut] = []
        for sku_id, source_item in first_item_by_sku.items():
            available_frame_numbers = [
                unit.frame_number
                for unit in units_by_sku.get(sku_id, [])
                if unit.warehouse_name == source_order.warehouse_name
            ]
            if not self._requires_frame_tracking(source_item.vehicle_category):
                continue
            items.append(
                self._build_source_item(
                    source_item,
                    current_stock=current_skus.get(sku_id).stock if sku_id in current_skus else 0,
                    source_quantity=source_quantity_by_sku[sku_id],
                    available_quantity=len(available_frame_numbers),
                    available_frame_numbers=available_frame_numbers,
                )
            )
        return PurchaseExchangeSourceDetailOut(
            id=source_order.id,
            order_no=source_order.order_no,
            inbound_at=source_order.inbound_at,
            supplier_name=source_order.supplier_name,
            warehouse_name=source_order.warehouse_name,
            total_quantity=source_order.total_quantity,
            total_amount=source_order.total_amount,
            items=[item for item in items if item.available_quantity > 0],
        )

    async def _apply_upsert(self, order: PurchaseExchangeOrder, data: PurchaseExchangeOrderUpsert) -> None:
        exchange_at = data.exchange_at or order.exchange_at or datetime.now(timezone.utc)
        order.exchange_at = self._as_utc(exchange_at)
        order.supplier_name = self._normalize_optional_text(data.supplier_name)
        order.source_stock_in_order_id = data.source_stock_in_order_id
        order.source_stock_in_order_no = self._normalize_optional_text(data.source_stock_in_order_no)
        order.handler_name = self.current_user.real_name.strip()
        order.warehouse_name = await resolve_warehouse_name(
            self.db,
            owner_user_id=self.owner_user_id,
            requested_name=data.warehouse_name,
            existing_name=order.warehouse_name,
        )
        order.remark = self._normalize_optional_text(data.remark)
        if order.source_stock_in_order_id is not None:
            source_order = await self._get_source_stock_in_order(order.source_stock_in_order_id)
            order.source_stock_in_order_no = source_order.order_no
            order.supplier_name = source_order.supplier_name or order.supplier_name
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
            frame_numbers = self._normalize_frame_numbers(item.frame_numbers)
            to_frame_numbers = self._normalize_frame_numbers(item.to_frame_numbers)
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
                    frame_numbers=frame_numbers,
                    to_frame_numbers=to_frame_numbers,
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
        if not order.source_stock_in_order_id:
            raise BadRequestError("确认换货前必须选择来源入库单")
        if not order.supplier_name:
            raise BadRequestError("确认换货前必须填写供应商")
        if not order.handler_name:
            raise BadRequestError("确认换货前必须填写经办人")
        if not order.items:
            raise BadRequestError("确认换货前至少需要一条明细")

    async def _confirm_order(self, order: PurchaseExchangeOrder) -> None:
        self._ensure_confirmable(order)
        sku_map = await lock_owned_skus(
            self.db,
            owner_user_id=self.owner_user_id,
            sku_ids=[sku_id for item in order.items for sku_id in (item.from_sku_id, item.to_sku_id)],
        )
        from_frame_numbers = [frame_number for item in order.items for frame_number in item.frame_numbers]
        to_frame_numbers = [frame_number for item in order.items for frame_number in item.to_frame_numbers]
        duplicate_from = self._find_duplicate(from_frame_numbers)
        if duplicate_from:
            raise BadRequestError(f"换出车架号重复：{duplicate_from}")
        duplicate_to = self._find_duplicate(to_frame_numbers)
        if duplicate_to:
            raise BadRequestError(f"换入车架号重复：{duplicate_to}")
        await lock_frame_number_keys(self.db, to_frame_numbers)
        source_units_by_frame = await lock_vehicle_units_by_frame_numbers(
            self.db,
            from_frame_numbers,
            owner_user_id=self.owner_user_id,
            status="in_stock",
        )
        target_units_by_frame = await lock_vehicle_units_by_frame_numbers(
            self.db,
            to_frame_numbers,
            owner_user_id=self.owner_user_id,
        )
        for item in order.items:
            from_sku = sku_map.get(item.from_sku_id)
            to_sku = sku_map.get(item.to_sku_id)
            if from_sku is None or to_sku is None:
                raise BadRequestError("存在已失效的 SKU，无法确认换货")
            if from_sku.stock < item.quantity:
                label = f"{item.from_vehicle_name}{f' · {item.from_sku_color}' if item.from_sku_color else ''}"
                raise BadRequestError(f"{label} 当前库存不足")
            if len(item.frame_numbers) != item.quantity:
                raise BadRequestError(
                    f"{item.from_vehicle_name}{f' · {item.from_sku_color}' if item.from_sku_color else ''} 换出车架号数量必须与换货数量一致"
                )
            if len(item.to_frame_numbers) != item.quantity:
                raise BadRequestError(
                    f"{item.to_vehicle_name}{f' · {item.to_sku_color}' if item.to_sku_color else ''} 换入车架号数量必须与换货数量一致"
                )
            missing_source = next(
                (
                    frame_number
                    for frame_number in item.frame_numbers
                    if frame_number not in source_units_by_frame
                    or source_units_by_frame[frame_number].sku_id != item.from_sku_id
                    or source_units_by_frame[frame_number].warehouse_name != order.warehouse_name
                    or source_units_by_frame[frame_number].source_order_id != order.source_stock_in_order_id
                ),
                None,
            )
            if missing_source:
                raise BadRequestError(f"换出车架号不可换货：{missing_source}")
            existing_target = next(
                (frame_number for frame_number in item.to_frame_numbers if frame_number in target_units_by_frame),
                None,
            )
            if existing_target:
                raise BadRequestError(f"换入车架号已存在：{existing_target}")

        for item in order.items:
            sku_map[item.from_sku_id].stock -= item.quantity
            await adjust_warehouse_stock(
                self.db,
                owner_user_id=self.owner_user_id,
                sku_id=item.from_sku_id,
                warehouse_name=order.warehouse_name,
                quantity_delta=-item.quantity,
                product_label=f"{item.from_vehicle_name}{f' · {item.from_sku_color}' if item.from_sku_color else ''}",
            )
            sku_map[item.to_sku_id].stock += item.quantity
            await adjust_warehouse_stock(
                self.db,
                owner_user_id=self.owner_user_id,
                sku_id=item.to_sku_id,
                warehouse_name=order.warehouse_name,
                quantity_delta=item.quantity,
                product_label=f"{item.to_vehicle_name}{f' · {item.to_sku_color}' if item.to_sku_color else ''}",
            )
            now = datetime.now(timezone.utc)
            for frame_number in item.frame_numbers:
                source_unit = source_units_by_frame[frame_number]
                source_unit.status = "voided"
                source_unit.voided_at = now
            for frame_number in item.to_frame_numbers:
                self.db.add(
                    VehicleUnit(
                        frame_number=frame_number,
                        vehicle_id=item.to_vehicle_id,
                        sku_id=item.to_sku_id,
                        order_id=None,
                        order_no=order.order_no,
                        source_order_type="purchase_exchange",
                        source_order_id=order.id,
                        source_order_no=order.order_no,
                        vehicle_name=item.to_vehicle_name,
                        sku_color=item.to_sku_color,
                        supplier_name=order.supplier_name,
                        handler_name=order.handler_name,
                        warehouse_name=order.warehouse_name,
                        inbound_at=order.exchange_at,
                        status="in_stock",
                        voided_at=None,
                    )
                )

        order.status = "已完成"
        order.confirmed_at = datetime.now(timezone.utc)
        order.voided_at = None
        await self._create_difference_financial_record(order)

    async def _create_difference_financial_record(self, order: PurchaseExchangeOrder) -> None:
        difference_amount = Decimal(str(order.total_difference_amount or 0))
        reference_amount = abs(difference_amount)
        if reference_amount <= 0:
            return
        is_payable = difference_amount > 0
        finance_record = FinancialRecord(
            owner_user_id=self.owner_user_id,
            record_no=await self._generate_financial_record_no(),
            entry_type="支出" if is_payable else "收入",
            category="进货付款" if is_payable else "其他收入",
            amount=Decimal("0"),
            reference_amount=reference_amount,
            occurred_at=order.exchange_at,
            counterparty_id=await self._resolve_counterparty_id(order.supplier_name),
            counterparty_name=order.supplier_name,
            handler_name=order.handler_name,
            payment_method=None,
            status="未结清",
            related_order_type="采购换货",
            related_order_id=order.id,
            related_order_no=order.order_no,
            remark=f"采购换货 {order.order_no} 自动生成补退差额",
        )
        self.db.add(finance_record)

    async def _resolve_counterparty_id(self, supplier_name: str | None) -> uuid.UUID | None:
        if not supplier_name:
            return None
        result = await self.db.execute(
            select(Counterparty).where(
                Counterparty.owner_user_id == self.owner_user_id,
                Counterparty.name == supplier_name,
            )
        )
        counterparty = result.scalar_one_or_none()
        return counterparty.id if counterparty is not None else None

    async def _get_source_stock_in_order(self, order_id: uuid.UUID) -> StockInOrder:
        result = await self.db.execute(
            select(StockInOrder)
            .options(selectinload(StockInOrder.items))
            .where(
                StockInOrder.id == order_id,
                StockInOrder.owner_user_id == self.owner_user_id,
            )
        )
        order = result.scalar_one_or_none()
        if order is None or order.status != "已入库":
            raise BadRequestError("来源入库单不存在或未确认")
        return order

    async def _load_source_available_units_by_sku(self, source_order_id: uuid.UUID) -> dict[uuid.UUID, list[VehicleUnit]]:
        result = await self.db.execute(
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.source_order_id == source_order_id,
                VehicleUnit.status == "in_stock",
            )
            .order_by(VehicleUnit.inbound_at.asc(), VehicleUnit.frame_number.asc())
        )
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for unit in result.scalars().all():
            grouped.setdefault(unit.sku_id, []).append(unit)
        return grouped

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

    @staticmethod
    def _requires_frame_tracking(vehicle_category: str | None) -> bool:
        return vehicle_category in {"两轮车", "三轮车"}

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
    ) -> PurchaseExchangeOrder:
        stmt = (
            select(PurchaseExchangeOrder)
            .options(selectinload(PurchaseExchangeOrder.items))
            .where(PurchaseExchangeOrder.id == order_id, PurchaseExchangeOrder.owner_user_id == self.owner_user_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        order = result.scalar_one_or_none()
        if not order:
            raise NotFoundError("采购换货单")
        return order

    async def _generate_order_no(self) -> str:
        prefix = f"CGHH{datetime.now(timezone.utc):%Y%m%d}"
        return await next_prefixed_number(
            self.db,
            namespace="purchase_exchange_order",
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
            if re.fullmatch(r"[A-Z0-9]+", stripped) is None:
                raise BadRequestError(f"车架号只能包含英文字母和数字：{stripped}")
            if stripped in seen:
                raise BadRequestError(f"车架号重复：{stripped}")
            seen.add(stripped)
            normalized.append(stripped)
        return normalized

    @staticmethod
    def _find_duplicate(values: list[str]) -> str | None:
        seen: set[str] = set()
        for value in values:
            if value in seen:
                return value
            seen.add(value)
        return None

    @staticmethod
    def _build_vehicle_option(vehicle: Vehicle) -> PurchaseExchangeVehicleOption:
        return PurchaseExchangeVehicleOption(
            vehicle_id=vehicle.id,
            label=vehicle.model_name,
            brand=vehicle.brand,
            model_name=vehicle.model_name,
        )

    @staticmethod
    def _build_product_option(vehicle: Vehicle, sku: VehicleSKU) -> PurchaseExchangeProductOption:
        return PurchaseExchangeProductOption(
            sku_id=sku.id,
            vehicle_id=vehicle.id,
            label=f"{vehicle.model_name}{f' · {sku.color}' if sku.color else ''}",
            brand=vehicle.brand,
            model_name=vehicle.model_name,
            color=sku.color,
            current_stock=sku.stock,
        )

    @staticmethod
    def _build_source_item(
        item: StockInOrderItem,
        *,
        current_stock: int,
        source_quantity: int,
        available_quantity: int,
        available_frame_numbers: list[str],
    ) -> PurchaseExchangeSourceItemOut:
        return PurchaseExchangeSourceItemOut(
            sku_id=item.sku_id,
            vehicle_id=item.vehicle_id,
            label=f"{item.vehicle_name}{f' · {item.sku_color}' if item.sku_color else ''}",
            brand=item.brand,
            model_name=item.vehicle_name,
            color=item.sku_color,
            current_stock=current_stock,
            source_quantity=source_quantity,
            available_quantity=available_quantity,
            unit_cost=item.unit_cost,
            available_frame_numbers=available_frame_numbers,
        )

    @staticmethod
    def _as_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
