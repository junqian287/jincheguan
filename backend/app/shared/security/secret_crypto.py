"""应用密钥等敏感配置的应用层对称加密。"""

from __future__ import annotations

import logging

from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger(__name__)

_SECRET_CIPHER_PREFIX = "cse1$"


def _fernet_instances() -> list[Fernet]:
    from app.shared.config.settings import settings

    raw = (settings.PII_FERNET_KEYS or "").strip()
    if not raw:
        return []
    keys: list[Fernet] = []
    for part in raw.split(","):
        token = part.strip().encode("ascii")
        if not token:
            continue
        keys.append(Fernet(token))
    return keys


def is_encrypted_secret_value(stored: str | None) -> bool:
    if stored is None:
        return False
    return stored.strip().startswith(_SECRET_CIPHER_PREFIX)


def encrypt_secret_value(plain: str | None) -> str | None:
    if plain is None:
        return None
    stripped = plain.strip()
    if not stripped:
        return None
    if is_encrypted_secret_value(stripped):
        return stripped
    ferns = _fernet_instances()
    if not ferns:
        return stripped
    token = ferns[0].encrypt(stripped.encode("utf-8")).decode("ascii")
    return f"{_SECRET_CIPHER_PREFIX}{token}"


def decrypt_secret_value(stored: str | None) -> str | None:
    if stored is None:
        return None
    stripped = stored.strip()
    if not stripped:
        return None
    if not stripped.startswith(_SECRET_CIPHER_PREFIX):
        return stripped
    blob = stripped[len(_SECRET_CIPHER_PREFIX) :].encode("ascii")
    ferns = _fernet_instances()
    if not ferns:
        logger.error("secret_decrypt_failed reason=missing_keys")
        raise RuntimeError("已加密的密钥无法解密：未配置 PII_FERNET_KEYS")
    for fernet in ferns:
        try:
            return fernet.decrypt(blob).decode("utf-8")
        except InvalidToken:
            continue
    logger.error("secret_decrypt_failed reason=invalid_token")
    raise ValueError("密钥解密失败，请确认 PII_FERNET_KEYS 与加密时一致")
