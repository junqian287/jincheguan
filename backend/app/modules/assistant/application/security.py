from __future__ import annotations

import re
from typing import Any

from app.shared.security.pii_redaction import redact_embedded_pii
from app.shared.security.secret_crypto import decrypt_secret_value, encrypt_secret_value


SENSITIVE_VALUE = "***"

_SENSITIVE_KEY_TERMS = (
    "password",
    "passwd",
    "pwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "access_key",
    "current_password",
    "new_password",
    "密码",
    "口令",
    "密钥",
)

_LABELED_SECRET_PATTERN = re.compile(
    r"(?P<label>(?:当前密码|新密码|初始密码|密码|口令|password|passwd|pwd)\s*[:：=]\s*)"
    r"(?P<secret>[^\s,，;；。]+)",
    flags=re.IGNORECASE,
)

_FREE_TEXT_KEYS = {
    "message",
    "summary",
    "remark",
    "remarks",
    "note",
    "notes",
    "description",
    "content",
    "text",
    "query",
    "confirmation_message",
    "user_message",
}

_TASK_CONTEXT_SECRET_KEYS = {
    "phone",
    "mobile",
    "contact_phone",
    "id_card",
    "id_card_number",
    "id_card_front_key",
    "id_card_back_key",
    "id_card_front_url",
    "id_card_back_url",
    "bank_account",
}


def contains_sensitive_value(value: Any) -> bool:
    if isinstance(value, dict):
        for key, item in value.items():
            if _is_sensitive_key(str(key)) and item not in (None, "", [], {}):
                return True
            if contains_sensitive_value(item):
                return True
        return False
    if isinstance(value, list):
        return any(contains_sensitive_value(item) for item in value)
    if isinstance(value, str):
        return bool(_LABELED_SECRET_PATTERN.search(value))
    return False


def redact_sensitive_data(value: Any, *, _key: str | None = None) -> Any:
    if isinstance(value, dict):
        redacted: dict[str, Any] = {}
        for key, item in value.items():
            if _is_sensitive_key(str(key)) and item not in (None, "", [], {}):
                redacted[key] = SENSITIVE_VALUE
            else:
                redacted[key] = redact_sensitive_data(item, _key=str(key))
        return redacted
    if isinstance(value, list):
        return [redact_sensitive_data(item, _key=_key) for item in value]
    if isinstance(value, str):
        if _is_free_text_key(_key):
            return redact_sensitive_text(value)
        return _redact_labeled_secrets(value)
    return value


def redact_sensitive_text(value: str) -> str:
    if not value:
        return value
    redacted = _redact_labeled_secrets(value)
    return redact_embedded_pii(redacted)


def protect_task_context_payload(payload: dict[str, Any]) -> dict[str, Any]:
    return _transform_task_context_secrets(redact_sensitive_data(payload), encrypt=True)


def reveal_task_context_payload(payload: Any) -> Any:
    return _transform_task_context_secrets(payload, encrypt=False)


def _is_sensitive_key(key: str) -> bool:
    normalized = key.strip().lower()
    return any(term in normalized for term in _SENSITIVE_KEY_TERMS)


def _is_free_text_key(key: str | None) -> bool:
    if key is None:
        return False
    normalized = key.strip().lower()
    return normalized in _FREE_TEXT_KEYS or normalized.endswith("_message")


def _redact_labeled_secrets(value: str) -> str:
    return _LABELED_SECRET_PATTERN.sub(
        lambda match: f"{match.group('label')}{SENSITIVE_VALUE}",
        value,
    )


def _transform_task_context_secrets(value: Any, *, encrypt: bool, _key: str | None = None) -> Any:
    if isinstance(value, dict):
        return {
            key: _transform_task_context_secrets(item, encrypt=encrypt, _key=str(key))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_transform_task_context_secrets(item, encrypt=encrypt, _key=_key) for item in value]
    if isinstance(value, str) and _is_task_context_secret_key(_key) and value:
        return encrypt_secret_value(value) if encrypt else decrypt_secret_value(value)
    return value


def _is_task_context_secret_key(key: str | None) -> bool:
    if key is None:
        return False
    return key.strip().lower() in _TASK_CONTEXT_SECRET_KEYS
