from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass, field
from typing import Any

import httpx
from fastapi import HTTPException, status

from app.shared.config.settings import settings
from app.shared.llm import (
    AssistantModelConfig,
    assistant_provider_chat_extra_body,
    chat_completions_endpoint,
)
from app.shared.web.exceptions import BadRequestError


@dataclass
class MobileLabelModelResult:
    request_id: str | None = None
    raw_text: str | None = None
    fields: dict[str, Any] = field(default_factory=dict)
    confidence: dict[str, Any] = field(default_factory=dict)
    corrections: list[Any] = field(default_factory=list)
    warnings: list[Any] = field(default_factory=list)


class MobileLabelModelClient:
    def __init__(self, config: AssistantModelConfig | None = None) -> None:
        self.config = config

    async def recognize(self, *, image_bytes: bytes, content_type: str) -> MobileLabelModelResult:
        config = self.config
        if config is None or not config.api_key:
            raise BadRequestError("多模态识别服务尚未配置 API Key")
        if not config.model:
            raise BadRequestError("多模态识别服务尚未配置模型")
        if config.protocol != "openai_compatible":
            raise BadRequestError("手机标签识别暂只支持 OpenAI-compatible 多模态模型")

        image_url = _image_bytes_to_data_url(image_bytes, content_type)
        payload: dict[str, Any] = {
            "model": config.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": image_url}},
                        {"type": "text", "text": _build_prompt()},
                    ],
                }
            ],
            "temperature": 0,
            "max_tokens": 800,
        }
        payload.update(assistant_provider_chat_extra_body(config.provider))

        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(settings.MOBILE_LABEL_RECOGNITION_TIMEOUT_SECONDS)
            ) as client:
                response = await client.post(
                    chat_completions_endpoint(config.base_url),
                    headers={
                        "Authorization": f"Bearer {config.api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="多模态识别服务调用失败，请人工录入",
            ) from exc

        body = response.json()
        content = _extract_message_content(body)
        parsed = _parse_json_object_from_text(content)
        return MobileLabelModelResult(
            request_id=body.get("id") if isinstance(body.get("id"), str) else None,
            raw_text=_coerce_optional_string(parsed.get("raw_text")) or content,
            fields=parsed.get("fields") if isinstance(parsed.get("fields"), dict) else {},
            confidence=parsed.get("confidence") if isinstance(parsed.get("confidence"), dict) else {},
            corrections=parsed.get("corrections") if isinstance(parsed.get("corrections"), list) else [],
            warnings=parsed.get("warnings") if isinstance(parsed.get("warnings"), list) else [],
        )


def _build_prompt() -> str:
    return (
        "你是电动车门店入库标签识别助手。请只读取图片中真实可见的车辆标签文字，"
        "重点识别一维条形码下方或二维码旁边附近的车型、颜色、车架号。\n"
        "要求：\n"
        "1. 不要解析右侧二维码内容，不要根据常识编造图片里看不到的信息。\n"
        "2. 车架号通常是顶部一维条形码下方的英文字母数字串；frame_number 只保留英文字母和数字并转大写，看不清则返回 null。\n"
        "3. 车型名称通常是车架号下面、颜色行上面的完整一行；不要把车型前缀拆成品牌，整行都放入 model_name。\n"
        "4. 颜色只读取“颜色”后面的值。\n"
        "5. brand 默认返回 null；只有图片中明确出现独立品牌字段时才填写，不要从车型名称推断品牌。\n"
        "6. 忽略生产线、日期、印章、星标和其他入库暂不用字段。\n"
        "7. 可以对容易混淆的字符做谨慎纠错，例如 O/0、I/1，但必须写入 corrections。\n"
        "8. confidence 每个字段用 0 到 1 的数字表示确认程度。\n"
        "9. 只能输出 JSON，不要输出 Markdown。\n\n"
        "输出 JSON 格式："
        '{"raw_text": string|null, "fields": {"brand": string|null, "model_name": string|null, '
        '"color": string|null, "frame_number": string|null}, "confidence": {"brand": number|null, '
        '"model_name": number|null, "color": number|null, "frame_number": number|null}, '
        '"corrections": string[], "warnings": string[]}'
    )


def _image_bytes_to_data_url(image_bytes: bytes, content_type: str) -> str:
    encoded = base64.b64encode(image_bytes).decode("ascii")
    return f"data:{content_type};base64,{encoded}"


def _extract_message_content(body: dict[str, Any]) -> str | None:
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
    return stripped or None
