import pytest

from app.shared.security import rate_limit
from app.shared.web.exceptions import BadRequestError


class _FakePipeline:
    def __init__(self, client: "_FakeRedis") -> None:
        self.client = client
        self.key: str | None = None

    def incr(self, key: str) -> "_FakePipeline":
        self.key = key
        return self

    def expire(self, key: str, window_seconds: int) -> "_FakePipeline":
        return self

    async def execute(self) -> list[int]:
        assert self.key is not None
        self.client.store[self.key] = self.client.store.get(self.key, 0) + 1
        return [self.client.store[self.key]]


class _FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, int] = {}

    def pipeline(self) -> _FakePipeline:
        return _FakePipeline(self)

    async def get(self, key: str) -> int | None:
        return self.store.get(key)

    async def delete(self, *keys: str) -> None:
        for key in keys:
            self.store.pop(key, None)


@pytest.fixture
def fake_rate_limit(monkeypatch: pytest.MonkeyPatch) -> _FakeRedis:
    fake = _FakeRedis()
    monkeypatch.setattr(rate_limit, "_redis_client", fake)
    monkeypatch.setattr(rate_limit.settings, "LOGIN_RATE_LIMIT_PER_MINUTE", 2)
    return fake


@pytest.mark.asyncio
async def test_successful_login_checks_do_not_consume_rate_limit(fake_rate_limit: _FakeRedis):
    for _ in range(5):
        await rate_limit.enforce_login_rate_limit(
            identifier="admin@example.com",
            client_ip="203.0.113.10",
        )
        await rate_limit.reset_login_rate_limit(identifier="admin@example.com")

    assert fake_rate_limit.store == {}


@pytest.mark.asyncio
async def test_failed_logins_consume_rate_limit_and_block_next_attempt(fake_rate_limit: _FakeRedis):
    await rate_limit.record_login_failure(identifier="admin@example.com", client_ip="203.0.113.10")
    await rate_limit.record_login_failure(identifier="admin@example.com", client_ip="203.0.113.10")

    with pytest.raises(BadRequestError, match="登录请求过于频繁"):
        await rate_limit.enforce_login_rate_limit(
            identifier="admin@example.com",
            client_ip="203.0.113.10",
        )


@pytest.mark.asyncio
async def test_reset_login_rate_limit_clears_user_bucket_only(fake_rate_limit: _FakeRedis):
    await rate_limit.record_login_failure(identifier="admin@example.com", client_ip="203.0.113.10")
    await rate_limit.record_login_failure(identifier="admin@example.com", client_ip="203.0.113.10")
    await rate_limit.reset_login_rate_limit(identifier="admin@example.com")

    with pytest.raises(BadRequestError, match="登录请求过于频繁"):
        await rate_limit.enforce_login_rate_limit(
            identifier="other@example.com",
            client_ip="203.0.113.10",
        )


@pytest.mark.asyncio
async def test_failed_logins_use_local_fallback_when_redis_unavailable(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(rate_limit, "_redis_client", None)
    monkeypatch.setattr(rate_limit, "Redis", None)
    monkeypatch.setattr(rate_limit, "_fallback_buckets", {})
    monkeypatch.setattr(rate_limit.settings, "LOGIN_RATE_LIMIT_PER_MINUTE", 2)

    await rate_limit.record_login_failure(identifier="fallback@example.com", client_ip="203.0.113.20")
    await rate_limit.record_login_failure(identifier="fallback@example.com", client_ip="203.0.113.20")

    with pytest.raises(BadRequestError, match="登录请求过于频繁"):
        await rate_limit.enforce_login_rate_limit(
            identifier="fallback@example.com",
            client_ip="203.0.113.20",
        )


@pytest.mark.asyncio
async def test_production_login_rate_limit_fails_closed_when_redis_unavailable(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(rate_limit, "_redis_client", None)
    monkeypatch.setattr(rate_limit, "Redis", None)
    monkeypatch.setattr(rate_limit.settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(rate_limit.settings, "LOGIN_RATE_LIMIT_PER_MINUTE", 2)

    with pytest.raises(BadRequestError, match="安全校验暂时不可用"):
        await rate_limit.enforce_login_rate_limit(
            identifier="prod@example.com",
            client_ip="203.0.113.30",
        )
