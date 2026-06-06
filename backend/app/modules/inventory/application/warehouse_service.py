import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.web.exceptions import BadRequestError, NotFoundError
from app.modules.catalog.domain.vehicle import Vehicle
from app.modules.procurement.domain.stock_in import VehicleUnit
from app.modules.identity.domain.user import User
from app.modules.inventory.domain.warehouse import Warehouse
from app.modules.inventory.contracts.warehouse import (
    WarehouseListResponse,
    WarehouseOut,
    WarehouseUpsert,
)
from app.shared.db.query_utils import count_rows, paginate_scalars
from app.modules.audit.application.audit_log_service import log_audit_event

DEFAULT_WAREHOUSE_NAME = "主仓库"


async def ensure_default_warehouse_exists(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
) -> list[Warehouse]:
    result = await db.execute(
        select(Warehouse)
        .where(Warehouse.owner_user_id == owner_user_id)
        .order_by(Warehouse.created_at.asc(), Warehouse.name.asc())
    )
    warehouses = list(result.scalars().all())
    if not warehouses:
        item = Warehouse(
            owner_user_id=owner_user_id,
            name=DEFAULT_WAREHOUSE_NAME,
            status="启用",
            is_default=True,
        )
        db.add(item)
        await db.flush()
        await db.refresh(item)
        return [item]

    defaults = [item for item in warehouses if item.is_default]
    default_item = defaults[0] if defaults else warehouses[0]
    changed = False
    for item in warehouses:
        should_be_default = item.id == default_item.id
        if item.is_default != should_be_default:
            item.is_default = should_be_default
            changed = True
    if default_item.status != "启用":
        default_item.status = "启用"
        changed = True
    if changed:
        await db.flush()
    return warehouses


async def list_enabled_warehouse_names(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
) -> list[str]:
    warehouses = await ensure_default_warehouse_exists(db, owner_user_id=owner_user_id)
    enabled = sorted(
        (item for item in warehouses if item.status == "启用"),
        key=lambda item: (0 if item.is_default else 1, item.name),
    )
    return [item.name for item in enabled]


async def resolve_warehouse_name(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
    requested_name: str | None,
    existing_name: str | None = None,
) -> str:
    normalized_requested = _normalize_optional_text(requested_name)
    normalized_existing = _normalize_optional_text(existing_name)
    warehouses = await ensure_default_warehouse_exists(db, owner_user_id=owner_user_id)
    warehouse_map = {item.name: item for item in warehouses}

    if normalized_requested:
        if normalized_existing and normalized_requested == normalized_existing:
            return normalized_existing
        warehouse = warehouse_map.get(normalized_requested)
        if warehouse is None or warehouse.status != "启用":
            raise BadRequestError("所选仓库不存在或已停用")
        return warehouse.name

    if normalized_existing:
        return normalized_existing

    enabled = sorted(
        (item for item in warehouses if item.status == "启用"),
        key=lambda item: (0 if item.is_default else 1, item.name),
    )
    if not enabled:
        raise BadRequestError("请先在设置中启用至少一个仓库")
    return enabled[0].name


class WarehouseService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def list_warehouses(
        self,
        search: str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> WarehouseListResponse:
        await ensure_default_warehouse_exists(self.db, owner_user_id=self.owner_user_id)
        stmt = select(Warehouse).where(Warehouse.owner_user_id == self.owner_user_id).order_by(
            Warehouse.is_default.desc(),
            Warehouse.status.asc(),
            Warehouse.created_at.asc(),
        )
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    Warehouse.name.ilike(like),
                    Warehouse.contact_name.ilike(like),
                    Warehouse.contact_phone.ilike(like),
                    Warehouse.address.ilike(like),
                )
            )
        total = await count_rows(self.db, stmt)
        items = await paginate_scalars(self.db, stmt, skip=skip, limit=limit)
        return WarehouseListResponse(total=total, items=[WarehouseOut.model_validate(item) for item in items])

    async def create_warehouse(self, data: WarehouseUpsert) -> WarehouseOut:
        name = self._normalize_required_name(data.name)
        await self._ensure_name_unique(None, name)

        warehouses = await ensure_default_warehouse_exists(self.db, owner_user_id=self.owner_user_id)
        should_be_default = data.is_default or not any(item.is_default for item in warehouses)
        if should_be_default and data.status != "启用":
            raise BadRequestError("默认仓库必须保持启用")

        if should_be_default:
            await self._clear_default_flags()

        item = Warehouse(
            owner_user_id=self.owner_user_id,
            name=name,
            contact_name=_normalize_optional_text(data.contact_name),
            contact_phone=_normalize_optional_text(data.contact_phone),
            address=_normalize_optional_text(data.address),
            status=data.status,
            is_default=should_be_default,
            remark=_normalize_optional_text(data.remark),
        )
        self.db.add(item)
        await self.db.flush()
        await self.db.refresh(item)
        out = WarehouseOut.model_validate(item)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create",
            resource_type="warehouse",
            resource_id=item.id,
            resource_name=item.name,
            summary=f"创建仓库 {item.name}",
            detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
        )
        return out

    async def update_warehouse(self, warehouse_id: uuid.UUID, data: WarehouseUpsert) -> WarehouseOut:
        item = await self._get_warehouse_or_404(warehouse_id)
        before = WarehouseOut.model_validate(item).model_dump(mode="json")
        name = self._normalize_required_name(data.name)
        await self._ensure_name_unique(item.id, name)

        should_be_default = data.is_default or item.is_default
        if should_be_default and data.status != "启用":
            raise BadRequestError("默认仓库必须保持启用")
        if item.is_default and not data.is_default:
            raise BadRequestError("请先将其他仓库设为默认仓库")

        if data.is_default and not item.is_default:
            await self._clear_default_flags()

        item.name = name
        item.contact_name = _normalize_optional_text(data.contact_name)
        item.contact_phone = _normalize_optional_text(data.contact_phone)
        item.address = _normalize_optional_text(data.address)
        item.status = data.status
        item.is_default = should_be_default
        item.remark = _normalize_optional_text(data.remark)
        await self.db.flush()
        await self.db.refresh(item)
        out = WarehouseOut.model_validate(item)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update",
            resource_type="warehouse",
            resource_id=item.id,
            resource_name=item.name,
            summary=f"更新仓库 {item.name}",
            detail={
                "changes": data.model_dump(mode="json"),
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def delete_warehouse(self, warehouse_id: uuid.UUID) -> None:
        item = await self._get_warehouse_or_404(warehouse_id)
        if item.is_default:
            raise BadRequestError("默认仓库不能删除，请先将其他仓库设为默认仓库")

        in_stock_res = await self.db.execute(
            select(VehicleUnit.frame_number)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                VehicleUnit.warehouse_name == item.name,
                VehicleUnit.status == "in_stock",
            )
            .limit(1)
        )
        if in_stock_res.scalar_one_or_none() is not None:
            raise BadRequestError(f"仓库“{item.name}”还有在库车辆，请先调拨或出库后再删除")

        before = WarehouseOut.model_validate(item).model_dump(mode="json")
        await self.db.delete(item)
        await self.db.flush()
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="delete",
            resource_type="warehouse",
            resource_id=item.id,
            resource_name=item.name,
            summary=f"删除仓库 {item.name}",
            detail={"before": before},
        )

    async def _clear_default_flags(self) -> None:
        result = await self.db.execute(
            select(Warehouse).where(Warehouse.owner_user_id == self.owner_user_id, Warehouse.is_default.is_(True))
        )
        for item in result.scalars().all():
            item.is_default = False
        await self.db.flush()

    async def _ensure_name_unique(self, warehouse_id: uuid.UUID | None, name: str) -> None:
        stmt = select(Warehouse).where(
            Warehouse.owner_user_id == self.owner_user_id,
            Warehouse.name == name,
        )
        if warehouse_id is not None:
            stmt = stmt.where(Warehouse.id != warehouse_id)
        result = await self.db.execute(stmt)
        if result.scalar_one_or_none() is not None:
            raise BadRequestError("仓库名称已存在")

    async def _get_warehouse_or_404(self, warehouse_id: uuid.UUID) -> Warehouse:
        result = await self.db.execute(
            select(Warehouse).where(
                Warehouse.id == warehouse_id,
                Warehouse.owner_user_id == self.owner_user_id,
            )
        )
        item = result.scalar_one_or_none()
        if item is None:
            raise NotFoundError("仓库")
        return item

    @staticmethod
    def _normalize_required_name(value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise BadRequestError("仓库名称不能为空")
        return normalized


def _normalize_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None
