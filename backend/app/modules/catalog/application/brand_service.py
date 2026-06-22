import uuid
from datetime import datetime, timezone

from sqlalchemy import func, or_, select, update as sql_update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.application.audit_log_service import log_audit_event
from app.modules.catalog.contracts.brand import (
    BrandCreate,
    BrandOut,
    BrandStatusFilter,
    BrandUpdate,
)
from app.modules.catalog.domain.brand import Brand
from app.modules.catalog.domain.color_group import ColorGroup
from app.modules.catalog.domain.vehicle import Vehicle
from app.modules.identity.domain.user import User
from app.shared.web.exceptions import BadRequestError, NotFoundError


class BrandService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def list_brands(
        self,
        status: BrandStatusFilter = "启用",
        search: str | None = None,
    ) -> list[BrandOut]:
        stmt = select(Brand).where(Brand.owner_user_id == self.owner_user_id)
        if status != "全部":
            stmt = stmt.where(Brand.status == status)
        normalized_search = self._normalize_optional_text(search)
        if normalized_search:
            like = f"%{normalized_search}%"
            stmt = stmt.where(
                or_(
                    Brand.name.ilike(like),
                    Brand.name_normalized.ilike(like.casefold()),
                )
            )
        result = await self.db.execute(stmt.order_by(Brand.name.asc(), Brand.created_at.desc()))
        return [self._serialize_brand(row) for row in result.scalars().all()]

    async def create_brand(self, data: BrandCreate) -> BrandOut:
        name = self._normalize_required_text(data.name, "品牌")
        brand = Brand(
            owner_user_id=self.owner_user_id,
            name=name,
            name_normalized=self.normalize_name_key(name),
            status="启用",
        )
        self.db.add(brand)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            self._raise_integrity_error(exc)
        await self.db.refresh(brand)
        out = self._serialize_brand(brand)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create",
            resource_type="brand",
            resource_id=brand.id,
            resource_name=brand.name,
            summary=f"创建品牌 {brand.name}",
            detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
        )
        return out

    async def update_brand(self, brand_id: uuid.UUID, data: BrandUpdate) -> BrandOut:
        brand = await self._get_or_404(brand_id)
        before = self._serialize_brand(brand).model_dump(mode="json")
        previous_name = brand.name
        if data.name is not None:
            brand.name = self._normalize_required_text(data.name, "品牌")
            brand.name_normalized = self.normalize_name_key(brand.name)
        if data.status is not None:
            brand.status = data.status
        brand.updated_at = datetime.now(timezone.utc)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            self._raise_integrity_error(exc)
        if previous_name != brand.name:
            await self._rename_current_brand_references(previous_name, brand.name)
        await self.db.refresh(brand)
        out = self._serialize_brand(brand)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update",
            resource_type="brand",
            resource_id=brand.id,
            resource_name=brand.name,
            summary=f"更新品牌 {brand.name}",
            detail={
                "changes": data.model_dump(mode="json", exclude_unset=True),
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def delete_brand(self, brand_id: uuid.UUID) -> None:
        brand = await self._get_or_404(brand_id)
        if await self._is_brand_used(brand.name):
            raise BadRequestError("该品牌已被使用，不能删除，可改为停用")
        snapshot = self._serialize_brand(brand).model_dump(mode="json")
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="delete",
            resource_type="brand",
            resource_id=brand.id,
            resource_name=brand.name,
            summary=f"删除品牌 {brand.name}",
            detail={"before": snapshot},
        )
        await self.db.delete(brand)
        await self.db.flush()

    async def ensure_active_brand(self, name: str | None) -> str:
        normalized = self._normalize_required_text(name, "品牌")
        key = self.normalize_name_key(normalized)
        result = await self.db.execute(
            select(Brand).where(
                Brand.owner_user_id == self.owner_user_id,
                Brand.name_normalized == key,
            )
        )
        brand = result.scalar_one_or_none()
        if brand is None:
            raise BadRequestError("品牌不存在，请先创建品牌")
        if brand.status != "启用":
            raise BadRequestError("品牌已停用，请启用后再使用")
        return brand.name

    async def _get_or_404(self, brand_id: uuid.UUID) -> Brand:
        result = await self.db.execute(
            select(Brand).where(Brand.id == brand_id, Brand.owner_user_id == self.owner_user_id)
        )
        brand = result.scalar_one_or_none()
        if brand is None:
            raise NotFoundError("品牌")
        return brand

    async def _is_brand_used(self, name: str) -> bool:
        vehicle_result = await self.db.execute(
            select(Vehicle.id)
            .where(Vehicle.owner_user_id == self.owner_user_id, Vehicle.brand == name)
            .limit(1)
        )
        if vehicle_result.scalar_one_or_none() is not None:
            return True
        group_result = await self.db.execute(
            select(ColorGroup.id)
            .where(ColorGroup.owner_user_id == self.owner_user_id, ColorGroup.brand == name)
            .limit(1)
        )
        return group_result.scalar_one_or_none() is not None

    async def _rename_current_brand_references(self, old_name: str, new_name: str) -> None:
        await self.db.execute(
            sql_update(Vehicle)
            .where(Vehicle.owner_user_id == self.owner_user_id, Vehicle.brand == old_name)
            .values(brand=new_name)
        )
        await self.db.execute(
            sql_update(ColorGroup)
            .where(ColorGroup.owner_user_id == self.owner_user_id, ColorGroup.brand == old_name)
            .values(brand=new_name)
        )
        try:
            await self.db.flush()
        except IntegrityError as exc:
            raise BadRequestError("品牌改名后颜色组名称会冲突，请先调整颜色组") from exc

    @staticmethod
    def normalize_name_key(value: str) -> str:
        return " ".join(value.strip().split()).casefold()

    @staticmethod
    def _normalize_optional_text(value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.strip().split())
        return normalized or None

    @classmethod
    def _normalize_required_text(cls, value: str | None, field_label: str) -> str:
        normalized = cls._normalize_optional_text(value)
        if not normalized:
            raise BadRequestError(f"请填写{field_label}")
        if len(normalized) > 50:
            raise BadRequestError(f"{field_label}不能超过 50 个字符")
        return normalized

    @staticmethod
    def _raise_integrity_error(exc: IntegrityError) -> None:
        message = str(exc.orig).lower()
        if "uq_catalog_brands_owner_name_normalized" in message or "catalog_brands" in message:
            raise BadRequestError("品牌已存在") from exc
        raise BadRequestError("品牌数据冲突，请检查后重试") from exc

    @staticmethod
    def _serialize_brand(brand: Brand) -> BrandOut:
        return BrandOut.model_validate(brand)
