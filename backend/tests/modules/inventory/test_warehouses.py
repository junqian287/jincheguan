import pytest
from httpx import AsyncClient

from app.shared.security.security import create_access_token
from tests.helpers import with_color_group


async def create_vehicle_with_sku(client: AsyncClient):
    payload = {
        "brand": "台铃",
        "model_name": "仓库测试车",
        "vehicle_category": "两轮车",
        "vehicle_type": None,
        "battery_spec": "72V20Ah",
        "cost_price": 2800,
        "sale_price": 3699,
        "status": "在售",
        "skus": [{"color": "星光白"}],
    }
    res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert res.status_code == 201
    return res.json()


@pytest.mark.asyncio
async def test_default_warehouse_seeded_and_admin_can_manage(client: AsyncClient):
    list_res = await client.get("/api/v1/warehouses")
    assert list_res.status_code == 200
    body = list_res.json()
    assert body["total"] == 1
    assert body["items"][0]["name"] == "主仓库"
    assert body["items"][0]["is_default"] is True
    assert body["items"][0]["status"] == "启用"

    create_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "北区仓",
            "contact_name": "李四",
            "contact_phone": "13800009999",
            "address": "北区仓库街 8 号",
            "status": "启用",
            "is_default": False,
            "remark": "新增仓库",
        },
    )
    assert create_res.status_code == 201
    north_warehouse = create_res.json()
    assert north_warehouse["name"] == "北区仓"

    update_res = await client.put(
        f"/api/v1/warehouses/{north_warehouse['id']}",
        json={
            "name": "北区仓",
            "contact_name": "李四",
            "contact_phone": "13800009999",
            "address": "北区仓库街 8 号",
            "status": "启用",
            "is_default": True,
            "remark": "切为默认仓库",
        },
    )
    assert update_res.status_code == 200
    assert update_res.json()["is_default"] is True

    refreshed_res = await client.get("/api/v1/warehouses")
    assert refreshed_res.status_code == 200
    refreshed_body = refreshed_res.json()
    assert refreshed_body["total"] == 2
    default_item = next(item for item in refreshed_body["items"] if item["name"] == "北区仓")
    original_item = next(item for item in refreshed_body["items"] if item["name"] == "主仓库")
    assert default_item["is_default"] is True
    assert original_item["is_default"] is False


@pytest.mark.asyncio
async def test_admin_can_delete_unused_non_default_warehouse(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "临时仓",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_res.status_code == 201
    temp_warehouse = create_res.json()

    delete_res = await client.delete(f"/api/v1/warehouses/{temp_warehouse['id']}")
    assert delete_res.status_code == 204

    list_res = await client.get("/api/v1/warehouses")
    assert list_res.status_code == 200
    names = [item["name"] for item in list_res.json()["items"]]
    assert "临时仓" not in names


@pytest.mark.asyncio
async def test_default_warehouse_cannot_be_deleted(client: AsyncClient):
    list_res = await client.get("/api/v1/warehouses")
    assert list_res.status_code == 200
    default_warehouse = next(item for item in list_res.json()["items"] if item["is_default"])

    delete_res = await client.delete(f"/api/v1/warehouses/{default_warehouse['id']}")
    assert delete_res.status_code == 400
    assert "默认仓库不能删除" in delete_res.json()["detail"]


@pytest.mark.asyncio
async def test_non_admin_can_list_but_cannot_manage_warehouses(client: AsyncClient):
    create_user_res = await client.post(
        "/api/v1/users",
        json={
            "username": "warehouse_staff",
            "password": "Warehouse-pass-2024",
            "real_name": "仓库员工",
            "role": "仓管",
            "status": "启用",
        },
    )
    assert create_user_res.status_code == 201
    employee = create_user_res.json()
    employee_headers = {"Authorization": f"Bearer {create_access_token(employee['id'])}"}

    list_res = await client.get("/api/v1/warehouses", headers=employee_headers)
    assert list_res.status_code == 200
    assert list_res.json()["total"] >= 1

    create_res = await client.post(
        "/api/v1/warehouses",
        headers=employee_headers,
        json={
            "name": "员工尝试创建仓库",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_res.status_code == 400
    assert "没有权限" in create_res.json()["detail"]


@pytest.mark.asyncio
async def test_warehouse_with_in_stock_units_cannot_be_deleted(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "西区仓",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_res.status_code == 201
    warehouse = create_res.json()

    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-16T09:20:00Z",
            "supplier_name": "西区仓供应商",
            "warehouse_name": "西区仓",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2800,
                    "frame_numbers": ["TLY000000000003"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    delete_res = await client.delete(f"/api/v1/warehouses/{warehouse['id']}")
    assert delete_res.status_code == 400
    assert "还有在库车辆" in delete_res.json()["detail"]


@pytest.mark.asyncio
async def test_order_meta_uses_managed_warehouses_and_rejects_invalid_warehouse(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "南区仓",
            "status": "启用",
            "is_default": True,
        },
    )
    assert create_res.status_code == 201

    stock_in_meta_res = await client.get("/api/v1/stock-in-orders/meta")
    assert stock_in_meta_res.status_code == 200
    assert stock_in_meta_res.json()["warehouses"][0] == "南区仓"

    stock_out_meta_res = await client.get("/api/v1/stock-out-orders/meta")
    assert stock_out_meta_res.status_code == 200
    assert stock_out_meta_res.json()["warehouses"][0] == "南区仓"

    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    invalid_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-16T09:00:00Z",
            "supplier_name": "仓库供应商",
            "warehouse_name": "不存在仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2800,
                    "frame_numbers": ["TLY000000000001"],
                }
            ],
        },
    )
    assert invalid_res.status_code == 400
    assert "所选仓库不存在或已停用" in invalid_res.json()["detail"]

    valid_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-16T09:10:00Z",
            "supplier_name": "仓库供应商",
            "warehouse_name": "南区仓",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2800,
                    "frame_numbers": ["TLY000000000002"],
                }
            ],
        },
    )
    assert valid_res.status_code == 201
    assert valid_res.json()["warehouse_name"] == "南区仓"


@pytest.mark.asyncio
async def test_vehicle_units_can_transfer_between_warehouses(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "西区仓",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_res.status_code == 201

    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-16T10:00:00Z",
            "supplier_name": "调拨供应商",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2800,
                    "frame_numbers": ["TLY000000000011", "TLY000000000012"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    transfer_res = await client.post(
        f"/api/v1/vehicles/{vehicle['id']}/units/transfer",
        json={
            "frame_numbers": ["TLY000000000011"],
            "target_warehouse_name": "西区仓",
        },
    )
    assert transfer_res.status_code == 200
    body = transfer_res.json()
    transferred = next(item for item in body["items"] if item["frame_number"] == "TLY000000000011")
    original = next(item for item in body["items"] if item["frame_number"] == "TLY000000000012")
    assert transferred["warehouse_name"] == "西区仓"
    assert original["warehouse_name"] == "主仓库"


@pytest.mark.asyncio
async def test_vehicle_stocktake_supports_gain_and_loss(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-16T11:00:00Z",
            "supplier_name": "盘点供应商",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2800,
                    "frame_numbers": ["TLY000000000021", "TLY000000000022"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    gain_res = await client.post(
        f"/api/v1/vehicles/{vehicle['id']}/stocktake",
        json={
            "sku_id": sku_id,
            "actual_quantity": 3,
            "remark": "盘盈 1 台",
        },
    )
    assert gain_res.status_code == 200
    gain_body = gain_res.json()
    assert gain_body["current_stock"] == 3
    assert gain_body["tracked_count"] == 2
    assert gain_body["untracked_count"] == 1

    loss_res = await client.post(
        f"/api/v1/vehicles/{vehicle['id']}/stocktake",
        json={
            "sku_id": sku_id,
            "actual_quantity": 1,
            "frame_numbers": ["TLY000000000021"],
            "remark": "盘亏 2 台",
        },
    )
    assert loss_res.status_code == 200
    loss_body = loss_res.json()
    assert loss_body["current_stock"] == 1
    assert loss_body["tracked_count"] == 1
    assert loss_body["untracked_count"] == 0
    assert {item["frame_number"] for item in loss_body["items"]} == {"TLY000000000022"}
