import base64
import hashlib
import os
import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

if not os.environ.get("PII_FERNET_KEYS"):
    _raw = hashlib.sha256(b"jincheguan-test-suite-pii-fernet-v1").digest()
    os.environ["PII_FERNET_KEYS"] = base64.urlsafe_b64encode(_raw).decode()
os.environ.setdefault("AUTH_PROVIDER", "local")
os.environ.setdefault("PLATFORM_ADMIN_USER_IDS", "4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")

from app.shared.db.database import Base, get_db
from app.shared.security import rate_limit
from app.shared.security.security import create_access_token, get_password_hash
from app.main import app
from app.modules.identity.domain.user import User

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(autouse=True)
def isolate_external_rate_limit_state(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(rate_limit, "_redis_client", None)
    monkeypatch.setattr(rate_limit, "_redis_unavailable_logged", False)
    monkeypatch.setattr(rate_limit.settings, "LOGIN_RATE_LIMIT_PER_MINUTE", 0)
    monkeypatch.setattr(rate_limit.settings, "REGISTER_RATE_LIMIT_PER_HOUR", 0)


@pytest_asyncio.fixture(scope="module")
async def db_engine():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine):
    session_factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with session_factory() as session:
        default_user_id = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")
        existing = await session.get(User, default_user_id)
        if existing is None:
            session.add(
                User(
                    id=default_user_id,
                    username="admin",
                    password_hash=get_password_hash("admin123"),
                    real_name="陈学文",
                    role="超级管理员",
                    status="启用",
                )
            )
            await session.commit()
        yield session


@pytest_asyncio.fixture
async def unauth_client(db_session: AsyncSession):
    app.dependency_overrides[get_db] = lambda: db_session
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as http_client:
        yield http_client
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client(unauth_client: AsyncClient):
    unauth_client.headers["Authorization"] = f"Bearer {create_access_token('4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100')}"
    yield unauth_client
