"""往来对象身份证号等 PII 字段的应用层对称加密（Fernet）。

- 密文前缀 ``cfe1$`` 用于区分历史明文与密文。
- ``PII_FERNET_KEYS`` 支持逗号分隔多钥：首钥用于加密，全部用于解密（便于轮换）。
- 未配置密钥时：写入保持明文（仅开发/本地）；生产环境由 ``Settings`` 强制要求配置。
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from cryptography.fernet import Fernet, InvalidToken

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

_ID_CARD_CIPHER_PREFIX = "cfe1$"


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


def is_encrypted_id_card_number(stored: str | None) -> bool:
    if stored is None:
        return False
    return stored.strip().startswith(_ID_CARD_CIPHER_PREFIX)


def encrypt_id_card_number(plain: str | None) -> str | None:
    """将明文身份证号加密后写入数据库；无密钥时原样返回（脱敏前勿用于展示）。"""
    if plain is None:
        return None
    stripped = plain.strip()
    if not stripped:
        return None
    if is_encrypted_id_card_number(stripped):
        return stripped
    ferns = _fernet_instances()
    if not ferns:
        return stripped
    token = ferns[0].encrypt(stripped.encode("utf-8")).decode("ascii")
    return f"{_ID_CARD_CIPHER_PREFIX}{token}"


def decrypt_id_card_number(stored: str | None) -> str | None:
    """从数据库取值还原为明文；历史明文无前缀则原样返回。"""
    if stored is None:
        return None
    s = stored.strip()
    if not s:
        return None
    if not s.startswith(_ID_CARD_CIPHER_PREFIX):
        return s
    blob = s[len(_ID_CARD_CIPHER_PREFIX) :].encode("ascii")
    ferns = _fernet_instances()
    if not ferns:
        logger.error("pii_decrypt_failed reason=missing_keys")
        raise RuntimeError("已加密的身份证号无法解密：未配置 PII_FERNET_KEYS")
    for f in ferns:
        try:
            return f.decrypt(blob).decode("utf-8")
        except InvalidToken:
            continue
    logger.error("pii_decrypt_failed reason=invalid_token")
    raise ValueError("身份证号解密失败，请确认 PII_FERNET_KEYS 与加密时一致")
