from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.catalog.application.color_group_service import ColorGroupService
from app.modules.catalog.application.vehicle_service import VehicleService
from app.modules.catalog.contracts.color_group import ColorGroupUpsert
from app.modules.catalog.contracts.vehicle import SKUCreate, VehicleCreate
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.identity.domain.user import User
from app.modules.partners.application.counterparty_service import CounterpartyService
from app.modules.partners.contracts.counterparty import CounterpartyCreate
from app.modules.procurement.application.purchase_order_service import PurchaseOrderService
from app.modules.procurement.contracts.purchase_order import PurchaseOrderItemInput, PurchaseOrderUpsert
from app.modules.sales.application.stock_out_service import StockOutService
from app.modules.sales.contracts.stock_out import StockOutOrderItemInput, StockOutOrderUpsert
from app.shared.web.exceptions import BadRequestError


@dataclass(frozen=True)
class _ResolvedPurchaseDraftItem:
    sku_id: uuid.UUID
    quantity: int
    unit_cost: Decimal | None
    remark: str | None


@dataclass(frozen=True)
class _ResolvedStockOutDraftItem:
    sku_id: uuid.UUID
    quantity: int
    unit_price: Decimal | None
    remark: str | None


@dataclass(frozen=True)
class _ResolveIssue:
    field: str
    message: str


class AssistantDraftAgentService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def create_product(self, arguments: dict[str, Any]) -> str:
        product_type = _normalize_product_type(arguments.get("product_type"))
        brand = _normalize_optional_text(arguments.get("brand"))
        model_name = _normalize_optional_text(arguments.get("model_name"))
        compatible_model = _normalize_optional_text(arguments.get("compatible_model"))
        vehicle_category = _normalize_vehicle_category(arguments.get("vehicle_category"))
        vehicle_type = _normalize_vehicle_type(arguments.get("vehicle_type"))
        battery_spec = _normalize_optional_text(arguments.get("battery_spec"))
        colors = _normalize_color_list(arguments.get("colors"))

        issues: list[_ResolveIssue] = []
        if not brand:
            issues.append(_ResolveIssue("brand", "品牌"))
        if product_type == "整车":
            if not model_name:
                issues.append(_ResolveIssue("model_name", "车型名称"))
            if vehicle_category is None:
                issues.append(_ResolveIssue("vehicle_category", "车辆大类"))
            if vehicle_category == "三轮车" and vehicle_type is None:
                issues.append(_ResolveIssue("vehicle_type", "车型分类"))
            if not colors:
                issues.append(_ResolveIssue("colors", "颜色"))
        elif product_type == "电池":
            if not battery_spec:
                issues.append(_ResolveIssue("battery_spec", "电池规格"))
        elif product_type == "配件":
            if not model_name:
                issues.append(_ResolveIssue("model_name", "配件名称"))
            if not compatible_model:
                issues.append(_ResolveIssue("compatible_model", "所属车型"))

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能创建商品资料。",
                    f"缺少：{missing_text}",
                    "请补充后我再创建。",
                ]
            )

        color_group_id = None
        if product_type == "整车":
            color_group_id = await self._resolve_or_create_color_group_id(brand=brand, colors=colors)

        payload = VehicleCreate(
            color_group_id=color_group_id,
            product_type=product_type,
            brand=brand,
            model_name=model_name,
            compatible_model=compatible_model,
            vehicle_category=vehicle_category,
            vehicle_type=vehicle_type,
            motor_power=_coerce_non_negative_int(arguments.get("motor_power")),
            battery_spec=battery_spec,
            cost_price=_coerce_decimal(arguments.get("cost_price")),
            sale_price=_coerce_decimal(arguments.get("sale_price")),
            wholesale_price=_coerce_decimal(arguments.get("wholesale_price")),
            status=_normalize_product_status(arguments.get("status")),
            skus=[SKUCreate(color=color) for color in colors] if product_type == "整车" else [],
        )
        try:
            item = await VehicleService(self.db, self.current_user).create_vehicle(payload)
        except BadRequestError as exc:
            return f"创建商品资料失败：{exc.detail}"

        lines = [f"已创建{item.product_type}商品 {item.brand} {item.model_name}。"]
        colors_text = "、".join(sku.color for sku in item.skus if sku.color)
        if item.product_type == "整车" and colors_text:
            lines.append(f"颜色：{colors_text}")
        if item.sale_price is not None:
            lines.append(f"零售价：{item.sale_price} 元")
        return "\n".join(lines)

    async def create_counterparty(self, arguments: dict[str, Any]) -> str:
        name = _normalize_optional_text(arguments.get("name"))
        role = _normalize_counterparty_role(arguments.get("role"))
        subject_type = _normalize_subject_type(arguments.get("subject_type"), role=role)
        contact_name = _normalize_optional_text(arguments.get("contact_name"))
        phone = _normalize_optional_text(arguments.get("phone"))
        address = _normalize_optional_text(arguments.get("address"))
        remark = _normalize_optional_text(arguments.get("remark"))

        issues: list[_ResolveIssue] = []
        if not name:
            issues.append(_ResolveIssue("name", "名称"))
        if role is None:
            issues.append(_ResolveIssue("role", "角色"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能创建往来对象。",
                    f"缺少：{missing_text}",
                    "请补充后我再创建。",
                ]
            )

        payload = CounterpartyCreate(
            subject_type=subject_type,
            name=name,
            roles=[role],
            contact_name=contact_name,
            phone=phone,
            address=address,
            remark=remark,
            status="启用",
        )
        try:
            item = await CounterpartyService(self.db, self.current_user).create_counterparty(payload)
        except BadRequestError as exc:
            return f"创建往来对象失败：{exc.detail}"

        lines = [f"已创建{role} {item.name}。"]
        if item.phone:
            lines.append(f"电话：{item.phone}")
        if item.address:
            lines.append(f"地址：{item.address}")
        return "\n".join(lines)

    async def create_purchase_order_draft(self, arguments: dict[str, Any]) -> str:
        supplier_name = _normalize_optional_text(arguments.get("supplier_name"))
        remark = _normalize_optional_text(arguments.get("remark"))
        raw_items = arguments.get("items") if isinstance(arguments.get("items"), list) else []

        issues: list[_ResolveIssue] = []
        if not supplier_name:
            issues.append(_ResolveIssue("supplier_name", "供应商"))
        if not raw_items:
            issues.append(_ResolveIssue("items", "采购明细"))

        resolved_items: list[_ResolvedPurchaseDraftItem] = []
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                issues.append(_ResolveIssue("items", "采购明细格式"))
                continue
            resolved = await self._resolve_purchase_item(raw_item)
            if isinstance(resolved, _ResolveIssue):
                issues.append(resolved)
                continue
            resolved_items.append(resolved)

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能创建采购草稿。",
                    f"缺少或无法确认：{missing_text}",
                    "请补充后我再生成草稿。",
                ]
            )

        payload = PurchaseOrderUpsert(
            supplier_name=supplier_name,
            remark=remark,
            items=[
                PurchaseOrderItemInput(
                    sku_id=item.sku_id,
                    quantity=item.quantity,
                    unit_cost=item.unit_cost,
                    remark=item.remark,
                )
                for item in resolved_items
            ],
        )
        order = await PurchaseOrderService(self.db, self.current_user).create_draft(payload)
        return "\n".join(
            [
                f"已创建采购下单草稿 {order.order_no}。",
                f"供应商：{order.supplier_name or '未填写'}",
                f"数量：{order.total_quantity} 辆",
                f"金额：{order.total_amount} 元",
                "这只是草稿，确认下单还需要你到采购下单页面操作。",
            ]
        )

    async def create_stock_out_draft(self, arguments: dict[str, Any]) -> str:
        customer_name = _normalize_optional_text(arguments.get("customer_name"))
        outbound_type = _normalize_outbound_type(arguments.get("outbound_type"))
        warehouse_name = _normalize_optional_text(arguments.get("warehouse_name"))
        remark = _normalize_optional_text(arguments.get("remark"))
        raw_items = arguments.get("items") if isinstance(arguments.get("items"), list) else []

        issues: list[_ResolveIssue] = []
        if not customer_name:
            issues.append(_ResolveIssue("customer_name", "客户"))
        if not raw_items:
            issues.append(_ResolveIssue("items", "出库明细"))

        resolved_items: list[_ResolvedStockOutDraftItem] = []
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                issues.append(_ResolveIssue("items", "出库明细格式"))
                continue
            resolved = await self._resolve_stock_out_item(raw_item)
            if isinstance(resolved, _ResolveIssue):
                issues.append(resolved)
                continue
            resolved_items.append(resolved)

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能创建销售出库草稿。",
                    f"缺少或无法确认：{missing_text}",
                    "请补充后我再生成草稿。",
                ]
            )

        payload = StockOutOrderUpsert(
            outbound_type=outbound_type,
            customer_name=customer_name,
            warehouse_name=warehouse_name,
            remark=remark,
            items=[
                StockOutOrderItemInput(
                    sku_id=item.sku_id,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    remark=item.remark,
                )
                for item in resolved_items
            ],
        )
        order = await StockOutService(self.db, self.current_user).create_draft(payload)
        return "\n".join(
            [
                f"已创建销售出库草稿 {order.order_no}。",
                f"客户：{order.customer_name or '未填写'}",
                f"类型：{order.outbound_type}",
                f"数量：{order.total_quantity} 辆",
                f"金额：{order.total_amount} 元",
                "这只是草稿，确认出库还需要你到出库页面操作。",
            ]
        )

    async def _resolve_purchase_item(self, raw_item: dict[str, Any]) -> _ResolvedPurchaseDraftItem | _ResolveIssue:
        quantity = _coerce_positive_int(raw_item.get("quantity"))
        if quantity is None:
            return _ResolveIssue("quantity", "数量")

        unit_cost = _coerce_decimal(raw_item.get("unit_cost"))
        remark = _normalize_optional_text(raw_item.get("remark"))
        sku_id = _coerce_uuid(raw_item.get("sku_id"))
        if sku_id is not None:
            if await self._sku_exists(sku_id):
                return _ResolvedPurchaseDraftItem(
                    sku_id=sku_id,
                    quantity=quantity,
                    unit_cost=unit_cost,
                    remark=remark,
                )
            return _ResolveIssue("sku_id", "有效商品")

        product_query = _normalize_optional_text(raw_item.get("product_query") or raw_item.get("query"))
        color = _normalize_optional_text(raw_item.get("color"))
        if not product_query:
            return _ResolveIssue("product_query", "车型")

        vehicle = await self._find_single_vehicle(product_query)
        if vehicle is None:
            return _ResolveIssue("product_query", f"系统里能唯一匹配的车型（{product_query}）")

        sku = self._find_sku(vehicle, color=color)
        if sku is None:
            color_hint = f"{vehicle.model_name} 的颜色 {color}" if color else f"{vehicle.model_name} 的颜色"
            return _ResolveIssue("color", color_hint)

        return _ResolvedPurchaseDraftItem(
            sku_id=sku.id,
            quantity=quantity,
            unit_cost=unit_cost,
            remark=remark,
        )

    async def _resolve_stock_out_item(self, raw_item: dict[str, Any]) -> _ResolvedStockOutDraftItem | _ResolveIssue:
        quantity = _coerce_positive_int(raw_item.get("quantity"))
        if quantity is None:
            return _ResolveIssue("quantity", "数量")

        unit_price = _coerce_decimal(raw_item.get("unit_price"))
        remark = _normalize_optional_text(raw_item.get("remark"))
        sku_id = _coerce_uuid(raw_item.get("sku_id"))
        if sku_id is not None:
            if await self._sku_exists(sku_id):
                return _ResolvedStockOutDraftItem(
                    sku_id=sku_id,
                    quantity=quantity,
                    unit_price=unit_price,
                    remark=remark,
                )
            return _ResolveIssue("sku_id", "有效商品")

        product_query = _normalize_optional_text(raw_item.get("product_query") or raw_item.get("query"))
        color = _normalize_optional_text(raw_item.get("color"))
        if not product_query:
            return _ResolveIssue("product_query", "车型")

        vehicle = await self._find_single_vehicle(product_query)
        if vehicle is None:
            return _ResolveIssue("product_query", f"系统里能唯一匹配的车型（{product_query}）")

        sku = self._find_sku(vehicle, color=color)
        if sku is None:
            color_hint = f"{vehicle.model_name} 的颜色 {color}" if color else f"{vehicle.model_name} 的颜色"
            return _ResolveIssue("color", color_hint)

        return _ResolvedStockOutDraftItem(
            sku_id=sku.id,
            quantity=quantity,
            unit_price=unit_price,
            remark=remark,
        )

    async def _sku_exists(self, sku_id: uuid.UUID) -> bool:
        result = await self.db.execute(
            select(VehicleSKU.id)
            .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
            .where(VehicleSKU.id == sku_id, Vehicle.owner_user_id == self.owner_user_id)
        )
        return result.scalar_one_or_none() is not None

    async def _find_single_vehicle(self, query: str) -> Vehicle | None:
        like = f"%{query}%"
        stmt = (
            select(Vehicle)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                Vehicle.product_type == "整车",
                or_(
                    Vehicle.model_name.ilike(like),
                    Vehicle.brand.ilike(like),
                    Vehicle.vehicle_category.ilike(like),
                    Vehicle.vehicle_type.ilike(like),
                    Vehicle.battery_spec.ilike(like),
                ),
            )
            .options(selectinload(Vehicle.skus))
            .order_by(Vehicle.brand, Vehicle.model_name)
            .limit(5)
        )
        result = await self.db.execute(stmt)
        vehicles = list(result.scalars().all())
        if len(vehicles) == 1:
            return vehicles[0]
        normalized_query = _normalize_match_text(query)
        exact_matches = [
            vehicle
            for vehicle in vehicles
            if normalized_query
            and (
                _normalize_match_text(vehicle.model_name) == normalized_query
                or _normalize_match_text(f"{vehicle.brand}{vehicle.model_name}") == normalized_query
            )
        ]
        return exact_matches[0] if len(exact_matches) == 1 else None

    @staticmethod
    def _find_sku(vehicle: Vehicle, *, color: str | None) -> VehicleSKU | None:
        if color:
            normalized_color = _normalize_match_text(color)
            matches = [
                sku
                for sku in vehicle.skus
                if _normalize_match_text(sku.color or "") == normalized_color
                or normalized_color in _normalize_match_text(sku.color or "")
            ]
            return matches[0] if len(matches) == 1 else None
        return vehicle.skus[0] if len(vehicle.skus) == 1 else None

    async def _resolve_or_create_color_group_id(self, *, brand: str, colors: list[str]) -> uuid.UUID:
        color_service = ColorGroupService(self.db, self.current_user)
        groups = await color_service.list_color_groups(brand=brand)
        requested = set(colors)
        for group in groups:
            if requested.issubset(set(group.colors)):
                return group.id

        ai_group = next((group for group in groups if group.name == "AI创建"), None)
        if ai_group is not None:
            merged_colors = [*ai_group.colors]
            existing = {color.casefold() for color in merged_colors}
            for color in colors:
                if color.casefold() not in existing:
                    existing.add(color.casefold())
                    merged_colors.append(color)
            updated = await color_service.update_color_group(
                ai_group.id,
                ColorGroupUpsert(brand=brand, name=ai_group.name, colors=merged_colors),
            )
            return updated.id

        created = await color_service.create_color_group(
            ColorGroupUpsert(brand=brand, name="AI创建", colors=colors),
        )
        return created.id


def _normalize_optional_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _normalize_outbound_type(value: Any) -> str:
    text = _normalize_optional_text(value)
    return text if text in {"批发", "零售", "其他"} else "批发"


def _normalize_product_type(value: Any) -> str:
    text = _normalize_optional_text(value)
    return text if text in {"整车", "电池", "配件"} else "整车"


def _normalize_product_status(value: Any) -> str:
    text = _normalize_optional_text(value)
    return text if text in {"在售", "停售"} else "在售"


def _normalize_vehicle_category(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if text in {"两轮", "两轮车"}:
        return "两轮车"
    if text in {"三轮", "三轮车"}:
        return "三轮车"
    return None


def _normalize_vehicle_type(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    return text if text in {"休闲", "三开", "半棚", "全棚"} else None


def _normalize_counterparty_role(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    return text if text in {"客户", "供应商", "经销商", "检测人", "检测场"} else None


def _normalize_subject_type(value: Any, *, role: str | None) -> str:
    text = _normalize_optional_text(value)
    if text in {"个人", "企业"}:
        return text
    if role in {"客户", "检测人"}:
        return "个人"
    return "企业"


def _normalize_match_text(value: str) -> str:
    return "".join(str(value).lower().split())


def _coerce_positive_int(value: Any) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _coerce_decimal(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return number if number >= 0 else None


def _coerce_non_negative_int(value: Any) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _normalize_color_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    colors: list[str] = []
    seen: set[str] = set()
    for item in value:
        color = _normalize_optional_text(item)
        if color is None:
            continue
        key = color.casefold()
        if key in seen:
            continue
        seen.add(key)
        colors.append(color)
    return colors


def _coerce_uuid(value: Any) -> uuid.UUID | None:
    if value in (None, ""):
        return None
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None
