import pytest
import pytest_asyncio
import uuid
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base, get_db
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models.user import User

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
async def client(db_session: AsyncSession):
    app.dependency_overrides[get_db] = lambda: db_session
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as http_client:
        http_client.headers["Authorization"] = (
            f"Bearer {create_access_token('4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100')}"
        )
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
            "skus": [{"color": "白色"}],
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
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 10,
                    "unit_cost": 3200,
                    "frame_numbers": [f"L6J000000000000{index:02d}" for index in range(1, 11)],
                }
            ],
        },
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["status"] == "已入库"
    assert body["total_quantity"] == 10

    vehicles_res = await client.get("/api/v1/vehicles")
    assert vehicles_res.status_code == 200
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 10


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
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 4,
                    "unit_cost": 3000,
                    "frame_numbers": [f"L6J100000000000{index:02d}" for index in range(1, 5)],
                }
            ],
        },
    )
    assert draft_res.status_code == 201
    draft = draft_res.json()
    assert draft["status"] == "草稿"

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 0

    confirm_res = await client.post(
        f"/api/v1/stock-in-orders/{draft['id']}/confirm",
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "测试供应商",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 4,
                    "unit_cost": 3000,
                    "frame_numbers": [f"L6J100000000000{index:02d}" for index in range(1, 5)],
                }
            ],
        },
    )
    assert confirm_res.status_code == 200

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 4


@pytest.mark.asyncio
async def test_draft_allows_quantity_before_frame_numbers(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    draft_res = await client.post(
        "/api/v1/stock-in-orders",
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "测试供应商",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 3000,
                    "frame_numbers": [],
                }
            ],
        },
    )
    assert draft_res.status_code == 201
    assert draft_res.json()["status"] == "草稿"

    confirm_res = await client.post(f"/api/v1/stock-in-orders/{draft_res.json()['id']}/confirm")
    assert confirm_res.status_code == 400
    assert "车架号" in confirm_res.json()["detail"]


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
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 3,
                    "unit_cost": 3100,
                    "frame_numbers": [f"L6J200000000000{index:02d}" for index in range(1, 4)],
                }
            ],
        },
    )
    assert confirmed_res.status_code == 201
    order_id = confirmed_res.json()["id"]

    void_res = await client.post(f"/api/v1/stock-in-orders/{order_id}/void")
    assert void_res.status_code == 200
    assert void_res.json()["status"] == "已作废"

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 0


@pytest.mark.asyncio
async def test_void_stock_in_order_fails_after_vehicle_has_been_sold(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6J30000000000001", "L6J30000000000002"]

    inbound_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "回滚供应商",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 3100,
                    "frame_numbers": frame_numbers,
                }
            ],
        },
    )
    assert inbound_res.status_code == 201
    order_id = inbound_res.json()["id"]

    outbound_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-03T11:00:00Z",
            "customer_name": "张三",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_numbers[0]],
                }
            ],
        },
    )
    assert outbound_res.status_code == 201

    void_res = await client.post(f"/api/v1/stock-in-orders/{order_id}/void")
    assert void_res.status_code == 400
    assert "不能作废原入库单" in void_res.json()["detail"]


@pytest.mark.asyncio
async def test_confirm_stock_in_rejects_reused_frame_numbers(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6J40000000000001"

    first_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "供应商A",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 3200,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert first_res.status_code == 201

    second_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-03T09:00:00Z",
            "supplier_name": "供应商B",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 3200,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert second_res.status_code == 400
    assert "车架号已存在" in second_res.json()["detail"]
