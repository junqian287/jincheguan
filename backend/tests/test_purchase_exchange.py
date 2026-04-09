import pytest

from .test_stock_in import create_vehicle_with_sku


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
