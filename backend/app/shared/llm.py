from dataclasses import dataclass
from typing import Literal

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
