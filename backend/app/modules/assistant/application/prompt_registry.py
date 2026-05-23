ASSISTANT_MAIN_AGENT_PROMPT_VERSION = "main-agent-2026-05-23-3"
ASSISTANT_GENERAL_REPLY_PROMPT_VERSION = "general-reply-2026-05-23-1"
ASSISTANT_TOOL_SCHEMA_VERSION = "tool-schema-2026-05-23-3"


def assistant_prompt_versions() -> dict[str, str]:
    return {
        "main_agent": ASSISTANT_MAIN_AGENT_PROMPT_VERSION,
        "general_reply": ASSISTANT_GENERAL_REPLY_PROMPT_VERSION,
        "tool_schema": ASSISTANT_TOOL_SCHEMA_VERSION,
    }
