from __future__ import annotations

import uuid
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.admin.application.company_settings_service import CompanySettingsService
from app.modules.admin.application.navigation_service import NavigationService
from app.modules.admin.application.platform_service import PlatformService
from app.modules.admin.application.user_service import UserService
from app.modules.admin.contracts.platform import (
    PlatformAdminPasswordReset,
    PlatformCompanyCreate,
    PlatformCompanyOut,
    PlatformCompanyUpdate,
)
from app.modules.admin.contracts.company_settings import CompanySettingsUpdate
from app.modules.admin.contracts.navigation import (
    NAVIGATION_ITEM_OPTIONS,
    NavigationItemOrderUpdateItem,
)
from app.modules.catalog.application.brand_service import BrandService
from app.modules.catalog.application.color_group_service import ColorGroupService
from app.modules.catalog.contracts.brand import BrandCreate, BrandUpdate
from app.modules.catalog.application.vehicle_service import VehicleService
from app.modules.catalog.contracts.color_group import ColorGroupUpsert
from app.modules.catalog.contracts.vehicle import (
    VEHICLE_TYPE_OPTIONS,
    SKUCreate,
    VehicleCreate,
    VehicleSkuStocktakeInput,
    VehicleTypeOrderUpdateItem,
    VehicleUnitTransferInput,
    VehicleUpdate,
)
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.finance.application.account_service import AccountService
from app.modules.finance.contracts.account import AccountAdjustInput, AccountUpsert
from app.modules.finance.application.finance_service import FinanceService
from app.modules.finance.contracts.finance import (
    FinancialAttachment,
    FinancialRecordPaymentInput,
    FinancialRecordUpsert,
)
from app.modules.finance.domain.account import Account
from app.modules.finance.domain.finance import FinancialRecord
from app.modules.identity.application.auth_service import AuthService
from app.modules.identity.contracts.user import (
    PasswordUpdate,
    ProfileUpdate,
    UserCreate,
    UserOut,
    UserResetPassword,
    UserUpdate,
)
from app.modules.identity.domain.user import User
from app.modules.inventory.application.warehouse_service import WarehouseService
from app.modules.inventory.contracts.warehouse import WarehouseUpsert
from app.modules.inspection.application.inspection_service import InspectionService
from app.modules.inspection.contracts.inspection import (
    PlateRecordIn,
    PlateSelectionScheduleIn,
    VehicleInspectionTaskCreate,
    VehicleInspectionTaskItemResultIn,
    VehicleInspectionTaskResultsIn,
)
from app.modules.partners.application.counterparty_service import CounterpartyService
from app.modules.partners.contracts.counterparty import CounterpartyCreate, CounterpartyUpdate
from app.modules.procurement.application.purchase_exchange_service import PurchaseExchangeService
from app.modules.procurement.contracts.purchase_exchange import PurchaseExchangeOrderItemInput, PurchaseExchangeOrderUpsert
from app.modules.procurement.domain.purchase_exchange import PurchaseExchangeOrder, PurchaseExchangeOrderItem
from app.modules.procurement.application.purchase_order_service import PurchaseOrderService
from app.modules.procurement.contracts.purchase_order import PurchaseOrderItemInput, PurchaseOrderUpsert
from app.modules.procurement.domain.purchase_order import PurchaseOrder, PurchaseOrderItem
from app.modules.procurement.application.purchase_return_service import PurchaseReturnService
from app.modules.procurement.contracts.purchase_return import PurchaseReturnOrderItemInput, PurchaseReturnOrderUpsert
from app.modules.procurement.domain.purchase_return import PurchaseReturnOrder, PurchaseReturnOrderItem
from app.modules.procurement.application.stock_in_service import StockInService
from app.modules.procurement.contracts.stock_in import StockInOrderItemInput, StockInOrderUpsert
from app.modules.procurement.domain.stock_in import StockInOrder, StockInOrderItem, VehicleUnit
from app.modules.reporting.application.vehicle_status_service import VehicleStatusService
from app.modules.reporting.contracts.vehicle_status import VehicleOwnerCounterpartyBindIn
from app.modules.sales.application.sales_exchange_service import SalesExchangeService
from app.modules.sales.contracts.sales_exchange import SalesExchangeOrderItemInput, SalesExchangeOrderUpsert
from app.modules.sales.domain.sales_exchange import SalesExchangeOrder, SalesExchangeOrderItem
from app.modules.sales.application.sales_return_service import SalesReturnService
from app.modules.sales.contracts.sales_return import SalesReturnOrderItemInput, SalesReturnOrderUpsert
from app.modules.sales.domain.sales_return import SalesReturnOrder, SalesReturnOrderItem
from app.modules.sales.application.stock_out_service import StockOutService
from app.modules.sales.contracts.stock_out import StockOutOrderDetailOut, StockOutOrderItemInput, StockOutOrderUpsert
from app.modules.sales.domain.stock_out import StockOutOrder, StockOutOrderItem
from app.shared.security.permissions import ALL_PERMISSION_CODES, has_permission
from app.shared.web.exceptions import BadRequestError, NotFoundError


@dataclass(frozen=True)
class AssistantDraftToolResult:
    message: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class _ResolvedPurchaseDraftItem:
    sku_id: uuid.UUID
    quantity: int
    unit_cost: Decimal | None
    remark: str | None


@dataclass(frozen=True)
class _ResolvedPurchaseReturnDraftItem:
    sku_id: uuid.UUID
    quantity: int
    unit_cost: Decimal | None
    remark: str | None
    frame_numbers: list[str]


@dataclass(frozen=True)
class _ResolvedPurchaseExchangeDraftItem:
    from_sku_id: uuid.UUID
    to_sku_id: uuid.UUID
    quantity: int
    difference_amount: Decimal
    remark: str | None


@dataclass(frozen=True)
class _ResolvedStockOutDraftItem:
    sku_id: uuid.UUID
    quantity: int
    unit_price: Decimal | None
    remark: str | None
    frame_numbers: list[str]


@dataclass(frozen=True)
class _ResolvedStockInDraftItem:
    sku_id: uuid.UUID
    quantity: int
    unit_cost: Decimal | None
    frame_numbers: list[str]


@dataclass(frozen=True)
class _ResolvedSalesReturnDraftItem:
    sku_id: uuid.UUID
    quantity: int
    unit_price: Decimal | None
    remark: str | None
    frame_numbers: list[str]


@dataclass(frozen=True)
class _ResolvedSalesExchangeDraftItem:
    from_sku_id: uuid.UUID
    to_sku_id: uuid.UUID
    quantity: int
    difference_amount: Decimal
    remark: str | None
    frame_numbers: list[str]
    to_frame_numbers: list[str]


@dataclass(frozen=True)
class _ResolveIssue:
    field: str
    message: str


@dataclass(frozen=True)
class _ResolvedBusinessDraft:
    document_type: str
    label: str
    order_id: uuid.UUID
    order_no: str
    status: str
    counterparty_name: str | None
    total_quantity: int


@dataclass(frozen=True)
class VehicleOutSnapshot:
    brand: str
    model_name: str
    compatible_model: str | None
    vehicle_category: str | None
    vehicle_type: str | None
    motor_power: int | None
    battery_spec: str | None
    stock_warning: int
    cost_price: Decimal | None
    sale_price: Decimal | None
    wholesale_price: Decimal | None
    image_url: str | None
    status: str

    @classmethod
    def from_vehicle(cls, vehicle: Vehicle) -> "VehicleOutSnapshot":
        return cls(
            brand=vehicle.brand,
            model_name=vehicle.model_name,
            compatible_model=vehicle.compatible_model,
            vehicle_category=vehicle.vehicle_category,
            vehicle_type=vehicle.vehicle_type,
            motor_power=vehicle.motor_power,
            battery_spec=vehicle.battery_spec,
            stock_warning=vehicle.stock_warning,
            cost_price=vehicle.cost_price,
            sale_price=vehicle.sale_price,
            wholesale_price=vehicle.wholesale_price,
            image_url=vehicle.image_url,
            status=vehicle.status,
        )


class AssistantDraftAgentService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def _ensure_writable_brand(self, brand: str) -> str:
        service = BrandService(self.db, self.current_user)
        key = BrandService.normalize_name_key(brand)
        existing = next(
            (
                item
                for item in await service.list_brands(status="全部")
                if BrandService.normalize_name_key(item.name) == key
            ),
            None,
        )
        if existing is None:
            created = await service.create_brand(BrandCreate(name=brand))
            return created.name
        if existing.status != "启用":
            updated = await service.update_brand(existing.id, BrandUpdate(status="启用"))
            return updated.name
        return existing.name

    async def create_product(self, arguments: dict[str, Any]) -> str:
        product_type = _normalize_product_type(arguments.get("product_type"))
        brand = _normalize_optional_text(arguments.get("brand"))
        model_name = _normalize_optional_text(arguments.get("model_name"))
        compatible_model = _normalize_optional_text(arguments.get("compatible_model"))
        vehicle_category = _normalize_vehicle_category(arguments.get("vehicle_category"))
        vehicle_type = _normalize_vehicle_type(arguments.get("vehicle_type"))
        battery_spec = _normalize_optional_text(arguments.get("battery_spec"))
        colors = _normalize_color_list(arguments.get("colors"))
        image_url = _normalize_optional_text(arguments.get("image_url"))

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

        brand = await self._ensure_writable_brand(brand)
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
            image_url=image_url,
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
        if item.image_url:
            lines.append("主图：已设置")
        return "\n".join(lines)

    async def update_product(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        product_type = _normalize_product_type_filter(arguments.get("product_type"))
        updates: dict[str, Any] = {}

        brand = _normalize_optional_text(arguments.get("brand"))
        if brand:
            updates["brand"] = brand
        model_name = _normalize_optional_text(arguments.get("model_name"))
        if model_name:
            updates["model_name"] = model_name
        compatible_model = _normalize_optional_text(arguments.get("compatible_model"))
        if compatible_model:
            updates["compatible_model"] = compatible_model
        vehicle_category = _normalize_vehicle_category(arguments.get("vehicle_category"))
        if vehicle_category:
            updates["vehicle_category"] = vehicle_category
        vehicle_type = _normalize_vehicle_type(arguments.get("vehicle_type"))
        if vehicle_type:
            updates["vehicle_type"] = vehicle_type
        motor_power = _coerce_non_negative_int(arguments.get("motor_power"))
        if motor_power is not None:
            updates["motor_power"] = motor_power
        battery_spec = _normalize_optional_text(arguments.get("battery_spec"))
        if battery_spec:
            updates["battery_spec"] = battery_spec
        stock_warning = _coerce_non_negative_int(arguments.get("stock_warning"))
        if stock_warning is not None:
            updates["stock_warning"] = stock_warning
        cost_price = _coerce_decimal(arguments.get("cost_price"))
        if cost_price is not None:
            updates["cost_price"] = cost_price
        sale_price = _coerce_decimal(arguments.get("sale_price"))
        if sale_price is not None:
            updates["sale_price"] = sale_price
        wholesale_price = _coerce_decimal(arguments.get("wholesale_price"))
        if wholesale_price is not None:
            updates["wholesale_price"] = wholesale_price
        image_url = _normalize_optional_text(arguments.get("image_url"))
        if image_url:
            updates["image_url"] = image_url
        status = _normalize_optional_product_status(arguments.get("status"))
        if status:
            updates["status"] = status

        issues: list[_ResolveIssue] = []
        if not query:
            issues.append(_ResolveIssue("query", "要修改的商品或车型"))
        if not updates:
            issues.append(_ResolveIssue("updates", "要修改的商品资料"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新商品资料。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要改哪款商品，以及要修改的售价、状态、品牌、车型、规格、主图或预警值。",
                ]
            )

        service = VehicleService(self.db, self.current_user)
        vehicle = await self._resolve_product_for_update(query=query, product_type=product_type)
        if isinstance(vehicle, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新商品资料。",
                    f"缺少或无法确认：{vehicle.message}",
                    "请换一个更准确的品牌、车型、商品名或规格后再试。",
                ]
            )
        before = VehicleOutSnapshot.from_vehicle(vehicle)

        try:
            updated = await service.update_vehicle(vehicle.id, VehicleUpdate(**updates))
        except BadRequestError as exc:
            return f"更新商品资料失败：{exc.detail}"

        lines = [f"已更新商品 {updated.brand} {updated.model_name}。"]
        if before.brand != updated.brand:
            lines.append(f"品牌：{before.brand} -> {updated.brand}")
        if before.model_name != updated.model_name:
            lines.append(f"名称：{before.model_name} -> {updated.model_name}")
        if before.compatible_model != updated.compatible_model:
            lines.append(f"所属车型：{updated.compatible_model or '未填写'}")
        if before.vehicle_category != updated.vehicle_category:
            lines.append(f"车辆大类：{updated.vehicle_category or '未填写'}")
        if before.vehicle_type != updated.vehicle_type:
            lines.append(f"车型分类：{updated.vehicle_type or '未填写'}")
        if before.motor_power != updated.motor_power:
            lines.append(f"电机功率：{updated.motor_power or '未填写'}")
        if before.battery_spec != updated.battery_spec:
            lines.append(f"电池规格：{updated.battery_spec or '未填写'}")
        if before.stock_warning != updated.stock_warning:
            lines.append(f"库存预警值：{before.stock_warning} -> {updated.stock_warning}")
        if before.cost_price != updated.cost_price:
            lines.append(f"成本价：{_format_money(updated.cost_price)}")
        if before.sale_price != updated.sale_price:
            lines.append(f"零售价：{_format_money(updated.sale_price)}")
        if before.wholesale_price != updated.wholesale_price:
            lines.append(f"批发价：{_format_money(updated.wholesale_price)}")
        if "image_url" in updates:
            lines.append(f"主图：{'已设置' if updated.image_url else '未设置'}")
        if before.status != updated.status:
            lines.append(f"状态：{before.status} -> {updated.status}")
        if len(lines) == 1:
            lines.append("这次提交后商品资料没有发生变化。")
        return "\n".join(lines)

    async def delete_product(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        product_type = _normalize_product_type_filter(arguments.get("product_type"))
        if not query:
            return "\n".join(
                [
                    "还不能删除商品资料。",
                    "缺少或无法确认：要删除的商品或车型",
                    "请告诉我要删除哪款商品、车型或规格。",
                ]
            )

        service = VehicleService(self.db, self.current_user)
        vehicle = await self._resolve_product_for_update(query=query, product_type=product_type)
        if isinstance(vehicle, _ResolveIssue):
            return "\n".join(
                [
                    "还不能删除商品资料。",
                    f"缺少或无法确认：{vehicle.message}",
                    "请换一个更准确的品牌、车型、商品名或规格后再试。",
                ]
            )

        product_name = f"{vehicle.brand} {vehicle.model_name}".strip()
        try:
            await service.delete_vehicle(vehicle.id)
        except (BadRequestError, NotFoundError) as exc:
            return f"删除商品资料失败：{exc.detail}"

        return f"已删除商品 {product_name}。"

    async def list_vehicle_type_order(self) -> str:
        service = VehicleService(self.db, self.current_user)
        items = await service.list_vehicle_type_orders()
        if not items:
            return "当前还没有车型分类顺序配置。"

        order_text = "、".join(item.key for item in items)
        return f"当前车型分类顺序：{order_text}。\n这个顺序只影响页面显示，不修改商品资料和库存。"

    async def list_navigation_order(self) -> str:
        service = NavigationService(self.db, self.current_user)
        items = await service.list_navigation_orders()
        if not items:
            return "当前还没有导航顺序配置。"

        order_text = "、".join(item.label for item in items)
        return f"当前导航顺序：{order_text}。\n这个顺序只影响你的页面导航显示，不影响业务数据。"

    async def update_navigation_order(self, arguments: dict[str, Any]) -> str:
        ordered_items = _normalize_navigation_order_list(arguments.get("ordered_items"))
        move_key = _normalize_navigation_item_key(arguments.get("move_item"))
        position = _coerce_positive_int(arguments.get("position"))

        service = NavigationService(self.db, self.current_user)
        valid_keys = {key for key, _ in NAVIGATION_ITEM_OPTIONS}
        if ordered_items:
            if set(ordered_items) != valid_keys or len(ordered_items) != len(NAVIGATION_ITEM_OPTIONS):
                return "\n".join(
                    [
                        "还不能调整导航顺序。",
                        "缺少或无法确认：完整导航顺序",
                        f"请给出完整顺序，必须包含：{_format_navigation_options()}。",
                    ]
                )
            final_order = ordered_items
        elif move_key:
            if position is None:
                return "\n".join(
                    [
                        "还不能调整导航顺序。",
                        "缺少或无法确认：排序位置",
                        "请告诉我要把这个导航项排第几，例如排第一或排到第 2 位。",
                    ]
                )
            current = await service.list_navigation_orders()
            final_order = [item.key for item in current if item.key != move_key]
            final_order.insert(min(position - 1, len(final_order)), move_key)
        else:
            return "\n".join(
                [
                    "还不能调整导航顺序。",
                    "缺少或无法确认：新的导航顺序",
                    f"请告诉我完整顺序，或告诉我要把哪个导航项排第几。可选导航项：{_format_navigation_options()}。",
                ]
            )

        try:
            updated = await service.update_navigation_orders(
                [
                    NavigationItemOrderUpdateItem(key=key, sort_order=index)
                    for index, key in enumerate(final_order)
                ]
            )
        except ValueError as exc:
            return f"调整导航顺序失败：{exc}"

        order_text = "、".join(item.label for item in updated)
        return f"已更新导航顺序。\n当前顺序：{order_text}。"

    async def update_vehicle_type_order(self, arguments: dict[str, Any]) -> str:
        ordered_types = _normalize_vehicle_type_order_list(arguments.get("ordered_types"))
        move_key = _normalize_vehicle_type_order_key(arguments.get("move_key"))
        position = _coerce_positive_int(arguments.get("position"))

        service = VehicleService(self.db, self.current_user)
        if ordered_types:
            if set(ordered_types) != set(VEHICLE_TYPE_OPTIONS) or len(ordered_types) != len(VEHICLE_TYPE_OPTIONS):
                return "\n".join(
                    [
                        "还不能调整车型分类顺序。",
                        "缺少或无法确认：完整车型分类顺序",
                        f"请给出完整顺序，必须包含：{'、'.join(VEHICLE_TYPE_OPTIONS)}。",
                    ]
                )
            final_order = ordered_types
        elif move_key:
            if position is None:
                return "\n".join(
                    [
                        "还不能调整车型分类顺序。",
                        "缺少或无法确认：排序位置",
                        "请告诉我要把这个分类排第几，例如排第一或排到第 2 位。",
                    ]
                )
            current = await service.list_vehicle_type_orders()
            final_order = [item.key for item in current if item.key != move_key]
            final_order.insert(min(position - 1, len(final_order)), move_key)
        else:
            return "\n".join(
                [
                    "还不能调整车型分类顺序。",
                    "缺少或无法确认：新的顺序",
                    f"请告诉我完整顺序，或告诉我要把哪个分类排第几。可选分类：{'、'.join(VEHICLE_TYPE_OPTIONS)}。",
                ]
            )

        try:
            updated = await service.update_vehicle_type_orders(
                [
                    VehicleTypeOrderUpdateItem(key=key, sort_order=index)
                    for index, key in enumerate(final_order)
                ]
            )
        except ValueError as exc:
            return f"调整车型分类顺序失败：{exc}"

        order_text = "、".join(item.key for item in updated)
        return f"已更新车型分类顺序。\n当前顺序：{order_text}。"

    async def create_color_group(self, arguments: dict[str, Any]) -> str:
        brand = _normalize_optional_text(arguments.get("brand"))
        name = _normalize_optional_text(arguments.get("name"))
        colors = _normalize_color_list(arguments.get("colors"))

        issues: list[_ResolveIssue] = []
        if not brand:
            issues.append(_ResolveIssue("brand", "品牌"))
        if not name:
            issues.append(_ResolveIssue("name", "颜色组名称"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能创建颜色组。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我品牌和颜色组名称；也可以补充这个颜色组包含哪些颜色。",
                ]
            )

        brand = await self._ensure_writable_brand(brand)
        payload = ColorGroupUpsert(brand=brand, name=name, colors=colors)
        try:
            item = await ColorGroupService(self.db, self.current_user).create_color_group(payload)
        except BadRequestError as exc:
            return f"创建颜色组失败：{exc.detail}"

        lines = [
            f"已创建颜色组 {item.brand}/{item.name}。",
            f"颜色：{'、'.join(item.colors) if item.colors else '未设置颜色'}",
        ]
        return "\n".join(lines)

    async def update_color_group(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        lookup_brand = _normalize_optional_text(arguments.get("lookup_brand"))
        brand = _normalize_optional_text(arguments.get("brand"))
        name = _normalize_optional_text(arguments.get("name"))
        colors = _normalize_color_list(arguments.get("colors"))
        add_colors = _normalize_color_list(arguments.get("add_colors"))
        remove_colors = _normalize_color_list(arguments.get("remove_colors"))

        issues: list[_ResolveIssue] = []
        if not query:
            issues.append(_ResolveIssue("query", "要修改的颜色组"))
        if not brand and not name and not colors and not add_colors and not remove_colors:
            issues.append(_ResolveIssue("updates", "要修改的颜色组内容"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新颜色组。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要改哪个颜色组，以及要修改的品牌、名称、完整颜色列表，或要新增/移除哪些颜色。",
                ]
            )

        service = ColorGroupService(self.db, self.current_user)
        resolved = await self._resolve_color_group_for_update(
            service=service,
            query=query,
            brand=lookup_brand,
        )
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新颜色组。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的品牌、颜色组名称或颜色后再试。",
                ]
            )

        next_colors = colors or list(resolved.colors)
        if add_colors:
            seen = {color.casefold() for color in next_colors}
            for color in add_colors:
                if color.casefold() not in seen:
                    seen.add(color.casefold())
                    next_colors.append(color)
        if remove_colors:
            remove_set = {color.casefold() for color in remove_colors}
            next_colors = [color for color in next_colors if color.casefold() not in remove_set]

        payload = ColorGroupUpsert(
            brand=brand or resolved.brand,
            name=name or resolved.name,
            colors=next_colors,
        )
        try:
            updated = await service.update_color_group(resolved.id, payload)
        except (BadRequestError, NotFoundError) as exc:
            return f"更新颜色组失败：{exc.detail}"

        lines = [f"已更新颜色组 {updated.brand}/{updated.name}。"]
        if resolved.brand != updated.brand:
            lines.append(f"品牌：{resolved.brand} -> {updated.brand}")
        if resolved.name != updated.name:
            lines.append(f"名称：{resolved.name} -> {updated.name}")
        if list(resolved.colors) != list(updated.colors):
            lines.append(f"颜色：{'、'.join(updated.colors) if updated.colors else '未设置颜色'}")
        if len(lines) == 1:
            lines.append("这次提交后颜色组没有发生变化。")
        return "\n".join(lines)

    async def delete_color_group(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        lookup_brand = _normalize_optional_text(arguments.get("lookup_brand"))
        if not query:
            return "\n".join(
                [
                    "还不能删除颜色组。",
                    "缺少或无法确认：要删除的颜色组",
                    "请告诉我要删除哪个品牌下的哪个颜色组。",
                ]
            )

        service = ColorGroupService(self.db, self.current_user)
        resolved = await self._resolve_color_group_for_update(
            service=service,
            query=query,
            brand=lookup_brand,
        )
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能删除颜色组。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的品牌、颜色组名称或颜色后再试。",
                ]
            )

        label = f"{resolved.brand}/{resolved.name}"
        try:
            await service.delete_color_group(resolved.id)
        except (BadRequestError, NotFoundError) as exc:
            return f"删除颜色组失败：{exc.detail}"

        return f"已删除颜色组 {label}。"

    async def create_counterparty(self, arguments: dict[str, Any]) -> str:
        name = _normalize_optional_text(arguments.get("name"))
        role = _normalize_counterparty_role(arguments.get("role"))
        subject_type = _normalize_subject_type(arguments.get("subject_type"), role=role)
        contact_name = _normalize_optional_text(arguments.get("contact_name"))
        phone = _normalize_optional_text(arguments.get("phone"))
        address = _normalize_optional_text(arguments.get("address"))
        id_card_number = _normalize_optional_text(arguments.get("id_card_number"))
        id_card_front_key = _normalize_optional_text(arguments.get("id_card_front_key"))
        id_card_front_url = _normalize_optional_text(arguments.get("id_card_front_url"))
        id_card_back_key = _normalize_optional_text(arguments.get("id_card_back_key"))
        id_card_back_url = _normalize_optional_text(arguments.get("id_card_back_url"))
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
            id_card_number=id_card_number,
            id_card_front_key=id_card_front_key,
            id_card_front_url=id_card_front_url,
            id_card_back_key=id_card_back_key,
            id_card_back_url=id_card_back_url,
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
        if item.id_card_number:
            lines.append(f"身份证号：{item.id_card_number}")
        if item.id_card_front_url:
            lines.append("身份证正面：已上传")
        if item.id_card_back_url:
            lines.append("身份证反面：已上传")
        return "\n".join(lines)

    async def update_counterparty(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        lookup_role = _normalize_counterparty_role(arguments.get("lookup_role"))
        updates: dict[str, Any] = {}

        name = _normalize_optional_text(arguments.get("name"))
        if name:
            updates["name"] = name
        subject_type = _normalize_optional_text(arguments.get("subject_type"))
        if subject_type in {"个人", "企业"}:
            updates["subject_type"] = subject_type
        roles = _normalize_counterparty_role_list(arguments.get("roles"))
        if roles:
            updates["roles"] = roles
        contact_name = _normalize_optional_text(arguments.get("contact_name"))
        if contact_name:
            updates["contact_name"] = contact_name
        phone = _normalize_optional_text(arguments.get("phone"))
        if phone:
            updates["phone"] = phone
        address = _normalize_optional_text(arguments.get("address"))
        if address:
            updates["address"] = address
        id_card_number = _normalize_optional_text(arguments.get("id_card_number"))
        if id_card_number:
            updates["id_card_number"] = id_card_number
        id_card_front_key = _normalize_optional_text(arguments.get("id_card_front_key"))
        if id_card_front_key:
            updates["id_card_front_key"] = id_card_front_key
        id_card_front_url = _normalize_optional_text(arguments.get("id_card_front_url"))
        if id_card_front_url:
            updates["id_card_front_url"] = id_card_front_url
        id_card_back_key = _normalize_optional_text(arguments.get("id_card_back_key"))
        if id_card_back_key:
            updates["id_card_back_key"] = id_card_back_key
        id_card_back_url = _normalize_optional_text(arguments.get("id_card_back_url"))
        if id_card_back_url:
            updates["id_card_back_url"] = id_card_back_url
        remark = _normalize_optional_text(arguments.get("remark"))
        if remark:
            updates["remark"] = remark
        status = _normalize_optional_text(arguments.get("status"))
        if status in {"启用", "停用"}:
            updates["status"] = status

        issues: list[_ResolveIssue] = []
        if not query:
            issues.append(_ResolveIssue("query", "要修改的往来对象"))
        if not updates:
            issues.append(_ResolveIssue("updates", "要修改的资料内容"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新往来对象。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要改哪个客户/供应商，以及要修改的电话、联系人、地址、身份证资料、备注、状态或角色。",
                ]
            )

        service = CounterpartyService(self.db, self.current_user)
        resolved = await self._resolve_counterparty_for_update(
            service=service,
            query=query,
            lookup_role=lookup_role,
        )
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新往来对象。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的名称、电话或角色后再试。",
                ]
            )

        try:
            updated = await service.update_counterparty(resolved.id, CounterpartyUpdate(**updates))
        except BadRequestError as exc:
            return f"更新往来对象失败：{exc.detail}"

        lines = [f"已更新往来对象 {updated.name}。"]
        if resolved.name != updated.name:
            lines.append(f"名称：{resolved.name} -> {updated.name}")
        if resolved.subject_type != updated.subject_type:
            lines.append(f"类型：{resolved.subject_type} -> {updated.subject_type}")
        if resolved.roles != updated.roles:
            lines.append(f"角色：{'、'.join(updated.roles)}")
        if resolved.contact_name != updated.contact_name:
            lines.append(f"联系人：{updated.contact_name or '未填写'}")
        if resolved.phone != updated.phone:
            lines.append(f"电话：{updated.phone or '未填写'}")
        if resolved.address != updated.address:
            lines.append(f"地址：{updated.address or '未填写'}")
        if resolved.id_card_number != updated.id_card_number:
            lines.append(f"身份证号：{updated.id_card_number or '未填写'}")
        if resolved.id_card_front_url != updated.id_card_front_url:
            lines.append(f"身份证正面：{'已上传' if updated.id_card_front_url else '未上传'}")
        if resolved.id_card_back_url != updated.id_card_back_url:
            lines.append(f"身份证反面：{'已上传' if updated.id_card_back_url else '未上传'}")
        if resolved.remark != updated.remark:
            lines.append(f"备注：{updated.remark or '未填写'}")
        if resolved.status != updated.status:
            lines.append(f"状态：{resolved.status} -> {updated.status}")
        if len(lines) == 1:
            lines.append("这次提交后资料没有发生变化。")
        return "\n".join(lines)

    async def delete_counterparty(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        lookup_role = _normalize_counterparty_role(arguments.get("lookup_role"))

        if not query:
            return "\n".join(
                [
                    "还不能删除往来对象。",
                    "缺少或无法确认：要删除的往来对象",
                    "请告诉我要删除哪个客户、供应商、经销商、检测人或检测场。",
                ]
            )

        service = CounterpartyService(self.db, self.current_user)
        resolved = await self._resolve_counterparty_for_update(
            service=service,
            query=query,
            lookup_role=lookup_role,
        )
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能删除往来对象。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的名称、电话或角色后再试。",
                ]
            )

        try:
            await service.delete_counterparty(resolved.id)
        except (BadRequestError, NotFoundError) as exc:
            return f"删除往来对象失败：{exc.detail}"

        roles = "、".join(resolved.roles) if resolved.roles else "未填写"
        return f"已删除往来对象 {resolved.name}。\n角色：{roles}"

    async def create_financial_record(self, arguments: dict[str, Any]) -> str:
        entry_type = _normalize_financial_entry_type(arguments.get("entry_type"))
        category = _normalize_optional_text(arguments.get("category"))
        amount = _coerce_decimal(arguments.get("amount"))
        account_name = _normalize_optional_text(arguments.get("account_name"))
        counterparty_name = _normalize_optional_text(arguments.get("counterparty_name"))
        handler_name = _normalize_optional_text(arguments.get("handler_name"))
        payment_method = _normalize_optional_text(arguments.get("payment_method"))
        status = _normalize_financial_status(arguments.get("status"))
        remark = _normalize_optional_text(arguments.get("remark"))

        issues: list[_ResolveIssue] = []
        if entry_type is None:
            issues.append(_ResolveIssue("entry_type", "收支类型"))
        if not category:
            issues.append(_ResolveIssue("category", "收支分类"))
        if amount is None:
            issues.append(_ResolveIssue("amount", "金额"))

        account_id: uuid.UUID | None = None
        if account_name:
            resolved_account = await self._resolve_account_id_by_name(account_name)
            if isinstance(resolved_account, _ResolveIssue):
                issues.append(resolved_account)
            else:
                account_id = resolved_account

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能创建财务收支记录。",
                    f"缺少或无法确认：{missing_text}",
                    "请补充后我再创建。",
                ]
            )

        payload = FinancialRecordUpsert(
            entry_type=entry_type,
            category=category,
            amount=amount,
            account_id=account_id,
            account_name=account_name if account_id is None else None,
            counterparty_name=counterparty_name,
            handler_name=handler_name,
            payment_method=payment_method,
            status=status,
            related_order_type="无",
            remark=remark,
        )
        try:
            item = await FinanceService(self.db, self.current_user).create_record(payload)
        except BadRequestError as exc:
            return f"创建财务收支记录失败：{exc.detail}"

        lines = [
            f"已创建{item.entry_type}记录 {item.record_no}。",
            f"分类：{item.category}",
            f"金额：{item.amount} 元",
            f"状态：{item.status}",
        ]
        if item.counterparty_name:
            lines.append(f"往来对象：{item.counterparty_name}")
        if item.account_name:
            lines.append(f"账户：{item.account_name}")
        if item.payment_method:
            lines.append(f"支付方式：{item.payment_method}")
        return "\n".join(lines)

    async def update_financial_record(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        record_no = _normalize_optional_text(arguments.get("record_no"))
        related_order_no = _normalize_optional_text(arguments.get("related_order_no"))
        entry_type = _normalize_financial_entry_type(arguments.get("entry_type"))
        category = _normalize_optional_text(arguments.get("category"))
        amount = _coerce_decimal(arguments.get("amount"))
        account_name = _normalize_optional_text(arguments.get("account_name"))
        counterparty_name = _normalize_optional_text(arguments.get("counterparty_name"))
        handler_name = _normalize_optional_text(arguments.get("handler_name"))
        payment_method = _normalize_optional_text(arguments.get("payment_method"))
        status_text = _normalize_optional_text(arguments.get("status"))
        status = status_text if status_text in {"已结清", "未结清"} else None
        remark = _normalize_optional_text(arguments.get("remark"))

        issues: list[_ResolveIssue] = []
        if not any([query, record_no, related_order_no]):
            issues.append(_ResolveIssue("query", "要修改的财务记录、财务流水号或关联单号"))
        if not any(
            [
                entry_type,
                category,
                amount is not None,
                account_name,
                counterparty_name,
                handler_name,
                payment_method,
                status,
                remark,
            ]
        ):
            issues.append(_ResolveIssue("updates", "要修改的财务记录内容"))

        account_id: uuid.UUID | None = None
        if account_name:
            resolved_account = await self._resolve_account_id_by_name(account_name)
            if isinstance(resolved_account, _ResolveIssue):
                issues.append(resolved_account)
            else:
                account_id = resolved_account

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新财务收支记录。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要改哪笔财务记录，以及要修改的金额、分类、状态、账户、支付方式、往来对象或备注。",
                ]
            )

        resolved = await self._resolve_financial_record_for_update(
            query=query,
            record_no=record_no,
            related_order_no=related_order_no,
        )
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新财务收支记录。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的财务流水号、关联单号、往来对象或关键词后再试。",
                ]
            )

        before_entry_type = resolved.entry_type
        before_category = resolved.category
        before_amount = Decimal(str(resolved.amount or 0))
        before_account_id = resolved.account_id
        before_account_name = resolved.account_name
        before_counterparty_id = resolved.counterparty_id
        before_counterparty_name = resolved.counterparty_name
        before_handler_name = resolved.handler_name
        before_payment_method = resolved.payment_method
        before_status = resolved.status
        before_remark = resolved.remark
        payload = FinancialRecordUpsert(
            entry_type=entry_type or before_entry_type,
            category=category or before_category,
            amount=amount if amount is not None else before_amount,
            occurred_at=resolved.occurred_at,
            account_id=account_id if account_name else before_account_id,
            account_name=(
                None if account_name and account_id is not None else (account_name or before_account_name)
            ),
            counterparty_id=None if counterparty_name else before_counterparty_id,
            counterparty_name=counterparty_name or before_counterparty_name,
            handler_name=handler_name or before_handler_name,
            payment_method=payment_method or before_payment_method,
            status=status or before_status,
            related_order_type=resolved.related_order_type,
            related_order_id=resolved.related_order_id,
            remark=remark or before_remark,
            attachments=[
                FinancialAttachment.model_validate(attachment)
                for attachment in (resolved.attachments or [])
                if isinstance(attachment, dict) and attachment.get("object_key")
            ],
        )
        try:
            item = await FinanceService(self.db, self.current_user).update_record(resolved.id, payload)
        except BadRequestError as exc:
            return f"更新财务收支记录失败：{exc.detail}"

        lines = [f"已更新财务收支记录 {item.record_no}。"]
        if before_entry_type != item.entry_type:
            lines.append(f"类型：{before_entry_type} -> {item.entry_type}")
        if before_category != item.category:
            lines.append(f"分类：{before_category} -> {item.category}")
        if before_amount != item.amount:
            lines.append(f"金额：{_format_money(before_amount)} -> {_format_money(item.amount)} 元")
        if before_account_name != item.account_name:
            lines.append(f"账户：{item.account_name or '未填写'}")
        if before_counterparty_name != item.counterparty_name:
            lines.append(f"往来对象：{item.counterparty_name or '未填写'}")
        if before_handler_name != item.handler_name:
            lines.append(f"经办人：{item.handler_name or '未填写'}")
        if before_payment_method != item.payment_method:
            lines.append(f"支付方式：{item.payment_method or '未填写'}")
        if before_status != item.status:
            lines.append(f"状态：{before_status} -> {item.status}")
        if before_remark != item.remark:
            lines.append(f"备注：{item.remark or '未填写'}")
        if len(lines) == 1:
            lines.append("这次提交后财务记录没有发生变化。")
        return "\n".join(lines)

    async def delete_financial_record(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        record_no = _normalize_optional_text(arguments.get("record_no"))
        related_order_no = _normalize_optional_text(arguments.get("related_order_no"))

        if not any([query, record_no, related_order_no]):
            return "\n".join(
                [
                    "还不能删除财务收支记录。",
                    "缺少或无法确认：要删除的财务记录、财务流水号或关联单号",
                    "请告诉我要删除哪笔财务记录，例如财务流水号、关联单号、往来对象或关键词。",
                ]
            )

        resolved = await self._resolve_financial_record_for_update(
            query=query,
            record_no=record_no,
            related_order_no=related_order_no,
        )
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能删除财务收支记录。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的财务流水号、关联单号、往来对象或关键词后再试。",
                ]
            )

        record_label = resolved.record_no
        counterparty_name = resolved.counterparty_name
        category = resolved.category
        amount = Decimal(str(resolved.amount or 0))
        try:
            await FinanceService(self.db, self.current_user).delete_record(resolved.id)
        except BadRequestError as exc:
            return f"删除财务收支记录失败：{exc.detail}"

        lines = [
            f"已删除财务收支记录 {record_label}。",
            f"分类：{category}",
            f"金额：{_format_money(amount)} 元",
        ]
        if counterparty_name:
            lines.append(f"往来对象：{counterparty_name}")
        return "\n".join(lines)

    async def pay_financial_record(self, arguments: dict[str, Any]) -> str:
        entry_type = _normalize_financial_entry_type(arguments.get("entry_type")) or "支出"
        query = _normalize_optional_text(arguments.get("query"))
        record_no = _normalize_optional_text(arguments.get("record_no"))
        related_order_no = _normalize_optional_text(arguments.get("related_order_no"))
        counterparty_name = _normalize_optional_text(arguments.get("counterparty_name"))
        payment_method = _normalize_optional_text(arguments.get("payment_method"))
        account_name = _normalize_optional_text(arguments.get("account_name"))
        amount = _coerce_decimal(arguments.get("amount"))
        pay_full = bool(arguments.get("pay_full", True))

        issues: list[_ResolveIssue] = []
        if not any([query, record_no, related_order_no, counterparty_name]):
            target_label = "要收款或结清的收入记录、客户、单号或财务流水号" if entry_type == "收入" else "要付款或结清的支出记录、供应商、单号或财务流水号"
            issues.append(_ResolveIssue("query", target_label))
        if not payment_method:
            issues.append(_ResolveIssue("payment_method", "支付方式"))

        account_id: uuid.UUID | None = None
        if account_name:
            resolved_account = await self._resolve_account_id_by_name(account_name)
            if isinstance(resolved_account, _ResolveIssue):
                issues.append(resolved_account)
            else:
                account_id = resolved_account

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能登记收款。" if entry_type == "收入" else "还不能登记付款。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要结清哪笔应收/收入记录，以及收款方式。" if entry_type == "收入" else "请告诉我要结清哪笔应付/支出记录，以及支付方式。",
                ]
            )

        resolved = await self._resolve_financial_record_for_pay(
            entry_type=entry_type,
            query=query,
            record_no=record_no,
            related_order_no=related_order_no,
            counterparty_name=counterparty_name,
            amount=amount,
        )
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能登记收款。" if entry_type == "收入" else "还不能登记付款。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的客户、单号、流水号或金额后再试。" if entry_type == "收入" else "请换一个更准确的供应商、单号、流水号或金额后再试。",
                ]
            )

        base_amount = _financial_record_base_amount(resolved)
        current_amount = Decimal(str(resolved.amount or 0))
        actual_amount = amount if amount is not None else base_amount
        if amount is None and not pay_full:
            return "\n".join(
                [
                    "还不能登记收款。" if entry_type == "收入" else "还不能登记付款。",
                    "缺少或无法确认：收款金额" if entry_type == "收入" else "缺少或无法确认：付款金额",
                    "如果要结清，可以直接说“结清”；如果是部分收款，请告诉我本次登记后的累计收款金额。" if entry_type == "收入" else "如果要结清，可以直接说“结清”；如果是部分付款，请告诉我本次登记后的累计付款金额。",
                ]
            )
        if actual_amount < current_amount and resolved.reference_amount is not None:
            return "\n".join(
                [
                    "还不能登记收款。" if entry_type == "收入" else "还不能登记付款。",
                    "收款金额不能小于这笔记录当前已登记的收款金额。" if entry_type == "收入" else "付款金额不能小于这笔记录当前已登记的付款金额。",
                    "请告诉我本次登记后的累计收款金额，或者直接说结清。" if entry_type == "收入" else "请告诉我本次登记后的累计付款金额，或者直接说结清。",
                ]
            )
        if resolved.reference_amount is None and actual_amount < base_amount:
            return "\n".join(
                [
                    "还不能登记收款。" if entry_type == "收入" else "还不能登记付款。",
                    "普通收入记录目前只能按当前金额结清。" if entry_type == "收入" else "普通支出记录目前只能按当前金额结清。",
                    "如果要做部分收款，请先在对应业务单据结算能力接入后处理。" if entry_type == "收入" else "如果要做部分付款，请先在对应业务单据结算能力接入后处理。",
                ]
            )

        try:
            item = await FinanceService(self.db, self.current_user).pay_record(
                resolved.id,
                FinancialRecordPaymentInput(
                    amount=actual_amount,
                    payment_method=payment_method or "",
                    account_id=account_id,
                ),
            )
        except BadRequestError as exc:
            return f"登记{'收款' if entry_type == '收入' else '付款'}失败：{exc.detail}"

        lines = [
            f"已登记{'收款' if item.entry_type == '收入' else '付款'} {item.record_no}。",
            f"往来对象：{item.counterparty_name or '未填写'}",
            f"登记金额：{item.amount} 元",
            f"状态：{item.status}",
            f"支付方式：{item.payment_method or payment_method}",
        ]
        if item.related_order_no:
            lines.append(f"关联单据：{item.related_order_type} {item.related_order_no}")
        if item.account_name:
            lines.append(f"账户：{item.account_name}")
        if item.unsettled_amount:
            lines.append(f"未结清金额：{item.unsettled_amount} 元")
        return "\n".join(lines)

    async def create_account(self, arguments: dict[str, Any]) -> str:
        name = _normalize_optional_text(arguments.get("name"))
        account_type = _normalize_account_type(arguments.get("account_type"))
        institution_name = _normalize_optional_text(arguments.get("institution_name"))
        account_holder = _normalize_optional_text(arguments.get("account_holder"))
        initial_balance = _coerce_decimal(arguments.get("initial_balance")) or Decimal("0")
        status = _normalize_account_status(arguments.get("status"))
        remark = _normalize_optional_text(arguments.get("remark"))

        issues: list[_ResolveIssue] = []
        if not name:
            issues.append(_ResolveIssue("name", "账户名称"))
        if account_type is None:
            issues.append(_ResolveIssue("account_type", "账户类型"))

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能创建资金账户。",
                    f"缺少：{missing_text}",
                    "请补充后我再创建。",
                ]
            )

        payload = AccountUpsert(
            name=name,
            account_type=account_type,
            institution_name=institution_name,
            account_holder=account_holder,
            initial_balance=initial_balance,
            status=status,
            remark=remark,
        )
        try:
            item = await AccountService(self.db, self.current_user).create_account(payload)
        except BadRequestError as exc:
            return f"创建资金账户失败：{exc.detail}"

        lines = [
            f"已创建资金账户 {item.name}。",
            f"类型：{item.account_type}",
            f"余额：{item.balance} 元",
            f"状态：{item.status}",
        ]
        if item.institution_name:
            lines.append(f"机构：{item.institution_name}")
        if item.account_holder:
            lines.append(f"户名：{item.account_holder}")
        return "\n".join(lines)

    async def update_account(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        updates: dict[str, Any] = {}

        name = _normalize_optional_text(arguments.get("name"))
        if name:
            updates["name"] = name
        account_type = _normalize_account_type(arguments.get("account_type"))
        if account_type:
            updates["account_type"] = account_type
        institution_name = _normalize_optional_text(arguments.get("institution_name"))
        if institution_name:
            updates["institution_name"] = institution_name
        account_holder = _normalize_optional_text(arguments.get("account_holder"))
        if account_holder:
            updates["account_holder"] = account_holder
        status = _normalize_optional_text(arguments.get("status"))
        if status in {"启用", "停用"}:
            updates["status"] = status
        remark = _normalize_optional_text(arguments.get("remark"))
        if remark:
            updates["remark"] = remark

        issues: list[_ResolveIssue] = []
        if not query:
            issues.append(_ResolveIssue("query", "要修改的资金账户"))
        if not updates:
            issues.append(_ResolveIssue("updates", "要修改的账户资料"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新资金账户。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要改哪个账户，以及要修改的名称、类型、开户机构、户名、状态或备注。",
                ]
            )

        service = AccountService(self.db, self.current_user)
        resolved = await self._resolve_account_for_update(service=service, query=query)
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新资金账户。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的账户名称、类型、机构或户名后再试。",
                ]
            )

        payload = AccountUpsert(
            name=updates.get("name", resolved.name),
            account_type=updates.get("account_type", resolved.account_type),
            institution_name=updates.get("institution_name", resolved.institution_name),
            account_holder=updates.get("account_holder", resolved.account_holder),
            initial_balance=Decimal("0"),
            status=updates.get("status", resolved.status),
            remark=updates.get("remark", resolved.remark),
        )
        try:
            updated = await service.update_account(resolved.id, payload)
        except BadRequestError as exc:
            return f"更新资金账户失败：{exc.detail}"

        lines = [f"已更新资金账户 {updated.name}。"]
        if resolved.name != updated.name:
            lines.append(f"名称：{resolved.name} -> {updated.name}")
        if resolved.account_type != updated.account_type:
            lines.append(f"类型：{resolved.account_type} -> {updated.account_type}")
        if resolved.institution_name != updated.institution_name:
            lines.append(f"机构：{updated.institution_name or '未填写'}")
        if resolved.account_holder != updated.account_holder:
            lines.append(f"户名：{updated.account_holder or '未填写'}")
        if resolved.status != updated.status:
            lines.append(f"状态：{resolved.status} -> {updated.status}")
        if resolved.remark != updated.remark:
            lines.append(f"备注：{updated.remark or '未填写'}")
        if len(lines) == 1:
            lines.append("这次提交后账户资料没有发生变化。")
        return "\n".join(lines)

    async def adjust_account_balance(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        entry_type = _normalize_financial_entry_type(arguments.get("entry_type"))
        amount = _coerce_decimal(arguments.get("amount"))
        occurred_at = arguments.get("occurred_at")
        remark = _normalize_optional_text(arguments.get("remark"))

        issues: list[_ResolveIssue] = []
        if not query:
            issues.append(_ResolveIssue("query", "要调整的资金账户"))
        if entry_type is None:
            issues.append(_ResolveIssue("entry_type", "调整方向"))
        if amount is None:
            issues.append(_ResolveIssue("amount", "调整金额"))

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能调整账户余额。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要调整哪个账户、是收入还是支出、以及调整金额。",
                ]
            )

        service = AccountService(self.db, self.current_user)
        resolved = await self._resolve_account_for_update(service=service, query=query)
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能调整账户余额。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的账户名称、账户类型、机构或户名后再试。",
                ]
            )

        before_balance = resolved.balance
        try:
            updated = await service.adjust_balance(
                resolved.id,
                AccountAdjustInput(
                    entry_type=entry_type,
                    amount=amount,
                    occurred_at=occurred_at,
                    remark=remark,
                ),
            )
        except BadRequestError as exc:
            return f"调整账户余额失败：{exc.detail}"

        lines = [
            f"已调整资金账户 {updated.name}。",
            f"方向：{entry_type}",
            f"金额：{_format_money(amount)} 元",
            f"余额：{_format_money(before_balance)} 元 -> {_format_money(updated.balance)} 元",
        ]
        if remark:
            lines.append(f"备注：{remark}")
        return "\n".join(lines)

    async def create_warehouse(self, arguments: dict[str, Any]) -> str:
        name = _normalize_optional_text(arguments.get("name"))
        contact_name = _normalize_optional_text(arguments.get("contact_name"))
        contact_phone = _normalize_optional_text(arguments.get("contact_phone"))
        address = _normalize_optional_text(arguments.get("address"))
        status = _normalize_account_status(arguments.get("status"))
        is_default = bool(arguments.get("is_default"))
        remark = _normalize_optional_text(arguments.get("remark"))

        if not name:
            return "\n".join(
                [
                    "还不能创建仓库。",
                    "缺少：仓库名称",
                    "请补充后我再创建。",
                ]
            )

        payload = WarehouseUpsert(
            name=name,
            contact_name=contact_name,
            contact_phone=contact_phone,
            address=address,
            status=status,
            is_default=is_default,
            remark=remark,
        )
        try:
            item = await WarehouseService(self.db, self.current_user).create_warehouse(payload)
        except BadRequestError as exc:
            return f"创建仓库失败：{exc.detail}"

        lines = [
            f"已创建仓库 {item.name}。",
            f"状态：{item.status}",
            f"默认仓库：{'是' if item.is_default else '否'}",
        ]
        if item.contact_name:
            lines.append(f"联系人：{item.contact_name}")
        if item.contact_phone:
            lines.append(f"电话：{item.contact_phone}")
        if item.address:
            lines.append(f"地址：{item.address}")
        return "\n".join(lines)

    async def update_warehouse(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        updates: dict[str, Any] = {}

        name = _normalize_optional_text(arguments.get("name"))
        if name:
            updates["name"] = name
        contact_name = _normalize_optional_text(arguments.get("contact_name"))
        if contact_name:
            updates["contact_name"] = contact_name
        contact_phone = _normalize_optional_text(arguments.get("contact_phone"))
        if contact_phone:
            updates["contact_phone"] = contact_phone
        address = _normalize_optional_text(arguments.get("address"))
        if address:
            updates["address"] = address
        status = _normalize_optional_text(arguments.get("status"))
        if status in {"启用", "停用"}:
            updates["status"] = status
        if isinstance(arguments.get("is_default"), bool):
            updates["is_default"] = arguments["is_default"]
        remark = _normalize_optional_text(arguments.get("remark"))
        if remark:
            updates["remark"] = remark

        issues: list[_ResolveIssue] = []
        if not query:
            issues.append(_ResolveIssue("query", "要修改的仓库"))
        if not updates:
            issues.append(_ResolveIssue("updates", "要修改的仓库资料"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新仓库。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要改哪个仓库，以及要修改的名称、联系人、电话、地址、状态、默认仓库或备注。",
                ]
            )

        service = WarehouseService(self.db, self.current_user)
        resolved = await self._resolve_warehouse_for_update(service=service, query=query)
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新仓库。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的仓库名称、联系人或电话后再试。",
                ]
            )

        payload = WarehouseUpsert(
            name=updates.get("name", resolved.name),
            contact_name=updates.get("contact_name", resolved.contact_name),
            contact_phone=updates.get("contact_phone", resolved.contact_phone),
            address=updates.get("address", resolved.address),
            status=updates.get("status", resolved.status),
            is_default=updates.get("is_default", resolved.is_default),
            remark=updates.get("remark", resolved.remark),
        )
        try:
            updated = await service.update_warehouse(resolved.id, payload)
        except BadRequestError as exc:
            return f"更新仓库失败：{exc.detail}"

        lines = [f"已更新仓库 {updated.name}。"]
        if resolved.name != updated.name:
            lines.append(f"名称：{resolved.name} -> {updated.name}")
        if resolved.contact_name != updated.contact_name:
            lines.append(f"联系人：{updated.contact_name or '未填写'}")
        if resolved.contact_phone != updated.contact_phone:
            lines.append(f"电话：{updated.contact_phone or '未填写'}")
        if resolved.address != updated.address:
            lines.append(f"地址：{updated.address or '未填写'}")
        if resolved.status != updated.status:
            lines.append(f"状态：{resolved.status} -> {updated.status}")
        if resolved.is_default != updated.is_default:
            lines.append(f"默认仓库：{'是' if updated.is_default else '否'}")
        if resolved.remark != updated.remark:
            lines.append(f"备注：{updated.remark or '未填写'}")
        if len(lines) == 1:
            lines.append("这次提交后仓库资料没有发生变化。")
        return "\n".join(lines)

    async def delete_warehouse(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        if not query:
            return "\n".join(
                [
                    "还不能删除仓库。",
                    "缺少或无法确认：要删除的仓库",
                    "请告诉我要删除哪个仓库名称、联系人或电话。",
                ]
            )

        service = WarehouseService(self.db, self.current_user)
        resolved = await self._resolve_warehouse_for_update(service=service, query=query)
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能删除仓库。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的仓库名称、联系人或电话后再试。",
                ]
            )

        try:
            await service.delete_warehouse(resolved.id)
        except (BadRequestError, NotFoundError) as exc:
            return f"删除仓库失败：{exc.detail}"

        return f"已删除仓库 {resolved.name}。"

    async def transfer_inventory_units(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        frame_numbers = _normalize_frame_numbers(arguments.get("frame_numbers"))
        target_warehouse_name = _normalize_optional_text(arguments.get("target_warehouse_name"))
        remark = _normalize_optional_text(arguments.get("remark"))

        issues: list[_ResolveIssue] = []
        if not frame_numbers and not query:
            issues.append(_ResolveIssue("frame_numbers", "要调拨的车架号或车辆线索"))
        if not target_warehouse_name:
            issues.append(_ResolveIssue("target_warehouse_name", "目标仓库"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能调拨库存车辆。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要调拨的车架号，以及要调到哪个仓库。",
                ]
            )

        if not frame_numbers and query:
            resolved_frames = await self._resolve_in_stock_frame_numbers_for_transfer(query)
            if isinstance(resolved_frames, _ResolveIssue):
                return "\n".join(
                    [
                        "还不能调拨库存车辆。",
                        f"缺少或无法确认：{resolved_frames.message}",
                        "请换一个更准确的车架号、车型、颜色或入库单号后再试。",
                    ]
                )
            frame_numbers = resolved_frames

        resolved_units = await self._load_in_stock_units_by_frame_numbers(frame_numbers)
        if isinstance(resolved_units, _ResolveIssue):
            return "\n".join(
                [
                    "还不能调拨库存车辆。",
                    f"缺少或无法确认：{resolved_units.message}",
                    "请确认车架号仍在库存里，或换一个更准确的车架号。",
                ]
            )

        vehicle_ids = {unit.vehicle_id for unit in resolved_units}
        if len(vehicle_ids) != 1:
            return "\n".join(
                [
                    "还不能调拨库存车辆。",
                    "缺少或无法确认：所选车架号属于多个商品，请按商品分开调拨。",
                    "请一次只调拨同一款商品下的在库车辆。",
                ]
            )

        vehicle_id = next(iter(vehicle_ids))
        payload = VehicleUnitTransferInput(
            frame_numbers=frame_numbers,
            target_warehouse_name=target_warehouse_name,
            remark=remark,
        )
        try:
            units_out = await VehicleService(self.db, self.current_user).transfer_vehicle_units(
                vehicle_id,
                payload,
            )
        except (BadRequestError, NotFoundError) as exc:
            return f"调拨库存车辆失败：{exc.detail}"

        frame_set = set(frame_numbers)
        transferred_items = [item for item in units_out.items if item.frame_number in frame_set]
        lines = [
            "已调拨库存车辆。",
            f"商品：{units_out.vehicle_name}",
            f"目标仓库：{target_warehouse_name}",
            f"车辆数：{len(transferred_items) or len(frame_numbers)} 辆",
        ]
        if transferred_items:
            lines.append("车架号：" + "、".join(item.frame_number for item in transferred_items))
        if remark:
            lines.append(f"备注：{remark}")
        return "\n".join(lines)

    async def stocktake_inventory(self, arguments: dict[str, Any]) -> str:
        sku_id = _coerce_uuid(arguments.get("sku_id"))
        product_query = _normalize_optional_text(arguments.get("product_query") or arguments.get("query"))
        color = _normalize_optional_text(arguments.get("color"))
        actual_quantity = _coerce_non_negative_int(arguments.get("actual_quantity"))
        frame_numbers = _normalize_frame_numbers(arguments.get("frame_numbers"))
        remark = _normalize_optional_text(arguments.get("remark"))

        issues: list[_ResolveIssue] = []
        if sku_id is None and not product_query:
            issues.append(_ResolveIssue("product_query", "要盘点的车型或商品"))
        if actual_quantity is None:
            issues.append(_ResolveIssue("actual_quantity", "盘点后的实际库存数量"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能盘点库存。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要盘点哪款车、哪个颜色，以及实际还有多少辆。",
                ]
            )

        resolved = await self._resolve_stocktake_vehicle_and_sku(
            sku_id=sku_id,
            product_query=product_query,
            color=color,
        )
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能盘点库存。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的车型、商品名称、颜色或 SKU 后再试。",
                ]
            )

        vehicle, sku = resolved
        before_quantity = int(sku.stock or 0)
        payload = VehicleSkuStocktakeInput(
            sku_id=sku.id,
            actual_quantity=actual_quantity,
            frame_numbers=frame_numbers,
            remark=remark,
        )
        try:
            units_out = await VehicleService(self.db, self.current_user).stocktake_vehicle_sku(
                vehicle.id,
                payload,
            )
        except (BadRequestError, NotFoundError) as exc:
            return f"盘点库存失败：{exc.detail}"

        adjustment = actual_quantity - before_quantity
        adjustment_text = f"+{adjustment}" if adjustment > 0 else str(adjustment)
        lines = [
            "已完成库存盘点。",
            f"商品：{vehicle.brand} {vehicle.model_name}",
            f"颜色：{sku.color or '未填写'}",
            f"盘点库存：{actual_quantity} 辆",
            f"库存变化：{adjustment_text} 辆",
            f"当前整车库存：{units_out.current_stock} 辆",
        ]
        if frame_numbers:
            lines.append("冲减车架号：" + "、".join(frame_numbers))
        if remark:
            lines.append(f"备注：{remark}")
        return "\n".join(lines)

    async def update_business_settings(self, arguments: dict[str, Any]) -> str:
        if not _has_business_settings_update(arguments):
            return "\n".join(
                [
                    "还不能更新经营参数。",
                    "缺少：要修改的经营参数",
                    "请告诉我要修改库存预警值、收支分类还是支付方式。",
                ]
            )

        service = CompanySettingsService(self.db, self.current_user)
        current = await service.get_settings()
        next_stock_warning = current.default_stock_warning
        if arguments.get("default_stock_warning") is not None:
            next_stock_warning = _coerce_non_negative_int(arguments.get("default_stock_warning"))
            if next_stock_warning is None or next_stock_warning > 999:
                return "\n".join(
                    [
                        "还不能更新经营参数。",
                        "缺少或无法确认：0 到 999 之间的库存预警值",
                        "请补充后我再更新。",
                    ]
                )

        next_income_categories = _merge_settings_list(
            current.finance_income_categories,
            replace=arguments.get("finance_income_categories"),
            add=arguments.get("add_income_categories"),
            remove=arguments.get("remove_income_categories"),
        )
        next_expense_categories = _merge_settings_list(
            current.finance_expense_categories,
            replace=arguments.get("finance_expense_categories"),
            add=arguments.get("add_expense_categories"),
            remove=arguments.get("remove_expense_categories"),
        )
        next_payment_methods = _merge_settings_list(
            current.finance_payment_methods,
            replace=arguments.get("finance_payment_methods"),
            add=arguments.get("add_payment_methods"),
            remove=arguments.get("remove_payment_methods"),
        )

        payload = CompanySettingsUpdate(
            default_stock_warning=next_stock_warning,
            finance_income_categories=next_income_categories,
            finance_expense_categories=next_expense_categories,
            finance_payment_methods=next_payment_methods,
        )
        try:
            updated = await service.update_settings(payload)
        except BadRequestError as exc:
            return f"更新经营参数失败：{exc.detail}"

        lines = ["已更新经营参数。"]
        if current.default_stock_warning != updated.default_stock_warning:
            lines.append(f"库存预警值：{current.default_stock_warning} -> {updated.default_stock_warning}")
        if current.finance_income_categories != updated.finance_income_categories:
            lines.append(f"收入分类：{'、'.join(updated.finance_income_categories)}")
        if current.finance_expense_categories != updated.finance_expense_categories:
            lines.append(f"支出分类：{'、'.join(updated.finance_expense_categories)}")
        if current.finance_payment_methods != updated.finance_payment_methods:
            lines.append(f"支付方式：{'、'.join(updated.finance_payment_methods)}")
        if len(lines) == 1:
            lines.append("这次提交后配置没有发生变化。")
        return "\n".join(lines)

    async def update_profile(self, arguments: dict[str, Any]) -> str:
        real_name = _normalize_optional_text(arguments.get("real_name"))
        phone = _normalize_optional_text(arguments.get("phone"))
        company_name = _normalize_optional_text(arguments.get("company_name"))

        if not any([real_name, phone, company_name]):
            return "\n".join(
                [
                    "还不能更新当前账号资料。",
                    "缺少：要修改的账号资料",
                    "请告诉我要修改姓名、手机号还是公司名称。",
                ]
            )

        before_real_name = self.current_user.real_name
        before_phone = self.current_user.phone
        before_company_name = self.current_user.company_name
        payload = ProfileUpdate(
            real_name=real_name,
            phone=phone,
            company_name=company_name,
        )
        try:
            updated = await AuthService(self.db).update_profile(self.current_user.id, payload)
        except BadRequestError as exc:
            return f"更新当前账号资料失败：{exc.detail}"

        lines = ["已更新当前账号资料。"]
        if real_name is not None and before_real_name != updated.real_name:
            lines.append(f"姓名：{before_real_name} -> {updated.real_name}")
        if phone is not None and before_phone != updated.phone:
            lines.append(f"手机号：{before_phone or '未设置'} -> {updated.phone or '未设置'}")
        if company_name is not None and before_company_name != updated.company_name:
            lines.append(f"公司名称：{before_company_name or '未设置'} -> {updated.company_name or '未设置'}")
        if len(lines) == 1:
            lines.append("这次提交后账号资料没有发生变化。")
        return "\n".join(lines)

    async def update_current_password(self, arguments: dict[str, Any]) -> str:
        current_password = _normalize_optional_text(arguments.get("current_password"))
        new_password = _normalize_optional_text(arguments.get("new_password"))

        issues: list[_ResolveIssue] = []
        if not current_password:
            issues.append(_ResolveIssue("current_password", "当前密码"))
        if not new_password:
            issues.append(_ResolveIssue("new_password", "新密码"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能修改当前账号密码。",
                    f"缺少：{missing_text}",
                    "请告诉我当前密码和要设置的新密码。",
                ]
            )

        try:
            await AuthService(self.db).update_password(
                self.current_user.id,
                PasswordUpdate(current_password=current_password, new_password=new_password),
            )
        except BadRequestError as exc:
            return f"修改当前账号密码失败：{exc.detail}"

        return "\n".join(
            [
                "已修改当前账号密码。",
                "当前登录会话可能需要重新登录后继续使用。",
            ]
        )

    async def create_admin_user(self, arguments: dict[str, Any]) -> str:
        username = _normalize_optional_text(arguments.get("username"))
        password = _normalize_optional_text(arguments.get("password"))
        real_name = _normalize_optional_text(arguments.get("real_name"))
        phone = _normalize_optional_text(arguments.get("phone"))
        role = _normalize_user_role(arguments.get("role"))
        status = "停用" if arguments.get("status") == "停用" else "启用"

        issues: list[_ResolveIssue] = []
        if not username:
            issues.append(_ResolveIssue("username", "登录账号"))
        if not real_name:
            issues.append(_ResolveIssue("real_name", "姓名"))
        if not password:
            issues.append(_ResolveIssue("password", "初始密码"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能创建后台账号。",
                    f"缺少：{missing_text}",
                    "请告诉我登录账号、姓名和初始密码；也可以补充角色、手机号和启停状态。",
                ]
            )

        payload = UserCreate(
            username=username,
            password=password,
            real_name=real_name,
            phone=phone,
            role=role,
            status=status,
        )
        try:
            created = await UserService(self.db, self.current_user).create_user(payload)
        except BadRequestError as exc:
            return f"创建后台账号失败：{exc.detail}"

        lines = [
            f"已创建后台账号 {created.username}。",
            f"姓名：{created.real_name}",
            f"角色：{created.role}",
            f"状态：{created.status}",
        ]
        if created.phone:
            lines.append(f"手机号：{created.phone}")
        lines.append("初始密码已设置，请提醒用户首次登录后妥善保管。")
        return "\n".join(lines)

    async def update_admin_user(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        real_name = _normalize_optional_text(arguments.get("real_name"))
        phone = _normalize_optional_text(arguments.get("phone"))
        role = _normalize_optional_user_role(arguments.get("role"))
        status = _normalize_optional_user_status(arguments.get("status"))

        issues: list[_ResolveIssue] = []
        if not query:
            issues.append(_ResolveIssue("query", "要修改的后台账号"))
        if not any([real_name, phone, role, status]):
            issues.append(_ResolveIssue("updates", "要修改的账号资料"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新后台账号。",
                    f"缺少：{missing_text}",
                    "请告诉我要修改哪个账号，以及要改姓名、手机号、角色还是启停状态。",
                ]
            )

        resolved = await self._resolve_admin_user_for_update(query or "")
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新后台账号。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的登录账号、姓名或手机号后再试。",
                ]
            )

        payload = UserUpdate(
            real_name=real_name,
            phone=phone,
            role=role,
            status=status,
        )
        try:
            updated = await UserService(self.db, self.current_user).update_user(resolved.id, payload)
        except BadRequestError as exc:
            return f"更新后台账号失败：{exc.detail}"

        lines = [f"已更新后台账号 {updated.username}。"]
        if real_name is not None and resolved.real_name != updated.real_name:
            lines.append(f"姓名：{resolved.real_name} -> {updated.real_name}")
        if phone is not None and resolved.phone != updated.phone:
            lines.append(f"手机号：{resolved.phone or '未设置'} -> {updated.phone or '未设置'}")
        if role is not None and resolved.role != updated.role:
            lines.append(f"角色：{resolved.role} -> {updated.role}")
        if status is not None and resolved.status != updated.status:
            lines.append(f"状态：{resolved.status} -> {updated.status}")
        if len(lines) == 1:
            lines.append("这次提交后后台账号没有发生变化。")
        return "\n".join(lines)

    async def reset_admin_user_password(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        password = _normalize_optional_text(arguments.get("password"))

        issues: list[_ResolveIssue] = []
        if not query:
            issues.append(_ResolveIssue("query", "要重置密码的后台账号"))
        if not password:
            issues.append(_ResolveIssue("password", "新密码"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能重置后台账号密码。",
                    f"缺少：{missing_text}",
                    "请告诉我要重置哪个后台账号，以及要设置的新密码。",
                ]
            )

        resolved = await self._resolve_admin_user_for_update(query or "")
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能重置后台账号密码。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的登录账号、姓名或手机号后再试。",
                ]
            )

        try:
            await UserService(self.db, self.current_user).reset_password(
                resolved.id,
                UserResetPassword(password=password),
            )
        except BadRequestError as exc:
            return f"重置后台账号密码失败：{exc.detail}"

        return "\n".join(
            [
                f"已重置后台账号 {resolved.username} 的密码。",
                "请提醒该用户使用新密码登录后妥善保管。",
            ]
        )

    async def update_admin_user_permissions(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        action = _normalize_permission_update_action(arguments.get("action"))
        permission_codes = _normalize_permission_update_codes(arguments)

        issues: list[_ResolveIssue] = []
        if not query:
            issues.append(_ResolveIssue("query", "要调整权限的后台账号"))
        if action is None:
            issues.append(_ResolveIssue("action", "权限调整方式"))
        if not permission_codes:
            issues.append(_ResolveIssue("permissions", "要调整的权限"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新后台账号权限。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要调整哪个后台账号，是新增、移除还是替换权限，以及具体权限名称。",
                ]
            )

        resolved = await self._resolve_admin_user_for_update(query or "")
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新后台账号权限。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的登录账号、姓名或手机号后再试。",
                ]
            )
        if resolved.role == "超级管理员":
            return "\n".join(
                [
                    "还不能单独调整超级管理员权限。",
                    "超级管理员固定拥有全部权限。可以先把账号角色改为店长、销售、财务或仓管后，再调整权限明细。",
                ]
            )

        current_permissions = list(resolved.permissions)
        requested = set(permission_codes)
        if action == "add":
            next_permissions = _order_permission_codes(set(current_permissions) | requested)
        elif action == "remove":
            next_permissions = _order_permission_codes(set(current_permissions) - requested)
        else:
            next_permissions = _order_permission_codes(requested)

        try:
            updated = await UserService(self.db, self.current_user).update_user(
                resolved.id,
                UserUpdate(permissions=next_permissions),
            )
        except BadRequestError as exc:
            return f"更新后台账号权限失败：{exc.detail}"

        added = [code for code in updated.permissions if code not in current_permissions]
        removed = [code for code in current_permissions if code not in updated.permissions]
        lines = [
            f"已更新后台账号 {updated.username} 的权限。",
            f"当前权限：{_format_permission_labels(updated.permissions)}",
        ]
        if added:
            lines.append(f"新增权限：{_format_permission_labels(added)}")
        if removed:
            lines.append(f"移除权限：{_format_permission_labels(removed)}")
        if not added and not removed:
            lines.append("这次提交后权限没有发生变化。")
        return "\n".join(lines)

    async def create_platform_company(self, arguments: dict[str, Any]) -> str:
        if not self.current_user.is_platform_admin:
            return "只有平台管理员可以开通客户公司。"

        company_name = _normalize_optional_text(arguments.get("company_name"))
        username = _normalize_optional_text(arguments.get("username"))
        phone = _normalize_optional_text(arguments.get("phone"))
        password = _normalize_optional_text(arguments.get("password"))
        real_name = _normalize_optional_text(arguments.get("real_name"))
        access_status = _normalize_company_access_status(arguments.get("access_status")) or "试用"
        trial_days = arguments.get("trial_days")
        trial_ends_at = arguments.get("trial_ends_at")
        note = _normalize_optional_text(arguments.get("note"))

        issues: list[_ResolveIssue] = []
        if not company_name:
            issues.append(_ResolveIssue("company_name", "公司名称"))
        if not real_name:
            issues.append(_ResolveIssue("real_name", "联系人"))
        if not password:
            issues.append(_ResolveIssue("password", "初始密码"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能开通客户公司。",
                    f"缺少：{missing_text}",
                    "请告诉我公司名称、联系人和初始密码；也可以补充登录账号、手机号、开通状态和试用天数。",
                ]
            )

        try:
            created = await PlatformService(self.db, self.current_user).create_company(
                PlatformCompanyCreate(
                    company_name=company_name,
                    username=username,
                    phone=phone,
                    password=password,
                    real_name=real_name,
                    access_status=access_status,
                    trial_days=trial_days,
                    trial_ends_at=trial_ends_at,
                    note=note,
                )
            )
        except (BadRequestError, ValueError) as exc:
            detail = getattr(exc, "detail", str(exc))
            return f"开通客户公司失败：{detail}"

        lines = [
            f"已开通客户公司 {created.company_name or company_name}。",
            f"管理员账号：{created.username}",
            f"管理员姓名：{created.real_name}",
            f"开通状态：{created.access.status}",
        ]
        if created.phone:
            lines.append(f"手机号：{created.phone}")
        if created.access.trial_ends_at:
            lines.append(f"试用截止：{created.access.trial_ends_at.strftime('%Y-%m-%d')}")
        lines.append("初始密码已设置，不会在结果中回显。")
        return "\n".join(lines)

    async def update_platform_company(self, arguments: dict[str, Any]) -> str:
        if not self.current_user.is_platform_admin:
            return "只有平台管理员可以更新客户公司。"

        company_id = _coerce_uuid(arguments.get("company_id"))
        query = _normalize_optional_text(arguments.get("query"))
        company_name = _normalize_optional_text(arguments.get("company_name"))
        access_status = _normalize_company_access_status(arguments.get("access_status"))
        trial_ends_at = arguments.get("trial_ends_at")
        note = _normalize_optional_text(arguments.get("note"))

        issues: list[_ResolveIssue] = []
        if company_id is None and not query:
            issues.append(_ResolveIssue("query", "要修改的客户公司"))
        if not any([company_name, access_status, trial_ends_at, note is not None]):
            issues.append(_ResolveIssue("updates", "要修改的客户公司内容"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新客户公司。",
                    f"缺少：{missing_text}",
                    "请告诉我要修改哪家公司，以及要改公司名称、开通状态、试用截止时间还是备注。",
                ]
            )

        resolved = await self._resolve_platform_company(company_id=company_id, query=query)
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新客户公司。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的公司名称、登录账号、联系人或手机号后再试。",
                ]
            )

        try:
            updated = await PlatformService(self.db, self.current_user).update_company(
                resolved.id,
                PlatformCompanyUpdate(
                    company_name=company_name,
                    access_status=access_status,
                    trial_ends_at=trial_ends_at,
                    note=note,
                ),
            )
        except BadRequestError as exc:
            return f"更新客户公司失败：{exc.detail}"

        lines = [f"已更新客户公司 {updated.company_name or resolved.company_name or updated.username}。"]
        if company_name is not None and company_name != resolved.company_name:
            lines.append(f"公司名称：{resolved.company_name or '未设置'} -> {updated.company_name or '未设置'}")
        if access_status is not None and access_status != resolved.access.status:
            lines.append(f"开通状态：{resolved.access.status} -> {updated.access.status}")
        if trial_ends_at is not None:
            old_trial = resolved.access.trial_ends_at.strftime("%Y-%m-%d") if resolved.access.trial_ends_at else "未设置"
            new_trial = updated.access.trial_ends_at.strftime("%Y-%m-%d") if updated.access.trial_ends_at else "未设置"
            lines.append(f"试用截止：{old_trial} -> {new_trial}")
        if note is not None and note != resolved.access.note:
            lines.append(f"备注：{resolved.access.note or '未设置'} -> {updated.access.note or '未设置'}")
        if len(lines) == 1:
            lines.append("这次提交后客户公司资料没有发生变化。")
        return "\n".join(lines)

    async def reset_platform_company_admin_password(self, arguments: dict[str, Any]) -> str:
        if not self.current_user.is_platform_admin:
            return "只有平台管理员可以重置客户公司管理员密码。"

        company_id = _coerce_uuid(arguments.get("company_id"))
        query = _normalize_optional_text(arguments.get("query"))
        password = _normalize_optional_text(arguments.get("password"))

        issues: list[_ResolveIssue] = []
        if company_id is None and not query:
            issues.append(_ResolveIssue("query", "要重置密码的客户公司"))
        if not password:
            issues.append(_ResolveIssue("password", "新密码"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能重置客户公司管理员密码。",
                    f"缺少：{missing_text}",
                    "请告诉我要重置哪家客户公司的管理员密码，以及要设置的新密码。",
                ]
            )

        resolved = await self._resolve_platform_company(company_id=company_id, query=query)
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能重置客户公司管理员密码。",
                    f"缺少或无法确认：{resolved.message}",
                    "请换一个更准确的公司名称、登录账号、联系人或手机号后再试。",
                ]
            )

        try:
            await PlatformService(self.db, self.current_user).reset_admin_password(
                resolved.id,
                PlatformAdminPasswordReset(password=password),
            )
        except BadRequestError as exc:
            return f"重置客户公司管理员密码失败：{exc.detail}"

        return "\n".join(
            [
                f"已重置客户公司 {resolved.company_name or resolved.username} 的管理员密码。",
                f"管理员账号：{resolved.username}",
                "新密码已设置，不会在结果中回显。",
            ]
        )

    async def _resolve_platform_company(
        self,
        *,
        company_id: uuid.UUID | None,
        query: str | None,
    ) -> PlatformCompanyOut | _ResolveIssue:
        if company_id is not None:
            response = await PlatformService(self.db, self.current_user).list_companies(limit=200)
            for item in response.items:
                if item.id == company_id or item.admin_user_id == company_id:
                    return item
            return _ResolveIssue("company", "没找到这个客户公司")

        normalized_query = _normalize_optional_text(query)
        if not normalized_query:
            return _ResolveIssue("company", "要处理的客户公司")

        response = await PlatformService(self.db, self.current_user).list_companies(
            search=normalized_query,
            limit=20,
        )
        if not response.items:
            return _ResolveIssue("company", f"没找到“{normalized_query}”相关客户公司")
        normalized = _normalize_match_text(normalized_query)
        exact_matches = [
            item
            for item in response.items
            if normalized
            in {
                _normalize_match_text(item.company_name),
                _normalize_match_text(item.username),
                _normalize_match_text(item.real_name),
                _normalize_match_text(item.phone),
                _normalize_match_text(str(item.id)),
            }
        ]
        candidates = exact_matches or list(response.items)
        if len(candidates) > 1:
            names = "、".join((item.company_name or item.username) for item in candidates[:5])
            return _ResolveIssue("company", f"匹配到多个客户公司：{names}")
        return candidates[0]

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
                "这只是草稿。如需确认下单，可以告诉我确认这张采购草稿。",
            ]
        )

    async def update_purchase_order_draft(self, arguments: dict[str, Any]) -> str:
        order_no = _normalize_optional_text(arguments.get("order_no"))
        query = _normalize_purchase_order_draft_update_query(arguments.get("query"))
        supplier_name = _normalize_optional_text(arguments.get("supplier_name"))
        remark = _normalize_optional_text(arguments.get("remark"))
        raw_items = arguments.get("items") if isinstance(arguments.get("items"), list) else []

        issues: list[_ResolveIssue] = []
        if not order_no and not query:
            issues.append(_ResolveIssue("order", "要修改的采购草稿或单号"))
        if not supplier_name and remark is None and not raw_items:
            issues.append(_ResolveIssue("updates", "要修改的内容"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新采购草稿。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要修改哪张采购草稿，以及要改供应商、数量、进价、备注还是采购明细。",
                ]
            )

        resolved_order = await self._resolve_purchase_order_draft_for_update(order_no=order_no, query=query)
        if isinstance(resolved_order, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新采购草稿。",
                    f"缺少或无法确认：{resolved_order.message}",
                    "请补充明确的采购单号、供应商或车型关键词。",
                ]
            )

        payload_or_issue = await self._build_purchase_order_draft_update_payload(
            resolved_order,
            supplier_name=supplier_name,
            remark=remark,
            raw_items=raw_items,
        )
        if isinstance(payload_or_issue, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新采购草稿。",
                    f"缺少或无法确认：{payload_or_issue.message}",
                    "请补充更明确的车型、颜色、数量或进价。",
                ]
            )

        try:
            order = await PurchaseOrderService(self.db, self.current_user).update_draft(
                resolved_order.id,
                payload_or_issue,
            )
        except (BadRequestError, NotFoundError) as exc:
            return f"更新采购草稿失败：{exc.detail}"

        return "\n".join(
            [
                f"已更新采购下单草稿 {order.order_no}。",
                f"供应商：{order.supplier_name or '未填写'}",
                f"数量：{order.total_quantity} 辆",
                f"金额：{_format_money(order.total_amount)} 元",
                "这仍是草稿，不会确认下单。如需正式下单，可以告诉我确认这张采购草稿。",
            ]
        )

    async def confirm_purchase_order(self, arguments: dict[str, Any]) -> str:
        order_no = _normalize_optional_text(arguments.get("order_no"))
        query = _normalize_purchase_order_confirm_query(arguments.get("query"))

        if not order_no and not query:
            return "\n".join(
                [
                    "还不能确认采购下单。",
                    "缺少或无法确认：要确认的采购下单草稿或单号",
                    "请告诉我要确认哪张采购草稿，可以提供单号、供应商或车型关键词。",
                ]
            )

        resolved = await self._resolve_purchase_order_draft_for_confirm(order_no=order_no, query=query)
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能确认采购下单。",
                    f"缺少或无法确认：{resolved.message}",
                    "请补充明确的采购单号、供应商或车型关键词。",
                ]
            )

        try:
            order = await PurchaseOrderService(self.db, self.current_user).confirm_existing(resolved.id)
        except (BadRequestError, NotFoundError) as exc:
            return f"确认采购下单失败：{exc.detail}"

        return "\n".join(
            [
                f"已确认采购下单 {order.order_no}。",
                f"供应商：{order.supplier_name or '未填写'}",
                f"数量：{order.total_quantity} 辆",
                f"金额：{_format_money(order.total_amount)} 元",
                f"状态：{order.status}",
                "已生成未结清应付记录。",
            ]
        )

    async def create_stock_in_draft(self, arguments: dict[str, Any]) -> str:
        supplier_name = _normalize_optional_text(arguments.get("supplier_name"))
        warehouse_name = _normalize_optional_text(arguments.get("warehouse_name"))
        raw_items = arguments.get("items") if isinstance(arguments.get("items"), list) else []

        issues: list[_ResolveIssue] = []
        if not supplier_name:
            issues.append(_ResolveIssue("supplier_name", "供应商"))
        if not raw_items:
            issues.append(_ResolveIssue("items", "入库明细"))

        resolved_items: list[_ResolvedStockInDraftItem] = []
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                issues.append(_ResolveIssue("items", "入库明细格式"))
                continue
            resolved = await self._resolve_stock_in_item(raw_item)
            if isinstance(resolved, _ResolveIssue):
                issues.append(resolved)
                continue
            resolved_items.append(resolved)

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能创建入库草稿。",
                    f"缺少或无法确认：{missing_text}",
                    "请补充后我再生成草稿。",
                ]
            )

        payload = StockInOrderUpsert(
            supplier_name=supplier_name,
            warehouse_name=warehouse_name,
            items=[
                StockInOrderItemInput(
                    sku_id=item.sku_id,
                    quantity=item.quantity,
                    unit_cost=item.unit_cost,
                    frame_numbers=item.frame_numbers,
                )
                for item in resolved_items
            ],
        )
        try:
            order = await StockInService(self.db, self.current_user).create_draft(payload)
        except BadRequestError as exc:
            return f"创建入库草稿失败：{exc.detail}"

        lines = [
            f"已创建入库草稿 {order.order_no}。",
            f"供应商：{order.supplier_name or '未填写'}",
            f"仓库：{order.warehouse_name}",
            f"经办人：{order.handler_name or '未填写'}",
            f"数量：{order.total_quantity} 辆",
            f"金额：{_format_money(order.total_amount)} 元",
            "这只是草稿，不会增加库存。如需正式入库，可以告诉我确认这张入库草稿。",
        ]
        if any(_stock_in_item_needs_more_frame_numbers(item) for item in order.items):
            lines.append("确认入库前还需要补齐车架号。")
        return "\n".join(lines)

    async def update_stock_in_draft(self, arguments: dict[str, Any]) -> str:
        order_no = _normalize_optional_text(arguments.get("order_no"))
        query = _normalize_stock_in_draft_update_query(arguments.get("query"))
        supplier_name = _normalize_optional_text(arguments.get("supplier_name"))
        warehouse_name = _normalize_optional_text(arguments.get("warehouse_name"))
        raw_items = arguments.get("items") if isinstance(arguments.get("items"), list) else []

        issues: list[_ResolveIssue] = []
        if not order_no and not query:
            issues.append(_ResolveIssue("order", "要修改的入库草稿或单号"))
        if not supplier_name and not warehouse_name and not raw_items:
            issues.append(_ResolveIssue("updates", "要修改的内容"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新入库草稿。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要修改哪张入库草稿，以及要改供应商、仓库、数量、进价还是补车架号。",
                ]
            )

        resolved_order = await self._resolve_stock_in_draft_for_update(order_no=order_no, query=query)
        if isinstance(resolved_order, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新入库草稿。",
                    f"缺少或无法确认：{resolved_order.message}",
                    "请补充明确的入库单号、供应商或车型关键词。",
                ]
            )

        payload_or_issue = await self._build_stock_in_draft_update_payload(
            resolved_order,
            supplier_name=supplier_name,
            warehouse_name=warehouse_name,
            raw_items=raw_items,
        )
        if isinstance(payload_or_issue, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新入库草稿。",
                    f"缺少或无法确认：{payload_or_issue.message}",
                    "请补充更明确的车型、颜色、数量或车架号。",
                ]
            )

        try:
            order = await StockInService(self.db, self.current_user).update_draft(
                resolved_order.id,
                payload_or_issue,
            )
        except (BadRequestError, NotFoundError) as exc:
            return f"更新入库草稿失败：{exc.detail}"

        lines = [
            f"已更新入库草稿 {order.order_no}。",
            f"供应商：{order.supplier_name or '未填写'}",
            f"仓库：{order.warehouse_name}",
            f"经办人：{order.handler_name or '未填写'}",
            f"数量：{order.total_quantity} 辆",
            f"金额：{_format_money(order.total_amount)} 元",
            "这仍是草稿，不会增加库存。如需正式入库，可以告诉我确认这张入库草稿。",
        ]
        if any(_stock_in_item_needs_more_frame_numbers(item) for item in order.items):
            lines.append("确认入库前还需要补齐车架号。")
        return "\n".join(lines)

    async def confirm_stock_in_order(self, arguments: dict[str, Any]) -> str:
        order_no = _normalize_optional_text(arguments.get("order_no"))
        query = _normalize_stock_in_confirm_query(arguments.get("query"))

        if not order_no and not query:
            return "\n".join(
                [
                    "还不能确认入库。",
                    "缺少或无法确认：要确认的入库草稿或单号",
                    "请告诉我要确认哪张入库草稿，可以提供单号、供应商或车型关键词。",
                ]
            )

        resolved = await self._resolve_stock_in_draft_for_confirm(order_no=order_no, query=query)
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能确认入库。",
                    f"缺少或无法确认：{resolved.message}",
                    "请补充明确的入库单号、供应商或车型关键词。",
                ]
            )

        try:
            order = await StockInService(self.db, self.current_user).confirm_existing(resolved.id)
        except (BadRequestError, NotFoundError) as exc:
            return f"确认入库失败：{exc.detail}"

        return "\n".join(
            [
                f"已确认入库 {order.order_no}。",
                f"供应商：{order.supplier_name or '未填写'}",
                f"仓库：{order.warehouse_name}",
                f"数量：{order.total_quantity} 辆",
                f"金额：{_format_money(order.total_amount)} 元",
                f"状态：{order.status}",
                "已增加库存，并写入车架号台账。",
            ]
        )

    async def mark_purchase_order_inbound(self, arguments: dict[str, Any]) -> str:
        order_no = _normalize_optional_text(arguments.get("order_no"))
        query = _normalize_purchase_order_mark_inbound_query(arguments.get("query"))

        if not order_no and not query:
            return "\n".join(
                [
                    "还不能标记采购单已入库。",
                    "缺少或无法确认：要标记已入库的采购单或单号",
                    "请告诉我要标记哪张采购单，可以提供单号、供应商或车型关键词。",
                ]
            )

        resolved = await self._resolve_purchase_order_for_mark_inbound(order_no=order_no, query=query)
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能标记采购单已入库。",
                    f"缺少或无法确认：{resolved.message}",
                    "请补充明确的采购单号、供应商或车型关键词。",
                ]
            )

        try:
            order = await PurchaseOrderService(self.db, self.current_user).mark_inbound(resolved.id)
        except (BadRequestError, NotFoundError) as exc:
            return f"标记采购单已入库失败：{exc.detail}"

        return "\n".join(
            [
                f"已标记采购单 {order.order_no} 为已入库。",
                f"供应商：{order.supplier_name or '未填写'}",
                f"数量：{order.total_quantity} 辆",
                f"金额：{_format_money(order.total_amount)} 元",
                f"状态：{order.status}",
                "本操作只更新采购下单状态；如需登记实际库存，请使用入库单或拍照入库。",
            ]
        )

    async def create_purchase_return_draft(self, arguments: dict[str, Any]) -> str:
        supplier_name = _normalize_optional_text(arguments.get("supplier_name"))
        warehouse_name = _normalize_optional_text(arguments.get("warehouse_name"))
        remark = _normalize_optional_text(arguments.get("remark"))
        raw_items = arguments.get("items") if isinstance(arguments.get("items"), list) else []

        issues: list[_ResolveIssue] = []
        if not supplier_name:
            issues.append(_ResolveIssue("supplier_name", "供应商"))
        if not raw_items:
            issues.append(_ResolveIssue("items", "退货明细"))

        resolved_items: list[_ResolvedPurchaseReturnDraftItem] = []
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                issues.append(_ResolveIssue("items", "退货明细格式"))
                continue
            resolved = await self._resolve_purchase_return_item(raw_item)
            if isinstance(resolved, _ResolveIssue):
                issues.append(resolved)
                continue
            resolved_items.append(resolved)

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能创建采购退货草稿。",
                    f"缺少或无法确认：{missing_text}",
                    "请补充后我再生成草稿。",
                ]
            )

        payload = PurchaseReturnOrderUpsert(
            supplier_name=supplier_name,
            warehouse_name=warehouse_name,
            remark=remark,
            items=[
                PurchaseReturnOrderItemInput(
                    sku_id=item.sku_id,
                    quantity=item.quantity,
                    unit_cost=item.unit_cost,
                    frame_numbers=item.frame_numbers,
                    remark=item.remark,
                )
                for item in resolved_items
            ],
        )
        order = await PurchaseReturnService(self.db, self.current_user).create_draft(payload)
        return "\n".join(
            [
                f"已创建采购退货草稿 {order.order_no}。",
                f"供应商：{order.supplier_name or '未填写'}",
                f"仓库：{order.warehouse_name}",
                f"数量：{order.total_quantity} 辆",
                f"金额：{order.total_amount} 元",
                "这只是草稿。如需确认退货，可以告诉我确认这张采购退货草稿。",
            ]
        )

    async def update_purchase_return_draft(self, arguments: dict[str, Any]) -> str:
        order_no = _normalize_optional_text(arguments.get("order_no"))
        query = _normalize_purchase_return_draft_update_query(arguments.get("query"))
        supplier_name = _normalize_optional_text(arguments.get("supplier_name"))
        warehouse_name = _normalize_optional_text(arguments.get("warehouse_name"))
        remark = _normalize_optional_text(arguments.get("remark"))
        raw_items = arguments.get("items") if isinstance(arguments.get("items"), list) else []

        issues: list[_ResolveIssue] = []
        if not order_no and not query:
            issues.append(_ResolveIssue("order", "要修改的采购退货草稿或单号"))
        if not supplier_name and not warehouse_name and remark is None and not raw_items:
            issues.append(_ResolveIssue("updates", "要修改的内容"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新采购退货草稿。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要修改哪张采购退货草稿，以及要改供应商、仓库、数量、进价、车架号还是退货明细。",
                ]
            )

        resolved_order = await self._resolve_purchase_return_draft_for_update(order_no=order_no, query=query)
        if isinstance(resolved_order, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新采购退货草稿。",
                    f"缺少或无法确认：{resolved_order.message}",
                    "请补充明确的采购退货单号、供应商或车型关键词。",
                ]
            )

        payload_or_issue = await self._build_purchase_return_draft_update_payload(
            resolved_order,
            supplier_name=supplier_name,
            warehouse_name=warehouse_name,
            remark=remark,
            raw_items=raw_items,
        )
        if isinstance(payload_or_issue, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新采购退货草稿。",
                    f"缺少或无法确认：{payload_or_issue.message}",
                    "请补充更明确的车型、颜色、数量、进价或车架号。",
                ]
            )

        try:
            order = await PurchaseReturnService(self.db, self.current_user).update_draft(
                resolved_order.id,
                payload_or_issue,
            )
        except (BadRequestError, NotFoundError) as exc:
            return f"更新采购退货草稿失败：{exc.detail}"

        return "\n".join(
            [
                f"已更新采购退货草稿 {order.order_no}。",
                f"供应商：{order.supplier_name or '未填写'}",
                f"仓库：{order.warehouse_name}",
                f"数量：{order.total_quantity} 辆",
                f"金额：{_format_money(order.total_amount)} 元",
                "这仍是草稿，不会确认退货、不扣库存。如需正式退货，可以告诉我确认这张采购退货草稿。",
            ]
        )

    async def confirm_purchase_return_order(self, arguments: dict[str, Any]) -> str:
        order_no = _normalize_optional_text(arguments.get("order_no"))
        query = _normalize_purchase_return_confirm_query(arguments.get("query"))

        if not order_no and not query:
            return "\n".join(
                [
                    "还不能确认采购退货。",
                    "缺少或无法确认：要确认的采购退货草稿或单号",
                    "请告诉我要确认哪张采购退货草稿，可以提供单号、供应商或车型关键词。",
                ]
            )

        resolved = await self._resolve_purchase_return_draft_for_confirm(order_no=order_no, query=query)
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能确认采购退货。",
                    f"缺少或无法确认：{resolved.message}",
                    "请补充明确的采购退货单号、供应商或车型关键词。",
                ]
            )

        try:
            order = await PurchaseReturnService(self.db, self.current_user).confirm_existing(resolved.id)
        except (BadRequestError, NotFoundError) as exc:
            return f"确认采购退货失败：{exc.detail}"

        return "\n".join(
            [
                f"已确认采购退货 {order.order_no}。",
                f"供应商：{order.supplier_name or '未填写'}",
                f"仓库：{order.warehouse_name}",
                f"数量：{order.total_quantity} 辆",
                f"金额：{_format_money(order.total_amount)} 元",
                f"状态：{order.status}",
                "已扣减库存，并生成未结清应收退款记录。",
            ]
        )

    async def create_purchase_exchange_draft(self, arguments: dict[str, Any]) -> str:
        supplier_name = _normalize_optional_text(arguments.get("supplier_name"))
        warehouse_name = _normalize_optional_text(arguments.get("warehouse_name"))
        remark = _normalize_optional_text(arguments.get("remark"))
        raw_items = arguments.get("items") if isinstance(arguments.get("items"), list) else []

        issues: list[_ResolveIssue] = []
        if not supplier_name:
            issues.append(_ResolveIssue("supplier_name", "供应商"))
        if not raw_items:
            issues.append(_ResolveIssue("items", "换货明细"))

        resolved_items: list[_ResolvedPurchaseExchangeDraftItem] = []
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                issues.append(_ResolveIssue("items", "换货明细格式"))
                continue
            resolved = await self._resolve_purchase_exchange_item(raw_item)
            if isinstance(resolved, _ResolveIssue):
                issues.append(resolved)
                continue
            resolved_items.append(resolved)

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能创建采购换货草稿。",
                    f"缺少或无法确认：{missing_text}",
                    "请补充后我再生成草稿。",
                ]
            )

        payload = PurchaseExchangeOrderUpsert(
            supplier_name=supplier_name,
            warehouse_name=warehouse_name,
            remark=remark,
            items=[
                PurchaseExchangeOrderItemInput(
                    from_sku_id=item.from_sku_id,
                    to_sku_id=item.to_sku_id,
                    quantity=item.quantity,
                    difference_amount=item.difference_amount,
                    remark=item.remark,
                )
                for item in resolved_items
            ],
        )
        order = await PurchaseExchangeService(self.db, self.current_user).create_draft(payload)
        return "\n".join(
            [
                f"已创建采购换货草稿 {order.order_no}。",
                f"供应商：{order.supplier_name or '未填写'}",
                f"仓库：{order.warehouse_name}",
                f"数量：{order.total_quantity} 辆",
                f"差额：{order.total_difference_amount} 元",
                "这只是草稿。如需确认换货，可以告诉我确认这张采购换货草稿。",
            ]
        )

    async def update_purchase_exchange_draft(self, arguments: dict[str, Any]) -> str:
        order_no = _normalize_optional_text(arguments.get("order_no"))
        query = _normalize_purchase_exchange_draft_update_query(arguments.get("query"))
        supplier_name = _normalize_optional_text(arguments.get("supplier_name"))
        warehouse_name = _normalize_optional_text(arguments.get("warehouse_name"))
        remark = _normalize_optional_text(arguments.get("remark"))
        raw_items = arguments.get("items") if isinstance(arguments.get("items"), list) else []

        issues: list[_ResolveIssue] = []
        if not order_no and not query:
            issues.append(_ResolveIssue("order", "要修改的采购换货草稿或单号"))
        if not supplier_name and not warehouse_name and remark is None and not raw_items:
            issues.append(_ResolveIssue("updates", "要修改的内容"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新采购换货草稿。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要修改哪张采购换货草稿，以及要改供应商、仓库、数量、差额、换出车型还是换入车型。",
                ]
            )

        resolved_order = await self._resolve_purchase_exchange_draft_for_update(order_no=order_no, query=query)
        if isinstance(resolved_order, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新采购换货草稿。",
                    f"缺少或无法确认：{resolved_order.message}",
                    "请补充明确的采购换货单号、供应商或车型关键词。",
                ]
            )

        payload_or_issue = await self._build_purchase_exchange_draft_update_payload(
            resolved_order,
            supplier_name=supplier_name,
            warehouse_name=warehouse_name,
            remark=remark,
            raw_items=raw_items,
        )
        if isinstance(payload_or_issue, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新采购换货草稿。",
                    f"缺少或无法确认：{payload_or_issue.message}",
                    "请补充更明确的换出车型、换入车型、颜色、数量或差额。",
                ]
            )

        try:
            order = await PurchaseExchangeService(self.db, self.current_user).update_draft(
                resolved_order.id,
                payload_or_issue,
            )
        except (BadRequestError, NotFoundError) as exc:
            return f"更新采购换货草稿失败：{exc.detail}"

        return "\n".join(
            [
                f"已更新采购换货草稿 {order.order_no}。",
                f"供应商：{order.supplier_name or '未填写'}",
                f"仓库：{order.warehouse_name}",
                f"数量：{order.total_quantity} 辆",
                f"差额：{_format_money(order.total_difference_amount)} 元",
                "这仍是草稿，不会确认换货、不调整库存。如需正式换货，可以告诉我确认这张采购换货草稿。",
            ]
        )

    async def confirm_purchase_exchange_order(self, arguments: dict[str, Any]) -> str:
        order_no = _normalize_optional_text(arguments.get("order_no"))
        query = _normalize_purchase_exchange_confirm_query(arguments.get("query"))

        if not order_no and not query:
            return "\n".join(
                [
                    "还不能确认采购换货。",
                    "缺少或无法确认：要确认的采购换货草稿或单号",
                    "请告诉我要确认哪张采购换货草稿，可以提供单号、供应商或车型关键词。",
                ]
            )

        resolved = await self._resolve_purchase_exchange_draft_for_confirm(order_no=order_no, query=query)
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能确认采购换货。",
                    f"缺少或无法确认：{resolved.message}",
                    "请补充明确的采购换货单号、供应商或车型关键词。",
                ]
            )

        try:
            order = await PurchaseExchangeService(self.db, self.current_user).confirm_existing(resolved.id)
        except (BadRequestError, NotFoundError) as exc:
            return f"确认采购换货失败：{exc.detail}"

        lines = [
            f"已确认采购换货 {order.order_no}。",
            f"供应商：{order.supplier_name or '未填写'}",
            f"仓库：{order.warehouse_name}",
            f"数量：{order.total_quantity} 辆",
            f"差额：{_format_money(order.total_difference_amount)} 元",
            f"状态：{order.status}",
            "已调整换出/换入库存。",
        ]
        if order.total_difference_amount != 0:
            lines.append("已按差额生成未结清补退差额记录。")
        return "\n".join(lines)

    async def create_stock_out_draft(self, arguments: dict[str, Any]) -> str | AssistantDraftToolResult:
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
                    frame_numbers=item.frame_numbers,
                    remark=item.remark,
                )
                for item in resolved_items
            ],
        )
        order = await StockOutService(self.db, self.current_user).create_draft(payload)
        return _build_stock_out_draft_tool_result(
            order=order,
            operation="created",
            message="\n".join(
                [
                    f"已创建销售出库草稿 {order.order_no}。",
                    f"客户：{order.customer_name or '未填写'}",
                    f"类型：{order.outbound_type}",
                    f"数量：{order.total_quantity} 辆",
                    f"金额：{order.total_amount} 元",
                    "这只是草稿。如需确认出库，可以告诉我确认这张销售出库草稿。",
                ]
            ),
        )

    async def update_stock_out_draft(self, arguments: dict[str, Any]) -> str | AssistantDraftToolResult:
        order_no = _normalize_optional_text(arguments.get("order_no"))
        query = _normalize_stock_out_draft_update_query(arguments.get("query"))
        outbound_type = _normalize_optional_outbound_type(arguments.get("outbound_type"))
        customer_name = _normalize_optional_text(arguments.get("customer_name"))
        warehouse_name = _normalize_optional_text(arguments.get("warehouse_name"))
        remark = _normalize_optional_text(arguments.get("remark"))
        raw_items = arguments.get("items") if isinstance(arguments.get("items"), list) else []

        issues: list[_ResolveIssue] = []
        if not order_no and not query:
            issues.append(_ResolveIssue("order", "要修改的销售出库草稿或单号"))
        if not customer_name and not outbound_type and not warehouse_name and remark is None and not raw_items:
            issues.append(_ResolveIssue("updates", "要修改的内容"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新销售出库草稿。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要修改哪张出库草稿，以及要改客户、类型、数量、售价、车架号还是出库明细。",
                ]
            )

        resolved_order = await self._resolve_stock_out_draft_for_update(order_no=order_no, query=query)
        if isinstance(resolved_order, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新销售出库草稿。",
                    f"缺少或无法确认：{resolved_order.message}",
                    "请补充明确的出库单号、客户或车型关键词。",
                ]
            )

        payload_or_issue = await self._build_stock_out_draft_update_payload(
            resolved_order,
            outbound_type=outbound_type,
            customer_name=customer_name,
            warehouse_name=warehouse_name,
            remark=remark,
            raw_items=raw_items,
        )
        if isinstance(payload_or_issue, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新销售出库草稿。",
                    f"缺少或无法确认：{payload_or_issue.message}",
                    "请补充更明确的车型、颜色、数量、售价或车架号。",
                ]
            )

        try:
            order = await StockOutService(self.db, self.current_user).update_draft(
                resolved_order.id,
                payload_or_issue,
            )
        except (BadRequestError, NotFoundError) as exc:
            return f"更新销售出库草稿失败：{exc.detail}"

        return _build_stock_out_draft_tool_result(
            order=order,
            operation="updated",
            message="\n".join(
                [
                    f"已更新销售出库草稿 {order.order_no}。",
                    f"客户：{order.customer_name or '未填写'}",
                    f"类型：{order.outbound_type}",
                    f"仓库：{order.warehouse_name}",
                    f"数量：{order.total_quantity} 辆",
                    f"金额：{_format_money(order.total_amount)} 元",
                    "这仍是草稿，不会确认出库、不扣库存。如需正式出库，可以告诉我确认这张出库草稿。",
                ]
            ),
        )

    async def confirm_stock_out_order(self, arguments: dict[str, Any]) -> str:
        order_no = _normalize_optional_text(arguments.get("order_no"))
        query = _normalize_stock_out_confirm_query(arguments.get("query"))

        if not order_no and not query:
            return "\n".join(
                [
                    "还不能确认销售出库。",
                    "缺少或无法确认：要确认的销售出库草稿或单号",
                    "请告诉我要确认哪张出库草稿，可以提供单号、客户或车型关键词。",
                ]
            )

        resolved = await self._resolve_stock_out_draft_for_confirm(order_no=order_no, query=query)
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能确认销售出库。",
                    f"缺少或无法确认：{resolved.message}",
                    "请补充明确的出库单号、客户或车型关键词。",
                ]
            )

        try:
            order = await StockOutService(self.db, self.current_user).confirm_existing(resolved.id)
        except (BadRequestError, NotFoundError) as exc:
            return f"确认销售出库失败：{exc.detail}"

        return "\n".join(
            [
                f"已确认销售出库 {order.order_no}。",
                f"客户：{order.customer_name or '未填写'}",
                f"类型：{order.outbound_type}",
                f"数量：{order.total_quantity} 辆",
                f"金额：{_format_money(order.total_amount)} 元",
                f"状态：{order.status}",
            ]
        )

    async def create_sales_return_draft(self, arguments: dict[str, Any]) -> str:
        customer_name = _normalize_optional_text(arguments.get("customer_name"))
        business_type = _normalize_sales_business_type(arguments.get("business_type"))
        source_stock_out_order_id = _coerce_uuid(arguments.get("source_stock_out_order_id"))
        source_stock_out_order_no = _normalize_optional_text(arguments.get("source_stock_out_order_no"))
        warehouse_name = _normalize_optional_text(arguments.get("warehouse_name"))
        remark = _normalize_optional_text(arguments.get("remark"))
        raw_items = arguments.get("items") if isinstance(arguments.get("items"), list) else []

        issues: list[_ResolveIssue] = []
        if not customer_name:
            issues.append(_ResolveIssue("customer_name", "客户"))
        if not raw_items:
            issues.append(_ResolveIssue("items", "退货明细"))

        resolved_items: list[_ResolvedSalesReturnDraftItem] = []
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                issues.append(_ResolveIssue("items", "退货明细格式"))
                continue
            resolved = await self._resolve_sales_return_item(raw_item)
            if isinstance(resolved, _ResolveIssue):
                issues.append(resolved)
                continue
            resolved_items.append(resolved)

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能创建销售退货草稿。",
                    f"缺少或无法确认：{missing_text}",
                    "请补充后我再生成草稿。",
                ]
            )

        source_order = await self._resolve_source_stock_out_order_for_sales_change(
            source_stock_out_order_id=source_stock_out_order_id,
            source_stock_out_order_no=source_stock_out_order_no,
            customer_name=customer_name,
            business_type=business_type,
            source_sku_quantities=_sum_quantities_by_sku(
                (item.sku_id, item.quantity) for item in resolved_items
            ),
            frame_numbers=[frame for item in resolved_items for frame in item.frame_numbers],
            action_label="销售退货",
        )
        if isinstance(source_order, _ResolveIssue):
            return "\n".join(
                [
                    "还不能创建销售退货草稿。",
                    f"缺少或无法确认：{source_order.message}",
                    "请告诉我原销售出库单号，或补充唯一的退货车架号。",
                ]
            )

        filled_items = await self._fill_sales_return_source_frames(
            source_order=source_order,
            items=resolved_items,
        )
        if isinstance(filled_items, _ResolveIssue):
            return "\n".join(
                [
                    "还不能创建销售退货草稿。",
                    f"缺少或无法确认：{filled_items.message}",
                    "请补充明确的退货车架号后我再生成草稿。",
                ]
            )

        payload = SalesReturnOrderUpsert(
            business_type=business_type,
            source_stock_out_order_id=source_order.id,
            source_stock_out_order_no=source_order.order_no,
            customer_name=customer_name,
            warehouse_name=warehouse_name,
            remark=remark,
            items=[
                SalesReturnOrderItemInput(
                    sku_id=item.sku_id,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    frame_numbers=item.frame_numbers,
                    remark=item.remark,
                )
                for item in filled_items
            ],
        )
        order = await SalesReturnService(self.db, self.current_user).create_draft(payload)
        return "\n".join(
            [
                f"已创建销售退货草稿 {order.order_no}。",
                f"客户：{order.customer_name or '未填写'}",
                f"类型：{order.business_type}",
                f"仓库：{order.warehouse_name}",
                f"原出库单：{order.source_stock_out_order_no or '未填写'}",
                f"数量：{order.total_quantity} 辆",
                f"金额：{order.total_amount} 元",
                "这只是草稿。如需确认退货，可以告诉我确认这张销售退货草稿。",
            ]
        )

    async def update_sales_return_draft(self, arguments: dict[str, Any]) -> str:
        order_no = _normalize_optional_text(arguments.get("order_no"))
        query = _normalize_sales_return_draft_update_query(arguments.get("query"))
        business_type = _normalize_optional_sales_business_type(arguments.get("business_type"))
        source_stock_out_order_id = _coerce_uuid(arguments.get("source_stock_out_order_id"))
        source_stock_out_order_no = _normalize_optional_text(arguments.get("source_stock_out_order_no"))
        customer_name = _normalize_optional_text(arguments.get("customer_name"))
        warehouse_name = _normalize_optional_text(arguments.get("warehouse_name"))
        remark = _normalize_optional_text(arguments.get("remark"))
        raw_items = arguments.get("items") if isinstance(arguments.get("items"), list) else []

        issues: list[_ResolveIssue] = []
        if not order_no and not query:
            issues.append(_ResolveIssue("order", "要修改的销售退货草稿或单号"))
        if (
            not customer_name
            and not business_type
            and not warehouse_name
            and not source_stock_out_order_id
            and not source_stock_out_order_no
            and remark is None
            and not raw_items
        ):
            issues.append(_ResolveIssue("updates", "要修改的内容"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新销售退货草稿。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要修改哪张销售退货草稿，以及要改客户、类型、原出库单、数量、售价、车架号还是退货明细。",
                ]
            )

        resolved_order = await self._resolve_sales_return_draft_for_update(order_no=order_no, query=query)
        if isinstance(resolved_order, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新销售退货草稿。",
                    f"缺少或无法确认：{resolved_order.message}",
                    "请补充明确的销售退货单号、客户或车型关键词。",
                ]
            )

        payload_or_issue = await self._build_sales_return_draft_update_payload(
            resolved_order,
            business_type=business_type,
            source_stock_out_order_id=source_stock_out_order_id,
            source_stock_out_order_no=source_stock_out_order_no,
            customer_name=customer_name,
            warehouse_name=warehouse_name,
            remark=remark,
            raw_items=raw_items,
        )
        if isinstance(payload_or_issue, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新销售退货草稿。",
                    f"缺少或无法确认：{payload_or_issue.message}",
                    "请补充更明确的车型、颜色、数量、售价或车架号。",
                ]
            )

        try:
            order = await SalesReturnService(self.db, self.current_user).update_draft(
                resolved_order.id,
                payload_or_issue,
            )
        except (BadRequestError, NotFoundError) as exc:
            return f"更新销售退货草稿失败：{exc.detail}"

        return "\n".join(
            [
                f"已更新销售退货草稿 {order.order_no}。",
                f"客户：{order.customer_name or '未填写'}",
                f"类型：{order.business_type}",
                f"仓库：{order.warehouse_name}",
                f"原出库单：{order.source_stock_out_order_no or '未填写'}",
                f"数量：{order.total_quantity} 辆",
                f"金额：{_format_money(order.total_amount)} 元",
                "这仍是草稿，不会确认退货、不回库存。如需正式退货，可以告诉我确认这张销售退货草稿。",
            ]
        )

    async def confirm_sales_return_order(self, arguments: dict[str, Any]) -> str:
        order_no = _normalize_optional_text(arguments.get("order_no"))
        query = _normalize_sales_return_confirm_query(arguments.get("query"))

        if not order_no and not query:
            return "\n".join(
                [
                    "还不能确认销售退货。",
                    "缺少或无法确认：要确认的销售退货草稿或单号",
                    "请告诉我要确认哪张销售退货草稿，可以提供单号、客户或车型关键词。",
                ]
            )

        resolved = await self._resolve_sales_return_draft_for_confirm(order_no=order_no, query=query)
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能确认销售退货。",
                    f"缺少或无法确认：{resolved.message}",
                    "请补充明确的销售退货单号、客户或车型关键词。",
                ]
            )

        try:
            order = await SalesReturnService(self.db, self.current_user).confirm_existing(resolved.id)
        except (BadRequestError, NotFoundError) as exc:
            return f"确认销售退货失败：{exc.detail}"

        return "\n".join(
            [
                f"已确认销售退货 {order.order_no}。",
                f"客户：{order.customer_name or '未填写'}",
                f"类型：{order.business_type}",
                f"仓库：{order.warehouse_name}",
                f"数量：{order.total_quantity} 辆",
                f"金额：{_format_money(order.total_amount)} 元",
                f"状态：{order.status}",
                "已回库存，并生成未结清应退货款记录。",
            ]
        )

    async def create_sales_exchange_draft(self, arguments: dict[str, Any]) -> str:
        customer_name = _normalize_optional_text(arguments.get("customer_name"))
        business_type = _normalize_sales_business_type(arguments.get("business_type"))
        warehouse_name = _normalize_optional_text(arguments.get("warehouse_name"))
        source_stock_out_order_id = _coerce_uuid(arguments.get("source_stock_out_order_id"))
        source_stock_out_order_no = _normalize_optional_text(arguments.get("source_stock_out_order_no"))
        remark = _normalize_optional_text(arguments.get("remark"))
        raw_items = arguments.get("items") if isinstance(arguments.get("items"), list) else []

        issues: list[_ResolveIssue] = []
        if not customer_name:
            issues.append(_ResolveIssue("customer_name", "客户"))
        if not raw_items:
            issues.append(_ResolveIssue("items", "换货明细"))

        resolved_items: list[_ResolvedSalesExchangeDraftItem] = []
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                issues.append(_ResolveIssue("items", "换货明细格式"))
                continue
            resolved = await self._resolve_sales_exchange_item(raw_item)
            if isinstance(resolved, _ResolveIssue):
                issues.append(resolved)
                continue
            resolved_items.append(resolved)

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能创建销售换货草稿。",
                    f"缺少或无法确认：{missing_text}",
                    "请补充后我再生成草稿。",
                ]
            )

        source_order = await self._resolve_source_stock_out_order_for_sales_change(
            source_stock_out_order_id=source_stock_out_order_id,
            source_stock_out_order_no=source_stock_out_order_no,
            customer_name=customer_name,
            business_type=business_type,
            source_sku_quantities=_sum_quantities_by_sku(
                (item.from_sku_id, item.quantity) for item in resolved_items
            ),
            frame_numbers=[frame for item in resolved_items for frame in item.frame_numbers],
            action_label="销售换货",
        )
        if isinstance(source_order, _ResolveIssue):
            return "\n".join(
                [
                    "还不能创建销售换货草稿。",
                    f"缺少或无法确认：{source_order.message}",
                    "请告诉我原销售出库单号，或补充唯一的换出车架号。",
                ]
            )

        filled_items = await self._fill_sales_exchange_frame_numbers(
            source_order=source_order,
            items=resolved_items,
        )
        if isinstance(filled_items, _ResolveIssue):
            return "\n".join(
                [
                    "还不能创建销售换货草稿。",
                    f"缺少或无法确认：{filled_items.message}",
                    "请补充明确的换出和换入车架号后我再生成草稿。",
                ]
            )

        payload = SalesExchangeOrderUpsert(
            business_type=business_type,
            source_stock_out_order_id=source_order.id,
            source_stock_out_order_no=source_order.order_no,
            customer_name=customer_name,
            warehouse_name=warehouse_name,
            remark=remark,
            items=[
                SalesExchangeOrderItemInput(
                    from_sku_id=item.from_sku_id,
                    to_sku_id=item.to_sku_id,
                    quantity=item.quantity,
                    frame_numbers=item.frame_numbers,
                    to_frame_numbers=item.to_frame_numbers,
                    difference_amount=item.difference_amount,
                    remark=item.remark,
                )
                for item in filled_items
            ],
        )
        order = await SalesExchangeService(self.db, self.current_user).create_draft(payload)
        lines = [
            f"已创建销售换货草稿 {order.order_no}。",
            f"客户：{order.customer_name or '未填写'}",
            f"类型：{order.business_type}",
            f"仓库：{order.warehouse_name}",
            f"数量：{order.total_quantity} 辆",
            f"差额：{order.total_difference_amount} 元",
        ]
        if order.source_stock_out_order_no:
            lines.append(f"原出库单：{order.source_stock_out_order_no}")
        lines.append("这只是草稿。如需确认换货，可以告诉我确认这张销售换货草稿。")
        return "\n".join(lines)

    async def update_sales_exchange_draft(self, arguments: dict[str, Any]) -> str:
        order_no = _normalize_optional_text(arguments.get("order_no"))
        query = _normalize_sales_exchange_draft_update_query(arguments.get("query"))
        business_type = _normalize_optional_sales_business_type(arguments.get("business_type"))
        source_stock_out_order_id = _coerce_uuid(arguments.get("source_stock_out_order_id"))
        source_stock_out_order_no = _normalize_optional_text(arguments.get("source_stock_out_order_no"))
        customer_name = _normalize_optional_text(arguments.get("customer_name"))
        warehouse_name = _normalize_optional_text(arguments.get("warehouse_name"))
        remark = _normalize_optional_text(arguments.get("remark"))
        raw_items = arguments.get("items") if isinstance(arguments.get("items"), list) else []

        issues: list[_ResolveIssue] = []
        if not order_no and not query:
            issues.append(_ResolveIssue("order", "要修改的销售换货草稿或单号"))
        if (
            not customer_name
            and not business_type
            and not warehouse_name
            and not source_stock_out_order_id
            and not source_stock_out_order_no
            and remark is None
            and not raw_items
        ):
            issues.append(_ResolveIssue("updates", "要修改的内容"))
        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新销售换货草稿。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要修改哪张销售换货草稿，以及要改客户、类型、原出库单、数量、差额、车架号还是换货明细。",
                ]
            )

        resolved_order = await self._resolve_sales_exchange_draft_for_update(order_no=order_no, query=query)
        if isinstance(resolved_order, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新销售换货草稿。",
                    f"缺少或无法确认：{resolved_order.message}",
                    "请补充明确的销售换货单号、客户或车型关键词。",
                ]
            )

        payload_or_issue = await self._build_sales_exchange_draft_update_payload(
            resolved_order,
            business_type=business_type,
            source_stock_out_order_id=source_stock_out_order_id,
            source_stock_out_order_no=source_stock_out_order_no,
            customer_name=customer_name,
            warehouse_name=warehouse_name,
            remark=remark,
            raw_items=raw_items,
        )
        if isinstance(payload_or_issue, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新销售换货草稿。",
                    f"缺少或无法确认：{payload_or_issue.message}",
                    "请补充更明确的换出车型、换入车型、颜色、数量、差额或车架号。",
                ]
            )

        try:
            order = await SalesExchangeService(self.db, self.current_user).update_draft(
                resolved_order.id,
                payload_or_issue,
            )
        except (BadRequestError, NotFoundError) as exc:
            return f"更新销售换货草稿失败：{exc.detail}"

        lines = [
            f"已更新销售换货草稿 {order.order_no}。",
            f"客户：{order.customer_name or '未填写'}",
            f"类型：{order.business_type}",
            f"仓库：{order.warehouse_name}",
            f"数量：{order.total_quantity} 辆",
            f"差额：{_format_money(order.total_difference_amount)} 元",
        ]
        if order.source_stock_out_order_no:
            lines.append(f"原出库单：{order.source_stock_out_order_no}")
        lines.append("这仍是草稿，不会确认换货、不调整库存。如需正式换货，可以告诉我确认这张销售换货草稿。")
        return "\n".join(lines)

    async def confirm_sales_exchange_order(self, arguments: dict[str, Any]) -> str:
        order_no = _normalize_optional_text(arguments.get("order_no"))
        query = _normalize_sales_exchange_confirm_query(arguments.get("query"))

        if not order_no and not query:
            return "\n".join(
                [
                    "还不能确认销售换货。",
                    "缺少或无法确认：要确认的销售换货草稿或单号",
                    "请告诉我要确认哪张销售换货草稿，可以提供单号、客户或车型关键词。",
                ]
            )

        resolved = await self._resolve_sales_exchange_draft_for_confirm(order_no=order_no, query=query)
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能确认销售换货。",
                    f"缺少或无法确认：{resolved.message}",
                    "请补充明确的销售换货单号、客户或车型关键词。",
                ]
            )

        try:
            order = await SalesExchangeService(self.db, self.current_user).confirm_existing(resolved.id)
        except (BadRequestError, NotFoundError) as exc:
            return f"确认销售换货失败：{exc.detail}"

        lines = [
            f"已确认销售换货 {order.order_no}。",
            f"客户：{order.customer_name or '未填写'}",
            f"类型：{order.business_type}",
            f"仓库：{order.warehouse_name}",
            f"数量：{order.total_quantity} 辆",
            f"差额：{_format_money(order.total_difference_amount)} 元",
            f"状态：{order.status}",
            "已调整换出/换入库存，并更新车辆出库状态。",
        ]
        if order.total_difference_amount != 0:
            lines.append("已按差额生成未结清补退差额记录。")
        return "\n".join(lines)

    async def delete_business_draft(self, arguments: dict[str, Any]) -> str:
        document_type = _normalize_business_draft_document_type(arguments.get("document_type"))
        order_no = _normalize_optional_text(arguments.get("order_no"))
        query = _normalize_business_draft_delete_query(arguments.get("query"))

        if not order_no and not query:
            return "\n".join(
                [
                    "还不能删除业务草稿单。",
                    "缺少或无法确认：要删除的业务草稿单或单号",
                    "请提供草稿单号，或告诉我是入库、采购、出库、退货还是换货草稿。",
                ]
            )

        resolved = await self._resolve_business_draft_for_delete(
            document_type=document_type,
            order_no=order_no,
            query=query,
        )
        if isinstance(resolved, _ResolveIssue):
            return "\n".join(
                [
                    "还不能删除业务草稿单。",
                    f"缺少或无法确认：{resolved.message}",
                    "请提供更明确的草稿单号、客户/供应商或车型关键词。",
                ]
            )

        required_permission = _permission_for_business_draft_document_type(resolved.document_type)
        if required_permission and not has_permission(self.current_user.permissions, required_permission):
            return f"删除{resolved.label}失败：当前账号没有权限，需要权限：{required_permission}。"

        try:
            await self._delete_resolved_business_draft(resolved)
        except (BadRequestError, NotFoundError) as exc:
            return f"删除{resolved.label}失败：{exc.detail}"

        lines = [
            f"已删除{resolved.label} {resolved.order_no}。",
            f"数量：{resolved.total_quantity} 辆",
        ]
        if resolved.counterparty_name:
            lines.insert(1, f"对象：{resolved.counterparty_name}")
        return "\n".join(lines)

    async def create_vehicle_inspection_task(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        frame_numbers = _normalize_frame_numbers(arguments.get("frame_numbers"))
        inspection_site_name = _normalize_optional_text(arguments.get("inspection_site_name"))
        inspector_name = _normalize_optional_text(arguments.get("inspector_name"))
        scheduled_at = arguments.get("scheduled_at")
        remark = _normalize_optional_text(arguments.get("remark"))

        issues: list[_ResolveIssue] = []
        if not frame_numbers and not query:
            issues.append(_ResolveIssue("vehicle", "要安排验车的车辆或车架号"))
        if not inspection_site_name:
            issues.append(_ResolveIssue("inspection_site_name", "检测场"))
        if not inspector_name:
            issues.append(_ResolveIssue("inspector_name", "检测人"))

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能安排验车任务。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要安排哪些车、检测场和检测人。",
                ]
            )

        if not frame_numbers and query:
            resolved_frames = await self._resolve_pending_inspection_frame_numbers(query)
            if isinstance(resolved_frames, _ResolveIssue):
                return "\n".join(
                    [
                        "还不能安排验车任务。",
                        f"缺少或无法确认：{resolved_frames.message}",
                        "请换一个更准确的车架号、客户、车型或出库单号后再试。",
                    ]
                )
            frame_numbers = resolved_frames

        site_id_or_issue = await self._resolve_counterparty_id_by_role_name(
            name=inspection_site_name or "",
            role="检测场",
        )
        inspector_id_or_issue = await self._resolve_counterparty_id_by_role_name(
            name=inspector_name or "",
            role="检测人",
        )
        for resolved in (site_id_or_issue, inspector_id_or_issue):
            if isinstance(resolved, _ResolveIssue):
                issues.append(resolved)

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能安排验车任务。",
                    f"缺少或无法确认：{missing_text}",
                    "请换一个更准确的检测场或检测人后再试。",
                ]
            )

        try:
            task = await InspectionService(self.db, self.current_user).create_task(
                VehicleInspectionTaskCreate(
                    frame_numbers=frame_numbers,
                    inspection_site_id=site_id_or_issue,
                    inspector_id=inspector_id_or_issue,
                    scheduled_at=scheduled_at,
                    remark=remark,
                )
            )
        except (BadRequestError, NotFoundError) as exc:
            return f"安排验车任务失败：{exc.detail}"

        lines = [
            f"已安排验车任务 {task.task_no}。",
            f"车辆数：{len(task.items)} 辆",
            f"检测场：{inspection_site_name}",
            f"检测人：{inspector_name}",
            f"状态：{_format_inspection_task_status(task.status)}",
        ]
        if task.scheduled_at:
            lines.append(f"预约时间：{task.scheduled_at}")
        if remark:
            lines.append(f"备注：{remark}")
        return "\n".join(lines)

    async def cancel_vehicle_inspection(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        frame_number = _normalize_optional_text(arguments.get("frame_number"))

        if not frame_number and not query:
            return "\n".join(
                [
                    "还不能取消验车预约。",
                    "缺少或无法确认：要取消验车预约的车辆或车架号",
                    "请告诉我车架号，或提供客户、车型、出库单号等唯一线索。",
                ]
            )

        unit_or_issue = await self._resolve_vehicle_unit_for_inspection_cancel(
            frame_number=frame_number,
            query=query,
        )
        if isinstance(unit_or_issue, _ResolveIssue):
            return "\n".join(
                [
                    "还不能取消验车预约。",
                    f"缺少或无法确认：{unit_or_issue.message}",
                    "请换一个更准确的车架号、客户、车型或出库单号后再试。",
                ]
            )

        try:
            item = await InspectionService(self.db, self.current_user).cancel_current_inspection(
                unit_or_issue.frame_number
            )
        except (BadRequestError, NotFoundError) as exc:
            return f"取消验车预约失败：{exc.detail}"

        lines = [
            "已取消验车预约。",
            f"车架号：{item.frame_number}",
            f"验车状态：{_format_inspection_status(item.inspection_status)}",
        ]
        if item.vehicle_name:
            lines.append(f"车辆：{item.vehicle_name}")
        if item.sku_color:
            lines.append(f"颜色：{item.sku_color}")
        if item.customer_name:
            lines.append(f"客户：{item.customer_name}")
        return "\n".join(lines)

    async def bind_vehicle_owner_counterparty(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        frame_number = _normalize_optional_text(arguments.get("frame_number"))
        owner_name = _normalize_optional_text(arguments.get("owner_name"))

        issues: list[_ResolveIssue] = []
        if not frame_number and not query:
            issues.append(_ResolveIssue("vehicle", "要绑定车主资料的车辆或车架号"))
        if not owner_name:
            issues.append(_ResolveIssue("owner_name", "车主或客户档案"))

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能绑定车主资料。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我要绑定哪辆车，以及要绑定哪个客户/车主档案。",
                ]
            )

        unit_or_issue = await self._resolve_outbound_vehicle_unit_for_owner_bind(
            frame_number=frame_number,
            query=query,
        )
        if isinstance(unit_or_issue, _ResolveIssue):
            return "\n".join(
                [
                    "还不能绑定车主资料。",
                    f"缺少或无法确认：{unit_or_issue.message}",
                    "请换一个更准确的车架号、客户、车型或出库单号后再试。",
                ]
            )

        owner_or_issue = await self._resolve_counterparty_for_owner_bind(owner_name or "")
        if isinstance(owner_or_issue, _ResolveIssue):
            return "\n".join(
                [
                    "还不能绑定车主资料。",
                    f"缺少或无法确认：{owner_or_issue.message}",
                    "请换一个更准确的客户/车主名称、联系人或电话后再试。",
                ]
            )

        try:
            item = await VehicleStatusService(self.db, self.current_user).bind_owner_counterparty(
                unit_or_issue.frame_number,
                VehicleOwnerCounterpartyBindIn(owner_counterparty_id=owner_or_issue.id),
            )
        except (BadRequestError, NotFoundError) as exc:
            return f"绑定车主资料失败：{exc.detail}"

        lines = [
            "已绑定车主资料。",
            f"车架号：{item.frame_number}",
            f"车主档案：{owner_or_issue.name}",
        ]
        if unit_or_issue.vehicle_name:
            lines.append(f"车辆：{unit_or_issue.vehicle_name}")
        if unit_or_issue.sku_color:
            lines.append(f"颜色：{unit_or_issue.sku_color}")
        return "\n".join(lines)

    async def update_vehicle_plate_selection_schedule(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        frame_number = _normalize_optional_text(arguments.get("frame_number"))
        scheduled_at = arguments.get("scheduled_at")
        inspection_site_name = _normalize_optional_text(arguments.get("inspection_site_name"))
        clear_schedule = bool(arguments.get("clear_schedule"))

        issues: list[_ResolveIssue] = []
        if not frame_number and not query:
            issues.append(_ResolveIssue("vehicle", "要设置选号预约的车辆或车架号"))
        if not clear_schedule:
            if scheduled_at is None:
                issues.append(_ResolveIssue("scheduled_at", "选号预约时间"))
            if not inspection_site_name:
                issues.append(_ResolveIssue("inspection_site_name", "选号预约检测场"))

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新选号预约。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我车架号或唯一车辆线索、选号预约时间和检测场；如果要取消预约，请直接说明取消选号预约。",
                ]
            )

        unit_or_issue = await self._resolve_vehicle_unit_for_plate_update(
            frame_number=frame_number,
            query=query,
        )
        if isinstance(unit_or_issue, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新选号预约。",
                    f"缺少或无法确认：{unit_or_issue.message}",
                    "请换一个更准确的车架号、客户、车型、出库单号或车牌号后再试。",
                ]
            )

        site_id_or_issue: uuid.UUID | _ResolveIssue | None = None
        if not clear_schedule:
            site_id_or_issue = await self._resolve_counterparty_id_by_role_name(
                name=inspection_site_name or "",
                role="检测场",
            )
            if isinstance(site_id_or_issue, _ResolveIssue):
                return "\n".join(
                    [
                        "还不能更新选号预约。",
                        f"缺少或无法确认：{site_id_or_issue.message}",
                        "请换一个更准确的检测场名称后再试。",
                    ]
                )

        try:
            item = await InspectionService(self.db, self.current_user).update_plate_selection_schedule(
                unit_or_issue.frame_number,
                PlateSelectionScheduleIn(
                    scheduled_at=None if clear_schedule else scheduled_at,
                    inspection_site_id=None if clear_schedule else site_id_or_issue,
                ),
            )
        except (BadRequestError, NotFoundError) as exc:
            return f"更新选号预约失败：{exc.detail}"

        lines = [
            "已清空选号预约。" if clear_schedule else "已更新选号预约。",
            f"车架号：{item.frame_number}",
            f"上牌状态：{_format_plate_status(item.plate_status)}",
        ]
        if item.vehicle_name:
            lines.append(f"车辆：{item.vehicle_name}")
        if item.sku_color:
            lines.append(f"颜色：{item.sku_color}")
        if item.customer_name:
            lines.append(f"客户：{item.customer_name}")
        if item.plate_selection_scheduled_at:
            lines.append(f"预约时间：{item.plate_selection_scheduled_at}")
        if inspection_site_name and item.plate_selection_site_id:
            lines.append(f"检测场：{inspection_site_name}")
        return "\n".join(lines)

    async def update_vehicle_plate_progress(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        frame_number = _normalize_optional_text(arguments.get("frame_number"))
        action = _normalize_plate_update_action(arguments.get("action"))
        plate_number = _normalize_optional_text(arguments.get("plate_number"))

        issues: list[_ResolveIssue] = []
        if not frame_number and not query:
            issues.append(_ResolveIssue("vehicle", "要更新上牌进度的车辆或车架号"))
        if action is None:
            issues.append(_ResolveIssue("action", "要更新的上牌进度"))
        if action == "record_plate" and not plate_number:
            issues.append(_ResolveIssue("plate_number", "车牌号"))

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能更新车辆上牌进度。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我车架号或唯一车辆线索，以及是已选号、已上牌还是号牌已邮寄。",
                ]
            )

        unit_or_issue = await self._resolve_vehicle_unit_for_plate_update(
            frame_number=frame_number,
            query=query,
        )
        if isinstance(unit_or_issue, _ResolveIssue):
            return "\n".join(
                [
                    "还不能更新车辆上牌进度。",
                    f"缺少或无法确认：{unit_or_issue.message}",
                    "请换一个更准确的车架号、客户、车型、出库单号或车牌号后再试。",
                ]
            )

        service = InspectionService(self.db, self.current_user)
        try:
            if action == "number_picked":
                item = await service.mark_number_picked(unit_or_issue.frame_number)
            elif action == "record_plate":
                item = await service.record_plate_number(
                    unit_or_issue.frame_number,
                    PlateRecordIn(plate_number=plate_number or ""),
                )
            elif action == "ship_plate":
                item = await service.mark_plate_shipped(unit_or_issue.frame_number)
            else:
                return "还不能更新车辆上牌进度。\n缺少或无法确认：要更新的上牌进度"
        except (BadRequestError, NotFoundError) as exc:
            return f"更新车辆上牌进度失败：{exc.detail}"

        lines = [
            "已更新车辆上牌进度。",
            f"车架号：{item.frame_number}",
            f"上牌状态：{_format_plate_status(item.plate_status)}",
        ]
        if item.vehicle_name:
            lines.append(f"车辆：{item.vehicle_name}")
        if item.sku_color:
            lines.append(f"颜色：{item.sku_color}")
        if item.customer_name:
            lines.append(f"客户：{item.customer_name}")
        if item.plate_number:
            lines.append(f"车牌号：{item.plate_number}")
        return "\n".join(lines)

    async def revert_vehicle_plate_progress(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        frame_number = _normalize_optional_text(arguments.get("frame_number"))
        action = _normalize_plate_revert_action(arguments.get("action"))

        issues: list[_ResolveIssue] = []
        if not frame_number and not query:
            issues.append(_ResolveIssue("vehicle", "要回退上牌进度的车辆或车架号"))
        if action is None:
            issues.append(_ResolveIssue("action", "要回退的上牌进度"))

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能回退车辆上牌进度。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我车架号或唯一车辆线索，以及是撤销选号、撤销上牌还是撤销号牌邮寄。",
                ]
            )

        unit_or_issue = await self._resolve_vehicle_unit_for_plate_update(
            frame_number=frame_number,
            query=query,
        )
        if isinstance(unit_or_issue, _ResolveIssue):
            return "\n".join(
                [
                    "还不能回退车辆上牌进度。",
                    f"缺少或无法确认：{unit_or_issue.message}",
                    "请换一个更准确的车架号、客户、车型、出库单号或车牌号后再试。",
                ]
            )

        service = InspectionService(self.db, self.current_user)
        try:
            if action == "revert_number_picked":
                item = await service.revert_number_picked(unit_or_issue.frame_number)
            elif action == "revert_plate_number":
                item = await service.revert_plate_number(unit_or_issue.frame_number)
            elif action == "revert_plate_shipment":
                item = await service.revert_plate_shipment(unit_or_issue.frame_number)
            else:
                return "还不能回退车辆上牌进度。\n缺少或无法确认：要回退的上牌进度"
        except (BadRequestError, NotFoundError) as exc:
            return f"回退车辆上牌进度失败：{exc.detail}"

        lines = [
            "已回退车辆上牌进度。",
            f"车架号：{item.frame_number}",
            f"上牌状态：{_format_plate_status(item.plate_status)}",
        ]
        if item.vehicle_name:
            lines.append(f"车辆：{item.vehicle_name}")
        if item.sku_color:
            lines.append(f"颜色：{item.sku_color}")
        if item.customer_name:
            lines.append(f"客户：{item.customer_name}")
        if item.plate_number:
            lines.append(f"车牌号：{item.plate_number}")
        return "\n".join(lines)

    async def update_vehicle_inspection_result(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        frame_number = _normalize_optional_text(arguments.get("frame_number"))
        result = _normalize_inspection_result(arguments.get("result"))
        result_remark = _normalize_optional_text(arguments.get("result_remark"))

        issues: list[_ResolveIssue] = []
        if not frame_number and not query:
            issues.append(_ResolveIssue("vehicle", "要提交验车结果的车辆或车架号"))
        if result is None:
            issues.append(_ResolveIssue("result", "验车结果"))

        if issues:
            missing_text = "、".join(dict.fromkeys(issue.message for issue in issues))
            return "\n".join(
                [
                    "还不能提交验车结果。",
                    f"缺少或无法确认：{missing_text}",
                    "请告诉我车架号或唯一车辆线索，以及验车是通过还是不通过。",
                ]
            )

        unit_or_issue = await self._resolve_vehicle_unit_for_inspection_result(
            frame_number=frame_number,
            query=query,
        )
        if isinstance(unit_or_issue, _ResolveIssue):
            return "\n".join(
                [
                    "还不能提交验车结果。",
                    f"缺少或无法确认：{unit_or_issue.message}",
                    "请换一个更准确的车架号、客户、车型或出库单号后再试。",
                ]
            )
        if unit_or_issue.current_inspection_task_id is None:
            return "\n".join(
                [
                    "还不能提交验车结果。",
                    "缺少或无法确认：该车没有当前验车任务",
                    "请先安排验车任务，或换一个正在验车任务里的车辆。",
                ]
            )

        try:
            task = await InspectionService(self.db, self.current_user).submit_task_results(
                unit_or_issue.current_inspection_task_id,
                VehicleInspectionTaskResultsIn(
                    items=[
                        VehicleInspectionTaskItemResultIn(
                            frame_number=unit_or_issue.frame_number,
                            result=result,
                            result_remark=result_remark,
                        )
                    ]
                ),
            )
        except (BadRequestError, NotFoundError) as exc:
            return f"提交验车结果失败：{exc.detail}"

        result_text = "通过" if result == "passed" else "不通过"
        lines = [
            f"已提交验车结果：{result_text}。",
            f"车架号：{unit_or_issue.frame_number}",
            f"验车任务：{task.task_no}",
            f"任务状态：{_format_inspection_task_status(task.status)}",
        ]
        if unit_or_issue.vehicle_name:
            lines.append(f"车辆：{unit_or_issue.vehicle_name}")
        if unit_or_issue.sku_color:
            lines.append(f"颜色：{unit_or_issue.sku_color}")
        if unit_or_issue.customer_name:
            lines.append(f"客户：{unit_or_issue.customer_name}")
        if result_remark:
            lines.append(f"备注：{result_remark}")
        return "\n".join(lines)

    async def revert_vehicle_inspection_result(self, arguments: dict[str, Any]) -> str:
        query = _normalize_optional_text(arguments.get("query"))
        frame_number = _normalize_optional_text(arguments.get("frame_number"))

        if not frame_number and not query:
            return "\n".join(
                [
                    "还不能撤销验车结果。",
                    "缺少或无法确认：要撤销验车结果的车辆或车架号",
                    "请告诉我车架号，或提供客户、车型、出库单号等唯一线索。",
                ]
            )

        unit_or_issue = await self._resolve_vehicle_unit_for_inspection_revert(
            frame_number=frame_number,
            query=query,
        )
        if isinstance(unit_or_issue, _ResolveIssue):
            return "\n".join(
                [
                    "还不能撤销验车结果。",
                    f"缺少或无法确认：{unit_or_issue.message}",
                    "请换一个更准确的车架号、客户、车型或出库单号后再试。",
                ]
            )

        try:
            item = await InspectionService(self.db, self.current_user).revert_inspection_result(
                unit_or_issue.frame_number
            )
        except (BadRequestError, NotFoundError) as exc:
            return f"撤销验车结果失败：{exc.detail}"

        lines = [
            "已撤销验车结果。",
            f"车架号：{item.frame_number}",
            f"验车状态：{_format_inspection_status(item.inspection_status)}",
        ]
        if item.vehicle_name:
            lines.append(f"车辆：{item.vehicle_name}")
        if item.sku_color:
            lines.append(f"颜色：{item.sku_color}")
        if item.customer_name:
            lines.append(f"客户：{item.customer_name}")
        return "\n".join(lines)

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

    async def _build_purchase_order_draft_update_payload(
        self,
        order: PurchaseOrder,
        *,
        supplier_name: str | None,
        remark: str | None,
        raw_items: list[Any],
    ) -> PurchaseOrderUpsert | _ResolveIssue:
        item_inputs_by_sku: dict[uuid.UUID, PurchaseOrderItemInput] = {
            item.sku_id: PurchaseOrderItemInput(
                sku_id=item.sku_id,
                quantity=item.quantity,
                unit_cost=Decimal(str(item.unit_cost)),
                line_total=Decimal(str(item.line_total)),
                remark=item.remark,
            )
            for item in order.items
        }
        ordered_sku_ids = [item.sku_id for item in order.items]

        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                return _ResolveIssue("items", "采购明细格式")
            resolved = await self._resolve_purchase_update_item(raw_item, order)
            if isinstance(resolved, _ResolveIssue):
                return resolved
            item_inputs_by_sku[resolved.sku_id] = resolved
            if resolved.sku_id not in ordered_sku_ids:
                ordered_sku_ids.append(resolved.sku_id)

        items = [item_inputs_by_sku[sku_id] for sku_id in ordered_sku_ids if sku_id in item_inputs_by_sku]
        return PurchaseOrderUpsert(
            supplier_name=supplier_name if supplier_name is not None else order.supplier_name,
            remark=remark if remark is not None else order.remark,
            items=items,
        )

    async def _resolve_purchase_update_item(
        self,
        raw_item: dict[str, Any],
        order: PurchaseOrder,
    ) -> PurchaseOrderItemInput | _ResolveIssue:
        has_product_reference = any(
            _normalize_optional_text(raw_item.get(key))
            for key in ("sku_id", "product_query", "query")
        )
        if has_product_reference:
            sku_id_or_issue = await self._resolve_sku_reference(
                raw_item,
                sku_key="sku_id",
                product_key="product_query",
                color_key="color",
                fallback_product_key="query",
                fallback_color_key=None,
                label="采购车型",
            )
            if isinstance(sku_id_or_issue, _ResolveIssue):
                return sku_id_or_issue
            sku_id = sku_id_or_issue
        elif len(order.items) == 1:
            sku_id = order.items[0].sku_id
        else:
            return _ResolveIssue("product_query", "要修改的采购车型")

        existing_item = next((item for item in order.items if item.sku_id == sku_id), None)
        quantity = _coerce_positive_int(raw_item.get("quantity"))
        if quantity is None:
            if raw_item.get("quantity") not in (None, ""):
                return _ResolveIssue("quantity", "数量")
            quantity = existing_item.quantity if existing_item is not None else None
        if quantity is None:
            return _ResolveIssue("quantity", "数量")

        unit_cost = _coerce_decimal(raw_item.get("unit_cost"))
        if unit_cost is None and raw_item.get("unit_cost") not in (None, ""):
            return _ResolveIssue("unit_cost", "进价")
        if unit_cost is None and existing_item is not None:
            unit_cost = Decimal(str(existing_item.unit_cost))

        remark = _normalize_optional_text(raw_item.get("remark"))
        if remark is None and existing_item is not None:
            remark = existing_item.remark

        line_total = None
        if existing_item is not None and raw_item.get("quantity") in (None, "") and raw_item.get("unit_cost") in (None, ""):
            line_total = Decimal(str(existing_item.line_total))

        return PurchaseOrderItemInput(
            sku_id=sku_id,
            quantity=quantity,
            unit_cost=unit_cost,
            line_total=line_total,
            remark=remark,
        )

    async def _resolve_stock_in_item(self, raw_item: dict[str, Any]) -> _ResolvedStockInDraftItem | _ResolveIssue:
        frame_numbers = _normalize_frame_numbers(raw_item.get("frame_numbers"))
        quantity = _coerce_positive_int(raw_item.get("quantity"))
        if quantity is None and frame_numbers:
            quantity = len(frame_numbers)
        if quantity is None:
            return _ResolveIssue("quantity", "数量")

        sku_id_or_issue = await self._resolve_sku_reference(
            raw_item,
            sku_key="sku_id",
            product_key="product_query",
            color_key="color",
            fallback_product_key="query",
            fallback_color_key=None,
            label="入库车型",
        )
        if isinstance(sku_id_or_issue, _ResolveIssue):
            return sku_id_or_issue

        return _ResolvedStockInDraftItem(
            sku_id=sku_id_or_issue,
            quantity=quantity,
            unit_cost=_coerce_decimal(raw_item.get("unit_cost")),
            frame_numbers=frame_numbers,
        )

    async def _build_stock_in_draft_update_payload(
        self,
        order: StockInOrder,
        *,
        supplier_name: str | None,
        warehouse_name: str | None,
        raw_items: list[Any],
    ) -> StockInOrderUpsert | _ResolveIssue:
        item_inputs_by_sku: dict[uuid.UUID, StockInOrderItemInput] = {
            item.sku_id: StockInOrderItemInput(
                sku_id=item.sku_id,
                quantity=item.quantity,
                unit_cost=Decimal(str(item.unit_cost)),
                frame_numbers=list(item.frame_numbers or []),
            )
            for item in order.items
        }
        ordered_sku_ids = [item.sku_id for item in order.items]

        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                return _ResolveIssue("items", "入库明细格式")
            resolved = await self._resolve_stock_in_update_item(raw_item, order)
            if isinstance(resolved, _ResolveIssue):
                return resolved
            item_inputs_by_sku[resolved.sku_id] = resolved
            if resolved.sku_id not in ordered_sku_ids:
                ordered_sku_ids.append(resolved.sku_id)

        items = [item_inputs_by_sku[sku_id] for sku_id in ordered_sku_ids if sku_id in item_inputs_by_sku]
        return StockInOrderUpsert(
            supplier_name=supplier_name if supplier_name is not None else order.supplier_name,
            warehouse_name=warehouse_name if warehouse_name is not None else order.warehouse_name,
            items=items,
        )

    async def _resolve_stock_in_update_item(
        self,
        raw_item: dict[str, Any],
        order: StockInOrder,
    ) -> StockInOrderItemInput | _ResolveIssue:
        has_product_reference = any(
            _normalize_optional_text(raw_item.get(key))
            for key in ("sku_id", "product_query", "query")
        )
        if has_product_reference:
            sku_id_or_issue = await self._resolve_sku_reference(
                raw_item,
                sku_key="sku_id",
                product_key="product_query",
                color_key="color",
                fallback_product_key="query",
                fallback_color_key=None,
                label="入库车型",
            )
            if isinstance(sku_id_or_issue, _ResolveIssue):
                return sku_id_or_issue
            sku_id = sku_id_or_issue
        elif len(order.items) == 1:
            sku_id = order.items[0].sku_id
        else:
            return _ResolveIssue("product_query", "要修改的入库车型")

        existing_item = next((item for item in order.items if item.sku_id == sku_id), None)
        quantity = _coerce_positive_int(raw_item.get("quantity"))
        if quantity is None:
            if raw_item.get("quantity") not in (None, ""):
                return _ResolveIssue("quantity", "数量")
            if existing_item is not None:
                quantity = existing_item.quantity
            else:
                frame_numbers = _normalize_frame_numbers(raw_item.get("frame_numbers"))
                quantity = len(frame_numbers) if frame_numbers else None
        if quantity is None:
            return _ResolveIssue("quantity", "数量")

        unit_cost = _coerce_decimal(raw_item.get("unit_cost"))
        if unit_cost is None and raw_item.get("unit_cost") not in (None, ""):
            return _ResolveIssue("unit_cost", "进价")
        if unit_cost is None and existing_item is not None:
            unit_cost = Decimal(str(existing_item.unit_cost))

        frame_numbers = _normalize_frame_numbers(raw_item.get("frame_numbers"))
        if not frame_numbers and existing_item is not None:
            frame_numbers = list(existing_item.frame_numbers or [])

        return StockInOrderItemInput(
            sku_id=sku_id,
            quantity=quantity,
            unit_cost=unit_cost,
            frame_numbers=frame_numbers,
        )

    async def _build_stock_out_draft_update_payload(
        self,
        order: StockOutOrder,
        *,
        outbound_type: str | None,
        customer_name: str | None,
        warehouse_name: str | None,
        remark: str | None,
        raw_items: list[Any],
    ) -> StockOutOrderUpsert | _ResolveIssue:
        item_inputs_by_sku: dict[uuid.UUID, StockOutOrderItemInput] = {
            item.sku_id: StockOutOrderItemInput(
                sku_id=item.sku_id,
                quantity=item.quantity,
                unit_price=Decimal(str(item.unit_price)),
                frame_numbers=list(item.frame_numbers or []),
                vehicle_unit_inputs=list(item.vehicle_unit_inputs or []),
                remark=item.remark,
            )
            for item in order.items
        }
        ordered_sku_ids = [item.sku_id for item in order.items]

        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                return _ResolveIssue("items", "出库明细格式")
            resolved = await self._resolve_stock_out_update_item(raw_item, order)
            if isinstance(resolved, _ResolveIssue):
                return resolved
            item_inputs_by_sku[resolved.sku_id] = resolved
            if resolved.sku_id not in ordered_sku_ids:
                ordered_sku_ids.append(resolved.sku_id)

        items = [item_inputs_by_sku[sku_id] for sku_id in ordered_sku_ids if sku_id in item_inputs_by_sku]
        return StockOutOrderUpsert(
            outbound_type=outbound_type if outbound_type is not None else order.outbound_type,
            customer_name=customer_name if customer_name is not None else order.customer_name,
            account_id=order.account_id,
            account_name=order.account_name,
            warehouse_name=warehouse_name if warehouse_name is not None else order.warehouse_name,
            remark=remark if remark is not None else order.remark,
            total_amount=order.manual_total_amount,
            items=items,
        )

    async def _resolve_stock_out_update_item(
        self,
        raw_item: dict[str, Any],
        order: StockOutOrder,
    ) -> StockOutOrderItemInput | _ResolveIssue:
        has_product_reference = any(
            _normalize_optional_text(raw_item.get(key))
            for key in ("sku_id", "product_query", "query")
        )
        if has_product_reference:
            sku_id_or_issue = await self._resolve_sku_reference(
                raw_item,
                sku_key="sku_id",
                product_key="product_query",
                color_key="color",
                fallback_product_key="query",
                fallback_color_key=None,
                label="出库车型",
            )
            if isinstance(sku_id_or_issue, _ResolveIssue):
                return sku_id_or_issue
            sku_id = sku_id_or_issue
        elif len(order.items) == 1:
            sku_id = order.items[0].sku_id
        else:
            return _ResolveIssue("product_query", "要修改的出库车型")

        existing_item = next((item for item in order.items if item.sku_id == sku_id), None)
        frame_numbers = _normalize_frame_numbers(raw_item.get("frame_numbers"))
        has_frame_numbers = bool(frame_numbers)

        quantity = _coerce_positive_int(raw_item.get("quantity"))
        if quantity is None:
            if raw_item.get("quantity") not in (None, ""):
                return _ResolveIssue("quantity", "数量")
            if existing_item is not None:
                quantity = existing_item.quantity
            else:
                quantity = len(frame_numbers) if frame_numbers else None
        if quantity is None:
            return _ResolveIssue("quantity", "数量")

        unit_price = _coerce_decimal(raw_item.get("unit_price"))
        if unit_price is None and raw_item.get("unit_price") not in (None, ""):
            return _ResolveIssue("unit_price", "售价")
        if unit_price is None and existing_item is not None:
            unit_price = Decimal(str(existing_item.unit_price))

        if not has_frame_numbers and existing_item is not None:
            frame_numbers = list(existing_item.frame_numbers or [])

        vehicle_unit_inputs = []
        if (
            existing_item is not None
            and frame_numbers == list(existing_item.frame_numbers or [])
        ):
            vehicle_unit_inputs = list(existing_item.vehicle_unit_inputs or [])

        remark = _normalize_optional_text(raw_item.get("remark"))
        if remark is None and existing_item is not None:
            remark = existing_item.remark

        return StockOutOrderItemInput(
            sku_id=sku_id,
            quantity=quantity,
            unit_price=unit_price,
            frame_numbers=frame_numbers,
            vehicle_unit_inputs=vehicle_unit_inputs,
            remark=remark,
        )

    async def _build_sales_return_draft_update_payload(
        self,
        order: SalesReturnOrder,
        *,
        business_type: str | None,
        source_stock_out_order_id: uuid.UUID | None,
        source_stock_out_order_no: str | None,
        customer_name: str | None,
        warehouse_name: str | None,
        remark: str | None,
        raw_items: list[Any],
    ) -> SalesReturnOrderUpsert | _ResolveIssue:
        item_inputs_by_sku: dict[uuid.UUID, SalesReturnOrderItemInput] = {
            item.sku_id: SalesReturnOrderItemInput(
                sku_id=item.sku_id,
                quantity=item.quantity,
                unit_price=Decimal(str(item.unit_price)),
                frame_numbers=list(item.frame_numbers or []),
                remark=item.remark,
            )
            for item in order.items
        }
        ordered_sku_ids = [item.sku_id for item in order.items]

        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                return _ResolveIssue("items", "退货明细格式")
            resolved = await self._resolve_sales_return_update_item(raw_item, order)
            if isinstance(resolved, _ResolveIssue):
                return resolved
            item_inputs_by_sku[resolved.sku_id] = resolved
            if resolved.sku_id not in ordered_sku_ids:
                ordered_sku_ids.append(resolved.sku_id)

        items = [item_inputs_by_sku[sku_id] for sku_id in ordered_sku_ids if sku_id in item_inputs_by_sku]
        final_business_type = business_type if business_type is not None else order.business_type
        final_customer_name = customer_name if customer_name is not None else order.customer_name
        final_source_id = source_stock_out_order_id or order.source_stock_out_order_id
        final_source_no = source_stock_out_order_no or order.source_stock_out_order_no

        if source_stock_out_order_id is not None or source_stock_out_order_no is not None:
            source_order = await self._resolve_source_stock_out_order_for_sales_change(
                source_stock_out_order_id=source_stock_out_order_id,
                source_stock_out_order_no=source_stock_out_order_no,
                customer_name=final_customer_name,
                business_type=final_business_type,
                source_sku_quantities=_sum_quantities_by_sku((item.sku_id, item.quantity) for item in items),
                frame_numbers=[frame for item in items for frame in item.frame_numbers],
                action_label="销售退货",
            )
            if isinstance(source_order, _ResolveIssue):
                return source_order
            final_source_id = source_order.id
            final_source_no = source_order.order_no

        return SalesReturnOrderUpsert(
            business_type=final_business_type,
            source_stock_out_order_id=final_source_id,
            source_stock_out_order_no=final_source_no,
            customer_name=final_customer_name,
            warehouse_name=warehouse_name if warehouse_name is not None else order.warehouse_name,
            remark=remark if remark is not None else order.remark,
            items=items,
        )

    async def _resolve_sales_return_update_item(
        self,
        raw_item: dict[str, Any],
        order: SalesReturnOrder,
    ) -> SalesReturnOrderItemInput | _ResolveIssue:
        has_product_reference = any(
            _normalize_optional_text(raw_item.get(key))
            for key in ("sku_id", "product_query", "query")
        )
        if has_product_reference:
            sku_id_or_issue = await self._resolve_sku_reference(
                raw_item,
                sku_key="sku_id",
                product_key="product_query",
                color_key="color",
                fallback_product_key="query",
                fallback_color_key=None,
                label="退货车型",
            )
            if isinstance(sku_id_or_issue, _ResolveIssue):
                return sku_id_or_issue
            sku_id = sku_id_or_issue
        elif len(order.items) == 1:
            sku_id = order.items[0].sku_id
        else:
            return _ResolveIssue("product_query", "要修改的退货车型")

        existing_item = next((item for item in order.items if item.sku_id == sku_id), None)
        frame_numbers = _normalize_frame_numbers(raw_item.get("frame_numbers"))
        has_frame_numbers = bool(frame_numbers)

        quantity = _coerce_positive_int(raw_item.get("quantity"))
        if quantity is None:
            if raw_item.get("quantity") not in (None, ""):
                return _ResolveIssue("quantity", "数量")
            if existing_item is not None:
                quantity = existing_item.quantity
            else:
                quantity = len(frame_numbers) if frame_numbers else None
        if quantity is None:
            return _ResolveIssue("quantity", "数量")

        unit_price = _coerce_decimal(raw_item.get("unit_price"))
        if unit_price is None and raw_item.get("unit_price") not in (None, ""):
            return _ResolveIssue("unit_price", "售价")
        if unit_price is None and existing_item is not None:
            unit_price = Decimal(str(existing_item.unit_price))

        if not has_frame_numbers and existing_item is not None:
            frame_numbers = list(existing_item.frame_numbers or [])

        item_remark = _normalize_optional_text(raw_item.get("remark"))
        if item_remark is None and existing_item is not None:
            item_remark = existing_item.remark

        return SalesReturnOrderItemInput(
            sku_id=sku_id,
            quantity=quantity,
            unit_price=unit_price,
            frame_numbers=frame_numbers,
            remark=item_remark,
        )

    async def _build_sales_exchange_draft_update_payload(
        self,
        order: SalesExchangeOrder,
        *,
        business_type: str | None,
        source_stock_out_order_id: uuid.UUID | None,
        source_stock_out_order_no: str | None,
        customer_name: str | None,
        warehouse_name: str | None,
        remark: str | None,
        raw_items: list[Any],
    ) -> SalesExchangeOrderUpsert | _ResolveIssue:
        resolved_items_by_pair: dict[tuple[uuid.UUID, uuid.UUID], _ResolvedSalesExchangeDraftItem] = {
            (item.from_sku_id, item.to_sku_id): _ResolvedSalesExchangeDraftItem(
                from_sku_id=item.from_sku_id,
                to_sku_id=item.to_sku_id,
                quantity=item.quantity,
                difference_amount=Decimal(str(item.difference_amount)),
                remark=item.remark,
                frame_numbers=list(item.frame_numbers or []),
                to_frame_numbers=list(item.to_frame_numbers or []),
            )
            for item in order.items
        }
        ordered_pairs = [(item.from_sku_id, item.to_sku_id) for item in order.items]

        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                return _ResolveIssue("items", "换货明细格式")
            resolved = await self._resolve_sales_exchange_update_item(raw_item, order)
            if isinstance(resolved, _ResolveIssue):
                return resolved
            pair = (resolved.from_sku_id, resolved.to_sku_id)
            resolved_items_by_pair[pair] = resolved
            if pair not in ordered_pairs:
                ordered_pairs.append(pair)

        resolved_items = [resolved_items_by_pair[pair] for pair in ordered_pairs if pair in resolved_items_by_pair]
        final_business_type = business_type if business_type is not None else order.business_type
        final_customer_name = customer_name if customer_name is not None else order.customer_name

        if source_stock_out_order_id is not None or source_stock_out_order_no is not None:
            source_order = await self._resolve_source_stock_out_order_for_sales_change(
                source_stock_out_order_id=source_stock_out_order_id,
                source_stock_out_order_no=source_stock_out_order_no,
                customer_name=final_customer_name,
                business_type=final_business_type,
                source_sku_quantities=_sum_quantities_by_sku(
                    (item.from_sku_id, item.quantity) for item in resolved_items
                ),
                frame_numbers=[frame for item in resolved_items for frame in item.frame_numbers],
                action_label="销售换货",
            )
        else:
            source_order = await self._resolve_source_stock_out_order_for_sales_change(
                source_stock_out_order_id=order.source_stock_out_order_id,
                source_stock_out_order_no=order.source_stock_out_order_no,
                customer_name=final_customer_name,
                business_type=final_business_type,
                source_sku_quantities=_sum_quantities_by_sku(
                    (item.from_sku_id, item.quantity) for item in resolved_items
                ),
                frame_numbers=[frame for item in resolved_items for frame in item.frame_numbers],
                action_label="销售换货",
            )
        if isinstance(source_order, _ResolveIssue):
            return source_order

        filled_items = await self._fill_sales_exchange_frame_numbers(
            source_order=source_order,
            items=resolved_items,
        )
        if isinstance(filled_items, _ResolveIssue):
            return filled_items

        return SalesExchangeOrderUpsert(
            business_type=final_business_type,
            source_stock_out_order_id=source_order.id,
            source_stock_out_order_no=source_order.order_no,
            customer_name=final_customer_name,
            warehouse_name=warehouse_name if warehouse_name is not None else order.warehouse_name,
            remark=remark if remark is not None else order.remark,
            items=[
                SalesExchangeOrderItemInput(
                    from_sku_id=item.from_sku_id,
                    to_sku_id=item.to_sku_id,
                    quantity=item.quantity,
                    frame_numbers=item.frame_numbers,
                    to_frame_numbers=item.to_frame_numbers,
                    difference_amount=item.difference_amount,
                    remark=item.remark,
                )
                for item in filled_items
            ],
        )

    async def _resolve_sales_exchange_update_item(
        self,
        raw_item: dict[str, Any],
        order: SalesExchangeOrder,
    ) -> _ResolvedSalesExchangeDraftItem | _ResolveIssue:
        existing_item = self._pick_sales_exchange_existing_item(raw_item, order)
        if isinstance(existing_item, _ResolveIssue):
            return existing_item

        from_sku_id_or_issue = await self._resolve_optional_sales_exchange_sku_reference(
            raw_item,
            existing_item=existing_item,
            side="from",
            label="换出车型",
        )
        if isinstance(from_sku_id_or_issue, _ResolveIssue):
            return from_sku_id_or_issue
        to_sku_id_or_issue = await self._resolve_optional_sales_exchange_sku_reference(
            raw_item,
            existing_item=existing_item,
            side="to",
            label="换入车型",
        )
        if isinstance(to_sku_id_or_issue, _ResolveIssue):
            return to_sku_id_or_issue

        quantity = _coerce_positive_int(raw_item.get("quantity"))
        if quantity is None:
            if raw_item.get("quantity") not in (None, ""):
                return _ResolveIssue("quantity", "数量")
            quantity = existing_item.quantity if existing_item is not None else None
        if quantity is None:
            return _ResolveIssue("quantity", "数量")

        difference_amount = _coerce_decimal_signed(raw_item.get("difference_amount"))
        if difference_amount is None and raw_item.get("difference_amount") not in (None, ""):
            return _ResolveIssue("difference_amount", "差额")
        if difference_amount is None and existing_item is not None:
            difference_amount = Decimal(str(existing_item.difference_amount))
        if difference_amount is None:
            difference_amount = Decimal("0")

        frame_numbers = _normalize_frame_numbers(raw_item.get("frame_numbers"))
        to_frame_numbers = _normalize_frame_numbers(raw_item.get("to_frame_numbers"))
        if existing_item is not None:
            quantity_changed = quantity != existing_item.quantity
            from_changed = from_sku_id_or_issue != existing_item.from_sku_id
            to_changed = to_sku_id_or_issue != existing_item.to_sku_id
            if not frame_numbers and not quantity_changed and not from_changed:
                frame_numbers = list(existing_item.frame_numbers or [])
            if not to_frame_numbers and not quantity_changed and not to_changed:
                to_frame_numbers = list(existing_item.to_frame_numbers or [])

        item_remark = _normalize_optional_text(raw_item.get("remark"))
        if item_remark is None and existing_item is not None:
            item_remark = existing_item.remark

        return _ResolvedSalesExchangeDraftItem(
            from_sku_id=from_sku_id_or_issue,
            to_sku_id=to_sku_id_or_issue,
            quantity=quantity,
            difference_amount=difference_amount,
            remark=item_remark,
            frame_numbers=frame_numbers,
            to_frame_numbers=to_frame_numbers,
        )

    def _pick_sales_exchange_existing_item(
        self,
        raw_item: dict[str, Any],
        order: SalesExchangeOrder,
    ) -> SalesExchangeOrderItem | _ResolveIssue | None:
        has_from_reference = any(
            _normalize_optional_text(raw_item.get(key))
            for key in ("from_sku_id", "from_product_query")
        )
        has_to_reference = any(
            _normalize_optional_text(raw_item.get(key))
            for key in ("to_sku_id", "to_product_query")
        )
        if not has_from_reference and not has_to_reference:
            if len(order.items) == 1:
                return order.items[0]
            return _ResolveIssue("items", "要修改的换货明细")
        if len(order.items) == 1:
            return order.items[0]
        return None

    async def _resolve_optional_sales_exchange_sku_reference(
        self,
        raw_item: dict[str, Any],
        *,
        existing_item: SalesExchangeOrderItem | None,
        side: str,
        label: str,
    ) -> uuid.UUID | _ResolveIssue:
        sku_key = f"{side}_sku_id"
        product_key = f"{side}_product_query"
        color_key = f"{side}_color"
        has_reference = any(
            _normalize_optional_text(raw_item.get(key))
            for key in (sku_key, product_key)
        )
        if has_reference:
            return await self._resolve_sku_reference(
                raw_item,
                sku_key=sku_key,
                product_key=product_key,
                color_key=color_key,
                fallback_product_key=None,
                fallback_color_key=None,
                label=label,
            )
        if existing_item is not None:
            return existing_item.from_sku_id if side == "from" else existing_item.to_sku_id
        return _ResolveIssue(product_key, label)

    async def _build_purchase_return_draft_update_payload(
        self,
        order: PurchaseReturnOrder,
        *,
        supplier_name: str | None,
        warehouse_name: str | None,
        remark: str | None,
        raw_items: list[Any],
    ) -> PurchaseReturnOrderUpsert | _ResolveIssue:
        item_inputs_by_sku: dict[uuid.UUID, PurchaseReturnOrderItemInput] = {
            item.sku_id: PurchaseReturnOrderItemInput(
                sku_id=item.sku_id,
                quantity=item.quantity,
                unit_cost=Decimal(str(item.unit_cost)),
                frame_numbers=list(item.frame_numbers or []),
                remark=item.remark,
            )
            for item in order.items
        }
        ordered_sku_ids = [item.sku_id for item in order.items]

        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                return _ResolveIssue("items", "退货明细格式")
            resolved = await self._resolve_purchase_return_update_item(raw_item, order)
            if isinstance(resolved, _ResolveIssue):
                return resolved
            item_inputs_by_sku[resolved.sku_id] = resolved
            if resolved.sku_id not in ordered_sku_ids:
                ordered_sku_ids.append(resolved.sku_id)

        items = [item_inputs_by_sku[sku_id] for sku_id in ordered_sku_ids if sku_id in item_inputs_by_sku]
        return PurchaseReturnOrderUpsert(
            supplier_name=supplier_name if supplier_name is not None else order.supplier_name,
            warehouse_name=warehouse_name if warehouse_name is not None else order.warehouse_name,
            remark=remark if remark is not None else order.remark,
            items=items,
        )

    async def _resolve_purchase_return_update_item(
        self,
        raw_item: dict[str, Any],
        order: PurchaseReturnOrder,
    ) -> PurchaseReturnOrderItemInput | _ResolveIssue:
        has_product_reference = any(
            _normalize_optional_text(raw_item.get(key))
            for key in ("sku_id", "product_query", "query")
        )
        if has_product_reference:
            sku_id_or_issue = await self._resolve_sku_reference(
                raw_item,
                sku_key="sku_id",
                product_key="product_query",
                color_key="color",
                fallback_product_key="query",
                fallback_color_key=None,
                label="退货车型",
            )
            if isinstance(sku_id_or_issue, _ResolveIssue):
                return sku_id_or_issue
            sku_id = sku_id_or_issue
        elif len(order.items) == 1:
            sku_id = order.items[0].sku_id
        else:
            return _ResolveIssue("product_query", "要修改的退货车型")

        existing_item = next((item for item in order.items if item.sku_id == sku_id), None)
        has_frame_numbers = "frame_numbers" in raw_item
        frame_numbers = _normalize_frame_numbers(raw_item.get("frame_numbers")) if has_frame_numbers else []

        quantity = _coerce_positive_int(raw_item.get("quantity"))
        if quantity is None:
            if raw_item.get("quantity") not in (None, ""):
                return _ResolveIssue("quantity", "数量")
            if existing_item is not None:
                quantity = existing_item.quantity
            else:
                quantity = len(frame_numbers) if frame_numbers else None
        if quantity is None:
            return _ResolveIssue("quantity", "数量")

        unit_cost = _coerce_decimal(raw_item.get("unit_cost"))
        if unit_cost is None and raw_item.get("unit_cost") not in (None, ""):
            return _ResolveIssue("unit_cost", "进价")
        if unit_cost is None and existing_item is not None:
            unit_cost = Decimal(str(existing_item.unit_cost))

        if not has_frame_numbers and existing_item is not None:
            frame_numbers = list(existing_item.frame_numbers or [])

        item_remark = _normalize_optional_text(raw_item.get("remark"))
        if item_remark is None and existing_item is not None:
            item_remark = existing_item.remark

        return PurchaseReturnOrderItemInput(
            sku_id=sku_id,
            quantity=quantity,
            unit_cost=unit_cost,
            frame_numbers=frame_numbers,
            remark=item_remark,
        )

    async def _build_purchase_exchange_draft_update_payload(
        self,
        order: PurchaseExchangeOrder,
        *,
        supplier_name: str | None,
        warehouse_name: str | None,
        remark: str | None,
        raw_items: list[Any],
    ) -> PurchaseExchangeOrderUpsert | _ResolveIssue:
        item_inputs_by_pair: dict[tuple[uuid.UUID, uuid.UUID], PurchaseExchangeOrderItemInput] = {
            (item.from_sku_id, item.to_sku_id): PurchaseExchangeOrderItemInput(
                from_sku_id=item.from_sku_id,
                to_sku_id=item.to_sku_id,
                quantity=item.quantity,
                difference_amount=Decimal(str(item.difference_amount)),
                remark=item.remark,
            )
            for item in order.items
        }
        ordered_pairs = [(item.from_sku_id, item.to_sku_id) for item in order.items]

        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                return _ResolveIssue("items", "换货明细格式")
            resolved = await self._resolve_purchase_exchange_update_item(raw_item, order)
            if isinstance(resolved, _ResolveIssue):
                return resolved
            pair = (resolved.from_sku_id, resolved.to_sku_id)
            item_inputs_by_pair[pair] = resolved
            if pair not in ordered_pairs:
                ordered_pairs.append(pair)

        items = [item_inputs_by_pair[pair] for pair in ordered_pairs if pair in item_inputs_by_pair]
        return PurchaseExchangeOrderUpsert(
            supplier_name=supplier_name if supplier_name is not None else order.supplier_name,
            warehouse_name=warehouse_name if warehouse_name is not None else order.warehouse_name,
            remark=remark if remark is not None else order.remark,
            items=items,
        )

    async def _resolve_purchase_exchange_update_item(
        self,
        raw_item: dict[str, Any],
        order: PurchaseExchangeOrder,
    ) -> PurchaseExchangeOrderItemInput | _ResolveIssue:
        existing_item = self._pick_purchase_exchange_existing_item(raw_item, order)
        if isinstance(existing_item, _ResolveIssue):
            return existing_item

        from_sku_id_or_issue = await self._resolve_optional_exchange_sku_reference(
            raw_item,
            existing_item=existing_item,
            side="from",
            label="换出车型",
        )
        if isinstance(from_sku_id_or_issue, _ResolveIssue):
            return from_sku_id_or_issue
        to_sku_id_or_issue = await self._resolve_optional_exchange_sku_reference(
            raw_item,
            existing_item=existing_item,
            side="to",
            label="换入车型",
        )
        if isinstance(to_sku_id_or_issue, _ResolveIssue):
            return to_sku_id_or_issue

        quantity = _coerce_positive_int(raw_item.get("quantity"))
        if quantity is None:
            if raw_item.get("quantity") not in (None, ""):
                return _ResolveIssue("quantity", "数量")
            quantity = existing_item.quantity if existing_item is not None else None
        if quantity is None:
            return _ResolveIssue("quantity", "数量")

        difference_amount = _coerce_decimal_signed(raw_item.get("difference_amount"))
        if difference_amount is None and raw_item.get("difference_amount") not in (None, ""):
            return _ResolveIssue("difference_amount", "差额")
        if difference_amount is None and existing_item is not None:
            difference_amount = Decimal(str(existing_item.difference_amount))
        if difference_amount is None:
            difference_amount = Decimal("0")

        item_remark = _normalize_optional_text(raw_item.get("remark"))
        if item_remark is None and existing_item is not None:
            item_remark = existing_item.remark

        return PurchaseExchangeOrderItemInput(
            from_sku_id=from_sku_id_or_issue,
            to_sku_id=to_sku_id_or_issue,
            quantity=quantity,
            difference_amount=difference_amount,
            remark=item_remark,
        )

    def _pick_purchase_exchange_existing_item(
        self,
        raw_item: dict[str, Any],
        order: PurchaseExchangeOrder,
    ) -> PurchaseExchangeOrderItem | _ResolveIssue | None:
        has_from_reference = any(
            _normalize_optional_text(raw_item.get(key))
            for key in ("from_sku_id", "from_product_query")
        )
        has_to_reference = any(
            _normalize_optional_text(raw_item.get(key))
            for key in ("to_sku_id", "to_product_query")
        )
        if not has_from_reference and not has_to_reference:
            if len(order.items) == 1:
                return order.items[0]
            return _ResolveIssue("items", "要修改的换货明细")
        if len(order.items) == 1:
            return order.items[0]
        return None

    async def _resolve_optional_exchange_sku_reference(
        self,
        raw_item: dict[str, Any],
        *,
        existing_item: PurchaseExchangeOrderItem | None,
        side: str,
        label: str,
    ) -> uuid.UUID | _ResolveIssue:
        sku_key = f"{side}_sku_id"
        product_key = f"{side}_product_query"
        color_key = f"{side}_color"
        has_reference = any(
            _normalize_optional_text(raw_item.get(key))
            for key in (sku_key, product_key)
        )
        if has_reference:
            return await self._resolve_sku_reference(
                raw_item,
                sku_key=sku_key,
                product_key=product_key,
                color_key=color_key,
                fallback_product_key=None,
                fallback_color_key=None,
                label=label,
            )
        if existing_item is not None:
            return existing_item.from_sku_id if side == "from" else existing_item.to_sku_id
        return _ResolveIssue(product_key, label)

    async def _resolve_purchase_return_item(
        self,
        raw_item: dict[str, Any],
    ) -> _ResolvedPurchaseReturnDraftItem | _ResolveIssue:
        quantity = _coerce_positive_int(raw_item.get("quantity"))
        if quantity is None:
            return _ResolveIssue("quantity", "数量")

        unit_cost = _coerce_decimal(raw_item.get("unit_cost"))
        remark = _normalize_optional_text(raw_item.get("remark"))
        frame_numbers = _normalize_frame_numbers(raw_item.get("frame_numbers"))
        sku_id = _coerce_uuid(raw_item.get("sku_id"))
        if sku_id is not None:
            if await self._sku_exists(sku_id):
                return _ResolvedPurchaseReturnDraftItem(
                    sku_id=sku_id,
                    quantity=quantity,
                    unit_cost=unit_cost,
                    remark=remark,
                    frame_numbers=frame_numbers,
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

        return _ResolvedPurchaseReturnDraftItem(
            sku_id=sku.id,
            quantity=quantity,
            unit_cost=unit_cost,
            remark=remark,
            frame_numbers=frame_numbers,
        )

    async def _resolve_purchase_exchange_item(
        self,
        raw_item: dict[str, Any],
    ) -> _ResolvedPurchaseExchangeDraftItem | _ResolveIssue:
        quantity = _coerce_positive_int(raw_item.get("quantity"))
        if quantity is None:
            return _ResolveIssue("quantity", "数量")

        from_sku_id_or_issue = await self._resolve_sku_reference(
            raw_item,
            sku_key="from_sku_id",
            product_key="from_product_query",
            color_key="from_color",
            fallback_product_key="product_query",
            fallback_color_key="color",
            label="换出车型",
        )
        if isinstance(from_sku_id_or_issue, _ResolveIssue):
            return from_sku_id_or_issue

        to_sku_id_or_issue = await self._resolve_sku_reference(
            raw_item,
            sku_key="to_sku_id",
            product_key="to_product_query",
            color_key="to_color",
            fallback_product_key=None,
            fallback_color_key=None,
            label="换入车型",
        )
        if isinstance(to_sku_id_or_issue, _ResolveIssue):
            return to_sku_id_or_issue

        return _ResolvedPurchaseExchangeDraftItem(
            from_sku_id=from_sku_id_or_issue,
            to_sku_id=to_sku_id_or_issue,
            quantity=quantity,
            difference_amount=_coerce_decimal_signed(raw_item.get("difference_amount")) or Decimal("0"),
            remark=_normalize_optional_text(raw_item.get("remark")),
        )

    async def _resolve_stock_out_item(self, raw_item: dict[str, Any]) -> _ResolvedStockOutDraftItem | _ResolveIssue:
        quantity = _coerce_positive_int(raw_item.get("quantity"))
        if quantity is None:
            return _ResolveIssue("quantity", "数量")

        unit_price = _coerce_decimal(raw_item.get("unit_price"))
        remark = _normalize_optional_text(raw_item.get("remark"))
        frame_numbers = _normalize_frame_numbers(raw_item.get("frame_numbers"))
        sku_id = _coerce_uuid(raw_item.get("sku_id"))
        if sku_id is not None:
            if await self._sku_exists(sku_id):
                return _ResolvedStockOutDraftItem(
                    sku_id=sku_id,
                    quantity=quantity,
                    unit_price=unit_price,
                    remark=remark,
                    frame_numbers=frame_numbers,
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
            frame_numbers=frame_numbers,
        )

    async def _resolve_sales_return_item(
        self,
        raw_item: dict[str, Any],
    ) -> _ResolvedSalesReturnDraftItem | _ResolveIssue:
        quantity = _coerce_positive_int(raw_item.get("quantity"))
        if quantity is None:
            return _ResolveIssue("quantity", "数量")

        unit_price = _coerce_decimal(raw_item.get("unit_price"))
        remark = _normalize_optional_text(raw_item.get("remark"))
        frame_numbers = _normalize_frame_numbers(raw_item.get("frame_numbers"))
        sku_id = _coerce_uuid(raw_item.get("sku_id"))
        if sku_id is not None:
            if await self._sku_exists(sku_id):
                return _ResolvedSalesReturnDraftItem(
                    sku_id=sku_id,
                    quantity=quantity,
                    unit_price=unit_price,
                    remark=remark,
                    frame_numbers=frame_numbers,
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

        return _ResolvedSalesReturnDraftItem(
            sku_id=sku.id,
            quantity=quantity,
            unit_price=unit_price,
            remark=remark,
            frame_numbers=frame_numbers,
        )

    async def _resolve_sales_exchange_item(
        self,
        raw_item: dict[str, Any],
    ) -> _ResolvedSalesExchangeDraftItem | _ResolveIssue:
        quantity = _coerce_positive_int(raw_item.get("quantity"))
        if quantity is None:
            return _ResolveIssue("quantity", "数量")

        from_sku_id_or_issue = await self._resolve_sku_reference(
            raw_item,
            sku_key="from_sku_id",
            product_key="from_product_query",
            color_key="from_color",
            fallback_product_key="product_query",
            fallback_color_key="color",
            label="换出车型",
        )
        if isinstance(from_sku_id_or_issue, _ResolveIssue):
            return from_sku_id_or_issue

        to_sku_id_or_issue = await self._resolve_sku_reference(
            raw_item,
            sku_key="to_sku_id",
            product_key="to_product_query",
            color_key="to_color",
            fallback_product_key=None,
            fallback_color_key=None,
            label="换入车型",
        )
        if isinstance(to_sku_id_or_issue, _ResolveIssue):
            return to_sku_id_or_issue

        return _ResolvedSalesExchangeDraftItem(
            from_sku_id=from_sku_id_or_issue,
            to_sku_id=to_sku_id_or_issue,
            quantity=quantity,
            difference_amount=_coerce_decimal_signed(raw_item.get("difference_amount")) or Decimal("0"),
            remark=_normalize_optional_text(raw_item.get("remark")),
            frame_numbers=_normalize_frame_numbers(raw_item.get("frame_numbers")),
            to_frame_numbers=_normalize_frame_numbers(raw_item.get("to_frame_numbers")),
        )

    async def _resolve_sku_reference(
        self,
        raw_item: dict[str, Any],
        *,
        sku_key: str,
        product_key: str,
        color_key: str,
        fallback_product_key: str | None,
        fallback_color_key: str | None,
        label: str,
    ) -> uuid.UUID | _ResolveIssue:
        sku_id = _coerce_uuid(raw_item.get(sku_key))
        if sku_id is not None:
            if await self._sku_exists(sku_id):
                return sku_id
            return _ResolveIssue(sku_key, f"有效{label}")

        product_query = _normalize_optional_text(raw_item.get(product_key))
        if product_query is None and fallback_product_key is not None:
            product_query = _normalize_optional_text(raw_item.get(fallback_product_key))
        color = _normalize_optional_text(raw_item.get(color_key))
        if color is None and fallback_color_key is not None:
            color = _normalize_optional_text(raw_item.get(fallback_color_key))
        if not product_query:
            return _ResolveIssue(product_key, label)

        vehicle = await self._find_single_vehicle(product_query)
        if vehicle is None:
            return _ResolveIssue(product_key, f"系统里能唯一匹配的{label}（{product_query}）")

        sku = self._find_sku(vehicle, color=color)
        if sku is None:
            color_hint = f"{vehicle.model_name} 的颜色 {color}" if color else f"{vehicle.model_name} 的颜色"
            return _ResolveIssue(color_key, color_hint)
        return sku.id

    async def _resolve_purchase_order_draft_for_confirm(
        self,
        *,
        order_no: str | None,
        query: str | None,
    ) -> PurchaseOrder | _ResolveIssue:
        if order_no:
            order = await self._find_purchase_order_by_no(order_no, status="草稿")
            if order is not None:
                return order
            existing = await self._find_purchase_order_by_no(order_no, status=None)
            if existing is not None:
                return _ResolveIssue(
                    "order_no",
                    f"{existing.order_no} 当前状态是{existing.status}，只有草稿单可以确认下单",
                )
            return _ResolveIssue("order_no", f"没有找到单号为 {order_no} 的采购下单草稿")

        if not query:
            return _ResolveIssue("query", "要确认的采购下单草稿或单号")

        like = f"%{query}%"
        stmt = (
            select(PurchaseOrder)
            .options(selectinload(PurchaseOrder.items))
            .where(
                PurchaseOrder.owner_user_id == self.owner_user_id,
                PurchaseOrder.status == "草稿",
                or_(
                    PurchaseOrder.order_no.ilike(like),
                    PurchaseOrder.supplier_name.ilike(like),
                    PurchaseOrder.remark.ilike(like),
                    PurchaseOrder.items.any(
                        or_(
                            PurchaseOrderItem.vehicle_name.ilike(like),
                            PurchaseOrderItem.brand.ilike(like),
                            PurchaseOrderItem.sku_color.ilike(like),
                        )
                    ),
                ),
            )
            .order_by(PurchaseOrder.ordered_at.desc(), PurchaseOrder.created_at.desc())
            .limit(10)
        )
        candidates = (await self.db.execute(stmt)).scalars().unique().all()
        if not candidates:
            return _ResolveIssue("query", f"没有找到与 {query} 匹配的采购下单草稿")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            order
            for order in candidates
            if any(normalized_query == _normalize_match_text(text) for text in _purchase_order_search_texts(order))
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(candidates) == 1:
            return candidates[0]

        labels = "、".join(_format_purchase_order_candidate(order) for order in candidates[:5])
        return _ResolveIssue("query", f"匹配到多张采购下单草稿：{labels}，请提供单号")

    async def _find_purchase_order_by_no(self, order_no: str, *, status: str | None) -> PurchaseOrder | None:
        stmt = (
            select(PurchaseOrder)
            .options(selectinload(PurchaseOrder.items))
            .where(
                PurchaseOrder.owner_user_id == self.owner_user_id,
                PurchaseOrder.order_no == order_no,
            )
        )
        if status is not None:
            stmt = stmt.where(PurchaseOrder.status == status)
        return (await self.db.execute(stmt)).scalars().unique().one_or_none()

    async def _resolve_purchase_order_draft_for_update(
        self,
        *,
        order_no: str | None,
        query: str | None,
    ) -> PurchaseOrder | _ResolveIssue:
        if order_no:
            order = await self._find_purchase_order_by_no(order_no, status="草稿")
            if order is not None:
                return order
            existing = await self._find_purchase_order_by_no(order_no, status=None)
            if existing is not None:
                return _ResolveIssue(
                    "order_no",
                    f"{existing.order_no} 当前状态是{existing.status}，只有草稿单可以修改",
                )
            return _ResolveIssue("order_no", f"没有找到单号为 {order_no} 的采购下单草稿")

        if not query:
            return _ResolveIssue("query", "要修改的采购草稿或单号")

        like = f"%{query}%"
        stmt = (
            select(PurchaseOrder)
            .options(selectinload(PurchaseOrder.items))
            .where(
                PurchaseOrder.owner_user_id == self.owner_user_id,
                PurchaseOrder.status == "草稿",
                or_(
                    PurchaseOrder.order_no.ilike(like),
                    PurchaseOrder.supplier_name.ilike(like),
                    PurchaseOrder.remark.ilike(like),
                    PurchaseOrder.items.any(
                        or_(
                            PurchaseOrderItem.vehicle_name.ilike(like),
                            PurchaseOrderItem.brand.ilike(like),
                            PurchaseOrderItem.sku_color.ilike(like),
                        )
                    ),
                ),
            )
            .order_by(PurchaseOrder.ordered_at.desc(), PurchaseOrder.created_at.desc())
            .limit(10)
        )
        candidates = (await self.db.execute(stmt)).scalars().unique().all()
        if not candidates:
            return _ResolveIssue("query", f"没有找到与 {query} 匹配的采购下单草稿")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            order
            for order in candidates
            if any(normalized_query == _normalize_match_text(text) for text in _purchase_order_search_texts(order))
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(candidates) == 1:
            return candidates[0]

        labels = "、".join(_format_purchase_order_candidate(order) for order in candidates[:5])
        return _ResolveIssue("query", f"匹配到多张采购下单草稿：{labels}，请提供单号")

    async def _resolve_stock_in_draft_for_confirm(
        self,
        *,
        order_no: str | None,
        query: str | None,
    ) -> StockInOrder | _ResolveIssue:
        if order_no:
            order = await self._find_stock_in_order_by_no(order_no, status="草稿")
            if order is not None:
                return order
            existing = await self._find_stock_in_order_by_no(order_no, status=None)
            if existing is not None:
                return _ResolveIssue(
                    "order_no",
                    f"{existing.order_no} 当前状态是{existing.status}，只有草稿单可以确认入库",
                )
            return _ResolveIssue("order_no", f"没有找到单号为 {order_no} 的入库草稿")

        if not query:
            return _ResolveIssue("query", "要确认的入库草稿或单号")

        like = f"%{query}%"
        stmt = (
            select(StockInOrder)
            .options(selectinload(StockInOrder.items))
            .where(
                StockInOrder.owner_user_id == self.owner_user_id,
                StockInOrder.status == "草稿",
                or_(
                    StockInOrder.order_no.ilike(like),
                    StockInOrder.supplier_name.ilike(like),
                    StockInOrder.handler_name.ilike(like),
                    StockInOrder.items.any(
                        or_(
                            StockInOrderItem.vehicle_name.ilike(like),
                            StockInOrderItem.brand.ilike(like),
                            StockInOrderItem.sku_color.ilike(like),
                        )
                    ),
                ),
            )
            .order_by(StockInOrder.inbound_at.desc(), StockInOrder.created_at.desc())
            .limit(10)
        )
        candidates = (await self.db.execute(stmt)).scalars().unique().all()
        if not candidates:
            return _ResolveIssue("query", f"没有找到与 {query} 匹配的入库草稿")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            order
            for order in candidates
            if any(normalized_query == _normalize_match_text(text) for text in _stock_in_order_search_texts(order))
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(candidates) == 1:
            return candidates[0]

        labels = "、".join(_format_stock_in_order_candidate(order) for order in candidates[:5])
        return _ResolveIssue("query", f"匹配到多张入库草稿：{labels}，请提供单号")

    async def _resolve_stock_in_draft_for_update(
        self,
        *,
        order_no: str | None,
        query: str | None,
    ) -> StockInOrder | _ResolveIssue:
        if order_no:
            order = await self._find_stock_in_order_by_no(order_no, status="草稿")
            if order is not None:
                return order
            existing = await self._find_stock_in_order_by_no(order_no, status=None)
            if existing is not None:
                return _ResolveIssue(
                    "order_no",
                    f"{existing.order_no} 当前状态是{existing.status}，只有草稿单可以修改",
                )
            return _ResolveIssue("order_no", f"没有找到单号为 {order_no} 的入库草稿")

        if not query:
            return _ResolveIssue("query", "要修改的入库草稿或单号")

        like = f"%{query}%"
        stmt = (
            select(StockInOrder)
            .options(selectinload(StockInOrder.items))
            .where(
                StockInOrder.owner_user_id == self.owner_user_id,
                StockInOrder.status == "草稿",
                or_(
                    StockInOrder.order_no.ilike(like),
                    StockInOrder.supplier_name.ilike(like),
                    StockInOrder.handler_name.ilike(like),
                    StockInOrder.items.any(
                        or_(
                            StockInOrderItem.vehicle_name.ilike(like),
                            StockInOrderItem.brand.ilike(like),
                            StockInOrderItem.sku_color.ilike(like),
                        )
                    ),
                ),
            )
            .order_by(StockInOrder.inbound_at.desc(), StockInOrder.created_at.desc())
            .limit(10)
        )
        candidates = (await self.db.execute(stmt)).scalars().unique().all()
        if not candidates:
            return _ResolveIssue("query", f"没有找到与 {query} 匹配的入库草稿")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            order
            for order in candidates
            if any(normalized_query == _normalize_match_text(text) for text in _stock_in_order_search_texts(order))
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(candidates) == 1:
            return candidates[0]

        labels = "、".join(_format_stock_in_order_candidate(order) for order in candidates[:5])
        return _ResolveIssue("query", f"匹配到多张入库草稿：{labels}，请提供单号")

    async def _resolve_purchase_order_for_mark_inbound(
        self,
        *,
        order_no: str | None,
        query: str | None,
    ) -> PurchaseOrder | _ResolveIssue:
        if order_no:
            order = await self._find_purchase_order_by_no(order_no, status="已下单")
            if order is not None:
                return order
            existing = await self._find_purchase_order_by_no(order_no, status=None)
            if existing is not None:
                return _ResolveIssue(
                    "order_no",
                    f"{existing.order_no} 当前状态是{existing.status}，只有已下单采购单可以标记已入库",
                )
            return _ResolveIssue("order_no", f"没有找到单号为 {order_no} 的已下单采购单")

        if not query:
            return _ResolveIssue("query", "要标记已入库的采购单或单号")

        like = f"%{query}%"
        stmt = (
            select(PurchaseOrder)
            .options(selectinload(PurchaseOrder.items))
            .where(
                PurchaseOrder.owner_user_id == self.owner_user_id,
                PurchaseOrder.status == "已下单",
                or_(
                    PurchaseOrder.order_no.ilike(like),
                    PurchaseOrder.supplier_name.ilike(like),
                    PurchaseOrder.remark.ilike(like),
                    PurchaseOrder.items.any(
                        or_(
                            PurchaseOrderItem.vehicle_name.ilike(like),
                            PurchaseOrderItem.brand.ilike(like),
                            PurchaseOrderItem.sku_color.ilike(like),
                        )
                    ),
                ),
            )
            .order_by(PurchaseOrder.ordered_at.desc(), PurchaseOrder.created_at.desc())
            .limit(10)
        )
        candidates = (await self.db.execute(stmt)).scalars().unique().all()
        if not candidates:
            return _ResolveIssue("query", f"没有找到与 {query} 匹配的已下单采购单")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            order
            for order in candidates
            if any(normalized_query == _normalize_match_text(text) for text in _purchase_order_search_texts(order))
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(candidates) == 1:
            return candidates[0]

        labels = "、".join(_format_purchase_order_candidate(order) for order in candidates[:5])
        return _ResolveIssue("query", f"匹配到多张已下单采购单：{labels}，请提供单号")

    async def _resolve_purchase_return_draft_for_confirm(
        self,
        *,
        order_no: str | None,
        query: str | None,
    ) -> PurchaseReturnOrder | _ResolveIssue:
        if order_no:
            order = await self._find_purchase_return_order_by_no(order_no, status="草稿")
            if order is not None:
                return order
            existing = await self._find_purchase_return_order_by_no(order_no, status=None)
            if existing is not None:
                return _ResolveIssue(
                    "order_no",
                    f"{existing.order_no} 当前状态是{existing.status}，只有草稿单可以确认退货",
                )
            return _ResolveIssue("order_no", f"没有找到单号为 {order_no} 的采购退货草稿")

        if not query:
            return _ResolveIssue("query", "要确认的采购退货草稿或单号")

        like = f"%{query}%"
        stmt = (
            select(PurchaseReturnOrder)
            .options(selectinload(PurchaseReturnOrder.items))
            .where(
                PurchaseReturnOrder.owner_user_id == self.owner_user_id,
                PurchaseReturnOrder.status == "草稿",
                or_(
                    PurchaseReturnOrder.order_no.ilike(like),
                    PurchaseReturnOrder.supplier_name.ilike(like),
                    PurchaseReturnOrder.remark.ilike(like),
                    PurchaseReturnOrder.items.any(
                        or_(
                            PurchaseReturnOrderItem.vehicle_name.ilike(like),
                            PurchaseReturnOrderItem.brand.ilike(like),
                            PurchaseReturnOrderItem.sku_color.ilike(like),
                        )
                    ),
                ),
            )
            .order_by(PurchaseReturnOrder.return_at.desc(), PurchaseReturnOrder.created_at.desc())
            .limit(10)
        )
        candidates = (await self.db.execute(stmt)).scalars().unique().all()
        if not candidates:
            return _ResolveIssue("query", f"没有找到与 {query} 匹配的采购退货草稿")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            order
            for order in candidates
            if any(normalized_query == _normalize_match_text(text) for text in _purchase_return_search_texts(order))
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(candidates) == 1:
            return candidates[0]

        labels = "、".join(_format_purchase_return_candidate(order) for order in candidates[:5])
        return _ResolveIssue("query", f"匹配到多张采购退货草稿：{labels}，请提供单号")

    async def _resolve_purchase_return_draft_for_update(
        self,
        *,
        order_no: str | None,
        query: str | None,
    ) -> PurchaseReturnOrder | _ResolveIssue:
        if order_no:
            order = await self._find_purchase_return_order_by_no(order_no, status="草稿")
            if order is not None:
                return order
            existing = await self._find_purchase_return_order_by_no(order_no, status=None)
            if existing is not None:
                return _ResolveIssue(
                    "order_no",
                    f"{existing.order_no} 当前状态是{existing.status}，只有草稿单可以修改退货",
                )
            return _ResolveIssue("order_no", f"没有找到单号为 {order_no} 的采购退货草稿")

        if not query:
            return _ResolveIssue("query", "要修改的采购退货草稿或单号")

        like = f"%{query}%"
        stmt = (
            select(PurchaseReturnOrder)
            .options(selectinload(PurchaseReturnOrder.items))
            .where(
                PurchaseReturnOrder.owner_user_id == self.owner_user_id,
                PurchaseReturnOrder.status == "草稿",
                or_(
                    PurchaseReturnOrder.order_no.ilike(like),
                    PurchaseReturnOrder.supplier_name.ilike(like),
                    PurchaseReturnOrder.remark.ilike(like),
                    PurchaseReturnOrder.items.any(
                        or_(
                            PurchaseReturnOrderItem.vehicle_name.ilike(like),
                            PurchaseReturnOrderItem.brand.ilike(like),
                            PurchaseReturnOrderItem.sku_color.ilike(like),
                        )
                    ),
                ),
            )
            .order_by(PurchaseReturnOrder.return_at.desc(), PurchaseReturnOrder.created_at.desc())
            .limit(10)
        )
        candidates = (await self.db.execute(stmt)).scalars().unique().all()
        if not candidates:
            return _ResolveIssue("query", f"没有找到与 {query} 匹配的采购退货草稿")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            order
            for order in candidates
            if any(normalized_query == _normalize_match_text(text) for text in _purchase_return_search_texts(order))
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(candidates) == 1:
            return candidates[0]

        labels = "、".join(_format_purchase_return_candidate(order) for order in candidates[:5])
        return _ResolveIssue("query", f"匹配到多张采购退货草稿：{labels}，请提供单号")

    async def _find_purchase_return_order_by_no(
        self,
        order_no: str,
        *,
        status: str | None,
    ) -> PurchaseReturnOrder | None:
        stmt = (
            select(PurchaseReturnOrder)
            .options(selectinload(PurchaseReturnOrder.items))
            .where(
                PurchaseReturnOrder.owner_user_id == self.owner_user_id,
                PurchaseReturnOrder.order_no == order_no,
            )
        )
        if status is not None:
            stmt = stmt.where(PurchaseReturnOrder.status == status)
        return (await self.db.execute(stmt)).scalars().unique().one_or_none()

    async def _resolve_purchase_exchange_draft_for_confirm(
        self,
        *,
        order_no: str | None,
        query: str | None,
    ) -> PurchaseExchangeOrder | _ResolveIssue:
        if order_no:
            order = await self._find_purchase_exchange_order_by_no(order_no, status="草稿")
            if order is not None:
                return order
            existing = await self._find_purchase_exchange_order_by_no(order_no, status=None)
            if existing is not None:
                return _ResolveIssue(
                    "order_no",
                    f"{existing.order_no} 当前状态是{existing.status}，只有草稿单可以确认换货",
                )
            return _ResolveIssue("order_no", f"没有找到单号为 {order_no} 的采购换货草稿")

        if not query:
            return _ResolveIssue("query", "要确认的采购换货草稿或单号")

        like = f"%{query}%"
        stmt = (
            select(PurchaseExchangeOrder)
            .options(selectinload(PurchaseExchangeOrder.items))
            .where(
                PurchaseExchangeOrder.owner_user_id == self.owner_user_id,
                PurchaseExchangeOrder.status == "草稿",
                or_(
                    PurchaseExchangeOrder.order_no.ilike(like),
                    PurchaseExchangeOrder.supplier_name.ilike(like),
                    PurchaseExchangeOrder.remark.ilike(like),
                    PurchaseExchangeOrder.items.any(
                        or_(
                            PurchaseExchangeOrderItem.from_vehicle_name.ilike(like),
                            PurchaseExchangeOrderItem.from_sku_color.ilike(like),
                            PurchaseExchangeOrderItem.to_vehicle_name.ilike(like),
                            PurchaseExchangeOrderItem.to_sku_color.ilike(like),
                        )
                    ),
                ),
            )
            .order_by(PurchaseExchangeOrder.exchange_at.desc(), PurchaseExchangeOrder.created_at.desc())
            .limit(10)
        )
        candidates = (await self.db.execute(stmt)).scalars().unique().all()
        if not candidates:
            return _ResolveIssue("query", f"没有找到与 {query} 匹配的采购换货草稿")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            order
            for order in candidates
            if any(normalized_query == _normalize_match_text(text) for text in _purchase_exchange_search_texts(order))
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(candidates) == 1:
            return candidates[0]

        labels = "、".join(_format_purchase_exchange_candidate(order) for order in candidates[:5])
        return _ResolveIssue("query", f"匹配到多张采购换货草稿：{labels}，请提供单号")

    async def _resolve_purchase_exchange_draft_for_update(
        self,
        *,
        order_no: str | None,
        query: str | None,
    ) -> PurchaseExchangeOrder | _ResolveIssue:
        if order_no:
            order = await self._find_purchase_exchange_order_by_no(order_no, status="草稿")
            if order is not None:
                return order
            existing = await self._find_purchase_exchange_order_by_no(order_no, status=None)
            if existing is not None:
                return _ResolveIssue(
                    "order_no",
                    f"{existing.order_no} 当前状态是{existing.status}，只有草稿单可以修改换货",
                )
            return _ResolveIssue("order_no", f"没有找到单号为 {order_no} 的采购换货草稿")

        if not query:
            return _ResolveIssue("query", "要修改的采购换货草稿或单号")

        like = f"%{query}%"
        stmt = (
            select(PurchaseExchangeOrder)
            .options(selectinload(PurchaseExchangeOrder.items))
            .where(
                PurchaseExchangeOrder.owner_user_id == self.owner_user_id,
                PurchaseExchangeOrder.status == "草稿",
                or_(
                    PurchaseExchangeOrder.order_no.ilike(like),
                    PurchaseExchangeOrder.supplier_name.ilike(like),
                    PurchaseExchangeOrder.remark.ilike(like),
                    PurchaseExchangeOrder.items.any(
                        or_(
                            PurchaseExchangeOrderItem.from_vehicle_name.ilike(like),
                            PurchaseExchangeOrderItem.from_sku_color.ilike(like),
                            PurchaseExchangeOrderItem.to_vehicle_name.ilike(like),
                            PurchaseExchangeOrderItem.to_sku_color.ilike(like),
                        )
                    ),
                ),
            )
            .order_by(PurchaseExchangeOrder.exchange_at.desc(), PurchaseExchangeOrder.created_at.desc())
            .limit(10)
        )
        candidates = (await self.db.execute(stmt)).scalars().unique().all()
        if not candidates:
            return _ResolveIssue("query", f"没有找到与 {query} 匹配的采购换货草稿")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            order
            for order in candidates
            if any(normalized_query == _normalize_match_text(text) for text in _purchase_exchange_search_texts(order))
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(candidates) == 1:
            return candidates[0]

        labels = "、".join(_format_purchase_exchange_candidate(order) for order in candidates[:5])
        return _ResolveIssue("query", f"匹配到多张采购换货草稿：{labels}，请提供单号")

    async def _find_purchase_exchange_order_by_no(
        self,
        order_no: str,
        *,
        status: str | None,
    ) -> PurchaseExchangeOrder | None:
        stmt = (
            select(PurchaseExchangeOrder)
            .options(selectinload(PurchaseExchangeOrder.items))
            .where(
                PurchaseExchangeOrder.owner_user_id == self.owner_user_id,
                PurchaseExchangeOrder.order_no == order_no,
            )
        )
        if status is not None:
            stmt = stmt.where(PurchaseExchangeOrder.status == status)
        return (await self.db.execute(stmt)).scalars().unique().one_or_none()

    async def _resolve_stock_out_draft_for_confirm(
        self,
        *,
        order_no: str | None,
        query: str | None,
    ) -> StockOutOrder | _ResolveIssue:
        if order_no:
            order = await self._find_stock_out_order_by_no(order_no, status="草稿")
            if order is not None:
                return order
            existing = await self._find_stock_out_order_by_no(order_no, status=None)
            if existing is not None:
                return _ResolveIssue(
                    "order_no",
                    f"{existing.order_no} 当前状态是{existing.status}，只有草稿单可以确认出库",
                )
            return _ResolveIssue("order_no", f"没有找到单号为 {order_no} 的销售出库草稿")

        if not query:
            return _ResolveIssue("query", "要确认的销售出库草稿或单号")

        like = f"%{query}%"
        stmt = (
            select(StockOutOrder)
            .options(selectinload(StockOutOrder.items))
            .where(
                StockOutOrder.owner_user_id == self.owner_user_id,
                StockOutOrder.status == "草稿",
                or_(
                    StockOutOrder.order_no.ilike(like),
                    StockOutOrder.customer_name.ilike(like),
                    StockOutOrder.remark.ilike(like),
                    StockOutOrder.items.any(
                        or_(
                            StockOutOrderItem.vehicle_name.ilike(like),
                            StockOutOrderItem.brand.ilike(like),
                            StockOutOrderItem.sku_color.ilike(like),
                        )
                    ),
                ),
            )
            .order_by(StockOutOrder.outbound_at.desc(), StockOutOrder.created_at.desc())
            .limit(10)
        )
        candidates = (await self.db.execute(stmt)).scalars().unique().all()
        if not candidates:
            return _ResolveIssue("query", f"没有找到与 {query} 匹配的销售出库草稿")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            order
            for order in candidates
            if any(normalized_query == _normalize_match_text(text) for text in _stock_out_order_search_texts(order))
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(candidates) == 1:
            return candidates[0]

        labels = "、".join(_format_stock_out_order_candidate(order) for order in candidates[:5])
        return _ResolveIssue("query", f"匹配到多张销售出库草稿：{labels}，请提供单号")

    async def _resolve_stock_out_draft_for_update(
        self,
        *,
        order_no: str | None,
        query: str | None,
    ) -> StockOutOrder | _ResolveIssue:
        if order_no:
            order = await self._find_stock_out_order_by_no(order_no, status="草稿")
            if order is not None:
                return order
            existing = await self._find_stock_out_order_by_no(order_no, status=None)
            if existing is not None:
                return _ResolveIssue(
                    "order_no",
                    f"{existing.order_no} 当前状态是{existing.status}，只有草稿单可以修改出库",
                )
            return _ResolveIssue("order_no", f"没有找到单号为 {order_no} 的销售出库草稿")

        if not query:
            return _ResolveIssue("query", "要修改的销售出库草稿或单号")

        like = f"%{query}%"
        stmt = (
            select(StockOutOrder)
            .options(selectinload(StockOutOrder.items))
            .where(
                StockOutOrder.owner_user_id == self.owner_user_id,
                StockOutOrder.status == "草稿",
                or_(
                    StockOutOrder.order_no.ilike(like),
                    StockOutOrder.customer_name.ilike(like),
                    StockOutOrder.remark.ilike(like),
                    StockOutOrder.items.any(
                        or_(
                            StockOutOrderItem.vehicle_name.ilike(like),
                            StockOutOrderItem.brand.ilike(like),
                            StockOutOrderItem.sku_color.ilike(like),
                        )
                    ),
                ),
            )
            .order_by(StockOutOrder.outbound_at.desc(), StockOutOrder.created_at.desc())
            .limit(10)
        )
        candidates = (await self.db.execute(stmt)).scalars().unique().all()
        if not candidates:
            return _ResolveIssue("query", f"没有找到与 {query} 匹配的销售出库草稿")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            order
            for order in candidates
            if any(normalized_query == _normalize_match_text(text) for text in _stock_out_order_search_texts(order))
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(candidates) == 1:
            return candidates[0]

        labels = "、".join(_format_stock_out_order_candidate(order) for order in candidates[:5])
        return _ResolveIssue("query", f"匹配到多张销售出库草稿：{labels}，请提供单号")

    async def _find_stock_out_order_by_no(self, order_no: str, *, status: str | None) -> StockOutOrder | None:
        stmt = (
            select(StockOutOrder)
            .options(selectinload(StockOutOrder.items))
            .where(
                StockOutOrder.owner_user_id == self.owner_user_id,
                StockOutOrder.order_no == order_no,
            )
        )
        if status is not None:
            stmt = stmt.where(StockOutOrder.status == status)
        return (await self.db.execute(stmt)).scalars().unique().one_or_none()

    async def _find_stock_out_order_by_id(
        self,
        order_id: uuid.UUID,
        *,
        status: str | None,
    ) -> StockOutOrder | None:
        stmt = (
            select(StockOutOrder)
            .options(selectinload(StockOutOrder.items))
            .where(
                StockOutOrder.owner_user_id == self.owner_user_id,
                StockOutOrder.id == order_id,
            )
        )
        if status is not None:
            stmt = stmt.where(StockOutOrder.status == status)
        return (await self.db.execute(stmt)).scalars().unique().one_or_none()

    async def _resolve_source_stock_out_order_for_sales_change(
        self,
        *,
        source_stock_out_order_id: uuid.UUID | None,
        source_stock_out_order_no: str | None,
        customer_name: str | None,
        business_type: str | None,
        source_sku_quantities: dict[uuid.UUID, int],
        frame_numbers: list[str],
        action_label: str,
    ) -> StockOutOrder | _ResolveIssue:
        if source_stock_out_order_id is not None:
            order = await self._find_stock_out_order_by_id(source_stock_out_order_id, status=None)
            if order is None:
                return _ResolveIssue("source_stock_out_order_id", "原销售出库单")
            issue = self._validate_source_stock_out_order(
                order,
                customer_name=customer_name,
                business_type=business_type,
                source_sku_quantities=source_sku_quantities,
                action_label=action_label,
            )
            return issue or order

        if source_stock_out_order_no:
            order = await self._find_stock_out_order_by_no(source_stock_out_order_no, status=None)
            if order is None:
                return _ResolveIssue("source_stock_out_order_no", f"没有找到原销售出库单 {source_stock_out_order_no}")
            issue = self._validate_source_stock_out_order(
                order,
                customer_name=customer_name,
                business_type=business_type,
                source_sku_quantities=source_sku_quantities,
                action_label=action_label,
            )
            return issue or order

        frame_order = await self._resolve_source_stock_out_order_from_frames(
            frame_numbers=frame_numbers,
            customer_name=customer_name,
            business_type=business_type,
            source_sku_quantities=source_sku_quantities,
            action_label=action_label,
        )
        if frame_order is not None:
            return frame_order

        candidates = await self._find_source_stock_out_order_candidates(
            customer_name=customer_name,
            business_type=business_type,
            source_sku_quantities=source_sku_quantities,
        )
        if not candidates:
            return _ResolveIssue("source_stock_out_order", f"没有找到可用于{action_label}的原销售出库单")
        if len(candidates) == 1:
            return candidates[0]
        labels = "、".join(_format_stock_out_order_candidate(order) for order in candidates[:5])
        return _ResolveIssue("source_stock_out_order", f"匹配到多张可{action_label}的原销售出库单：{labels}，请提供单号或车架号")

    async def _resolve_source_stock_out_order_from_frames(
        self,
        *,
        frame_numbers: list[str],
        customer_name: str | None,
        business_type: str | None,
        source_sku_quantities: dict[uuid.UUID, int],
        action_label: str,
    ) -> StockOutOrder | _ResolveIssue | None:
        if not frame_numbers:
            return None
        result = await self.db.execute(
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.frame_number.in_(frame_numbers),
            )
        )
        units = list(result.scalars().all())
        units_by_frame = {unit.frame_number: unit for unit in units}
        missing = next((frame for frame in frame_numbers if frame not in units_by_frame), None)
        if missing:
            return _ResolveIssue("frame_numbers", f"车架号不存在：{missing}")
        invalid = next((unit.frame_number for unit in units if unit.status != "out_stock"), None)
        if invalid:
            return _ResolveIssue("frame_numbers", f"车架号当前不在客户可退换状态：{invalid}")
        order_ids = {unit.outbound_order_id for unit in units if unit.outbound_order_id is not None}
        if len(order_ids) != 1:
            return _ResolveIssue("frame_numbers", "车架号不属于同一张原销售出库单")
        order = await self._find_stock_out_order_by_id(next(iter(order_ids)), status=None)
        if order is None:
            return _ResolveIssue("source_stock_out_order", "原销售出库单")
        issue = self._validate_source_stock_out_order(
            order,
            customer_name=customer_name,
            business_type=business_type,
            source_sku_quantities=source_sku_quantities,
            action_label=action_label,
        )
        return issue or order

    async def _find_source_stock_out_order_candidates(
        self,
        *,
        customer_name: str | None,
        business_type: str | None,
        source_sku_quantities: dict[uuid.UUID, int],
    ) -> list[StockOutOrder]:
        if not source_sku_quantities:
            return []
        stmt = select(VehicleUnit).join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id).where(
            Vehicle.owner_user_id == self.owner_user_id,
            VehicleUnit.status == "out_stock",
            VehicleUnit.sku_id.in_(list(source_sku_quantities)),
            VehicleUnit.outbound_order_id.is_not(None),
        )
        if customer_name:
            stmt = stmt.where(VehicleUnit.customer_name == customer_name)
        result = await self.db.execute(stmt.order_by(VehicleUnit.outbound_at.desc(), VehicleUnit.frame_number.asc()))
        units = list(result.scalars().all())
        units_by_order_and_sku: dict[tuple[uuid.UUID, uuid.UUID], list[VehicleUnit]] = {}
        order_ids: set[uuid.UUID] = set()
        for unit in units:
            if unit.outbound_order_id is None:
                continue
            order_ids.add(unit.outbound_order_id)
            units_by_order_and_sku.setdefault((unit.outbound_order_id, unit.sku_id), []).append(unit)
        candidate_ids = [
            order_id
            for order_id in order_ids
            if all(
                len(units_by_order_and_sku.get((order_id, sku_id), [])) >= quantity
                for sku_id, quantity in source_sku_quantities.items()
            )
        ]
        if not candidate_ids:
            return []
        order_stmt = (
            select(StockOutOrder)
            .options(selectinload(StockOutOrder.items))
            .where(
                StockOutOrder.owner_user_id == self.owner_user_id,
                StockOutOrder.status == "已出库",
                StockOutOrder.id.in_(candidate_ids),
            )
            .order_by(StockOutOrder.outbound_at.desc(), StockOutOrder.created_at.desc())
            .limit(10)
        )
        if business_type:
            order_stmt = order_stmt.where(StockOutOrder.outbound_type == business_type)
        return list((await self.db.execute(order_stmt)).scalars().unique().all())

    def _validate_source_stock_out_order(
        self,
        order: StockOutOrder,
        *,
        customer_name: str | None,
        business_type: str | None,
        source_sku_quantities: dict[uuid.UUID, int],
        action_label: str,
    ) -> _ResolveIssue | None:
        if order.status != "已出库":
            return _ResolveIssue("source_stock_out_order", f"{order.order_no} 当前状态是{order.status}，不能用于{action_label}")
        if business_type and order.outbound_type != business_type:
            return _ResolveIssue("source_stock_out_order", f"{order.order_no} 不是{business_type}业务")
        if customer_name and order.customer_name and order.customer_name != customer_name:
            return _ResolveIssue("source_stock_out_order", f"{order.order_no} 的客户是{order.customer_name}，不是{customer_name}")
        source_sku_ids = {item.sku_id for item in order.items}
        missing_sku = next((sku_id for sku_id in source_sku_quantities if sku_id not in source_sku_ids), None)
        if missing_sku is not None:
            return _ResolveIssue("source_stock_out_order", f"{order.order_no} 不包含要{action_label}的商品")
        return None

    async def _fill_sales_return_source_frames(
        self,
        *,
        source_order: StockOutOrder,
        items: list[_ResolvedSalesReturnDraftItem],
    ) -> list[_ResolvedSalesReturnDraftItem] | _ResolveIssue:
        units_by_sku = await self._load_out_stock_units_by_order(
            source_order.id,
            [item.sku_id for item in items],
        )
        filled_items: list[_ResolvedSalesReturnDraftItem] = []
        used_frames: set[str] = set()
        for item in items:
            frames_or_issue = self._resolve_item_source_frames(
                units_by_sku=units_by_sku,
                sku_id=item.sku_id,
                quantity=item.quantity,
                provided_frames=item.frame_numbers,
                used_frames=used_frames,
                action_label="退货",
            )
            if isinstance(frames_or_issue, _ResolveIssue):
                return frames_or_issue
            used_frames.update(frames_or_issue)
            filled_items.append(
                _ResolvedSalesReturnDraftItem(
                    sku_id=item.sku_id,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    remark=item.remark,
                    frame_numbers=frames_or_issue,
                )
            )
        return filled_items

    async def _fill_sales_exchange_frame_numbers(
        self,
        *,
        source_order: StockOutOrder,
        items: list[_ResolvedSalesExchangeDraftItem],
    ) -> list[_ResolvedSalesExchangeDraftItem] | _ResolveIssue:
        source_units_by_sku = await self._load_out_stock_units_by_order(
            source_order.id,
            [item.from_sku_id for item in items],
        )
        target_units_by_sku = await self._load_in_stock_units_by_sku(
            [item.to_sku_id for item in items],
        )
        filled_items: list[_ResolvedSalesExchangeDraftItem] = []
        used_source_frames: set[str] = set()
        used_target_frames: set[str] = set()
        for item in items:
            source_frames_or_issue = self._resolve_item_source_frames(
                units_by_sku=source_units_by_sku,
                sku_id=item.from_sku_id,
                quantity=item.quantity,
                provided_frames=item.frame_numbers,
                used_frames=used_source_frames,
                action_label="换出",
            )
            if isinstance(source_frames_or_issue, _ResolveIssue):
                return source_frames_or_issue
            target_frames_or_issue = self._resolve_item_target_frames(
                units_by_sku=target_units_by_sku,
                sku_id=item.to_sku_id,
                quantity=item.quantity,
                provided_frames=item.to_frame_numbers,
                used_frames=used_target_frames,
            )
            if isinstance(target_frames_or_issue, _ResolveIssue):
                return target_frames_or_issue
            used_source_frames.update(source_frames_or_issue)
            used_target_frames.update(target_frames_or_issue)
            filled_items.append(
                _ResolvedSalesExchangeDraftItem(
                    from_sku_id=item.from_sku_id,
                    to_sku_id=item.to_sku_id,
                    quantity=item.quantity,
                    difference_amount=item.difference_amount,
                    remark=item.remark,
                    frame_numbers=source_frames_or_issue,
                    to_frame_numbers=target_frames_or_issue,
                )
            )
        return filled_items

    async def _load_out_stock_units_by_order(
        self,
        order_id: uuid.UUID,
        sku_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, list[VehicleUnit]]:
        if not sku_ids:
            return {}
        result = await self.db.execute(
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.outbound_order_id == order_id,
                VehicleUnit.status == "out_stock",
                VehicleUnit.sku_id.in_(sku_ids),
            )
            .order_by(VehicleUnit.frame_number.asc())
        )
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for unit in result.scalars().all():
            grouped.setdefault(unit.sku_id, []).append(unit)
        return grouped

    async def _load_in_stock_units_by_sku(
        self,
        sku_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, list[VehicleUnit]]:
        if not sku_ids:
            return {}
        result = await self.db.execute(
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.status == "in_stock",
                VehicleUnit.sku_id.in_(sku_ids),
            )
            .order_by(VehicleUnit.inbound_at.asc(), VehicleUnit.frame_number.asc())
        )
        grouped: dict[uuid.UUID, list[VehicleUnit]] = {}
        for unit in result.scalars().all():
            grouped.setdefault(unit.sku_id, []).append(unit)
        return grouped

    def _resolve_item_source_frames(
        self,
        *,
        units_by_sku: dict[uuid.UUID, list[VehicleUnit]],
        sku_id: uuid.UUID,
        quantity: int,
        provided_frames: list[str],
        used_frames: set[str],
        action_label: str,
    ) -> list[str] | _ResolveIssue:
        available_units = [unit for unit in units_by_sku.get(sku_id, []) if unit.frame_number not in used_frames]
        available_frames = [unit.frame_number for unit in available_units]
        if provided_frames:
            if len(provided_frames) != quantity:
                return _ResolveIssue("frame_numbers", f"{action_label}车架号数量必须与数量一致")
            invalid = next((frame for frame in provided_frames if frame not in available_frames), None)
            if invalid:
                return _ResolveIssue("frame_numbers", f"车架号不属于原销售出库单或当前不可退换：{invalid}")
            return provided_frames
        if len(available_frames) < quantity:
            return _ResolveIssue("frame_numbers", f"原销售出库单中可{action_label}的车架号不足")
        if len(available_frames) > quantity:
            return _ResolveIssue("frame_numbers", f"原销售出库单中有多辆可{action_label}车辆，需要指定车架号")
        return available_frames[:quantity]

    def _resolve_item_target_frames(
        self,
        *,
        units_by_sku: dict[uuid.UUID, list[VehicleUnit]],
        sku_id: uuid.UUID,
        quantity: int,
        provided_frames: list[str],
        used_frames: set[str],
    ) -> list[str] | _ResolveIssue:
        available_units = [unit for unit in units_by_sku.get(sku_id, []) if unit.frame_number not in used_frames]
        available_frames = [unit.frame_number for unit in available_units]
        if provided_frames:
            if len(provided_frames) != quantity:
                return _ResolveIssue("to_frame_numbers", "换入车架号数量必须与数量一致")
            invalid = next((frame for frame in provided_frames if frame not in available_frames), None)
            if invalid:
                return _ResolveIssue("to_frame_numbers", f"换入车架号当前不在库存或不属于换入商品：{invalid}")
            return provided_frames
        if len(available_frames) < quantity:
            return _ResolveIssue("to_frame_numbers", "换入商品可用库存车架号不足")
        if len(available_frames) > quantity:
            return _ResolveIssue("to_frame_numbers", "换入商品有多辆可用库存，需要指定换入车架号")
        return available_frames[:quantity]

    async def _resolve_sales_return_draft_for_confirm(
        self,
        *,
        order_no: str | None,
        query: str | None,
    ) -> SalesReturnOrder | _ResolveIssue:
        if order_no:
            order = await self._find_sales_return_order_by_no(order_no, status="草稿")
            if order is not None:
                return order
            existing = await self._find_sales_return_order_by_no(order_no, status=None)
            if existing is not None:
                return _ResolveIssue(
                    "order_no",
                    f"{existing.order_no} 当前状态是{existing.status}，只有草稿单可以确认退货",
                )
            return _ResolveIssue("order_no", f"没有找到单号为 {order_no} 的销售退货草稿")

        if not query:
            return _ResolveIssue("query", "要确认的销售退货草稿或单号")

        like = f"%{query}%"
        stmt = (
            select(SalesReturnOrder)
            .options(selectinload(SalesReturnOrder.items))
            .where(
                SalesReturnOrder.owner_user_id == self.owner_user_id,
                SalesReturnOrder.status == "草稿",
                or_(
                    SalesReturnOrder.order_no.ilike(like),
                    SalesReturnOrder.source_stock_out_order_no.ilike(like),
                    SalesReturnOrder.customer_name.ilike(like),
                    SalesReturnOrder.remark.ilike(like),
                    SalesReturnOrder.items.any(
                        or_(
                            SalesReturnOrderItem.vehicle_name.ilike(like),
                            SalesReturnOrderItem.brand.ilike(like),
                            SalesReturnOrderItem.sku_color.ilike(like),
                        )
                    ),
                ),
            )
            .order_by(SalesReturnOrder.return_at.desc(), SalesReturnOrder.created_at.desc())
            .limit(10)
        )
        candidates = (await self.db.execute(stmt)).scalars().unique().all()
        if not candidates:
            return _ResolveIssue("query", f"没有找到与 {query} 匹配的销售退货草稿")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            order
            for order in candidates
            if any(normalized_query == _normalize_match_text(text) for text in _sales_return_order_search_texts(order))
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(candidates) == 1:
            return candidates[0]

        labels = "、".join(_format_sales_return_order_candidate(order) for order in candidates[:5])
        return _ResolveIssue("query", f"匹配到多张销售退货草稿：{labels}，请提供单号")

    async def _resolve_sales_return_draft_for_update(
        self,
        *,
        order_no: str | None,
        query: str | None,
    ) -> SalesReturnOrder | _ResolveIssue:
        if order_no:
            order = await self._find_sales_return_order_by_no(order_no, status="草稿")
            if order is not None:
                return order
            existing = await self._find_sales_return_order_by_no(order_no, status=None)
            if existing is not None:
                return _ResolveIssue(
                    "order_no",
                    f"{existing.order_no} 当前状态是{existing.status}，只有草稿单可以修改退货",
                )
            return _ResolveIssue("order_no", f"没有找到单号为 {order_no} 的销售退货草稿")

        if not query:
            return _ResolveIssue("query", "要修改的销售退货草稿或单号")

        like = f"%{query}%"
        stmt = (
            select(SalesReturnOrder)
            .options(selectinload(SalesReturnOrder.items))
            .where(
                SalesReturnOrder.owner_user_id == self.owner_user_id,
                SalesReturnOrder.status == "草稿",
                or_(
                    SalesReturnOrder.order_no.ilike(like),
                    SalesReturnOrder.source_stock_out_order_no.ilike(like),
                    SalesReturnOrder.customer_name.ilike(like),
                    SalesReturnOrder.remark.ilike(like),
                    SalesReturnOrder.items.any(
                        or_(
                            SalesReturnOrderItem.vehicle_name.ilike(like),
                            SalesReturnOrderItem.brand.ilike(like),
                            SalesReturnOrderItem.sku_color.ilike(like),
                        )
                    ),
                ),
            )
            .order_by(SalesReturnOrder.return_at.desc(), SalesReturnOrder.created_at.desc())
            .limit(10)
        )
        candidates = (await self.db.execute(stmt)).scalars().unique().all()
        if not candidates:
            return _ResolveIssue("query", f"没有找到与 {query} 匹配的销售退货草稿")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            order
            for order in candidates
            if any(normalized_query == _normalize_match_text(text) for text in _sales_return_order_search_texts(order))
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(candidates) == 1:
            return candidates[0]

        labels = "、".join(_format_sales_return_order_candidate(order) for order in candidates[:5])
        return _ResolveIssue("query", f"匹配到多张销售退货草稿：{labels}，请提供单号")

    async def _find_sales_return_order_by_no(
        self,
        order_no: str,
        *,
        status: str | None,
    ) -> SalesReturnOrder | None:
        stmt = (
            select(SalesReturnOrder)
            .options(selectinload(SalesReturnOrder.items))
            .where(
                SalesReturnOrder.owner_user_id == self.owner_user_id,
                SalesReturnOrder.order_no == order_no,
            )
        )
        if status is not None:
            stmt = stmt.where(SalesReturnOrder.status == status)
        return (await self.db.execute(stmt)).scalars().unique().one_or_none()

    async def _resolve_sales_exchange_draft_for_confirm(
        self,
        *,
        order_no: str | None,
        query: str | None,
    ) -> SalesExchangeOrder | _ResolveIssue:
        if order_no:
            order = await self._find_sales_exchange_order_by_no(order_no, status="草稿")
            if order is not None:
                return order
            existing = await self._find_sales_exchange_order_by_no(order_no, status=None)
            if existing is not None:
                return _ResolveIssue(
                    "order_no",
                    f"{existing.order_no} 当前状态是{existing.status}，只有草稿单可以确认换货",
                )
            return _ResolveIssue("order_no", f"没有找到单号为 {order_no} 的销售换货草稿")

        if not query:
            return _ResolveIssue("query", "要确认的销售换货草稿或单号")

        like = f"%{query}%"
        stmt = (
            select(SalesExchangeOrder)
            .options(selectinload(SalesExchangeOrder.items))
            .where(
                SalesExchangeOrder.owner_user_id == self.owner_user_id,
                SalesExchangeOrder.status == "草稿",
                or_(
                    SalesExchangeOrder.order_no.ilike(like),
                    SalesExchangeOrder.source_stock_out_order_no.ilike(like),
                    SalesExchangeOrder.customer_name.ilike(like),
                    SalesExchangeOrder.remark.ilike(like),
                    SalesExchangeOrder.items.any(
                        or_(
                            SalesExchangeOrderItem.from_vehicle_name.ilike(like),
                            SalesExchangeOrderItem.from_sku_color.ilike(like),
                            SalesExchangeOrderItem.to_vehicle_name.ilike(like),
                            SalesExchangeOrderItem.to_sku_color.ilike(like),
                        )
                    ),
                ),
            )
            .order_by(SalesExchangeOrder.exchange_at.desc(), SalesExchangeOrder.created_at.desc())
            .limit(10)
        )
        candidates = (await self.db.execute(stmt)).scalars().unique().all()
        if not candidates:
            return _ResolveIssue("query", f"没有找到与 {query} 匹配的销售换货草稿")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            order
            for order in candidates
            if any(normalized_query == _normalize_match_text(text) for text in _sales_exchange_order_search_texts(order))
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(candidates) == 1:
            return candidates[0]

        labels = "、".join(_format_sales_exchange_order_candidate(order) for order in candidates[:5])
        return _ResolveIssue("query", f"匹配到多张销售换货草稿：{labels}，请提供单号")

    async def _resolve_sales_exchange_draft_for_update(
        self,
        *,
        order_no: str | None,
        query: str | None,
    ) -> SalesExchangeOrder | _ResolveIssue:
        if order_no:
            order = await self._find_sales_exchange_order_by_no(order_no, status="草稿")
            if order is not None:
                return order
            existing = await self._find_sales_exchange_order_by_no(order_no, status=None)
            if existing is not None:
                return _ResolveIssue(
                    "order_no",
                    f"{existing.order_no} 当前状态是{existing.status}，只有草稿单可以修改换货",
                )
            return _ResolveIssue("order_no", f"没有找到单号为 {order_no} 的销售换货草稿")

        if not query:
            return _ResolveIssue("query", "要修改的销售换货草稿或单号")

        like = f"%{query}%"
        stmt = (
            select(SalesExchangeOrder)
            .options(selectinload(SalesExchangeOrder.items))
            .where(
                SalesExchangeOrder.owner_user_id == self.owner_user_id,
                SalesExchangeOrder.status == "草稿",
                or_(
                    SalesExchangeOrder.order_no.ilike(like),
                    SalesExchangeOrder.source_stock_out_order_no.ilike(like),
                    SalesExchangeOrder.customer_name.ilike(like),
                    SalesExchangeOrder.remark.ilike(like),
                    SalesExchangeOrder.items.any(
                        or_(
                            SalesExchangeOrderItem.from_vehicle_name.ilike(like),
                            SalesExchangeOrderItem.from_sku_color.ilike(like),
                            SalesExchangeOrderItem.to_vehicle_name.ilike(like),
                            SalesExchangeOrderItem.to_sku_color.ilike(like),
                        )
                    ),
                ),
            )
            .order_by(SalesExchangeOrder.exchange_at.desc(), SalesExchangeOrder.created_at.desc())
            .limit(10)
        )
        candidates = (await self.db.execute(stmt)).scalars().unique().all()
        if not candidates:
            return _ResolveIssue("query", f"没有找到与 {query} 匹配的销售换货草稿")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            order
            for order in candidates
            if any(normalized_query == _normalize_match_text(text) for text in _sales_exchange_order_search_texts(order))
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(candidates) == 1:
            return candidates[0]

        labels = "、".join(_format_sales_exchange_order_candidate(order) for order in candidates[:5])
        return _ResolveIssue("query", f"匹配到多张销售换货草稿：{labels}，请提供单号")

    async def _find_sales_exchange_order_by_no(
        self,
        order_no: str,
        *,
        status: str | None,
    ) -> SalesExchangeOrder | None:
        stmt = (
            select(SalesExchangeOrder)
            .options(selectinload(SalesExchangeOrder.items))
            .where(
                SalesExchangeOrder.owner_user_id == self.owner_user_id,
                SalesExchangeOrder.order_no == order_no,
            )
        )
        if status is not None:
            stmt = stmt.where(SalesExchangeOrder.status == status)
        return (await self.db.execute(stmt)).scalars().unique().one_or_none()

    async def _resolve_business_draft_for_delete(
        self,
        *,
        document_type: str,
        order_no: str | None,
        query: str | None,
    ) -> _ResolvedBusinessDraft | _ResolveIssue:
        if order_no:
            inferred_type = _infer_business_draft_document_type_from_order_no(order_no)
            target_types = _business_draft_document_types(document_type)
            if document_type == "全部" and inferred_type is not None:
                target_types = (inferred_type,)

            for target_type in target_types:
                order = await self._find_business_draft_by_no(target_type, order_no)
                if order is None:
                    continue
                if order.status != "草稿":
                    return _ResolveIssue(
                        "order_no",
                        f"{order.order_no} 当前状态是{order.status}，只有草稿单可以删除",
                    )
                return _business_draft_from_order(target_type, order)

            return _ResolveIssue("order_no", f"没有找到单号为 {order_no} 的业务草稿单")

        if not query:
            return _ResolveIssue("query", "要删除的业务草稿单或单号")

        candidates: list[_ResolvedBusinessDraft] = []
        for target_type in _business_draft_document_types(document_type):
            candidates.extend(await self._find_business_draft_delete_candidates(target_type, query))

        if not candidates:
            return _ResolveIssue("query", f"没有找到与 {query} 匹配的业务草稿单")
        if len(candidates) == 1:
            return candidates[0]

        labels = "、".join(_format_business_draft_candidate(candidate) for candidate in candidates[:5])
        return _ResolveIssue("query", f"匹配到多张业务草稿单：{labels}，请提供单号")

    async def _find_business_draft_by_no(self, document_type: str, order_no: str):
        if document_type == "入库":
            return await self._find_stock_in_order_by_no(order_no, status=None)
        if document_type == "采购下单":
            return await self._find_purchase_order_by_no(order_no, status=None)
        if document_type == "采购退货":
            return await self._find_purchase_return_order_by_no(order_no, status=None)
        if document_type == "采购换货":
            return await self._find_purchase_exchange_order_by_no(order_no, status=None)
        if document_type == "销售出库":
            return await self._find_stock_out_order_by_no(order_no, status=None)
        if document_type == "销售退货":
            return await self._find_sales_return_order_by_no(order_no, status=None)
        if document_type == "销售换货":
            return await self._find_sales_exchange_order_by_no(order_no, status=None)
        return None

    async def _find_stock_in_order_by_no(
        self,
        order_no: str,
        *,
        status: str | None,
    ) -> StockInOrder | None:
        stmt = (
            select(StockInOrder)
            .options(selectinload(StockInOrder.items))
            .where(
                StockInOrder.owner_user_id == self.owner_user_id,
                StockInOrder.order_no == order_no,
            )
        )
        if status is not None:
            stmt = stmt.where(StockInOrder.status == status)
        return (await self.db.execute(stmt)).scalars().unique().one_or_none()

    async def _find_business_draft_delete_candidates(
        self,
        document_type: str,
        query: str,
    ) -> list[_ResolvedBusinessDraft]:
        like = f"%{query}%"
        if document_type == "入库":
            stmt = (
                select(StockInOrder)
                .options(selectinload(StockInOrder.items))
                .where(
                    StockInOrder.owner_user_id == self.owner_user_id,
                    StockInOrder.status == "草稿",
                    or_(
                        StockInOrder.order_no.ilike(like),
                        StockInOrder.supplier_name.ilike(like),
                        StockInOrder.items.any(
                            or_(
                                StockInOrderItem.vehicle_name.ilike(like),
                                StockInOrderItem.brand.ilike(like),
                                StockInOrderItem.sku_color.ilike(like),
                            )
                        ),
                    ),
                )
                .order_by(StockInOrder.inbound_at.desc(), StockInOrder.created_at.desc())
                .limit(10)
            )
            orders = (await self.db.execute(stmt)).scalars().unique().all()
            return [_business_draft_from_order(document_type, order) for order in orders]

        if document_type == "采购下单":
            stmt = (
                select(PurchaseOrder)
                .options(selectinload(PurchaseOrder.items))
                .where(
                    PurchaseOrder.owner_user_id == self.owner_user_id,
                    PurchaseOrder.status == "草稿",
                    or_(
                        PurchaseOrder.order_no.ilike(like),
                        PurchaseOrder.supplier_name.ilike(like),
                        PurchaseOrder.remark.ilike(like),
                        PurchaseOrder.items.any(
                            or_(
                                PurchaseOrderItem.vehicle_name.ilike(like),
                                PurchaseOrderItem.brand.ilike(like),
                                PurchaseOrderItem.sku_color.ilike(like),
                            )
                        ),
                    ),
                )
                .order_by(PurchaseOrder.ordered_at.desc(), PurchaseOrder.created_at.desc())
                .limit(10)
            )
            orders = (await self.db.execute(stmt)).scalars().unique().all()
            return [_business_draft_from_order(document_type, order) for order in orders]

        if document_type == "采购退货":
            stmt = (
                select(PurchaseReturnOrder)
                .options(selectinload(PurchaseReturnOrder.items))
                .where(
                    PurchaseReturnOrder.owner_user_id == self.owner_user_id,
                    PurchaseReturnOrder.status == "草稿",
                    or_(
                        PurchaseReturnOrder.order_no.ilike(like),
                        PurchaseReturnOrder.supplier_name.ilike(like),
                        PurchaseReturnOrder.remark.ilike(like),
                        PurchaseReturnOrder.items.any(
                            or_(
                                PurchaseReturnOrderItem.vehicle_name.ilike(like),
                                PurchaseReturnOrderItem.brand.ilike(like),
                                PurchaseReturnOrderItem.sku_color.ilike(like),
                            )
                        ),
                    ),
                )
                .order_by(PurchaseReturnOrder.return_at.desc(), PurchaseReturnOrder.created_at.desc())
                .limit(10)
            )
            orders = (await self.db.execute(stmt)).scalars().unique().all()
            return [_business_draft_from_order(document_type, order) for order in orders]

        if document_type == "采购换货":
            stmt = (
                select(PurchaseExchangeOrder)
                .options(selectinload(PurchaseExchangeOrder.items))
                .where(
                    PurchaseExchangeOrder.owner_user_id == self.owner_user_id,
                    PurchaseExchangeOrder.status == "草稿",
                    or_(
                        PurchaseExchangeOrder.order_no.ilike(like),
                        PurchaseExchangeOrder.supplier_name.ilike(like),
                        PurchaseExchangeOrder.remark.ilike(like),
                        PurchaseExchangeOrder.items.any(
                            or_(
                                PurchaseExchangeOrderItem.from_vehicle_name.ilike(like),
                                PurchaseExchangeOrderItem.from_sku_color.ilike(like),
                                PurchaseExchangeOrderItem.to_vehicle_name.ilike(like),
                                PurchaseExchangeOrderItem.to_sku_color.ilike(like),
                            )
                        ),
                    ),
                )
                .order_by(PurchaseExchangeOrder.exchange_at.desc(), PurchaseExchangeOrder.created_at.desc())
                .limit(10)
            )
            orders = (await self.db.execute(stmt)).scalars().unique().all()
            return [_business_draft_from_order(document_type, order) for order in orders]

        if document_type == "销售出库":
            stmt = (
                select(StockOutOrder)
                .options(selectinload(StockOutOrder.items))
                .where(
                    StockOutOrder.owner_user_id == self.owner_user_id,
                    StockOutOrder.status == "草稿",
                    or_(
                        StockOutOrder.order_no.ilike(like),
                        StockOutOrder.customer_name.ilike(like),
                        StockOutOrder.remark.ilike(like),
                        StockOutOrder.items.any(
                            or_(
                                StockOutOrderItem.vehicle_name.ilike(like),
                                StockOutOrderItem.brand.ilike(like),
                                StockOutOrderItem.sku_color.ilike(like),
                            )
                        ),
                    ),
                )
                .order_by(StockOutOrder.outbound_at.desc(), StockOutOrder.created_at.desc())
                .limit(10)
            )
            orders = (await self.db.execute(stmt)).scalars().unique().all()
            return [_business_draft_from_order(document_type, order) for order in orders]

        if document_type == "销售退货":
            stmt = (
                select(SalesReturnOrder)
                .options(selectinload(SalesReturnOrder.items))
                .where(
                    SalesReturnOrder.owner_user_id == self.owner_user_id,
                    SalesReturnOrder.status == "草稿",
                    or_(
                        SalesReturnOrder.order_no.ilike(like),
                        SalesReturnOrder.source_stock_out_order_no.ilike(like),
                        SalesReturnOrder.customer_name.ilike(like),
                        SalesReturnOrder.remark.ilike(like),
                        SalesReturnOrder.items.any(
                            or_(
                                SalesReturnOrderItem.vehicle_name.ilike(like),
                                SalesReturnOrderItem.brand.ilike(like),
                                SalesReturnOrderItem.sku_color.ilike(like),
                            )
                        ),
                    ),
                )
                .order_by(SalesReturnOrder.return_at.desc(), SalesReturnOrder.created_at.desc())
                .limit(10)
            )
            orders = (await self.db.execute(stmt)).scalars().unique().all()
            return [_business_draft_from_order(document_type, order) for order in orders]

        if document_type == "销售换货":
            stmt = (
                select(SalesExchangeOrder)
                .options(selectinload(SalesExchangeOrder.items))
                .where(
                    SalesExchangeOrder.owner_user_id == self.owner_user_id,
                    SalesExchangeOrder.status == "草稿",
                    or_(
                        SalesExchangeOrder.order_no.ilike(like),
                        SalesExchangeOrder.source_stock_out_order_no.ilike(like),
                        SalesExchangeOrder.customer_name.ilike(like),
                        SalesExchangeOrder.remark.ilike(like),
                        SalesExchangeOrder.items.any(
                            or_(
                                SalesExchangeOrderItem.from_vehicle_name.ilike(like),
                                SalesExchangeOrderItem.from_sku_color.ilike(like),
                                SalesExchangeOrderItem.to_vehicle_name.ilike(like),
                                SalesExchangeOrderItem.to_sku_color.ilike(like),
                            )
                        ),
                    ),
                )
                .order_by(SalesExchangeOrder.exchange_at.desc(), SalesExchangeOrder.created_at.desc())
                .limit(10)
            )
            orders = (await self.db.execute(stmt)).scalars().unique().all()
            return [_business_draft_from_order(document_type, order) for order in orders]

        return []

    async def _delete_resolved_business_draft(self, resolved: _ResolvedBusinessDraft) -> None:
        if resolved.document_type == "入库":
            await StockInService(self.db, self.current_user).delete_draft(resolved.order_id)
        elif resolved.document_type == "采购下单":
            await PurchaseOrderService(self.db, self.current_user).delete_draft(resolved.order_id)
        elif resolved.document_type == "采购退货":
            await PurchaseReturnService(self.db, self.current_user).delete_draft(resolved.order_id)
        elif resolved.document_type == "采购换货":
            await PurchaseExchangeService(self.db, self.current_user).delete_draft(resolved.order_id)
        elif resolved.document_type == "销售出库":
            await StockOutService(self.db, self.current_user).delete_draft(resolved.order_id)
        elif resolved.document_type == "销售退货":
            await SalesReturnService(self.db, self.current_user).delete_draft(resolved.order_id)
        elif resolved.document_type == "销售换货":
            await SalesExchangeService(self.db, self.current_user).delete_draft(resolved.order_id)
        else:
            raise BadRequestError("暂不支持删除这种业务草稿")

    async def _sku_exists(self, sku_id: uuid.UUID) -> bool:
        result = await self.db.execute(
            select(VehicleSKU.id)
            .join(Vehicle, Vehicle.id == VehicleSKU.vehicle_id)
            .where(VehicleSKU.id == sku_id, Vehicle.owner_user_id == self.owner_user_id)
        )
        return result.scalar_one_or_none() is not None

    async def _resolve_account_id_by_name(self, account_name: str) -> uuid.UUID | _ResolveIssue:
        like = f"%{account_name}%"
        result = await self.db.execute(
            select(Account)
            .where(
                Account.owner_user_id == self.owner_user_id,
                Account.status == "启用",
                Account.name.ilike(like),
            )
            .order_by(Account.name)
            .limit(5)
        )
        accounts = list(result.scalars().all())
        normalized_query = _normalize_match_text(account_name)
        exact_matches = [
            account for account in accounts if _normalize_match_text(account.name) == normalized_query
        ]
        if len(exact_matches) == 1:
            return exact_matches[0].id
        if len(accounts) == 1:
            return accounts[0].id
        return _ResolveIssue("account_name", f"系统里能唯一匹配的账户（{account_name}）")

    async def _resolve_counterparty_id_by_role_name(self, *, name: str, role: str) -> uuid.UUID | _ResolveIssue:
        result = await CounterpartyService(self.db, self.current_user).list_counterparties(
            role=role,
            status="启用",
            search=name,
            skip=0,
            limit=10,
        )
        if result.total == 0:
            return _ResolveIssue(role, f"没有找到启用的{role}“{name}”")

        normalized_name = _normalize_match_text(name)
        exact_matches = [
            item
            for item in result.items
            if _normalize_match_text(item.name) == normalized_name
            or _normalize_match_text(item.contact_name or "") == normalized_name
            or _normalize_match_text(item.phone or "") == normalized_name
        ]
        if len(exact_matches) == 1:
            return exact_matches[0].id
        if result.total == 1 and len(result.items) == 1:
            return result.items[0].id

        names = "、".join(item.name for item in result.items[:5])
        return _ResolveIssue(role, f"“{name}”匹配到多个{role}：{names}")

    async def _resolve_counterparty_for_owner_bind(self, name: str):
        result = await CounterpartyService(self.db, self.current_user).list_counterparties(
            status="启用",
            search=name,
            skip=0,
            limit=10,
        )
        if result.total == 0:
            return _ResolveIssue("owner_name", f"没有找到启用的客户/车主档案“{name}”")

        normalized_name = _normalize_match_text(name)
        exact_matches = [
            item
            for item in result.items
            if _normalize_match_text(item.name) == normalized_name
            or _normalize_match_text(item.contact_name or "") == normalized_name
            or _normalize_match_text(item.phone or "") == normalized_name
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if result.total == 1 and len(result.items) == 1:
            return result.items[0]

        names = "、".join(item.name for item in result.items[:5])
        return _ResolveIssue("owner_name", f"“{name}”匹配到多个客户/车主档案：{names}")

    async def _resolve_financial_record_for_pay(
        self,
        *,
        entry_type: str,
        query: str | None,
        record_no: str | None,
        related_order_no: str | None,
        counterparty_name: str | None,
        amount: Decimal | None,
    ) -> FinancialRecord | _ResolveIssue:
        stmt = (
            select(FinancialRecord)
            .where(
                FinancialRecord.owner_user_id == self.owner_user_id,
                FinancialRecord.entry_type == entry_type,
                FinancialRecord.status == "未结清",
            )
            .order_by(FinancialRecord.occurred_at.desc(), FinancialRecord.created_at.desc())
            .limit(10)
        )
        if record_no:
            stmt = stmt.where(FinancialRecord.record_no == record_no)
        else:
            if related_order_no:
                stmt = stmt.where(FinancialRecord.related_order_no.ilike(f"%{related_order_no}%"))
            if counterparty_name:
                stmt = stmt.where(FinancialRecord.counterparty_name.ilike(f"%{counterparty_name}%"))
            if query:
                like = f"%{query}%"
                stmt = stmt.where(
                    or_(
                        FinancialRecord.record_no.ilike(like),
                        FinancialRecord.related_order_no.ilike(like),
                        FinancialRecord.counterparty_name.ilike(like),
                        FinancialRecord.category.ilike(like),
                        FinancialRecord.remark.ilike(like),
                        FinancialRecord.account_name.ilike(like),
                    )
                )

        result = await self.db.execute(stmt)
        records = list(result.scalars().all())
        if not records:
            target = record_no or related_order_no or counterparty_name or query or "这笔记录"
            return _ResolveIssue("query", f"没有找到未结清的{'收入' if entry_type == '收入' else '支出'}记录（{target}）")

        if amount is not None:
            amount_matches = [
                item
                for item in records
                if _financial_record_base_amount(item) == amount
                or _financial_record_unsettled_amount(item) == amount
                or Decimal(str(item.amount or 0)) == amount
            ]
            if len(amount_matches) == 1:
                return amount_matches[0]
            if amount_matches:
                records = amount_matches

        normalized_query = _normalize_match_text(record_no or related_order_no or counterparty_name or query or "")
        exact_matches = [
            item
            for item in records
            if normalized_query
            and (
                _normalize_match_text(item.record_no) == normalized_query
                or _normalize_match_text(item.related_order_no or "") == normalized_query
                or _normalize_match_text(item.counterparty_name or "") == normalized_query
            )
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(records) == 1:
            return records[0]

        names = "、".join(
            f"{item.record_no} {item.counterparty_name or item.related_order_no or item.category}"
            for item in records[:5]
        )
        return _ResolveIssue("query", f"匹配到多笔未结清{'收入' if entry_type == '收入' else '支出'}记录：{names}")

    async def _resolve_financial_record_for_update(
        self,
        *,
        query: str | None,
        record_no: str | None,
        related_order_no: str | None,
    ) -> FinancialRecord | _ResolveIssue:
        stmt = (
            select(FinancialRecord)
            .where(FinancialRecord.owner_user_id == self.owner_user_id)
            .order_by(FinancialRecord.occurred_at.desc(), FinancialRecord.created_at.desc())
            .limit(10)
        )
        if record_no:
            stmt = stmt.where(FinancialRecord.record_no == record_no)
        else:
            if related_order_no:
                stmt = stmt.where(FinancialRecord.related_order_no.ilike(f"%{related_order_no}%"))
            if query:
                like = f"%{query}%"
                stmt = stmt.where(
                    or_(
                        FinancialRecord.record_no.ilike(like),
                        FinancialRecord.related_order_no.ilike(like),
                        FinancialRecord.counterparty_name.ilike(like),
                        FinancialRecord.category.ilike(like),
                        FinancialRecord.remark.ilike(like),
                        FinancialRecord.account_name.ilike(like),
                    )
                )

        result = await self.db.execute(stmt)
        records = list(result.scalars().all())
        if not records:
            target = record_no or related_order_no or query or "这笔记录"
            return _ResolveIssue("query", f"没有找到财务收支记录（{target}）")

        normalized_query = _normalize_match_text(record_no or related_order_no or query or "")
        exact_matches = [
            item
            for item in records
            if normalized_query
            and (
                _normalize_match_text(item.record_no) == normalized_query
                or _normalize_match_text(item.related_order_no or "") == normalized_query
                or _normalize_match_text(item.counterparty_name or "") == normalized_query
            )
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(records) == 1:
            return records[0]

        names = "、".join(
            f"{item.record_no} {item.counterparty_name or item.related_order_no or item.category}"
            for item in records[:5]
        )
        return _ResolveIssue("query", f"匹配到多笔财务收支记录：{names}")

    async def _resolve_counterparty_for_update(
        self,
        *,
        service: CounterpartyService,
        query: str,
        lookup_role: str | None,
    ):
        result = await service.list_counterparties(
            role=lookup_role,
            search=query,
            skip=0,
            limit=10,
        )
        if result.total == 0:
            return _ResolveIssue("query", f"没有找到“{query}”")

        exact_matches = [
            item
            for item in result.items
            if item.name == query or item.phone == query or item.contact_name == query
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if result.total == 1 and len(result.items) == 1:
            return result.items[0]

        names = "、".join(item.name for item in result.items[:5])
        return _ResolveIssue("query", f"“{query}”匹配到多个往来对象：{names}")

    async def _resolve_account_for_update(self, *, service: AccountService, query: str):
        result = await service.list_accounts(search=query, skip=0, limit=10)
        if result.total == 0:
            return _ResolveIssue("query", f"没有找到“{query}”")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            item
            for item in result.items
            if _normalize_match_text(item.name) == normalized_query
            or _normalize_match_text(item.account_type) == normalized_query
            or _normalize_match_text(item.institution_name or "") == normalized_query
            or _normalize_match_text(item.account_holder or "") == normalized_query
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if result.total == 1 and len(result.items) == 1:
            return result.items[0]

        names = "、".join(item.name for item in result.items[:5])
        return _ResolveIssue("query", f"“{query}”匹配到多个资金账户：{names}")

    async def _resolve_admin_user_for_update(self, query: str) -> UserOut | _ResolveIssue:
        result = await UserService(self.db, self.current_user).list_users(search=query, skip=0, limit=10)
        if result.total == 0:
            return _ResolveIssue("query", f"没有找到后台账号“{query}”")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            item
            for item in result.items
            if _normalize_match_text(item.username) == normalized_query
            or _normalize_match_text(item.real_name) == normalized_query
            or _normalize_match_text(item.phone or "") == normalized_query
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if result.total == 1 and len(result.items) == 1:
            return result.items[0]

        names = "、".join(f"{item.real_name}（{item.username}）" for item in result.items[:5])
        return _ResolveIssue("query", f"“{query}”匹配到多个后台账号：{names}")

    async def _resolve_product_for_update(
        self,
        *,
        query: str,
        product_type: str,
    ) -> Vehicle | _ResolveIssue:
        like = f"%{query}%"
        stmt = (
            select(Vehicle)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                or_(
                    Vehicle.brand.ilike(like),
                    Vehicle.model_name.ilike(like),
                    Vehicle.compatible_model.ilike(like),
                    Vehicle.vehicle_category.ilike(like),
                    Vehicle.vehicle_type.ilike(like),
                    Vehicle.battery_spec.ilike(like),
                ),
            )
            .options(selectinload(Vehicle.skus))
            .order_by(Vehicle.brand, Vehicle.model_name)
            .limit(10)
        )
        if product_type != "全部":
            stmt = stmt.where(Vehicle.product_type == product_type)
        result = await self.db.execute(stmt)
        vehicles = list(result.scalars().all())
        if not vehicles:
            return _ResolveIssue("query", f"没有找到“{query}”")
        normalized_query = _normalize_match_text(query)
        exact_matches = [
            vehicle
            for vehicle in vehicles
            if _normalize_match_text(vehicle.model_name) == normalized_query
            or _normalize_match_text(f"{vehicle.brand}{vehicle.model_name}") == normalized_query
            or _normalize_match_text(vehicle.battery_spec or "") == normalized_query
            or _normalize_match_text(vehicle.compatible_model or "") == normalized_query
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(vehicles) == 1:
            return vehicles[0]
        names = "、".join(f"{vehicle.brand} {vehicle.model_name}" for vehicle in vehicles[:5])
        return _ResolveIssue("query", f"“{query}”匹配到多个商品：{names}")

    async def _resolve_warehouse_for_update(self, *, service: WarehouseService, query: str):
        result = await service.list_warehouses(search=query, skip=0, limit=10)
        if result.total == 0:
            return _ResolveIssue("query", f"没有找到“{query}”")

        exact_matches = [
            item
            for item in result.items
            if item.name == query or item.contact_name == query or item.contact_phone == query
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if result.total == 1 and len(result.items) == 1:
            return result.items[0]

        names = "、".join(item.name for item in result.items[:5])
        return _ResolveIssue("query", f"“{query}”匹配到多个仓库：{names}")

    async def _resolve_color_group_for_update(
        self,
        *,
        service: ColorGroupService,
        query: str,
        brand: str | None,
    ):
        groups = await service.list_color_groups(brand=brand)
        normalized_query = _normalize_match_text(query)
        matches = [
            item
            for item in groups
            if normalized_query in _normalize_match_text(item.brand)
            or normalized_query in _normalize_match_text(item.name)
            or any(normalized_query in _normalize_match_text(color) for color in item.colors)
        ]
        if not matches:
            return _ResolveIssue("query", f"没有找到“{query}”")

        exact_matches = [
            item
            for item in matches
            if _normalize_match_text(item.name) == normalized_query
            or _normalize_match_text(f"{item.brand}{item.name}") == normalized_query
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(matches) == 1:
            return matches[0]

        names = "、".join(f"{item.brand}/{item.name}" for item in matches[:5])
        return _ResolveIssue("query", f"“{query}”匹配到多个颜色组：{names}")

    async def _resolve_in_stock_frame_numbers_for_transfer(self, query: str) -> list[str] | _ResolveIssue:
        like = f"%{query}%"
        stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.status == "in_stock",
                or_(
                    VehicleUnit.frame_number.ilike(like),
                    VehicleUnit.vehicle_name.ilike(like),
                    VehicleUnit.sku_color.ilike(like),
                    VehicleUnit.warehouse_name.ilike(like),
                    VehicleUnit.supplier_name.ilike(like),
                    VehicleUnit.order_no.ilike(like),
                ),
            )
            .order_by(VehicleUnit.inbound_at.desc().nulls_last(), VehicleUnit.frame_number.asc())
            .limit(20)
        )
        result = await self.db.execute(stmt)
        units = list(result.scalars().all())
        if not units:
            return _ResolveIssue("query", f"没有找到可调拨的在库车辆（{query}）")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            unit
            for unit in units
            if _normalize_match_text(unit.frame_number) == normalized_query
            or _normalize_match_text(unit.order_no or "") == normalized_query
        ]
        if len(exact_matches) == 1:
            return [exact_matches[0].frame_number]
        if len(units) == 1:
            return [units[0].frame_number]

        names = "、".join(
            f"{unit.frame_number} {unit.vehicle_name or ''} {unit.sku_color or ''}".strip()
            for unit in units[:5]
        )
        return _ResolveIssue("query", f"“{query}”匹配到多台在库车辆：{names}")

    async def _load_in_stock_units_by_frame_numbers(
        self,
        frame_numbers: list[str],
    ) -> list[VehicleUnit] | _ResolveIssue:
        if not frame_numbers:
            return _ResolveIssue("frame_numbers", "要调拨的车架号")

        result = await self.db.execute(
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.frame_number.in_(frame_numbers),
                VehicleUnit.status == "in_stock",
            )
            .order_by(VehicleUnit.frame_number.asc())
        )
        units = list(result.scalars().all())
        unit_map = {unit.frame_number: unit for unit in units}
        invalid_frame = next((frame for frame in frame_numbers if frame not in unit_map), None)
        if invalid_frame:
            return _ResolveIssue("frame_numbers", f"没有找到可调拨的在库车辆：{invalid_frame}")
        return [unit_map[frame] for frame in frame_numbers]

    async def _resolve_stocktake_vehicle_and_sku(
        self,
        *,
        sku_id: uuid.UUID | None,
        product_query: str | None,
        color: str | None,
    ) -> tuple[Vehicle, VehicleSKU] | _ResolveIssue:
        if sku_id is not None:
            result = await self.db.execute(
                select(Vehicle, VehicleSKU)
                .join(VehicleSKU, VehicleSKU.vehicle_id == Vehicle.id)
                .where(Vehicle.owner_user_id == self.owner_user_id, VehicleSKU.id == sku_id)
                .options(selectinload(Vehicle.skus))
            )
            row = result.first()
            if row is None:
                return _ResolveIssue("sku_id", "有效商品 SKU")
            vehicle, sku = row
            if vehicle.product_type != "整车":
                return _ResolveIssue("sku_id", "整车商品 SKU")
            return vehicle, sku

        if not product_query:
            return _ResolveIssue("product_query", "要盘点的车型或商品")
        vehicle = await self._find_single_vehicle(product_query)
        if vehicle is None:
            return _ResolveIssue("product_query", f"系统里能唯一匹配的车型（{product_query}）")
        sku = self._find_sku(vehicle, color=color)
        if sku is None:
            color_hint = f"{vehicle.model_name} 的颜色 {color}" if color else f"{vehicle.model_name} 的颜色"
            return _ResolveIssue("color", color_hint)
        return vehicle, sku

    async def _resolve_pending_inspection_frame_numbers(self, query: str) -> list[str] | _ResolveIssue:
        like = f"%{query}%"
        stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.status == "out_stock",
                VehicleUnit.needs_inspection.is_(True),
                VehicleUnit.inspection_status == "pending",
                or_(
                    VehicleUnit.frame_number.ilike(like),
                    VehicleUnit.vehicle_name.ilike(like),
                    VehicleUnit.customer_name.ilike(like),
                    VehicleUnit.outbound_order_no.ilike(like),
                ),
            )
            .order_by(VehicleUnit.outbound_at.desc().nulls_last(), VehicleUnit.frame_number.asc())
            .limit(10)
        )
        result = await self.db.execute(stmt)
        units = list(result.scalars().all())
        if not units:
            return _ResolveIssue("query", f"没有找到待安排验车的车辆（{query}）")

        normalized_query = _normalize_match_text(query)
        exact_matches = [
            unit
            for unit in units
            if _normalize_match_text(unit.frame_number) == normalized_query
            or _normalize_match_text(unit.outbound_order_no or "") == normalized_query
        ]
        if len(exact_matches) == 1:
            return [exact_matches[0].frame_number]
        if len(units) == 1:
            return [units[0].frame_number]

        names = "、".join(
            f"{unit.frame_number} {unit.customer_name or unit.vehicle_name or ''}".strip()
            for unit in units[:5]
        )
        return _ResolveIssue("query", f"“{query}”匹配到多辆待验车车辆：{names}")

    async def _resolve_outbound_vehicle_unit_for_owner_bind(
        self,
        *,
        frame_number: str | None,
        query: str | None,
    ) -> VehicleUnit | _ResolveIssue:
        target = frame_number or query
        if not target:
            return _ResolveIssue("query", "要绑定车主资料的车辆或车架号")
        like = f"%{target}%"
        stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.status == "out_stock",
                or_(
                    VehicleUnit.frame_number.ilike(like),
                    VehicleUnit.vehicle_name.ilike(like),
                    VehicleUnit.customer_name.ilike(like),
                    VehicleUnit.outbound_order_no.ilike(like),
                    VehicleUnit.plate_number.ilike(like),
                ),
            )
            .order_by(VehicleUnit.outbound_at.desc().nulls_last(), VehicleUnit.frame_number.asc())
            .limit(10)
        )
        result = await self.db.execute(stmt)
        units = list(result.scalars().all())
        if not units:
            return _ResolveIssue("query", f"没有找到已出库车辆（{target}）")

        normalized_target = _normalize_match_text(target)
        exact_matches = [
            unit
            for unit in units
            if _normalize_match_text(unit.frame_number) == normalized_target
            or _normalize_match_text(unit.outbound_order_no or "") == normalized_target
            or _normalize_match_text(unit.plate_number or "") == normalized_target
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(units) == 1:
            return units[0]

        names = "、".join(
            f"{unit.frame_number} {unit.customer_name or unit.vehicle_name or ''}".strip()
            for unit in units[:5]
        )
        return _ResolveIssue("query", f"“{target}”匹配到多辆已出库车辆：{names}")

    async def _resolve_vehicle_unit_for_plate_update(
        self,
        *,
        frame_number: str | None,
        query: str | None,
    ) -> VehicleUnit | _ResolveIssue:
        target = frame_number or query
        if not target:
            return _ResolveIssue("query", "要更新上牌进度的车辆或车架号")
        like = f"%{target}%"
        stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.status == "out_stock",
                VehicleUnit.needs_plate.is_(True),
                or_(
                    VehicleUnit.frame_number.ilike(like),
                    VehicleUnit.vehicle_name.ilike(like),
                    VehicleUnit.customer_name.ilike(like),
                    VehicleUnit.outbound_order_no.ilike(like),
                    VehicleUnit.plate_number.ilike(like),
                ),
            )
            .order_by(VehicleUnit.outbound_at.desc().nulls_last(), VehicleUnit.frame_number.asc())
            .limit(10)
        )
        result = await self.db.execute(stmt)
        units = list(result.scalars().all())
        if not units:
            return _ResolveIssue("query", f"没有找到需要代办上牌的已出库车辆（{target}）")

        normalized_target = _normalize_match_text(target)
        exact_matches = [
            unit
            for unit in units
            if _normalize_match_text(unit.frame_number) == normalized_target
            or _normalize_match_text(unit.outbound_order_no or "") == normalized_target
            or _normalize_match_text(unit.plate_number or "") == normalized_target
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(units) == 1:
            return units[0]

        names = "、".join(
            f"{unit.frame_number} {unit.customer_name or unit.vehicle_name or ''}".strip()
            for unit in units[:5]
        )
        return _ResolveIssue("query", f"“{target}”匹配到多辆车：{names}")

    async def _resolve_vehicle_unit_for_inspection_result(
        self,
        *,
        frame_number: str | None,
        query: str | None,
    ) -> VehicleUnit | _ResolveIssue:
        target = frame_number or query
        if not target:
            return _ResolveIssue("query", "要提交验车结果的车辆或车架号")
        like = f"%{target}%"
        stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.status == "out_stock",
                VehicleUnit.needs_inspection.is_(True),
                VehicleUnit.current_inspection_task_id.is_not(None),
                or_(
                    VehicleUnit.frame_number.ilike(like),
                    VehicleUnit.vehicle_name.ilike(like),
                    VehicleUnit.customer_name.ilike(like),
                    VehicleUnit.outbound_order_no.ilike(like),
                ),
            )
            .order_by(VehicleUnit.outbound_at.desc().nulls_last(), VehicleUnit.frame_number.asc())
            .limit(10)
        )
        result = await self.db.execute(stmt)
        units = list(result.scalars().all())
        if not units:
            return _ResolveIssue("query", f"没有找到正在验车任务里的车辆（{target}）")

        normalized_target = _normalize_match_text(target)
        exact_matches = [
            unit
            for unit in units
            if _normalize_match_text(unit.frame_number) == normalized_target
            or _normalize_match_text(unit.outbound_order_no or "") == normalized_target
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(units) == 1:
            return units[0]

        names = "、".join(
            f"{unit.frame_number} {unit.customer_name or unit.vehicle_name or ''}".strip()
            for unit in units[:5]
        )
        return _ResolveIssue("query", f"“{target}”匹配到多辆正在验车的车：{names}")

    async def _resolve_vehicle_unit_for_inspection_cancel(
        self,
        *,
        frame_number: str | None,
        query: str | None,
    ) -> VehicleUnit | _ResolveIssue:
        target = frame_number or query
        if not target:
            return _ResolveIssue("query", "要取消验车预约的车辆或车架号")
        like = f"%{target}%"
        stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.status == "out_stock",
                VehicleUnit.needs_inspection.is_(True),
                VehicleUnit.inspection_status == "scheduled",
                VehicleUnit.current_inspection_task_id.is_not(None),
                or_(
                    VehicleUnit.frame_number.ilike(like),
                    VehicleUnit.vehicle_name.ilike(like),
                    VehicleUnit.customer_name.ilike(like),
                    VehicleUnit.outbound_order_no.ilike(like),
                ),
            )
            .order_by(VehicleUnit.outbound_at.desc().nulls_last(), VehicleUnit.frame_number.asc())
            .limit(10)
        )
        result = await self.db.execute(stmt)
        units = list(result.scalars().all())
        if not units:
            return _ResolveIssue("query", f"没有找到可取消验车预约的车辆（{target}）")

        normalized_target = _normalize_match_text(target)
        exact_matches = [
            unit
            for unit in units
            if _normalize_match_text(unit.frame_number) == normalized_target
            or _normalize_match_text(unit.outbound_order_no or "") == normalized_target
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(units) == 1:
            return units[0]

        names = "、".join(
            f"{unit.frame_number} {unit.customer_name or unit.vehicle_name or ''}".strip()
            for unit in units[:5]
        )
        return _ResolveIssue("query", f"“{target}”匹配到多辆已安排验车的车：{names}")

    async def _resolve_vehicle_unit_for_inspection_revert(
        self,
        *,
        frame_number: str | None,
        query: str | None,
    ) -> VehicleUnit | _ResolveIssue:
        target = frame_number or query
        if not target:
            return _ResolveIssue("query", "要撤销验车结果的车辆或车架号")
        like = f"%{target}%"
        stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.status == "out_stock",
                VehicleUnit.needs_inspection.is_(True),
                or_(
                    VehicleUnit.frame_number.ilike(like),
                    VehicleUnit.vehicle_name.ilike(like),
                    VehicleUnit.customer_name.ilike(like),
                    VehicleUnit.outbound_order_no.ilike(like),
                ),
            )
            .order_by(VehicleUnit.outbound_at.desc().nulls_last(), VehicleUnit.frame_number.asc())
            .limit(10)
        )
        result = await self.db.execute(stmt)
        units = list(result.scalars().all())
        if not units:
            return _ResolveIssue("query", f"没有找到可撤销验车结果的车辆（{target}）")

        normalized_target = _normalize_match_text(target)
        exact_matches = [
            unit
            for unit in units
            if _normalize_match_text(unit.frame_number) == normalized_target
            or _normalize_match_text(unit.outbound_order_no or "") == normalized_target
        ]
        if len(exact_matches) == 1:
            return exact_matches[0]
        if len(units) == 1:
            return units[0]

        names = "、".join(
            f"{unit.frame_number} {unit.customer_name or unit.vehicle_name or ''}".strip()
            for unit in units[:5]
        )
        return _ResolveIssue("query", f"“{target}”匹配到多辆可撤销验车结果的车：{names}")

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


def _normalize_optional_outbound_type(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    return text if text in {"批发", "零售", "其他"} else None


def _normalize_sales_business_type(value: Any) -> str:
    text = _normalize_optional_text(value)
    return text if text in {"批发", "零售"} else "零售"


def _normalize_optional_sales_business_type(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    return text if text in {"批发", "零售"} else None


def _normalize_plate_update_action(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if text in {"number_picked", "record_plate", "ship_plate"}:
        return text
    if text in {"已选号", "选号", "选号好了", "完成选号"}:
        return "number_picked"
    if text in {"已上牌", "上牌", "录入车牌", "登记车牌", "车牌号"}:
        return "record_plate"
    if text in {"已邮寄", "邮寄", "寄出", "牌照寄出", "号牌寄出"}:
        return "ship_plate"
    return None


def _normalize_plate_revert_action(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if text in {"revert_number_picked", "revert_plate_number", "revert_plate_shipment"}:
        return text
    if text in {"撤销选号", "回退选号", "退回待选号", "取消选号"}:
        return "revert_number_picked"
    if text in {"撤销上牌", "回退上牌", "退回已选号", "撤销车牌", "撤销号牌", "车牌录错"}:
        return "revert_plate_number"
    if text in {"撤销邮寄", "撤销号牌邮寄", "回退邮寄", "退回已上牌", "取消寄出"}:
        return "revert_plate_shipment"
    return None


def _normalize_inspection_result(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if text in {"passed", "failed"}:
        return text
    if text in {"通过", "合格", "验车通过", "过了", "通过了"}:
        return "passed"
    if text in {"不通过", "未通过", "不合格", "失败", "没过", "验车没过"}:
        return "failed"
    return None


def _normalize_financial_entry_type(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    return text if text in {"收入", "支出"} else None


def _normalize_financial_status(value: Any) -> str:
    text = _normalize_optional_text(value)
    return text if text in {"已结清", "未结清"} else "已结清"


def _normalize_account_type(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if text in {"银行卡", "微信", "支付宝", "现金", "其他"}:
        return text
    if text in {"微信账户", "微信收款"}:
        return "微信"
    if text in {"支付宝账户", "支付宝收款"}:
        return "支付宝"
    if text in {"银行", "银行账户", "对公账户", "银行卡账户"}:
        return "银行卡"
    return None


def _normalize_account_status(value: Any) -> str:
    text = _normalize_optional_text(value)
    return text if text in {"启用", "停用"} else "启用"


_PERMISSION_UPDATE_LABELS: dict[str, str] = {
    "users.manage": "用户管理",
    "warehouses.manage": "仓库管理",
    "business_settings.manage": "业务设置",
    "audit.view": "审计查看",
    "inventory.manage": "商品库存",
    "counterparties.manage": "往来对象",
    "purchase.manage": "采购入库",
    "sales.manage": "销售出库",
    "finance.manage": "财务记录",
    "accounts.manage": "资金账户",
    "inspection.manage": "验车上牌",
}


_PERMISSION_UPDATE_ALIASES: tuple[tuple[str, str], ...] = (
    ("用户管理", "users.manage"),
    ("账号管理", "users.manage"),
    ("用户权限", "users.manage"),
    ("后台账号", "users.manage"),
    ("仓库管理", "warehouses.manage"),
    ("仓库", "warehouses.manage"),
    ("业务设置", "business_settings.manage"),
    ("经营参数", "business_settings.manage"),
    ("设置", "business_settings.manage"),
    ("审计查看", "audit.view"),
    ("审计", "audit.view"),
    ("商品库存", "inventory.manage"),
    ("库存", "inventory.manage"),
    ("商品", "inventory.manage"),
    ("往来对象", "counterparties.manage"),
    ("客户", "counterparties.manage"),
    ("供应商", "counterparties.manage"),
    ("采购入库", "purchase.manage"),
    ("采购", "purchase.manage"),
    ("入库", "purchase.manage"),
    ("销售出库", "sales.manage"),
    ("销售", "sales.manage"),
    ("出库", "sales.manage"),
    ("财务记录", "finance.manage"),
    ("财务", "finance.manage"),
    ("收支", "finance.manage"),
    ("资金账户", "accounts.manage"),
    ("账户", "accounts.manage"),
    ("验车上牌", "inspection.manage"),
    ("验车", "inspection.manage"),
    ("上牌", "inspection.manage"),
)


_BUSINESS_DRAFT_DOCUMENT_TYPES: tuple[str, ...] = (
    "入库",
    "采购下单",
    "采购退货",
    "采购换货",
    "销售出库",
    "销售退货",
    "销售换货",
)


def _normalize_business_draft_document_type(value: Any) -> str:
    text = _normalize_optional_text(value)
    if not text:
        return "全部"
    if text in _BUSINESS_DRAFT_DOCUMENT_TYPES or text == "全部":
        return text
    if "入库" in text:
        return "入库"
    if "采购" in text or "供应商" in text:
        if "退" in text:
            return "采购退货"
        if "换" in text:
            return "采购换货"
        return "采购下单"
    if "销售" in text or "客户" in text or "出库" in text:
        if "退" in text:
            return "销售退货"
        if "换" in text:
            return "销售换货"
        return "销售出库"
    if "下单" in text or "订货" in text:
        return "采购下单"
    return "全部"


def _business_draft_document_types(document_type: str) -> tuple[str, ...]:
    if document_type in _BUSINESS_DRAFT_DOCUMENT_TYPES:
        return (document_type,)
    return _BUSINESS_DRAFT_DOCUMENT_TYPES


def _infer_business_draft_document_type_from_order_no(order_no: str) -> str | None:
    normalized = order_no.strip().upper()
    if normalized.startswith("CGXD"):
        return "采购下单"
    if normalized.startswith("CGTH"):
        return "采购退货"
    if normalized.startswith("CGHH"):
        return "采购换货"
    if normalized.startswith("XSTH"):
        return "销售退货"
    if normalized.startswith("XSHH"):
        return "销售换货"
    if normalized.startswith("RK"):
        return "入库"
    if normalized.startswith("CK"):
        return "销售出库"
    return None


def _permission_for_business_draft_document_type(document_type: str) -> str | None:
    if document_type in {"入库", "采购下单", "采购退货", "采购换货"}:
        return "purchase.manage"
    if document_type in {"销售出库", "销售退货", "销售换货"}:
        return "sales.manage"
    return None


def _normalize_business_draft_delete_query(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    normalized = text
    for token in (
        "删除业务草稿单",
        "删除业务草稿",
        "删除采购下单草稿",
        "删除采购退货草稿",
        "删除采购换货草稿",
        "删除销售出库草稿",
        "删除销售退货草稿",
        "删除销售换货草稿",
        "删掉采购下单草稿",
        "删掉采购退货草稿",
        "删掉采购换货草稿",
        "删掉销售出库草稿",
        "删掉销售退货草稿",
        "删掉销售换货草稿",
        "取消采购下单草稿",
        "取消采购退货草稿",
        "取消采购换货草稿",
        "取消销售出库草稿",
        "取消销售退货草稿",
        "取消销售换货草稿",
        "采购下单草稿",
        "采购退货草稿",
        "采购换货草稿",
        "销售出库草稿",
        "销售退货草稿",
        "销售换货草稿",
        "采购草稿",
        "入库草稿",
        "出库草稿",
        "退货草稿",
        "换货草稿",
        "业务草稿",
        "草稿单",
        "草稿",
        "单据",
        "帮我",
        "给我",
        "把",
        "这张",
        "那张",
        "一下",
        "删除",
        "删掉",
        "删了",
        "取消",
        "撤销",
    ):
        normalized = normalized.replace(token, "")
    normalized = normalized.strip(" ，,。；;、")
    return normalized or text


def _business_draft_label(document_type: str) -> str:
    return {
        "入库": "入库草稿",
        "采购下单": "采购草稿",
        "采购退货": "采购退货草稿",
        "采购换货": "采购换货草稿",
        "销售出库": "销售出库草稿",
        "销售退货": "销售退货草稿",
        "销售换货": "销售换货草稿",
    }.get(document_type, "业务草稿")


def _business_draft_from_order(document_type: str, order: Any) -> _ResolvedBusinessDraft:
    counterparty_name = getattr(order, "supplier_name", None)
    if document_type in {"销售出库", "销售退货", "销售换货"}:
        counterparty_name = getattr(order, "customer_name", None)
    return _ResolvedBusinessDraft(
        document_type=document_type,
        label=_business_draft_label(document_type),
        order_id=order.id,
        order_no=order.order_no,
        status=order.status,
        counterparty_name=counterparty_name,
        total_quantity=int(getattr(order, "total_quantity", 0) or 0),
    )


def _format_business_draft_candidate(candidate: _ResolvedBusinessDraft) -> str:
    counterparty = candidate.counterparty_name or "未填写对象"
    return f"{candidate.label} {candidate.order_no}（{counterparty}，{candidate.total_quantity} 辆）"


def _normalize_user_role(value: Any) -> str:
    text = _normalize_optional_text(value)
    if text in {"超级管理员", "店长", "销售", "财务", "仓管"}:
        return text
    if text in {"管理员", "老板"}:
        return "超级管理员"
    if text in {"销售员", "导购"}:
        return "销售"
    if text in {"财务人员", "会计"}:
        return "财务"
    if text in {"仓库", "仓库管理员"}:
        return "仓管"
    return "店长"


def _normalize_optional_user_role(value: Any) -> str | None:
    if _normalize_optional_text(value) is None:
        return None
    return _normalize_user_role(value)


def _normalize_optional_user_status(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    return text if text in {"启用", "停用"} else None


def _normalize_company_access_status(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if text in {"试用", "正式", "停用"}:
        return text
    if text and any(token in text for token in ("正式", "开通", "付费", "激活")):
        return "正式"
    if text and any(token in text for token in ("试用", "体验")):
        return "试用"
    if text and any(token in text for token in ("停用", "暂停", "禁用", "关闭")):
        return "停用"
    return None


def _normalize_permission_update_action(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if text in {"add", "remove", "set"}:
        return text
    if text and any(token in text for token in ("新增", "增加", "添加", "加上", "开通", "授予", "给")):
        return "add"
    if text and any(token in text for token in ("移除", "删除", "去掉", "取消", "收回", "禁用")):
        return "remove"
    if text and any(token in text for token in ("替换", "设置", "设为", "只保留", "改成")):
        return "set"
    return None


def _normalize_permission_update_codes(arguments: dict[str, Any]) -> list[str]:
    raw_items: list[Any] = []
    for key in ("permissions", "permission_names"):
        value = arguments.get(key)
        if isinstance(value, list):
            raw_items.extend(value)
        elif value is not None:
            raw_items.append(value)
    return _order_permission_codes(
        code
        for item in raw_items
        for code in _resolve_permission_codes(item)
    )


def _resolve_permission_codes(value: Any) -> list[str]:
    text = _normalize_optional_text(value)
    if not text:
        return []
    normalized_text = text.casefold()
    matches: list[str] = []
    for code in ALL_PERMISSION_CODES:
        if normalized_text == code.casefold() or code.casefold() in normalized_text:
            matches.append(code)
    for keyword, code in _PERMISSION_UPDATE_ALIASES:
        if keyword in text:
            matches.append(code)
    return _order_permission_codes(matches)


def _order_permission_codes(codes: set[str] | list[str] | tuple[str, ...] | Any) -> list[str]:
    selected = set(codes)
    return [code for code in ALL_PERMISSION_CODES if code in selected]


def _format_permission_labels(codes: list[str]) -> str:
    labels = [_PERMISSION_UPDATE_LABELS.get(code, code) for code in codes]
    return "、".join(labels) if labels else "无"


def _normalize_product_type(value: Any) -> str:
    text = _normalize_optional_text(value)
    return text if text in {"整车", "电池", "配件"} else "整车"


def _normalize_product_type_filter(value: Any) -> str:
    text = _normalize_optional_text(value)
    return text if text in {"全部", "整车", "电池", "配件"} else "全部"


def _normalize_vehicle_type_order_key(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if text in VEHICLE_TYPE_OPTIONS:
        return text
    return None


def _normalize_vehicle_type_order_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    result: list[str] = []
    for item in value:
        key = _normalize_vehicle_type_order_key(item)
        if key and key not in result:
            result.append(key)
    return result


_NAVIGATION_ITEM_ALIASES = {
    "AI": "assistant",
    "AI助理": "assistant",
    "AI 助理": "assistant",
    "助手": "assistant",
    "商品": "inventory",
    "商品信息": "inventory",
    "商品资料": "inventory",
    "资料": "reference",
    "基础资料": "reference",
    "库存": "stock",
    "库存管理": "stock",
    "采购": "stock-in",
    "采购入库": "stock-in",
    "入库": "stock-in",
    "销售": "stock-out",
    "销售出库": "stock-out",
    "出库": "stock-out",
    "车辆状态": "vehicle-status",
    "状态": "vehicle-status",
    "验车": "inspection",
    "财务": "finance",
}


def _normalize_navigation_item_key(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    valid_keys = {key for key, _ in NAVIGATION_ITEM_OPTIONS}
    if text in valid_keys:
        return text
    for key, label in NAVIGATION_ITEM_OPTIONS:
        if text == label:
            return key
    return _NAVIGATION_ITEM_ALIASES.get(text)


def _normalize_navigation_order_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    result: list[str] = []
    for item in value:
        key = _normalize_navigation_item_key(item)
        if key and key not in result:
            result.append(key)
    return result


def _format_navigation_options() -> str:
    return "、".join(label for _, label in NAVIGATION_ITEM_OPTIONS)


def _normalize_product_status(value: Any) -> str:
    text = _normalize_optional_text(value)
    return text if text in {"在售", "停售"} else "在售"


def _normalize_optional_product_status(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    return text if text in {"在售", "停售"} else None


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


def _normalize_counterparty_role_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    roles: list[str] = []
    seen: set[str] = set()
    for raw_role in value:
        role = _normalize_counterparty_role(raw_role)
        if role is None or role in seen:
            continue
        seen.add(role)
        roles.append(role)
    return roles


def _normalize_subject_type(value: Any, *, role: str | None) -> str:
    text = _normalize_optional_text(value)
    if text in {"个人", "企业"}:
        return text
    if role in {"客户", "检测人"}:
        return "个人"
    return "企业"


def _normalize_match_text(value: str) -> str:
    return "".join(str(value).lower().split())


def _normalize_purchase_order_confirm_query(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    normalized = text
    for token in (
        "确认采购下单草稿",
        "确认采购下单",
        "确认采购单",
        "提交采购草稿",
        "提交采购单",
        "采购下单草稿",
        "采购下单",
        "采购草稿",
        "采购单",
        "正式下单",
        "下单",
        "提交",
        "确认",
        "草稿",
        "单据",
        "帮我",
        "把",
        "这张",
        "那张",
        "一下",
    ):
        normalized = normalized.replace(token, "")
    normalized = normalized.strip(" ，,。；;、")
    return normalized or text


def _normalize_purchase_order_draft_update_query(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    normalized = text
    for token in (
        "修改采购下单草稿",
        "更新采购下单草稿",
        "修改采购草稿",
        "更新采购草稿",
        "修改采购单",
        "更新采购单",
        "采购下单草稿",
        "采购下单",
        "采购草稿",
        "采购单",
        "改供应商",
        "改数量",
        "改进价",
        "加采购明细",
        "添加采购明细",
        "修改",
        "更新",
        "添加",
        "新增",
        "改",
        "加",
        "草稿",
        "单据",
        "帮我",
        "给",
        "把",
        "这张",
        "那张",
        "一下",
    ):
        normalized = normalized.replace(token, "")
    normalized = normalized.strip(" ，,。；;、")
    return normalized or text


def _normalize_stock_in_confirm_query(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    normalized = text
    for token in (
        "确认入库草稿",
        "确认入库单",
        "确认入库",
        "提交入库草稿",
        "提交入库单",
        "入库草稿",
        "入库单",
        "正式入库",
        "入库",
        "提交",
        "确认",
        "草稿",
        "单据",
        "帮我",
        "把",
        "这张",
        "那张",
        "一下",
    ):
        normalized = normalized.replace(token, "")
    normalized = normalized.strip(" ，,。；;、")
    return normalized or text


def _normalize_stock_in_draft_update_query(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    normalized = text
    for token in (
        "修改入库草稿",
        "更新入库草稿",
        "修改入库单",
        "更新入库单",
        "补充车架号",
        "补车架号",
        "添加车架号",
        "入库草稿",
        "入库单",
        "改供应商",
        "改仓库",
        "改数量",
        "改进价",
        "修改",
        "更新",
        "补充",
        "添加",
        "补",
        "改",
        "草稿",
        "单据",
        "帮我",
        "给",
        "把",
        "这张",
        "那张",
        "一下",
    ):
        normalized = normalized.replace(token, "")
    normalized = normalized.strip(" ，,。；;、")
    return normalized or text


def _normalize_purchase_order_mark_inbound_query(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    normalized = text
    for token in (
        "标记采购单已入库",
        "标记采购下单已入库",
        "采购单已入库",
        "采购下单已入库",
        "采购单到货了",
        "采购下单到货了",
        "到货了",
        "已到货",
        "设为已入库",
        "改成已入库",
        "标记已入库",
        "采购下单",
        "采购单",
        "采购草稿",
        "帮我",
        "把",
        "这张",
        "那张",
        "一下",
    ):
        normalized = normalized.replace(token, "")
    normalized = normalized.strip(" ，,。；;、")
    return normalized or text


def _stock_in_order_search_texts(order: StockInOrder) -> list[str]:
    texts = [order.order_no, order.supplier_name or "", order.handler_name or "", order.warehouse_name or ""]
    for item in order.items:
        texts.extend(
            [
                item.vehicle_name,
                item.brand,
                f"{item.brand}{item.vehicle_name}",
                item.sku_color or "",
            ]
        )
    return texts


def _format_stock_in_order_candidate(order: StockInOrder) -> str:
    supplier = order.supplier_name or "未填写供应商"
    return f"{order.order_no}（{supplier}，{order.total_quantity} 辆）"


def _stock_in_item_needs_more_frame_numbers(item: Any) -> bool:
    vehicle_category = str(getattr(item, "vehicle_category", "") or "")
    if vehicle_category not in {"整车", "两轮车", "三轮车"}:
        return False
    frame_numbers = getattr(item, "frame_numbers", None) or []
    quantity = int(getattr(item, "quantity", 0) or 0)
    return len(frame_numbers) < quantity


def _purchase_order_search_texts(order: PurchaseOrder) -> list[str]:
    texts = [order.order_no, order.supplier_name or "", order.remark or ""]
    for item in order.items:
        texts.extend(
            [
                item.vehicle_name,
                item.brand,
                f"{item.brand}{item.vehicle_name}",
                item.sku_color or "",
            ]
        )
    return texts


def _format_purchase_order_candidate(order: PurchaseOrder) -> str:
    supplier = order.supplier_name or "未填写供应商"
    return f"{order.order_no}（{supplier}，{order.total_quantity} 辆）"


def _normalize_purchase_return_confirm_query(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    normalized = text
    for token in (
        "确认采购退货草稿",
        "确认采购退货",
        "确认退货单",
        "提交采购退货草稿",
        "提交采购退货单",
        "采购退货草稿",
        "采购退货单",
        "采购退货",
        "退货草稿",
        "退货单",
        "正式退货",
        "退货",
        "提交",
        "确认",
        "草稿",
        "单据",
        "帮我",
        "把",
        "这张",
        "那张",
        "一下",
    ):
        normalized = normalized.replace(token, "")
    normalized = normalized.strip(" ，,。；;、")
    return normalized or text


def _normalize_purchase_return_draft_update_query(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    normalized = text
    for token in (
        "修改采购退货草稿",
        "更新采购退货草稿",
        "修改采购退货单",
        "更新采购退货单",
        "修改退货草稿",
        "更新退货草稿",
        "采购退货草稿",
        "采购退货单",
        "采购退货",
        "退货草稿",
        "退货单",
        "退货",
        "草稿",
        "单据",
        "帮我",
        "把",
        "给",
        "这张",
        "那张",
        "一下",
    ):
        normalized = normalized.replace(token, "")
    normalized = normalized.strip(" ，,。；;、")
    return normalized or text


def _purchase_return_search_texts(order: PurchaseReturnOrder) -> list[str]:
    texts = [order.order_no, order.supplier_name or "", order.remark or ""]
    for item in order.items:
        texts.extend(
            [
                item.vehicle_name,
                item.brand,
                f"{item.brand}{item.vehicle_name}",
                item.sku_color or "",
            ]
        )
    return texts


def _format_purchase_return_candidate(order: PurchaseReturnOrder) -> str:
    supplier = order.supplier_name or "未填写供应商"
    return f"{order.order_no}（{supplier}，{order.total_quantity} 辆）"


def _normalize_purchase_exchange_confirm_query(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    normalized = text
    for token in (
        "确认采购换货草稿",
        "确认采购换货",
        "确认换货单",
        "提交采购换货草稿",
        "提交采购换货单",
        "采购换货草稿",
        "采购换货单",
        "采购换货",
        "换货草稿",
        "换货单",
        "正式换货",
        "换货",
        "提交",
        "确认",
        "草稿",
        "单据",
        "帮我",
        "把",
        "这张",
        "那张",
        "一下",
    ):
        normalized = normalized.replace(token, "")
    normalized = normalized.strip(" ，,。；;、")
    return normalized or text


def _normalize_purchase_exchange_draft_update_query(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    normalized = text
    for token in (
        "修改采购换货草稿",
        "更新采购换货草稿",
        "修改采购换货单",
        "更新采购换货单",
        "修改换货草稿",
        "更新换货草稿",
        "采购换货草稿",
        "采购换货单",
        "采购换货",
        "换货草稿",
        "换货单",
        "换货",
        "草稿",
        "单据",
        "帮我",
        "把",
        "给",
        "这张",
        "那张",
        "一下",
    ):
        normalized = normalized.replace(token, "")
    normalized = normalized.strip(" ，,。；;、")
    return normalized or text


def _purchase_exchange_search_texts(order: PurchaseExchangeOrder) -> list[str]:
    texts = [order.order_no, order.supplier_name or "", order.remark or ""]
    for item in order.items:
        texts.extend(
            [
                item.from_vehicle_name,
                item.from_sku_color or "",
                item.to_vehicle_name,
                item.to_sku_color or "",
                f"{item.from_vehicle_name}{item.from_sku_color or ''}",
                f"{item.to_vehicle_name}{item.to_sku_color or ''}",
            ]
        )
    return texts


def _format_purchase_exchange_candidate(order: PurchaseExchangeOrder) -> str:
    supplier = order.supplier_name or "未填写供应商"
    return f"{order.order_no}（{supplier}，{order.total_quantity} 辆）"


def _normalize_stock_out_confirm_query(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    normalized = text
    for token in (
        "确认销售出库草稿",
        "确认销售出库",
        "确认出库单",
        "提交销售出库草稿",
        "销售出库草稿",
        "销售出库",
        "出库草稿",
        "出库单",
        "正式出库",
        "提交",
        "确认",
        "草稿",
        "单据",
        "帮我",
        "把",
        "这张",
        "那张",
        "一下",
    ):
        normalized = normalized.replace(token, "")
    normalized = normalized.strip(" ，,。；;、")
    return normalized or text


def _normalize_stock_out_draft_update_query(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    normalized = text
    for token in (
        "修改销售出库草稿",
        "更新销售出库草稿",
        "修改销售草稿",
        "更新销售草稿",
        "修改出库草稿",
        "更新出库草稿",
        "销售出库草稿",
        "销售草稿",
        "出库草稿",
        "销售出库",
        "出库单",
        "销售单",
        "草稿",
        "单据",
        "帮我",
        "把",
        "给",
        "这张",
        "那张",
        "一下",
    ):
        normalized = normalized.replace(token, "")
    normalized = normalized.strip(" ，,。；;、")
    return normalized or text


def _stock_out_order_search_texts(order: StockOutOrder) -> list[str]:
    texts = [order.order_no, order.customer_name or "", order.remark or ""]
    for item in order.items:
        texts.extend(
            [
                item.vehicle_name,
                item.brand,
                f"{item.brand}{item.vehicle_name}",
                item.sku_color or "",
            ]
        )
    return texts


def _format_stock_out_order_candidate(order: StockOutOrder) -> str:
    customer = order.customer_name or "未填写客户"
    return f"{order.order_no}（{customer}，{order.total_quantity} 辆）"


def _build_stock_out_draft_tool_result(
    *,
    order: StockOutOrderDetailOut,
    operation: str,
    message: str,
) -> AssistantDraftToolResult:
    base_path = "/wholesale-out" if order.outbound_type == "批发" else "/stock-out"
    return AssistantDraftToolResult(
        message=message,
        data={
            "draft_order": {
                "draft_type": "stock_out",
                "operation": operation,
                "order_id": str(order.id),
                "order_no": order.order_no,
                "status": order.status,
                "business_type": order.outbound_type,
                "customer_name": order.customer_name,
                "warehouse_name": order.warehouse_name,
                "total_quantity": order.total_quantity,
                "total_amount": _format_money(order.total_amount),
                "confirmable": order.status == "草稿",
                "edit_path": f"{base_path}?order_id={order.id}",
                "items": [
                    {
                        "id": str(item.id),
                        "vehicle_name": item.vehicle_name,
                        "brand": item.brand,
                        "color": item.sku_color,
                        "quantity": item.quantity,
                        "unit_price": _format_money(item.unit_price),
                        "line_total": _format_money(item.line_total),
                        "frame_numbers": item.frame_numbers,
                        "remark": item.remark,
                    }
                    for item in order.items
                ],
            }
        },
    )


def _sum_quantities_by_sku(items: Any) -> dict[uuid.UUID, int]:
    totals: dict[uuid.UUID, int] = {}
    for sku_id, quantity in items:
        totals[sku_id] = totals.get(sku_id, 0) + int(quantity)
    return totals


def _normalize_sales_return_confirm_query(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    normalized = text
    for token in (
        "确认销售退货草稿",
        "确认销售退货",
        "确认退货单",
        "提交销售退货草稿",
        "提交销售退货单",
        "销售退货草稿",
        "销售退货单",
        "销售退货",
        "退货草稿",
        "退货单",
        "正式退货",
        "退车",
        "退货",
        "提交",
        "确认",
        "草稿",
        "单据",
        "帮我",
        "把",
        "这张",
        "那张",
        "一下",
    ):
        normalized = normalized.replace(token, "")
    normalized = normalized.strip(" ，,。；;、")
    return normalized or text


def _normalize_sales_return_draft_update_query(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    normalized = text
    for token in (
        "修改销售退货草稿",
        "更新销售退货草稿",
        "修改销售退货单",
        "更新销售退货单",
        "修改退货草稿",
        "更新退货草稿",
        "销售退货草稿",
        "销售退货单",
        "销售退货",
        "退货草稿",
        "退货单",
        "退车",
        "退货",
        "草稿",
        "单据",
        "帮我",
        "把",
        "给",
        "这张",
        "那张",
        "一下",
    ):
        normalized = normalized.replace(token, "")
    normalized = normalized.strip(" ，,。；;、")
    return normalized or text


def _sales_return_order_search_texts(order: SalesReturnOrder) -> list[str]:
    texts = [
        order.order_no,
        order.source_stock_out_order_no or "",
        order.customer_name or "",
        order.remark or "",
    ]
    for item in order.items:
        texts.extend(
            [
                item.vehicle_name,
                item.brand,
                f"{item.brand}{item.vehicle_name}",
                item.sku_color or "",
            ]
        )
    return texts


def _format_sales_return_order_candidate(order: SalesReturnOrder) -> str:
    customer = order.customer_name or "未填写客户"
    return f"{order.order_no}（{customer}，{order.total_quantity} 辆）"


def _normalize_sales_exchange_confirm_query(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    normalized = text
    for token in (
        "确认销售换货草稿",
        "确认销售换货",
        "确认换货单",
        "提交销售换货草稿",
        "提交销售换货单",
        "销售换货草稿",
        "销售换货单",
        "销售换货",
        "换货草稿",
        "换货单",
        "正式换货",
        "换车",
        "换货",
        "提交",
        "确认",
        "草稿",
        "单据",
        "帮我",
        "把",
        "这张",
        "那张",
        "一下",
    ):
        normalized = normalized.replace(token, "")
    normalized = normalized.strip(" ，,。；;、")
    return normalized or text


def _normalize_sales_exchange_draft_update_query(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if not text:
        return None
    normalized = text
    for token in (
        "修改销售换货草稿",
        "更新销售换货草稿",
        "修改销售换货单",
        "更新销售换货单",
        "修改换货草稿",
        "更新换货草稿",
        "销售换货草稿",
        "销售换货单",
        "销售换货",
        "换货草稿",
        "换货单",
        "换车",
        "换货",
        "草稿",
        "单据",
        "帮我",
        "把",
        "给",
        "这张",
        "那张",
        "一下",
    ):
        normalized = normalized.replace(token, "")
    normalized = normalized.strip(" ，,。；;、")
    return normalized or text


def _sales_exchange_order_search_texts(order: SalesExchangeOrder) -> list[str]:
    texts = [
        order.order_no,
        order.source_stock_out_order_no or "",
        order.customer_name or "",
        order.remark or "",
    ]
    for item in order.items:
        texts.extend(
            [
                item.from_vehicle_name,
                item.from_sku_color or "",
                item.to_vehicle_name,
                item.to_sku_color or "",
                f"{item.from_vehicle_name}{item.from_sku_color or ''}",
                f"{item.to_vehicle_name}{item.to_sku_color or ''}",
            ]
        )
    return texts


def _format_sales_exchange_order_candidate(order: SalesExchangeOrder) -> str:
    customer = order.customer_name or "未填写客户"
    return f"{order.order_no}（{customer}，{order.total_quantity} 辆）"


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


def _format_money(value: Decimal | None) -> str:
    if value is None:
        return "未填写"
    return f"{value:.2f}"


def _format_plate_status(value: str) -> str:
    return {
        "na": "不需要上牌",
        "pending": "待选号",
        "numbered": "已选号",
        "plated": "已上牌",
        "shipped": "号牌已邮寄",
    }.get(value, value)


def _format_inspection_task_status(value: str) -> str:
    return {
        "draft": "草稿",
        "scheduled": "已安排",
        "in_progress": "进行中",
        "completed": "已完成",
        "canceled": "已取消",
    }.get(value, value)


def _format_inspection_status(value: str) -> str:
    return {
        "pending": "待安排",
        "scheduled": "已安排",
        "passed": "已通过",
        "failed": "未通过",
    }.get(value, value)


def _financial_record_base_amount(item: FinancialRecord) -> Decimal:
    if item.reference_amount is not None:
        return Decimal(str(item.reference_amount))
    return Decimal(str(item.amount or 0))


def _financial_record_unsettled_amount(item: FinancialRecord) -> Decimal:
    if item.status != "未结清":
        return Decimal("0")
    if item.reference_amount is not None:
        remaining = Decimal(str(item.reference_amount)) - Decimal(str(item.amount or 0))
        return remaining if remaining > 0 else Decimal("0")
    return Decimal(str(item.amount or 0))


def _coerce_decimal_signed(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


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


def _normalize_frame_numbers(value: Any) -> list[str]:
    raw_items: list[Any]
    if isinstance(value, list):
        raw_items = value
    elif isinstance(value, str):
        raw_items = re.split(r"[\s，,。；;、]+", value)
    else:
        raw_items = []
    frame_numbers: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        frame_number = re.sub(r"\s+", "", str(item or "").strip()).upper()
        if not frame_number or frame_number in seen:
            continue
        seen.add(frame_number)
        frame_numbers.append(frame_number)
    return frame_numbers


def _normalize_text_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    items: list[str] = []
    seen: set[str] = set()
    for raw_item in value:
        item = _normalize_optional_text(raw_item)
        if item is None:
            continue
        key = item.casefold()
        if key in seen:
            continue
        seen.add(key)
        items.append(item)
    return items


def _merge_settings_list(current: list[str], *, replace: Any, add: Any, remove: Any) -> list[str]:
    if replace is not None:
        merged = _normalize_text_list(replace)
    else:
        merged = list(current)

    existing = {item.casefold() for item in merged}
    for item in _normalize_text_list(add):
        key = item.casefold()
        if key in existing:
            continue
        existing.add(key)
        merged.append(item)

    remove_keys = {item.casefold() for item in _normalize_text_list(remove)}
    if remove_keys:
        merged = [item for item in merged if item.casefold() not in remove_keys]
    return merged


def _has_business_settings_update(arguments: dict[str, Any]) -> bool:
    if arguments.get("default_stock_warning") is not None:
        return True
    list_keys = (
        "finance_income_categories",
        "finance_expense_categories",
        "finance_payment_methods",
        "add_income_categories",
        "add_expense_categories",
        "add_payment_methods",
        "remove_income_categories",
        "remove_expense_categories",
        "remove_payment_methods",
    )
    return any(_normalize_text_list(arguments.get(key)) for key in list_keys)


def _coerce_uuid(value: Any) -> uuid.UUID | None:
    if value in (None, ""):
        return None
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None
