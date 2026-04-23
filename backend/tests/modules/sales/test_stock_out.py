import pytest
import uuid
from decimal import Decimal
from httpx import AsyncClient
from sqlalchemy import select

from app.modules.procurement.domain.stock_in import VehicleUnit
from app.modules.catalog.domain.vehicle import VehicleSKU


async def create_vehicle_with_sku(client: AsyncClient):
    res = await client.post(
        "/api/v1/vehicles",
        json={
            "brand": "宗申",
            "model_name": "T1",
            "vehicle_category": "三轮车",
            "vehicle_type": "三开",
            "battery_spec": "60V45Ah",
            "cost_price": 3600,
            "sale_price": 4399,
            "wholesale_price": 3980,
            "status": "在售",
            "skus": [{"color": "灰色"}],
        },
    )
    assert res.status_code == 201
    return res.json()


async def create_battery_product(client: AsyncClient):
    res = await client.post(
        "/api/v1/vehicles",
        json={
            "product_type": "电池",
            "brand": "天能",
            "battery_spec": "60V20Ah",
            "cost_price": 520,
            "sale_price": 680,
            "wholesale_price": 620,
            "status": "在售",
        },
    )
    assert res.status_code == 201
    return res.json()


async def confirm_stock_in(client: AsyncClient, sku_id: str, frame_numbers: list[str]):
    res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "宗申工厂",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": len(frame_numbers),
                    "unit_cost": 3600,
                    "frame_numbers": frame_numbers,
                }
            ],
        },
    )
    assert res.status_code == 201


async def confirm_stock_in_quantity_only(
    client: AsyncClient,
    sku_id: str,
    quantity: int,
    unit_cost: int
):
    res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-02T09:00:00Z",
            "supplier_name": "非整车供应商",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": quantity,
                    "unit_cost": unit_cost,
                    "frame_numbers": [],
                }
            ],
        },
    )
    assert res.status_code == 201


async def create_account(client: AsyncClient, name: str = "销售收款账户"):
    res = await client.post(
        "/api/v1/accounts",
        json={
            "name": name,
            "account_type": "银行卡",
            "initial_balance": 0,
            "status": "启用",
        },
    )
    assert res.status_code == 201
    return res.json()


@pytest.mark.asyncio
async def test_confirm_stock_out_order_updates_stock(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6T00000000000001", "L6T00000000000002"]
    await confirm_stock_in(client, sku_id, frame_numbers)

    create_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "批发",
            "outbound_at": "2026-04-03T10:00:00Z",
            "customer_name": "南城批发商",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3980,
                    "frame_numbers": [frame_numbers[0]],
                }
            ],
        },
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["status"] == "已出库"
    assert body["total_quantity"] == 1
    assert body["account_id"] == account["id"]

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 1

    finance_res = await client.get("/api/v1/financial-records")
    assert finance_res.status_code == 200
    finance_record = next(item for item in finance_res.json()["items"] if item["related_order_no"] == body["order_no"])
    assert finance_record["entry_type"] == "收入"
    assert finance_record["category"] == "批发收款"
    assert finance_record["account_id"] == account["id"]
    assert finance_record["status"] == "已结清"
    assert finance_record["reference_amount"] == "3980.00"

    account_stats_res = await client.get("/api/v1/accounts/stats")
    assert account_stats_res.status_code == 200
    assert account_stats_res.json()["total_balance"] == "3980.00"


@pytest.mark.asyncio
async def test_confirm_stock_out_supports_manual_total_amount(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="销售折扣账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6T00000000000021"]
    await confirm_stock_in(client, sku_id, frame_numbers)

    res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-03T10:30:00Z",
            "customer_name": "议价客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "total_amount": 2800,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3000,
                    "frame_numbers": frame_numbers,
                }
            ],
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert Decimal(str(body["total_amount"])) == Decimal("2800.00")
    assert Decimal(str(body["manual_total_amount"])) == Decimal("2800.00")
    assert Decimal(str(body["items"][0]["unit_price"])) == Decimal("3000.00")
    assert Decimal(str(body["items"][0]["line_total"])) == Decimal("3000.00")

    finance_res = await client.get("/api/v1/financial-records")
    assert finance_res.status_code == 200
    finance_record = next(item for item in finance_res.json()["items"] if item["related_order_no"] == body["order_no"])
    assert finance_record["amount"] == "2800.00"
    assert finance_record["reference_amount"] == "2800.00"

    account_stats_res = await client.get("/api/v1/accounts/stats")
    assert account_stats_res.status_code == 200
    assert account_stats_res.json()["total_balance"] == "2800.00"


@pytest.mark.asyncio
async def test_confirm_stock_out_supports_discount_and_partial_receipt(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="部分收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6T00000000000022"]
    await confirm_stock_in(client, sku_id, frame_numbers)

    res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-03T10:40:00Z",
            "customer_name": "分期客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "total_amount": 3580,
            "received_amount": 3000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3980,
                    "frame_numbers": frame_numbers,
                }
            ],
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["total_amount"] == "3580.00"
    assert body["manual_total_amount"] == "3580.00"
    assert body["received_amount"] == "3000.00"

    finance_res = await client.get("/api/v1/financial-records")
    assert finance_res.status_code == 200
    finance_record = next(item for item in finance_res.json()["items"] if item["related_order_no"] == body["order_no"])
    assert finance_record["amount"] == "3000.00"
    assert finance_record["reference_amount"] == "3580.00"
    assert finance_record["status"] == "未结清"
    assert finance_record["unsettled_amount"] == "580.00"

    account_stats_res = await client.get("/api/v1/accounts/stats")
    assert account_stats_res.status_code == 200
    assert account_stats_res.json()["total_balance"] == "3000.00"


@pytest.mark.asyncio
async def test_stock_out_meta_is_lightweight_and_uses_lazy_option_endpoints(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    await create_account(client, name="按需加载账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6T00000000000011", "L6T00000000000012"]
    await confirm_stock_in(client, sku_id, frame_numbers)

    meta_res = await client.get("/api/v1/stock-out-orders/meta")
    assert meta_res.status_code == 200
    meta_body = meta_res.json()
    assert meta_body["product_options"] == []

    vehicle_options_res = await client.get(
        "/api/v1/stock-out-orders/vehicle-options",
        params={"search": "T1"},
    )
    assert vehicle_options_res.status_code == 200
    vehicle_option = next(
        item for item in vehicle_options_res.json() if item["vehicle_id"] == vehicle["id"]
    )
    assert vehicle_option["label"] == "T1"
    assert vehicle_option["available"] is True

    product_options_res = await client.get(
        "/api/v1/stock-out-orders/product-options",
        params={"vehicle_id": vehicle["id"]},
    )
    assert product_options_res.status_code == 200
    product_option = next(
        item for item in product_options_res.json() if item["sku_id"] == sku_id
    )
    assert product_option["tracked_stock"] == 2
    assert product_option["available_frame_numbers"] == []

    frame_options_res = await client.get(
        "/api/v1/stock-out-orders/frame-options",
        params={"sku_id": sku_id},
    )
    assert frame_options_res.status_code == 200
    assert frame_options_res.json()["available_frame_numbers"] == frame_numbers


@pytest.mark.asyncio
async def test_stock_out_vehicle_options_include_battery_products(client: AsyncClient):
    battery = await create_battery_product(client)
    sku_id = battery["skus"][0]["id"]
    await confirm_stock_in_quantity_only(client, sku_id, quantity=4, unit_cost=520)

    vehicle_options_res = await client.get(
        "/api/v1/stock-out-orders/vehicle-options",
        params={"search": "60V20Ah"},
    )
    assert vehicle_options_res.status_code == 200
    vehicle_option = next(
        item for item in vehicle_options_res.json() if item["vehicle_id"] == battery["id"]
    )
    assert vehicle_option["label"] == "60V20Ah"
    assert vehicle_option["vehicle_category"] == "电池"
    assert vehicle_option["available"] is True

    product_options_res = await client.get(
        "/api/v1/stock-out-orders/product-options",
        params={"vehicle_id": battery["id"]},
    )
    assert product_options_res.status_code == 200
    product_option = next(
        item for item in product_options_res.json() if item["sku_id"] == sku_id
    )
    assert product_option["current_stock"] == 4
    assert product_option["tracked_stock"] == 0
    assert product_option["available"] is True

    frame_options_res = await client.get(
        "/api/v1/stock-out-orders/frame-options",
        params={"sku_id": sku_id},
    )
    assert frame_options_res.status_code == 200
    assert frame_options_res.json()["available_frame_numbers"] == []


@pytest.mark.asyncio
async def test_confirm_stock_out_battery_without_frame_numbers_updates_stock(client: AsyncClient):
    battery = await create_battery_product(client)
    account = await create_account(client, name="电池销售收款账户")
    sku_id = battery["skus"][0]["id"]
    await confirm_stock_in_quantity_only(client, sku_id, quantity=5, unit_cost=520)

    create_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "批发",
            "outbound_at": "2026-04-03T10:00:00Z",
            "customer_name": "电池渠道客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_price": 620,
                    "frame_numbers": [],
                }
            ],
        },
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["status"] == "已出库"
    assert body["total_quantity"] == 2
    assert body["items"][0]["vehicle_category"] == "电池"
    assert body["items"][0]["frame_numbers"] == []

    vehicles_res = await client.get("/api/v1/vehicles", params={"product_type": "电池"})
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == battery["id"])
    assert target_vehicle["skus"][0]["stock"] == 3

    finance_res = await client.get("/api/v1/financial-records")
    assert finance_res.status_code == 200
    finance_record = next(item for item in finance_res.json()["items"] if item["related_order_no"] == body["order_no"])
    assert finance_record["amount"] == "1240.00"


@pytest.mark.asyncio
async def test_void_confirmed_stock_out_is_forbidden(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="零售收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6T00000000000003", "L6T00000000000004"]
    await confirm_stock_in(client, sku_id, frame_numbers)

    confirmed_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-03T11:00:00Z",
            "customer_name": "张三",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_price": 4399,
                    "frame_numbers": frame_numbers,
                }
            ],
        },
    )
    assert confirmed_res.status_code == 201
    order_id = confirmed_res.json()["id"]

    void_res = await client.post(f"/api/v1/stock-out-orders/{order_id}/void")
    assert void_res.status_code == 400
    assert "销售退货" in void_res.json()["detail"]

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 0


@pytest.mark.asyncio
async def test_confirm_stock_out_requires_selected_frame_numbers(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="缺车架号账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6T00000000000005"]
    await confirm_stock_in(client, sku_id, frame_numbers)

    res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-03T11:30:00Z",
            "customer_name": "李四",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": []}],
        },
    )
    assert res.status_code == 400


@pytest.mark.asyncio
async def test_confirm_stock_out_rejects_frame_already_occupied_by_other_order(client: AsyncClient, db_session):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="占用车架号账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6T00000000000006"]
    await confirm_stock_in(client, sku_id, frame_numbers)

    first_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-03T12:00:00Z",
            "customer_name": "王亿",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": frame_numbers}],
        },
    )
    assert first_res.status_code == 201

    unit = (
        await db_session.execute(
            select(VehicleUnit).where(VehicleUnit.frame_number == frame_numbers[0])
        )
    ).scalar_one()
    unit.status = "in_stock"
    unit.outbound_order_id = None
    unit.outbound_order_no = None
    unit.outbound_type = None
    unit.customer_name = None
    unit.outbound_at = None
    sku = (
        await db_session.execute(select(VehicleSKU).where(VehicleSKU.id == uuid.UUID(sku_id)))
    ).scalar_one()
    sku.stock = 1
    await db_session.commit()

    duplicate_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-03T13:00:00Z",
            "customer_name": "王亿",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": frame_numbers}],
        },
    )
    assert duplicate_res.status_code == 400
    assert "已被其他销售出库单占用" in duplicate_res.json()["detail"]


@pytest.mark.asyncio
async def test_confirm_stock_out_allows_resell_after_sales_return(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="退货重售账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6T00000000000007"]
    await confirm_stock_in(client, sku_id, frame_numbers)

    first_sale_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-03T12:00:00Z",
            "customer_name": "王亿",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": frame_numbers}],
        },
    )
    assert first_sale_res.status_code == 201
    first_sale = first_sale_res.json()

    return_res = await client.post(
        "/api/v1/sales-return-orders/confirm",
        json={
            "return_at": "2026-04-03T13:00:00Z",
            "source_stock_out_order_id": first_sale["id"],
            "source_stock_out_order_no": first_sale["order_no"],
            "customer_name": "王亿",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": frame_numbers}],
        },
    )
    assert return_res.status_code == 201

    second_sale_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-03T14:00:00Z",
            "customer_name": "李四",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": frame_numbers}],
        },
    )
    assert second_sale_res.status_code == 201
    assert second_sale_res.json()["status"] == "已出库"
