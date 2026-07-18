import pytest

from .test_stock_in import create_vehicle_with_sku


async def confirm_stock_in(client, sku_id: str, frame_numbers: list[str], warehouse_name: str | None = None):
    payload = {
        "inbound_at": "2026-04-10T09:00:00Z",
        "supplier_name": "换货前库存供应商",
        "handler_name": "陈学文",
        "items": [
            {
                "sku_id": sku_id,
                "quantity": len(frame_numbers),
                "unit_cost": 3200,
                "frame_numbers": frame_numbers,
            }
        ],
    }
    if warehouse_name:
        payload["warehouse_name"] = warehouse_name
    res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json=payload,
    )
    assert res.status_code == 201
    return res.json()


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
async def test_purchase_exchange_source_detail_exposes_exchangeable_frames(client):
    first_vehicle = await create_vehicle_with_sku(client)
    second_vehicle = await create_vehicle_with_sku(client, model_name="福悦2")
    from_sku_id = first_vehicle["skus"][0]["id"]
    to_sku_id = second_vehicle["skus"][0]["id"]
    from_frames = ["L6CGHHSOPT0000001", "L6CGHHSOPT0000002"]
    stock_in_order = await confirm_stock_in(client, from_sku_id, from_frames)

    list_res = await client.get(
        "/api/v1/purchase-exchange-orders/source-stock-in-orders",
        params={"supplier_name": "换货前库存供应商"},
    )
    assert list_res.status_code == 200
    assert any(item["id"] == stock_in_order["id"] for item in list_res.json())

    exchange_res = await client.post(
        "/api/v1/purchase-exchange-orders/confirm",
        json={
            "exchange_at": "2026-04-12T09:00:00Z",
            "source_stock_in_order_id": stock_in_order["id"],
            "source_stock_in_order_no": stock_in_order["order_no"],
            "supplier_name": "换货前库存供应商",
            "handler_name": "陈学文",
            "items": [
                {
                    "from_sku_id": from_sku_id,
                    "to_sku_id": to_sku_id,
                    "quantity": 1,
                    "frame_numbers": [from_frames[0]],
                    "to_frame_numbers": ["L6CGHHSOPT0000003"],
                    "difference_amount": 0,
                }
            ],
        },
    )
    assert exchange_res.status_code == 201

    detail_res = await client.get(
        f"/api/v1/purchase-exchange-orders/source-stock-in-orders/{stock_in_order['id']}"
    )
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["order_no"] == stock_in_order["order_no"]
    item = detail["items"][0]
    assert item["sku_id"] == from_sku_id
    assert item["source_quantity"] == 2
    assert item["available_quantity"] == 1
    assert item["available_frame_numbers"] == [from_frames[1]]


@pytest.mark.asyncio
async def test_create_purchase_exchange_draft(client):
    first_vehicle = await create_vehicle_with_sku(client)
    second_vehicle = await create_vehicle_with_sku(client, model_name="福悦2")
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
                    "frame_numbers": ["L6CGHHDRAFT000001", "L6CGHHDRAFT000002"],
                    "to_frame_numbers": ["L6CGHHDRAFT000003", "L6CGHHDRAFT000004"],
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
    second_vehicle = await create_vehicle_with_sku(client, model_name="福悦3")
    from_sku_id = first_vehicle["skus"][0]["id"]
    to_sku_id = second_vehicle["skus"][0]["id"]
    from_frame = "L6CGHH00000000001"
    to_frame = "L6CGHH00000000002"
    stock_in_order = await confirm_stock_in(client, from_sku_id, [from_frame])

    res = await client.post(
        "/api/v1/purchase-exchange-orders/confirm",
        json={
            "exchange_at": "2026-04-12T09:00:00Z",
            "source_stock_in_order_id": stock_in_order["id"],
            "source_stock_in_order_no": stock_in_order["order_no"],
            "supplier_name": "金彭集团",
            "handler_name": "陈学文",
            "items": [
                {
                    "from_sku_id": from_sku_id,
                    "to_sku_id": to_sku_id,
                    "quantity": 1,
                    "frame_numbers": [from_frame],
                    "to_frame_numbers": [to_frame],
                    "difference_amount": -200,
                }
            ],
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "已完成"

    vehicles_res = await client.get("/api/v1/vehicles")
    assert vehicles_res.status_code == 200
    source_vehicle_after = next(item for item in vehicles_res.json()["items"] if item["id"] == first_vehicle["id"])
    target_vehicle_after = next(item for item in vehicles_res.json()["items"] if item["id"] == second_vehicle["id"])
    assert source_vehicle_after["skus"][0]["stock"] == 0
    assert target_vehicle_after["skus"][0]["stock"] == 1

    source_units_res = await client.get(f"/api/v1/vehicles/{first_vehicle['id']}/units")
    assert source_units_res.status_code == 200
    assert source_units_res.json()["tracked_count"] == 0

    target_units_res = await client.get(f"/api/v1/vehicles/{second_vehicle['id']}/units")
    assert target_units_res.status_code == 200
    target_units = target_units_res.json()
    assert target_units["tracked_count"] == 1
    target_unit = next(item for item in target_units["items"] if item["frame_number"] == to_frame)
    assert target_unit["warehouse_name"] == "主仓库"
    assert target_unit["source_order_type"] == "purchase_exchange"
    assert target_unit["source_order_no"] == body["order_no"]

    finance_res = await client.get("/api/v1/financial-records")
    assert finance_res.status_code == 200
    finance_record = next(item for item in finance_res.json()["items"] if item["related_order_no"] == body["order_no"])
    assert finance_record["related_order_type"] == "采购换货"
    assert finance_record["entry_type"] == "收入"
    assert finance_record["reference_amount"] == "200.00"
    assert finance_record["unsettled_amount"] == "200.00"


@pytest.mark.asyncio
async def test_confirm_purchase_exchange_rejects_from_frame_in_other_warehouse(client):
    await client.post(
        "/api/v1/warehouses",
        json={"name": "西区仓", "status": "启用", "is_default": False},
    )
    first_vehicle = await create_vehicle_with_sku(client)
    second_vehicle = await create_vehicle_with_sku(client, model_name="福悦4")
    from_sku_id = first_vehicle["skus"][0]["id"]
    to_sku_id = second_vehicle["skus"][0]["id"]
    from_frame = "L6CGHHWEST0000011"
    stock_in_order = await confirm_stock_in(client, from_sku_id, [from_frame], warehouse_name="西区仓")

    res = await client.post(
        "/api/v1/purchase-exchange-orders/confirm",
        json={
            "exchange_at": "2026-04-12T09:00:00Z",
            "source_stock_in_order_id": stock_in_order["id"],
            "source_stock_in_order_no": stock_in_order["order_no"],
            "supplier_name": "金彭集团",
            "handler_name": "陈学文",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "from_sku_id": from_sku_id,
                    "to_sku_id": to_sku_id,
                    "quantity": 1,
                    "frame_numbers": [from_frame],
                    "to_frame_numbers": ["L6CGHHWEST0000022"],
                    "difference_amount": 0,
                }
            ],
        },
    )
    assert res.status_code == 400
    assert "换出车架号不可换货" in res.json()["detail"]


@pytest.mark.asyncio
async def test_confirm_purchase_exchange_requires_source_stock_in_order(client):
    first_vehicle = await create_vehicle_with_sku(client)
    second_vehicle = await create_vehicle_with_sku(client, model_name="福悦5")
    from_sku_id = first_vehicle["skus"][0]["id"]
    to_sku_id = second_vehicle["skus"][0]["id"]
    from_frame = "L6CGHHSRC00000001"
    await confirm_stock_in(client, from_sku_id, [from_frame])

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
                    "frame_numbers": [from_frame],
                    "to_frame_numbers": ["L6CGHHSRC00000002"],
                    "difference_amount": 0,
                }
            ],
        },
    )
    assert res.status_code == 400
    assert res.json()["detail"] == "确认换货前必须选择来源入库单"
