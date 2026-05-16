"""基于 Redis 的简易滑动窗口限流。

设计原则：
- 限流依赖外部 Redis；当 Redis 不可达时，限流静默放过（记录 warning），不影响业务。
- 适用于登录失败与注册请求等"少量、敏感"的接口；
  常规业务限流应当放在反向代理 / API 网关层。
"""

from __future__ import annotations

import hashlib
import logging
from typing import Optional

from app.shared.config.settings import settings
from app.shared.web.exceptions import BadRequestError

logger = logging.getLogger(__name__)

try:  # pragma: no cover - 实际运行时环境
    from redis.asyncio import Redis
except ImportError:  # pragma: no cover - 仅在 redis 包缺失时
    Redis = None  # type: ignore[assignment]


_redis_client: Optional["Redis"] = None
_redis_unavailable_logged = False


def _get_client() -> "Redis | None":
    global _redis_client, _redis_unavailable_logged
    if Redis is None:
        if not _redis_unavailable_logged:
            logger.warning("rate_limit_redis_module_missing")
            _redis_unavailable_logged = True
        return None
    if _redis_client is None:
        try:
            _redis_client = Redis.from_url(settings.REDIS_URL, decode_responses=True)
        except Exception:  # pragma: no cover - 配置错误等
            logger.warning("rate_limit_redis_init_failed", exc_info=True)
            return None
    return _redis_client


async def _incr_with_window(key: str, *, window_seconds: int) -> int | None:
    client = _get_client()
    if client is None:
        return None
    try:
        pipe = client.pipeline()
        pipe.incr(key)
        pipe.expire(key, window_seconds)
        result = await pipe.execute()
        count = result[0] if result else None
        return int(count) if count is not None else None
    except Exception:
        global _redis_unavailable_logged
        if not _redis_unavailable_logged:
            logger.warning("rate_limit_redis_call_failed", exc_info=True)
            _redis_unavailable_logged = True
        return None


async def _get_count(key: str) -> int | None:
    client = _get_client()
    if client is None:
        return None
    try:
        raw = await client.get(key)
        return int(raw) if raw is not None else 0
    except Exception:
        global _redis_unavailable_logged
        if not _redis_unavailable_logged:
            logger.warning("rate_limit_redis_call_failed", exc_info=True)
            _redis_unavailable_logged = True
        return None


def _fingerprint(value: str) -> str:
    return hashlib.sha256(value.strip().lower().encode("utf-8")).hexdigest()


def _login_rate_limit_keys(*, identifier: str, client_ip: str | None) -> list[str]:
    normalized_identifier = identifier.strip().lower() or "unknown"
    parts = [
        f"ratelimit:login:user:{_fingerprint(normalized_identifier)}",
    ]
    if client_ip:
        parts.append(f"ratelimit:login:ip:{_fingerprint(client_ip)}")
    return parts


async def enforce_login_rate_limit(*, identifier: str, client_ip: str | None) -> None:
    limit = int(settings.LOGIN_RATE_LIMIT_PER_MINUTE)
    if limit <= 0:
        return
    for key in _login_rate_limit_keys(identifier=identifier, client_ip=client_ip):
        count = await _get_count(key)
        if count is not None and count >= limit:
            raise BadRequestError("登录请求过于频繁，请稍后再试")


async def record_login_failure(*, identifier: str, client_ip: str | None) -> None:
    limit = int(settings.LOGIN_RATE_LIMIT_PER_MINUTE)
    if limit <= 0:
        return
    for key in _login_rate_limit_keys(identifier=identifier, client_ip=client_ip):
        count = await _incr_with_window(key, window_seconds=60)
        if count is not None and count > limit:
            raise BadRequestError("登录请求过于频繁，请稍后再试")


async def reset_login_rate_limit(*, identifier: str) -> None:
    client = _get_client()
    if client is None:
        return
    try:
        await client.delete(*_login_rate_limit_keys(identifier=identifier, client_ip=None))
    except Exception:  # pragma: no cover - 重置失败不影响主流程
        logger.debug("rate_limit_reset_failed", exc_info=True)


async def enforce_register_rate_limit(*, client_ip: str | None) -> None:
    limit = int(settings.REGISTER_RATE_LIMIT_PER_HOUR)
    if limit <= 0:
        return
    client = _get_client()
    if client is None:
        return
    if not client_ip:
        return
    key = f"ratelimit:register:ip:{client_ip}"
    count = await _incr_with_window(key, window_seconds=3600)
    if count is not None and count > limit:
        raise BadRequestError("注册请求过于频繁，请稍后再试")
