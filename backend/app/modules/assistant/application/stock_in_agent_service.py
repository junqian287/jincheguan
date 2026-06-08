import asyncio
import base64
import json
import logging
import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.assistant.application.memory_service import AssistantMemoryService
from app.modules.admin.application.company_settings_service import get_effective_assistant_api_key
from app.modules.assistant.contracts.stock_in_agent import (
    AssistantAutoStockInIssue,
    AssistantAutoStockInOut,
    AssistantAutoStockInRecord,
    AssistantStockInCandidate,
    AssistantStockInPrepareOut,
    AssistantStockInPreparedRow,
    AssistantVehicleCreatePrefill,
)
from app.modules.assistant.contracts.draft import (
    AssistantDraftFieldOut,
    AssistantDraftUpdateIn,
    AssistantDraftValidationErrorOut,
    AssistantEditableDraftOut,
)
from app.modules.catalog.application.color_group_service import ColorGroupService
from app.modules.catalog.application.vehicle_service import VehicleService
from app.modules.catalog.contracts.color_group import ColorGroupUpsert
from app.modules.catalog.contracts.vehicle import SKUCreate, VehicleCreate
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.identity.domain.user import User
from app.modules.procurement.application.stock_in_service import StockInService
from app.modules.procurement.contracts.stock_in import StockInOrderItemInput, StockInOrderUpsert
from app.modules.procurement.domain.stock_in import StockInOrder, StockInOrderItem, VehicleUnit
from app.modules.procurement.application.vin_ocr_service import normalize_frame_number_candidate
from app.shared.config.settings import settings
from app.shared.web.exceptions import BadRequestError, NotFoundError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class UploadedAssistantImage:
    file_name: str
    content_type: str
    image_bytes: bytes


@dataclass(frozen=True)
class VehicleLabelExtraction:
    raw_frame_number: str | None
    model_name: str | None
    color: str | None
    label_date: str | None
    confidence: float | None
    warnings: list[str]


@dataclass(frozen=True)
class MissingVehicleGroup:
    key: str
    model_name: str | None
    color: str | None


@dataclass(frozen=True)
class MissingSkuColorGroup:
    key: str
    vehicle_id: Any
    model_name: str | None
    color: str


@dataclass(frozen=True)
class VehicleInfoInput:
    brand: str | None
    model_name: str | None
    color: str | None
    vehicle_category: str | None
    vehicle_type: str | None


@dataclass(frozen=True)
class UnitCostRequirement:
    key: str
    sku_id: Any
    model_name: str
    color: str | None


class DashScopeVehicleLabelClient:
    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key

    async def extract(self, image: UploadedAssistantImage) -> VehicleLabelExtraction:
        ocr_extraction = await asyncio.to_thread(_extract_label_with_aliyun_ocr, image)
        api_key = self.api_key
        if _has_required_label_fields(ocr_extraction):
            return ocr_extraction
        if not settings.VIN_OCR_ASSIST_ENABLED or not api_key:
            return ocr_extraction

        image_url = _image_bytes_to_data_url(image.image_bytes, image.content_type)
        payload = {
            "model": settings.VIN_OCR_ASSIST_MODEL,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": image_url}},
                        {"type": "text", "text": _build_label_prompt()},
                    ],
                }
            ],
            "temperature": 0,
            "max_tokens": 700,
        }
        endpoint = settings.DASHSCOPE_BASE_URL.rstrip("/") + "/chat/completions"
        timeout = httpx.Timeout(settings.VIN_OCR_ASSIST_TIMEOUT_SECONDS)

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.post(
                    endpoint,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.warning("assistant_stock_in_label_extract_failed", exc_info=True)
            return VehicleLabelExtraction(
                raw_frame_number=ocr_extraction.raw_frame_number,
                model_name=ocr_extraction.model_name,
                color=ocr_extraction.color,
                label_date=ocr_extraction.label_date,
                confidence=ocr_extraction.confidence,
                warnings=[
                    *ocr_extraction.warnings,
                    "AI 辅助复核不可用，已使用阿里云 OCR 结果",
                ],
            )

        try:
            body = response.json()
        except ValueError:
            logger.warning("assistant_stock_in_label_extract_invalid_json", exc_info=True)
            body = {}
        content = _extract_assistant_message_content(body)
        parsed = _parse_json_object_from_text(content)
        parsed_confidence = _coerce_confidence(parsed.get("confidence"))
        return VehicleLabelExtraction(
            raw_frame_number=(
                _coerce_optional_string(parsed.get("frame_number"))
                or ocr_extraction.raw_frame_number
            ),
            model_name=_coerce_optional_string(parsed.get("model_name")) or ocr_extraction.model_name,
            color=_coerce_optional_string(parsed.get("color")) or ocr_extraction.color,
            label_date=_coerce_optional_string(parsed.get("label_date")) or ocr_extraction.label_date,
            confidence=parsed_confidence if parsed_confidence is not None else ocr_extraction.confidence,
            warnings=[*ocr_extraction.warnings, *_coerce_warning_list(parsed.get("warnings"))],
        )


class AssistantStockInAgentService:
    def __init__(
        self,
        db: AsyncSession,
        current_user: User,
        label_client: DashScopeVehicleLabelClient | None = None,
    ) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id
        self.label_client = label_client or DashScopeVehicleLabelClient()
        self.memory = AssistantMemoryService(db, current_user)

    async def has_active_stock_in_context(self, conversation_id: str | None) -> bool:
        context = await self.memory.load_task_context(conversation_id)
        return bool(
            context is not None
            and context.task_type == "stock_in"
            and context.status
            in {
                "waiting_for_vehicle_info",
                "waiting_for_supplier",
                "waiting_for_unit_cost",
                "waiting_for_confirmation",
            }
        )

    async def get_editable_stock_in_draft(self, draft_id: str) -> AssistantEditableDraftOut:
        context = await self._load_stock_in_draft_context(draft_id)
        return await self._build_editable_stock_in_draft(context)

    async def validate_editable_stock_in_draft(self, draft_id: str) -> AssistantEditableDraftOut:
        context = await self._load_stock_in_draft_context(draft_id)
        return await self._build_editable_stock_in_draft(context)

    async def update_editable_stock_in_draft(
        self,
        draft_id: str,
        payload: AssistantDraftUpdateIn,
    ) -> AssistantEditableDraftOut:
        context = await self._load_stock_in_draft_context(draft_id)
        _ensure_stock_in_draft_version(context.payload, payload.version)
        _ensure_stock_in_draft_editable(context.status)
        prepared = _load_prepared_from_context(context.payload)
        if prepared is None:
            raise NotFoundError("AI 入库草稿")

        context_payload = context.payload if isinstance(context.payload, dict) else {}
        row_unit_costs = _load_row_unit_costs_from_context(context_payload)
        updated_rows, row_unit_costs = _apply_stock_in_draft_update_to_rows(
            prepared.rows,
            payload,
            row_unit_costs=row_unit_costs,
        )
        patched_vehicle_inputs = _collect_vehicle_inputs_from_prepared_rows(
            updated_rows,
            existing=_load_vehicle_inputs_from_context(context_payload),
        )
        supplier_name = (
            _normalize_optional_text(payload.supplier_name)
            if payload.supplier_name is not None
            else prepared.draft_payload.supplier_name
        )
        warehouse_name = (
            _normalize_optional_text(payload.warehouse_name)
            if payload.warehouse_name is not None
            else prepared.draft_payload.warehouse_name
        )
        rebuilt = await self._prepare_from_existing_rows(
            rows=updated_rows,
            supplier_name=supplier_name,
            warehouse_name=warehouse_name,
        )

        unit_costs = _load_unit_costs_from_context(context_payload)
        unit_costs = _merge_stock_in_draft_unit_costs(
            rows=rebuilt.rows,
            unit_costs=unit_costs,
            row_unit_costs=row_unit_costs,
        )
        vehicle_inputs = _collect_vehicle_inputs_from_prepared_rows(
            rebuilt.rows,
            existing=patched_vehicle_inputs,
        )
        validation_errors = _validate_editable_stock_in_draft(
            prepared=rebuilt,
            unit_costs=unit_costs,
            row_unit_costs=row_unit_costs,
            vehicle_inputs=vehicle_inputs,
        )
        status = _stock_in_draft_status_from_validation(validation_errors)
        confirmation_message = _format_editable_stock_in_confirmation_message(
            prepared=rebuilt,
            unit_costs=unit_costs,
            row_unit_costs=row_unit_costs,
            validation_errors=validation_errors,
        )
        await self.memory.save_stock_in_context(
            conversation_id=draft_id,
            status=status,
            prepared=rebuilt,
            extra_payload={
                "tool_name": "stock_in_auto",
                "arguments": {"mode": "auto_stock_in"},
                "vehicle_inputs": _dump_vehicle_inputs(vehicle_inputs),
                "unit_costs": {key: str(value) for key, value in unit_costs.items()},
                "row_unit_costs": {key: str(value) for key, value in row_unit_costs.items()},
                "message": _format_stock_in_draft_context_message(
                    prepared=rebuilt,
                    row_unit_costs=row_unit_costs,
                    vehicle_inputs=vehicle_inputs,
                ),
                "confirmation_message": confirmation_message,
                "validation_errors": [
                    error.model_dump(mode="json") for error in validation_errors
                ],
            },
        )
        await self.db.flush()
        updated_context = await self._load_stock_in_draft_context(draft_id)
        return await self._build_editable_stock_in_draft(updated_context)

    async def confirm_editable_stock_in_draft(
        self,
        draft_id: str,
        *,
        version: str | None = None,
    ) -> tuple[AssistantAutoStockInOut, AssistantStockInPrepareOut]:
        context = await self._load_stock_in_draft_context(draft_id)
        if version is not None:
            _ensure_stock_in_draft_version(context.payload, version)
        _ensure_stock_in_draft_editable(context.status)
        draft = await self._build_editable_stock_in_draft(context)
        if draft.validation_errors:
            first_error = draft.validation_errors[0]
            raise BadRequestError(f"请先修正草稿：{first_error.message}")
        return await self.auto_stock_in(
            images=[],
            message="确认",
            supplier_name=None,
            warehouse_name=None,
            conversation_id=draft_id,
        )

    async def cancel_editable_stock_in_draft(
        self,
        draft_id: str,
        *,
        version: str | None = None,
    ) -> AssistantEditableDraftOut:
        context = await self._load_stock_in_draft_context(draft_id)
        if version is not None:
            _ensure_stock_in_draft_version(context.payload, version)
        _ensure_stock_in_draft_editable(context.status)
        payload = dict(context.payload) if isinstance(context.payload, dict) else {}
        try:
            payload["draft_version"] = int(payload.get("draft_version") or 0) + 1
        except Exception:
            payload["draft_version"] = 1
        payload["cancelled_by_user_id"] = str(self.current_user.id)
        await self.memory.save_task_context(
            conversation_id=draft_id,
            task_type="stock_in",
            status="cancelled",
            payload=payload,
            ttl_hours=1,
        )
        await self.db.flush()
        cancelled_context = await self._load_stock_in_draft_context(draft_id)
        return await self._build_editable_stock_in_draft(cancelled_context)

    async def _load_stock_in_draft_context(self, draft_id: str):
        context = await self.memory.load_task_context(draft_id)
        if context is None or context.task_type != "stock_in":
            raise NotFoundError("AI 草稿")
        return context

    async def _build_editable_stock_in_draft(self, context: Any) -> AssistantEditableDraftOut:
        payload = context.payload if isinstance(context.payload, dict) else {}
        prepared = _load_prepared_from_context(payload)
        if prepared is None:
            raise NotFoundError("AI 入库草稿")
        unit_costs = _load_unit_costs_from_context(payload)
        row_unit_costs = _load_row_unit_costs_from_context(payload)
        vehicle_inputs = _collect_vehicle_inputs_from_prepared_rows(
            prepared.rows,
            existing=_load_vehicle_inputs_from_context(payload),
        )
        validation_errors = _validate_editable_stock_in_draft(
            prepared=prepared,
            unit_costs=unit_costs,
            row_unit_costs=row_unit_costs,
            vehicle_inputs=vehicle_inputs,
        )
        return AssistantEditableDraftOut(
            draft_id=context.conversation_id,
            action_id=context.conversation_id,
            action_type=str(payload.get("action_type") or "stock_in_auto"),
            company_id=str(payload.get("company_id") or self.current_user.company_id),
            owner_user_id=str(payload.get("owner_user_id") or self.owner_user_id),
            created_by_user_id=payload.get("created_by_user_id"),
            status=_normalize_stock_in_draft_status(context.status),
            version=_stock_in_draft_version(payload),
            editable_fields=_stock_in_editable_fields(),
            validation_errors=validation_errors,
            display_summary=_format_editable_stock_in_summary(prepared, validation_errors),
            submit_payload=_build_stock_in_draft_submit_payload(
                prepared=prepared,
                unit_costs=unit_costs,
                row_unit_costs=row_unit_costs,
                vehicle_inputs=vehicle_inputs,
            ),
            stock_in=prepared,
        )

    async def prepare_stock_in(
        self,
        *,
        images: list[UploadedAssistantImage],
        supplier_name: str | None,
        warehouse_name: str | None,
    ) -> AssistantStockInPrepareOut:
        if not images:
            raise BadRequestError("请至少上传一张车辆标签图片")

        await self._configure_label_client()
        rows: list[AssistantStockInPreparedRow] = []
        seen_frame_numbers: set[str] = set()
        vehicles = await self._load_vehicle_catalog()

        for image in images:
            try:
                extraction = await self.label_client.extract(image)
            except BadRequestError as exc:
                rows.append(
                    AssistantStockInPreparedRow(
                        file_name=image.file_name,
                        status="extraction_failed",
                        warnings=[str(exc)],
                    )
                )
                continue
            except Exception:
                logger.warning("assistant_stock_in_unexpected_extract_failed", exc_info=True)
                rows.append(
                    AssistantStockInPreparedRow(
                        file_name=image.file_name,
                        status="extraction_failed",
                        warnings=["图片识别失败，请人工确认或重拍"],
                    )
                )
                continue

            row = await self._build_prepared_row(
                image=image,
                extraction=extraction,
                vehicles=vehicles,
                seen_frame_numbers=seen_frame_numbers,
            )
            if row.frame_number:
                seen_frame_numbers.add(row.frame_number)
            rows.append(row)

        return await self._build_prepare_out(
            rows=rows,
            supplier_name=supplier_name,
            warehouse_name=warehouse_name,
        )

    async def auto_stock_in(
        self,
        *,
        images: list[UploadedAssistantImage],
        message: str | None,
        supplier_name: str | None,
        warehouse_name: str | None,
        conversation_id: str | None = None,
    ) -> tuple[AssistantAutoStockInOut, AssistantStockInPrepareOut]:
        normalized_message = (message or "").strip()
        context = await self.memory.load_task_context(conversation_id)
        context_payload = context.payload if context is not None and isinstance(context.payload, dict) else {}
        context_prepared = _load_prepared_from_context(context_payload)
        saved_unit_costs = _load_unit_costs_from_context(context_payload)
        is_waiting_for_confirmation = bool(
            context is not None
            and context.task_type == "stock_in"
            and context.status == "waiting_for_confirmation"
            and context_prepared is not None
        )
        is_confirming_saved_stock_in = bool(
            is_waiting_for_confirmation
            and not images
            and _looks_like_stock_in_confirmation(normalized_message)
        )
        if is_waiting_for_confirmation and not images and not is_confirming_saved_stock_in:
            prepared = await self._prepare_from_existing_rows(
                rows=context_prepared.rows,
                supplier_name=context_prepared.draft_payload.supplier_name,
                warehouse_name=context_prepared.draft_payload.warehouse_name,
            )
            records = _build_pending_auto_records(
                _collect_auto_confirmable_rows(prepared.rows),
                saved_unit_costs,
            )
            issues = _build_auto_issues(prepared.rows)
            confirmation_message = str(
                context_payload.get("confirmation_message")
                or _format_confirmation_message(
                    supplier_name=_normalize_optional_text(prepared.draft_payload.supplier_name) or "未填写",
                    warehouse_name=_normalize_optional_text(prepared.draft_payload.warehouse_name) or "主仓库",
                    records=records,
                    issues=issues,
                )
            )
            return (
                AssistantAutoStockInOut(
                    status="waiting_for_confirmation",
                    message=confirmation_message,
                    records=records,
                    issues=issues,
                ),
                prepared,
            )
        if images:
            prepared = await self.prepare_stock_in(
                images=images,
                supplier_name=supplier_name,
                warehouse_name=warehouse_name,
            )
        elif context_prepared is not None and context is not None and context.task_type == "stock_in":
            prepared = await self._prepare_from_existing_rows(
                rows=context_prepared.rows,
                supplier_name=supplier_name or context_prepared.draft_payload.supplier_name,
                warehouse_name=warehouse_name or context_prepared.draft_payload.warehouse_name,
            )
        else:
            empty_prepared = await self._build_prepare_out(
                rows=[],
                supplier_name=supplier_name,
                warehouse_name=warehouse_name,
            )
            return (
                AssistantAutoStockInOut(
                    status="waiting_for_vehicle_info",
                    message="请先上传车辆标签图片，我才能继续处理入库。",
                ),
                empty_prepared,
            )

        missing_vehicle_groups = _collect_missing_vehicle_groups(prepared.rows)
        if missing_vehicle_groups:
            vehicle_inputs = (
                _load_vehicle_inputs_from_context(context_payload)
                if is_confirming_saved_stock_in
                else _parse_vehicle_info_inputs(normalized_message, missing_vehicle_groups)
            )
            prepared, vehicle_inputs = await self._apply_vehicle_info_inputs_to_prepared(
                prepared=prepared,
                vehicle_inputs=vehicle_inputs,
            )
            missing_vehicle_groups = _collect_missing_vehicle_groups(prepared.rows)
            if missing_vehicle_groups and not is_confirming_saved_stock_in:
                vehicle_inputs = {
                    **vehicle_inputs,
                    **_parse_vehicle_info_inputs(normalized_message, missing_vehicle_groups),
                }
            incomplete_groups = [
                group
                for group in missing_vehicle_groups
                if _missing_vehicle_input_fields(group, vehicle_inputs.get(group.key))
            ]
            if incomplete_groups:
                await self.memory.save_stock_in_context(
                    conversation_id=conversation_id,
                    status="waiting_for_vehicle_info",
                    prepared=prepared,
                )
                return (
                    AssistantAutoStockInOut(
                        status="waiting_for_vehicle_info",
                        message=_format_vehicle_info_question(incomplete_groups, vehicle_inputs),
                        issues=_build_auto_issues(prepared.rows),
                    ),
                    prepared,
                )

            if not is_confirming_saved_stock_in:
                confirmation_message = _format_catalog_confirmation_message(
                    vehicle_groups=missing_vehicle_groups,
                    vehicle_inputs=vehicle_inputs,
                    sku_color_groups=[],
                    prepared=prepared,
                )
                await self.memory.save_stock_in_context(
                    conversation_id=conversation_id,
                    status="waiting_for_confirmation",
                    prepared=prepared,
                    extra_payload={
                        "tool_name": "stock_in_auto",
                        "arguments": {"mode": "auto_stock_in"},
                        "vehicle_inputs": _dump_vehicle_inputs(vehicle_inputs),
                        "message": normalized_message,
                        "confirmation_message": confirmation_message,
                    },
                )
                return (
                    AssistantAutoStockInOut(
                        status="waiting_for_confirmation",
                        message=confirmation_message,
                        issues=_build_auto_issues(prepared.rows),
                    ),
                    prepared,
                )

            await self._create_missing_vehicles(missing_vehicle_groups, vehicle_inputs)
            prepared = await self._prepare_from_existing_rows(
                rows=prepared.rows,
                supplier_name=supplier_name or prepared.draft_payload.supplier_name,
                warehouse_name=warehouse_name or prepared.draft_payload.warehouse_name,
            )

        missing_sku_color_groups = _collect_missing_sku_color_groups(prepared.rows)
        if missing_sku_color_groups:
            if not is_confirming_saved_stock_in:
                confirmation_message = _format_catalog_confirmation_message(
                    vehicle_groups=[],
                    vehicle_inputs={},
                    sku_color_groups=missing_sku_color_groups,
                    prepared=prepared,
                )
                await self.memory.save_stock_in_context(
                    conversation_id=conversation_id,
                    status="waiting_for_confirmation",
                    prepared=prepared,
                    extra_payload={
                        "tool_name": "stock_in_auto",
                        "arguments": {"mode": "auto_stock_in"},
                        "message": normalized_message,
                        "confirmation_message": confirmation_message,
                    },
                )
                return (
                    AssistantAutoStockInOut(
                        status="waiting_for_confirmation",
                        message=confirmation_message,
                        issues=_build_auto_issues(prepared.rows),
                    ),
                    prepared,
                )

            added_color_count = await self._create_missing_sku_colors(missing_sku_color_groups)
            if added_color_count:
                prepared = await self._prepare_from_existing_rows(
                    rows=prepared.rows,
                    supplier_name=supplier_name or prepared.draft_payload.supplier_name,
                    warehouse_name=warehouse_name or prepared.draft_payload.warehouse_name,
                )

        confirmable_rows = _collect_auto_confirmable_rows(prepared.rows)
        if not confirmable_rows:
            issues = _build_auto_issues(prepared.rows)
            return (
                AssistantAutoStockInOut(
                    status="failed",
                    message=_format_failed_message(issues),
                    issues=issues,
                ),
                prepared,
            )

        supplier = _normalize_optional_text(prepared.draft_payload.supplier_name)
        if not supplier:
            await self.memory.save_stock_in_context(
                conversation_id=conversation_id,
                status="waiting_for_supplier",
                prepared=prepared,
            )
            return (
                AssistantAutoStockInOut(
                    status="waiting_for_supplier",
                    message="没有找到这批车的默认供应商。请回复供应商名称，例如：供应商是金彭厂家。",
                    issues=_build_auto_issues(prepared.rows),
                ),
                prepared,
            )

        unit_cost_requirements = _collect_unit_cost_requirements(confirmable_rows)
        cost_source_message = (
            str(context_payload.get("message") or "")
            if is_confirming_saved_stock_in and context_payload.get("message")
            else normalized_message
        )
        parsed_unit_costs = _parse_unit_costs(cost_source_message, unit_cost_requirements)
        unit_costs = {**saved_unit_costs, **parsed_unit_costs}
        unit_cost_hints = await self._load_unit_cost_hints(unit_cost_requirements)
        missing_costs = [
            requirement
            for requirement in unit_cost_requirements
            if requirement.key not in unit_costs
        ]
        if missing_costs:
            await self.memory.save_stock_in_context(
                conversation_id=conversation_id,
                status="waiting_for_unit_cost",
                prepared=prepared,
            )
            return (
                AssistantAutoStockInOut(
                    status="waiting_for_unit_cost",
                    message=_format_unit_cost_question(missing_costs, unit_cost_hints),
                    issues=_build_auto_issues(prepared.rows),
                ),
                prepared,
            )

        if not is_confirming_saved_stock_in:
            records = _build_pending_auto_records(confirmable_rows, unit_costs)
            issues = _build_auto_issues(prepared.rows)
            confirmation_message = _format_confirmation_message(
                supplier_name=supplier,
                warehouse_name=_normalize_optional_text(prepared.draft_payload.warehouse_name) or "主仓库",
                records=records,
                issues=issues,
            )
            await self.memory.save_stock_in_context(
                conversation_id=conversation_id,
                status="waiting_for_confirmation",
                prepared=prepared,
                extra_payload={
                    "tool_name": "stock_in_auto",
                    "arguments": {"mode": "auto_stock_in"},
                    "unit_costs": {key: str(value) for key, value in unit_costs.items()},
                    "message": normalized_message,
                    "confirmation_message": confirmation_message,
                },
            )
            return (
                AssistantAutoStockInOut(
                    status="waiting_for_confirmation",
                    message=confirmation_message,
                    records=records,
                    issues=issues,
                ),
                prepared,
            )

        payload = _build_auto_stock_in_payload(
            rows=confirmable_rows,
            supplier_name=supplier,
            warehouse_name=_normalize_optional_text(prepared.draft_payload.warehouse_name) or "主仓库",
            unit_costs=unit_costs,
        )
        try:
            order = await StockInService(self.db, self.current_user).create_draft(payload)
        except BadRequestError as exc:
            issues = _build_auto_issues(prepared.rows)
            issues.append(
                AssistantAutoStockInIssue(
                    file_name="入库草稿",
                    reason=str(exc),
                )
            )
            return (
                AssistantAutoStockInOut(
                    status="failed",
                    message=_format_failed_message(issues),
                    issues=issues,
                ),
                prepared,
            )

        records = _build_auto_records(order)
        issues = _build_auto_issues(prepared.rows)
        await self.memory.finish_stock_in_context(
            conversation_id=conversation_id,
            status="draft_created",
            summary={
                "order_id": str(order.id),
                "order_no": order.order_no,
                "record_count": len(records),
                "issue_count": len(issues),
            },
        )
        return (
            AssistantAutoStockInOut(
                status="draft_created",
                message=_format_draft_created_message(
                    order_no=order.order_no,
                    records=records,
                    issues=issues,
                ),
                order_id=order.id,
                order_no=order.order_no,
                records=records,
                issues=issues,
            ),
            prepared,
        )

    async def _build_prepare_out(
        self,
        *,
        rows: list[AssistantStockInPreparedRow],
        supplier_name: str | None,
        warehouse_name: str | None,
    ) -> AssistantStockInPrepareOut:
        normalized_supplier_name = _normalize_optional_text(supplier_name)
        if not normalized_supplier_name:
            normalized_supplier_name = await self._infer_default_supplier_name(rows)
        normalized_warehouse_name = (
            _normalize_optional_text(warehouse_name)
            or await self._infer_default_warehouse_name()
            or "主仓库"
        )

        draft_payload = _build_stock_in_payload(
            rows=rows,
            supplier_name=normalized_supplier_name,
            warehouse_name=normalized_warehouse_name,
        )
        matched_count = len([row for row in rows if _row_can_build_payload(row)])
        issue_count = len(rows) - matched_count
        can_create_draft = bool(draft_payload.items)
        can_confirm = can_create_draft and issue_count == 0 and bool(normalized_supplier_name)
        message = (
            f"已识别 {len(rows)} 张图片，{matched_count} 条可生成入库明细。"
            if rows
            else "没有可识别的图片。"
        )
        if issue_count:
            message += f" 还有 {issue_count} 条需要处理。"

        return AssistantStockInPrepareOut(
            message=message,
            rows=rows,
            draft_payload=draft_payload,
            matched_count=matched_count,
            issue_count=issue_count,
            can_create_draft=can_create_draft,
            can_confirm=can_confirm,
        )

    async def _prepare_from_existing_rows(
        self,
        *,
        rows: list[AssistantStockInPreparedRow],
        supplier_name: str | None,
        warehouse_name: str | None,
    ) -> AssistantStockInPrepareOut:
        rebuilt_rows: list[AssistantStockInPreparedRow] = []
        seen_frame_numbers: set[str] = set()
        vehicles = await self._load_vehicle_catalog()
        for row in rows:
            if row.status == "extraction_failed":
                rebuilt_rows.append(row)
                continue
            extraction = VehicleLabelExtraction(
                raw_frame_number=row.raw_frame_number or row.frame_number,
                model_name=row.model_name or row.system_model_name,
                color=row.color or row.system_color,
                label_date=row.label_date,
                confidence=row.confidence,
                warnings=[],
            )
            rebuilt = await self._build_prepared_row(
                image=UploadedAssistantImage(
                    file_name=row.file_name,
                    content_type="image/jpeg",
                    image_bytes=b"",
                ),
                extraction=extraction,
                vehicles=vehicles,
                seen_frame_numbers=seen_frame_numbers,
            )
            if rebuilt.frame_number:
                seen_frame_numbers.add(rebuilt.frame_number)
            rebuilt_rows.append(rebuilt)

        return await self._build_prepare_out(
            rows=rebuilt_rows,
            supplier_name=supplier_name,
            warehouse_name=warehouse_name,
        )

    async def _apply_vehicle_info_inputs_to_prepared(
        self,
        *,
        prepared: AssistantStockInPrepareOut,
        vehicle_inputs: dict[str, VehicleInfoInput],
    ) -> tuple[AssistantStockInPrepareOut, dict[str, VehicleInfoInput]]:
        rows, remapped_inputs, changed = _apply_vehicle_info_inputs_to_rows(prepared.rows, vehicle_inputs)
        if not changed:
            return prepared, vehicle_inputs
        rebuilt = await self._prepare_from_existing_rows(
            rows=rows,
            supplier_name=prepared.draft_payload.supplier_name,
            warehouse_name=prepared.draft_payload.warehouse_name,
        )
        return rebuilt, {**vehicle_inputs, **remapped_inputs}

    async def _configure_label_client(self) -> None:
        api_key = await get_effective_assistant_api_key(self.db, owner_user_id=self.owner_user_id)
        setattr(self.label_client, "api_key", api_key)

    async def _build_prepared_row(
        self,
        *,
        image: UploadedAssistantImage,
        extraction: VehicleLabelExtraction,
        vehicles: list[Vehicle],
        seen_frame_numbers: set[str],
    ) -> AssistantStockInPreparedRow:
        frame_number = normalize_frame_number_candidate(extraction.raw_frame_number)
        warnings = list(extraction.warnings)
        frame_warnings = _build_frame_warnings(frame_number)

        vehicle_match = _match_vehicle(vehicles, extraction.model_name)
        if vehicle_match.status != "matched" or vehicle_match.vehicle is None:
            return AssistantStockInPreparedRow(
                file_name=image.file_name,
                status=vehicle_match.status,
                raw_frame_number=extraction.raw_frame_number,
                frame_number=frame_number,
                model_name=extraction.model_name,
                color=extraction.color,
                label_date=extraction.label_date,
                confidence=extraction.confidence,
                warnings=[*warnings, *frame_warnings, vehicle_match.warning],
                candidates=[_build_candidate(vehicle) for vehicle in vehicle_match.candidates],
                create_vehicle_prefill=_build_create_vehicle_prefill(extraction),
            )

        sku_match = _match_sku(vehicle_match.vehicle, extraction.color)
        if sku_match.sku is None:
            status = "invalid_frame" if frame_warnings else "color_not_found"
            return AssistantStockInPreparedRow(
                file_name=image.file_name,
                status=status,
                raw_frame_number=extraction.raw_frame_number,
                frame_number=frame_number,
                model_name=extraction.model_name,
                color=extraction.color,
                label_date=extraction.label_date,
                confidence=extraction.confidence,
                vehicle_id=vehicle_match.vehicle.id,
                brand=vehicle_match.vehicle.brand,
                vehicle_category=vehicle_match.vehicle.vehicle_category,
                system_model_name=vehicle_match.vehicle.model_name,
                warnings=[*warnings, *frame_warnings, sku_match.warning],
                candidates=[_build_candidate(vehicle_match.vehicle)],
                create_vehicle_prefill=_build_create_vehicle_prefill(extraction),
            )

        if not frame_number:
            return AssistantStockInPreparedRow(
                file_name=image.file_name,
                status="invalid_frame",
                raw_frame_number=extraction.raw_frame_number,
                model_name=extraction.model_name,
                color=extraction.color,
                label_date=extraction.label_date,
                confidence=extraction.confidence,
                vehicle_id=vehicle_match.vehicle.id,
                sku_id=sku_match.sku.id,
                brand=vehicle_match.vehicle.brand,
                vehicle_category=vehicle_match.vehicle.vehicle_category,
                system_model_name=vehicle_match.vehicle.model_name,
                system_color=sku_match.sku.color,
                unit_cost=vehicle_match.vehicle.cost_price,
                warnings=[*warnings, *frame_warnings],
                create_vehicle_prefill=_build_create_vehicle_prefill(extraction),
            )
        if len(frame_number) not in {15, 17}:
            return AssistantStockInPreparedRow(
                file_name=image.file_name,
                status="invalid_frame",
                raw_frame_number=extraction.raw_frame_number,
                frame_number=frame_number,
                model_name=extraction.model_name,
                color=extraction.color,
                label_date=extraction.label_date,
                confidence=extraction.confidence,
                vehicle_id=vehicle_match.vehicle.id,
                sku_id=sku_match.sku.id,
                brand=vehicle_match.vehicle.brand,
                vehicle_category=vehicle_match.vehicle.vehicle_category,
                system_model_name=vehicle_match.vehicle.model_name,
                system_color=sku_match.sku.color,
                unit_cost=vehicle_match.vehicle.cost_price,
                warnings=[*warnings, *frame_warnings],
                create_vehicle_prefill=_build_create_vehicle_prefill(extraction),
            )

        category_frame_warning = _build_category_frame_warning(
            frame_number=frame_number,
            vehicle_category=vehicle_match.vehicle.vehicle_category,
        )
        if category_frame_warning:
            return AssistantStockInPreparedRow(
                file_name=image.file_name,
                status="invalid_frame",
                raw_frame_number=extraction.raw_frame_number,
                frame_number=frame_number,
                model_name=extraction.model_name,
                color=extraction.color,
                label_date=extraction.label_date,
                confidence=extraction.confidence,
                vehicle_id=vehicle_match.vehicle.id,
                sku_id=sku_match.sku.id,
                brand=vehicle_match.vehicle.brand,
                vehicle_category=vehicle_match.vehicle.vehicle_category,
                system_model_name=vehicle_match.vehicle.model_name,
                system_color=sku_match.sku.color,
                unit_cost=vehicle_match.vehicle.cost_price,
                warnings=[*warnings, category_frame_warning],
                create_vehicle_prefill=_build_create_vehicle_prefill(extraction),
            )
        if frame_number in seen_frame_numbers:
            return AssistantStockInPreparedRow(
                file_name=image.file_name,
                status="duplicate_frame",
                raw_frame_number=extraction.raw_frame_number,
                frame_number=frame_number,
                model_name=extraction.model_name,
                color=extraction.color,
                label_date=extraction.label_date,
                confidence=extraction.confidence,
                vehicle_id=vehicle_match.vehicle.id,
                sku_id=sku_match.sku.id,
                brand=vehicle_match.vehicle.brand,
                vehicle_category=vehicle_match.vehicle.vehicle_category,
                system_model_name=vehicle_match.vehicle.model_name,
                system_color=sku_match.sku.color,
                unit_cost=vehicle_match.vehicle.cost_price,
                warnings=[*warnings, "本次上传中车架号重复"],
                create_vehicle_prefill=_build_create_vehicle_prefill(extraction),
            )

        duplicate_order_no = await self._find_duplicate_order_no(frame_number)
        if duplicate_order_no is not None:
            return AssistantStockInPreparedRow(
                file_name=image.file_name,
                status="duplicate_frame",
                raw_frame_number=extraction.raw_frame_number,
                frame_number=frame_number,
                model_name=extraction.model_name,
                color=extraction.color,
                label_date=extraction.label_date,
                confidence=extraction.confidence,
                vehicle_id=vehicle_match.vehicle.id,
                sku_id=sku_match.sku.id,
                brand=vehicle_match.vehicle.brand,
                vehicle_category=vehicle_match.vehicle.vehicle_category,
                system_model_name=vehicle_match.vehicle.model_name,
                system_color=sku_match.sku.color,
                unit_cost=vehicle_match.vehicle.cost_price,
                duplicate_order_no=duplicate_order_no,
                warnings=[*warnings, "车架号已存在，不能重复入库"],
                create_vehicle_prefill=_build_create_vehicle_prefill(extraction),
            )

        status = "matched"
        if extraction.confidence is not None and extraction.confidence < 80:
            status = "needs_review"
            warnings.append("图片识别置信度较低，请人工确认")

        return AssistantStockInPreparedRow(
            file_name=image.file_name,
            status=status,
            raw_frame_number=extraction.raw_frame_number,
            frame_number=frame_number,
            model_name=extraction.model_name,
            color=extraction.color,
            label_date=extraction.label_date,
            confidence=extraction.confidence,
            vehicle_id=vehicle_match.vehicle.id,
            sku_id=sku_match.sku.id,
            brand=vehicle_match.vehicle.brand,
            vehicle_category=vehicle_match.vehicle.vehicle_category,
            system_model_name=vehicle_match.vehicle.model_name,
            system_color=sku_match.sku.color,
            unit_cost=vehicle_match.vehicle.cost_price,
            warnings=warnings,
        )

    async def _load_vehicle_catalog(self) -> list[Vehicle]:
        result = await self.db.execute(
            select(Vehicle)
            .where(
                Vehicle.owner_user_id == self.owner_user_id,
                Vehicle.product_type == "整车",
                Vehicle.status == "在售",
            )
            .options(selectinload(Vehicle.skus))
            .order_by(Vehicle.model_name.asc())
        )
        return list(result.scalars().all())

    async def _find_duplicate_order_no(self, frame_number: str) -> str | None:
        stmt = (
            select(VehicleUnit, Vehicle.owner_user_id)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(VehicleUnit.frame_number == frame_number)
        )
        result = await self.db.execute(stmt)
        row = result.first()
        if row is None:
            return None
        unit, owner_user_id = row
        if owner_user_id == self.owner_user_id:
            return unit.order_no
        return ""

    async def _infer_default_supplier_name(self, rows: list[AssistantStockInPreparedRow]) -> str | None:
        sku_ids = [row.sku_id for row in rows if row.sku_id]
        vehicle_ids = [row.vehicle_id for row in rows if row.vehicle_id]

        if sku_ids:
            memory_by_sku = await self.memory.get_memories(
                "supplier_by_sku",
                [str(sku_id) for sku_id in sku_ids],
            )
            memory_suppliers = {
                _normalize_optional_text(value.get("supplier_name"))
                for value in memory_by_sku.values()
            }
            memory_suppliers.discard(None)
            if len(memory_suppliers) == 1:
                return next(iter(memory_suppliers))
            if len(memory_suppliers) > 1:
                return None

        if not vehicle_ids:
            return None

        result = await self.db.execute(
            select(StockInOrderItem.vehicle_id, StockInOrder.supplier_name)
            .join(StockInOrder, StockInOrder.id == StockInOrderItem.order_id)
            .where(
                StockInOrder.owner_user_id == self.owner_user_id,
                StockInOrder.status == "已入库",
                StockInOrder.supplier_name.is_not(None),
                StockInOrder.supplier_name != "",
                StockInOrderItem.vehicle_id.in_(vehicle_ids),
            )
            .order_by(StockInOrder.inbound_at.desc(), StockInOrder.created_at.desc())
        )
        latest_supplier_by_vehicle: dict[Any, str] = {}
        for vehicle_id, supplier_name in result.all():
            if vehicle_id in latest_supplier_by_vehicle or not supplier_name:
                continue
            latest_supplier_by_vehicle[vehicle_id] = supplier_name.strip()

        suppliers = {supplier for supplier in latest_supplier_by_vehicle.values() if supplier}
        if len(suppliers) == 1:
            return next(iter(suppliers))
        return None

    async def _infer_default_warehouse_name(self) -> str | None:
        memory = await self.memory.get_memory("default_warehouse", "stock_in")
        if not memory:
            return None
        warehouse_name = memory.get("warehouse_name")
        return warehouse_name.strip() if isinstance(warehouse_name, str) and warehouse_name.strip() else None

    async def _load_unit_cost_hints(
        self,
        requirements: list[UnitCostRequirement],
    ) -> dict[str, Decimal]:
        memories = await self.memory.get_memories(
            "last_unit_cost_by_sku",
            [str(requirement.sku_id) for requirement in requirements],
        )
        hints: dict[str, Decimal] = {}
        for requirement in requirements:
            memory = memories.get(str(requirement.sku_id))
            if not memory:
                continue
            value = memory.get("unit_cost")
            try:
                hints[requirement.key] = Decimal(str(value))
            except Exception:
                continue
        return hints

    async def _remember_successful_stock_in(
        self,
        *,
        order: Any,
        supplier_name: str,
        unit_costs: dict[str, Decimal],
    ) -> None:
        if order.warehouse_name:
            await self.memory.upsert_memory(
                memory_type="default_warehouse",
                memory_key="stock_in",
                value={
                    "warehouse_name": order.warehouse_name,
                    "source_order_no": order.order_no,
                },
                source="stock_in_auto",
                confidence="high",
            )
        for item in order.items:
            sku_key = str(item.sku_id)
            await self.memory.upsert_memory(
                memory_type="supplier_by_sku",
                memory_key=sku_key,
                value={
                    "supplier_name": supplier_name,
                    "model_name": item.vehicle_name,
                    "color": item.sku_color,
                    "source_order_no": order.order_no,
                },
                source="stock_in_auto",
                confidence="high",
            )
            await self.memory.upsert_memory(
                memory_type="last_unit_cost_by_sku",
                memory_key=sku_key,
                value={
                    "unit_cost": str(unit_costs.get(sku_key, item.unit_cost)),
                    "model_name": item.vehicle_name,
                    "color": item.sku_color,
                    "source_order_no": order.order_no,
                },
                source="stock_in_auto",
                confidence="high",
            )

    async def _create_missing_vehicles(
        self,
        groups: list[MissingVehicleGroup],
        vehicle_inputs: dict[str, VehicleInfoInput],
    ) -> None:
        vehicle_service = VehicleService(self.db, self.current_user)
        color_service = ColorGroupService(self.db, self.current_user)
        for group in groups:
            vehicle_input = vehicle_inputs[group.key]
            brand = vehicle_input.brand or ""
            model_name = vehicle_input.model_name or group.model_name or ""
            color = vehicle_input.color or group.color or ""
            vehicle_category = vehicle_input.vehicle_category or ""
            vehicle_type = vehicle_input.vehicle_type if vehicle_category == "三轮车" else None
            color_group_id = await _ensure_ai_color_group(
                color_service=color_service,
                brand=brand,
                color=color,
            )
            await vehicle_service.create_vehicle(
                VehicleCreate(
                    color_group_id=color_group_id,
                    product_type="整车",
                    brand=brand,
                    model_name=model_name,
                    compatible_model=None,
                    vehicle_category=vehicle_category,
                    vehicle_type=vehicle_type,
                    motor_power=None,
                    battery_spec=None,
                    cost_price=None,
                    sale_price=None,
                    wholesale_price=None,
                    image_url=None,
                    status="在售",
                    skus=[SKUCreate(color=color)],
                )
            )

    async def _create_missing_sku_colors(self, groups: list[MissingSkuColorGroup]) -> int:
        vehicle_service = VehicleService(self.db, self.current_user)
        created_count = 0
        for group in groups:
            try:
                await vehicle_service.add_vehicle_sku_color(group.vehicle_id, group.color)
            except BadRequestError:
                logger.info(
                    "assistant_stock_in_add_sku_color_skipped",
                    extra={
                        "vehicle_id": str(group.vehicle_id),
                        "model_name": group.model_name,
                        "color": group.color,
                    },
                    exc_info=True,
                )
                continue
            created_count += 1
        return created_count


@dataclass(frozen=True)
class VehicleMatch:
    status: str
    vehicle: Vehicle | None
    candidates: list[Vehicle]
    warning: str


@dataclass(frozen=True)
class SkuMatch:
    sku: VehicleSKU | None
    warning: str


def _extract_label_with_aliyun_ocr(image: UploadedAssistantImage) -> VehicleLabelExtraction:
    if not settings.ALIYUN_OCR_ACCESS_KEY_ID or not settings.ALIYUN_OCR_ACCESS_KEY_SECRET:
        raise BadRequestError("OCR 服务尚未配置 AccessKey")

    from Tea.exceptions import TeaException
    from alibabacloud_ocr_api20210707.client import Client as OcrClient
    from alibabacloud_ocr_api20210707.models import RecognizeAllTextRequest
    from alibabacloud_tea_openapi.models import Config
    from alibabacloud_tea_util.models import RuntimeOptions

    client = OcrClient(
        Config(
            access_key_id=settings.ALIYUN_OCR_ACCESS_KEY_ID,
            access_key_secret=settings.ALIYUN_OCR_ACCESS_KEY_SECRET,
            endpoint=settings.ALIYUN_OCR_ENDPOINT,
        )
    )
    request = RecognizeAllTextRequest(type="Advanced", body=BytesIO(image.image_bytes))
    runtime = RuntimeOptions(
        connect_timeout=settings.ALIYUN_OCR_CONNECT_TIMEOUT_MS,
        read_timeout=settings.ALIYUN_OCR_READ_TIMEOUT_MS,
        autoretry=True,
        max_attempts=2,
    )

    try:
        response = client.recognize_all_text_with_options(request, runtime)
    except TeaException as exc:
        logger.warning(
            "assistant_stock_in_aliyun_label_ocr_failed code=%s message=%s",
            getattr(exc, "code", None),
            getattr(exc, "message", None),
        )
        raise BadRequestError("OCR 服务识别标签失败，请人工确认或重拍") from exc
    except Exception as exc:
        logger.warning("assistant_stock_in_aliyun_label_ocr_unexpected_error", exc_info=True)
        raise BadRequestError("OCR 服务识别标签失败，请人工确认或重拍") from exc

    body = response.body
    code = body.code if body else None
    if code and code.upper() not in {"OK", "SUCCESS"}:
        logger.warning(
            "assistant_stock_in_aliyun_label_ocr_rejected code=%s request_id=%s message=%s",
            code,
            body.request_id if body else None,
            body.message if body else None,
        )
        raise BadRequestError("OCR 服务未能完成标签识别，请人工确认或重拍")

    raw_data = _parse_ocr_response_data(body.data if body else None)
    return _build_label_extraction_from_ocr_data(raw_data)


def _has_required_label_fields(extraction: VehicleLabelExtraction) -> bool:
    return bool(
        normalize_frame_number_candidate(extraction.raw_frame_number)
        and extraction.model_name
        and extraction.color
    )


def _build_stock_in_payload(
    *,
    rows: list[AssistantStockInPreparedRow],
    supplier_name: str | None,
    warehouse_name: str | None,
) -> StockInOrderUpsert:
    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not _row_can_build_payload(row):
            continue
        key = str(row.sku_id)
        current = grouped.setdefault(
            key,
            {
                "sku_id": row.sku_id,
                "unit_cost": row.unit_cost,
                "frame_numbers": [],
            },
        )
        current["frame_numbers"].append(row.frame_number)

    return StockInOrderUpsert(
        supplier_name=supplier_name,
        warehouse_name=warehouse_name,
        items=[
            StockInOrderItemInput(
                sku_id=item["sku_id"],
                quantity=len(item["frame_numbers"]),
                unit_cost=item["unit_cost"],
                frame_numbers=item["frame_numbers"],
            )
            for item in grouped.values()
        ],
    )


def _load_prepared_from_context(payload: dict[str, Any] | None) -> AssistantStockInPrepareOut | None:
    if not isinstance(payload, dict):
        return None
    prepared = payload.get("prepared")
    if not isinstance(prepared, dict):
        return None
    try:
        return AssistantStockInPrepareOut.model_validate(prepared)
    except Exception:
        return None


def _load_unit_costs_from_context(payload: dict[str, Any] | None) -> dict[str, Decimal]:
    if not isinstance(payload, dict):
        return {}
    raw_unit_costs = payload.get("unit_costs")
    if not isinstance(raw_unit_costs, dict):
        return {}
    unit_costs: dict[str, Decimal] = {}
    for key, value in raw_unit_costs.items():
        try:
            unit_costs[str(key)] = Decimal(str(value))
        except Exception:
            continue
    return unit_costs


def _load_vehicle_inputs_from_context(payload: dict[str, Any] | None) -> dict[str, VehicleInfoInput]:
    if not isinstance(payload, dict):
        return {}
    raw_inputs = payload.get("vehicle_inputs")
    if not isinstance(raw_inputs, dict):
        return {}
    vehicle_inputs: dict[str, VehicleInfoInput] = {}
    for key, value in raw_inputs.items():
        if not isinstance(value, dict):
            continue
        vehicle_inputs[str(key)] = VehicleInfoInput(
            brand=_normalize_optional_text(value.get("brand")),
            model_name=_normalize_optional_text(value.get("model_name")),
            color=_normalize_optional_text(value.get("color")),
            vehicle_category=_normalize_optional_text(value.get("vehicle_category")),
            vehicle_type=_normalize_optional_text(value.get("vehicle_type")),
        )
    return vehicle_inputs


def _dump_vehicle_inputs(vehicle_inputs: dict[str, VehicleInfoInput]) -> dict[str, dict[str, str | None]]:
    return {
        key: {
            "brand": value.brand,
            "model_name": value.model_name,
            "color": value.color,
            "vehicle_category": value.vehicle_category,
            "vehicle_type": value.vehicle_type,
        }
        for key, value in vehicle_inputs.items()
    }


def _stock_in_draft_version(payload: dict[str, Any] | None) -> str:
    if not isinstance(payload, dict):
        return "0"
    return str(payload.get("draft_version") or "0")


def _ensure_stock_in_draft_version(payload: dict[str, Any] | None, version: str) -> None:
    if _stock_in_draft_version(payload) != str(version):
        raise BadRequestError("AI 草稿已更新，请刷新后再修改")


def _ensure_stock_in_draft_editable(status: str | None) -> None:
    if status in {"cancelled"}:
        raise BadRequestError("这张 AI 草稿已取消，不能继续提交")
    if status in {"draft_created", "completed"}:
        raise BadRequestError("这张 AI 草稿已处理完成，不能重复提交")


def _normalize_stock_in_draft_status(status: str | None) -> str:
    if status in {
        "waiting_for_vehicle_info",
        "waiting_for_supplier",
        "waiting_for_unit_cost",
        "waiting_for_confirmation",
        "draft_created",
        "cancelled",
    }:
        return status
    return "unsupported"


def _stock_in_editable_fields() -> list[AssistantDraftFieldOut]:
    return [
        AssistantDraftFieldOut(key="supplier_name", label="供应商", required=True),
        AssistantDraftFieldOut(key="warehouse_name", label="仓库", required=True),
        AssistantDraftFieldOut(key="rows", label="车辆明细", field_type="rows", required=True),
        AssistantDraftFieldOut(key="model_name", label="车型", required=True),
        AssistantDraftFieldOut(key="brand", label="品牌", required=True),
        AssistantDraftFieldOut(key="color", label="颜色", required=True),
        AssistantDraftFieldOut(key="frame_number", label="车架号", required=True),
        AssistantDraftFieldOut(
            key="vehicle_category",
            label="车辆大类",
            field_type="select",
            required=True,
            options=["两轮车", "三轮车"],
        ),
        AssistantDraftFieldOut(
            key="vehicle_type",
            label="车型分类",
            field_type="select",
            options=["休闲", "三开", "半棚", "全棚"],
        ),
        AssistantDraftFieldOut(key="unit_cost", label="进价", field_type="number", required=True),
    ]


def _load_row_unit_costs_from_context(payload: dict[str, Any] | None) -> dict[str, Decimal]:
    if not isinstance(payload, dict):
        return {}
    raw_costs = payload.get("row_unit_costs")
    if not isinstance(raw_costs, dict):
        return {}
    costs: dict[str, Decimal] = {}
    for key, value in raw_costs.items():
        try:
            costs[str(key)] = Decimal(str(value))
        except Exception:
            continue
    return costs


def _apply_stock_in_draft_update_to_rows(
    rows: list[AssistantStockInPreparedRow],
    payload: AssistantDraftUpdateIn,
    *,
    row_unit_costs: dict[str, Decimal],
) -> tuple[list[AssistantStockInPreparedRow], dict[str, Decimal]]:
    updated_rows = list(rows)
    updated_costs = dict(row_unit_costs)
    for patch in payload.rows:
        if patch.row_index < 0 or patch.row_index >= len(updated_rows):
            continue
        row = updated_rows[patch.row_index]
        row_updates: dict[str, Any] = {}
        prefill = row.create_vehicle_prefill or AssistantVehicleCreatePrefill()
        prefill_updates: dict[str, Any] = {}

        if patch.model_name is not None:
            model_name = _normalize_optional_text(patch.model_name)
            row_updates["model_name"] = model_name
            prefill_updates["model_name"] = model_name
        if patch.color is not None:
            color = _normalize_optional_text(patch.color)
            row_updates["color"] = color
            prefill_updates["color"] = color
        if patch.frame_number is not None:
            raw_frame_number = _normalize_optional_text(patch.frame_number)
            row_updates["raw_frame_number"] = raw_frame_number
            row_updates["frame_number"] = normalize_frame_number_candidate(raw_frame_number)
        if patch.brand is not None:
            brand = _normalize_optional_text(patch.brand)
            row_updates["brand"] = brand
            prefill_updates["brand"] = brand
        if patch.vehicle_category is not None:
            prefill_updates["vehicle_category"] = patch.vehicle_category
            row_updates["vehicle_category"] = patch.vehicle_category
        if patch.vehicle_type is not None:
            prefill_updates["vehicle_type"] = patch.vehicle_type
        if patch.unit_cost is not None:
            try:
                updated_costs[str(patch.row_index)] = Decimal(str(patch.unit_cost))
                row_updates["unit_cost"] = Decimal(str(patch.unit_cost))
                prefill_updates["cost_price"] = Decimal(str(patch.unit_cost))
            except Exception:
                pass

        if prefill_updates:
            row_updates["create_vehicle_prefill"] = prefill.model_copy(update=prefill_updates)
        if row_updates:
            updated_rows[patch.row_index] = row.model_copy(update=row_updates)

    return updated_rows, updated_costs


def _merge_stock_in_draft_unit_costs(
    *,
    rows: list[AssistantStockInPreparedRow],
    unit_costs: dict[str, Decimal],
    row_unit_costs: dict[str, Decimal],
) -> dict[str, Decimal]:
    merged = dict(unit_costs)
    for index, row in enumerate(rows):
        if row.sku_id is None:
            continue
        row_cost = row_unit_costs.get(str(index))
        if row_cost is not None:
            merged[str(row.sku_id)] = row_cost
    return merged


def _collect_vehicle_inputs_from_prepared_rows(
    rows: list[AssistantStockInPreparedRow],
    *,
    existing: dict[str, VehicleInfoInput],
) -> dict[str, VehicleInfoInput]:
    vehicle_inputs = dict(existing)
    for index, row in enumerate(rows):
        if row.status != "vehicle_not_found":
            continue
        key = _missing_vehicle_key(row.model_name, row.color, fallback=str(index))
        prefill = row.create_vehicle_prefill
        existing_input = vehicle_inputs.get(key)
        vehicle_inputs[key] = VehicleInfoInput(
            brand=(
                (prefill.brand if prefill else None)
                or (existing_input.brand if existing_input else None)
            ),
            model_name=row.model_name or (prefill.model_name if prefill else None),
            color=row.color or (prefill.color if prefill else None),
            vehicle_category=(
                (prefill.vehicle_category if prefill else None)
                or (existing_input.vehicle_category if existing_input else None)
            ),
            vehicle_type=(
                (prefill.vehicle_type if prefill else None)
                or (existing_input.vehicle_type if existing_input else None)
            ),
        )
    return vehicle_inputs


def _validate_editable_stock_in_draft(
    *,
    prepared: AssistantStockInPrepareOut,
    unit_costs: dict[str, Decimal],
    row_unit_costs: dict[str, Decimal],
    vehicle_inputs: dict[str, VehicleInfoInput],
) -> list[AssistantDraftValidationErrorOut]:
    errors: list[AssistantDraftValidationErrorOut] = []
    if not _normalize_optional_text(prepared.draft_payload.supplier_name):
        errors.append(AssistantDraftValidationErrorOut(field="supplier_name", message="请填写供应商"))
    if not _normalize_optional_text(prepared.draft_payload.warehouse_name):
        errors.append(AssistantDraftValidationErrorOut(field="warehouse_name", message="请填写仓库"))

    seen_frames: set[str] = set()
    for index, row in enumerate(prepared.rows):
        row_prefix = f"第 {index + 1} 行"
        if not _normalize_optional_text(row.model_name):
            errors.append(
                AssistantDraftValidationErrorOut(
                    field="model_name",
                    row_index=index,
                    message=f"{row_prefix}请填写车型",
                )
            )
        if not _normalize_optional_text(row.color):
            errors.append(
                AssistantDraftValidationErrorOut(
                    field="color",
                    row_index=index,
                    message=f"{row_prefix}请填写颜色",
                )
            )
        if not _normalize_optional_text(row.frame_number):
            errors.append(
                AssistantDraftValidationErrorOut(
                    field="frame_number",
                    row_index=index,
                    message=f"{row_prefix}请填写车架号",
                )
            )
        elif row.frame_number in seen_frames:
            errors.append(
                AssistantDraftValidationErrorOut(
                    field="frame_number",
                    row_index=index,
                    message=f"{row_prefix}车架号重复",
                )
            )
        else:
            seen_frames.add(str(row.frame_number))

        if row.status == "vehicle_not_found":
            group = MissingVehicleGroup(
                key=_missing_vehicle_key(row.model_name, row.color, fallback=str(index)),
                model_name=row.model_name,
                color=row.color,
            )
            for field in _missing_vehicle_input_fields(group, vehicle_inputs.get(group.key)):
                errors.append(
                    AssistantDraftValidationErrorOut(
                        field=_vehicle_info_field_key(field),
                        row_index=index,
                        message=f"{row_prefix}请填写{field}",
                    )
                )
        elif row.status in {"extraction_failed", "vehicle_ambiguous", "duplicate_frame", "invalid_frame"}:
            errors.append(
                AssistantDraftValidationErrorOut(
                    field="rows",
                    row_index=index,
                    message=f"{row_prefix}{_row_issue_reason(row)}",
                )
            )
        elif row.status == "color_not_found" and not _normalize_optional_text(row.color):
            errors.append(
                AssistantDraftValidationErrorOut(
                    field="color",
                    row_index=index,
                    message=f"{row_prefix}请填写颜色",
                )
            )

        if row.status in {"matched", "needs_review", "vehicle_not_found", "color_not_found"}:
            has_sku_cost = bool(row.sku_id and str(row.sku_id) in unit_costs)
            has_row_cost = str(index) in row_unit_costs
            if not has_sku_cost and not has_row_cost:
                errors.append(
                    AssistantDraftValidationErrorOut(
                        field="unit_cost",
                        row_index=index,
                        message=f"{row_prefix}请填写进价",
                    )
                )

    if not prepared.rows:
        errors.append(AssistantDraftValidationErrorOut(field="rows", message="草稿没有车辆明细"))
    return errors


def _vehicle_info_field_key(label: str) -> str:
    return {
        "车型名称": "model_name",
        "颜色": "color",
        "品牌": "brand",
        "车辆类别": "vehicle_category",
        "三轮车类型": "vehicle_type",
    }.get(label, "rows")


def _stock_in_draft_status_from_validation(errors: list[AssistantDraftValidationErrorOut]) -> str:
    if not errors:
        return "waiting_for_confirmation"
    fields = {error.field for error in errors}
    if fields <= {"supplier_name"}:
        return "waiting_for_supplier"
    if fields <= {"unit_cost"}:
        return "waiting_for_unit_cost"
    return "waiting_for_vehicle_info"


def _format_editable_stock_in_summary(
    prepared: AssistantStockInPrepareOut,
    validation_errors: list[AssistantDraftValidationErrorOut],
) -> str:
    status = "待确认" if not validation_errors else f"待修正 {len(validation_errors)} 项"
    return (
        f"入库草稿：{status}，共 {len(prepared.rows)} 辆，"
        f"匹配 {prepared.matched_count}，待处理 {prepared.issue_count}。"
    )


def _build_stock_in_draft_submit_payload(
    *,
    prepared: AssistantStockInPrepareOut,
    unit_costs: dict[str, Decimal],
    row_unit_costs: dict[str, Decimal],
    vehicle_inputs: dict[str, VehicleInfoInput],
) -> dict[str, Any]:
    def vehicle_input_payload(index: int, row: AssistantStockInPreparedRow) -> dict[str, str | None] | None:
        vehicle_input = vehicle_inputs.get(_missing_vehicle_key(row.model_name, row.color, fallback=str(index)))
        if vehicle_input is None:
            return None
        return {
            "brand": vehicle_input.brand,
            "model_name": vehicle_input.model_name,
            "color": vehicle_input.color,
            "vehicle_category": vehicle_input.vehicle_category,
            "vehicle_type": vehicle_input.vehicle_type,
        }

    return {
        "supplier_name": prepared.draft_payload.supplier_name,
        "warehouse_name": prepared.draft_payload.warehouse_name,
        "rows": [
            {
                "row_index": index,
                "file_name": row.file_name,
                "model_name": row.system_model_name or row.model_name,
                "input_model_name": row.model_name,
                "brand": row.brand or (row.create_vehicle_prefill.brand if row.create_vehicle_prefill else None),
                "color": row.system_color or row.color,
                "input_color": row.color,
                "frame_number": row.frame_number,
                "status": row.status,
                "unit_cost": str(
                    unit_costs.get(str(row.sku_id))
                    if row.sku_id is not None and str(row.sku_id) in unit_costs
                    else row_unit_costs.get(str(index), "")
                )
                or None,
                "vehicle_input": vehicle_input_payload(index, row),
            }
            for index, row in enumerate(prepared.rows)
        ],
    }


def _format_editable_stock_in_confirmation_message(
    *,
    prepared: AssistantStockInPrepareOut,
    unit_costs: dict[str, Decimal],
    row_unit_costs: dict[str, Decimal],
    validation_errors: list[AssistantDraftValidationErrorOut],
) -> str:
    if validation_errors:
        lines = ["请先修正入库草稿中的问题："]
        lines.extend(f"- {error.message}" for error in validation_errors[:8])
        if len(validation_errors) > 8:
            lines.append(f"- 还有 {len(validation_errors) - 8} 项")
        return "\n".join(lines)
    records = _build_pending_auto_records(
        _collect_auto_confirmable_rows(prepared.rows),
        unit_costs,
    )
    if not records:
        records = [
            AssistantAutoStockInRecord(
                model_name=row.system_model_name or row.model_name or "未识别车型",
                color=row.system_color or row.color,
                frame_number=row.frame_number or "",
                unit_cost=row_unit_costs.get(str(index), Decimal("0")),
            )
            for index, row in enumerate(prepared.rows)
            if row.status in {"vehicle_not_found", "color_not_found"} and str(index) in row_unit_costs
        ]
    return _format_confirmation_message(
        supplier_name=_normalize_optional_text(prepared.draft_payload.supplier_name) or "未填写",
        warehouse_name=_normalize_optional_text(prepared.draft_payload.warehouse_name) or "主仓库",
        records=records,
        issues=_build_auto_issues(prepared.rows),
    )


def _format_stock_in_draft_context_message(
    *,
    prepared: AssistantStockInPrepareOut,
    row_unit_costs: dict[str, Decimal],
    vehicle_inputs: dict[str, VehicleInfoInput],
) -> str:
    parts: list[str] = []
    if prepared.draft_payload.supplier_name:
        parts.append(f"供应商是{prepared.draft_payload.supplier_name}")
    if prepared.draft_payload.warehouse_name:
        parts.append(f"仓库是{prepared.draft_payload.warehouse_name}")
    for index, row in enumerate(prepared.rows):
        vehicle_input = vehicle_inputs.get(_missing_vehicle_key(row.model_name, row.color, fallback=str(index)))
        row_parts: list[str] = []
        if row.model_name:
            row_parts.append(f"车型叫{row.model_name}")
        if row.color:
            row_parts.append(f"颜色是{row.color}")
        if vehicle_input and vehicle_input.brand:
            row_parts.append(f"品牌{vehicle_input.brand}")
        if vehicle_input and vehicle_input.vehicle_category:
            row_parts.append(vehicle_input.vehicle_category)
        if vehicle_input and vehicle_input.vehicle_type:
            row_parts.append(vehicle_input.vehicle_type)
        row_cost = row_unit_costs.get(str(index))
        if row_cost is not None:
            row_parts.append(f"进价{row_cost}")
        if row_parts:
            parts.append("，".join(row_parts))
    return "；".join(parts)


def _apply_vehicle_info_inputs_to_rows(
    rows: list[AssistantStockInPreparedRow],
    vehicle_inputs: dict[str, VehicleInfoInput],
) -> tuple[list[AssistantStockInPreparedRow], dict[str, VehicleInfoInput], bool]:
    if not vehicle_inputs:
        return rows, {}, False

    rebuilt_rows: list[AssistantStockInPreparedRow] = []
    remapped_inputs: dict[str, VehicleInfoInput] = {}
    changed = False
    for index, row in enumerate(rows):
        if row.status != "vehicle_not_found":
            rebuilt_rows.append(row)
            continue

        old_key = _missing_vehicle_key(row.model_name, row.color, fallback=str(index))
        vehicle_input = vehicle_inputs.get(old_key)
        if vehicle_input is None:
            rebuilt_rows.append(row)
            continue

        model_name = vehicle_input.model_name or row.model_name
        color = vehicle_input.color or row.color
        prefill = row.create_vehicle_prefill or AssistantVehicleCreatePrefill()
        prefill = prefill.model_copy(
            update={
                "brand": vehicle_input.brand or prefill.brand,
                "model_name": model_name or prefill.model_name,
                "color": color or prefill.color,
                "vehicle_category": vehicle_input.vehicle_category or prefill.vehicle_category,
                "vehicle_type": vehicle_input.vehicle_type or prefill.vehicle_type,
            }
        )
        updated_row = row.model_copy(
            update={
                "model_name": model_name,
                "color": color,
                "create_vehicle_prefill": prefill,
            }
        )
        changed = changed or updated_row.model_name != row.model_name or updated_row.color != row.color
        rebuilt_rows.append(updated_row)

        new_key = _missing_vehicle_key(updated_row.model_name, updated_row.color, fallback=str(index))
        remapped_inputs[new_key] = VehicleInfoInput(
            brand=vehicle_input.brand,
            model_name=model_name,
            color=color,
            vehicle_category=vehicle_input.vehicle_category,
            vehicle_type=vehicle_input.vehicle_type,
        )

    return rebuilt_rows, remapped_inputs, changed


def _build_auto_stock_in_payload(
    *,
    rows: list[AssistantStockInPreparedRow],
    supplier_name: str,
    warehouse_name: str,
    unit_costs: dict[str, Decimal],
) -> StockInOrderUpsert:
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        if not _row_auto_confirmable(row):
            continue
        requirement_key = _unit_cost_key(row)
        unit_cost = unit_costs[requirement_key]
        group_key = (str(row.sku_id), str(unit_cost))
        current = grouped.setdefault(
            group_key,
            {
                "sku_id": row.sku_id,
                "unit_cost": unit_cost,
                "frame_numbers": [],
            },
        )
        current["frame_numbers"].append(row.frame_number)

    return StockInOrderUpsert(
        supplier_name=supplier_name,
        warehouse_name=warehouse_name,
        items=[
            StockInOrderItemInput(
                sku_id=item["sku_id"],
                quantity=len(item["frame_numbers"]),
                unit_cost=item["unit_cost"],
                frame_numbers=item["frame_numbers"],
            )
            for item in grouped.values()
        ],
    )


def _row_can_build_payload(row: AssistantStockInPreparedRow) -> bool:
    return bool(row.status in {"matched", "needs_review"} and row.sku_id and row.frame_number)


def _row_auto_confirmable(row: AssistantStockInPreparedRow) -> bool:
    return _row_can_build_payload(row)


def _collect_auto_confirmable_rows(
    rows: list[AssistantStockInPreparedRow],
) -> list[AssistantStockInPreparedRow]:
    return [row for row in rows if _row_auto_confirmable(row)]


def _collect_missing_vehicle_groups(rows: list[AssistantStockInPreparedRow]) -> list[MissingVehicleGroup]:
    groups: dict[str, MissingVehicleGroup] = {}
    for index, row in enumerate(rows):
        if row.status != "vehicle_not_found":
            continue
        key = _missing_vehicle_key(row.model_name, row.color, fallback=str(index))
        groups.setdefault(
            key,
            MissingVehicleGroup(
                key=key,
                model_name=row.model_name,
                color=row.color,
            ),
        )
    return list(groups.values())


def _collect_missing_sku_color_groups(rows: list[AssistantStockInPreparedRow]) -> list[MissingSkuColorGroup]:
    groups: dict[str, MissingSkuColorGroup] = {}
    for index, row in enumerate(rows):
        if row.status != "color_not_found" or row.vehicle_id is None or not row.color:
            continue
        key = f"{row.vehicle_id}::{_normalize_color(row.color) or index}"
        groups.setdefault(
            key,
            MissingSkuColorGroup(
                key=key,
                vehicle_id=row.vehicle_id,
                model_name=row.system_model_name or row.model_name,
                color=row.color,
            ),
        )
    return list(groups.values())


def _missing_vehicle_key(model_name: str | None, color: str | None, *, fallback: str) -> str:
    model_key = _normalize_match_text(model_name)
    color_key = _normalize_match_text(color)
    return f"{model_key or 'UNKNOWN'}::{color_key or 'UNKNOWN'}::{fallback if not model_key else ''}"


def _parse_vehicle_info_inputs(
    message: str,
    groups: list[MissingVehicleGroup],
) -> dict[str, VehicleInfoInput]:
    global_input = _parse_vehicle_info_from_text(message)
    result: dict[str, VehicleInfoInput] = {}
    for group in groups:
        scoped_text = _find_scoped_text_for_group(message, group) if len(groups) > 1 else message
        scoped_input = _parse_vehicle_info_from_text(scoped_text or "")
        result[group.key] = VehicleInfoInput(
            brand=scoped_input.brand or global_input.brand,
            model_name=scoped_input.model_name or global_input.model_name or group.model_name,
            color=scoped_input.color or global_input.color or group.color,
            vehicle_category=scoped_input.vehicle_category or global_input.vehicle_category,
            vehicle_type=scoped_input.vehicle_type or global_input.vehicle_type,
        )
    return result


def _find_scoped_text_for_group(message: str, group: MissingVehicleGroup) -> str | None:
    lines = [line.strip() for line in re.split(r"[\n；;。]+", message) if line.strip()]
    model_name = group.model_name or ""
    color = group.color or ""
    for line in lines:
        if model_name and model_name in line:
            return line
    for line in lines:
        if color and color in line:
            return line
    return None


def _parse_vehicle_info_from_text(text: str) -> VehicleInfoInput:
    vehicle_type = _extract_vehicle_type(text)
    vehicle_category = _extract_vehicle_category(text)
    if vehicle_category is None and vehicle_type is not None:
        vehicle_category = "三轮车"
    return VehicleInfoInput(
        brand=_extract_labeled_text(text, labels=("品牌",)) or _extract_unlabeled_common_brand(text),
        model_name=_extract_labeled_text(text, labels=("车型", "车型名称", "型号", "车名", "名称")),
        color=_extract_labeled_text(text, labels=("颜色",)),
        vehicle_category=vehicle_category,
        vehicle_type=vehicle_type,
    )


def _extract_labeled_text(text: str, *, labels: tuple[str, ...]) -> str | None:
    if not text:
        return None
    labels_pattern = "|".join(re.escape(label) for label in labels)
    match = re.search(
        rf"(?:{labels_pattern})\s*(?:都是|都为|均是|均为|全部是|全部为|叫做|叫|名叫|是|为|都|均|:|：)?\s*([^\s，,。；;、]+)",
        text,
    )
    if not match:
        return None
    value = match.group(1).strip()
    return value or None


def _extract_vehicle_category(text: str) -> str | None:
    if re.search(r"三轮车|三轮", text):
        return "三轮车"
    if re.search(r"两轮车|两轮|电摩|电自", text):
        return "两轮车"
    return None


def _extract_vehicle_type(text: str) -> str | None:
    for vehicle_type in ("三开", "休闲", "半棚", "全棚"):
        if vehicle_type in text:
            return vehicle_type
    return None


def _extract_unlabeled_common_brand(text: str) -> str | None:
    if not text:
        return None
    segments = [
        segment.strip()
        for segment in re.split(r"(?:然后|而且|并且|还有|另外)|[\s，,。；;、/]+", text)
        if segment.strip()
    ]
    for segment in segments:
        match = re.fullmatch(
            r"(?:都是|都为|均是|均为|全部是|全部为|全是|全为|都|均)([^\s，,。；;、/]+)",
            segment,
        )
        if not match:
            continue
        value = match.group(1).strip()
        if _looks_like_vehicle_info_keyword(value):
            continue
        return value
    return None


def _looks_like_vehicle_info_keyword(value: str) -> bool:
    return value in {
        "三轮",
        "三轮车",
        "两轮",
        "两轮车",
        "电摩",
        "电自",
        "三开",
        "休闲",
        "半棚",
        "全棚",
    }


def _missing_vehicle_input_fields(
    group: MissingVehicleGroup,
    vehicle_input: VehicleInfoInput | None,
) -> list[str]:
    fields: list[str] = []
    if not (vehicle_input and vehicle_input.model_name):
        fields.append("车型名称")
    if not (vehicle_input and vehicle_input.color):
        fields.append("颜色")
    if not (vehicle_input and vehicle_input.brand):
        fields.append("品牌")
    category = vehicle_input.vehicle_category if vehicle_input else None
    if category not in {"两轮车", "三轮车"}:
        fields.append("车辆类别")
    if category == "三轮车" and not vehicle_input.vehicle_type:
        fields.append("三轮车类型")
    return fields


def _format_vehicle_info_question(
    groups: list[MissingVehicleGroup],
    vehicle_inputs: dict[str, VehicleInfoInput],
) -> str:
    lines = ["系统里还没有这些车型。", "请补充缺少的信息："]
    for group in groups:
        vehicle_input = vehicle_inputs.get(group.key)
        missing_fields = _missing_vehicle_input_fields(group, vehicle_inputs.get(group.key))
        label = _format_model_color(
            (vehicle_input.model_name if vehicle_input else None) or group.model_name,
            (vehicle_input.color if vehicle_input else None) or group.color,
        )
        lines.extend(
            [
                f"- 车型：{label}",
                f"  缺少：{'、'.join(missing_fields)}",
            ]
        )
    example_model = groups[0].model_name or "车型名称"
    lines.extend(["", f"可以这样回复：{example_model}，品牌金彭，三轮车，三开"])
    return "\n".join(lines)


async def _ensure_ai_color_group(
    *,
    color_service: ColorGroupService,
    brand: str,
    color: str,
) -> Any:
    groups = await color_service.list_color_groups(brand=brand)
    for group in groups:
        if color in group.colors:
            return group.id

    existing_ai_group = next((group for group in groups if group.name == "AI识别"), None)
    if existing_ai_group is not None:
        colors = [*existing_ai_group.colors]
        if color not in colors:
            colors.append(color)
        updated = await color_service.update_color_group(
            existing_ai_group.id,
            ColorGroupUpsert(brand=brand, name=existing_ai_group.name, colors=colors),
        )
        return updated.id

    created = await color_service.create_color_group(
        ColorGroupUpsert(brand=brand, name="AI识别", colors=[color])
    )
    return created.id


def _collect_unit_cost_requirements(
    rows: list[AssistantStockInPreparedRow],
) -> list[UnitCostRequirement]:
    requirements: dict[str, UnitCostRequirement] = {}
    for row in rows:
        if not _row_auto_confirmable(row):
            continue
        key = _unit_cost_key(row)
        requirements.setdefault(
            key,
            UnitCostRequirement(
                key=key,
                sku_id=row.sku_id,
                model_name=row.system_model_name or row.model_name or "未识别车型",
                color=row.system_color or row.color,
            ),
        )
    return list(requirements.values())


def _unit_cost_key(row: AssistantStockInPreparedRow) -> str:
    return str(row.sku_id)


def _parse_unit_costs(
    message: str,
    requirements: list[UnitCostRequirement],
) -> dict[str, Decimal]:
    values = _extract_decimal_values(message)
    if len(requirements) == 1 and values:
        return {requirements[0].key: values[-1]}

    result: dict[str, Decimal] = {}
    segments = [segment.strip() for segment in re.split(r"[\n，,；;。]+", message) if segment.strip()]
    for requirement in requirements:
        for segment in segments:
            if requirement.model_name in segment or (requirement.color and requirement.color in segment):
                segment_values = _extract_decimal_values(segment)
                if segment_values:
                    result[requirement.key] = segment_values[-1]
                    break
    return result


def _extract_decimal_values(text: str) -> list[Decimal]:
    values: list[Decimal] = []
    for match in re.finditer(r"(?<![A-Za-z0-9])\d+(?:\.\d{1,2})?(?![A-Za-z0-9])", text):
        try:
            values.append(Decimal(match.group(0)))
        except Exception:
            continue
    return values


def _looks_like_stock_in_confirmation(message: str) -> bool:
    normalized = re.sub(r"[\s，,。.!！?？]", "", message or "")
    return normalized in {
        "确认",
        "确定",
        "可以",
        "执行",
        "提交",
        "确认执行",
        "确定执行",
        "确认提交",
        "确认入库",
        "确认入库单",
        "是的",
        "对",
        "没问题",
        "继续",
    }


def _format_unit_cost_question(
    requirements: list[UnitCostRequirement],
    unit_cost_hints: dict[str, Decimal] | None = None,
) -> str:
    unit_cost_hints = unit_cost_hints or {}
    lines = ["请补充本次入库进价："]
    for requirement in requirements:
        hint = unit_cost_hints.get(requirement.key)
        lines.append(f"- 车型：{_format_model_color(requirement.model_name, requirement.color)}")
        lines.append(f"  进价：待填写")
        if hint is not None:
            lines.append(f"  上次进价：{hint}")
    if len(requirements) == 1:
        lines.append("")
        lines.append("可以直接回复：2600")
    else:
        lines.append("")
        lines.append("可以按行回复：银白 2600，红色 2650")
    return "\n".join(lines)


def _build_auto_issues(rows: list[AssistantStockInPreparedRow]) -> list[AssistantAutoStockInIssue]:
    issues: list[AssistantAutoStockInIssue] = []
    for row in rows:
        if _row_auto_confirmable(row):
            continue
        reason = _row_issue_reason(row)
        issues.append(
            AssistantAutoStockInIssue(
                file_name=row.file_name,
                reason=reason,
                model_name=row.system_model_name or row.model_name,
                color=row.system_color or row.color,
                frame_number=row.frame_number,
            )
        )
    return issues


def _row_issue_reason(row: AssistantStockInPreparedRow) -> str:
    if row.warnings:
        return "；".join(row.warnings)
    return {
        "extraction_failed": "图片识别失败",
        "vehicle_not_found": "系统中没有匹配车型",
        "vehicle_ambiguous": "车型匹配不唯一",
        "color_not_found": "该车型下未找到匹配颜色",
        "duplicate_frame": "车架号已存在或本次重复",
        "invalid_frame": "车架号格式异常",
        "needs_review": "识别结果需要复核",
        "matched": "",
    }.get(row.status, "未入库")


def _build_auto_records(order: Any) -> list[AssistantAutoStockInRecord]:
    records: list[AssistantAutoStockInRecord] = []
    for item in order.items:
        for frame_number in item.frame_numbers:
            records.append(
                AssistantAutoStockInRecord(
                    model_name=item.vehicle_name,
                    color=item.sku_color,
                    frame_number=frame_number,
                    unit_cost=item.unit_cost,
                )
            )
    return records


def _build_pending_auto_records(
    rows: list[AssistantStockInPreparedRow],
    unit_costs: dict[str, Decimal],
) -> list[AssistantAutoStockInRecord]:
    records: list[AssistantAutoStockInRecord] = []
    for row in rows:
        if not _row_auto_confirmable(row):
            continue
        unit_cost = unit_costs.get(_unit_cost_key(row))
        if unit_cost is None or not row.frame_number:
            continue
        records.append(
            AssistantAutoStockInRecord(
                model_name=row.system_model_name or row.model_name or "未识别车型",
                color=row.system_color or row.color,
                frame_number=row.frame_number,
                unit_cost=unit_cost,
            )
        )
    return records


def _format_catalog_confirmation_message(
    *,
    vehicle_groups: list[MissingVehicleGroup],
    vehicle_inputs: dict[str, VehicleInfoInput],
    sku_color_groups: list[MissingSkuColorGroup],
    prepared: AssistantStockInPrepareOut,
) -> str:
    lines = ["我准备先补齐商品资料，确认后再继续处理这批入库："]
    if vehicle_groups:
        lines.append("")
        lines.append("将创建车型：")
        for index, group in enumerate(vehicle_groups, start=1):
            vehicle_input = vehicle_inputs.get(group.key)
            lines.append(
                f"{index}. "
                f"品牌：{vehicle_input.brand if vehicle_input else '未填写'}，"
                f"车型：{(vehicle_input.model_name if vehicle_input else None) or group.model_name or '未识别车型'}，"
                f"颜色：{(vehicle_input.color if vehicle_input else None) or group.color or '未识别颜色'}"
            )
            if vehicle_input and vehicle_input.vehicle_category:
                lines.append(f"   车辆大类：{vehicle_input.vehicle_category}")
            if vehicle_input and vehicle_input.vehicle_type:
                lines.append(f"   车型分类：{vehicle_input.vehicle_type}")
    if sku_color_groups:
        lines.append("")
        lines.append("将新增车型颜色：")
        for index, group in enumerate(sku_color_groups, start=1):
            lines.append(f"{index}. 车型：{group.model_name or '未识别车型'}，颜色：{group.color}")

    supplier_name = _normalize_optional_text(prepared.draft_payload.supplier_name)
    warehouse_name = _normalize_optional_text(prepared.draft_payload.warehouse_name) or "主仓库"
    lines.extend(
        [
            "",
            f"供应商：{supplier_name or '待确认'}",
            f"仓库：{warehouse_name}",
            "确认后会写入商品资料；如果入库信息也已齐全，我会继续创建入库草稿，不会增加库存。",
            "请回复“确认”执行，或回复“取消”。",
        ]
    )
    return "\n".join(lines)


def _format_confirmation_message(
    *,
    supplier_name: str,
    warehouse_name: str,
    records: list[AssistantAutoStockInRecord],
    issues: list[AssistantAutoStockInIssue],
) -> str:
    lines = [
        "我准备为这批车辆创建入库草稿，确认后只保存草稿，不会增加库存：",
        f"供应商：{supplier_name}",
        f"仓库：{warehouse_name}",
        f"草稿数量：{len(records)} 辆",
    ]
    if records:
        lines.append("")
        lines.append("草稿明细：")
        for index, record in enumerate(records, start=1):
            lines.extend(
                [
                    f"{index}. 车型：{record.model_name or '未识别车型'}",
                    f"   颜色：{record.color or '未识别颜色'}",
                    f"   车架号：{record.frame_number}",
                    f"   进价：{record.unit_cost}",
                ]
            )
    if issues:
        lines.append("")
        lines.append(f"不会写入草稿 {len(issues)} 项：")
        for index, issue in enumerate(issues, start=1):
            lines.extend(_format_auto_issue_lines(index, issue))
    lines.append("")
    lines.append("请回复“确认”创建草稿，或回复“取消”。正式入库还需要再确认草稿。")
    return "\n".join(lines)


def _format_draft_created_message(
    *,
    order_no: str,
    records: list[AssistantAutoStockInRecord],
    issues: list[AssistantAutoStockInIssue],
) -> str:
    lines = [
        f"已创建入库草稿 {order_no}，共 {len(records)} 辆。",
        "这只是草稿，不会增加库存。确认这张入库草稿后才会正式入库。",
    ]
    if records:
        lines.append("")
        lines.append("草稿明细：")
        for index, record in enumerate(records, start=1):
            lines.extend(
                [
                    f"{index}. 车型：{record.model_name or '未识别车型'}",
                    f"   颜色：{record.color or '未识别颜色'}",
                    f"   车架号：{record.frame_number}",
                    f"   进价：{record.unit_cost}",
                ]
            )
    if issues:
        lines.append("")
        lines.append(f"未写入草稿 {len(issues)} 项：")
        for index, issue in enumerate(issues, start=1):
            lines.extend(_format_auto_issue_lines(index, issue))
    return "\n".join(lines)


def _format_failed_message(issues: list[AssistantAutoStockInIssue]) -> str:
    if not issues:
        return "这批图片没有生成可入库的车辆。"
    lines = ["这批图片没有成功入库。", "", "未入库："]
    for index, issue in enumerate(issues, start=1):
        lines.extend(_format_auto_issue_lines(index, issue))
    return "\n".join(lines)


def _format_auto_issue_lines(index: int, issue: AssistantAutoStockInIssue) -> list[str]:
    lines = [f"{index}. 原因：{issue.reason}"]
    if issue.model_name:
        lines.append(f"   车型：{issue.model_name}")
    if issue.color:
        lines.append(f"   颜色：{issue.color}")
    if issue.frame_number:
        lines.append(f"   车架号：{issue.frame_number}")
    elif issue.file_name:
        lines.append(f"   图片：{issue.file_name}")
    return lines


def _format_model_color(model_name: str | None, color: str | None) -> str:
    return f"{model_name or '未识别车型'} / {color or '未识别颜色'}"


def _build_frame_warnings(frame_number: str | None) -> list[str]:
    if not frame_number:
        return ["未识别到有效车架号"]
    if len(frame_number) not in {15, 17}:
        return ["车架号长度不是常见的 15 或 17 位"]
    return []


def _build_category_frame_warning(*, frame_number: str, vehicle_category: str | None) -> str | None:
    allowed_lengths = (
        {17}
        if vehicle_category == "三轮车"
        else {15, 17}
        if vehicle_category == "两轮车"
        else None
    )
    if allowed_lengths is None or len(frame_number) in allowed_lengths:
        return None
    expected_lengths_text = " 或 ".join(str(length) for length in sorted(allowed_lengths))
    return f"车架号长度不正确：{vehicle_category}必须为 {expected_lengths_text} 位"


def _match_vehicle(vehicles: list[Vehicle], model_name: str | None) -> VehicleMatch:
    normalized_model = _normalize_match_text(model_name)
    if not normalized_model:
        return VehicleMatch(
            status="vehicle_not_found",
            vehicle=None,
            candidates=[],
            warning="未识别到车型名称",
        )

    scored: list[tuple[int, Vehicle]] = []
    for vehicle in vehicles:
        score = _vehicle_match_score(vehicle, normalized_model)
        if score > 0:
            scored.append((score, vehicle))

    if not scored:
        return VehicleMatch(
            status="vehicle_not_found",
            vehicle=None,
            candidates=[],
            warning="系统中未找到匹配车型",
        )

    scored.sort(key=lambda item: (-item[0], item[1].model_name))
    top_score = scored[0][0]
    top_matches = [vehicle for score, vehicle in scored if score == top_score]
    if top_score < 80:
        return VehicleMatch(
            status="vehicle_not_found",
            vehicle=None,
            candidates=[vehicle for _, vehicle in scored[:5]],
            warning="未找到足够确定的车型匹配",
        )
    if len(top_matches) > 1:
        return VehicleMatch(
            status="vehicle_ambiguous",
            vehicle=None,
            candidates=top_matches[:5],
            warning="匹配到多个相似车型，请人工选择",
        )
    return VehicleMatch(status="matched", vehicle=top_matches[0], candidates=[], warning="")


def _vehicle_match_score(vehicle: Vehicle, normalized_model: str) -> int:
    fields = [
        vehicle.model_name,
        vehicle.compatible_model,
        f"{vehicle.brand}{vehicle.model_name}",
    ]
    best = 0
    for value in fields:
        normalized_value = _normalize_match_text(value)
        if not normalized_value:
            continue
        if normalized_value == normalized_model:
            best = max(best, 100)
        elif normalized_model in normalized_value or normalized_value in normalized_model:
            best = max(best, 86)
    return best


def _match_sku(vehicle: Vehicle, color: str | None) -> SkuMatch:
    skus = list(vehicle.skus)
    if not skus:
        return SkuMatch(sku=None, warning="该车型没有配置颜色 SKU")
    if len(skus) == 1:
        sku = skus[0]
        if not color or _colors_match(sku.color, color):
            return SkuMatch(sku=sku, warning="")

    normalized_color = _normalize_color(color)
    if not normalized_color:
        return SkuMatch(sku=None, warning="未识别到颜色，请人工选择 SKU")

    for sku in skus:
        if _normalize_color(sku.color) == normalized_color:
            return SkuMatch(sku=sku, warning="")

    return SkuMatch(sku=None, warning="该车型下未找到匹配颜色")


def _parse_ocr_response_data(value: str | dict[str, Any] | None) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    to_map = getattr(value, "to_map", None)
    if callable(to_map):
        mapped = to_map()
        return mapped if isinstance(mapped, dict) else {}
    try:
        parsed = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _build_label_extraction_from_ocr_data(data: dict[str, Any]) -> VehicleLabelExtraction:
    blocks = _extract_ocr_text_blocks(data)
    content = _normalize_spaces(
        str(data.get("Content") or " ".join(block["text"] for block in blocks))
    )
    frame_number = _extract_label_frame_number(content, blocks)
    model_name = _extract_label_model_name(content, blocks, frame_number)
    color = _extract_label_color(content, blocks)
    label_date = _extract_label_date(content)
    confidence = _extract_label_confidence(blocks, frame_number)
    warnings: list[str] = []
    if not content:
        warnings.append("OCR 未返回可解析文本")
    return VehicleLabelExtraction(
        raw_frame_number=frame_number,
        model_name=model_name,
        color=color,
        label_date=label_date,
        confidence=confidence,
        warnings=warnings,
    )


def _extract_ocr_text_blocks(data: dict[str, Any]) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    sub_images = data.get("SubImages")
    if not isinstance(sub_images, list):
        return blocks
    for sub_image in sub_images:
        if not isinstance(sub_image, dict):
            continue
        block_info = sub_image.get("BlockInfo")
        if not isinstance(block_info, dict):
            continue
        block_details = block_info.get("BlockDetails")
        if not isinstance(block_details, list):
            continue
        for block in block_details:
            if not isinstance(block, dict):
                continue
            text = _coerce_optional_string(block.get("BlockContent"))
            if not text:
                continue
            confidence = None
            try:
                confidence = float(block.get("BlockConfidence"))
            except (TypeError, ValueError):
                pass
            blocks.append({"text": text, "confidence": confidence})
    return blocks


def _extract_label_frame_number(content: str, blocks: list[dict[str, Any]]) -> str | None:
    for block in blocks:
        candidate = _normalize_frame_candidate_within_text(block["text"])
        if candidate:
            return candidate
    return _normalize_frame_candidate_within_text(content)


def _normalize_frame_candidate_within_text(value: str) -> str | None:
    normalized = unicodedata.normalize("NFKC", value).upper()
    for match in re.finditer(r"[A-Z0-9][A-Z0-9\s\-]{13,28}[A-Z0-9]", normalized):
        candidate = normalize_frame_number_candidate(match.group(0))
        if candidate and len(candidate) in {15, 17} and re.search(r"[A-Z]", candidate):
            return candidate
    return None


def _extract_label_model_name(
    content: str,
    blocks: list[dict[str, Any]],
    frame_number: str | None,
) -> str | None:
    for block in blocks:
        text = _normalize_spaces(block["text"])
        normalized = normalize_frame_number_candidate(text)
        if frame_number and normalized == frame_number:
            continue
        if _looks_like_label_model_name(text):
            return text

    color_index = content.find("颜色")
    text_before_color = content[:color_index] if color_index >= 0 else content
    if frame_number:
        text_before_color = re.sub(re.escape(frame_number), " ", text_before_color, flags=re.IGNORECASE)
    for match in re.finditer(r"[\u4e00-\u9fffA-Za-z]{1,10}\s*\d[A-Za-z0-9\-—_]{2,24}", text_before_color):
        candidate = _normalize_spaces(match.group(0).replace("—", "-").replace("_", "-"))
        if _looks_like_label_model_name(candidate):
            return candidate
    return None


def _looks_like_label_model_name(value: str) -> bool:
    if not value:
        return False
    if any(keyword in value for keyword in ("颜色", "产线", "日期", "车架", "VIN")):
        return False
    if re.fullmatch(r"[A-Z0-9\-\s]+", value):
        return False
    return bool(re.search(r"[\u4e00-\u9fff]", value) and re.search(r"\d", value))


def _extract_label_color(content: str, blocks: list[dict[str, Any]]) -> str | None:
    color_pattern = re.compile(r"颜色\s*[:：]?\s*([A-Za-z0-9\u4e00-\u9fff]{1,12})")
    match = color_pattern.search(content)
    if match:
        return _clean_label_color(match.group(1))
    for block in blocks:
        text = _normalize_spaces(block["text"])
        if "颜色" not in text:
            continue
        color = _clean_label_color(text.split("颜色", 1)[1])
        if color:
            return color
    return None


def _clean_label_color(value: str) -> str | None:
    cleaned = re.split(r"\s|日期|产线|车架|VIN", value.strip(), maxsplit=1)[0]
    cleaned = cleaned.strip(" :：，,。;；")
    return cleaned or None


def _extract_label_date(content: str) -> str | None:
    match = re.search(r"20\d{2}[-/.]\d{1,2}[-/.]\d{1,2}", content)
    if not match:
        return None
    return match.group(0).replace("/", "-").replace(".", "-")


def _extract_label_confidence(blocks: list[dict[str, Any]], frame_number: str | None) -> float | None:
    if frame_number:
        for block in blocks:
            if normalize_frame_number_candidate(block["text"]) == frame_number:
                confidence = block.get("confidence")
                return max(0.0, min(100.0, confidence)) if isinstance(confidence, float) else None
    confidences = [block["confidence"] for block in blocks if isinstance(block.get("confidence"), float)]
    if not confidences:
        return None
    return max(0.0, min(100.0, max(confidences)))


def _normalize_spaces(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _build_candidate(vehicle: Vehicle) -> AssistantStockInCandidate:
    return AssistantStockInCandidate(
        vehicle_id=vehicle.id,
        brand=vehicle.brand,
        model_name=vehicle.model_name,
        colors=[sku.color or "无颜色" for sku in vehicle.skus],
    )


def _build_create_vehicle_prefill(extraction: VehicleLabelExtraction) -> AssistantVehicleCreatePrefill:
    return AssistantVehicleCreatePrefill(
        model_name=extraction.model_name,
        color=extraction.color,
        vehicle_category="三轮车" if _looks_like_tricycle_model(extraction.model_name) else None,
    )


def _looks_like_tricycle_model(model_name: str | None) -> bool:
    normalized = model_name or ""
    return any(token in normalized for token in ("D5", "三开", "半棚", "全棚", "150"))


def _colors_match(system_color: str | None, extracted_color: str | None) -> bool:
    left = _normalize_color(system_color)
    right = _normalize_color(extracted_color)
    return bool(left and right and left == right)


def _normalize_color(value: str | None) -> str:
    return _normalize_match_text(value).replace("色", "")


def _normalize_match_text(value: str | None) -> str:
    if not value:
        return ""
    normalized = unicodedata.normalize("NFKC", value).upper()
    return re.sub(r"[^0-9A-Z\u4E00-\u9FFF]", "", normalized)


def _normalize_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _build_label_prompt() -> str:
    return (
        "你是电动车车辆标签识别助手。请只读取图片标签中真实可见的信息，不要猜测，不要补全。"
        "请输出 JSON，不要输出 Markdown。字段："
        "frame_number=车架号/VIN，model_name=车型名称，color=颜色，"
        "label_date=标签上的日期，confidence=0-100 的整体确认度，warnings=中文风险提示数组。"
        "如果字段看不清，返回 null。"
    )


def _image_bytes_to_data_url(image_bytes: bytes, content_type: str) -> str:
    encoded = base64.b64encode(image_bytes).decode("ascii")
    return f"data:{content_type};base64,{encoded}"


def _extract_assistant_message_content(body: dict[str, Any]) -> str | None:
    choices = body.get("choices")
    if not isinstance(choices, list) or not choices:
        return None
    first = choices[0]
    if not isinstance(first, dict):
        return None
    message = first.get("message")
    if not isinstance(message, dict):
        return None
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "\n".join(parts).strip() or None
    return None


def _parse_json_object_from_text(value: str | None) -> dict[str, Any]:
    if not value:
        return {}
    stripped = value.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
        stripped = re.sub(r"\s*```$", "", stripped)
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", stripped, flags=re.DOTALL)
        if not match:
            return {}
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError:
            return {}
    return parsed if isinstance(parsed, dict) else {}


def _coerce_optional_string(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    if not stripped or stripped.lower() == "null":
        return None
    return stripped


def _coerce_confidence(value: Any) -> float | None:
    try:
        confidence = float(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, min(100.0, confidence))


def _coerce_warning_list(value: Any) -> list[str]:
    if isinstance(value, str):
        stripped = value.strip()
        return [stripped] if stripped else []
    if not isinstance(value, list):
        return []
    warnings: list[str] = []
    for item in value:
        if isinstance(item, str) and item.strip():
            warnings.append(item.strip())
    return warnings
