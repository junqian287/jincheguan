from decimal import Decimal
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.modules.admin.domain.company_access import CompanyAccess
from app.modules.identity.domain.user import User
from app.modules.procurement.domain.stock_in import StockInOrderItem
from app.shared.security.security import create_access_token
from tests.helpers import with_color_group
from tests.modules.sales.test_stock_out import create_account, self_plate_inputs


async def create_vehicle(
    client: AsyncClient,
    *,
    model_name: str,
    cost_price: int,
    sale_price: int,
    wholesale_price: int | None = None,
):
    res = await client.post(
        "/api/v1/vehicles",
        json=await with_color_group(
            client,
            {
                "brand": "利润测试",
                "model_name": model_name,
                "vehicle_category": "三轮车",
                "vehicle_type": "三开",
                "battery_spec": "72V52Ah",
                "cost_price": cost_price,
                "sale_price": sale_price,
                "wholesale_price": wholesale_price or sale_price,
                "status": "在售",
                "skus": [{"color": "灰色"}],
            },
        ),
    )
    assert res.status_code == 201, res.text
    return res.json()


async def confirm_stock_in(
    client: AsyncClient,
    *,
    sku_id: str,
    frame_numbers: list[str],
    unit_cost: int,
    inbound_at: str = "2026-05-01T09:00:00Z",
):
    res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": inbound_at,
            "supplier_name": "利润测试供应商",
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": len(frame_numbers),
                    "unit_cost": unit_cost,
                    "frame_numbers": frame_numbers,
                }
            ],
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


async def confirm_stock_out(
    client: AsyncClient,
    *,
    account_id: str,
    sku_id: str,
    frame_numbers: list[str],
    unit_price: int,
    total_amount: int | None = None,
    outbound_at: str = "2026-05-02T10:00:00Z",
):
    payload = {
        "outbound_type": "零售",
        "outbound_at": outbound_at,
        "customer_name": "利润测试客户",
        "account_id": account_id,
        "handler_name": "陈学文",
        "items": [
            {
                "sku_id": sku_id,
                "quantity": len(frame_numbers),
                "unit_price": unit_price,
                "frame_numbers": frame_numbers,
                "vehicle_unit_inputs": self_plate_inputs(frame_numbers),
            }
        ],
    }
    if total_amount is not None:
        payload["total_amount"] = total_amount
    res = await client.post("/api/v1/stock-out-orders/confirm", json=payload)
    assert res.status_code == 201
    return res.json()


@pytest.mark.asyncio
async def test_profit_uses_stock_in_cost_and_final_sale_amount(client: AsyncClient):
    vehicle = await create_vehicle(client, model_name="利润折扣款", cost_price=999, sale_price=6000)
    account = await create_account(client, name="利润折扣账户")
    sku_id = vehicle["skus"][0]["id"]
    frame = "L6T90000000000001"
    await confirm_stock_in(client, sku_id=sku_id, frame_numbers=[frame], unit_cost=2800)
    order = await confirm_stock_out(
        client,
        account_id=account["id"],
        sku_id=sku_id,
        frame_numbers=[frame],
        unit_price=6000,
        total_amount=4800,
    )

    lines_res = await client.get("/api/v1/profit/lines", params={"search": frame})
    assert lines_res.status_code == 200
    body = lines_res.json()
    assert body["total"] == 1
    line = body["items"][0]
    assert line["source_order_no"] == order["order_no"]
    assert line["event_type"] == "sale"
    assert line["sale_amount"] == "4800.00"
    assert line["cost_amount"] == "2800.00"
    assert line["gross_profit"] == "2000.00"
    assert line["cost_status"] == "resolved"

    summary_res = await client.get("/api/v1/profit/summary", params={"search": frame})
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert summary["net_sales_amount"] == "4800.00"
    assert summary["cost_amount"] == "2800.00"
    assert summary["gross_profit"] == "2000.00"
    assert summary["sold_quantity"] == 1


@pytest.mark.asyncio
async def test_profit_return_offsets_sale_and_cost(client: AsyncClient):
    vehicle = await create_vehicle(client, model_name="利润退货款", cost_price=1000, sale_price=4300)
    account = await create_account(client, name="利润退货账户")
    sku_id = vehicle["skus"][0]["id"]
    frame = "L6T90000000000002"
    await confirm_stock_in(client, sku_id=sku_id, frame_numbers=[frame], unit_cost=3000)
    source_order = await confirm_stock_out(
        client,
        account_id=account["id"],
        sku_id=sku_id,
        frame_numbers=[frame],
        unit_price=4300,
        outbound_at="2026-05-03T10:00:00Z",
    )

    return_res = await client.post(
        "/api/v1/sales-return-orders/confirm",
        json={
            "return_at": "2026-05-03T12:00:00Z",
            "source_stock_out_order_id": source_order["id"],
            "source_stock_out_order_no": source_order["order_no"],
            "customer_name": "利润测试客户",
            "handler_name": "陈学文",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_price": 4300, "frame_numbers": [frame]}],
        },
    )
    assert return_res.status_code == 201

    summary_res = await client.get("/api/v1/profit/summary", params={"search": frame})
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert summary["net_sales_amount"] == "0.00"
    assert summary["cost_amount"] == "0.00"
    assert summary["gross_profit"] == "0.00"
    assert summary["sold_quantity"] == 1
    assert summary["return_exchange_quantity"] == 1

    lines_res = await client.get("/api/v1/profit/lines", params={"search": frame})
    event_amounts = {item["event_type"]: item for item in lines_res.json()["items"]}
    assert event_amounts["sale"]["gross_profit"] == "1300.00"
    assert event_amounts["return"]["gross_profit"] == "-1300.00"


@pytest.mark.asyncio
async def test_profit_exchange_uses_old_sale_and_new_stock_in_cost(client: AsyncClient):
    source_vehicle = await create_vehicle(client, model_name="利润换货旧款", cost_price=1000, sale_price=4300)
    target_vehicle = await create_vehicle(client, model_name="利润换货新款", cost_price=1200, sale_price=4800)
    account = await create_account(client, name="利润换货账户")
    source_sku_id = source_vehicle["skus"][0]["id"]
    target_sku_id = target_vehicle["skus"][0]["id"]
    source_frame = "L6T90000000000003"
    target_frame = "L6T90000000000004"
    await confirm_stock_in(client, sku_id=source_sku_id, frame_numbers=[source_frame], unit_cost=3000)
    await confirm_stock_in(client, sku_id=target_sku_id, frame_numbers=[target_frame], unit_cost=3500)
    source_order = await confirm_stock_out(
        client,
        account_id=account["id"],
        sku_id=source_sku_id,
        frame_numbers=[source_frame],
        unit_price=4300,
        outbound_at="2026-05-04T10:00:00Z",
    )

    exchange_res = await client.post(
        "/api/v1/sales-exchange-orders/confirm",
        json={
            "exchange_at": "2026-05-05T11:00:00Z",
            "source_stock_out_order_id": source_order["id"],
            "source_stock_out_order_no": source_order["order_no"],
            "customer_name": "利润测试客户",
            "handler_name": "陈学文",
            "items": [
                {
                    "from_sku_id": source_sku_id,
                    "to_sku_id": target_sku_id,
                    "quantity": 1,
                    "frame_numbers": [source_frame],
                    "to_frame_numbers": [target_frame],
                    "difference_amount": 500,
                }
            ],
        },
    )
    assert exchange_res.status_code == 201

    summary_res = await client.get(
        "/api/v1/profit/summary",
        params={"start_date": "2026-05-05", "end_date": "2026-05-05"},
    )
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert summary["net_sales_amount"] == "500.00"
    assert summary["cost_amount"] == "500.00"
    assert summary["gross_profit"] == "0.00"
    assert summary["sold_quantity"] == 1
    assert summary["return_exchange_quantity"] == 1

    lines_res = await client.get(
        "/api/v1/profit/lines",
        params={"start_date": "2026-05-05", "end_date": "2026-05-05", "limit": 20},
    )
    lines = {item["event_type"]: item for item in lines_res.json()["items"]}
    assert lines["exchange_return"]["sale_amount"] == "-4300.00"
    assert lines["exchange_return"]["cost_amount"] == "-3000.00"
    assert lines["exchange_sale"]["sale_amount"] == "4800.00"
    assert lines["exchange_sale"]["cost_amount"] == "3500.00"


@pytest.mark.asyncio
async def test_profit_missing_cost_does_not_fall_back_to_vehicle_cost(client: AsyncClient, db_session):
    vehicle = await create_vehicle(client, model_name="利润缺成本款", cost_price=1888, sale_price=4500)
    account = await create_account(client, name="利润缺成本账户")
    sku_id = vehicle["skus"][0]["id"]
    frame = "L6T90000000000005"
    await confirm_stock_in(client, sku_id=sku_id, frame_numbers=[frame], unit_cost=3100)

    stock_in_item = (
        await db_session.execute(select(StockInOrderItem).where(StockInOrderItem.sku_id == uuid.UUID(sku_id)))
    ).scalar_one()
    stock_in_item.frame_numbers = []
    await db_session.commit()

    await confirm_stock_out(
        client,
        account_id=account["id"],
        sku_id=sku_id,
        frame_numbers=[frame],
        unit_price=4500,
        outbound_at="2026-05-06T10:00:00Z",
    )

    lines_res = await client.get("/api/v1/profit/lines", params={"search": frame})
    assert lines_res.status_code == 200
    line = lines_res.json()["items"][0]
    assert line["cost_status"] == "missing"
    assert line["cost_amount"] == "0.00"
    assert line["gross_profit"] == "4500.00"
    assert Decimal(line["cost_amount"]) != Decimal(str(vehicle["cost_price"]))


@pytest.mark.asyncio
async def test_profit_permission_and_owner_scope(client: AsyncClient, db_session):
    vehicle = await create_vehicle(client, model_name="利润权限款", cost_price=1000, sale_price=4500)
    account = await create_account(client, name="利润权限账户")
    sku_id = vehicle["skus"][0]["id"]
    frame = "L6T90000000000006"
    await confirm_stock_in(client, sku_id=sku_id, frame_numbers=[frame], unit_cost=3000)
    await confirm_stock_out(
        client,
        account_id=account["id"],
        sku_id=sku_id,
        frame_numbers=[frame],
        unit_price=4500,
        outbound_at="2026-05-07T10:00:00Z",
    )

    profit_user_id = uuid.uuid4()
    finance_only_user_id = uuid.uuid4()
    sales_user_id = uuid.uuid4()
    db_session.add_all(
        [
            User(
                id=profit_user_id,
                username=f"profit-{profit_user_id.hex[:8]}",
                real_name="利润",
                role="财务",
                permission_codes=["profit.view"],
                status="启用",
            ),
            User(
                id=finance_only_user_id,
                username=f"finance-{finance_only_user_id.hex[:8]}",
                real_name="只管收支",
                role="财务",
                permission_codes=["finance.manage"],
                status="启用",
            ),
            User(
                id=sales_user_id,
                username=f"sales-{sales_user_id.hex[:8]}",
                real_name="销售",
                role="销售",
                permission_codes=["sales.manage"],
                status="启用",
            ),
            CompanyAccess(owner_user_id=profit_user_id, status="正式"),
            CompanyAccess(owner_user_id=finance_only_user_id, status="正式"),
            CompanyAccess(owner_user_id=sales_user_id, status="正式"),
        ]
    )
    await db_session.commit()

    original_auth = client.headers.get("Authorization")
    client.headers["Authorization"] = f"Bearer {create_access_token(str(profit_user_id))}"
    scoped_res = await client.get("/api/v1/profit/lines", params={"search": frame})
    assert scoped_res.status_code == 200, scoped_res.text
    assert scoped_res.json()["total"] == 0

    client.headers["Authorization"] = f"Bearer {create_access_token(str(finance_only_user_id))}"
    finance_only_res = await client.get("/api/v1/profit/summary", params={"search": frame})
    assert finance_only_res.status_code == 403

    client.headers["Authorization"] = f"Bearer {create_access_token(str(sales_user_id))}"
    forbidden_res = await client.get("/api/v1/profit/summary", params={"search": frame})
    assert forbidden_res.status_code == 403

    if original_auth is not None:
        client.headers["Authorization"] = original_auth
