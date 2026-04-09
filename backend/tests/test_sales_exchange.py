import pytest

from .test_stock_out import confirm_stock_in, create_vehicle_with_sku


@pytest.mark.asyncio
async def test_confirm_sales_exchange_updates_inventory_and_special_status(client):
    source_vehicle = await create_vehicle_with_sku(client)
    replacement_vehicle = await client.post(
        "/api/v1/vehicles",
        json={
            "brand": "宗申",
            "model_name": "T2",
            "vehicle_category": "三轮车",
            "vehicle_type": "三开",
            "battery_spec": "72V52Ah",
            "cost_price": 3900,
            "sale_price": 4699,
            "wholesale_price": 4280,
            "status": "在售",
            "skus": [{"color": "蓝色"}],
        },
    )
    assert replacement_vehicle.status_code == 201

    source_sku_id = source_vehicle["skus"][0]["id"]
    replacement_sku_id = replacement_vehicle.json()["skus"][0]["id"]
    sold_frame = ["L6TSXH00000000001"]
    replacement_frame = ["L6TSXH00000000002"]
    await confirm_stock_in(client, source_sku_id, sold_frame)
    await confirm_stock_in(client, replacement_sku_id, replacement_frame)

    outbound_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-12T09:30:00Z",
            "customer_name": "王亿",
            "handler_name": "陈学文",
            "items": [{"sku_id": source_sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": sold_frame}],
        },
    )
    assert outbound_res.status_code == 201
    source_order = outbound_res.json()

    confirm_res = await client.post(
        "/api/v1/sales-exchange-orders/confirm",
        json={
            "exchange_at": "2026-04-12T11:00:00Z",
            "source_stock_out_order_id": source_order["id"],
            "source_stock_out_order_no": source_order["order_no"],
            "customer_name": "王亿",
            "handler_name": "陈学文",
            "items": [
                {
                    "from_sku_id": source_sku_id,
                    "to_sku_id": replacement_sku_id,
                    "quantity": 1,
                    "frame_numbers": sold_frame,
                    "to_frame_numbers": replacement_frame,
                    "difference_amount": 300,
                }
            ],
        },
    )
    assert confirm_res.status_code == 201
    assert confirm_res.json()["status"] == "已完成"

    stock_out_detail_res = await client.get(f"/api/v1/stock-out-orders/{source_order['id']}")
    assert stock_out_detail_res.status_code == 200
    assert stock_out_detail_res.json()["special_status"] == "已换货"

    vehicles_res = await client.get("/api/v1/vehicles")
    source_vehicle_after = next(item for item in vehicles_res.json()["items"] if item["id"] == source_vehicle["id"])
    replacement_vehicle_after = next(item for item in vehicles_res.json()["items"] if item["id"] == replacement_vehicle.json()["id"])
    assert source_vehicle_after["skus"][0]["stock"] == 1
    assert replacement_vehicle_after["skus"][0]["stock"] == 0


@pytest.mark.asyncio
async def test_sales_exchange_rejects_frames_from_other_source_order(client):
    vehicle = await create_vehicle_with_sku(client)
    replacement_vehicle = await client.post(
        "/api/v1/vehicles",
        json={
            "brand": "宗申",
            "model_name": "T3",
            "vehicle_category": "三轮车",
            "vehicle_type": "三开",
            "battery_spec": "72V58Ah",
            "cost_price": 4000,
            "sale_price": 4799,
            "wholesale_price": 4380,
            "status": "在售",
            "skus": [{"color": "白色"}],
        },
    )
    assert replacement_vehicle.status_code == 201

    source_sku_id = vehicle["skus"][0]["id"]
    replacement_sku_id = replacement_vehicle.json()["skus"][0]["id"]
    first_frames = ["L6TSXH00000000003"]
    second_frames = ["L6TSXH00000000004"]
    await confirm_stock_in(client, source_sku_id, first_frames + second_frames)
    await confirm_stock_in(client, replacement_sku_id, ["L6TSXH00000000005"])

    first_order_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-12T12:00:00Z",
            "customer_name": "王亿",
            "handler_name": "陈学文",
            "items": [{"sku_id": source_sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": first_frames}],
        },
    )
    assert first_order_res.status_code == 201
    source_order = first_order_res.json()

    second_order_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-12T12:05:00Z",
            "customer_name": "王亿",
            "handler_name": "陈学文",
            "items": [{"sku_id": source_sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": second_frames}],
        },
    )
    assert second_order_res.status_code == 201

    confirm_res = await client.post(
        "/api/v1/sales-exchange-orders/confirm",
        json={
            "exchange_at": "2026-04-12T12:30:00Z",
            "source_stock_out_order_id": source_order["id"],
            "source_stock_out_order_no": source_order["order_no"],
            "customer_name": "王亿",
            "handler_name": "陈学文",
            "items": [
                {
                    "from_sku_id": source_sku_id,
                    "to_sku_id": replacement_sku_id,
                    "quantity": 1,
                    "frame_numbers": second_frames,
                    "to_frame_numbers": ["L6TSXH00000000005"],
                    "difference_amount": 0,
                }
            ],
        },
    )
    assert confirm_res.status_code == 400
    assert "不属于所选销售出库单" in confirm_res.json()["detail"]
