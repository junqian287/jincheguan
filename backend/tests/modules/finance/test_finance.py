import pytest
from httpx import AsyncClient
from datetime import datetime, timezone

from tests.helpers import with_color_group


async def create_vehicle_with_sku(client: AsyncClient):
    payload = {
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
    }
    res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert res.status_code == 201
    return res.json()


@pytest.mark.asyncio
async def test_create_financial_record_and_stats(client: AsyncClient):
    occurred_at = datetime.now(timezone.utc).replace(
        day=1,
        hour=9,
        minute=0,
        second=0,
        microsecond=0,
    )
    account_res = await client.post(
        "/api/v1/accounts",
        json={"name": "经营微信", "account_type": "微信", "initial_balance": 0, "status": "启用"},
    )
    assert account_res.status_code == 201
    account = account_res.json()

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
                "occurred_at": occurred_at.isoformat().replace("+00:00", "Z"),
                "account_id": account["id"],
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
    assert body["account_name"] == "经营微信"
    assert body["unsettled_amount"] == "5200.00"

    stats_res = await client.get("/api/v1/financial-records/stats")
    assert stats_res.status_code == 200
    stats = stats_res.json()
    assert stats["month_income"] == "5200.00"
    assert stats["month_expense"] == "0"
    assert stats["month_net"] == "5200.00"
    assert stats["unsettled_amount"] == "5200.00"


@pytest.mark.asyncio
async def test_financial_meta_and_related_order_link(client: AsyncClient):
    account_res = await client.post(
        "/api/v1/accounts",
        json={"name": "采购支付宝", "account_type": "支付宝", "initial_balance": 0, "status": "启用"},
    )
    assert account_res.status_code == 201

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
    assert any(item["name"] == "采购支付宝" for item in meta["accounts"])
    assert any(item["name"] == "供应商甲" for item in meta["counterparties"])
    assert meta["related_order_options"] == []

    related_res = await client.get(
        "/api/v1/financial-records/related-order-options",
        params={"related_order_type": "入库单"},
    )
    assert related_res.status_code == 200
    assert any(item["order_no"] == stock_in["order_no"] for item in related_res.json())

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


@pytest.mark.asyncio
async def test_purchase_order_related_financial_record_locks_core_fields(client: AsyncClient):
    await client.post(
        "/api/v1/counterparties",
        json={"name": "采购供应商", "roles": ["供应商"], "status": "启用"},
    )
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    order_res = await client.post(
        "/api/v1/purchase-orders/confirm",
        json={
            "ordered_at": "2026-04-08T10:00:00Z",
            "supplier_name": "采购供应商",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_cost": 2800}],
        },
    )
    assert order_res.status_code == 201

    finance_res = await client.get("/api/v1/financial-records")
    assert finance_res.status_code == 200
    record = next(item for item in finance_res.json()["items"] if item["related_order_type"] == "采购下单")

    update_res = await client.put(
        f"/api/v1/financial-records/{record['id']}",
        json={
            "entry_type": record["entry_type"],
            "category": record["category"],
            "amount": 3000,
            "occurred_at": "2026-04-09T10:00:00Z",
            "counterparty_id": record["counterparty_id"],
            "counterparty_name": "采购供应商",
            "handler_name": record["handler_name"],
            "payment_method": "微信",
            "status": "已结清",
            "related_order_type": record["related_order_type"],
            "related_order_id": record["related_order_id"],
            "remark": "尝试篡改关联字段",
        },
    )
    assert update_res.status_code == 400
    assert any(
        text in update_res.json()["detail"]
        for text in ["去付款", "自动更新", "日期绑定业务单据"]
    )

    delete_res = await client.delete(f"/api/v1/financial-records/{record['id']}")
    assert delete_res.status_code == 400
    assert "源单据生成" in delete_res.json()["detail"]


@pytest.mark.asyncio
async def test_purchase_order_payment_updates_actual_amount_and_status(client: AsyncClient):
    await client.post(
        "/api/v1/counterparties",
        json={"name": "供应商乙", "roles": ["供应商"], "status": "启用"},
    )
    vehicle = await create_vehicle_with_sku(client)
    sku_id = vehicle["skus"][0]["id"]

    order_res = await client.post(
        "/api/v1/purchase-orders/confirm",
        json={
            "ordered_at": "2026-04-08T10:00:00Z",
            "supplier_name": "供应商乙",
            "items": [{"sku_id": sku_id, "quantity": 1, "unit_cost": 2800}],
        },
    )
    assert order_res.status_code == 201

    finance_res = await client.get("/api/v1/financial-records")
    assert finance_res.status_code == 200
    record = next(
        item
        for item in finance_res.json()["items"]
        if item["related_order_type"] == "采购下单" and item["counterparty_name"] == "供应商乙"
    )
    assert record["reference_amount"] == "2800.00"

    pay_res = await client.post(
        f"/api/v1/financial-records/{record['id']}/pay",
        json={"amount": 2000, "payment_method": "微信"},
    )
    assert pay_res.status_code == 200
    paid = pay_res.json()
    assert paid["amount"] == "2000.00"
    assert paid["status"] == "未结清"
    assert paid["payment_method"] == "微信"
    assert paid["unsettled_amount"] == "800.00"

    stats_res = await client.get("/api/v1/financial-records/stats")
    assert stats_res.status_code == 200
    assert stats_res.json()["unsettled_amount"] == "800.00"

    settle_res = await client.post(
        f"/api/v1/financial-records/{record['id']}/pay",
        json={"amount": 2800, "payment_method": "银行卡"},
    )
    assert settle_res.status_code == 200
    settled = settle_res.json()
    assert settled["amount"] == "2800.00"
    assert settled["status"] == "已结清"
    assert settled["payment_method"] == "银行卡"
    assert settled["unsettled_amount"] == "0.00"


@pytest.mark.asyncio
async def test_income_receivable_payment_updates_actual_amount_and_account(client: AsyncClient):
    account_res = await client.post(
        "/api/v1/accounts",
        json={"name": "应收微信", "account_type": "微信", "initial_balance": 0, "status": "启用"},
    )
    assert account_res.status_code == 201
    account = account_res.json()

    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 800,
            "counterparty_name": "张三客户",
            "status": "未结清",
        },
    )
    assert create_res.status_code == 201
    record = create_res.json()
    assert record["unsettled_amount"] == "800.00"

    pay_res = await client.post(
        f"/api/v1/financial-records/{record['id']}/pay",
        json={"amount": 800, "payment_method": "微信", "account_id": account["id"]},
    )
    assert pay_res.status_code == 200
    paid = pay_res.json()
    assert paid["entry_type"] == "收入"
    assert paid["amount"] == "800.00"
    assert paid["status"] == "已结清"
    assert paid["payment_method"] == "微信"
    assert paid["account_name"] == "应收微信"
    assert paid["unsettled_amount"] == "0.00"

    tx_res = await client.get(f"/api/v1/accounts/{account['id']}/transactions")
    assert tx_res.status_code == 200
    tx_body = tx_res.json()
    assert tx_body["total"] == 1
    assert tx_body["items"][0]["entry_type"] == "收入"
    assert tx_body["items"][0]["amount"] == "800.00"
    assert tx_body["items"][0]["balance_after"] == "800.00"


@pytest.mark.asyncio
async def test_financial_record_persists_attachments_and_payment_vouchers(client: AsyncClient):
    account_res = await client.post(
        "/api/v1/accounts",
        json={"name": "门店银行卡", "account_type": "银行卡", "initial_balance": 1000, "status": "启用"},
    )
    assert account_res.status_code == 201
    account = account_res.json()

    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "门店开销",
            "amount": 600,
            "occurred_at": "2026-04-09T09:00:00Z",
            "counterparty_name": "广告供应商",
            "status": "未结清",
            "attachments": [
                {
                    "object_key": "tenants/4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100/financial-attachments/voucher-01.jpg",
                    "access_url": "https://example.com/finance/voucher-01.jpg",
                    "file_name": "voucher-01.jpg",
                    "content_type": "image/jpeg",
                    "file_size": 1024,
                }
            ],
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert len(created["attachments"]) == 1
    assert created["attachments"][0]["file_name"] == "voucher-01.jpg"
    assert created["attachments"][0]["access_url"]

    pay_res = await client.post(
        f"/api/v1/financial-records/{created['id']}/pay",
        json={
            "amount": 600,
            "payment_method": "银行卡",
            "account_id": account["id"],
            "attachments": [
                {
                    "object_key": "tenants/4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100/financial-attachments/voucher-01.jpg",
                    "access_url": "https://example.com/finance/voucher-01.jpg",
                    "file_name": "voucher-01.jpg",
                    "content_type": "image/jpeg",
                    "file_size": 1024,
                },
                {
                    "object_key": "tenants/4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100/financial-attachments/voucher-02.pdf",
                    "access_url": "https://example.com/finance/voucher-02.pdf",
                    "file_name": "voucher-02.pdf",
                    "content_type": "application/pdf",
                    "file_size": 4096,
                },
            ],
        },
    )
    assert pay_res.status_code == 200
    paid = pay_res.json()
    assert paid["status"] == "已结清"
    assert paid["account_name"] == "门店银行卡"
    assert len(paid["attachments"]) == 2
    assert paid["attachments"][1]["file_name"] == "voucher-02.pdf"
    assert paid["attachments"][1]["access_url"]

    detail_res = await client.get(f"/api/v1/financial-records/{created['id']}")
    assert detail_res.status_code == 200
    assert len(detail_res.json()["attachments"]) == 2
    assert detail_res.json()["attachments"][0]["access_url"]


@pytest.mark.asyncio
async def test_financial_statement_summarizes_period_balance(client: AsyncClient):
    await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "门店开销",
            "amount": 500,
            "occurred_at": "2026-03-31T09:00:00Z",
            "counterparty_name": "供应商丙",
            "status": "未结清",
        },
    )
    await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "进货付款",
            "amount": 1800,
            "occurred_at": "2026-04-08T10:00:00Z",
            "counterparty_name": "供应商丙",
            "status": "未结清",
        },
    )
    await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "其他收入",
            "amount": 2600,
            "occurred_at": "2026-04-10T11:00:00Z",
            "counterparty_name": "供应商丙",
            "status": "已结清",
        },
    )

    statement_res = await client.get(
        "/api/v1/financial-records/statement",
        params={
            "counterparty_name": "供应商丙",
            "start_date": "2026-04-01",
            "end_date": "2026-04-30",
        },
    )
    assert statement_res.status_code == 200
    body = statement_res.json()
    assert body["counterparty_name"] == "供应商丙"
    assert body["summary"]["opening_balance"] == "-500.00"
    assert body["summary"]["period_income"] == "2600.00"
    assert body["summary"]["period_expense"] == "1800.00"
    assert body["summary"]["period_net"] == "800.00"
    assert body["summary"]["unsettled_income"] == "0.00"
    assert body["summary"]["unsettled_expense"] == "1800.00"
    assert body["summary"]["unsettled_balance"] == "-1800.00"
    assert body["summary"]["closing_balance"] == "-2300.00"
    assert body["summary"]["record_count"] == 2
    assert len(body["items"]) == 2
    assert body["items"][0]["occurred_at"] < body["items"][1]["occurred_at"]
    assert body["items"][0]["attachment_count"] == 0


@pytest.mark.asyncio
async def test_financial_aging_groups_unsettled_amounts_by_bucket(client: AsyncClient):
    await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 1200,
            "occurred_at": "2026-04-14T09:00:00Z",
            "counterparty_name": "客户甲",
            "status": "未结清",
        },
    )
    await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "批发收款",
            "amount": 800,
            "occurred_at": "2026-03-10T09:00:00Z",
            "counterparty_name": "客户甲",
            "status": "未结清",
        },
    )
    await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "进货付款",
            "amount": 650,
            "occurred_at": "2025-12-10T09:00:00Z",
            "counterparty_name": "供应商甲",
            "status": "未结清",
        },
    )

    all_res = await client.get(
        "/api/v1/financial-records/aging",
        params={"entry_type": "全部", "as_of_date": "2026-04-16"},
    )
    assert all_res.status_code == 200
    all_body = all_res.json()
    assert all_body["summary"]["total_amount"] == "2650.00"
    assert all_body["summary"]["total_counterparties"] == 2
    assert all_body["summary"]["total_records"] == 3
    assert all_body["summary"]["max_aging_days"] >= 120
    assert [bucket["total_amount"] for bucket in all_body["buckets"]] == [
        "1200.00",
        "800.00",
        "0.00",
        "650.00",
    ]

    payable_res = await client.get(
        "/api/v1/financial-records/aging",
        params={
            "entry_type": "支出",
            "counterparty_name": "供应商甲",
            "as_of_date": "2026-04-16",
        },
    )
    assert payable_res.status_code == 200
    payable_body = payable_res.json()
    assert payable_body["entry_type"] == "支出"
    assert payable_body["counterparty_name"] == "供应商甲"
    assert payable_body["summary"]["total_amount"] == "650.00"
    assert len(payable_body["items"]) == 1
    assert payable_body["items"][0]["counterparty_name"] == "供应商甲"
    assert payable_body["items"][0]["entry_type"] == "支出"
    assert payable_body["items"][0]["days_91_plus_amount"] == "650.00"


@pytest.mark.asyncio
async def test_financial_date_filters_use_business_timezone(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 1888,
            "occurred_at": "2026-04-16T00:30:00+08:00",
            "payment_method": "微信",
            "status": "已结清",
            "remark": "本地凌晨收款",
        },
    )
    assert create_res.status_code == 201
    record = create_res.json()

    same_day_res = await client.get(
        "/api/v1/financial-records",
        params={"start_date": "2026-04-16", "end_date": "2026-04-16"},
    )
    assert same_day_res.status_code == 200
    assert any(item["id"] == record["id"] for item in same_day_res.json()["items"])

    previous_day_res = await client.get(
        "/api/v1/financial-records",
        params={"start_date": "2026-04-15", "end_date": "2026-04-15"},
    )
    assert previous_day_res.status_code == 200
    assert all(item["id"] != record["id"] for item in previous_day_res.json()["items"])
