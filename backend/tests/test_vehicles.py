import pytest
import pytest_asyncio
import uuid
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base, get_db
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models.user import User
from app.schemas.vehicle import VEHICLE_TYPE_OPTIONS

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture(scope="module")
async def db_engine():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine):
    Session = async_sessionmaker(db_engine, expire_on_commit=False)
    async with Session() as session:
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
async def client(db_session: AsyncSession):
    app.dependency_overrides[get_db] = lambda: db_session
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        c.headers["Authorization"] = (
            f"Bearer {create_access_token('4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100')}"
        )
        yield c
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_vehicle(client: AsyncClient):
    payload = {
        "brand": "金彭",
        "model_name": "福悦1",
        "vehicle_category": "三轮车",
        "vehicle_type": "三开",
        "battery_spec": "60V20Ah",
        "sale_price": 3799,
        "status": "在售",
        "skus": [{"color": "白色"}],
    }
    res = await client.post("/api/v1/vehicles", json=payload)
    assert res.status_code == 201
    data = res.json()
    assert data["model_name"] == "福悦1"
    assert data["brand"] == "金彭"
    assert data["skus"][0]["stock"] == 0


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


@pytest.mark.asyncio
async def test_create_vehicle_rejects_duplicate_sku_colors(client: AsyncClient):
    payload = {
        "brand": "金彭",
        "model_name": "福悦2",
        "vehicle_category": "三轮车",
        "vehicle_type": "三开",
        "battery_spec": "60V20Ah",
        "sale_price": 3899,
        "status": "在售",
        "skus": [{"color": "白色"}, {"color": " 白色 "}],
    }
    res = await client.post("/api/v1/vehicles", json=payload)
    assert res.status_code == 400
    assert "颜色重复" in res.json()["detail"]


@pytest.mark.asyncio
async def test_vehicle_type_orders_are_isolated_per_user(client: AsyncClient):
    list_res = await client.get("/api/v1/vehicles/type-orders")
    assert list_res.status_code == 200
    items = list_res.json()

    reordered = list(reversed(items))
    update_res = await client.put(
        "/api/v1/vehicles/type-orders",
        json=[{"key": item["key"], "sort_order": index} for index, item in enumerate(reordered)],
    )
    assert update_res.status_code == 200

    create_user_res = await client.post(
        "/api/v1/users",
        json={
            "username": "vehicle_type_user",
            "real_name": "车型分类测试用户",
            "password": "test123456",
            "role": "用户",
            "status": "启用",
        },
    )
    assert create_user_res.status_code == 201
    created_user = create_user_res.json()

    client.headers["Authorization"] = f"Bearer {create_access_token(created_user['id'])}"
    isolated_res = await client.get("/api/v1/vehicles/type-orders")
    assert isolated_res.status_code == 200
    isolated_items = isolated_res.json()

    assert [item["key"] for item in isolated_items] == list(VEHICLE_TYPE_OPTIONS)
