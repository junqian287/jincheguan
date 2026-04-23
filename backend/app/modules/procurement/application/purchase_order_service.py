import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import and_, case, delete, distinct, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.shared.web.exceptions import BadRequestError, NotFoundError
from app.modules.partners.domain.counterparty import Counterparty
from app.modules.finance.domain.finance import FinancialRecord
from app.modules.procurement.domain.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.modules.identity.domain.user import User
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.procurement.contracts.purchase_order import (
    PurchaseOrderDetailOut,
    PurchaseOrderItemInput,
    PurchaseOrderListResponse,
    PurchaseOrderMetaOut,
    PurchaseOrderProductOption,
    PurchaseOrderStatsOut,
    PurchaseOrderSummaryOut,
    PurchaseOrderUpsert,
    PurchaseOrderVehicleOption,
)
from app.shared.db.query_utils import (
    count_rows,
    next_prefixed_number,
    paginate_scalars,
    utc_day_bounds,
    utc_month_bounds,
)
from app.modules.audit.application.audit_log_service import log_audit_event
from app.modules.partners.application.query_helpers import list_counterparty_names_by_roles
from app.shared.idempotency.service import execute_idempotent_request


class PurchaseOrderService:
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
    ) -> PurchaseOrderListResponse:
        base_stmt = (
            select(PurchaseOrder)
            .where(PurchaseOrder.owner_user_id == self.owner_user_id)
            .order_by(PurchaseOrder.ordered_at.desc(), PurchaseOrder.created_at.desc())
        )
        if status and status != "全部":
            base_stmt = base_stmt.where(PurchaseOrder.status == status)
        if supplier_name and supplier_name != "全部":
            base_stmt = base_stmt.where(PurchaseOrder.supplier_name == supplier_name)
        if search:
            like = f"%{search.strip()}%"
            base_stmt = base_stmt.where(
                or_(
                    PurchaseOrder.order_no.ilike(like),
                    PurchaseOrder.supplier_name.ilike(like),
                )
            )
        if start_date:
            base_stmt = base_stmt.where(PurchaseOrder.ordered_at >= start_date)
        if end_date:
            base_stmt = base_stmt.where(PurchaseOrder.ordered_at <= end_date)

        total = await count_rows(self.db, base_stmt)
        items = await paginate_scalars(
            self.db,
            base_stmt.options(selectinload(PurchaseOrder.items)),
            skip=skip,
            limit=limit,
        )
        return PurchaseOrderListResponse(
            total=total,
            items=[PurchaseOrderSummaryOut.model_validate(item) for item in items],
        )

    async def get_order(self, order_id: uuid.UUID) -> PurchaseOrderDetailOut:
        return PurchaseOrderDetailOut.model_validate(await self._get_order_or_404(order_id))

    async def create_draft(self, data: PurchaseOrderUpsert) -> PurchaseOrderDetailOut:
        order = PurchaseOrder(order_no=await self._generate_order_no(), owner_user_id=self.owner_user_id)
        self.db.add(order)
        await self.db.flush()
        await self._apply_upsert(order, data)
        await self.db.flush()
        out = PurchaseOrderDetailOut.model_validate(await self._get_order_or_404(order.id))
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create_draft",
            resource_type="purchase_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"创建采购草稿 {order.order_no}",
            detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
        )
        return out

    async def update_draft(self, order_id: uuid.UUID, data: PurchaseOrderUpsert) -> PurchaseOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        before = PurchaseOrderDetailOut.model_validate(order).model_dump(mode="json")
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以编辑")
        await self._apply_upsert(order, data)
        await self.db.flush()
        out = PurchaseOrderDetailOut.model_validate(await self._get_order_or_404(order.id))
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update_draft",
            resource_type="purchase_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"更新采购草稿 {order.order_no}",
            detail={
                "changes": data.model_dump(mode="json"),
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def confirm_new(
        self,
        data: PurchaseOrderUpsert,
        *,
        idempotency_key: str | None = None,
    ) -> PurchaseOrderDetailOut:
        async def action() -> PurchaseOrderDetailOut:
            order = PurchaseOrder(order_no=await self._generate_order_no(), owner_user_id=self.owner_user_id)
            self.db.add(order)
            await self.db.flush()
            await self._apply_upsert(order, data)
            await self._confirm_order(order)
            await self.db.flush()
            out = PurchaseOrderDetailOut.model_validate(await self._get_order_or_404(order.id))
            await log_audit_event(
                self.db,
                current_user=self.current_user,
                action="confirm",
                resource_type="purchase_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.supplier_name,
                summary=f"确认采购单 {order.order_no}",
                detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
            )
            return out

        return await execute_idempotent_request(
            self.db,
            owner_user_id=self.owner_user_id,
            operation="purchase-order:confirm-new",
            idempotency_key=idempotency_key,
            request_payload=data,
            execute=action,
            load_existing=self.get_order,
        )

    async def confirm_existing(
        self,
        order_id: uuid.UUID,
        data: PurchaseOrderUpsert | None = None,
        *,
        idempotency_key: str | None = None,
    ) -> PurchaseOrderDetailOut:
        async def action() -> PurchaseOrderDetailOut:
            order = await self._get_order_or_404(order_id, for_update=True)
            before = PurchaseOrderDetailOut.model_validate(order).model_dump(mode="json")
            if order.status != "草稿":
                raise BadRequestError("只有草稿单可以确认下单")
            if data is not None:
                await self._apply_upsert(order, data)
            self._ensure_confirmable(order)
            await self._confirm_order(order)
            await self.db.flush()
            out = PurchaseOrderDetailOut.model_validate(await self._get_order_or_404(order.id))
            await log_audit_event(
                self.db,
                current_user=self.current_user,
                action="confirm",
                resource_type="purchase_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.supplier_name,
                summary=f"确认采购单 {order.order_no}",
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
            operation=f"purchase-order:confirm-existing:{order_id}",
            idempotency_key=idempotency_key,
            request_payload=data,
            execute=action,
            load_existing=self.get_order,
        )

    async def delete_draft(self, order_id: uuid.UUID) -> None:
        order = await self._get_order_or_404(order_id, for_update=True)
        if order.status != "草稿":
            raise BadRequestError("只有草稿单可以删除")
        snapshot = PurchaseOrderDetailOut.model_validate(order).model_dump(mode="json")
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="delete_draft",
            resource_type="purchase_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"删除采购草稿 {order.order_no}",
            detail={"before": snapshot},
        )
        await self.db.delete(order)
        await self.db.flush()

    async def void_order(self, order_id: uuid.UUID) -> PurchaseOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        if order.status == "已作废":
            raise BadRequestError("该采购下单已作废")
        if order.status == "已入库":
            raise BadRequestError("该采购下单已标记入库，不能直接作废")

        if order.status == "草稿":
            order.status = "已作废"
            order.voided_at = datetime.now(timezone.utc)
            await self.db.flush()
            out = PurchaseOrderDetailOut.model_validate(await self._get_order_or_404(order.id))
            await log_audit_event(
                self.db,
                current_user=self.current_user,
                action="void",
                resource_type="purchase_order",
                resource_id=order.id,
                resource_no=order.order_no,
                resource_name=order.supplier_name,
                summary=f"作废采购单 {order.order_no}",
                detail={"result": out.model_dump(mode="json")},
            )
            return out

        finance_rows = await self._load_related_finance_records(order.id)
        paid_row = next(
            (
                item
                for item in finance_rows
                if item.status == "已结清" or item.payment_method is not None
            ),
            None,
        )
        if paid_row is not None:
            raise BadRequestError("该采购下单已登记付款，不能直接作废")

        for item in finance_rows:
            await self.db.delete(item)

        order.status = "已作废"
        order.voided_at = datetime.now(timezone.utc)
        await self.db.flush()
        out = PurchaseOrderDetailOut.model_validate(await self._get_order_or_404(order.id))
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="void",
            resource_type="purchase_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"作废采购单 {order.order_no}",
            detail={"result": out.model_dump(mode="json")},
        )
        return out

    async def mark_inbound(self, order_id: uuid.UUID) -> PurchaseOrderDetailOut:
        order = await self._get_order_or_404(order_id, for_update=True)
        if order.status == "已入库":
            raise BadRequestError("该采购下单已标记入库")
        if order.status != "已下单":
            raise BadRequestError("只有已下单的采购单可以标记为已入库")

        order.status = "已入库"
        order.inbound_at = datetime.now(timezone.utc)
        await self.db.flush()
        out = PurchaseOrderDetailOut.model_validate(await self._get_order_or_404(order.id))
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="mark_inbound",
            resource_type="purchase_order",
            resource_id=order.id,
            resource_no=order.order_no,
            resource_name=order.supplier_name,
            summary=f"标记采购单已入库 {order.order_no}",
            detail={"result": out.model_dump(mode="json")},
        )
        return out

    async def get_stats(self) -> PurchaseOrderStatsOut:
        today_start, tomorrow_start = utc_day_bounds()
        month_start, next_month_start = utc_month_bounds()
        confirmed_statuses = ("已下单", "已入库")
        result = await self.db.execute(
            select(
                func.coalesce(func.sum(case((PurchaseOrder.status == "草稿", 1), else_=0)), 0),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    PurchaseOrder.status.in_(confirmed_statuses),
                                    PurchaseOrder.ordered_at >= today_start,
                                    PurchaseOrder.ordered_at < tomorrow_start,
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
                                    PurchaseOrder.status.in_(confirmed_statuses),
                                    PurchaseOrder.ordered_at >= month_start,
                                    PurchaseOrder.ordered_at < next_month_start,
                                ),
                                PurchaseOrder.total_quantity,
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
                                    PurchaseOrder.status.in_(confirmed_statuses),
                                    PurchaseOrder.ordered_at >= month_start,
                                    PurchaseOrder.ordered_at < next_month_start,
                                ),
                                PurchaseOrder.total_amount,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
            ).where(PurchaseOrder.owner_user_id == self.owner_user_id)
        )
        draft_count, today_order_count, month_order_quantity, month_order_amount = result.one()

        return PurchaseOrderStatsOut(
            today_order_count=int(today_order_count or 0),
            month_order_quantity=int(month_order_quantity or 0),
            draft_count=int(draft_count or 0),
            month_order_amount=Decimal(str(month_order_amount or 0)),
        )

    async def get_meta(self) -> PurchaseOrderMetaOut:
        handler_result = await self.db.execute(
            select(distinct(PurchaseOrder.handler_name))
            .where(
                PurchaseOrder.owner_user_id == self.owner_user_id,
                PurchaseOrder.handler_name.is_not(None),
            )
            .order_by(PurchaseOrder.handler_name)
        )
        return PurchaseOrderMetaOut(
            suppliers=await list_counterparty_names_by_roles(
                self.db,
                owner_user_id=self.owner_user_id,
                roles=["供应商"],
            ),
            handlers=[row for row in handler_result.scalars().all() if row],
            product_options=[],
        )

    async def list_vehicle_options(
        self,
        *,
        search: str | None = None,
        limit: int = 300,
    ) -> list[PurchaseOrderVehicleOption]:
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

    async def list_product_options(self, vehicle_id: uuid.UUID) -> list[PurchaseOrderProductOption]:
        vehicle = await self._get_vehicle_or_404(vehicle_id)
        return [self._build_product_option(vehicle, sku) for sku in vehicle.skus]

    async def _apply_upsert(self, order: PurchaseOrder, data: PurchaseOrderUpsert) -> None:
        ordered_at = data.ordered_at or order.ordered_at or datetime.now(timezone.utc)
        order.ordered_at = self._as_utc(ordered_at)
        order.supplier_name = self._normalize_optional_text(data.supplier_name)
        order.handler_name = self.current_user.real_name.strip()
        order.remark = self._normalize_optional_text(data.remark)
        order.manual_total_amount = data.total_amount
        await self._replace_items(order, data.items)
        self._refresh_order_totals(order)

    async def _replace_items(self, order: PurchaseOrder, items: list[PurchaseOrderItemInput]) -> None:
        if order.id is not None:
            await self.db.execute(delete(PurchaseOrderItem).where(PurchaseOrderItem.order_id == order.id))
            await self.db.flush()

        set_committed_value(order, "items", [])
        if not items:
            return

        product_map = await self._load_product_snapshot_map([item.sku_id for item in items])
        for index, item in enumerate(items):
            product = product_map.get(item.sku_id)
            if product is None:
                raise BadRequestError("存在无效的 SKU，无法保存采购下单")

            unit_cost = Decimal(str(item.unit_cost or product["default_unit_cost"] or 0))
            line_total = Decimal(str(item.line_total)) if item.line_total is not None else unit_cost * item.quantity
            order.items.append(
                PurchaseOrderItem(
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
                    remark=self._normalize_optional_text(item.remark),
                    sort_order=index,
                )
            )

    def _refresh_order_totals(self, order: PurchaseOrder) -> None:
        order.total_vehicle_types = len({item.vehicle_id for item in order.items})
        order.total_quantity = sum(item.quantity for item in order.items)
        computed_total = sum((Decimal(str(item.line_total)) for item in order.items), start=Decimal("0"))
        order.total_amount = (
            Decimal(str(order.manual_total_amount))
            if order.manual_total_amount is not None
            else computed_total
        )

    def _ensure_confirmable(self, order: PurchaseOrder) -> None:
        if not order.supplier_name:
            raise BadRequestError("确认下单前必须填写供应商")
        if not order.handler_name:
            raise BadRequestError("确认下单前必须填写经办人")
        if not order.items:
            raise BadRequestError("确认下单前至少需要一条明细")

    async def _confirm_order(self, order: PurchaseOrder) -> None:
        self._ensure_confirmable(order)
        order.status = "已下单"
        order.confirmed_at = datetime.now(timezone.utc)
        order.inbound_at = None
        order.voided_at = None
        await self._create_payable_record(order)

    async def _create_payable_record(self, order: PurchaseOrder) -> None:
        counterparty_id = await self._resolve_counterparty_id(order.supplier_name)
        finance_record = FinancialRecord(
            owner_user_id=self.owner_user_id,
            record_no=await self._generate_financial_record_no(),
            entry_type="支出",
            category="进货付款",
            amount=order.total_amount,
            reference_amount=order.total_amount,
            occurred_at=order.ordered_at,
            counterparty_id=counterparty_id,
            counterparty_name=order.supplier_name,
            handler_name=order.handler_name,
            payment_method=None,
            status="未结清",
            related_order_type="采购下单",
            related_order_id=order.id,
            related_order_no=order.order_no,
            remark=f"采购下单 {order.order_no} 自动生成应付",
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

    async def _load_related_finance_records(self, order_id: uuid.UUID) -> list[FinancialRecord]:
        result = await self.db.execute(
            select(FinancialRecord).where(
                FinancialRecord.owner_user_id == self.owner_user_id,
                FinancialRecord.related_order_type == "采购下单",
                FinancialRecord.related_order_id == order_id,
            )
        )
        return list(result.scalars().all())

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
    ) -> PurchaseOrder:
        stmt = (
            select(PurchaseOrder)
            .options(selectinload(PurchaseOrder.items))
            .where(PurchaseOrder.id == order_id, PurchaseOrder.owner_user_id == self.owner_user_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        order = result.scalar_one_or_none()
        if order is None:
            raise NotFoundError("采购下单")
        return order

    async def _generate_order_no(self) -> str:
        prefix = f"CGXD{datetime.now(timezone.utc):%Y%m%d}"
        return await next_prefixed_number(
            self.db,
            namespace="purchase_order",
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
    def _build_vehicle_option(vehicle: Vehicle) -> PurchaseOrderVehicleOption:
        return PurchaseOrderVehicleOption(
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
    def _build_product_option(vehicle: Vehicle, sku: VehicleSKU) -> PurchaseOrderProductOption:
        label = vehicle.model_name
        if sku.color:
            label = f"{label} · {sku.color}"
        return PurchaseOrderProductOption(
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
