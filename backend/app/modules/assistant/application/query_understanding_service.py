from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.application.company_settings_service import get_effective_assistant_model_config
from app.modules.assistant.application.inventory_query_agent_service import (
    _normalize_match_text,
    _vehicle_name_aliases,
)
from app.modules.assistant.contracts.main_agent import AssistantIntent
from app.modules.catalog.domain.vehicle import Vehicle
from app.modules.identity.domain.user import User
from app.modules.procurement.application.vin_ocr_service import normalize_frame_number_candidate
from app.shared.config.settings import settings
from app.shared.llm import (
    anthropic_messages_endpoint,
    assistant_provider_chat_extra_body,
    chat_completions_endpoint,
)


_WRITE_TERMS = (
    "入库",
    "出库",
    "新增",
    "新建",
    "创建",
    "修改",
    "更新",
    "删除",
    "作废",
    "确认",
    "提交",
    "保存",
    "收款",
    "付款",
    "调整",
    "调拨",
    "盘点",
    "开单",
    "下单",
    "退货",
    "换货",
    "重置密码",
    "改密码",
    "设置权限",
)
_QUERY_TERMS = ("查", "查询", "看看", "多少", "几", "有没有", "还有", "库存", "状态", "价格", "总览")
_INVENTORY_TERMS = ("库存", "在库", "现车", "还有", "几台", "几辆", "多少台", "多少辆", "车架号")
_AVAILABILITY_TERMS = ("有没有", "有货", "有吗", "有么", "还有", "现车", "货", "可卖", "卖吗", "在卖")
_STORE_CONTEXT_TERMS = ("店里", "门店", "库里", "库房", "仓库")
_PRODUCT_TERMS = ("商品", "车型", "价格", "零售价", "批发价", "成本", "品牌", "电池", "电机", "规格", "参数")
_VEHICLE_STATUS_TERMS = ("车辆状态", "上牌", "车牌", "验车", "交付", "选号", "待办车辆", "客户车辆")
_FRAME_STATUS_TERMS = (
    "到哪一步",
    "到什么步骤",
    "什么步骤",
    "当前步骤",
    "现在步骤",
    "进度",
    "流程",
    "状态",
    "验车",
    "送验",
    "验回",
    "上牌",
    "选号",
    "交付",
)
_FRAME_INVENTORY_TERMS = (
    "库存",
    "在库",
    "库里",
    "仓库",
    "还有",
    "有没有",
    "有货",
    "在哪里",
    "在哪",
)
_FINANCE_TERMS = ("财务", "收入", "支出", "净收入", "未结清", "应收", "应付", "账户")
_OVERVIEW_TERMS = ("经营概况", "经营总览", "总览", "概览", "看板", "本月经营", "今日经营")
_HELP_TERMS = ("能做什么", "支持什么", "怎么用", "帮助", "功能")
_GREETING_TERMS = ("你好", "您好", "在吗", "嗨", "hello", "hi")
_SUPPORTED_INTENTS: set[str] = {
    "inventory_query",
    "product_query",
    "vehicle_status_query",
    "finance_query",
    "business_overview",
    "capability_help",
    "general_chat",
    "unknown",
}


@dataclass(frozen=True)
class AssistantUnderstanding:
    intent: AssistantIntent
    tool_name: str | None
    summary: str
    query_text: str | None = None
    source: str = "local"
    model: str = "local-fallback"
    provider: str = "local"


class AssistantQueryUnderstandingService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def understand(self, message: str) -> AssistantUnderstanding:
        guarded = _guardrail_understanding(message)
        if guarded is not None:
            return guarded

        deterministic = await self._understand_deterministically(message)
        if deterministic is not None:
            return deterministic

        model_understanding = await self._understand_with_model(message)
        if model_understanding is not None and model_understanding.intent != "unknown":
            return model_understanding

        return await self._understand_locally(message)

    async def _understand_deterministically(self, message: str) -> AssistantUnderstanding | None:
        frame_number = _extract_frame_number_subject(message)
        if frame_number is not None and _looks_like_frame_number_status_request(message):
            return AssistantUnderstanding(
                intent="vehicle_status_query",
                tool_name="business_query.answer_vehicle_status",
                summary="vehicle_status_frame_query",
                query_text=frame_number,
            )
        if not _looks_like_frame_number_inventory_request(message):
            return None
        catalog_subject = await self._extract_catalog_subject(message)
        return AssistantUnderstanding(
            intent="inventory_query",
            tool_name="inventory_query.answer_lookup",
            summary="inventory_frame_number_query",
            query_text=frame_number or catalog_subject or message,
        )

    async def _understand_with_model(self, message: str) -> AssistantUnderstanding | None:
        if not settings.ASSISTANT_MAIN_AGENT_ENABLED:
            return None
        try:
            config = await get_effective_assistant_model_config(
                self.db,
                owner_user_id=self.owner_user_id,
            )
        except Exception:
            return None
        if not config.api_key or not config.model:
            return None

        timeout_seconds = max(
            1.0,
            min(float(settings.ASSISTANT_MAIN_AGENT_TIMEOUT_SECONDS or 10.0), 10.0),
        )
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(timeout_seconds)) as client:
                if config.protocol == "anthropic":
                    response = await client.post(
                        anthropic_messages_endpoint(config.base_url),
                        json={
                            "model": config.model,
                            "messages": [{"role": "user", "content": _build_understanding_prompt(message)}],
                            "temperature": 0,
                            "max_tokens": 300,
                        },
                        headers={
                            "x-api-key": config.api_key,
                            "anthropic-version": "2023-06-01",
                            "Content-Type": "application/json",
                        },
                    )
                else:
                    payload: dict[str, Any] = {
                        "model": config.model,
                        "messages": [
                            {"role": "system", "content": _SYSTEM_PROMPT},
                            {"role": "user", "content": message},
                        ],
                        "temperature": 0,
                        "max_tokens": 300,
                    }
                    payload.update(assistant_provider_chat_extra_body(config.provider))
                    response = await client.post(
                        chat_completions_endpoint(config.base_url),
                        json=payload,
                        headers={
                            "Authorization": f"Bearer {config.api_key}",
                            "Content-Type": "application/json",
                        },
                    )
                response.raise_for_status()
        except httpx.HTTPError:
            return None

        content = _extract_message_content(response.json())
        parsed = _parse_json_object_from_text(content)
        if not parsed:
            return None
        return _understanding_from_payload(
            parsed,
            source="model",
            model=config.model or "unknown-model",
            provider=config.provider,
        )

    async def _understand_locally(self, message: str) -> AssistantUnderstanding:
        if _contains_any(message, _HELP_TERMS):
            return AssistantUnderstanding(intent="capability_help", tool_name=None, summary="capability_help")
        if _is_greeting(message):
            return AssistantUnderstanding(intent="general_chat", tool_name=None, summary="general_chat")
        if _contains_any(message, _OVERVIEW_TERMS):
            return AssistantUnderstanding(
                intent="business_overview",
                tool_name="business_overview.answer",
                summary="business_overview_query",
            )
        if _contains_any(message, _FINANCE_TERMS):
            return AssistantUnderstanding(
                intent="finance_query",
                tool_name="finance_query.answer",
                summary="finance_query",
            )
        if _contains_any(message, _VEHICLE_STATUS_TERMS):
            return AssistantUnderstanding(
                intent="vehicle_status_query",
                tool_name="business_query.answer_vehicle_status",
                summary="vehicle_status_query",
            )

        catalog_subject = await self._extract_catalog_subject(message)
        if _looks_like_inventory_query(message, catalog_subject):
            return AssistantUnderstanding(
                intent="inventory_query",
                tool_name="inventory_query.answer_lookup",
                summary="inventory_query",
                query_text=catalog_subject or message,
            )
        if _contains_any(message, _PRODUCT_TERMS):
            return AssistantUnderstanding(
                intent="product_query",
                tool_name="business_query.answer_product_info",
                summary="product_query",
                query_text=catalog_subject or message,
            )
        return AssistantUnderstanding(intent="unknown", tool_name=None, summary="unsupported_query")

    async def _extract_catalog_subject(self, message: str) -> str | None:
        vehicles = await self._load_vehicle_catalog()
        normalized_message = _normalize_match_text(message)
        candidates: list[str] = []
        for vehicle in vehicles:
            for value in _vehicle_match_values(vehicle):
                normalized_value = _normalize_match_text(value)
                if not normalized_value:
                    continue
                if normalized_value in normalized_message:
                    candidates.append(normalized_value)
                for alias in _vehicle_name_aliases(normalized_value):
                    if alias and alias in normalized_message:
                        candidates.append(alias)
        if not candidates:
            return None
        candidates.sort(key=len, reverse=True)
        return candidates[0]

    async def _load_vehicle_catalog(self) -> list[Vehicle]:
        result = await self.db.execute(
            select(Vehicle).where(
                Vehicle.owner_user_id == self.owner_user_id,
                Vehicle.product_type == "整车",
            )
        )
        return list(result.scalars().all())


_SYSTEM_PROMPT = (
    "你是电动车门店 ERP 的查询理解层。你只负责把用户原话转成结构化查询意图，"
    "不要回答业务结果，不要编造库存、价格、客户或单据信息。\n"
    "只输出 JSON，字段为：intent、subject、summary。\n"
    "intent 只能是 inventory_query、product_query、vehicle_status_query、finance_query、"
    "business_overview、capability_help、general_chat、unknown。\n"
    "subject 是用户真正想查的车型、商品、车架号、颜色或对象关键词；"
    "要去掉“店里、库里、帮我看看、有没有货、多少辆”等问句词。没有则返回 null。\n"
    "示例：店里有红果吗？ => {\"intent\":\"inventory_query\",\"subject\":\"红果\",\"summary\":\"inventory_availability\"}\n"
    "示例：红果多少钱？ => {\"intent\":\"product_query\",\"subject\":\"红果\",\"summary\":\"product_price\"}"
)


def _build_understanding_prompt(message: str) -> str:
    return f"{_SYSTEM_PROMPT}\n\n用户原话：{message}"


def _guardrail_understanding(message: str) -> AssistantUnderstanding | None:
    if _is_write_like(message):
        return AssistantUnderstanding(
            intent="capability_help",
            tool_name=None,
            summary="write_request_refused",
        )
    return None


def _understanding_from_payload(
    payload: dict[str, Any],
    *,
    source: str,
    model: str,
    provider: str,
) -> AssistantUnderstanding | None:
    raw_intent = str(payload.get("intent") or "").strip()
    if raw_intent not in _SUPPORTED_INTENTS:
        return None
    intent = raw_intent  # type: ignore[assignment]
    subject = _coerce_optional_text(payload.get("subject"))
    summary = _coerce_optional_text(payload.get("summary")) or raw_intent
    return AssistantUnderstanding(
        intent=intent,
        tool_name=_tool_name_for_intent(intent),
        summary=summary,
        query_text=subject,
        source=source,
        model=model,
        provider=provider,
    )


def _tool_name_for_intent(intent: AssistantIntent) -> str | None:
    if intent == "inventory_query":
        return "inventory_query.answer_lookup"
    if intent == "product_query":
        return "business_query.answer_product_info"
    if intent == "vehicle_status_query":
        return "business_query.answer_vehicle_status"
    if intent == "business_overview":
        return "business_overview.answer"
    if intent == "finance_query":
        return "finance_query.answer"
    return None


def _looks_like_inventory_query(message: str, catalog_subject: str | None) -> bool:
    if _contains_any(message, _INVENTORY_TERMS) or _looks_like_frame_number(message):
        return True
    if _looks_like_store_inventory_question(message):
        return True
    if catalog_subject and (_contains_any(message, _AVAILABILITY_TERMS) or _contains_any(message, _QUERY_TERMS)):
        return True
    return False


def _is_write_like(message: str) -> bool:
    if not _contains_any(message, _WRITE_TERMS):
        return False
    if _contains_any(message, _QUERY_TERMS) and any(term in message for term in ("入库单", "出库单", "退货单", "换货单")):
        return False
    return True


def _contains_any(message: str, terms: tuple[str, ...]) -> bool:
    lowered = message.lower()
    return any(term.lower() in lowered for term in terms)


def _is_greeting(message: str) -> bool:
    normalized = message.lower().strip(" ，。！？!?")
    return normalized in _GREETING_TERMS


def _looks_like_frame_number(message: str) -> bool:
    compact = re.sub(r"[^0-9A-Za-z]", "", message).upper()
    return len(compact) >= 10 and bool(re.search(r"[A-Z]", compact)) and bool(re.search(r"\d", compact))


def _extract_frame_number_subject(message: str) -> str | None:
    candidate = normalize_frame_number_candidate(message)
    if not candidate or len(candidate) < 10:
        return None
    if not re.search(r"[A-Z]", candidate) or not re.search(r"\d", candidate):
        return None
    return candidate


def _looks_like_frame_number_status_request(message: str) -> bool:
    if _extract_frame_number_subject(message) is None:
        return False
    return _contains_any(message, _FRAME_STATUS_TERMS)


def _looks_like_frame_number_inventory_request(message: str) -> bool:
    upper = message.upper()
    has_frame_word = "车架号" in message or "车架" in message or "VIN" in upper
    frame_number = _extract_frame_number_subject(message)
    if frame_number is not None:
        return _contains_any(message, _FRAME_INVENTORY_TERMS)
    return has_frame_word


def _looks_like_store_inventory_question(message: str) -> bool:
    if not _contains_any(message, _STORE_CONTEXT_TERMS):
        return False
    if "有没有" in message:
        return True
    return "有" in message and any(mark in message for mark in ("吗", "么", "?", "？"))


def _vehicle_match_values(vehicle: Vehicle) -> list[str | None]:
    return [
        vehicle.model_name,
        vehicle.compatible_model,
        vehicle.brand,
        f"{vehicle.brand}{vehicle.model_name}",
    ]


def _extract_message_content(body: dict[str, Any]) -> str | None:
    choices = body.get("choices")
    if isinstance(choices, list) and choices:
        first = choices[0]
        if isinstance(first, dict):
            message = first.get("message")
            if isinstance(message, dict):
                content = message.get("content")
                if isinstance(content, str):
                    return content
    content = body.get("content")
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "\n".join(parts) if parts else None
    if isinstance(content, str):
        return content
    return None


def _parse_json_object_from_text(text: str | None) -> dict[str, Any] | None:
    if not text:
        return None
    stripped = text.strip()
    try:
        value = json.loads(stripped)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", stripped, flags=re.DOTALL)
        if not match:
            return None
        try:
            value = json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
    return value if isinstance(value, dict) else None


def _coerce_optional_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
