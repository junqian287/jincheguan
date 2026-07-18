import pytest

from .test_stock_in import create_battery_product, create_vehicle_with_sku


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
async def test_purchase_return_source_detail_exposes_remaining_items(client):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6JPRSOPT00000001", "L6JPRSOPT00000002"]
    source_res = await client.post(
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
    assert source_res.status_code == 201
    source_order = source_res.json()

    list_res = await client.get(
        "/api/v1/purchase-return-orders/source-stock-in-orders",
        params={"supplier_name": "金彭集团"},
    )
    assert list_res.status_code == 200
    assert any(item["id"] == source_order["id"] for item in list_res.json())

    confirm_res = await client.post(
        "/api/v1/purchase-return-orders/confirm",
        json={
            "return_at": "2026-04-10T09:00:00Z",
            "source_stock_in_order_id": source_order["id"],
            "source_stock_in_order_no": source_order["order_no"],
            "supplier_name": "金彭集团",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 3200,
                    "frame_numbers": [frame_numbers[0]],
                }
            ],
        },
    )
    assert confirm_res.status_code == 201

    detail_res = await client.get(
        f"/api/v1/purchase-return-orders/source-stock-in-orders/{source_order['id']}"
    )
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["order_no"] == source_order["order_no"]
    item = detail["items"][0]
    assert item["sku_id"] == sku_id
    assert item["source_quantity"] == 2
    assert item["available_quantity"] == 1
    assert item["available_frame_numbers"] == [frame_numbers[1]]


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
    stock_in_order = inbound_res.json()

    confirm_res = await client.post(
        "/api/v1/purchase-return-orders/confirm",
        json={
            "return_at": "2026-04-10T09:00:00Z",
            "source_stock_in_order_id": stock_in_order["id"],
            "source_stock_in_order_no": stock_in_order["order_no"],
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

    finance_res = await client.get("/api/v1/financial-records")
    assert finance_res.status_code == 200
    finance_record = next(item for item in finance_res.json()["items"] if item["related_order_no"] == confirm_res.json()["order_no"])
    assert finance_record["related_order_type"] == "采购退货"
    assert finance_record["entry_type"] == "收入"
    assert finance_record["reference_amount"] == "6400.00"
    assert finance_record["unsettled_amount"] == "6400.00"


@pytest.mark.asyncio
async def test_purchase_return_quantity_only_product_uses_source_quantity(client):
    product = await create_battery_product(client)
    sku_id = product["skus"][0]["id"]
    source_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-09T09:00:00Z",
            "supplier_name": "超威",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 5, "unit_cost": 420, "frame_numbers": []}],
        },
    )
    assert source_res.status_code == 201
    source_order = source_res.json()
    extra_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-09T10:00:00Z",
            "supplier_name": "超威",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 5, "unit_cost": 420, "frame_numbers": []}],
        },
    )
    assert extra_res.status_code == 201

    confirm_res = await client.post(
        "/api/v1/purchase-return-orders/confirm",
        json={
            "return_at": "2026-04-10T09:00:00Z",
            "source_stock_in_order_id": source_order["id"],
            "source_stock_in_order_no": source_order["order_no"],
            "supplier_name": "超威",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 3, "unit_cost": 420, "frame_numbers": []}],
        },
    )
    assert confirm_res.status_code == 201

    exceed_res = await client.post(
        "/api/v1/purchase-return-orders/confirm",
        json={
            "return_at": "2026-04-10T10:00:00Z",
            "source_stock_in_order_id": source_order["id"],
            "source_stock_in_order_no": source_order["order_no"],
            "supplier_name": "超威",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 3, "unit_cost": 420, "frame_numbers": []}],
        },
    )
    assert exceed_res.status_code == 400
    assert "超过来源入库单可退数量" in exceed_res.json()["detail"]


@pytest.mark.asyncio
async def test_confirm_purchase_return_requires_source_stock_in_order(client):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6JPRSRC000000001"]

    inbound_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-09T09:00:00Z",
            "supplier_name": "金彭集团",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_cost": 3200, "frame_numbers": frame_numbers}],
        },
    )
    assert inbound_res.status_code == 201

    confirm_res = await client.post(
        "/api/v1/purchase-return-orders/confirm",
        json={
            "return_at": "2026-04-10T09:00:00Z",
            "supplier_name": "金彭集团",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_cost": 3200, "frame_numbers": frame_numbers}],
        },
    )
    assert confirm_res.status_code == 400
    assert confirm_res.json()["detail"] == "确认退货前必须选择来源入库单"


@pytest.mark.asyncio
async def test_void_confirmed_purchase_return_reverses_inventory_and_finance(client):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6JPRVOID00000001"]

    inbound_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-09T09:00:00Z",
            "supplier_name": "金彭集团",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_cost": 3200, "frame_numbers": frame_numbers}],
        },
    )
    assert inbound_res.status_code == 201
    stock_in_order = inbound_res.json()

    confirm_res = await client.post(
        "/api/v1/purchase-return-orders/confirm",
        json={
            "return_at": "2026-04-10T09:00:00Z",
            "source_stock_in_order_id": stock_in_order["id"],
            "source_stock_in_order_no": stock_in_order["order_no"],
            "supplier_name": "金彭集团",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_cost": 3200, "frame_numbers": frame_numbers}],
        },
    )
    assert confirm_res.status_code == 201
    order = confirm_res.json()

    finance_res = await client.get("/api/v1/financial-records")
    source_record = next(item for item in finance_res.json()["items"] if item["related_order_no"] == order["order_no"])
    pay_res = await client.post(
        f"/api/v1/financial-records/{source_record['id']}/pay",
        json={"amount": 3200, "payment_method": "微信"},
    )
    assert pay_res.status_code == 200

    void_res = await client.post(f"/api/v1/purchase-return-orders/{order['id']}/void")
    assert void_res.status_code == 200
    assert void_res.json()["status"] == "已作废"

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 1

    finance_after_res = await client.get("/api/v1/financial-records")
    records = finance_after_res.json()["items"]
    original = next(item for item in records if item["id"] == source_record["id"])
    reversal = next(item for item in records if item["reversal_of_record_id"] == source_record["id"])
    assert original["reversal_status"] == "已冲销"
    assert original["unsettled_amount"] == "0.00"
    assert reversal["entry_type"] == "支出"
    assert reversal["reference_amount"] == "3200.00"
    assert reversal["status"] == "未结清"
