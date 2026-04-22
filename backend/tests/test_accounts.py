import pytest
from httpx import AsyncClient


def _suffix(value: str) -> int:
    return int(value[-3:])


@pytest.mark.asyncio
async def test_create_account_and_adjust_balance(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/accounts",
        json={
            "name": "主银行卡",
            "account_type": "银行卡",
            "institution_name": "招商银行",
            "account_holder": "陈学文",
            "initial_balance": 3000,
            "status": "启用",
            "remark": "测试账户",
        },
    )
    assert create_res.status_code == 201
    account = create_res.json()
    assert account["account_no"].startswith("ACC")
    assert account["balance"] == "3000.00"

    adjust_res = await client.post(
        f"/api/v1/accounts/{account['id']}/adjust",
        json={"entry_type": "支出", "amount": 500, "remark": "测试扣款"},
    )
    assert adjust_res.status_code == 200
    assert adjust_res.json()["balance"] == "2500.00"

    tx_res = await client.get(f"/api/v1/accounts/{account['id']}/transactions")
    assert tx_res.status_code == 200
    body = tx_res.json()
    assert body["total"] == 2
    assert body["items"][0]["entry_type"] == "支出"
    assert body["items"][0]["balance_after"] == "2500.00"


@pytest.mark.asyncio
async def test_financial_record_updates_account_balance(client: AsyncClient):
    account_res = await client.post(
        "/api/v1/accounts",
        json={
            "name": "微信钱包",
            "account_type": "微信",
            "initial_balance": 0,
            "status": "启用",
        },
    )
    assert account_res.status_code == 201
    account = account_res.json()

    finance_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 1280,
            "occurred_at": "2026-04-08T09:00:00Z",
            "account_id": account["id"],
            "payment_method": "微信",
            "status": "已结清",
            "counterparty_name": "散客",
        },
    )
    assert finance_res.status_code == 201
    assert finance_res.json()["account_name"] == "微信钱包"

    stats_res = await client.get("/api/v1/accounts/stats")
    assert stats_res.status_code == 200
    assert stats_res.json()["total_balance"] == "1280.00"

    tx_res = await client.get(f"/api/v1/accounts/{account['id']}/transactions")
    assert tx_res.status_code == 200
    body = tx_res.json()
    assert body["total"] == 1
    assert body["items"][0]["source_type"] == "经营收支"
    assert body["items"][0]["source_no"].startswith("JY")


@pytest.mark.asyncio
async def test_document_numbers_increment_without_collisions(client: AsyncClient):
    first_account_res = await client.post(
        "/api/v1/accounts",
        json={
            "name": "序列账户 A",
            "account_type": "银行卡",
            "initial_balance": 0,
            "status": "启用",
        },
    )
    assert first_account_res.status_code == 201
    first_account = first_account_res.json()

    second_account_res = await client.post(
        "/api/v1/accounts",
        json={
            "name": "序列账户 B",
            "account_type": "银行卡",
            "initial_balance": 0,
            "status": "启用",
        },
    )
    assert second_account_res.status_code == 201
    second_account = second_account_res.json()

    assert second_account["account_no"] != first_account["account_no"]
    assert _suffix(second_account["account_no"]) == _suffix(first_account["account_no"]) + 1

    first_record_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "其他收入",
            "amount": 100,
            "occurred_at": "2026-04-08T10:00:00Z",
            "account_id": first_account["id"],
            "payment_method": "银行卡",
            "status": "已结清",
            "counterparty_name": "序列客户 A",
        },
    )
    assert first_record_res.status_code == 201
    first_record = first_record_res.json()

    second_record_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "其他收入",
            "amount": 200,
            "occurred_at": "2026-04-08T10:05:00Z",
            "account_id": second_account["id"],
            "payment_method": "银行卡",
            "status": "已结清",
            "counterparty_name": "序列客户 B",
        },
    )
    assert second_record_res.status_code == 201
    second_record = second_record_res.json()

    assert second_record["record_no"] != first_record["record_no"]
    assert _suffix(second_record["record_no"]) == _suffix(first_record["record_no"]) + 1


@pytest.mark.asyncio
async def test_account_list_supports_search_and_pagination(client: AsyncClient):
    for suffix in ("A", "B", "C"):
        res = await client.post(
            "/api/v1/accounts",
            json={
                "name": f"分页账户{suffix}",
                "account_type": "银行卡",
                "initial_balance": 0,
                "status": "启用",
            },
        )
        assert res.status_code == 201

    list_res = await client.get(
        "/api/v1/accounts",
        params={"search": "分页账户", "skip": 1, "limit": 1},
    )
    assert list_res.status_code == 200
    body = list_res.json()
    assert body["total"] == 3
    assert len(body["items"]) == 1
