import base64
import binascii
import hashlib
import hmac
import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from app.shared.config.settings import settings
from app.shared.web.exceptions import BadRequestError

_PASSWORD_HASH_SCHEME = "pbkdf2-sha256"
_PASSWORD_HASH_ROUNDS = 390_000
_PASSWORD_SALT_BYTES = 16
_PASSWORD_KEY_BYTES = 32

PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 64

_PASSWORD_BLOCKLIST = frozenset(
    {
        "password",
        "password1",
        "password123",
        "12345678",
        "123456789",
        "1234567890",
        "qwertyuiop",
        "qwerty1234",
        "admin1234",
        "admin12345",
        "letmein123",
        "iloveyou1",
        "p@ssw0rd",
        "p@ssw0rd1",
        "passw0rd123",
        "staff-pass-2024",
        "owner-pass-2026",
    }
)


def assert_password_strength(
    password: str,
    *,
    username: str | None = None,
    phone: str | None = None,
) -> None:
    """对用户提交的密码做最小复杂度校验。

    - 至少 ``PASSWORD_MIN_LENGTH`` 位、不超过 ``PASSWORD_MAX_LENGTH`` 位
    - 必须同时包含字母与数字
    - 不能等于用户名或手机号，不能命中常见弱口令
    """
    if password is None:
        raise BadRequestError("密码不能为空")
    if not (PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH):
        raise BadRequestError(
            f"密码长度必须在 {PASSWORD_MIN_LENGTH}~{PASSWORD_MAX_LENGTH} 位之间"
        )
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise BadRequestError("密码必须同时包含字母和数字")
    lowered = password.lower()
    if lowered in _PASSWORD_BLOCKLIST:
        raise BadRequestError("密码强度过低，请更换更安全的密码")
    if username and lowered == username.strip().lower():
        raise BadRequestError("密码不能与用户名相同")
    if phone:
        normalized_phone = phone.strip()
        if normalized_phone and password == normalized_phone:
            raise BadRequestError("密码不能与手机号相同")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        parts = hashed_password.split("$")
        if len(parts) != 5 or parts[0] != "":
            return False
        _, scheme, rounds_text, salt_text, digest_text = parts
        if scheme != _PASSWORD_HASH_SCHEME:
            return False
        rounds = int(rounds_text)
        if rounds <= 0:
            return False
    except (ValueError, binascii.Error):
        return False

    for decoder in (_decode_b64, _decode_passlib_ab64):
        try:
            if _verify_pbkdf2_sha256(
                plain_password,
                rounds=rounds,
                salt=decoder(salt_text),
                expected_digest=decoder(digest_text),
            ):
                return True
        except binascii.Error:
            continue
    return False


def get_password_hash(password: str) -> str:
    salt = os.urandom(_PASSWORD_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _PASSWORD_HASH_ROUNDS,
        dklen=_PASSWORD_KEY_BYTES,
    )
    return (
        f"${_PASSWORD_HASH_SCHEME}${_PASSWORD_HASH_ROUNDS}"
        f"${_encode_b64(salt)}${_encode_b64(digest)}"
    )


def create_access_token(
    subject: str,
    expires_minutes: int | None = None,
    auth_version: int = 0,
) -> str:
    _ensure_supported_jwt_algorithm()
    expire_delta = timedelta(minutes=expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    exp = datetime.now(timezone.utc) + expire_delta
    payload: dict[str, Any] = {
        "sub": subject,
        "ver": int(auth_version),
        "exp": int(exp.timestamp()),
    }
    header = {"alg": settings.JWT_ALGORITHM, "typ": "JWT"}
    signing_input = ".".join(
        [
            _encode_b64url(json.dumps(header, separators=(",", ":")).encode("utf-8")),
            _encode_b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8")),
        ]
    )
    signature = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        signing_input.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{signing_input}.{_encode_b64url(signature)}"


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        _ensure_supported_jwt_algorithm()
        header_text, payload_text, signature_text = token.split(".")
        signing_input = f"{header_text}.{payload_text}".encode("ascii")
        expected_signature = hmac.new(
            settings.SECRET_KEY.encode("utf-8"),
            signing_input,
            hashlib.sha256,
        ).digest()
        signature = _decode_b64url(signature_text)
        if not hmac.compare_digest(signature, expected_signature):
            raise ValueError

        header = json.loads(_decode_b64url(header_text))
        if header.get("alg") != settings.JWT_ALGORITHM:
            raise ValueError

        payload = json.loads(_decode_b64url(payload_text))
        exp = payload.get("exp")
        if exp is None or float(exp) < datetime.now(timezone.utc).timestamp():
            raise ValueError
        return payload
    except (ValueError, TypeError, json.JSONDecodeError, binascii.Error) as exc:
        raise ValueError("登录状态无效，请重新登录") from exc


def _ensure_supported_jwt_algorithm() -> None:
    if settings.JWT_ALGORITHM != "HS256":
        raise ValueError("JWT_ALGORITHM 目前只支持 HS256")


def _encode_b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii").rstrip("=")


def _decode_b64(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.b64decode(value + padding, validate=True)


def _decode_passlib_ab64(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.b64decode(value.replace(".", "+") + padding, validate=True)


def _verify_pbkdf2_sha256(
    plain_password: str,
    *,
    rounds: int,
    salt: bytes,
    expected_digest: bytes,
) -> bool:
    if not salt or not expected_digest:
        return False
    actual_digest = hashlib.pbkdf2_hmac(
        "sha256",
        plain_password.encode("utf-8"),
        salt,
        rounds,
        dklen=len(expected_digest),
    )
    return hmac.compare_digest(actual_digest, expected_digest)


def _encode_b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _decode_b64url(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.b64decode(value + padding, altchars=b"-_", validate=True)
