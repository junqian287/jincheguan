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
    set_cookie = login_res.headers.get("set-cookie", "")
    assert "ev_erp_access_token=" in set_cookie
    assert "HttpOnly" in set_cookie

    me_res = await unauth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["real_name"] == "陈学文"


@pytest.mark.asyncio
async def test_register_creates_trial_company_admin_and_sets_cookie(unauth_client: AsyncClient):
    register_res = await unauth_client.post(
        "/api/v1/auth/register",
        json={
            "company_name": "闪行电动车",
            "username": "trial-admin@example.com",
            "phone": "13900000001",
            "password": "trial123",
            "real_name": "刘店长",
        },
    )
    assert register_res.status_code == 201

    payload = register_res.json()
    assert payload["user"]["company_name"] == "闪行电动车"
    assert payload["user"]["role"] == "超级管理员"
    assert payload["user"]["tenant_id"] == payload["user"]["id"]
    assert payload["user"]["trial_started_at"] is not None
    assert payload["user"]["trial_ends_at"] is not None
    assert "ev_erp_access_token=" in register_res.headers.get("set-cookie", "")

    me_res = await unauth_client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["username"] == "trial-admin@example.com"


@pytest.mark.asyncio
async def test_login_cookie_can_access_me_and_logout_clears_session(unauth_client: AsyncClient):
    login_res = await unauth_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "admin123"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    me_res = await unauth_client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["username"] == "admin"

    logout_res = await unauth_client.post("/api/v1/auth/logout")
    assert logout_res.status_code == 204
    assert "Max-Age=0" in logout_res.headers.get("set-cookie", "")

    expired_me_res = await unauth_client.get("/api/v1/auth/me")
    assert expired_me_res.status_code == 401

    stale_token_me_res = await unauth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert stale_token_me_res.status_code == 401


@pytest.mark.asyncio
async def test_update_profile_and_password(client: AsyncClient):
    old_token = client.headers["Authorization"].split(" ", 1)[1]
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

    stale_token_me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {old_token}"},
    )
    assert stale_token_me_res.status_code == 401

    relogin_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "admin456"},
    )
    assert relogin_res.status_code == 200


@pytest.mark.asyncio
async def test_admin_reset_password_invalidates_target_user_token(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "reset_target",
            "password": "123456",
            "real_name": "待重置用户",
            "role": "店长",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user = create_res.json()

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "reset_target", "password": "123456"},
    )
    assert login_res.status_code == 200
    target_token = login_res.json()["access_token"]
    client.cookies.clear()

    reset_res = await client.put(
        f"/api/v1/users/{user['id']}/reset-password",
        json={"password": "654321"},
    )
    assert reset_res.status_code == 204

    stale_me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {target_token}"},
    )
    assert stale_me_res.status_code == 401

    relogin_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "reset_target", "password": "654321"},
    )
    assert relogin_res.status_code == 200
