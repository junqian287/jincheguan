import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_protected_route_requires_login(unauth_client: AsyncClient):
    res = await unauth_client.get("/api/v1/navigation-items")
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_default_admin_can_login_and_get_me(unauth_client: AsyncClient):
    login_res = await unauth_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "admin123"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    me_res = await unauth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["real_name"] == "陈学文"


@pytest.mark.asyncio
async def test_update_profile_and_password(client: AsyncClient):
    profile_res = await client.put(
        "/api/v1/auth/profile",
        json={"real_name": "陈经理", "phone": "13800138000"},
    )
    assert profile_res.status_code == 200
    assert profile_res.json()["real_name"] == "陈经理"

    password_res = await client.put(
        "/api/v1/auth/password",
        json={"current_password": "admin123", "new_password": "admin456"},
    )
    assert password_res.status_code == 204

    relogin_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "admin456"},
    )
    assert relogin_res.status_code == 200
