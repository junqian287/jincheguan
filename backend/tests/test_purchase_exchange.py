import pytest

from .test_stock_in import create_vehicle_with_sku


@pytest.mark.asyncio
async def test_purchase_exchange_meta_uses_lazy_vehicle_and_product_options(client):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    meta_res = await client.get("/api/v1/purchase-exchange-orders/meta")
    assert meta_res.status_code == 200
    assert meta_res.json()["product_options"] == []

    vehicle_res = await client.get("/api/v1/purchase-exchange-orders/vehicle-options")
    assert vehicle_res.status_code == 200
    assert any(item["vehicle_id"] == vehicle["id"] for item in vehicle_res.json())

    product_res = await client.get(
        "/api/v1/purchase-exchange-orders/product-options",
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
    assert option["color"] == "白色"
    assert option["current_stock"] == 0


@pytest.mark.asyncio
async def test_create_purchase_exchange_draft(client):
    first_vehicle = await create_vehicle_with_sku(client)
    second_vehicle = await create_vehicle_with_sku(client)
    from_sku_id = first_vehicle["skus"][0]["id"]
    to_sku_id = second_vehicle["skus"][0]["id"]

    res = await client.post(
        "/api/v1/purchase-exchange-orders",
        json={
            "exchange_at": "2026-04-12T09:00:00Z",
            "supplier_name": "金彭集团",
            "handler_name": "陈学文",
            "items": [
                {
                    "from_sku_id": from_sku_id,
                    "to_sku_id": to_sku_id,
                    "quantity": 2,
                    "difference_amount": 300,
                }
            ],
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "草稿"
    assert body["total_quantity"] == 2


@pytest.mark.asyncio
async def test_confirm_purchase_exchange_order(client):
    first_vehicle = await create_vehicle_with_sku(client)
    second_vehicle = await create_vehicle_with_sku(client)
    from_sku_id = first_vehicle["skus"][0]["id"]
    to_sku_id = second_vehicle["skus"][0]["id"]

    res = await client.post(
        "/api/v1/purchase-exchange-orders/confirm",
        json={
            "exchange_at": "2026-04-12T09:00:00Z",
            "supplier_name": "金彭集团",
            "handler_name": "陈学文",
            "items": [
                {
                    "from_sku_id": from_sku_id,
                    "to_sku_id": to_sku_id,
                    "quantity": 1,
                    "difference_amount": -200,
                }
            ],
        },
    )
    assert res.status_code == 201
    assert res.json()["status"] == "已完成"


@pytest.mark.asyncio
async def test_void_purchase_exchange_order(client):
    first_vehicle = await create_vehicle_with_sku(client)
    second_vehicle = await create_vehicle_with_sku(client)
    from_sku_id = first_vehicle["skus"][0]["id"]
    to_sku_id = second_vehicle["skus"][0]["id"]

    create_res = await client.post(
        "/api/v1/purchase-exchange-orders/confirm",
        json={
            "supplier_name": "金彭集团",
            "handler_name": "陈学文",
            "items": [
                {
                    "from_sku_id": from_sku_id,
                    "to_sku_id": to_sku_id,
                    "quantity": 1,
                    "difference_amount": 0,
                }
            ],
        },
    )
    order_id = create_res.json()["id"]

    void_res = await client.post(f"/api/v1/purchase-exchange-orders/{order_id}/void")
    assert void_res.status_code == 200
    assert void_res.json()["status"] == "已作废"
