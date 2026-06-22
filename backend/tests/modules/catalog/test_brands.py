import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_brand_crud_status_and_uniqueness(client: AsyncClient):
    create_res = await client.post("/api/v1/brands", json={"name": " 金彭  "})
    assert create_res.status_code == 201
    brand = create_res.json()
    assert brand["name"] == "金彭"
    assert brand["status"] == "启用"

    list_res = await client.get("/api/v1/brands")
    assert list_res.status_code == 200
    assert any(item["name"] == "金彭" for item in list_res.json())

    disable_res = await client.put(
        f"/api/v1/brands/{brand['id']}",
        json={"name": "金彭", "status": "停用"},
    )
    assert disable_res.status_code == 200
    assert disable_res.json()["status"] == "停用"

    active_res = await client.get("/api/v1/brands", params={"status": "启用"})
    assert active_res.status_code == 200
    assert all(item["name"] != "金彭" for item in active_res.json())

    all_res = await client.get("/api/v1/brands", params={"status": "全部"})
    assert all_res.status_code == 200
    assert any(item["name"] == "金彭" and item["status"] == "停用" for item in all_res.json())

    duplicate_res = await client.post("/api/v1/brands", json={"name": "金彭"})
    assert duplicate_res.status_code == 400
    assert "已存在" in duplicate_res.json()["detail"]


@pytest.mark.asyncio
async def test_brand_delete_rejects_used_brand(client: AsyncClient):
    create_res = await client.post("/api/v1/brands", json={"name": "宗申"})
    assert create_res.status_code == 201
    brand = create_res.json()

    group_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "宗申", "name": "三开颜色组", "colors": ["白色"]},
    )
    assert group_res.status_code == 201

    delete_res = await client.delete(f"/api/v1/brands/{brand['id']}")
    assert delete_res.status_code == 400
    assert "已被使用" in delete_res.json()["detail"]


@pytest.mark.asyncio
async def test_brand_can_be_deleted_when_unused(client: AsyncClient):
    create_res = await client.post("/api/v1/brands", json={"name": "临时品牌"})
    assert create_res.status_code == 201
    brand = create_res.json()

    delete_res = await client.delete(f"/api/v1/brands/{brand['id']}")
    assert delete_res.status_code == 204

    list_res = await client.get("/api/v1/brands", params={"status": "全部"})
    assert list_res.status_code == 200
    assert all(item["name"] != "临时品牌" for item in list_res.json())


@pytest.mark.asyncio
async def test_legacy_vehicle_brands_endpoint_reads_brand_master(client: AsyncClient):
    create_res = await client.post("/api/v1/brands", json={"name": "空库品牌"})
    assert create_res.status_code == 201
    disabled_res = await client.post("/api/v1/brands", json={"name": "停用空库品牌"})
    assert disabled_res.status_code == 201
    update_res = await client.put(
        f"/api/v1/brands/{disabled_res.json()['id']}",
        json={"status": "停用"},
    )
    assert update_res.status_code == 200

    brands_res = await client.get("/api/v1/vehicles/brands", params={"product_type": "整车"})
    assert brands_res.status_code == 200
    brands = brands_res.json()
    assert "空库品牌" in brands
    assert "停用空库品牌" not in brands


@pytest.mark.asyncio
async def test_brand_rename_updates_current_products_and_color_groups(client: AsyncClient):
    brand_res = await client.post("/api/v1/brands", json={"name": "改名前品牌"})
    assert brand_res.status_code == 201
    brand = brand_res.json()

    group_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "改名前品牌", "name": "同步颜色组", "colors": ["白色"]},
    )
    assert group_res.status_code == 201
    group = group_res.json()

    vehicle_res = await client.post(
        "/api/v1/vehicles",
        json={
            "brand": "改名前品牌",
            "model_name": "品牌同步电池",
            "product_type": "电池",
            "battery_spec": "48V24Ah",
            "status": "在售",
        },
    )
    assert vehicle_res.status_code == 201
    vehicle = vehicle_res.json()

    update_res = await client.put(
        f"/api/v1/brands/{brand['id']}",
        json={"name": "改名后品牌"},
    )
    assert update_res.status_code == 200
    assert update_res.json()["name"] == "改名后品牌"

    group_after_res = await client.get("/api/v1/color-groups", params={"brand": "改名后品牌"})
    assert group_after_res.status_code == 200
    assert any(item["id"] == group["id"] for item in group_after_res.json())

    vehicle_after_res = await client.get(f"/api/v1/vehicles/{vehicle['id']}")
    assert vehicle_after_res.status_code == 200
    assert vehicle_after_res.json()["brand"] == "改名后品牌"
