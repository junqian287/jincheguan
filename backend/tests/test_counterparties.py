import pytest
from httpx import AsyncClient
from app.core.security import create_access_token


@pytest.mark.asyncio
async def test_create_counterparty_and_reject_duplicate_name(client: AsyncClient):
    payload = {
        "subject_type": "企业",
        "name": "华东经销商A",
        "roles": ["客户", "经销商"],
        "contact_name": "王五",
        "phone": "13800000000",
        "status": "启用",
    }
    create_res = await client.post("/api/v1/counterparties", json=payload)
    assert create_res.status_code == 201
    assert create_res.json()["roles"] == ["客户", "经销商"]

    duplicate_res = await client.post(
        "/api/v1/counterparties",
        json={**payload, "name": " 华东经销商A "},
    )
    assert duplicate_res.status_code == 400
    assert "名称重复" in duplicate_res.json()["detail"]


@pytest.mark.asyncio
async def test_create_individual_counterparty(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三",
            "roles": ["客户"],
            "phone": "13900000000",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["subject_type"] == "个人"
    assert body["name"] == "张三"
    assert body["contact_name"] is None


@pytest.mark.asyncio
async def test_stock_meta_uses_counterparties_master_data(client: AsyncClient):
    await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "供应商甲", "roles": ["供应商"], "status": "启用"},
    )
    await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "个人", "name": "客户乙", "roles": ["客户"], "status": "启用"},
    )
    await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "经销商丙", "roles": ["经销商"], "status": "启用"},
    )

    stock_in_meta_res = await client.get("/api/v1/stock-in-orders/meta")
    assert stock_in_meta_res.status_code == 200
    assert "供应商甲" in stock_in_meta_res.json()["suppliers"]
    assert "客户乙" not in stock_in_meta_res.json()["suppliers"]

    stock_out_meta_res = await client.get("/api/v1/stock-out-orders/meta")
    assert stock_out_meta_res.status_code == 200
    customers = stock_out_meta_res.json()["customers"]
    assert "客户乙" in customers
    assert "经销商丙" in customers
    assert "供应商甲" not in customers


@pytest.mark.asyncio
async def test_counterparty_data_is_isolated_by_account(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "管理员供应商", "roles": ["供应商"], "status": "启用"},
    )
    assert create_res.status_code == 201

    user_res = await client.post(
        "/api/v1/users",
        json={
            "username": "isolated-user",
            "password": "123456",
            "real_name": "隔离测试用户",
            "role": "用户",
            "status": "启用",
        },
    )
    assert user_res.status_code == 201
    user_id = user_res.json()["id"]

    client.headers["Authorization"] = f"Bearer {create_access_token(user_id)}"
    list_res = await client.get("/api/v1/counterparties")
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 0
