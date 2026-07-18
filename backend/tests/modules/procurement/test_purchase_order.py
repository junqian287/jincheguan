import pytest
from httpx import AsyncClient

from tests.helpers import create_brand, with_color_group


async def create_vehicle_with_sku(client: AsyncClient):
    payload = {
        "brand": "宗申",
        "model_name": "先锋 Pro",
        "vehicle_category": "三轮车",
        "vehicle_type": "全棚",
        "battery_spec": "72V32Ah",
        "cost_price": 5600,
        "sale_price": 6999,
        "status": "在售",
        "skus": [{"color": "灰银"}],
    }
    res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert res.status_code == 201
    return res.json()


async def create_battery_product(client: AsyncClient):
    await create_brand(client, "天能")
    res = await client.post(
        "/api/v1/vehicles",
        json={
            "product_type": "电池",
            "brand": "天能",
            "model_name": "60V32Ah",
            "battery_spec": "60V32Ah",
            "cost_price": 800,
            "sale_price": 980,
            "status": "在售",
            "skus": [],
        },
    )
    assert res.status_code == 201
    return res.json()


async def create_accessory_product(client: AsyncClient):
    await create_brand(client, "宗申配件")
    res = await client.post(
        "/api/v1/vehicles",
        json={
            "product_type": "配件",
            "brand": "宗申配件",
            "model_name": "先锋前挡风",
            "compatible_model": "先锋 Pro",
            "cost_price": 120,
            "sale_price": 180,
            "status": "在售",
        },
    )
    assert res.status_code == 201
    return res.json()


async def create_supplier(client: AsyncClient, name: str = "宗申厂家"):
    res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "企业",
            "name": name,
            "roles": ["供应商"],
            "status": "启用",
        },
    )
    assert res.status_code == 201
    return res.json()


@pytest.mark.asyncio
async def test_purchase_order_meta_uses_lazy_vehicle_and_product_options(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    battery = await create_battery_product(client)
    accessory = await create_accessory_product(client)
    sku_id = vehicle["skus"][0]["id"]

    meta_res = await client.get("/api/v1/purchase-orders/meta")
    assert meta_res.status_code == 200
    assert meta_res.json()["product_options"] == []

    vehicle_res = await client.get("/api/v1/purchase-orders/vehicle-options")
    assert vehicle_res.status_code == 200
    vehicle_options = vehicle_res.json()
    assert any(item["vehicle_id"] == vehicle["id"] for item in vehicle_options)
    assert all(item["vehicle_category"] is not None for item in vehicle_options)
    battery_option = next(item for item in vehicle_options if item["vehicle_id"] == battery["id"])
    assert battery_option["product_type"] == "电池"
    assert battery_option["vehicle_category"] == "电池"
    assert battery_option["requires_frame_tracking"] is False
    accessory_option = next(item for item in vehicle_options if item["vehicle_id"] == accessory["id"])
    assert accessory_option["product_type"] == "配件"
    assert accessory_option["compatible_model"] == "先锋 Pro"
    assert accessory_option["requires_frame_tracking"] is False

    product_res = await client.get(
        "/api/v1/purchase-orders/product-options",
        params={"vehicle_id": vehicle["id"]},
    )
    assert product_res.status_code == 200
    product_options = product_res.json()
    assert len(product_options) == 1
    option = product_options[0]
    assert option["sku_id"] == sku_id
    assert option["vehicle_id"] == vehicle["id"]
    assert option["label"] == "先锋 Pro · 灰银"
    assert option["brand"] == "宗申"
    assert option["model_name"] == "先锋 Pro"
    assert option["product_type"] == "整车"
    assert option["requires_frame_tracking"] is True
    assert option["vehicle_category"] == "三轮车"
    assert option["vehicle_type"] == "全棚"
    assert option["battery_spec"] == "72V32Ah"
    assert option["color"] == "灰银"
    assert option["current_stock"] == 0
    assert float(option["default_unit_cost"]) == 5600


@pytest.mark.asyncio
async def test_confirm_purchase_order_supports_mixed_product_types(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    battery = await create_battery_product(client)
    accessory = await create_accessory_product(client)
    await create_supplier(client, name="综合商品供应商")

    res = await client.post(
        "/api/v1/purchase-orders/confirm",
        json={
            "ordered_at": "2026-04-12T09:00:00Z",
            "supplier_name": "综合商品供应商",
            "items": [
                {"sku_id": vehicle["skus"][0]["id"], "quantity": 1, "unit_cost": 5600},
                {"sku_id": battery["skus"][0]["id"], "quantity": 2, "unit_cost": 800},
                {"sku_id": accessory["skus"][0]["id"], "quantity": 3, "unit_cost": 120},
            ],
        },
    )

    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "已下单"
    assert body["total_quantity"] == 6
    assert float(body["total_amount"]) == 7560
    assert {item["product_type"] for item in body["items"]} == {"整车", "电池", "配件"}
    assert next(item for item in body["items"] if item["product_type"] == "整车")[
        "requires_frame_tracking"
    ] is True
    assert all(
        item["requires_frame_tracking"] is False
        for item in body["items"]
        if item["product_type"] != "整车"
    )


@pytest.mark.asyncio
async def test_confirm_purchase_order_creates_unsettled_payable(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    await create_supplier(client)
    sku_id = vehicle["skus"][0]["id"]

    res = await client.post(
        "/api/v1/purchase-orders/confirm",
        json={
            "ordered_at": "2026-04-12T09:00:00Z",
            "supplier_name": "宗申厂家",
            "items": [{"sku_id": sku_id, "quantity": 3, "unit_cost": 5600}],
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "已下单"
    assert body["total_quantity"] == 3
    assert float(body["total_amount"]) == 16800

    finance_res = await client.get("/api/v1/financial-records")
    assert finance_res.status_code == 200
    rows = finance_res.json()["items"]
    record = next(item for item in rows if item["related_order_no"] == body["order_no"])
    assert record["entry_type"] == "支出"
    assert record["category"] == "进货付款"
    assert record["status"] == "未结清"
    assert record["related_order_type"] == "采购下单"
    assert record["related_order_id"] == body["id"]
    assert record["related_order_no"] == body["order_no"]
    assert record["counterparty_name"] == "宗申厂家"
    assert float(record["amount"]) == 0
    assert float(record["reference_amount"]) == 16800
    assert float(record["unsettled_amount"]) == 16800


@pytest.mark.asyncio
async def test_confirm_purchase_order_is_idempotent_with_same_key(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    await create_supplier(client, name="幂等采购供应商")
    sku_id = vehicle["skus"][0]["id"]
    payload = {
        "ordered_at": "2026-04-12T09:30:00Z",
        "supplier_name": "幂等采购供应商",
        "items": [{"sku_id": sku_id, "quantity": 2, "unit_cost": 5600}],
    }
    headers = {"Idempotency-Key": "purchase-order-confirm-duplicate"}

    first_res = await client.post("/api/v1/purchase-orders/confirm", json=payload, headers=headers)
    second_res = await client.post("/api/v1/purchase-orders/confirm", json=payload, headers=headers)

    assert first_res.status_code == 201
    assert second_res.status_code == 201
    assert first_res.json()["id"] == second_res.json()["id"]
    assert first_res.json()["order_no"] == second_res.json()["order_no"]

    finance_res = await client.get("/api/v1/financial-records", params={"search": first_res.json()["order_no"]})
    assert finance_res.status_code == 200
    related_rows = [
        item
        for item in finance_res.json()["items"]
        if item["related_order_no"] == first_res.json()["order_no"]
    ]
    assert len(related_rows) == 1


@pytest.mark.asyncio
async def test_draft_purchase_order_does_not_create_payable(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    draft_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "ordered_at": "2026-04-12T10:00:00Z",
            "supplier_name": "草稿供应商",
            "items": [{"sku_id": sku_id, "quantity": 2, "unit_cost": 5500}],
        },
    )
    assert draft_res.status_code == 201
    assert draft_res.json()["status"] == "草稿"

    finance_res = await client.get("/api/v1/financial-records", params={"search": "草稿供应商"})
    assert finance_res.status_code == 200
    assert finance_res.json()["total"] == 0


@pytest.mark.asyncio
async def test_purchase_order_supports_manual_line_and_total_amount(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    await create_supplier(client, name="手工金额供应商")
    sku_id = vehicle["skus"][0]["id"]

    res = await client.post(
        "/api/v1/purchase-orders/confirm",
        json={
            "ordered_at": "2026-04-12T10:00:00Z",
            "supplier_name": "手工金额供应商",
            "total_amount": 9999,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 5600,
                    "line_total": 7000,
                }
            ],
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert float(body["items"][0]["line_total"]) == 7000
    assert float(body["total_amount"]) == 9999

    finance_res = await client.get("/api/v1/financial-records")
    record = next(item for item in finance_res.json()["items"] if item["related_order_no"] == body["order_no"])
    assert float(record["amount"]) == 0
    assert float(record["reference_amount"]) == 9999
    assert float(record["unsettled_amount"]) == 9999


@pytest.mark.asyncio
async def test_purchase_order_can_be_marked_inbound(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    await create_supplier(client, name="到货供应商")
    sku_id = vehicle["skus"][0]["id"]

    order_res = await client.post(
        "/api/v1/purchase-orders/confirm",
        json={
            "ordered_at": "2026-04-12T12:00:00Z",
            "supplier_name": "到货供应商",
            "items": [{"sku_id": sku_id, "quantity": 2, "unit_cost": 5600}],
        },
    )
    assert order_res.status_code == 201
    order = order_res.json()
    assert order["status"] == "已下单"

    inbound_res = await client.post(f"/api/v1/purchase-orders/{order['id']}/inbound")
    assert inbound_res.status_code == 200
    inbound_order = inbound_res.json()
    assert inbound_order["status"] == "已入库"
    assert inbound_order["inbound_at"] is not None
