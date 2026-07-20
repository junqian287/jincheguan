import pytest
import pytest_asyncio
import uuid
from datetime import datetime, timezone
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.shared.db.database import Base, get_db
from app.shared.security.security import create_access_token, get_password_hash
from app.main import app
from app.modules.catalog.application.vehicle_service import VehicleService
from app.modules.identity.domain.user import User
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.catalog.contracts.vehicle import VEHICLE_TYPE_OPTIONS
from app.modules.inventory.domain.warehouse import WarehouseStockBalance
from app.modules.procurement.domain.stock_in import VehicleUnit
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
async def test_create_vehicle_requires_active_brand(client: AsyncClient):
    missing_brand_res = await client.post(
        "/api/v1/vehicles",
        json={
            "product_type": "电池",
            "brand": "未建商品品牌",
            "model_name": "4812通用",
            "status": "在售",
        },
    )
    assert missing_brand_res.status_code == 400
    assert "品牌不存在" in missing_brand_res.json()["detail"]

    brand_res = await client.post("/api/v1/brands", json={"name": "停用商品品牌"})
    assert brand_res.status_code == 201
    disabled_res = await client.put(
        f"/api/v1/brands/{brand_res.json()['id']}",
        json={"status": "停用"},
    )
    assert disabled_res.status_code == 200

    disabled_brand_res = await client.post(
        "/api/v1/vehicles",
        json={
            "product_type": "电池",
            "brand": "停用商品品牌",
            "model_name": "6020通用",
            "status": "在售",
        },
    )
    assert disabled_brand_res.status_code == 400
    assert "品牌已停用" in disabled_brand_res.json()["detail"]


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
    res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert res.status_code == 201
    data = res.json()
    assert data["model_name"] == "福悦1"
    assert data["brand"] == "金彭"
    assert data["skus"][0]["stock"] == 0
    assert data["product_type"] == "整车"
    assert data["color_group_id"] is not None


@pytest.mark.asyncio
async def test_create_battery_product(client: AsyncClient, db_session: AsyncSession):
    await create_brand(client, "天能")
    before_stats_res = await client.get("/api/v1/vehicles/stats")
    assert before_stats_res.status_code == 200
    before_stats = before_stats_res.json()

    payload = {
        "product_type": "电池",
        "brand": "天能",
        "model_name": "4832金彭专用",
        "sale_price": 699,
        "stock_warning": 12,
        "status": "停售",
    }
    res = await client.post("/api/v1/vehicles", json=payload)
    assert res.status_code == 201
    data = res.json()
    assert data["product_type"] == "电池"
    assert data["model_name"] == "4832金彭专用"
    assert data["battery_spec"] is None
    assert data["status"] == "在售"
    assert data["stock_warning"] == 0
    assert data["skus"] == [
        {
            "id": data["skus"][0]["id"],
            "vehicle_id": data["id"],
            "color": None,
            "stock": 0,
            "image_url": None,
            "created_at": data["skus"][0]["created_at"],
            "updated_at": data["skus"][0]["updated_at"],
        }
    ]
    battery_sku = await db_session.get(VehicleSKU, uuid.UUID(data["skus"][0]["id"]))
    assert battery_sku is not None
    battery_sku.stock = 6
    db_session.add(
        WarehouseStockBalance(
            owner_user_id=uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100"),
            sku_id=uuid.UUID(data["skus"][0]["id"]),
            warehouse_name="主仓库",
            quantity=6,
        )
    )
    await db_session.flush()

    list_res = await client.get(
        "/api/v1/vehicles",
        params={"product_type": "电池", "search": "4832金彭专用"},
    )
    assert list_res.status_code == 200
    assert list_res.json()["items"][0]["warehouse_stocks"] == [
        {"warehouse_name": "主仓库", "quantity": 6}
    ]
    after_stats_res = await client.get("/api/v1/vehicles/stats")
    assert after_stats_res.status_code == 200
    assert after_stats_res.json()["out_of_stock_models"] == before_stats["out_of_stock_models"]


@pytest.mark.asyncio
async def test_battery_name_is_unique_within_brand(client: AsyncClient):
    await create_brand(client, "天能")
    await create_brand(client, "超威")

    first_res = await client.post(
        "/api/v1/vehicles",
        json={
            "product_type": "电池",
            "brand": "天能",
            "model_name": " 4812   金彭专用 ",
        },
    )
    assert first_res.status_code == 201, first_res.text

    duplicate_res = await client.post(
        "/api/v1/vehicles",
        json={
            "product_type": "电池",
            "brand": "天能",
            "model_name": "4812 金彭专用",
        },
    )
    assert duplicate_res.status_code == 400
    assert duplicate_res.json()["detail"] == "该品牌下电池名称已存在"

    other_brand_res = await client.post(
        "/api/v1/vehicles",
        json={
            "product_type": "电池",
            "brand": "超威",
            "model_name": "4812 金彭专用",
        },
    )
    assert other_brand_res.status_code == 201


@pytest.mark.asyncio
async def test_create_accessory_product(client: AsyncClient):
    await create_brand(client, "金彭")

    payload = {
        "product_type": "配件",
        "brand": "金彭",
        "model_name": "前保险杠",
        "compatible_model": "福悦1",
        "sale_price": 180,
        "status": "在售",
    }
    res = await client.post("/api/v1/vehicles", json=payload)
    assert res.status_code == 201
    data = res.json()
    assert data["product_type"] == "配件"
    assert data["model_name"] == "前保险杠"
    assert data["compatible_model"] == "福悦1"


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
        assert item["product_type"] == "整车"


@pytest.mark.asyncio
async def test_list_products_can_include_all_product_types(client: AsyncClient):
    await create_brand(client, "超威")

    vehicle_payload = {
        "brand": "宗申",
        "model_name": "畅行版",
        "vehicle_category": "两轮车",
        "battery_spec": "60V20Ah",
        "status": "在售",
        "skus": [{"color": "星空灰"}],
    }
    await client.post(
        "/api/v1/vehicles",
        json=await with_color_group(client, vehicle_payload),
    )
    await client.post(
        "/api/v1/vehicles",
        json={
            "product_type": "电池",
            "brand": "超威",
            "model_name": "7232通用",
            "status": "在售",
        },
    )
    await client.post(
        "/api/v1/vehicles",
        json={
            "product_type": "配件",
            "brand": "宗申",
            "model_name": "后视镜",
            "compatible_model": "畅行版",
            "status": "在售",
        },
    )

    res = await client.get("/api/v1/vehicles", params={"product_type": "全部"})
    assert res.status_code == 200
    product_types = {item["product_type"] for item in res.json()["items"]}
    assert {"整车", "电池", "配件"} <= product_types


@pytest.mark.asyncio
async def test_lookup_vehicle_unit_by_frame_number(
    client: AsyncClient,
    db_session: AsyncSession,
):
    frame_number = "JCGMOBILE000001"
    create_res = await client.post(
        "/api/v1/vehicles",
        json=await with_color_group(
            client,
            {
                "brand": "移动端查询品牌",
                "model_name": "移动端车架查询车型",
                "vehicle_category": "三轮车",
                "vehicle_type": "三开",
                "battery_spec": "60V20Ah",
                "status": "在售",
                "skus": [{"color": "测试蓝"}],
            },
        ),
    )
    assert create_res.status_code == 201
    vehicle = create_res.json()
    sku = vehicle["skus"][0]
    inbound_at = datetime.now(timezone.utc)
    db_session.add(
        VehicleUnit(
            frame_number=frame_number,
            vehicle_id=uuid.UUID(vehicle["id"]),
            sku_id=uuid.UUID(sku["id"]),
            order_id=None,
            order_no="SI-MOBILE-001",
            source_order_type="stock_in",
            vehicle_name=vehicle["model_name"],
            sku_color=sku["color"],
            supplier_name="移动端供应商",
            handler_name="手机仓管",
            warehouse_name="主仓库",
            inbound_at=inbound_at,
            status="in_stock",
            needs_plate=True,
            needs_inspection=True,
            inspection_status="pending",
            plate_status="pending",
        )
    )
    await db_session.flush()

    lookup_res = await client.get(
        "/api/v1/vehicles/units/by-frame",
        params={"frame_number": frame_number.lower()},
    )

    assert lookup_res.status_code == 200
    body = lookup_res.json()
    assert body["frame_number"] == frame_number
    assert body["vehicle_id"] == vehicle["id"]
    assert body["vehicle_name"] == vehicle["model_name"]
    assert body["brand"] == "移动端查询品牌"
    assert body["sku_color"] == "测试蓝"
    assert body["warehouse_name"] == "主仓库"
    assert body["status"] == "in_stock"
    assert body["needs_plate"] is True
    assert body["inspection_status"] == "pending"


@pytest.mark.asyncio
async def test_lookup_vehicle_unit_by_frame_number_returns_404(client: AsyncClient):
    lookup_res = await client.get(
        "/api/v1/vehicles/units/by-frame",
        params={"frame_number": "JCGMOBILE4040001"},
    )

    assert lookup_res.status_code == 404
    assert lookup_res.json()["detail"] == "车辆台账不存在"


@pytest.mark.asyncio
async def test_vehicle_stats_aggregate_in_sql(client: AsyncClient):
    before_res = await client.get("/api/v1/vehicles/stats")
    assert before_res.status_code == 200
    before = before_res.json()

    create_res = await client.post(
        "/api/v1/vehicles",
        json=await with_color_group(client, {
            "brand": "金彭",
            "model_name": "统计专用车型",
            "vehicle_category": "三轮车",
            "vehicle_type": "三开",
            "battery_spec": "60V20Ah",
            "sale_price": 3999,
            "status": "在售",
            "skus": [{"color": "统计灰"}],
        }),
    )
    assert create_res.status_code == 201

    after_res = await client.get("/api/v1/vehicles/stats")
    assert after_res.status_code == 200
    after = after_res.json()
    assert after["total_models"] == before["total_models"] + 1
    assert after["out_of_stock_models"] == before["out_of_stock_models"] + 1


@pytest.mark.asyncio
async def test_internal_stock_risk_query_remains_available_for_warnings(
    db_session: AsyncSession,
):
    owner = await db_session.get(
        User,
        uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100"),
    )
    assert owner is not None

    low_stock_vehicle = Vehicle(
        owner_user_id=owner.id,
        brand="风险查询测试",
        model_name="内部风险筛选低库存",
        model_name_normalized="内部风险筛选低库存",
        vehicle_category="两轮车",
        stock_warning=2,
        status="在售",
    )
    out_of_stock_vehicle = Vehicle(
        owner_user_id=owner.id,
        brand="风险查询测试",
        model_name="内部风险筛选缺货",
        model_name_normalized="内部风险筛选缺货",
        vehicle_category="两轮车",
        stock_warning=2,
        status="在售",
    )
    normal_stock_vehicle = Vehicle(
        owner_user_id=owner.id,
        brand="风险查询测试",
        model_name="内部风险筛选库存充足",
        model_name_normalized="内部风险筛选库存充足",
        vehicle_category="两轮车",
        stock_warning=2,
        status="在售",
    )
    db_session.add_all(
        [low_stock_vehicle, out_of_stock_vehicle, normal_stock_vehicle]
    )
    await db_session.flush()
    db_session.add_all(
        [
            VehicleSKU(vehicle_id=low_stock_vehicle.id, color="低库存色", stock=1),
            VehicleSKU(vehicle_id=normal_stock_vehicle.id, color="充足色", stock=3),
        ]
    )
    await db_session.flush()

    service = VehicleService(db_session, owner)
    low_stock_result = await service.list_vehicles(
        product_type="整车",
        search="内部风险筛选",
        stock_risk="low_stock",
    )
    out_of_stock_result = await service.list_vehicles(
        product_type="整车",
        search="内部风险筛选",
        stock_risk="out_of_stock",
    )

    assert [item.model_name for item in low_stock_result.items] == ["内部风险筛选低库存"]
    assert [item.model_name for item in out_of_stock_result.items] == ["内部风险筛选缺货"]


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
    res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert res.status_code == 400
    assert "颜色重复" in res.json()["detail"]


@pytest.mark.asyncio
async def test_create_vehicle_rejects_duplicate_model_name(client: AsyncClient):
    payload = {
        "brand": "同名测试A",
        "model_name": "重复车型 Model X",
        "vehicle_category": "两轮车",
        "battery_spec": "60V20Ah",
        "status": "在售",
        "skus": [{"color": "浅蓝"}],
    }
    create_res = await client.post(
        "/api/v1/vehicles",
        json=await with_color_group(client, payload),
    )
    assert create_res.status_code == 201

    duplicate_payload = {
        "brand": "同名测试B",
        "model_name": " 重复车型   model x ",
        "vehicle_category": "两轮车",
        "battery_spec": "60V20Ah",
        "status": "在售",
        "skus": [{"color": "深灰"}],
    }
    duplicate_res = await client.post(
        "/api/v1/vehicles",
        json=await with_color_group(client, duplicate_payload),
    )
    assert duplicate_res.status_code == 400
    assert "车型名称已存在" in duplicate_res.json()["detail"]


@pytest.mark.asyncio
async def test_update_vehicle_rejects_duplicate_model_name(client: AsyncClient):
    source_payload = {
        "brand": "编辑同名测试",
        "model_name": "编辑同名来源",
        "vehicle_category": "两轮车",
        "battery_spec": "60V20Ah",
        "status": "在售",
        "skus": [{"color": "珍珠白"}],
    }
    source_res = await client.post(
        "/api/v1/vehicles",
        json=await with_color_group(client, source_payload),
    )
    assert source_res.status_code == 201

    target_payload = {
        "brand": "编辑同名测试",
        "model_name": "编辑同名目标",
        "vehicle_category": "两轮车",
        "battery_spec": "60V20Ah",
        "status": "在售",
        "skus": [{"color": "曜石黑"}],
    }
    target_res = await client.post(
        "/api/v1/vehicles",
        json=await with_color_group(client, target_payload),
    )
    assert target_res.status_code == 201

    update_res = await client.put(
        f"/api/v1/vehicles/{target_res.json()['id']}",
        json={"model_name": " 编辑同名来源 "},
    )
    assert update_res.status_code == 400
    assert "车型名称已存在" in update_res.json()["detail"]


@pytest.mark.asyncio
async def test_update_vehicle_allows_keeping_own_model_name(client: AsyncClient):
    payload = {
        "brand": "保留原名测试",
        "model_name": "保留原名 Model Y",
        "vehicle_category": "两轮车",
        "battery_spec": "60V20Ah",
        "status": "在售",
        "skus": [{"color": "云母灰"}],
    }
    create_res = await client.post(
        "/api/v1/vehicles",
        json=await with_color_group(client, payload),
    )
    assert create_res.status_code == 201

    update_res = await client.put(
        f"/api/v1/vehicles/{create_res.json()['id']}",
        json={"model_name": " 保留原名   model y "},
    )
    assert update_res.status_code == 200
    assert update_res.json()["model_name"] == "保留原名   model y"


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
            "role": "仓管",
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
