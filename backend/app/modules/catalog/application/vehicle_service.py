import uuid
from datetime import datetime, timezone
from typing import Literal

from sqlalchemy import and_, case, func, inspect, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.shared.web.exceptions import BadRequestError, NotFoundError
from app.modules.procurement.domain.stock_in import StockInOrderItem, VehicleUnit
from app.modules.identity.domain.user import User
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU, VehicleTypeOrder
from app.modules.catalog.application.brand_service import BrandService
from app.modules.catalog.application.color_group_service import ColorGroupService
from app.modules.catalog.contracts.color_group import ColorGroupUpsert
from app.modules.catalog.contracts.vehicle import (
    VEHICLE_TYPE_OPTIONS,
    StockStatsOut,
    VehicleCreate,
    VehicleListResponse,
    VehicleOut,
    VehicleSkuStocktakeInput,
    VehicleUnitLookupOut,
    VehicleUnitRecordOut,
    VehicleUnitTransferInput,
    VehicleUnitsOut,
    VehicleTypeOrderItem,
    VehicleTypeOrderUpdateItem,
    VehicleUpdate,
)
from app.modules.admin.application.company_settings_service import CompanySettingsService
from app.modules.audit.application.audit_log_service import log_audit_event
from app.shared.db.query_utils import count_rows, paginate_scalars
from app.shared.storage.service import storage_service
from app.modules.inventory.application.stock_balance_service import (
    adjust_warehouse_stock,
    get_sku_stock_consistency,
)
from app.modules.inventory.application.warehouse_service import resolve_warehouse_name
from app.modules.inventory.domain.warehouse import WarehouseStockBalance

StatusFilter = Literal["全部", "在售", "停售"]
ProductTypeFilter = Literal["全部", "整车", "电池", "配件"]


class VehicleService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    @staticmethod
    def _normalize_model_name_key(value: str | None) -> str:
        return " ".join((value or "").strip().split()).casefold()

    @staticmethod
    def _ensure_unique_sku_colors(skus: list) -> None:
        seen: dict[str, str] = {}
        for sku in skus:
            color = ColorGroupService.normalize_color_name(getattr(sku, "color", None)) or ""
            if not color:
                continue
            key = color.casefold()
            if key in seen:
                raise BadRequestError(f"颜色重复：{color}")
            seen[key] = color

    async def list_vehicles(
        self,
        brand: str | None = None,
        product_type: ProductTypeFilter = "整车",
        status: StatusFilter = "全部",
        vehicle_category: str | None = None,
        vehicle_type: str | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 100,
        stock_risk: Literal["low_stock", "out_of_stock"] | None = None,
    ) -> VehicleListResponse:
        base_stmt = select(Vehicle.id).where(Vehicle.owner_user_id == self.owner_user_id)

        if stock_risk is not None:
            stock_totals = (
                select(
                    VehicleSKU.vehicle_id.label("vehicle_id"),
                    func.coalesce(func.sum(VehicleSKU.stock), 0).label("total_stock"),
                )
                .group_by(VehicleSKU.vehicle_id)
                .subquery()
            )
            total_stock = func.coalesce(stock_totals.c.total_stock, 0)
            base_stmt = base_stmt.outerjoin(
                stock_totals, stock_totals.c.vehicle_id == Vehicle.id
            )
            if stock_risk == "out_of_stock":
                base_stmt = base_stmt.where(total_stock == 0)
            else:
                base_stmt = base_stmt.where(
                    total_stock > 0,
                    total_stock <= Vehicle.stock_warning,
                )

        if brand and brand != "全部":
            base_stmt = base_stmt.where(Vehicle.brand == brand)
        if product_type != "全部":
            base_stmt = base_stmt.where(Vehicle.product_type == product_type)
        if status != "全部":
            base_stmt = base_stmt.where(Vehicle.status == status)
        if vehicle_category and vehicle_category != "全部":
            base_stmt = base_stmt.where(Vehicle.vehicle_category == vehicle_category)
        if vehicle_type and vehicle_type != "全部":
            base_stmt = base_stmt.where(Vehicle.vehicle_type == vehicle_type)
        if search and search.strip():
            keyword = f"%{search.strip()}%"
            base_stmt = base_stmt.where(
                or_(
                    Vehicle.model_name.ilike(keyword),
                    Vehicle.battery_spec.ilike(keyword),
                    Vehicle.compatible_model.ilike(keyword),
                )
            )
        base_stmt = base_stmt.order_by(Vehicle.created_at.desc(), Vehicle.id.desc())
        total = await count_rows(self.db, base_stmt)
        vehicle_ids = await paginate_scalars(self.db, base_stmt, skip=skip, limit=limit)
        if not vehicle_ids:
            return VehicleListResponse(total=total, items=[])

        result = await self.db.execute(
            select(Vehicle)
            .options(selectinload(Vehicle.skus))
            .where(Vehicle.id.in_(vehicle_ids))
        )
        vehicles = {vehicle.id: vehicle for vehicle in result.scalars().all()}
        items = [vehicles[vehicle_id] for vehicle_id in vehicle_ids if vehicle_id in vehicles]
        warehouse_stocks = await self._load_warehouse_stocks(vehicle_ids)

        return VehicleListResponse(
            total=total,
            items=[
                self._serialize_vehicle(
                    vehicle,
                    warehouse_stocks=warehouse_stocks.get(vehicle.id, []),
                )
                for vehicle in items
            ],
        )

    async def get_vehicle(self, vehicle_id: uuid.UUID) -> VehicleOut:
        vehicle = await self._get_or_404(vehicle_id)
        return self._serialize_vehicle(vehicle)

    async def get_vehicle_unit_by_frame_number(self, frame_number: str) -> VehicleUnitLookupOut:
        normalized_frame_number = self._normalize_required_text(frame_number, "车架号").upper()
        if not await self._has_stock_in_order_items_table():
            raise NotFoundError("车辆台账")

        result = await self.db.execute(
            select(VehicleUnit, Vehicle)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.frame_number == normalized_frame_number,
            )
            .limit(1)
        )
        row = result.first()
        if row is None:
            raise NotFoundError("车辆台账")

        unit, vehicle = row
        return VehicleUnitLookupOut(
            frame_number=unit.frame_number,
            sku_id=unit.sku_id,
            sku_color=unit.sku_color,
            order_id=unit.order_id,
            order_no=unit.order_no,
            source_order_type=unit.source_order_type,
            source_order_id=unit.source_order_id,
            source_order_no=unit.source_order_no,
            inbound_at=unit.inbound_at,
            supplier_name=unit.supplier_name,
            handler_name=unit.handler_name,
            warehouse_name=unit.warehouse_name,
            status=unit.status,
            outbound_order_id=unit.outbound_order_id,
            outbound_order_no=unit.outbound_order_no,
            outbound_type=unit.outbound_type,
            customer_name=unit.customer_name,
            outbound_at=unit.outbound_at,
            vehicle_id=vehicle.id,
            vehicle_name=unit.vehicle_name or vehicle.model_name,
            brand=vehicle.brand,
            product_type=vehicle.product_type,
            vehicle_category=vehicle.vehicle_category,
            vehicle_type=vehicle.vehicle_type,
            battery_spec=vehicle.battery_spec,
            needs_plate=unit.needs_plate,
            needs_inspection=unit.needs_inspection,
            inspection_status=unit.inspection_status,
            plate_status=unit.plate_status,
            plate_number=unit.plate_number,
        )

    async def get_vehicle_units(self, vehicle_id: uuid.UUID) -> VehicleUnitsOut:
        vehicle = await self._get_or_404(vehicle_id)
        if vehicle.product_type != "整车":
            raise BadRequestError("仅整车支持车架号台账")
        current_stock = sum(sku.stock for sku in vehicle.skus)

        if not await self._has_stock_in_order_items_table():
            return VehicleUnitsOut(
                vehicle_id=vehicle.id,
                vehicle_name=vehicle.model_name,
                tracked_count=0,
                untracked_count=current_stock,
                current_stock=current_stock,
                stock_consistency_status="legacy_untracked" if current_stock > 0 else "ok",
                stock_consistency_note=(
                    "当前库存来自 SKU 直接库存，尚未建立车架号台账。"
                    if current_stock > 0
                    else None
                ),
                items=[],
            )

        result = await self.db.execute(
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.vehicle_id == vehicle_id,
                VehicleUnit.status == "in_stock",
            )
            .order_by(VehicleUnit.inbound_at.desc(), VehicleUnit.frame_number.asc())
        )
        rows = list(result.scalars().all())

        items: list[VehicleUnitRecordOut] = []
        tracked_count = len(rows)

        for row in rows:
            items.append(
                VehicleUnitRecordOut(
                    frame_number=row.frame_number,
                    sku_id=row.sku_id,
                    sku_color=row.sku_color,
                    order_id=row.order_id,
                    order_no=row.order_no,
                    source_order_type=row.source_order_type,
                    source_order_id=row.source_order_id,
                    source_order_no=row.source_order_no,
                    inbound_at=row.inbound_at,
                    supplier_name=row.supplier_name,
                    handler_name=row.handler_name,
                    warehouse_name=row.warehouse_name,
                    status=row.status,
                    outbound_order_id=row.outbound_order_id,
                    outbound_order_no=row.outbound_order_no,
                    outbound_type=row.outbound_type,
                    customer_name=row.customer_name,
                    outbound_at=row.outbound_at,
                )
            )

        untracked_count = max(current_stock - tracked_count, 0)
        stock_consistency_status = "ok"
        stock_consistency_note = None
        consistencies = [
            await get_sku_stock_consistency(
                self.db,
                owner_user_id=self.owner_user_id,
                sku_id=sku.id,
            )
            for sku in vehicle.skus
        ]
        if any(item.status == "warehouse_mismatch" for item in consistencies):
            stock_consistency_status = "warehouse_mismatch"
            stock_consistency_note = "SKU 总库存与仓库库存合计不一致，请先进行库存对账。"
        elif untracked_count > 0:
            stock_consistency_status = "legacy_untracked"
            stock_consistency_note = (
                f"当前库存中有 {untracked_count} 台未录入车架号的历史库存。"
                " 这些数量会计入当前库存，但无法展开到具体车辆。"
            )

        return VehicleUnitsOut(
            vehicle_id=vehicle.id,
            vehicle_name=vehicle.model_name,
            tracked_count=tracked_count,
            untracked_count=untracked_count,
            current_stock=current_stock,
            stock_consistency_status=stock_consistency_status,
            stock_consistency_note=stock_consistency_note,
            items=items,
        )

    async def transfer_vehicle_units(
        self,
        vehicle_id: uuid.UUID,
        data: VehicleUnitTransferInput,
    ) -> VehicleUnitsOut:
        vehicle = await self._get_or_404(vehicle_id)
        if vehicle.product_type != "整车":
            raise BadRequestError("仅整车支持车架号调拨")
        if not await self._has_stock_in_order_items_table():
            raise BadRequestError("当前库存尚未建立车架号台账，暂不支持车架号调拨")

        frame_numbers = self._normalize_frame_numbers(data.frame_numbers)
        if not frame_numbers:
            raise BadRequestError("请至少选择一台车辆进行调拨")

        target_warehouse_name = await resolve_warehouse_name(
            self.db,
            owner_user_id=self.owner_user_id,
            requested_name=data.target_warehouse_name,
        )

        result = await self.db.execute(
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.vehicle_id == vehicle_id,
                VehicleUnit.frame_number.in_(frame_numbers),
                VehicleUnit.status == "in_stock",
            )
        )
        rows = list(result.scalars().all())
        row_map = {row.frame_number: row for row in rows}
        invalid_frame = next((frame for frame in frame_numbers if frame not in row_map), None)
        if invalid_frame:
            raise BadRequestError(f"存在不可调拨的在库车辆：{invalid_frame}")

        same_warehouse_frame = next(
            (row.frame_number for row in rows if row.warehouse_name == target_warehouse_name),
            None,
        )
        if same_warehouse_frame:
            raise BadRequestError(f"所选车辆已在目标仓库：{same_warehouse_frame}")

        source_warehouses = sorted({row.warehouse_name for row in rows if row.warehouse_name})
        for row in rows:
            source_warehouse_name = row.warehouse_name
            if source_warehouse_name == target_warehouse_name:
                continue
            await adjust_warehouse_stock(
                self.db,
                owner_user_id=self.owner_user_id,
                sku_id=row.sku_id,
                warehouse_name=source_warehouse_name,
                quantity_delta=-1,
                product_label=vehicle.model_name,
            )
            await adjust_warehouse_stock(
                self.db,
                owner_user_id=self.owner_user_id,
                sku_id=row.sku_id,
                warehouse_name=target_warehouse_name,
                quantity_delta=1,
                product_label=vehicle.model_name,
            )
        for row in rows:
            row.warehouse_name = target_warehouse_name
            row.updated_at = datetime.now(timezone.utc)

        await self.db.flush()
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="transfer",
            resource_type="vehicle_unit",
            resource_name=str(vehicle_id),
            summary=f"调拨 {len(rows)} 台库存到 {target_warehouse_name}",
            detail={
                "vehicle_id": str(vehicle_id),
                "frame_numbers": frame_numbers,
                "source_warehouses": source_warehouses,
                "target_warehouse_name": target_warehouse_name,
                "remark": self._normalize_optional_text(data.remark),
            },
        )
        return await self.get_vehicle_units(vehicle_id)

    async def stocktake_vehicle_sku(
        self,
        vehicle_id: uuid.UUID,
        data: VehicleSkuStocktakeInput,
    ) -> VehicleUnitsOut:
        vehicle = await self._get_or_404(vehicle_id)
        if vehicle.product_type != "整车":
            raise BadRequestError("仅整车支持按车架号盘点")
        sku = next((item for item in vehicle.skus if item.id == data.sku_id), None)
        if sku is None:
            raise BadRequestError("所选颜色款式不存在")

        current_quantity = int(sku.stock or 0)
        actual_quantity = int(data.actual_quantity)
        if current_quantity == actual_quantity:
            raise BadRequestError("盘点后库存与系统库存一致，无需调整")

        selected_frame_numbers = self._normalize_frame_numbers(data.frame_numbers)
        tracked_units: list[VehicleUnit] = []
        if await self._has_stock_in_order_items_table():
            result = await self.db.execute(
                select(VehicleUnit)
                .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
                .where(
                    Vehicle.owner_user_id == self.owner_user_id,
                    VehicleUnit.vehicle_id == vehicle_id,
                    VehicleUnit.sku_id == data.sku_id,
                    VehicleUnit.status == "in_stock",
                )
                .order_by(VehicleUnit.inbound_at.asc(), VehicleUnit.frame_number.asc())
            )
            tracked_units = list(result.scalars().all())

        tracked_count = len(tracked_units)
        untracked_count = max(current_quantity - tracked_count, 0)
        adjustment = actual_quantity - current_quantity
        stocktake_warehouse_name = await resolve_warehouse_name(
            self.db,
            owner_user_id=self.owner_user_id,
            requested_name=data.warehouse_name,
        )

        removed_frame_numbers: list[str] = []
        if adjustment < 0:
            shortage = abs(adjustment)
            required_tracked_removals = max(shortage - untracked_count, 0)
            if len(selected_frame_numbers) != required_tracked_removals:
                raise BadRequestError(
                    f"本次盘亏需先冲减 {min(shortage, untracked_count)} 台未录车架号库存，"
                    f"并选择 {required_tracked_removals} 台已录车架号车辆"
                )

            tracked_map = {row.frame_number: row for row in tracked_units}
            invalid_frame = next(
                (frame_number for frame_number in selected_frame_numbers if frame_number not in tracked_map),
                None,
            )
            if invalid_frame:
                raise BadRequestError(f"所选车架号不在当前在库记录中：{invalid_frame}")

            now = datetime.now(timezone.utc)
            for frame_number in selected_frame_numbers:
                row = tracked_map[frame_number]
                await adjust_warehouse_stock(
                    self.db,
                    owner_user_id=self.owner_user_id,
                    sku_id=data.sku_id,
                    warehouse_name=row.warehouse_name,
                    quantity_delta=-1,
                    product_label=vehicle.model_name,
                )
                row.status = "voided"
                row.voided_at = now
                row.updated_at = now
                removed_frame_numbers.append(frame_number)

            untracked_shortage = shortage - len(selected_frame_numbers)
            if untracked_shortage > 0:
                await adjust_warehouse_stock(
                    self.db,
                    owner_user_id=self.owner_user_id,
                    sku_id=data.sku_id,
                    warehouse_name=stocktake_warehouse_name,
                    quantity_delta=-untracked_shortage,
                    product_label=vehicle.model_name,
                )
        elif adjustment > 0:
            await adjust_warehouse_stock(
                self.db,
                owner_user_id=self.owner_user_id,
                sku_id=data.sku_id,
                warehouse_name=stocktake_warehouse_name,
                quantity_delta=adjustment,
                product_label=vehicle.model_name,
            )

        sku.stock = actual_quantity
        await self.db.flush()
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="stocktake",
            resource_type="vehicle_stock",
            resource_id=vehicle.id,
            resource_name=vehicle.model_name,
            summary=f"盘点调整 {vehicle.model_name} 库存",
            detail={
                "vehicle_id": str(vehicle.id),
                "vehicle_name": vehicle.model_name,
                "sku_id": str(sku.id),
                "sku_color": sku.color,
                "current_quantity": current_quantity,
                "actual_quantity": actual_quantity,
                "adjustment": adjustment,
                "warehouse_name": stocktake_warehouse_name,
                "tracked_count": tracked_count,
                "untracked_count": untracked_count,
                "removed_frame_numbers": removed_frame_numbers,
                "remark": self._normalize_optional_text(data.remark),
            },
        )
        return await self.get_vehicle_units(vehicle_id)

    async def create_vehicle(self, data: VehicleCreate) -> VehicleOut:
        product_fields = self._prepare_product_fields(data.model_dump(exclude={"skus"}))
        product_fields["brand"] = await self._brand_service().ensure_active_brand(
            product_fields["brand"]
        )
        model_name_normalized = self._normalize_model_name_key(product_fields["model_name"])
        if product_fields["product_type"] == "整车":
            await self._ensure_vehicle_model_name_unique(model_name_normalized)
        elif product_fields["product_type"] == "电池":
            await self._ensure_battery_name_unique(
                product_fields["brand"],
                model_name_normalized,
            )
        color_group_id = await self._resolve_color_group_id(
            product_fields["product_type"],
            data.color_group_id,
            product_fields["brand"],
        )
        sku_payloads = await self._build_sku_payloads(
            product_fields["product_type"],
            data.skus,
            color_group_id=color_group_id,
        )
        stock_warning = 0
        if product_fields["product_type"] != "电池":
            stock_warning = (
                data.stock_warning
                if "stock_warning" in data.model_fields_set
                else await self._company_settings_service().get_default_stock_warning()
            )
        vehicle = Vehicle(
            owner_user_id=self.owner_user_id,
            color_group_id=color_group_id,
            product_type=product_fields["product_type"],
            brand=product_fields["brand"],
            model_name=product_fields["model_name"],
            model_name_normalized=model_name_normalized,
            compatible_model=product_fields["compatible_model"],
            vehicle_category=product_fields["vehicle_category"],
            vehicle_type=product_fields["vehicle_type"],
            motor_power=product_fields["motor_power"],
            battery_spec=product_fields["battery_spec"],
            stock_warning=stock_warning,
            cost_price=data.cost_price,
            sale_price=data.sale_price,
            wholesale_price=data.wholesale_price,
            image_url=self._normalize_asset_reference(data.image_url),
            status="在售" if product_fields["product_type"] == "电池" else data.status,
        )
        self.db.add(vehicle)
        try:
            await self.db.flush()  # 获取 vehicle.id
        except IntegrityError as exc:
            self._raise_integrity_error(exc)

        for sku_data in sku_payloads:
            sku = VehicleSKU(vehicle_id=vehicle.id, stock=0, **sku_data)
            self.db.add(sku)

        await self.db.flush()
        await self.db.refresh(vehicle)
        # 手动加载 skus（refresh 不自动 selectin）
        await self.db.execute(
            select(VehicleSKU).where(VehicleSKU.vehicle_id == vehicle.id)
        )
        out = self._serialize_vehicle(await self._get_or_404(vehicle.id))
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create",
            resource_type="vehicle",
            resource_id=vehicle.id,
            resource_name=vehicle.model_name,
            summary=f"创建商品 {vehicle.model_name}",
            detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
        )
        return out

    async def add_vehicle_sku_color(self, vehicle_id: uuid.UUID, color: str) -> VehicleOut:
        vehicle = await self._get_or_404(vehicle_id)
        if vehicle.product_type != "整车":
            raise BadRequestError("仅整车支持添加颜色款式")

        normalized_color = ColorGroupService.normalize_color_name(color)
        if not normalized_color:
            raise BadRequestError("请填写颜色")
        if not ColorGroupService.is_valid_color_name(normalized_color):
            raise BadRequestError(f"“{normalized_color}”不是有效的颜色名称")

        for sku in vehicle.skus:
            if (sku.color or "").strip().casefold() == normalized_color.casefold():
                return self._serialize_vehicle(vehicle)

        before = self._serialize_vehicle(vehicle).model_dump(mode="json")
        vehicle.color_group_id = await self._ensure_vehicle_color_group_contains_color(
            vehicle=vehicle,
            color=normalized_color,
        )
        self.db.add(VehicleSKU(vehicle_id=vehicle.id, color=normalized_color, stock=0))
        vehicle.updated_at = datetime.now(timezone.utc)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            self._raise_integrity_error(exc)

        self.db.expire(vehicle, ["skus"])
        out = self._serialize_vehicle(await self._get_or_404(vehicle.id))
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update",
            resource_type="vehicle",
            resource_id=vehicle.id,
            resource_name=vehicle.model_name,
            summary=f"为车型 {vehicle.model_name} 添加颜色 {normalized_color}",
            detail={
                "changes": {"added_sku_color": normalized_color},
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def update_vehicle(
        self, vehicle_id: uuid.UUID, data: VehicleUpdate
    ) -> VehicleOut:
        vehicle = await self._get_or_404(vehicle_id)
        before = self._serialize_vehicle(vehicle).model_dump(mode="json")
        update_fields = data.model_dump(exclude_unset=True, exclude={"skus"})
        requested_color_group_id = update_fields.pop("color_group_id", vehicle.color_group_id)
        merged_fields = {
            "product_type": vehicle.product_type,
            "brand": vehicle.brand,
            "model_name": vehicle.model_name,
            "compatible_model": vehicle.compatible_model,
            "vehicle_category": vehicle.vehicle_category,
            "vehicle_type": vehicle.vehicle_type,
            "motor_power": vehicle.motor_power,
            "battery_spec": vehicle.battery_spec,
        }
        merged_fields.update(update_fields)
        prepared_fields = self._prepare_product_fields(merged_fields)
        prepared_fields["brand"] = await self._brand_service().ensure_active_brand(
            prepared_fields["brand"]
        )
        model_name_normalized = self._normalize_model_name_key(prepared_fields["model_name"])
        if prepared_fields["product_type"] == "整车":
            await self._ensure_vehicle_model_name_unique(
                model_name_normalized,
                exclude_id=vehicle.id,
            )
        elif prepared_fields["product_type"] == "电池":
            await self._ensure_battery_name_unique(
                prepared_fields["brand"],
                model_name_normalized,
                exclude_id=vehicle.id,
            )
        product_type_changed = prepared_fields["product_type"] != vehicle.product_type
        next_color_group_id = await self._resolve_color_group_id(
            prepared_fields["product_type"],
            requested_color_group_id,
            prepared_fields["brand"],
        )
        color_group_changed = next_color_group_id != vehicle.color_group_id

        should_replace_skus = product_type_changed or data.skus is not None
        if product_type_changed:
            await self._ensure_vehicle_profile_mutable(vehicle.id)

        sku_payloads: list[dict] | None = None
        # 传入 skus 或切换商品类型则重建 SKU
        if should_replace_skus:
            if data.skus is not None and not product_type_changed:
                await self._ensure_vehicle_skus_mutable(vehicle.id)
            historical_colors: set[str] = set()
            if prepared_fields["product_type"] == "整车" and not color_group_changed:
                historical_colors = {
                    color
                    for color in (self._normalize_optional_text(sku.color) for sku in vehicle.skus)
                    if color
                }
            sku_payloads = await self._build_sku_payloads(
                prepared_fields["product_type"],
                data.skus or [],
                color_group_id=next_color_group_id,
                extra_allowed_colors=historical_colors,
            )
        elif prepared_fields["product_type"] == "整车" and color_group_changed:
            await self._ensure_existing_skus_match_color_group(
                vehicle.skus,
                next_color_group_id,
            )

        for field, value in prepared_fields.items():
            setattr(vehicle, field, value)
        vehicle.model_name_normalized = model_name_normalized
        vehicle.color_group_id = next_color_group_id
        if data.cost_price is not None:
            vehicle.cost_price = data.cost_price
        if data.sale_price is not None:
            vehicle.sale_price = data.sale_price
        if data.wholesale_price is not None:
            vehicle.wholesale_price = data.wholesale_price
        if prepared_fields["product_type"] == "电池":
            vehicle.stock_warning = 0
        elif data.stock_warning is not None:
            vehicle.stock_warning = data.stock_warning
        if data.image_url is not None:
            vehicle.image_url = self._normalize_asset_reference(data.image_url)
        if prepared_fields["product_type"] == "电池":
            vehicle.status = "在售"
        elif data.status is not None:
            vehicle.status = data.status

        if sku_payloads is not None:
            for sku in list(vehicle.skus):
                await self.db.delete(sku)
            await self.db.flush()
            for sku_data in sku_payloads:
                sku = VehicleSKU(vehicle_id=vehicle.id, stock=0, **sku_data)
                self.db.add(sku)

        try:
            await self.db.flush()
        except IntegrityError as exc:
            self._raise_integrity_error(exc)
        if sku_payloads is not None:
            self.db.expire(vehicle, ["skus"])
        out = self._serialize_vehicle(await self._get_or_404(vehicle.id))
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update",
            resource_type="vehicle",
            resource_id=vehicle.id,
            resource_name=vehicle.model_name,
            summary=f"更新商品 {vehicle.model_name}",
            detail={
                "changes": data.model_dump(mode="json", exclude_none=True),
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def delete_vehicle(self, vehicle_id: uuid.UUID) -> None:
        vehicle = await self._get_or_404(vehicle_id)
        await self._ensure_vehicle_deletable(vehicle.id)
        snapshot = self._serialize_vehicle(vehicle).model_dump(mode="json")
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="delete",
            resource_type="vehicle",
            resource_id=vehicle.id,
            resource_name=vehicle.model_name,
            summary=f"删除商品 {vehicle.model_name}",
            detail={"before": snapshot},
        )
        await self.db.delete(vehicle)
        await self.db.flush()

    async def get_stock_stats(self) -> StockStatsOut:
        stock_totals = (
            select(
                VehicleSKU.vehicle_id.label("vehicle_id"),
                func.coalesce(func.sum(VehicleSKU.stock), 0).label("total_stock"),
            )
            .group_by(VehicleSKU.vehicle_id)
            .subquery()
        )
        total_stock_expr = func.coalesce(stock_totals.c.total_stock, 0)
        result = await self.db.execute(
            select(
                func.count(Vehicle.id),
                func.coalesce(func.sum(total_stock_expr), 0),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    Vehicle.product_type == "整车",
                                    total_stock_expr == 0,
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
                                    Vehicle.product_type == "整车",
                                    total_stock_expr > 0,
                                    total_stock_expr <= Vehicle.stock_warning,
                                ),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
            )
            .select_from(Vehicle)
            .outerjoin(stock_totals, stock_totals.c.vehicle_id == Vehicle.id)
            .where(Vehicle.owner_user_id == self.owner_user_id)
        )
        total_models, total_stock, out_of_stock_models, low_stock_models = result.one()

        return StockStatsOut(
            total_models=int(total_models or 0),
            total_stock=int(total_stock or 0),
            low_stock_models=int(low_stock_models or 0),
            out_of_stock_models=int(out_of_stock_models or 0),
        )

    async def list_brands(self, product_type: ProductTypeFilter = "整车") -> list[str]:
        brands = await self._brand_service().list_brands(status="启用")
        return [brand.name for brand in brands]

    async def list_vehicle_type_orders(self) -> list[VehicleTypeOrderItem]:
        await self._ensure_vehicle_type_orders()
        result = await self.db.execute(
            select(VehicleTypeOrder)
            .where(VehicleTypeOrder.owner_user_id == self.current_user.id)
            .order_by(VehicleTypeOrder.sort_order, VehicleTypeOrder.key)
        )
        rows = list(result.scalars().all())
        return [
            VehicleTypeOrderItem(
                key=row.key,
                label=row.label,
                sort_order=row.sort_order,
            )
            for row in rows
        ]

    async def update_vehicle_type_orders(
        self, items: list[VehicleTypeOrderUpdateItem]
    ) -> list[VehicleTypeOrderItem]:
        await self._ensure_vehicle_type_orders()

        payload_by_key = {item.key: item.sort_order for item in items}
        if set(payload_by_key) != set(VEHICLE_TYPE_OPTIONS):
            raise ValueError("车型分类顺序配置不完整")

        result = await self.db.execute(
            select(VehicleTypeOrder).where(
                VehicleTypeOrder.owner_user_id == self.current_user.id
            )
        )
        rows = {row.key: row for row in result.scalars().all()}
        for key, sort_order in payload_by_key.items():
            rows[key].sort_order = sort_order

        await self.db.flush()
        return await self.list_vehicle_type_orders()

    async def _ensure_vehicle_type_orders(self) -> None:
        result = await self.db.execute(
            select(VehicleTypeOrder).where(
                VehicleTypeOrder.owner_user_id == self.current_user.id
            )
        )
        rows = {row.key: row for row in result.scalars().all()}
        changed = False

        for index, key in enumerate(VEHICLE_TYPE_OPTIONS):
            if key not in rows:
                self.db.add(
                    VehicleTypeOrder(
                        owner_user_id=self.current_user.id,
                        key=key,
                        label=key,
                        sort_order=index,
                    )
                )
                changed = True

        if changed:
            await self.db.flush()

    async def _get_or_404(self, vehicle_id: uuid.UUID) -> Vehicle:
        result = await self.db.execute(
            select(Vehicle)
            .options(selectinload(Vehicle.skus))
            .where(Vehicle.id == vehicle_id, Vehicle.owner_user_id == self.owner_user_id)
        )
        vehicle = result.scalar_one_or_none()
        if not vehicle:
            raise NotFoundError("商品")
        return vehicle

    def _prepare_product_fields(self, payload: dict) -> dict:
        product_type = payload.get("product_type") or "整车"
        brand = self._normalize_required_text(payload.get("brand"), "品牌")
        model_name = self._normalize_optional_text(payload.get("model_name"))
        compatible_model = self._normalize_optional_text(payload.get("compatible_model"))
        vehicle_category = payload.get("vehicle_category")
        vehicle_type = payload.get("vehicle_type")
        motor_power = payload.get("motor_power")
        battery_spec = self._normalize_optional_text(payload.get("battery_spec"))

        if product_type == "整车":
            if not model_name:
                raise BadRequestError("请填写车型名称")
            if vehicle_category not in {"两轮车", "三轮车"}:
                raise BadRequestError("请选择车辆大类")
            if vehicle_category == "三轮车" and not vehicle_type:
                raise BadRequestError("三轮车请选择车型分类")
            compatible_model = None
        elif product_type == "电池":
            if not model_name:
                raise BadRequestError("请填写电池名称")
            compatible_model = None
            vehicle_category = None
            vehicle_type = None
            motor_power = None
            battery_spec = None
        elif product_type == "配件":
            if not model_name:
                raise BadRequestError("请填写配件名称")
            if not compatible_model:
                raise BadRequestError("请填写所属车型")
            vehicle_category = None
            vehicle_type = None
            motor_power = None
            battery_spec = None
        else:
            raise BadRequestError("不支持的商品类型")

        return {
            "product_type": product_type,
            "brand": brand,
            "model_name": model_name,
            "compatible_model": compatible_model,
            "vehicle_category": vehicle_category,
            "vehicle_type": vehicle_type,
            "motor_power": motor_power,
            "battery_spec": battery_spec,
        }

    async def _ensure_vehicle_model_name_unique(
        self,
        model_name_normalized: str,
        exclude_id: uuid.UUID | None = None,
    ) -> None:
        if not model_name_normalized:
            return

        stmt = select(Vehicle.id).where(
            Vehicle.owner_user_id == self.owner_user_id,
            Vehicle.product_type == "整车",
            Vehicle.model_name_normalized == model_name_normalized,
        )
        if exclude_id is not None:
            stmt = stmt.where(Vehicle.id != exclude_id)

        result = await self.db.execute(stmt.limit(1))
        if result.scalar_one_or_none() is not None:
            raise BadRequestError("车型名称已存在")

    async def _ensure_battery_name_unique(
        self,
        brand: str,
        model_name_normalized: str,
        exclude_id: uuid.UUID | None = None,
    ) -> None:
        if not model_name_normalized:
            return

        stmt = select(Vehicle.id).where(
            Vehicle.owner_user_id == self.owner_user_id,
            Vehicle.product_type == "电池",
            Vehicle.brand == brand,
            Vehicle.model_name_normalized == model_name_normalized,
        )
        if exclude_id is not None:
            stmt = stmt.where(Vehicle.id != exclude_id)

        result = await self.db.execute(stmt.limit(1))
        if result.scalar_one_or_none() is not None:
            raise BadRequestError("该品牌下电池名称已存在")

    async def _resolve_color_group_id(
        self,
        product_type: str,
        color_group_id: uuid.UUID | None,
        brand: str,
    ) -> uuid.UUID | None:
        if product_type != "整车":
            return None
        if color_group_id is None:
            raise BadRequestError("请选择颜色组")
        await self._color_group_service().get_allowed_colors(color_group_id, brand=brand)
        return color_group_id

    async def _build_sku_payloads(
        self,
        product_type: str,
        skus: list,
        *,
        color_group_id: uuid.UUID | None = None,
        extra_allowed_colors: set[str] | None = None,
    ) -> list[dict]:
        if product_type != "整车":
            return [{"color": None, "image_url": None}]

        self._ensure_unique_sku_colors(skus)
        if color_group_id is None:
            raise BadRequestError("请选择颜色组")
        allowed_colors = await self._color_group_service().get_allowed_colors(color_group_id)
        allowed_colors.update(extra_allowed_colors or set())
        normalized_skus = []
        for sku in skus:
            color = ColorGroupService.normalize_color_name(getattr(sku, "color", None))
            if not color:
                continue
            if color not in allowed_colors:
                raise BadRequestError(f"颜色不属于所选颜色组：{color}")
            normalized_skus.append(
                {
                    "color": color,
                    "image_url": self._normalize_asset_reference(getattr(sku, "image_url", None)),
                }
            )
        if not normalized_skus:
            raise BadRequestError("请至少添加一个颜色款式")
        return normalized_skus

    async def _ensure_existing_skus_match_color_group(
        self,
        skus: list[VehicleSKU],
        color_group_id: uuid.UUID | None,
    ) -> None:
        if color_group_id is None:
            raise BadRequestError("请选择颜色组")
        allowed_colors = await self._color_group_service().get_allowed_colors(color_group_id)
        for sku in skus:
            color = self._normalize_optional_text(sku.color)
            if not color:
                continue
            if color not in allowed_colors:
                raise BadRequestError(
                    f"当前车型颜色“{color}”不属于新颜色组，请重新勾选颜色后保存"
                )

    async def _ensure_vehicle_skus_mutable(self, vehicle_id: uuid.UUID) -> None:
        if not await self._has_stock_in_order_items_table():
            return

        result = await self.db.execute(
            select(StockInOrderItem.id)
            .where(StockInOrderItem.vehicle_id == vehicle_id)
            .limit(1)
        )
        if result.scalar_one_or_none() is not None:
            raise BadRequestError("该车型已有入库记录，不能直接重建 SKU，请仅修改非 SKU 信息")

    async def _ensure_vehicle_profile_mutable(self, vehicle_id: uuid.UUID) -> None:
        if not await self._has_stock_in_order_items_table():
            return

        result = await self.db.execute(
            select(StockInOrderItem.id)
            .where(StockInOrderItem.vehicle_id == vehicle_id)
            .limit(1)
        )
        if result.scalar_one_or_none() is not None:
            raise BadRequestError("该商品已有入库记录，不能切换商品类型")

    async def _ensure_vehicle_deletable(self, vehicle_id: uuid.UUID) -> None:
        if not await self._has_stock_in_order_items_table():
            return

        result = await self.db.execute(
            select(StockInOrderItem.id)
            .where(StockInOrderItem.vehicle_id == vehicle_id)
            .limit(1)
        )
        if result.scalar_one_or_none() is not None:
            raise BadRequestError("该车型已有入库记录，不能删除")

    async def _has_stock_in_order_items_table(self) -> bool:
        connection = await self.db.connection()
        return bool(
            await connection.run_sync(
                lambda sync_connection: inspect(sync_connection).has_table("stock_in_order_items")
            )
        )

    @staticmethod
    def _normalize_frame_numbers(frame_numbers: list[str]) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()
        for frame_number in frame_numbers:
            value = frame_number.strip().upper()
            if not value or value in seen:
                continue
            seen.add(value)
            normalized.append(value)
        return normalized

    @staticmethod
    def _normalize_optional_text(value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @classmethod
    def _normalize_required_text(cls, value: str | None, field_label: str) -> str:
        normalized = cls._normalize_optional_text(value)
        if not normalized:
            raise BadRequestError(f"请填写{field_label}")
        return normalized

    def _normalize_asset_reference(self, value: str | None) -> str | None:
        normalized = self._normalize_optional_text(value)
        if normalized is None:
            return None
        return storage_service.normalize_object_reference(
            normalized, expected_owner_user_id=self.owner_user_id
        )

    @staticmethod
    def _raise_integrity_error(exc: IntegrityError) -> None:
        message = str(exc.orig).lower()
        if (
            "uq_vehicles_owner_model_name_normalized" in message
            or "model_name_normalized" in message
        ):
            raise BadRequestError("车型名称已存在") from exc
        raise BadRequestError("商品数据冲突，请检查后重试") from exc

    async def _load_warehouse_stocks(
        self,
        vehicle_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, list[dict[str, str | int]]]:
        if not vehicle_ids:
            return {}

        result = await self.db.execute(
            select(
                VehicleSKU.vehicle_id,
                WarehouseStockBalance.warehouse_name,
                func.sum(WarehouseStockBalance.quantity),
            )
            .join(
                WarehouseStockBalance,
                WarehouseStockBalance.sku_id == VehicleSKU.id,
            )
            .where(
                VehicleSKU.vehicle_id.in_(vehicle_ids),
                WarehouseStockBalance.owner_user_id == self.owner_user_id,
            )
            .group_by(VehicleSKU.vehicle_id, WarehouseStockBalance.warehouse_name)
            .order_by(WarehouseStockBalance.warehouse_name)
        )
        stocks: dict[uuid.UUID, list[dict[str, str | int]]] = {}
        for vehicle_id, warehouse_name, quantity in result.all():
            stocks.setdefault(vehicle_id, []).append(
                {
                    "warehouse_name": warehouse_name,
                    "quantity": int(quantity or 0),
                }
            )
        return stocks

    def _serialize_vehicle(
        self,
        vehicle: Vehicle,
        *,
        warehouse_stocks: list[dict[str, str | int]] | None = None,
    ) -> VehicleOut:
        payload = VehicleOut.model_validate(vehicle).model_dump()
        payload["image_url"] = storage_service.resolve_access_url(
            vehicle.image_url, expected_owner_user_id=self.owner_user_id
        )
        payload["skus"] = [
            {
                **sku_payload,
                "image_url": storage_service.resolve_access_url(
                    sku_payload.get("image_url"),
                    expected_owner_user_id=self.owner_user_id,
                ),
            }
            for sku_payload in payload["skus"]
        ]
        payload["warehouse_stocks"] = warehouse_stocks or []
        return VehicleOut.model_validate(payload)

    def _company_settings_service(self) -> CompanySettingsService:
        return CompanySettingsService(self.db, self.current_user)

    def _brand_service(self) -> BrandService:
        return BrandService(self.db, self.current_user)

    def _color_group_service(self) -> ColorGroupService:
        return ColorGroupService(self.db, self.current_user)

    async def _ensure_vehicle_color_group_contains_color(
        self,
        *,
        vehicle: Vehicle,
        color: str,
    ) -> uuid.UUID:
        color_service = self._color_group_service()
        groups = await color_service.list_color_groups(brand=vehicle.brand)
        if vehicle.color_group_id is not None:
            group = next((item for item in groups if item.id == vehicle.color_group_id), None)
            if group is None:
                raise BadRequestError("车型颜色组不存在或不属于当前品牌")
            if color not in group.colors:
                await color_service.update_color_group(
                    group.id,
                    ColorGroupUpsert(
                        brand=vehicle.brand,
                        name=group.name,
                        colors=[*group.colors, color],
                    ),
                )
            return group.id

        existing_group = next((item for item in groups if color in item.colors), None)
        if existing_group is not None:
            return existing_group.id

        ai_group = next((item for item in groups if item.name == "AI识别"), None)
        if ai_group is not None:
            colors = [*ai_group.colors]
            if color not in colors:
                colors.append(color)
            updated = await color_service.update_color_group(
                ai_group.id,
                ColorGroupUpsert(brand=vehicle.brand, name=ai_group.name, colors=colors),
            )
            return updated.id

        created = await color_service.create_color_group(
            ColorGroupUpsert(brand=vehicle.brand, name="AI识别", colors=[color])
        )
        return created.id
