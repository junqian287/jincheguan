from dataclasses import dataclass
from typing import Any, Literal

from app.shared.config.settings import settings


AssistantProvider = Literal["dashscope", "deepseek", "kimi", "claude", "custom_openai"]
AssistantProviderProtocol = Literal["openai_compatible", "anthropic"]


@dataclass(frozen=True)
class AssistantModelConfig:
    api_key: str | None
    provider: AssistantProvider
    base_url: str
    model: str | None
    protocol: AssistantProviderProtocol


def normalize_assistant_provider(value: str | None) -> AssistantProvider:
    normalized = (value or "dashscope").strip().lower()
    if normalized in {"dashscope", "deepseek", "kimi", "claude", "custom_openai"}:
        return normalized  # type: ignore[return-value]
    return "custom_openai"


def assistant_provider_protocol(provider: AssistantProvider) -> AssistantProviderProtocol:
    if provider == "claude":
        return "anthropic"
    return "openai_compatible"


def assistant_provider_chat_extra_body(provider: AssistantProvider) -> dict[str, object]:
    if provider == "dashscope":
        return {"enable_thinking": False}
    return {}


def format_assistant_provider_http_error(
    *,
    provider: AssistantProvider,
    status_code: int,
    payload: Any,
    text: str,
    api_key: str | None,
) -> str:
    detail = extract_assistant_provider_error_detail(payload=payload, text=text, api_key=api_key)
    if detail:
        return f"{provider} 返回 {status_code}：{detail}"
    return f"{provider} 返回 {status_code}"


def extract_assistant_provider_error_detail(
    *,
    payload: Any,
    text: str,
    api_key: str | None,
) -> str | None:
    detail: str | None = None
    if isinstance(payload, dict):
        detail = _extract_error_text_from_payload(payload)
    if not detail:
        normalized_text = text.strip()
        detail = normalized_text or None
    if not detail:
        return None
    return sanitize_assistant_provider_error_detail(detail, api_key=api_key)


def sanitize_assistant_provider_error_detail(detail: str, *, api_key: str | None) -> str:
    sanitized = detail
    if api_key:
        sanitized = sanitized.replace(api_key, mask_secret_preview(api_key))
    sanitized = " ".join(sanitized.split())
    if len(sanitized) <= 240:
        return sanitized
    return sanitized[:237].rstrip() + "..."


def mask_secret_preview(value: str | None) -> str:
    if not value:
        return "***"
    if len(value) <= 4:
        return "***"
    return f"***{value[-4:]}"


def _extract_error_text_from_payload(payload: dict[str, Any]) -> str | None:
    candidates: list[str] = []
    error = payload.get("error")
    if isinstance(error, dict):
        for key in ("code", "type", "message"):
            value = error.get(key)
            if value:
                candidates.append(str(value))
    elif isinstance(error, str):
        candidates.append(error)

    for key in ("code", "message", "request_id"):
        value = payload.get(key)
        if value:
            candidates.append(str(value))

    seen: set[str] = set()
    cleaned: list[str] = []
    for candidate in candidates:
        normalized = candidate.strip()
        if not normalized or normalized in seen:
            continue
        cleaned.append(normalized)
        seen.add(normalized)
    if not cleaned:
        return None
    return " / ".join(cleaned)


def default_assistant_provider_base_url(provider: AssistantProvider) -> str:
    if provider == "deepseek":
        return "https://api.deepseek.com"
    if provider == "kimi":
        return "https://api.moonshot.cn/v1"
    if provider == "claude":
        return "https://api.anthropic.com"
    if provider == "custom_openai":
        return (settings.ASSISTANT_MAIN_AGENT_BASE_URL or settings.DASHSCOPE_BASE_URL).rstrip("/")
    return (settings.ASSISTANT_MAIN_AGENT_BASE_URL or settings.DASHSCOPE_BASE_URL).rstrip("/")


def default_assistant_provider_model(provider: AssistantProvider) -> str | None:
    if provider == "deepseek":
        return "deepseek-v4-flash"
    if provider == "kimi":
        return "kimi-k2.5"
    if provider == "claude":
        return "claude-sonnet-4-6"
    return settings.ASSISTANT_MAIN_AGENT_MODEL


def chat_completions_endpoint(base_url: str) -> str:
    return base_url.rstrip("/") + "/chat/completions"


def anthropic_messages_endpoint(base_url: str) -> str:
    normalized = base_url.rstrip("/")
    if normalized.endswith("/v1"):
        return normalized + "/messages"
    return normalized + "/v1/messages"


def assistant_main_agent_base_url() -> str:
    return (settings.ASSISTANT_MAIN_AGENT_BASE_URL or settings.DASHSCOPE_BASE_URL).rstrip("/")


def assistant_main_agent_chat_completions_endpoint() -> str:
    return chat_completions_endpoint(assistant_main_agent_base_url())
