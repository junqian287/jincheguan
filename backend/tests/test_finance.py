import pytest
from httpx import AsyncClient


async def create_vehicle_with_sku(client: AsyncClient):
    res = await client.post(
        "/api/v1/vehicles",
        json={
            "brand": "雅迪",
            "model_name": "F9",
            "vehicle_category": "两轮车",
            "vehicle_type": None,
            "battery_spec": "72V20Ah",
            "cost_price": 2800,
            "sale_price": 3599,
            "wholesale_price": 3180,
            "status": "在售",
            "skus": [{"color": "白色"}],
        },
    )
    assert res.status_code == 201
    return res.json()


@pytest.mark.asyncio
async def test_create_financial_record_and_stats(client: AsyncClient):
    await client.post(
        "/api/v1/counterparties",
        json={"name": "客户甲", "roles": ["客户"], "status": "启用"},
    )

    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 5200,
            "occurred_at": "2026-04-08T09:00:00Z",
            "counterparty_name": "客户甲",
            "handler_name": "陈学文",
            "payment_method": "微信",
            "status": "未结清",
            "remark": "测试收款",
        },
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["record_no"].startswith("JY")
    assert body["entry_type"] == "收入"

    stats_res = await client.get("/api/v1/financial-records/stats")
    assert stats_res.status_code == 200
    stats = stats_res.json()
    assert stats["month_income"] == "5200.00"
    assert stats["month_expense"] == "0"
    assert stats["month_net"] == "5200.00"
    assert stats["unsettled_amount"] == "5200.00"


@pytest.mark.asyncio
async def test_financial_meta_and_related_order_link(client: AsyncClient):
    await client.post(
        "/api/v1/counterparties",
        json={"name": "供应商甲", "roles": ["供应商"], "status": "启用"},
    )
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": "2026-04-08T10:00:00Z",
            "supplier_name": "供应商甲",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2800,
                    "frame_numbers": ["L6X123456789012"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_in = stock_in_res.json()

    meta_res = await client.get("/api/v1/financial-records/meta")
    assert meta_res.status_code == 200
    meta = meta_res.json()
    assert any(item["name"] == "供应商甲" for item in meta["counterparties"])
    assert any(item["order_no"] == stock_in["order_no"] for item in meta["related_order_options"])

    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "进货付款",
            "amount": 2800,
            "occurred_at": "2026-04-08T10:30:00Z",
            "related_order_type": "入库单",
            "related_order_id": stock_in["id"],
            "status": "已结清",
        },
    )
    assert create_res.status_code == 201
    assert create_res.json()["related_order_no"] == stock_in["order_no"]
    assert create_res.json()["counterparty_name"] == "供应商甲"
