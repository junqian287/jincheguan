import asyncio
import base64
import json
import logging
import re
import unicodedata
from dataclasses import dataclass
from io import BytesIO
from typing import Any

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.application.company_settings_service import get_effective_assistant_api_key
from app.modules.catalog.domain.vehicle import Vehicle
from app.modules.identity.domain.user import User
from app.modules.procurement.contracts.vin_ocr import (
    StockInVinOcrAssistResult,
    StockInVinOcrResult,
)
from app.modules.procurement.domain.stock_in import VehicleUnit
from app.shared.config.settings import settings
from app.shared.web.exceptions import BadRequestError

logger = logging.getLogger(__name__)

LOW_CONFIDENCE_THRESHOLD = 80.0
COMMON_FRAME_NUMBER_LENGTHS = {15, 17}


@dataclass(frozen=True)
class VinOcrProviderResult:
    request_id: str | None
    raw_vin: str | None
    confidence: float | None
    raw_data: dict[str, Any]


@dataclass(frozen=True)
class VinOcrAssistantProviderResult:
    request_id: str | None
    raw_text: str | None
    suggested_vin: str | None
    confidence: float | None
    warnings: list[str]


class AliyunVinOcrClient:
    def recognize(self, image_bytes: bytes) -> VinOcrProviderResult:
        if not settings.ALIYUN_OCR_ACCESS_KEY_ID or not settings.ALIYUN_OCR_ACCESS_KEY_SECRET:
            raise BadRequestError("OCR 服务尚未配置 AccessKey")

        from Tea.exceptions import TeaException
        from alibabacloud_ocr_api20210707.client import Client as OcrClient
        from alibabacloud_ocr_api20210707.models import RecognizeCarVinCodeRequest
        from alibabacloud_tea_openapi.models import Config
        from alibabacloud_tea_util.models import RuntimeOptions

        client = OcrClient(
            Config(
                access_key_id=settings.ALIYUN_OCR_ACCESS_KEY_ID,
                access_key_secret=settings.ALIYUN_OCR_ACCESS_KEY_SECRET,
                endpoint=settings.ALIYUN_OCR_ENDPOINT,
            )
        )
        request = RecognizeCarVinCodeRequest(body=BytesIO(image_bytes))
        runtime = RuntimeOptions(
            connect_timeout=settings.ALIYUN_OCR_CONNECT_TIMEOUT_MS,
            read_timeout=settings.ALIYUN_OCR_READ_TIMEOUT_MS,
            autoretry=True,
            max_attempts=2,
        )

        try:
            response = client.recognize_car_vin_code_with_options(request, runtime)
        except TeaException as exc:
            logger.warning(
                "aliyun_vin_ocr_failed code=%s message=%s",
                getattr(exc, "code", None),
                getattr(exc, "message", None),
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="OCR 服务调用失败，请稍后重试",
            ) from exc
        except Exception as exc:
            logger.warning("aliyun_vin_ocr_unexpected_error", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="OCR 服务调用失败，请稍后重试",
            ) from exc

        body = response.body
        code = body.code if body else None
        if code and code.upper() not in {"OK", "SUCCESS"}:
            logger.warning(
                "aliyun_vin_ocr_rejected code=%s request_id=%s message=%s",
                code,
                body.request_id if body else None,
                body.message if body else None,
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="OCR 服务未能完成识别，请稍后重试",
            )

        raw_data = _parse_response_data(body.data if body else None)
        return VinOcrProviderResult(
            request_id=body.request_id if body else None,
            raw_vin=_extract_vin(raw_data),
            confidence=_extract_confidence(raw_data),
            raw_data=raw_data,
        )


class DashScopeVinAssistantClient:
    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key

    async def review(
        self,
        *,
        image_bytes: bytes,
        content_type: str,
        ocr_vin: str | None,
        normalized_vin: str | None,
        ocr_confidence: float | None,
        ocr_warnings: list[str],
    ) -> VinOcrAssistantProviderResult:
        api_key = self.api_key
        if not api_key:
            raise BadRequestError("AI 复核服务尚未配置 API Key")

        image_url = _image_bytes_to_data_url(image_bytes, content_type)
        prompt = _build_assistant_prompt(
            ocr_vin=ocr_vin,
            normalized_vin=normalized_vin,
            ocr_confidence=ocr_confidence,
            ocr_warnings=ocr_warnings,
        )
        payload = {
            "model": settings.VIN_OCR_ASSIST_MODEL,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": image_url}},
                        {"type": "text", "text": prompt},
                    ],
                },
            ],
            "temperature": 0,
            "max_tokens": 512,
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
            logger.warning("dashscope_vin_assist_failed", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="AI 复核服务调用失败，请人工确认",
            ) from exc

        body = response.json()
        content = _extract_assistant_message_content(body)
        parsed = _parse_json_object_from_text(content)
        return VinOcrAssistantProviderResult(
            request_id=body.get("id") if isinstance(body.get("id"), str) else None,
            raw_text=content,
            suggested_vin=_coerce_optional_string(parsed.get("suggested_vin")),
            confidence=_coerce_confidence(parsed.get("confidence")),
            warnings=_coerce_warning_list(parsed.get("warnings")),
        )


class StockInVinOcrService:
    def __init__(
        self,
        db: AsyncSession,
        current_user: User,
        client: AliyunVinOcrClient | None = None,
        assistant_client: DashScopeVinAssistantClient | None = None,
    ) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id
        self.client = client or AliyunVinOcrClient()
        self.assistant_client = assistant_client or DashScopeVinAssistantClient()

    async def recognize(self, image_bytes: bytes, content_type: str) -> StockInVinOcrResult:
        provider_result = await asyncio.to_thread(self.client.recognize, image_bytes)
        normalized_vin = normalize_frame_number_candidate(provider_result.raw_vin)
        duplicate_order_no = await self._find_duplicate_order_no(normalized_vin)
        is_duplicate = duplicate_order_no is not None
        warnings = _build_warnings(
            raw_vin=provider_result.raw_vin,
            normalized_vin=normalized_vin,
            confidence=provider_result.confidence,
            is_duplicate=is_duplicate,
        )
        can_apply = bool(normalized_vin) and not is_duplicate and not _has_blocking_warning(warnings)
        assistant_result = await self._review_with_assistant_if_needed(
            image_bytes=image_bytes,
            content_type=content_type,
            raw_vin=provider_result.raw_vin,
            normalized_vin=normalized_vin,
            confidence=provider_result.confidence,
            warnings=warnings,
            can_apply=can_apply,
        )

        return StockInVinOcrResult(
            request_id=provider_result.request_id,
            raw_vin=provider_result.raw_vin,
            normalized_vin=normalized_vin,
            confidence=provider_result.confidence,
            is_duplicate=is_duplicate,
            duplicate_order_no=duplicate_order_no,
            can_apply=can_apply,
            needs_review=not can_apply,
            warnings=warnings,
            assistant_result=assistant_result,
        )

    async def _find_duplicate_order_no(self, frame_number: str | None) -> str | None:
        if not frame_number:
            return None

        stmt = (
            select(VehicleUnit)
            .join(Vehicle, Vehicle.id == VehicleUnit.vehicle_id)
            .where(
                VehicleUnit.frame_number == frame_number,
                Vehicle.owner_user_id == self.owner_user_id,
            )
        )
        result = await self.db.execute(stmt)
        unit = result.scalar_one_or_none()
        if unit is None:
            return None
        return unit.order_no

    async def _review_with_assistant_if_needed(
        self,
        *,
        image_bytes: bytes,
        content_type: str,
        raw_vin: str | None,
        normalized_vin: str | None,
        confidence: float | None,
        warnings: list[str],
        can_apply: bool,
    ) -> StockInVinOcrAssistResult | None:
        if can_apply or not settings.VIN_OCR_ASSIST_ENABLED:
            return None
        if not _has_visual_review_warning(warnings):
            return None
        api_key = await get_effective_assistant_api_key(self.db, owner_user_id=self.owner_user_id)
        if not api_key:
            return None
        setattr(self.assistant_client, "api_key", api_key)

        try:
            provider_result = await self.assistant_client.review(
                image_bytes=image_bytes,
                content_type=content_type,
                ocr_vin=raw_vin,
                normalized_vin=normalized_vin,
                ocr_confidence=confidence,
                ocr_warnings=warnings,
            )
        except HTTPException as exc:
            return StockInVinOcrAssistResult(
                model=settings.VIN_OCR_ASSIST_MODEL,
                warnings=[str(exc.detail)],
            )

        assistant_normalized_vin = normalize_frame_number_candidate(provider_result.suggested_vin)
        assistant_duplicate_order_no = await self._find_duplicate_order_no(assistant_normalized_vin)
        assistant_is_duplicate = assistant_duplicate_order_no is not None
        assistant_warnings = _build_warnings(
            raw_vin=provider_result.suggested_vin,
            normalized_vin=assistant_normalized_vin,
            confidence=provider_result.confidence,
            is_duplicate=assistant_is_duplicate,
        )
        assistant_warnings.extend(provider_result.warnings)
        assistant_can_apply = (
            bool(assistant_normalized_vin)
            and not assistant_is_duplicate
            and not _has_blocking_warning(assistant_warnings)
            and not provider_result.warnings
        )
        return StockInVinOcrAssistResult(
            model=settings.VIN_OCR_ASSIST_MODEL,
            request_id=provider_result.request_id,
            raw_text=provider_result.raw_text,
            suggested_vin=provider_result.suggested_vin,
            normalized_vin=assistant_normalized_vin,
            confidence=provider_result.confidence,
            is_duplicate=assistant_is_duplicate,
            duplicate_order_no=assistant_duplicate_order_no,
            can_apply=assistant_can_apply,
            needs_review=not assistant_can_apply,
            warnings=assistant_warnings,
        )


def normalize_frame_number_candidate(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = unicodedata.normalize("NFKC", value).upper()
    normalized = re.sub(r"[^A-Z0-9]", "", normalized)
    return normalized or None


def _parse_response_data(value: str | dict[str, Any] | None) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    try:
        parsed = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _extract_vin(data: dict[str, Any]) -> str | None:
    nested_data = data.get("data")
    if isinstance(nested_data, dict):
        for key in ("vinCode", "vin码", "vin 码", "VIN码", "VIN 码"):
            value = nested_data.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()

    for item in data.get("prism_keyValueInfo") or []:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key") or "").lower()
        if "vin" not in key and "车架" not in key:
            continue
        value = item.get("value")
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _extract_confidence(data: dict[str, Any]) -> float | None:
    candidates: list[float] = []
    for item in data.get("prism_keyValueInfo") or []:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key") or "").lower()
        if "vin" not in key and "车架" not in key:
            continue
        prob = item.get("valueProb")
        try:
            candidates.append(float(prob))
        except (TypeError, ValueError):
            continue
    if not candidates:
        return None
    return max(0.0, min(100.0, max(candidates)))


def _build_warnings(
    *,
    raw_vin: str | None,
    normalized_vin: str | None,
    confidence: float | None,
    is_duplicate: bool,
) -> list[str]:
    warnings: list[str] = []
    if not raw_vin or not normalized_vin:
        warnings.append("未识别到车架号")
        return warnings
    if len(normalized_vin) not in COMMON_FRAME_NUMBER_LENGTHS:
        warnings.append("车架号长度不是常见的 15 或 17 位，请人工确认")
    if confidence is not None and confidence < LOW_CONFIDENCE_THRESHOLD:
        warnings.append("OCR 置信度较低，请人工确认")
    if is_duplicate:
        warnings.append("车架号已存在，请勿重复入库")
    return warnings


def _has_blocking_warning(warnings: list[str]) -> bool:
    return any(
        warning.startswith("未识别到")
        or warning.startswith("车架号长度")
        or warning.startswith("OCR 置信度")
        or warning.startswith("车架号已存在")
        for warning in warnings
    )


def _has_visual_review_warning(warnings: list[str]) -> bool:
    return any(
        warning.startswith("未识别到")
        or warning.startswith("车架号长度")
        or warning.startswith("OCR 置信度")
        for warning in warnings
    )


def _image_bytes_to_data_url(image_bytes: bytes, content_type: str) -> str:
    encoded = base64.b64encode(image_bytes).decode("ascii")
    return f"data:{content_type};base64,{encoded}"


def _build_assistant_prompt(
    *,
    ocr_vin: str | None,
    normalized_vin: str | None,
    ocr_confidence: float | None,
    ocr_warnings: list[str],
) -> str:
    return (
        "你是车辆 VIN/车架号照片复核助手。请复核这张车辆车架号/VIN 照片。\n"
        "要求：\n"
        "1. 只读取图片中真实可见的车辆金属铭牌、车身刻印或贴标上的车架号/VIN，不要根据常识补全。\n"
        "2. 如果看不清、被遮挡、反光严重或无法确定，suggested_vin 必须为 null。\n"
        "3. 如果能确定，suggested_vin 只保留英文字母和数字，并转为大写。\n"
        "4. confidence 用 0-100 表示你的确认程度。\n"
        "5. warnings 用中文短句说明风险；没有风险返回空数组。\n"
        "6. 只能输出 JSON，不要输出 Markdown。\n\n"
        "已有 OCR 结果：\n"
        f"- raw_vin: {ocr_vin or 'null'}\n"
        f"- normalized_vin: {normalized_vin or 'null'}\n"
        f"- confidence: {ocr_confidence if ocr_confidence is not None else 'null'}\n"
        f"- warnings: {json.dumps(ocr_warnings, ensure_ascii=False)}\n\n"
        "输出 JSON 格式："
        '{"suggested_vin": string|null, "confidence": number|null, "warnings": string[]}'
    )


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
            if isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str):
                    parts.append(text)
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
        if not isinstance(item, str):
            continue
        stripped = item.strip()
        if stripped:
            warnings.append(stripped)
    return warnings


async def read_vin_ocr_image_bytes(
    *,
    filename: str | None,
    content_type: str | None,
    read_chunk,
) -> bytes:
    if not (filename or "").strip():
        raise BadRequestError("文件名不能为空")

    allowed_types = {
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/bmp",
        "image/gif",
        "image/tiff",
    }
    normalized_content_type = (content_type or "").strip().lower()
    if normalized_content_type not in allowed_types:
        raise BadRequestError("仅支持 JPG、PNG、WebP、BMP、GIF 或 TIFF 图片")

    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await read_chunk(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > settings.ALIYUN_OCR_IMAGE_MAX_BYTES:
            raise BadRequestError(
                f"图片大小不能超过 {settings.ALIYUN_OCR_IMAGE_MAX_BYTES // 1024 // 1024}MB"
            )
        chunks.append(chunk)
    if total == 0:
        raise BadRequestError("图片内容不能为空")
    return b"".join(chunks)
