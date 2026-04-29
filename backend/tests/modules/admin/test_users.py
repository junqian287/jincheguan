import pytest
from httpx import AsyncClient

from app.shared.security.security import create_access_token
from tests.helpers import with_color_group


@pytest.mark.asyncio
async def test_admin_can_create_update_and_reset_user(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "staff01",
            "password": "123456",
            "real_name": "普通用户",
            "role": "店长",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user = create_res.json()

    list_res = await client.get("/api/v1/users")
    assert list_res.status_code == 200
    assert list_res.json()["total"] >= 2

    update_res = await client.put(
        f"/api/v1/users/{user['id']}",
        json={"real_name": "普通用户A", "status": "停用"},
    )
    assert update_res.status_code == 200
    assert update_res.json()["status"] == "停用"

    reset_res = await client.put(
        f"/api/v1/users/{user['id']}/reset-password",
        json={"password": "654321"},
    )
    assert reset_res.status_code == 204


@pytest.mark.asyncio
async def test_user_list_supports_search_and_pagination(client: AsyncClient):
    for suffix in ("a", "b", "c"):
        create_res = await client.post(
            "/api/v1/users",
            json={
                "username": f"pageuser_{suffix}",
                "password": "123456",
                "real_name": f"分页用户{suffix}",
                "role": "店长",
                "status": "启用",
            },
        )
        assert create_res.status_code == 201

    list_res = await client.get(
        "/api/v1/users",
        params={"search": "pageuser_", "skip": 1, "limit": 1},
    )
    assert list_res.status_code == 200
    body = list_res.json()
    assert body["total"] == 3
    assert len(body["items"]) == 1


@pytest.mark.asyncio
async def test_company_employee_shares_business_data_scope(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "shared_staff",
            "password": "123456",
            "real_name": "共享员工",
            "role": "店长",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    employee = create_res.json()
    assert employee["tenant_id"] == "4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100"

    payload = {
        "brand": "宗申",
        "model_name": "共享车型A",
        "vehicle_category": "三轮车",
        "vehicle_type": "三开",
        "battery_spec": "60V20Ah",
        "cost_price": 4100,
        "sale_price": 4699,
        "status": "在售",
        "skus": [{"color": "星夜黑"}],
    }
    vehicle_res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert vehicle_res.status_code == 201
    vehicle = vehicle_res.json()

    employee_headers = {"Authorization": f"Bearer {create_access_token(employee['id'])}"}
    employee_vehicle_res = await client.get("/api/v1/vehicles", headers=employee_headers)
    assert employee_vehicle_res.status_code == 200
    assert any(item["id"] == vehicle["id"] for item in employee_vehicle_res.json()["items"])

    counterparty_res = await client.post(
        "/api/v1/counterparties",
        headers=employee_headers,
        json={
            "name": "共享供应商A",
            "subject_type": "企业",
            "roles": ["供应商"],
            "status": "启用",
        },
    )
    assert counterparty_res.status_code == 201

    admin_counterparty_res = await client.get(
        "/api/v1/counterparties",
        params={"search": "共享供应商A"},
    )
    assert admin_counterparty_res.status_code == 200
    assert admin_counterparty_res.json()["total"] == 1


@pytest.mark.asyncio
async def test_duplicate_username_or_phone_is_rejected(client: AsyncClient):
    first_res = await client.post(
        "/api/v1/users",
        json={
            "username": "dup_user",
            "password": "123456",
            "real_name": "重复账号A",
            "phone": "13800001111",
            "role": "店长",
            "status": "启用",
        },
    )
    assert first_res.status_code == 201

    duplicate_username_res = await client.post(
        "/api/v1/users",
        json={
            "username": "dup_user",
            "password": "123456",
            "real_name": "重复账号B",
            "phone": "13800002222",
            "role": "店长",
            "status": "启用",
        },
    )
    assert duplicate_username_res.status_code == 400
    assert "用户名已存在" in duplicate_username_res.json()["detail"]

    duplicate_phone_res = await client.post(
        "/api/v1/users",
        json={
            "username": "dup_user_phone",
            "password": "123456",
            "real_name": "重复账号C",
            "phone": "13800001111",
            "role": "店长",
            "status": "启用",
        },
    )
    assert duplicate_phone_res.status_code == 400
    assert "手机号已存在" in duplicate_phone_res.json()["detail"]


@pytest.mark.asyncio
async def test_last_super_admin_cannot_be_demoted_or_disabled(client: AsyncClient):
    me_res = await client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    admin = me_res.json()

    demote_res = await client.put(
        f"/api/v1/users/{admin['id']}",
        json={"role": "店长"},
    )
    assert demote_res.status_code == 400
    assert "至少需要保留一个启用的超级管理员" in demote_res.json()["detail"]

    disable_res = await client.put(
        f"/api/v1/users/{admin['id']}",
        json={"status": "停用"},
    )
    assert disable_res.status_code == 400
    assert "至少需要保留一个启用的超级管理员" in disable_res.json()["detail"]
