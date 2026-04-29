import pytest
from httpx import AsyncClient

from tests.helpers import with_color_group


async def create_vehicle_with_sku(
    client: AsyncClient,
    *,
    model_name: str = "审计专用车型",
    color: str = "审计白",
):
    payload = {
        "brand": "金彭",
        "model_name": model_name,
        "vehicle_category": "三轮车",
        "vehicle_type": "三开",
        "battery_spec": "60V20Ah",
        "cost_price": 3200,
        "sale_price": 3799,
        "status": "在售",
        "skus": [{"color": color}],
    }
    res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert res.status_code == 201
    return res.json()


@pytest.mark.asyncio
async def test_list_audit_logs_for_vehicle_create(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client, model_name="审计车型A", color="曜石黑")

    logs_res = await client.get(
        "/api/v1/audit-logs",
        params={"resource_type": "vehicle", "action": "create", "search": "审计车型A"},
    )
    assert logs_res.status_code == 200
    body = logs_res.json()
    assert body["total"] == 1
    log = body["items"][0]
    assert log["resource_id"] == vehicle["id"]
    assert log["resource_name"] == "审计车型A"
    assert log["summary"] == "创建商品 审计车型A"
    assert log["detail"]["request"]["model_name"] == "审计车型A"


@pytest.mark.asyncio
async def test_idempotent_confirm_only_writes_one_audit_log(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client, model_name="审计入库车型", color="雪山白")
    sku_id = vehicle["skus"][0]["id"]
    headers = {"Idempotency-Key": "audit-stock-in-confirm-once"}
    payload = {
        "inbound_at": "2026-04-12T09:00:00Z",
        "supplier_name": "审计供应商",
        "handler_name": "陈学文",
        "items": [
            {
                "sku_id": sku_id,
                "quantity": 2,
                "unit_cost": 3200,
                "frame_numbers": ["L6JAUDIT000000001", "L6JAUDIT000000002"],
            }
        ],
    }

    first_res = await client.post("/api/v1/stock-in-orders/confirm", json=payload, headers=headers)
    second_res = await client.post("/api/v1/stock-in-orders/confirm", json=payload, headers=headers)

    assert first_res.status_code == 201
    assert second_res.status_code == 201
    assert first_res.json()["id"] == second_res.json()["id"]
    order_no = first_res.json()["order_no"]

    logs_res = await client.get(
        "/api/v1/audit-logs",
        params={
            "resource_type": "stock_in_order",
            "action": "confirm",
            "search": order_no,
        },
    )
    assert logs_res.status_code == 200
    body = logs_res.json()
    assert body["total"] == 1
    log = body["items"][0]
    assert log["resource_no"] == order_no
    assert log["summary"] == f"确认入库单 {order_no}"


@pytest.mark.asyncio
async def test_mark_purchase_order_inbound_writes_audit_log(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client, model_name="审计采购车型", color="钛空灰")
    sku_id = vehicle["skus"][0]["id"]

    order_res = await client.post(
        "/api/v1/purchase-orders/confirm",
        json={
            "ordered_at": "2026-04-12T10:00:00Z",
            "supplier_name": "入库标记供应商",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_cost": 3200}],
        },
    )
    assert order_res.status_code == 201
    order = order_res.json()

    inbound_res = await client.post(f"/api/v1/purchase-orders/{order['id']}/inbound")
    assert inbound_res.status_code == 200
    assert inbound_res.json()["status"] == "已入库"

    logs_res = await client.get(
        "/api/v1/audit-logs",
        params={
            "resource_type": "purchase_order",
            "action": "mark_inbound",
            "search": order["order_no"],
        },
    )
    assert logs_res.status_code == 200
    body = logs_res.json()
    assert body["total"] == 1
    log = body["items"][0]
    assert log["resource_no"] == order["order_no"]
    assert log["summary"] == f"标记采购单已入库 {order['order_no']}"
    assert log["detail"]["result"]["status"] == "已入库"
