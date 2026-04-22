import pytest

from .test_stock_in import create_vehicle_with_sku


@pytest.mark.asyncio
async def test_purchase_return_meta_uses_lazy_vehicle_and_product_options(client):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    meta_res = await client.get("/api/v1/purchase-return-orders/meta")
    assert meta_res.status_code == 200
    assert meta_res.json()["product_options"] == []

    vehicle_res = await client.get("/api/v1/purchase-return-orders/vehicle-options")
    assert vehicle_res.status_code == 200
    vehicle_options = vehicle_res.json()
    assert any(item["vehicle_id"] == vehicle["id"] for item in vehicle_options)

    product_res = await client.get(
        "/api/v1/purchase-return-orders/product-options",
        params={"vehicle_id": vehicle["id"]},
    )
    assert product_res.status_code == 200
    product_options = product_res.json()
    assert len(product_options) == 1
    option = product_options[0]
    assert option["sku_id"] == sku_id
    assert option["vehicle_id"] == vehicle["id"]
    assert option["label"] == "福悦1 · 白色"
    assert option["brand"] == "金彭"
    assert option["model_name"] == "福悦1"
    assert option["vehicle_category"] == "三轮车"
    assert option["vehicle_type"] == "三开"
    assert option["battery_spec"] == "60V20Ah"
    assert option["color"] == "白色"
    assert option["current_stock"] == 0
    assert float(option["default_unit_cost"]) == 3200


@pytest.mark.asyncio
async def test_create_and_list_purchase_return_draft(client):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    create_res = await client.post(
        "/api/v1/purchase-return-orders",
        json={
            "return_at": "2026-04-09T09:00:00Z",
            "supplier_name": "金彭集团",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 3200,
                    "frame_numbers": ["L6JPR00000000001", "L6JPR00000000002"],
                }
            ],
        },
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["status"] == "草稿"
    assert body["total_quantity"] == 2

    list_res = await client.get("/api/v1/purchase-return-orders")
    assert list_res.status_code == 200
    data = list_res.json()
    assert data["total"] >= 1
    assert data["items"][0]["order_no"].startswith("CGTH")


@pytest.mark.asyncio
async def test_update_and_delete_purchase_return_draft(client):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    create_res = await client.post(
        "/api/v1/purchase-return-orders",
        json={
            "supplier_name": "测试供应商",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_cost": 3000}],
        },
    )
    order = create_res.json()

    update_res = await client.put(
        f"/api/v1/purchase-return-orders/{order['id']}",
        json={
            "supplier_name": "更新供应商",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 3, "unit_cost": 3000}],
        },
    )
    assert update_res.status_code == 200
    assert update_res.json()["supplier_name"] == "更新供应商"
    assert update_res.json()["total_quantity"] == 3

    delete_res = await client.delete(f"/api/v1/purchase-return-orders/{order['id']}")
    assert delete_res.status_code == 204


@pytest.mark.asyncio
async def test_confirm_purchase_return_order_decreases_stock(client):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6JPRCFM000000001", "L6JPRCFM000000002"]

    inbound_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-09T09:00:00Z",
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
    assert inbound_res.status_code == 201

    confirm_res = await client.post(
        "/api/v1/purchase-return-orders/confirm",
        json={
            "return_at": "2026-04-10T09:00:00Z",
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
    assert confirm_res.status_code == 201
    assert confirm_res.json()["status"] == "已退货"

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 0


@pytest.mark.asyncio
async def test_void_purchase_return_order_restores_stock(client):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6JPRVT0000000001", "L6JPRVT0000000002"]

    inbound_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-09T09:00:00Z",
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
    assert inbound_res.status_code == 201

    confirm_res = await client.post(
        "/api/v1/purchase-return-orders/confirm",
        json={
            "return_at": "2026-04-10T09:00:00Z",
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
    assert confirm_res.status_code == 201
    order_id = confirm_res.json()["id"]

    void_res = await client.post(f"/api/v1/purchase-return-orders/{order_id}/void")
    assert void_res.status_code == 200
    assert void_res.json()["status"] == "已作废"

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 2
