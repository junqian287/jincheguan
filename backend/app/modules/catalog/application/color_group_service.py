import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.modules.audit.application.audit_log_service import log_audit_event
from app.modules.catalog.application.brand_service import BrandService
from app.modules.catalog.contracts.color_group import ColorGroupOut, ColorGroupUpsert
from app.modules.catalog.domain.color_group import ColorGroup, ColorGroupColor
from app.modules.catalog.domain.vehicle import Vehicle
from app.modules.identity.domain.user import User
from app.shared.web.exceptions import BadRequestError, NotFoundError

COLOR_KEYWORDS = (
    "红",
    "橙",
    "黄",
    "绿",
    "青",
    "蓝",
    "紫",
    "黑",
    "白",
    "灰",
    "银",
    "金",
    "粉",
    "棕",
    "褐",
    "咖",
    "米",
    "卡其",
)


class ColorGroupService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def list_color_groups(self, brand: str | None = None) -> list[ColorGroupOut]:
        normalized_brand = self._normalize_optional_text(brand)
        stmt = (
            select(ColorGroup)
            .options(selectinload(ColorGroup.colors))
            .where(ColorGroup.owner_user_id == self.owner_user_id)
        )
        if normalized_brand:
            stmt = stmt.where(ColorGroup.brand == normalized_brand)
        result = await self.db.execute(
            stmt.order_by(ColorGroup.brand.asc(), ColorGroup.name.asc(), ColorGroup.created_at.desc())
        )
        return [self._serialize_group(item) for item in result.scalars().all()]

    async def create_color_group(self, data: ColorGroupUpsert) -> ColorGroupOut:
        brand = self._normalize_required_text(data.brand, "品牌")
        name = self._normalize_required_text(data.name, "颜色组名称")
        colors = self._normalize_colors(data.colors)
        brand = await self._brand_service().ensure_active_brand(brand)
        await self._ensure_name_unique(brand, name)

        group = ColorGroup(owner_user_id=self.owner_user_id, brand=brand, name=name)
        self.db.add(group)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            self._raise_integrity_error(exc)
        await self._replace_colors(group, colors)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            self._raise_integrity_error(exc)
        out = self._serialize_group(await self._get_or_404(group.id))
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create",
            resource_type="color_group",
            resource_id=group.id,
            resource_name=group.name,
            summary=f"创建颜色组 {group.brand}/{group.name}",
            detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
        )
        return out

    async def update_color_group(
        self, group_id: uuid.UUID, data: ColorGroupUpsert
    ) -> ColorGroupOut:
        group = await self._get_or_404(group_id)
        before = self._serialize_group(group).model_dump(mode="json")
        brand = self._normalize_required_text(data.brand, "品牌")
        name = self._normalize_required_text(data.name, "颜色组名称")
        colors = self._normalize_colors(data.colors)
        if brand != group.brand:
            await self._ensure_brand_mutable(group.id)
        brand = await self._brand_service().ensure_active_brand(brand)
        await self._ensure_name_unique(brand, name, exclude_id=group.id)

        group.brand = brand
        group.name = name
        group.updated_at = datetime.now(timezone.utc)
        await self._replace_colors(group, colors)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            self._raise_integrity_error(exc)
        out = self._serialize_group(await self._get_or_404(group.id))
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update",
            resource_type="color_group",
            resource_id=group.id,
            resource_name=group.name,
            summary=f"更新颜色组 {group.brand}/{group.name}",
            detail={
                "changes": data.model_dump(mode="json"),
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def delete_color_group(self, group_id: uuid.UUID) -> None:
        group = await self._get_or_404(group_id)
        result = await self.db.execute(
            select(Vehicle.id).where(Vehicle.color_group_id == group.id).limit(1)
        )
        if result.scalar_one_or_none() is not None:
            raise BadRequestError("该颜色组已被车型使用，请先调整车型颜色组")

        snapshot = self._serialize_group(group).model_dump(mode="json")
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="delete",
            resource_type="color_group",
            resource_id=group.id,
            resource_name=group.name,
            summary=f"删除颜色组 {group.brand}/{group.name}",
            detail={"before": snapshot},
        )
        await self.db.delete(group)
        await self.db.flush()

    async def get_allowed_colors(self, group_id: uuid.UUID, brand: str | None = None) -> set[str]:
        group = await self._get_or_404(group_id)
        normalized_brand = self._normalize_optional_text(brand)
        if normalized_brand is not None and group.brand != normalized_brand:
            raise BadRequestError("颜色组不属于当前品牌")
        return {color.name for color in group.colors}

    async def _get_or_404(self, group_id: uuid.UUID) -> ColorGroup:
        result = await self.db.execute(
            select(ColorGroup)
            .options(selectinload(ColorGroup.colors))
            .where(ColorGroup.id == group_id, ColorGroup.owner_user_id == self.owner_user_id)
        )
        group = result.scalar_one_or_none()
        if group is None:
            raise NotFoundError("颜色组")
        return group

    async def _ensure_name_unique(
        self, brand: str, name: str, exclude_id: uuid.UUID | None = None
    ) -> None:
        stmt = select(ColorGroup).where(
            ColorGroup.owner_user_id == self.owner_user_id,
            ColorGroup.brand == brand,
            ColorGroup.name == name,
        )
        if exclude_id is not None:
            stmt = stmt.where(ColorGroup.id != exclude_id)
        result = await self.db.execute(stmt)
        if result.scalar_one_or_none() is not None:
            raise BadRequestError("该品牌下颜色组名称已存在")

    async def _ensure_brand_mutable(self, group_id: uuid.UUID) -> None:
        result = await self.db.execute(
            select(Vehicle.id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                Vehicle.color_group_id == group_id,
            )
            .limit(1)
        )
        if result.scalar_one_or_none() is not None:
            raise BadRequestError("该颜色组已被车型使用，不能修改品牌")

    def _brand_service(self) -> BrandService:
        return BrandService(self.db, self.current_user)

    async def _replace_colors(self, group: ColorGroup, colors: list[str]) -> None:
        await self.db.execute(
            delete(ColorGroupColor).where(ColorGroupColor.group_id == group.id)
        )
        rows: list[ColorGroupColor] = []
        for index, color in enumerate(colors):
            row = ColorGroupColor(
                group_id=group.id,
                name=color,
                sort_order=index,
            )
            rows.append(row)
            self.db.add(row)
        set_committed_value(group, "colors", rows)

    @classmethod
    def _normalize_colors(cls, values: list[str]) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()
        for value in values:
            color = cls.normalize_color_name(value)
            if not color:
                raise BadRequestError("颜色不能为空")
            if len(color) > 50:
                raise BadRequestError("颜色名称不能超过 50 个字符")
            if not cls.is_valid_color_name(color):
                raise BadRequestError(f"“{color}”不是有效的颜色名称")
            key = color.casefold()
            if key in seen:
                raise BadRequestError(f"颜色重复：{color}")
            seen.add(key)
            normalized.append(color)
        return normalized

    @staticmethod
    def _is_single_color_name(value: str) -> bool:
        return all("\u4e00" <= char <= "\u9fff" for char in value) and any(
            keyword in value for keyword in COLOR_KEYWORDS
        )

    @classmethod
    def normalize_color_name(cls, value: str | None) -> str | None:
        color = cls._normalize_optional_text(value)
        if color is None:
            return None
        color = color.replace("／", "/")
        if "/" not in color:
            return color
        return "/".join(part.strip() for part in color.split("/"))

    @classmethod
    def is_valid_color_name(cls, value: str) -> bool:
        if not value:
            return False
        if "/" not in value:
            return cls._is_single_color_name(value)
        parts = value.split("/")
        return len(parts) >= 2 and all(part for part in parts)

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

    @staticmethod
    def _raise_integrity_error(exc: IntegrityError) -> None:
        message = str(exc.orig).lower()
        if "uq_color_groups_owner_brand_name" in message or "color_groups" in message:
            raise BadRequestError("该品牌下颜色组名称已存在") from exc
        if "uq_color_group_colors_group_name" in message or "color_group_colors" in message:
            raise BadRequestError("颜色重复") from exc
        raise BadRequestError("颜色组数据冲突，请检查后重试") from exc

    @staticmethod
    def _serialize_group(group: ColorGroup) -> ColorGroupOut:
        return ColorGroupOut(
            id=group.id,
            brand=group.brand,
            name=group.name,
            colors=[color.name for color in sorted(group.colors, key=lambda item: item.sort_order)],
            created_at=group.created_at,
            updated_at=group.updated_at,
        )
