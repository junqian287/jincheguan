import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select, update as sql_update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.application.audit_log_service import log_audit_event
from app.modules.catalog.contracts.vehicle_type_definition import (
    VehicleTypeCreate,
    VehicleTypeOrderUpdateItem,
    VehicleTypeOut,
    VehicleTypeUpdate,
)
from app.modules.catalog.domain.vehicle import Vehicle
from app.modules.catalog.domain.vehicle_type_definition import VehicleTypeDefinition
from app.modules.identity.domain.user import User
from app.shared.web.exceptions import BadRequestError, NotFoundError


class VehicleTypeService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def list_vehicle_types(self) -> list[VehicleTypeOut]:
        result = await self.db.execute(
            select(VehicleTypeDefinition)
            .where(VehicleTypeDefinition.owner_user_id == self.owner_user_id)
            .order_by(
                VehicleTypeDefinition.sort_order,
                VehicleTypeDefinition.created_at,
                VehicleTypeDefinition.id,
            )
        )
        return [self._serialize(row) for row in result.scalars().all()]

    async def create_vehicle_type(self, data: VehicleTypeCreate) -> VehicleTypeOut:
        name = self._normalize_required_name(data.name)
        max_order = await self.db.scalar(
            select(func.max(VehicleTypeDefinition.sort_order)).where(
                VehicleTypeDefinition.owner_user_id == self.owner_user_id
            )
        )
        row = VehicleTypeDefinition(
            owner_user_id=self.owner_user_id,
            name=name,
            name_normalized=self.normalize_name_key(name),
            sort_order=int(max_order) + 1 if max_order is not None else 0,
        )
        self.db.add(row)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            self._raise_integrity_error(exc)
        await self.db.refresh(row)
        out = self._serialize(row)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create",
            resource_type="vehicle_type",
            resource_id=row.id,
            resource_name=row.name,
            summary=f"创建车型分类 {row.name}",
            detail={"result": out.model_dump(mode="json")},
        )
        return out

    async def update_vehicle_type(
        self, vehicle_type_id: uuid.UUID, data: VehicleTypeUpdate
    ) -> VehicleTypeOut:
        row = await self._get_or_404(vehicle_type_id)
        before = self._serialize(row).model_dump(mode="json")
        previous_name = row.name
        row.name = self._normalize_required_name(data.name)
        row.name_normalized = self.normalize_name_key(row.name)
        row.updated_at = datetime.now(timezone.utc)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            self._raise_integrity_error(exc)
        if previous_name != row.name:
            await self.db.execute(
                sql_update(Vehicle)
                .where(
                    Vehicle.owner_user_id == self.owner_user_id,
                    Vehicle.vehicle_type == previous_name,
                )
                .values(vehicle_type=row.name)
            )
            await self.db.flush()
        await self.db.refresh(row)
        out = self._serialize(row)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update",
            resource_type="vehicle_type",
            resource_id=row.id,
            resource_name=row.name,
            summary=f"更新车型分类 {row.name}",
            detail={"before": before, "after": out.model_dump(mode="json")},
        )
        return out

    async def delete_vehicle_type(self, vehicle_type_id: uuid.UUID) -> None:
        row = await self._get_or_404(vehicle_type_id)
        used = await self.db.scalar(
            select(Vehicle.id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                Vehicle.vehicle_type == row.name,
            )
            .limit(1)
        )
        if used is not None:
            raise BadRequestError("该分类已被车辆使用，请先修改车辆分类")
        snapshot = self._serialize(row).model_dump(mode="json")
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="delete",
            resource_type="vehicle_type",
            resource_id=row.id,
            resource_name=row.name,
            summary=f"删除车型分类 {row.name}",
            detail={"before": snapshot},
        )
        await self.db.delete(row)
        await self.db.flush()

    async def reorder_vehicle_types(
        self, items: list[VehicleTypeOrderUpdateItem]
    ) -> list[VehicleTypeOut]:
        result = await self.db.execute(
            select(VehicleTypeDefinition).where(
                VehicleTypeDefinition.owner_user_id == self.owner_user_id
            )
        )
        rows = {row.id: row for row in result.scalars().all()}
        payload = {item.id: item.sort_order for item in items}
        if (
            len(payload) != len(items)
            or set(payload) != set(rows)
            or sorted(payload.values()) != list(range(len(rows)))
        ):
            raise BadRequestError("车型分类顺序配置不完整")
        for row_id, sort_order in payload.items():
            rows[row_id].sort_order = sort_order
            rows[row_id].updated_at = datetime.now(timezone.utc)
        await self.db.flush()
        return await self.list_vehicle_types()

    async def ensure_vehicle_type(self, name: str | None) -> str:
        normalized_name = self._normalize_required_name(name)
        result = await self.db.execute(
            select(VehicleTypeDefinition).where(
                VehicleTypeDefinition.owner_user_id == self.owner_user_id,
                VehicleTypeDefinition.name_normalized
                == self.normalize_name_key(normalized_name),
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise BadRequestError("车型分类不存在，请先创建分类")
        return row.name

    async def _get_or_404(self, vehicle_type_id: uuid.UUID) -> VehicleTypeDefinition:
        result = await self.db.execute(
            select(VehicleTypeDefinition).where(
                VehicleTypeDefinition.id == vehicle_type_id,
                VehicleTypeDefinition.owner_user_id == self.owner_user_id,
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise NotFoundError("车型分类")
        return row

    @staticmethod
    def normalize_name_key(value: str) -> str:
        return " ".join(value.strip().split()).casefold()

    @classmethod
    def _normalize_required_name(cls, value: str | None) -> str:
        normalized = " ".join((value or "").strip().split())
        if not normalized:
            raise BadRequestError("请填写车型分类名称")
        if len(normalized) > 20:
            raise BadRequestError("车型分类名称不能超过 20 个字符")
        return normalized

    @staticmethod
    def _raise_integrity_error(exc: IntegrityError) -> None:
        message = str(exc.orig).lower()
        if (
            "uq_vehicle_type_definitions_owner_name_normalized" in message
            or "vehicle_type_definitions" in message
        ):
            raise BadRequestError("车型分类已存在") from exc
        raise BadRequestError("车型分类数据冲突，请检查后重试") from exc

    @staticmethod
    def _serialize(row: VehicleTypeDefinition) -> VehicleTypeOut:
        return VehicleTypeOut.model_validate(row)
