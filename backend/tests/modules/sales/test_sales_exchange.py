import pytest

from tests.helpers import with_color_group
from .test_stock_out import confirm_stock_in, create_account, create_vehicle_with_sku, self_plate_inputs


@pytest.mark.asyncio
async def test_sales_exchange_meta_uses_lazy_target_options(client):
    source_vehicle = await create_vehicle_with_sku(client)
    payload = {
        "brand": "宗申",
        "model_name": "T1",
        "vehicle_category": "三轮车",
        "vehicle_type": "三开",
        "battery_spec": "72V45Ah",
        "cost_price": 3800,
        "sale_price": 4599,
        "wholesale_price": 4180,
        "status": "在售",
        "skus": [{"color": "红色"}],
    }
    replacement_vehicle = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert replacement_vehicle.status_code == 201

    source_sku_id = source_vehicle["skus"][0]["id"]
    replacement_sku_id = replacement_vehicle.json()["skus"][0]["id"]
    await confirm_stock_in(client, source_sku_id, ["L6TSXL00000000001"])
    await confirm_stock_in(client, replacement_sku_id, ["L6TSXL00000000002"])

    meta_res = await client.get("/api/v1/sales-exchange-orders/meta")
    assert meta_res.status_code == 200
    assert meta_res.json()["product_options"] == []

    vehicle_res = await client.get("/api/v1/sales-exchange-orders/target-vehicle-options")
    assert vehicle_res.status_code == 200
    assert any(item["vehicle_id"] == replacement_vehicle.json()["id"] for item in vehicle_res.json())

    product_res = await client.get(
        "/api/v1/sales-exchange-orders/target-product-options",
        params={"vehicle_id": replacement_vehicle.json()["id"]},
    )
    assert product_res.status_code == 200
    product_options = product_res.json()
    assert len(product_options) == 1
    option = product_options[0]
    assert option["sku_id"] == replacement_sku_id
    assert option["vehicle_id"] == replacement_vehicle.json()["id"]
    assert option["label"] == "T1 · 红色"
    assert option["brand"] == "宗申"
    assert option["model_name"] == "T1"
    assert option["color"] == "红色"
    assert option["current_stock"] == 1
    assert option["available_frame_numbers"] == []

    frame_res = await client.get(
        "/api/v1/sales-exchange-orders/target-frame-options",
        params={"sku_id": replacement_sku_id},
    )
    assert frame_res.status_code == 200
    assert frame_res.json() == {
        "sku_id": replacement_sku_id,
        "available_frame_numbers": ["L6TSXL00000000002"],
    }


@pytest.mark.asyncio
async def test_confirm_sales_exchange_updates_inventory_and_special_status(client):
    source_vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="销售换货测试账户-确认")
    payload = {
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
    }
    replacement_vehicle = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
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
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": sold_frame,
                    "vehicle_unit_inputs": self_plate_inputs(sold_frame),
                }
            ],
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

    finance_res = await client.get("/api/v1/financial-records")
    assert finance_res.status_code == 200
    finance_record = next(item for item in finance_res.json()["items"] if item["related_order_no"] == confirm_res.json()["order_no"])
    assert finance_record["related_order_type"] == "销售换货"
    assert finance_record["entry_type"] == "收入"
    assert finance_record["reference_amount"] == "300.00"
    assert finance_record["unsettled_amount"] == "300.00"


@pytest.mark.asyncio
async def test_sales_exchange_rejects_frames_from_other_source_order(client):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="销售换货测试账户-跨单")
    payload = {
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
    }
    replacement_vehicle = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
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
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": first_frames,
                    "vehicle_unit_inputs": self_plate_inputs(first_frames),
                }
            ],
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
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": source_sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": second_frames,
                    "vehicle_unit_inputs": self_plate_inputs(second_frames),
                }
            ],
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


@pytest.mark.asyncio
async def test_sales_exchange_list_can_be_filtered_by_business_type(client):
    retail_res = await client.post(
        "/api/v1/sales-exchange-orders",
        json={
            "business_type": "零售",
            "exchange_at": "2026-04-12T12:35:00Z",
            "customer_name": "零售客户",
            "handler_name": "陈学文",
            "items": [],
        },
    )
    assert retail_res.status_code == 201

    wholesale_res = await client.post(
        "/api/v1/sales-exchange-orders",
        json={
            "business_type": "批发",
            "exchange_at": "2026-04-12T12:40:00Z",
            "customer_name": "渠道客户",
            "handler_name": "陈学文",
            "items": [],
        },
    )
    assert wholesale_res.status_code == 201

    retail_list_res = await client.get(
        "/api/v1/sales-exchange-orders",
        params={"business_type": "零售"},
    )
    assert retail_list_res.status_code == 200
    assert [item["order_no"] for item in retail_list_res.json()["items"]] == [retail_res.json()["order_no"]]

    wholesale_list_res = await client.get(
        "/api/v1/sales-exchange-orders",
        params={"business_type": "批发"},
    )
    assert wholesale_list_res.status_code == 200
    assert [item["order_no"] for item in wholesale_list_res.json()["items"]] == [wholesale_res.json()["order_no"]]
