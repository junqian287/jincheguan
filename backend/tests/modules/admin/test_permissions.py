import pytest
from httpx import AsyncClient

from app.shared.storage.service import storage_service
from app.shared.security.security import create_access_token


async def create_staff(
    client: AsyncClient,
    *,
    username: str,
    role: str,
    permissions: list[str] | None = None,
) -> dict[str, str]:
    payload = {
        "username": username,
        "password": "Staff-secure-2024",
        "real_name": f"{role}员工",
        "role": role,
        "status": "启用",
    }
    if permissions is not None:
        payload["permissions"] = permissions
    create_res = await client.post(
        "/api/v1/users",
        json=payload,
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
    assert sales_denied_accounts.status_code == 403
    assert "没有权限" in sales_denied_accounts.json()["detail"]

    finance_allowed = await client.get("/api/v1/financial-records", headers=finance_headers)
    assert finance_allowed.status_code == 200
    finance_denied_sales = await client.get("/api/v1/stock-out-orders", headers=finance_headers)
    assert finance_denied_sales.status_code == 403
    assert "没有权限" in finance_denied_sales.json()["detail"]

    warehouse_allowed = await client.get("/api/v1/stock-in-orders", headers=warehouse_headers)
    assert warehouse_allowed.status_code == 200
    warehouse_denied_counterparties = await client.get(
        "/api/v1/counterparties", headers=warehouse_headers
    )
    assert warehouse_denied_counterparties.status_code == 403
    assert "没有权限" in warehouse_denied_counterparties.json()["detail"]

    warehouse_denied_finance = await client.get(
        "/api/v1/financial-records", headers=warehouse_headers
    )
    assert warehouse_denied_finance.status_code == 403
    assert "没有权限" in warehouse_denied_finance.json()["detail"]


@pytest.mark.asyncio
async def test_custom_permissions_override_role_defaults(client: AsyncClient):
    headers = await create_staff(
        client,
        username="custom_perm_guard_user",
        role="销售",
        permissions=["finance.manage"],
    )

    finance_allowed = await client.get("/api/v1/financial-records", headers=headers)
    assert finance_allowed.status_code == 200

    sales_denied = await client.get("/api/v1/stock-out-orders", headers=headers)
    assert sales_denied.status_code == 403
    assert "没有权限" in sales_denied.json()["detail"]


@pytest.mark.asyncio
async def test_upload_permissions_are_scoped_by_purpose(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    sales_headers = await create_staff(client, username="sales_upload_user", role="销售")
    finance_headers = await create_staff(client, username="finance_upload_user", role="财务")
    warehouse_headers = await create_staff(client, username="warehouse_upload_user", role="仓管")

    def fake_upload_bytes(**kwargs):
        return {
            "object_key": f"tenants/test/{kwargs['category']}/{kwargs['filename']}",
            "access_url": "https://files.example.com/test",
        }

    monkeypatch.setattr(storage_service, "upload_bytes", fake_upload_bytes)

    warehouse_vehicle_upload = await client.post(
        "/api/v1/upload/image",
        headers=warehouse_headers,
        files={"file": ("vehicle.jpg", b"image", "image/jpeg")},
    )
    assert warehouse_vehicle_upload.status_code == 200

    sales_counterparty_upload = await client.post(
        "/api/v1/upload/file",
        headers=sales_headers,
        data={"purpose": "counterparty_attachment"},
        files={"file": ("id-card.jpg", b"image", "image/jpeg")},
    )
    assert sales_counterparty_upload.status_code == 200

    finance_attachment_upload = await client.post(
        "/api/v1/upload/file",
        headers=finance_headers,
        data={"purpose": "financial_attachment"},
        files={"file": ("voucher.pdf", b"pdf", "application/pdf")},
    )
    assert finance_attachment_upload.status_code == 200

    sales_denied_finance = await client.post(
        "/api/v1/upload/file",
        headers=sales_headers,
        data={"purpose": "financial_attachment"},
        files={"file": ("voucher.pdf", b"pdf", "application/pdf")},
    )
    assert sales_denied_finance.status_code == 403
    assert "没有权限" in sales_denied_finance.json()["detail"]

    finance_denied_vehicle = await client.post(
        "/api/v1/upload/image",
        headers=finance_headers,
        files={"file": ("vehicle.jpg", b"image", "image/jpeg")},
    )
    assert finance_denied_vehicle.status_code == 403
    assert "没有权限" in finance_denied_vehicle.json()["detail"]

    warehouse_denied_counterparty = await client.post(
        "/api/v1/upload/file",
        headers=warehouse_headers,
        data={"purpose": "counterparty_attachment"},
        files={"file": ("id-card.jpg", b"image", "image/jpeg")},
    )
    assert warehouse_denied_counterparty.status_code == 403
    assert "没有权限" in warehouse_denied_counterparty.json()["detail"]


@pytest.mark.asyncio
async def test_upload_permissions_use_custom_permissions(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    custom_headers = await create_staff(
        client,
        username="custom_upload_user",
        role="销售",
        permissions=["finance.manage"],
    )

    def fake_upload_bytes(**kwargs):
        return {
            "object_key": f"tenants/test/{kwargs['category']}/{kwargs['filename']}",
            "access_url": "https://files.example.com/test",
        }

    monkeypatch.setattr(storage_service, "upload_bytes", fake_upload_bytes)

    finance_attachment_upload = await client.post(
        "/api/v1/upload/file",
        headers=custom_headers,
        data={"purpose": "financial_attachment"},
        files={"file": ("voucher.pdf", b"pdf", "application/pdf")},
    )
    assert finance_attachment_upload.status_code == 200

    counterparty_upload = await client.post(
        "/api/v1/upload/file",
        headers=custom_headers,
        data={"purpose": "counterparty_attachment"},
        files={"file": ("id-card.jpg", b"image", "image/jpeg")},
    )
    assert counterparty_upload.status_code == 403
    assert "没有权限" in counterparty_upload.json()["detail"]
