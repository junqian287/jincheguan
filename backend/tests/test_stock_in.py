import pytest
from httpx import ASGITransport, AsyncClient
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
    session_factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session


@pytest.fixture
async def client(db_session: AsyncSession):
    app.dependency_overrides[get_db] = lambda: db_session
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as http_client:
        yield http_client
    app.dependency_overrides.clear()


async def create_vehicle_with_sku(client: AsyncClient):
    res = await client.post(
        "/api/v1/vehicles",
        json={
            "brand": "金彭",
            "model_name": "福悦1",
            "vehicle_category": "三轮车",
            "vehicle_type": "三开",
            "battery_spec": "60V20Ah",
            "cost_price": 3200,
            "sale_price": 3799,
            "status": "在售",
            "skus": [{"color": "白色", "stock": 5}],
        },
    )
    assert res.status_code == 201
    return res.json()


@pytest.mark.asyncio
async def test_confirm_stock_in_order_updates_stock(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    create_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "金彭集团",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 10, "unit_cost": 3200}],
        },
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["status"] == "已入库"
    assert body["total_quantity"] == 10

    vehicles_res = await client.get("/api/v1/vehicles")
    assert vehicles_res.status_code == 200
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 15


@pytest.mark.asyncio
async def test_draft_does_not_change_stock_until_confirmed(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    draft_res = await client.post(
        "/api/v1/stock-in-orders",
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "测试供应商",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 4, "unit_cost": 3000}],
        },
    )
    assert draft_res.status_code == 201
    draft = draft_res.json()
    assert draft["status"] == "草稿"

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 5

    confirm_res = await client.post(
        f"/api/v1/stock-in-orders/{draft['id']}/confirm",
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "测试供应商",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 4, "unit_cost": 3000}],
        },
    )
    assert confirm_res.status_code == 200

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 9


@pytest.mark.asyncio
async def test_void_confirmed_order_rolls_back_stock(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    confirmed_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "回滚供应商",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 3, "unit_cost": 3100}],
        },
    )
    assert confirmed_res.status_code == 201
    order_id = confirmed_res.json()["id"]

    void_res = await client.post(f"/api/v1/stock-in-orders/{order_id}/void")
    assert void_res.status_code == 200
    assert void_res.json()["status"] == "已作废"

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 5
