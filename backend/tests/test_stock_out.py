import pytest
import uuid
from httpx import AsyncClient
from sqlalchemy import select

from app.models.stock_in import VehicleUnit
from app.models.vehicle import VehicleSKU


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


@pytest.mark.asyncio
async def test_confirm_stock_out_order_updates_stock(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6T00000000000001", "L6T00000000000002"]
    await confirm_stock_in(client, sku_id, frame_numbers)

    create_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "批发",
            "outbound_at": "2026-04-03T10:00:00Z",
            "customer_name": "南城批发商",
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

    vehicles_res = await client.get("/api/v1/vehicles")
    target_vehicle = next(item for item in vehicles_res.json()["items"] if item["id"] == vehicle["id"])
    assert target_vehicle["skus"][0]["stock"] == 1


@pytest.mark.asyncio
async def test_void_confirmed_stock_out_is_forbidden(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6T00000000000003", "L6T00000000000004"]
    await confirm_stock_in(client, sku_id, frame_numbers)

    confirmed_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-03T11:00:00Z",
            "customer_name": "张三",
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
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6T00000000000005"]
    await confirm_stock_in(client, sku_id, frame_numbers)

    res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-03T11:30:00Z",
            "customer_name": "李四",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": []}],
        },
    )
    assert res.status_code == 400


@pytest.mark.asyncio
async def test_confirm_stock_out_rejects_frame_already_occupied_by_other_order(client: AsyncClient, db_session):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6T00000000000006"]
    await confirm_stock_in(client, sku_id, frame_numbers)

    first_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-03T12:00:00Z",
            "customer_name": "王亿",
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
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": frame_numbers}],
        },
    )
    assert duplicate_res.status_code == 400
    assert "已被其他销售出库单占用" in duplicate_res.json()["detail"]


@pytest.mark.asyncio
async def test_confirm_stock_out_allows_resell_after_sales_return(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6T00000000000007"]
    await confirm_stock_in(client, sku_id, frame_numbers)

    first_sale_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-03T12:00:00Z",
            "customer_name": "王亿",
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
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_price": 4399, "frame_numbers": frame_numbers}],
        },
    )
    assert second_sale_res.status_code == 201
    assert second_sale_res.json()["status"] == "已出库"
