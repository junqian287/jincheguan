import pytest
from httpx import AsyncClient

from app.shared.security.security import create_access_token


async def create_staff(client: AsyncClient, *, username: str, role: str) -> dict[str, str]:
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": username,
            "password": "123456",
            "real_name": f"{role}员工",
            "role": role,
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user = create_res.json()
    return {"Authorization": f"Bearer {create_access_token(user['id'])}"}


@pytest.mark.asyncio
async def test_role_permissions_guard_core_modules(client: AsyncClient):
    sales_headers = await create_staff(client, username="sales_perm_user", role="销售")
    finance_headers = await create_staff(client, username="finance_perm_user", role="财务")
    warehouse_headers = await create_staff(client, username="warehouse_perm_user", role="仓管")

    sales_allowed = await client.get("/api/v1/stock-out-orders", headers=sales_headers)
    assert sales_allowed.status_code == 200
    sales_denied_accounts = await client.get("/api/v1/accounts", headers=sales_headers)
    assert sales_denied_accounts.status_code == 400
    assert "没有权限" in sales_denied_accounts.json()["detail"]

    finance_allowed = await client.get("/api/v1/financial-records", headers=finance_headers)
    assert finance_allowed.status_code == 200
    finance_denied_sales = await client.get("/api/v1/stock-out-orders", headers=finance_headers)
    assert finance_denied_sales.status_code == 400
    assert "没有权限" in finance_denied_sales.json()["detail"]

    warehouse_allowed = await client.get("/api/v1/stock-in-orders", headers=warehouse_headers)
    assert warehouse_allowed.status_code == 200
    warehouse_denied_counterparties = await client.get(
        "/api/v1/counterparties", headers=warehouse_headers
    )
    assert warehouse_denied_counterparties.status_code == 400
    assert "没有权限" in warehouse_denied_counterparties.json()["detail"]

    warehouse_denied_finance = await client.get(
        "/api/v1/financial-records", headers=warehouse_headers
    )
    assert warehouse_denied_finance.status_code == 400
    assert "没有权限" in warehouse_denied_finance.json()["detail"]
