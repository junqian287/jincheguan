import pytest
import pytest_asyncio
import uuid
from datetime import datetime, timezone
from httpx import AsyncClient, ASGITransport
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.shared.db.database import Base, get_db
from app.shared.security.security import create_access_token, get_password_hash
from app.main import app
from app.modules.catalog.application.vehicle_service import VehicleService
from app.modules.identity.domain.user import User
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.inventory.domain.warehouse import WarehouseStockBalance
from app.modules.procurement.domain.stock_in import VehicleUnit
from tests.helpers import create_brand, create_color_group, with_color_group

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
    assert "status" not in data


@pytest.mark.asyncio
async def test_create_vehicle_requires_defined_vehicle_type(client: AsyncClient):
    color_group = await create_color_group(
        client,
        ["墨绿"],
        brand="未定义分类品牌",
    )
    res = await client.post(
        "/api/v1/vehicles",
        json={
            "brand": "未定义分类品牌",
            "model_name": "未定义分类车型",
            "vehicle_category": "三轮车",
            "vehicle_type": "数据库中不存在的分类",
            "color_group_id": color_group["id"],
            "skus": [{"color": "墨绿"}],
        },
    )
    assert res.status_code == 400
    assert "车型分类不存在" in res.json()["detail"]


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
    }
    res = await client.post("/api/v1/vehicles", json=payload)
    assert res.status_code == 201
    data = res.json()
    assert data["product_type"] == "电池"
    assert data["model_name"] == "4832金彭专用"
    assert data["battery_spec"] is None
    assert "status" not in data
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
        },
    )
    await client.post(
        "/api/v1/vehicles",
        json={
            "product_type": "配件",
            "brand": "宗申",
            "model_name": "后视镜",
            "compatible_model": "畅行版",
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
    )
    out_of_stock_vehicle = Vehicle(
        owner_user_id=owner.id,
        brand="风险查询测试",
        model_name="内部风险筛选缺货",
        model_name_normalized="内部风险筛选缺货",
        vehicle_category="两轮车",
        stock_warning=2,
    )
    normal_stock_vehicle = Vehicle(
        owner_user_id=owner.id,
        brand="风险查询测试",
        model_name="内部风险筛选库存充足",
        model_name_normalized="内部风险筛选库存充足",
        vehicle_category="两轮车",
        stock_warning=2,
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
async def test_update_stocked_vehicle_appends_color_without_rebuilding_existing_sku(
    client: AsyncClient,
    db_session: AsyncSession,
):
    brand = "入库后新增颜色品牌"
    original_color = "芳草白/冰沙绿"
    new_color = "鎏金灰/芳草白"
    color_group = await create_color_group(
        client,
        [original_color, new_color],
        brand=brand,
    )
    create_res = await client.post(
        "/api/v1/vehicles",
        json={
            "brand": brand,
            "model_name": "入库后新增颜色车型",
            "vehicle_category": "两轮车",
            "color_group_id": color_group["id"],
            "skus": [{"color": original_color}],
        },
    )
    assert create_res.status_code == 201
    vehicle = create_res.json()
    original_sku = vehicle["skus"][0]
    frame_number = "L6JAPPCOLOR000001"

    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-07-21T09:00:00Z",
            "supplier_name": "新增颜色测试供应商",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": original_sku["id"],
                    "quantity": 1,
                    "unit_cost": 7610,
                    "frame_numbers": [frame_number],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    update_res = await client.put(
        f"/api/v1/vehicles/{vehicle['id']}",
        json={
            "skus": [
                {"color": original_color},
                {"color": new_color},
            ]
        },
    )

    assert update_res.status_code == 200
    skus_by_color = {sku["color"]: sku for sku in update_res.json()["skus"]}
    assert skus_by_color[original_color]["id"] == original_sku["id"]
    assert skus_by_color[original_color]["stock"] == 1
    assert skus_by_color[new_color]["id"] != original_sku["id"]
    assert skus_by_color[new_color]["stock"] == 0

    unit = (
        await db_session.execute(
            select(VehicleUnit).where(VehicleUnit.frame_number == frame_number)
        )
    ).scalar_one()
    assert unit.sku_id == uuid.UUID(original_sku["id"])

    original_balance = (
        await db_session.execute(
            select(WarehouseStockBalance).where(
                WarehouseStockBalance.sku_id == uuid.UUID(original_sku["id"])
            )
        )
    ).scalar_one()
    assert original_balance.quantity == 1
    new_balance = (
        await db_session.execute(
            select(WarehouseStockBalance).where(
                WarehouseStockBalance.sku_id
                == uuid.UUID(skus_by_color[new_color]["id"])
            )
        )
    ).scalar_one_or_none()
    assert new_balance is None

    remove_res = await client.put(
        f"/api/v1/vehicles/{vehicle['id']}",
        json={"skus": [{"color": new_color}]},
    )
    assert remove_res.status_code == 400
    assert "已有颜色不能删除或改名，只能新增颜色" in remove_res.json()["detail"]
    assert original_color in remove_res.json()["detail"]


@pytest.mark.asyncio
async def test_vehicle_types_are_shared_within_company(
    client: AsyncClient,
    db_session: AsyncSession,
):
    create_type_res = await client.post(
        "/api/v1/vehicle-types", json={"name": "工程平板"}
    )
    assert create_type_res.status_code == 201
    created_type = create_type_res.json()

    update_type_res = await client.put(
        f"/api/v1/vehicle-types/{created_type['id']}",
        json={"name": "工程平板车"},
    )
    assert update_type_res.status_code == 200
    assert update_type_res.json()["name"] == "工程平板车"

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
    shared_res = await client.get("/api/v1/vehicle-types")
    assert shared_res.status_code == 200
    assert "工程平板车" in [item["name"] for item in shared_res.json()]

    other_company_user = User(
        username="vehicle_type_other_company",
        real_name="其他公司分类测试用户",
        password_hash=get_password_hash("test123456"),
        role="超级管理员",
        status="启用",
    )
    db_session.add(other_company_user)
    await db_session.flush()
    client.headers["Authorization"] = f"Bearer {create_access_token(str(other_company_user.id))}"
    isolated_res = await client.get("/api/v1/vehicle-types")
    assert isolated_res.status_code == 200
    assert "工程平板车" not in [item["name"] for item in isolated_res.json()]

    client.headers["Authorization"] = (
        f"Bearer {create_access_token('4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100')}"
    )
    delete_res = await client.delete(
        f"/api/v1/vehicle-types/{created_type['id']}"
    )
    assert delete_res.status_code == 204


@pytest.mark.asyncio
async def test_vehicle_types_can_be_reordered(client: AsyncClient):
    for name in ("排序分类甲", "排序分类乙"):
        create_res = await client.post("/api/v1/vehicle-types", json={"name": name})
        assert create_res.status_code == 201
    list_res = await client.get("/api/v1/vehicle-types")
    assert list_res.status_code == 200
    reversed_items = list(reversed(list_res.json()))
    reorder_res = await client.put(
        "/api/v1/vehicle-types/reorder",
        json=[
            {"id": item["id"], "sort_order": index}
            for index, item in enumerate(reversed_items)
        ],
    )
    assert reorder_res.status_code == 200
    assert [item["id"] for item in reorder_res.json()] == [
        item["id"] for item in reversed_items
    ]


@pytest.mark.asyncio
async def test_vehicle_type_rename_updates_current_vehicles_and_used_type_cannot_delete(
    client: AsyncClient,
):
    type_res = await client.post("/api/v1/vehicle-types", json={"name": "自定义棚车"})
    assert type_res.status_code == 201
    vehicle_res = await client.post(
        "/api/v1/vehicles",
        json=await with_color_group(
            client,
            {
                "brand": "分类改名品牌",
                "model_name": "分类改名车型",
                "vehicle_category": "三轮车",
                "vehicle_type": "自定义棚车",
                "skus": [{"color": "玄青"}],
            },
        ),
    )
    assert vehicle_res.status_code == 201

    rename_res = await client.put(
        f"/api/v1/vehicle-types/{type_res.json()['id']}",
        json={"name": "自定义篷车"},
    )
    assert rename_res.status_code == 200
    get_res = await client.get(f"/api/v1/vehicles/{vehicle_res.json()['id']}")
    assert get_res.status_code == 200
    assert get_res.json()["vehicle_type"] == "自定义篷车"

    delete_res = await client.delete(
        f"/api/v1/vehicle-types/{type_res.json()['id']}"
    )
    assert delete_res.status_code == 400
    assert "已被车辆使用" in delete_res.json()["detail"]
