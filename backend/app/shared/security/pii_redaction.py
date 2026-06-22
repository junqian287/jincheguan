from __future__ import annotations

import re


PHONE_PATTERN = re.compile(r"(?<!\d)(1\d{10})(?!\d)")
ID_CARD_PATTERN = re.compile(r"(?<!\d)(\d{17}[\dXx])(?![\dXx])")


def mask_phone(value: str) -> str:
    return f"{value[:3]}****{value[-4:]}"


def mask_id_card(value: str) -> str:
    return f"{value[:4]}{'*' * (len(value) - 8)}{value[-4:]}"


def redact_embedded_pii(value: str) -> str:
    if not value:
        return value
    redacted = ID_CARD_PATTERN.sub(lambda match: mask_id_card(match.group(1)), value)
    return PHONE_PATTERN.sub(lambda match: mask_phone(match.group(1)), redacted)
