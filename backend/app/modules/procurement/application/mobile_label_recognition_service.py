from __future__ import annotations

import json
import unicodedata
import uuid
from dataclasses import replace
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.application.company_settings_service import (
    get_effective_assistant_model_config,
)
from app.modules.catalog.application.vehicle_service import VehicleService
from app.modules.catalog.application.color_group_service import ColorGroupService
from app.modules.catalog.contracts.color_group import ColorGroupUpsert
from app.modules.catalog.contracts.vehicle import SKUCreate, VehicleCreate
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.identity.domain.user import User
from app.modules.procurement.application.mobile_label_model_client import (
    MobileLabelModelClient,
)
from app.modules.procurement.application.vin_ocr_service import normalize_frame_number_candidate
from app.modules.procurement.contracts.mobile_label_recognition import (
    MobileLabelCreateProductIn,
    MobileLabelConfidence,
    MobileLabelFields,
    MobileLabelProductMatch,
    MobileLabelRecognizeResult,
)
from app.modules.procurement.domain.stock_in import VehicleUnit
from app.shared.config.settings import settings
from app.shared.security.permissions import has_permission
from app.shared.web.exceptions import BadRequestError


CONFIDENCE_THRESHOLD = 0.85


class MobileLabelRecognitionService:
    def __init__(
        self,
        db: AsyncSession,
        current_user: User,
        client: MobileLabelModelClient | None = None,
    ) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id
        self.client = client or MobileLabelModelClient()

    @property
    def _can_view_cost(self) -> bool:
        return has_permission(self.current_user.permissions, "cost.view")

    async def recognize(
        self,
        *,
        image_bytes: bytes,
        content_type: str,
        current_batch_frame_numbers: list[str] | None = None,
    ) -> MobileLabelRecognizeResult:
        config = await get_effective_assistant_model_config(
            self.db, owner_user_id=self.owner_user_id
        )
        if config.model == settings.ASSISTANT_MAIN_AGENT_MODEL:
            config = replace(config, model=settings.MOBILE_LABEL_RECOGNITION_MODEL)
        self.client.config = config
        provider_result = await self.client.recognize(
            image_bytes=image_bytes,
            content_type=content_type,
        )

        fields = self._normalize_fields(provider_result.fields)
        fields = await self._repair_model_name_prefix_split(fields)
        fields = MobileLabelFields(
            brand=None,
            model_name=fields.model_name,
            color=fields.color,
            frame_number=fields.frame_number,
        )
        confidence = self._normalize_confidence(provider_result.confidence)
        corrections = self._normalize_string_list(provider_result.corrections)
        provider_warnings = self._normalize_string_list(provider_result.warnings)
        warnings = [*provider_warnings]

        if not any(
            [fields.brand, fields.model_name, fields.color, fields.frame_number, provider_result.raw_text]
        ):
            return MobileLabelRecognizeResult(
                provider=config.provider,
                model=config.model,
                request_id=provider_result.request_id,
                status="no_text",
                raw_text=provider_result.raw_text,
                fields=fields,
                confidence=confidence,
                corrections=corrections,
                warnings=["模型未识别到可用文字"],
            )

        matched_product, candidates = await self._match_product(fields)
        if corrections:
            warnings.append("模型做了纠错，请人工确认")
        if self._has_low_confidence(confidence):
            warnings.append("模型置信度较低，请人工确认")

        duplicate_warning = await self._duplicate_frame_warning(
            fields.frame_number,
            current_batch_frame_numbers=current_batch_frame_numbers,
        )
        if duplicate_warning:
            warnings.append(duplicate_warning)
            status = "duplicate_frame"
        elif matched_product is not None and not warnings:
            status = "matched"
        elif matched_product is not None:
            status = "needs_confirm"
        elif candidates:
            status = "needs_confirm"
        else:
            status = "needs_create"
            warnings.append("未匹配到现有车型或颜色")

        return MobileLabelRecognizeResult(
            provider=config.provider,
            model=config.model,
            request_id=provider_result.request_id,
            status=status,
            raw_text=provider_result.raw_text,
            fields=fields,
            confidence=confidence,
            corrections=corrections,
            matched_product=matched_product,
            candidates=candidates,
            warnings=_unique_strings(warnings),
        )

    async def create_product(self, data: MobileLabelCreateProductIn) -> MobileLabelProductMatch:
        color = ColorGroupService.normalize_color_name(data.color)
        if not color:
            raise BadRequestError("颜色不能为空")

        existing_vehicle = await self._find_vehicle_by_model_name(
            data.model_name,
            brand=data.brand,
        )
        if existing_vehicle is not None:
            for sku in existing_vehicle.skus:
                if sku.color == color:
                    return self._to_product_match(existing_vehicle, sku)
            out = await VehicleService(self.db, self.current_user).add_vehicle_sku_color(
                existing_vehicle.id,
                color,
            )
            sku = next((item for item in out.skus if item.color == color), None)
            if sku is None:
                raise BadRequestError("临时创建颜色失败")
            return MobileLabelProductMatch(
                vehicle_id=out.id,
                sku_id=sku.id,
                brand=out.brand,
                model_name=out.model_name,
                vehicle_category=out.vehicle_category or "",
                vehicle_type=out.vehicle_type,
                battery_spec=out.battery_spec,
                color=sku.color,
                default_unit_cost=out.cost_price if self._can_view_cost else None,
            )

        color_group_id = await self._ensure_mobile_color_group(
            brand=data.brand,
            color=color,
        )
        out = await VehicleService(self.db, self.current_user).create_vehicle(
            VehicleCreate(
                color_group_id=color_group_id,
                product_type="整车",
                brand=data.brand,
                model_name=data.model_name,
                vehicle_category=data.vehicle_category,
                vehicle_type=data.vehicle_type,
                battery_spec=data.battery_spec,
                motor_power=data.motor_power,
                cost_price=data.cost_price if self._can_view_cost else None,
                skus=[SKUCreate(color=color)],
            )
        )
        sku = next((item for item in out.skus if item.color == color), None)
        if sku is None:
            raise BadRequestError("临时创建商品失败")
        return MobileLabelProductMatch(
            vehicle_id=out.id,
            sku_id=sku.id,
            brand=out.brand,
            model_name=out.model_name,
            vehicle_category=out.vehicle_category or "",
            vehicle_type=out.vehicle_type,
            battery_spec=out.battery_spec,
            color=sku.color,
            default_unit_cost=out.cost_price if self._can_view_cost else None,
        )

    async def _match_product(
        self, fields: MobileLabelFields
    ) -> tuple[MobileLabelProductMatch | None, list[MobileLabelProductMatch]]:
        model_key = _normalize_model_name_key(fields.model_name)
        color = ColorGroupService.normalize_color_name(fields.color)
        exact_match: MobileLabelProductMatch | None = None
        if model_key and color:
            stmt = (
                select(Vehicle, VehicleSKU)
                .join(VehicleSKU, VehicleSKU.vehicle_id == Vehicle.id)
                .where(
                    Vehicle.owner_user_id == self.owner_user_id,
                    Vehicle.product_type == "整车",
                    Vehicle.model_name_normalized == model_key,
                    VehicleSKU.color == color,
                )
                .limit(2)
            )
            rows = (await self.db.execute(stmt)).all()
            if len(rows) == 1:
                exact_match = self._to_product_match(rows[0][0], rows[0][1])
            elif len(rows) > 1:
                return None, [self._to_product_match(vehicle, sku) for vehicle, sku in rows]

        if exact_match is not None:
            return exact_match, []

        if not fields.model_name:
            return None, []

        like = f"%{fields.model_name.strip()}%"
        stmt = (
            select(Vehicle, VehicleSKU)
            .join(VehicleSKU, VehicleSKU.vehicle_id == Vehicle.id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                Vehicle.product_type == "整车",
                Vehicle.model_name.ilike(like),
            )
            .limit(5)
        )
        rows = (await self.db.execute(stmt)).all()
        return None, [self._to_product_match(vehicle, sku) for vehicle, sku in rows]

    async def _repair_model_name_prefix_split(self, fields: MobileLabelFields) -> MobileLabelFields:
        brand_prefix = _normalize_optional_text(fields.brand)
        model_name = _normalize_optional_text(fields.model_name)
        color = ColorGroupService.normalize_color_name(fields.color)
        if not brand_prefix or not model_name or not color:
            return fields

        candidates = _unique_strings(
            [
                f"{brand_prefix}{model_name}",
                f"{brand_prefix} {model_name}",
            ]
        )
        for candidate in candidates:
            row = await self._find_single_product_by_model_and_color(candidate, color)
            if row is None:
                continue
            vehicle, _sku = row
            return MobileLabelFields(
                brand=None,
                model_name=vehicle.model_name,
                color=fields.color,
                frame_number=fields.frame_number,
            )
        return fields

    async def _find_single_product_by_model_and_color(
        self, model_name: str, color: str
    ) -> tuple[Vehicle, VehicleSKU] | None:
        stmt = (
            select(Vehicle, VehicleSKU)
            .join(VehicleSKU, VehicleSKU.vehicle_id == Vehicle.id)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                Vehicle.product_type == "整车",
                Vehicle.model_name_normalized == _normalize_model_name_key(model_name),
                VehicleSKU.color == color,
            )
            .limit(2)
        )
        rows = (await self.db.execute(stmt)).all()
        if len(rows) != 1:
            return None
        return rows[0][0], rows[0][1]

    async def _find_vehicle_by_model_name(self, model_name: str, *, brand: str) -> Vehicle | None:
        stmt = (
            select(Vehicle)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                Vehicle.product_type == "整车",
                Vehicle.brand == brand,
                Vehicle.model_name_normalized == _normalize_model_name_key(model_name),
            )
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def _ensure_mobile_color_group(self, *, brand: str, color: str) -> uuid.UUID:
        color_service = ColorGroupService(self.db, self.current_user)
        groups = await color_service.list_color_groups(brand=brand)
        for group in groups:
            if color in group.colors:
                return group.id
        mobile_group = next((group for group in groups if group.name == "现场录入"), None)
        if mobile_group is not None:
            updated = await color_service.update_color_group(
                mobile_group.id,
                ColorGroupUpsert(
                    brand=brand,
                    name=mobile_group.name,
                    colors=[*mobile_group.colors, color],
                ),
            )
            return updated.id
        created = await color_service.create_color_group(
            ColorGroupUpsert(brand=brand, name="现场录入", colors=[color])
        )
        return created.id

    async def _duplicate_frame_warning(
        self,
        frame_number: str | None,
        *,
        current_batch_frame_numbers: list[str] | None,
    ) -> str | None:
        if not frame_number:
            return None

        current_batch = {
            candidate
            for candidate in (
                normalize_frame_number_candidate(value)
                for value in (current_batch_frame_numbers or [])
            )
            if candidate
        }
        if frame_number in current_batch:
            return "当前批次已包含该车架号"

        stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                VehicleUnit.frame_number == frame_number,
                Vehicle.owner_user_id == self.owner_user_id,
            )
        )
        result = await self.db.execute(stmt)
        if result.scalar_one_or_none() is not None:
            return "车架号已存在，请勿重复入库"
        return None

    @staticmethod
    def _normalize_fields(payload: dict[str, Any]) -> MobileLabelFields:
        return MobileLabelFields(
            brand=_normalize_optional_text(payload.get("brand")),
            model_name=_normalize_optional_text(payload.get("model_name")),
            color=ColorGroupService.normalize_color_name(_normalize_optional_text(payload.get("color"))),
            frame_number=normalize_frame_number_candidate(_normalize_optional_text(payload.get("frame_number"))),
        )

    @staticmethod
    def _normalize_confidence(payload: dict[str, Any]) -> MobileLabelConfidence:
        return MobileLabelConfidence(
            brand=_coerce_confidence(payload.get("brand")),
            model_name=_coerce_confidence(payload.get("model_name")),
            color=_coerce_confidence(payload.get("color")),
            frame_number=_coerce_confidence(payload.get("frame_number")),
        )

    @staticmethod
    def _normalize_string_list(payload: list[Any]) -> list[str]:
        values: list[str] = []
        for item in payload:
            normalized = _normalize_optional_message(item)
            if normalized:
                values.append(normalized)
        return values

    @staticmethod
    def _has_low_confidence(confidence: MobileLabelConfidence) -> bool:
        required_values = [
            confidence.model_name,
            confidence.color,
            confidence.frame_number,
        ]
        return any(value is None or value < CONFIDENCE_THRESHOLD for value in required_values)

    def _to_product_match(self, vehicle: Vehicle, sku: VehicleSKU) -> MobileLabelProductMatch:
        return MobileLabelProductMatch(
            vehicle_id=uuid.UUID(str(vehicle.id)),
            sku_id=uuid.UUID(str(sku.id)),
            brand=vehicle.brand,
            model_name=vehicle.model_name,
            vehicle_category=vehicle.vehicle_category or "",
            vehicle_type=vehicle.vehicle_type,
            battery_spec=vehicle.battery_spec,
            color=sku.color,
            default_unit_cost=vehicle.cost_price if self._can_view_cost else None,
        )


def parse_current_batch_frame_numbers(value: str | None) -> list[str]:
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed if item is not None]


def _normalize_model_name_key(value: str | None) -> str:
    return " ".join((value or "").strip().split()).casefold()


def _normalize_optional_text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = unicodedata.normalize("NFKC", value).strip()
    return stripped or None


def _normalize_optional_message(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _coerce_confidence(value: Any) -> float | None:
    try:
        confidence = float(value)
    except (TypeError, ValueError):
        return None
    if confidence > 1:
        confidence = confidence / 100
    return max(0.0, min(1.0, confidence))


def _unique_strings(values: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        unique.append(value)
    return unique
