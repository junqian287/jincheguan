import pytest
import pytest_asyncio
import uuid
from decimal import Decimal
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.shared.db.database import Base, get_db
from app.shared.security.security import create_access_token, get_password_hash
from app.main import app
from app.modules.identity.domain.user import User
from app.modules.inventory.domain.warehouse import WarehouseStockBalance
from app.modules.procurement.domain.stock_in import StockInOrder, VehicleUnit
from tests.helpers import create_brand, with_color_group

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


async def create_vehicle_with_sku(client: AsyncClient, model_name: str = "福悦1"):
    payload = {
        "brand": "金彭",
        "model_name": model_name,
        "vehicle_category": "三轮车",
        "vehicle_type": "三开",
        "battery_spec": "60V20Ah",
        "cost_price": 3200,
        "sale_price": 3799,
        "status": "在售",
        "skus": [{"color": "白色"}],
    }
    res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert res.status_code == 201
    return res.json()


async def create_battery_product(client: AsyncClient):
    await create_brand(client, "超威")
    res = await client.post(
        "/api/v1/vehicles",
        json={
            "product_type": "电池",
            "brand": "超威",
            "model_name": f"4832通用-{uuid.uuid4().hex[:8]}",
            "cost_price": 420,
            "sale_price": 560,
            "status": "在售",
        },
    )
    assert res.status_code == 201
    return res.json()


async def create_accessory_product(client: AsyncClient):
    await create_brand(client, "原厂件")
    res = await client.post(
        "/api/v1/vehicles",
        json={
            "product_type": "配件",
            "brand": "原厂件",
            "model_name": "前挡风",
            "compatible_model": "福悦1",
            "cost_price": 85,
            "sale_price": 128,
            "status": "在售",
        },
    )
    assert res.status_code == 201
    return res.json()


async def create_account(client: AsyncClient, name: str = "入库测试收款账户"):
    res = await client.post(
        "/api/v1/accounts",
        json={
            "name": name,
            "account_type": "银行卡",
            "initial_balance": 0,
            "status": "启用",
        },
    )
    assert res.status_code == 201
    return res.json()


async def create_staff_headers(
    db_session: AsyncSession,
    *,
    username: str,
    real_name: str,
    permissions: list[str],
) -> dict[str, str]:
    user = User(
        username=username,
        password_hash=get_password_hash("Staff-secure-2024"),
        real_name=real_name,
        role="仓管",
        tenant_id=uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100"),
        permission_codes=permissions,
        status="启用",
    )
    db_session.add(user)
    await db_session.commit()
    return {"Authorization": f"Bearer {create_access_token(str(user.id))}"}


@pytest.mark.asyncio
async def test_stock_in_meta_uses_lazy_vehicle_and_product_options(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    meta_res = await client.get("/api/v1/stock-in-orders/meta")
    assert meta_res.status_code == 200
    assert meta_res.json()["product_options"] == []

    vehicle_res = await client.get(
        "/api/v1/stock-in-orders/vehicle-options",
        params={"search": "福悦"},
    )
    assert vehicle_res.status_code == 200
    vehicle_option = next(item for item in vehicle_res.json() if item["vehicle_id"] == vehicle["id"])
    assert vehicle_option["label"] == "福悦1"
    assert vehicle_option["available"] is True

    product_res = await client.get(
        "/api/v1/stock-in-orders/product-options",
        params={"vehicle_id": vehicle["id"]},
    )
    assert product_res.status_code == 200
    product_option = next(item for item in product_res.json() if item["sku_id"] == sku_id)
    assert product_option["label"] == "福悦1 · 白色"
    assert product_option["default_unit_cost"] == "3200.00"


@pytest.mark.asyncio
async def test_stock_in_vehicle_options_include_battery_and_accessory_products(client: AsyncClient):
    battery = await create_battery_product(client)
    accessory = await create_accessory_product(client)

    options_res = await client.get("/api/v1/stock-in-orders/vehicle-options")
    assert options_res.status_code == 200
    options = options_res.json()

    battery_option = next(item for item in options if item["vehicle_id"] == battery["id"])
    assert battery_option["label"] == battery["model_name"]
    assert battery_option["product_type"] == "电池"
    assert battery_option["vehicle_category"] == "电池"
    assert battery_option["requires_frame_tracking"] is False

    accessory_option = next(item for item in options if item["vehicle_id"] == accessory["id"])
    assert accessory_option["label"] == "前挡风"
    assert accessory_option["product_type"] == "配件"
    assert accessory_option["vehicle_category"] == "配件"
    assert accessory_option["compatible_model"] == "福悦1"
    assert accessory_option["requires_frame_tracking"] is False


@pytest.mark.asyncio
async def test_confirm_stock_in_battery_without_frame_numbers_updates_stock(client: AsyncClient, db_session: AsyncSession):
    battery = await create_battery_product(client)
    sku_id = battery["skus"][0]["id"]

    create_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "电池供应商",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 5,
                    "unit_cost": 420,
                    "frame_numbers": [],
                }
            ],
        },
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["status"] == "已入库"
    assert body["total_quantity"] == 5
    assert body["items"][0]["product_type"] == "电池"
    assert body["items"][0]["requires_frame_tracking"] is False
    assert body["items"][0]["vehicle_category"] == "电池"
    assert body["items"][0]["frame_numbers"] == []

    vehicles_res = await client.get("/api/v1/vehicles", params={"product_type": "电池"})
    assert vehicles_res.status_code == 200
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == battery["id"])
    assert target_vehicle["skus"][0]["stock"] == 5

    balance = (
        await db_session.execute(
            select(WarehouseStockBalance).where(WarehouseStockBalance.sku_id == uuid.UUID(sku_id))
        )
    ).scalar_one()
    assert balance.warehouse_name == "主仓库"
    assert balance.quantity == 5


@pytest.mark.asyncio
async def test_confirm_and_void_accessory_stock_in_uses_quantity_without_vehicle_units(
    client: AsyncClient, db_session: AsyncSession
):
    accessory = await create_accessory_product(client)
    sku_id = accessory["skus"][0]["id"]

    create_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-02T10:00:00Z",
            "supplier_name": "配件供应商",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 7,
                    "unit_cost": 85,
                    "frame_numbers": [],
                }
            ],
        },
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["items"][0]["product_type"] == "配件"
    assert body["items"][0]["requires_frame_tracking"] is False

    units = (
        await db_session.execute(
            select(VehicleUnit).where(VehicleUnit.sku_id == uuid.UUID(sku_id))
        )
    ).scalars().all()
    assert units == []

    void_res = await client.post(f"/api/v1/stock-in-orders/{body['id']}/void")
    assert void_res.status_code == 200
    assert void_res.json()["status"] == "已作废"

    vehicles_res = await client.get("/api/v1/vehicles", params={"product_type": "配件"})
    target = next(item for item in vehicles_res.json()["items"] if item["id"] == accessory["id"])
    assert target["skus"][0]["stock"] == 0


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
async def test_void_confirmed_stock_in_reverses_stock_and_units(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6JVOID0000000001", "L6JVOID0000000002"]

    create_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "金彭集团",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 3200,
                    "frame_numbers": frame_numbers,
                }
            ],
        },
    )
    assert create_res.status_code == 201
    order = create_res.json()

    void_res = await client.post(f"/api/v1/stock-in-orders/{order['id']}/void")
    assert void_res.status_code == 200
    assert void_res.json()["status"] == "已作废"
    assert void_res.json()["voided_at"] is not None

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 0

    units_res = await client.get(f"/api/v1/vehicles/{vehicle['id']}/units")
    assert units_res.status_code == 200
    assert units_res.json()["tracked_count"] == 0


@pytest.mark.asyncio
async def test_confirm_stock_in_order_is_idempotent_with_same_key(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    payload = {
        "inbound_at": "2026-04-02T09:00:00Z",
        "supplier_name": "幂等供应商",
        "handler_name": "陈学文",
        "items": [
            {
                "sku_id": sku_id,
                "quantity": 2,
                "unit_cost": 3200,
                "frame_numbers": ["L6JIDEMP000000001", "L6JIDEMP000000002"],
            }
        ],
    }
    headers = {"Idempotency-Key": "stock-in-confirm-duplicate"}

    first_res = await client.post("/api/v1/stock-in-orders/confirm", json=payload, headers=headers)
    second_res = await client.post("/api/v1/stock-in-orders/confirm", json=payload, headers=headers)

    assert first_res.status_code == 201
    assert second_res.status_code == 201
    assert first_res.json()["id"] == second_res.json()["id"]
    assert first_res.json()["order_no"] == second_res.json()["order_no"]

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 2

    orders_res = await client.get("/api/v1/stock-in-orders", params={"search": first_res.json()["order_no"]})
    assert orders_res.status_code == 200
    assert orders_res.json()["total"] == 1


@pytest.mark.asyncio
async def test_confirm_stock_in_rejects_reused_key_with_different_payload(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    headers = {"Idempotency-Key": "stock-in-confirm-mismatch"}

    first_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "同键供应商",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 3200,
                    "frame_numbers": ["L6JIDEMP000000011"],
                }
            ],
        },
        headers=headers,
    )
    assert first_res.status_code == 201

    second_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "同键供应商",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 3200,
                    "frame_numbers": ["L6JIDEMP000000012", "L6JIDEMP000000013"],
                }
            ],
        },
        headers=headers,
    )
    assert second_res.status_code == 400
    assert "Idempotency-Key" in second_res.json()["detail"]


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
async def test_clerk_submits_stock_in_for_approval_without_cost_visibility(
    client: AsyncClient,
    db_session: AsyncSession,
):
    vehicle = await create_vehicle_with_sku(client, model_name="待审福悦")
    sku_id = vehicle["skus"][0]["id"]
    clerk_headers = await create_staff_headers(
        db_session,
        username="stock_in_submit_clerk",
        real_name="入库店员",
        permissions=["purchase.submit", "inventory.manage"],
    )

    option_res = await client.get(
        "/api/v1/stock-in-orders/product-options",
        params={"vehicle_id": vehicle["id"]},
        headers=clerk_headers,
    )
    assert option_res.status_code == 200
    assert option_res.json()[0]["default_unit_cost"] is None

    draft_res = await client.post(
        "/api/v1/stock-in-orders",
        headers=clerk_headers,
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "待审供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "frame_numbers": ["L6JPENDING0000001"],
                }
            ],
        },
    )
    assert draft_res.status_code == 201
    assert draft_res.json()["items"][0]["unit_cost"] is None
    assert draft_res.json()["total_amount"] is None

    submit_res = await client.post(
        f"/api/v1/stock-in-orders/{draft_res.json()['id']}/submit",
        headers=clerk_headers,
    )
    assert submit_res.status_code == 200
    body = submit_res.json()
    assert body["status"] == "待审核"
    assert body["items"][0]["unit_cost"] is None
    assert body["total_amount"] is None

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 0

    stored = await db_session.get(StockInOrder, uuid.UUID(body["id"]))
    assert stored is not None
    assert stored.handler_name == "入库店员"
    assert stored.submitted_at is not None


@pytest.mark.asyncio
async def test_manager_approves_pending_stock_in_with_cost_and_creates_inventory(
    client: AsyncClient,
    db_session: AsyncSession,
):
    vehicle = await create_vehicle_with_sku(client, model_name="审核福悦")
    sku_id = vehicle["skus"][0]["id"]
    clerk_headers = await create_staff_headers(
        db_session,
        username="approve_flow_clerk",
        real_name="提交店员",
        permissions=["purchase.submit", "inventory.manage"],
    )
    manager_headers = await create_staff_headers(
        db_session,
        username="approve_flow_manager",
        real_name="审核老板",
        permissions=["purchase.approve", "cost.view", "inventory.manage"],
    )

    draft_res = await client.post(
        "/api/v1/stock-in-orders",
        headers=clerk_headers,
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "审核供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "frame_numbers": ["L6JAPPROVE0000001"],
                }
            ],
        },
    )
    assert draft_res.status_code == 201
    submit_res = await client.post(
        f"/api/v1/stock-in-orders/{draft_res.json()['id']}/submit",
        headers=clerk_headers,
    )
    assert submit_res.status_code == 200

    clerk_confirm_res = await client.post(
        f"/api/v1/stock-in-orders/{draft_res.json()['id']}/confirm",
        headers=clerk_headers,
    )
    assert clerk_confirm_res.status_code == 403

    approve_without_cost_res = await client.post(
        f"/api/v1/stock-in-orders/{draft_res.json()['id']}/approve",
        headers=manager_headers,
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "审核供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "frame_numbers": ["L6JAPPROVE0000001"],
                }
            ],
        },
    )
    assert approve_without_cost_res.status_code == 400
    assert "进价" in approve_without_cost_res.json()["detail"]

    approve_res = await client.post(
        f"/api/v1/stock-in-orders/{draft_res.json()['id']}/approve",
        headers=manager_headers,
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "审核供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2999,
                    "frame_numbers": ["L6JAPPROVE0000001"],
                }
            ],
        },
    )
    assert approve_res.status_code == 200
    body = approve_res.json()
    assert body["status"] == "已入库"
    assert Decimal(body["items"][0]["unit_cost"]) == Decimal("2999")
    assert body["reviewer_name"] == "审核老板"
    assert body["reviewed_at"] is not None

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 1


@pytest.mark.asyncio
async def test_manager_rejects_and_clerk_resubmits_stock_in(
    client: AsyncClient,
    db_session: AsyncSession,
):
    vehicle = await create_vehicle_with_sku(client, model_name="驳回福悦")
    sku_id = vehicle["skus"][0]["id"]
    clerk_headers = await create_staff_headers(
        db_session,
        username="reject_flow_clerk",
        real_name="重提店员",
        permissions=["purchase.submit", "inventory.manage"],
    )
    manager_headers = await create_staff_headers(
        db_session,
        username="reject_flow_manager",
        real_name="驳回老板",
        permissions=["purchase.approve", "cost.view", "inventory.manage"],
    )

    draft_res = await client.post(
        "/api/v1/stock-in-orders",
        headers=clerk_headers,
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "驳回供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "frame_numbers": ["L6JREJECT00000001"],
                }
            ],
        },
    )
    assert draft_res.status_code == 201
    submit_res = await client.post(
        f"/api/v1/stock-in-orders/{draft_res.json()['id']}/submit",
        headers=clerk_headers,
    )
    assert submit_res.status_code == 200

    reject_res = await client.post(
        f"/api/v1/stock-in-orders/{draft_res.json()['id']}/reject",
        headers=manager_headers,
        json={"reason": "车架号照片不清楚"},
    )
    assert reject_res.status_code == 200
    assert reject_res.json()["status"] == "已驳回"
    assert reject_res.json()["reject_reason"] == "车架号照片不清楚"

    update_res = await client.put(
        f"/api/v1/stock-in-orders/{draft_res.json()['id']}",
        headers=clerk_headers,
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "驳回供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "frame_numbers": ["L6JREJECT00000002"],
                }
            ],
        },
    )
    assert update_res.status_code == 200

    resubmit_res = await client.post(
        f"/api/v1/stock-in-orders/{draft_res.json()['id']}/submit",
        headers=clerk_headers,
    )
    assert resubmit_res.status_code == 200
    assert resubmit_res.json()["status"] == "待审核"
    assert resubmit_res.json()["reject_reason"] is None


@pytest.mark.asyncio
async def test_clerk_purchase_documents_only_show_redacted_stock_in_orders(
    client: AsyncClient,
    db_session: AsyncSession,
):
    vehicle = await create_vehicle_with_sku(client, model_name="店员单据福悦")
    sku_id = vehicle["skus"][0]["id"]
    clerk_headers = await create_staff_headers(
        db_session,
        username="documents_clerk",
        real_name="单据店员",
        permissions=["purchase.submit", "inventory.manage"],
    )

    draft_res = await client.post(
        "/api/v1/stock-in-orders",
        headers=clerk_headers,
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "单据供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "frame_numbers": ["L6JDOCS0000000001"],
                }
            ],
        },
    )
    assert draft_res.status_code == 201
    submit_res = await client.post(
        f"/api/v1/stock-in-orders/{draft_res.json()['id']}/submit",
        headers=clerk_headers,
    )
    assert submit_res.status_code == 200

    docs_res = await client.get(
        "/api/v1/purchase-documents",
        params={"kind": "stock_in", "status": "待审核"},
        headers=clerk_headers,
    )
    assert docs_res.status_code == 200
    body = docs_res.json()
    assert body["total"] == 1
    assert body["items"][0]["document_kind"] == "stock_in"
    assert body["items"][0]["amount"] is None

    purchase_docs_res = await client.get(
        "/api/v1/purchase-documents",
        params={"kind": "purchase_order"},
        headers=clerk_headers,
    )
    assert purchase_docs_res.status_code == 200
    assert purchase_docs_res.json()["total"] == 0


@pytest.mark.asyncio
async def test_pending_stock_in_rejects_reused_frame_numbers(
    client: AsyncClient,
    db_session: AsyncSession,
):
    vehicle = await create_vehicle_with_sku(client, model_name="待审重复福悦")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6JPENDINGDUP0001"
    first_clerk_headers = await create_staff_headers(
        db_session,
        username="pending_duplicate_first_clerk",
        real_name="第一店员",
        permissions=["purchase.submit", "inventory.manage"],
    )
    second_clerk_headers = await create_staff_headers(
        db_session,
        username="pending_duplicate_second_clerk",
        real_name="第二店员",
        permissions=["purchase.submit", "inventory.manage"],
    )

    first_draft_res = await client.post(
        "/api/v1/stock-in-orders",
        headers=first_clerk_headers,
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "待审重复供应商A",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert first_draft_res.status_code == 201
    first_submit_res = await client.post(
        f"/api/v1/stock-in-orders/{first_draft_res.json()['id']}/submit",
        headers=first_clerk_headers,
    )
    assert first_submit_res.status_code == 200

    second_draft_res = await client.post(
        "/api/v1/stock-in-orders",
        headers=second_clerk_headers,
        json={
            "inbound_at": "2026-04-03T09:00:00Z",
            "supplier_name": "待审重复供应商B",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert second_draft_res.status_code == 400
    assert "车架号已存在" in second_draft_res.json()["detail"]


@pytest.mark.asyncio
async def test_confirm_existing_stock_in_order_is_idempotent_with_same_key(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    payload = {
        "inbound_at": "2026-04-02T09:00:00Z",
        "supplier_name": "草稿幂等供应商",
        "handler_name": "陈学文",
        "items": [
            {
                "sku_id": sku_id,
                "quantity": 2,
                "unit_cost": 3000,
                "frame_numbers": ["L6JIDEMP000000021", "L6JIDEMP000000022"],
            }
        ],
    }

    draft_res = await client.post("/api/v1/stock-in-orders", json=payload)
    assert draft_res.status_code == 201

    headers = {"Idempotency-Key": "stock-in-existing-confirm-duplicate"}
    first_res = await client.post(
        f"/api/v1/stock-in-orders/{draft_res.json()['id']}/confirm",
        json=payload,
        headers=headers,
    )
    second_res = await client.post(
        f"/api/v1/stock-in-orders/{draft_res.json()['id']}/confirm",
        json=payload,
        headers=headers,
    )

    assert first_res.status_code == 200
    assert second_res.status_code == 200
    assert first_res.json()["id"] == second_res.json()["id"]
    assert first_res.json()["status"] == "已入库"

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 2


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
