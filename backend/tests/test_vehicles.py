import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base, get_db
from app.main import app

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="module")
async def db_engine():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def db_session(db_engine):
    Session = async_sessionmaker(db_engine, expire_on_commit=False)
    async with Session() as session:
        yield session


@pytest.fixture
async def client(db_session: AsyncSession):
    app.dependency_overrides[get_db] = lambda: db_session
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_vehicle(client: AsyncClient):
    payload = {
        "brand": "金彭",
        "model_name": "福悦1",
        "vehicle_type": "三开",
        "battery_spec": "60V20Ah",
        "sale_price": 3799,
        "stock": 24,
        "status": "在售",
    }
    res = await client.post("/api/v1/vehicles", json=payload)
    assert res.status_code == 201
    data = res.json()
    assert data["model_name"] == "福悦1"
    assert data["brand"] == "金彭"


@pytest.mark.asyncio
async def test_list_vehicles(client: AsyncClient):
    res = await client.get("/api/v1/vehicles")
    assert res.status_code == 200
    body = res.json()
    assert "total" in body
    assert "items" in body


@pytest.mark.asyncio
async def test_filter_by_brand(client: AsyncClient):
    res = await client.get("/api/v1/vehicles", params={"brand": "金彭"})
    assert res.status_code == 200
    for item in res.json()["items"]:
        assert item["brand"] == "金彭"
