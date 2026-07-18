import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.config.settings import settings
from app.shared.security.security import create_access_token, decode_access_token, get_password_hash
from app.modules.identity.application.auth_providers import (
    SupabaseAuthSession,
    SupabaseAuthProvider,
    SupabaseAuthUser,
)
from app.modules.admin.domain.company_access import CompanyAccess
from app.modules.identity.domain.user import User

DEFAULT_ADMIN_ID = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")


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
    body = login_res.json()
    assert "access_token" not in body
    assert "token_type" not in body
    token = login_res.cookies.get("ev_erp_access_token")
    assert token
    set_cookie = login_res.headers.get("set-cookie", "")
    assert "ev_erp_access_token=" in set_cookie
    assert "ev_erp_csrf_token=" in set_cookie
    assert "HttpOnly" in set_cookie

    me_res = await unauth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["real_name"] == "陈学文"


@pytest.mark.asyncio
async def test_supabase_login_does_not_bind_unmigrated_local_user(
    unauth_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    auth_user_id = uuid.uuid4()
    local_user = User(
        id=uuid.uuid4(),
        username="legacy_supabase_admin",
        password_hash=get_password_hash("Old-local-pass-2024"),
        real_name="迁移管理员",
        role="超级管理员",
        status="启用",
    )
    db_session.add(local_user)
    await db_session.commit()

    async def sign_in_with_password(self, identifier: str, password: str) -> SupabaseAuthSession:
        assert identifier == "legacy_supabase_admin"
        assert password == "Legacy-pass-2024"
        return SupabaseAuthSession(
            access_token="supabase-access-token",
            refresh_token="supabase-refresh-token",
            expires_in=3600,
            token_type="bearer",
            user=SupabaseAuthUser(
                id=auth_user_id,
                email="legacy@example.com",
                metadata={
                    "local_user_id": str(local_user.id),
                    "username": "legacy_supabase_admin",
                },
            ),
        )

    monkeypatch.setattr(settings, "AUTH_PROVIDER", "supabase")
    monkeypatch.setattr(settings, "AUTH_LOCAL_FALLBACK_ENABLED", False)
    monkeypatch.setattr(SupabaseAuthProvider, "sign_in_with_password", sign_in_with_password)

    res = await unauth_client.post(
        "/api/v1/auth/login",
        json={"username": "legacy_supabase_admin", "password": "Legacy-pass-2024"},
    )
    assert res.status_code == 400
    assert res.json()["detail"] == "账号或密码错误"
    assert "ev_erp_refresh_token=" not in res.headers.get("set-cookie", "")

    result = await db_session.execute(
        select(User).where(User.username == "legacy_supabase_admin")
    )
    unmigrated_user = result.scalar_one()
    assert unmigrated_user.auth_user_id is None
    assert unmigrated_user.password_hash is not None


@pytest.mark.asyncio
async def test_supabase_bearer_token_maps_to_local_user(
    unauth_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    auth_user_id = uuid.uuid4()
    local_user = User(
        id=uuid.uuid4(),
        auth_user_id=auth_user_id,
        tenant_id=uuid.uuid4(),
        username="supabase_bearer_user",
        password_hash=get_password_hash("Bearer-pass-2024"),
        real_name="Bearer 用户",
        role="店长",
        status="启用",
    )
    db_session.add(local_user)
    await db_session.commit()

    async def get_user_for_access_token(self, access_token: str) -> SupabaseAuthUser:
        assert access_token == "supabase-access-token"
        return SupabaseAuthUser(id=auth_user_id, email="bearer@example.com")

    monkeypatch.setattr(settings, "AUTH_PROVIDER", "supabase")
    monkeypatch.setattr(
        SupabaseAuthProvider,
        "get_user_for_access_token",
        get_user_for_access_token,
    )

    res = await unauth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer supabase-access-token"},
    )
    assert res.status_code == 200
    assert res.json()["username"] == "supabase_bearer_user"


@pytest.mark.asyncio
async def test_supabase_bearer_token_rejects_stale_auth_version(
    unauth_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    auth_user_id = uuid.uuid4()
    local_user = User(
        id=uuid.uuid4(),
        auth_user_id=auth_user_id,
        tenant_id=uuid.uuid4(),
        username="supabase_stale_version_user",
        password_hash=None,
        real_name="Stale 用户",
        role="店长",
        status="启用",
        auth_version=2,
    )
    db_session.add(local_user)
    await db_session.commit()

    async def get_user_for_access_token(self, access_token: str) -> SupabaseAuthUser:
        return SupabaseAuthUser(
            id=auth_user_id,
            email="stale@example.com",
            metadata={"auth_version": 1},
        )

    monkeypatch.setattr(settings, "AUTH_PROVIDER", "supabase")
    monkeypatch.setattr(SupabaseAuthProvider, "get_user_for_access_token", get_user_for_access_token)

    res = await unauth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer stale-supabase-access-token"},
    )

    assert res.status_code == 401
    assert "登录状态已失效" in res.json()["detail"]


@pytest.mark.asyncio
async def test_supabase_password_login_repairs_stale_auth_version_metadata(
    unauth_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    auth_user_id = uuid.uuid4()
    local_user = User(
        id=uuid.uuid4(),
        auth_user_id=auth_user_id,
        tenant_id=uuid.uuid4(),
        username="supabase_stale_login_user",
        password_hash=None,
        real_name="Stale Login 用户",
        role="店长",
        status="启用",
        auth_version=2,
    )
    db_session.add(local_user)
    await db_session.commit()

    async def sign_in_with_password(self, identifier: str, password: str) -> SupabaseAuthSession:
        assert identifier == "supabase_stale_login_user"
        assert password == "Fresh-pass-2026"
        return SupabaseAuthSession(
            access_token="fresh-access-token",
            refresh_token="fresh-refresh-token",
            expires_in=3600,
            token_type="bearer",
            user=SupabaseAuthUser(
                id=auth_user_id,
                email="stale-login@example.com",
                metadata={"auth_version": 1},
            ),
        )

    calls: list[dict[str, object]] = []

    async def update_user(self, next_auth_user_id: uuid.UUID, **kwargs) -> SupabaseAuthUser:
        calls.append({"auth_user_id": next_auth_user_id, **kwargs})
        return SupabaseAuthUser(
            id=next_auth_user_id,
            email="stale-login@example.com",
            metadata=kwargs.get("metadata"),
        )

    monkeypatch.setattr(settings, "AUTH_PROVIDER", "supabase")
    monkeypatch.setattr(SupabaseAuthProvider, "sign_in_with_password", sign_in_with_password)
    monkeypatch.setattr(SupabaseAuthProvider, "update_user", update_user)

    res = await unauth_client.post(
        "/api/v1/auth/login",
        json={"username": "supabase_stale_login_user", "password": "Fresh-pass-2026"},
    )

    assert res.status_code == 200
    assert res.json()["user"]["username"] == "supabase_stale_login_user"
    set_cookie = res.headers.get("set-cookie", "")
    assert "ev_erp_access_token=fresh-access-token" in set_cookie
    assert "ev_erp_refresh_token=fresh-refresh-token" in set_cookie
    assert calls == [
        {
            "auth_user_id": auth_user_id,
            "metadata": {
                "local_user_id": str(local_user.id),
                "username": "supabase_stale_login_user",
                "phone": None,
                "real_name": "Stale Login 用户",
                "tenant_id": str(local_user.company_id),
                "role": "店长",
                "auth_version": 2,
            },
        }
    ]


@pytest.mark.asyncio
async def test_supabase_refresh_cookie_issues_new_session(
    unauth_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    auth_user_id = uuid.uuid4()
    local_user = User(
        id=uuid.uuid4(),
        auth_user_id=auth_user_id,
        tenant_id=uuid.uuid4(),
        username="supabase_refresh_user",
        password_hash=None,
        real_name="Refresh 用户",
        role="店长",
        status="启用",
    )
    db_session.add(local_user)
    await db_session.commit()

    async def refresh_session(self, refresh_token: str) -> SupabaseAuthSession:
        assert refresh_token == "old-refresh-token"
        return SupabaseAuthSession(
            access_token="new-access-token",
            refresh_token="new-refresh-token",
            expires_in=3600,
            token_type="bearer",
            user=SupabaseAuthUser(id=auth_user_id, email="refresh@example.com"),
        )

    monkeypatch.setattr(settings, "AUTH_PROVIDER", "supabase")
    monkeypatch.setattr(SupabaseAuthProvider, "refresh_session", refresh_session)
    unauth_client.cookies.set("ev_erp_refresh_token", "old-refresh-token")

    res = await unauth_client.post("/api/v1/auth/refresh")
    assert res.status_code == 200
    body = res.json()
    assert "access_token" not in body
    assert "token_type" not in body
    assert body["user"]["username"] == "supabase_refresh_user"
    set_cookie = res.headers.get("set-cookie", "")
    assert "ev_erp_access_token=new-access-token" in set_cookie
    assert "ev_erp_refresh_token=new-refresh-token" in set_cookie


@pytest.mark.asyncio
async def test_supabase_refresh_denies_expired_company(
    unauth_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    auth_user_id = uuid.uuid4()
    company_id = uuid.uuid4()
    local_user = User(
        id=company_id,
        auth_user_id=auth_user_id,
        username="supabase_expired_refresh_user",
        password_hash=None,
        real_name="过期 Refresh 用户",
        role="超级管理员",
        status="启用",
    )
    db_session.add(local_user)
    db_session.add(
        CompanyAccess(
            owner_user_id=company_id,
            status="正式",
            service_started_at=datetime.now(timezone.utc) - timedelta(days=366),
            service_expires_at=datetime.now(timezone.utc) - timedelta(days=1),
        )
    )
    await db_session.commit()

    async def refresh_session(self, refresh_token: str) -> SupabaseAuthSession:
        assert refresh_token == "old-refresh-token"
        return SupabaseAuthSession(
            access_token="new-access-token",
            refresh_token="new-refresh-token",
            expires_in=3600,
            token_type="bearer",
            user=SupabaseAuthUser(id=auth_user_id, email="refresh@example.com"),
        )

    monkeypatch.setattr(settings, "AUTH_PROVIDER", "supabase")
    monkeypatch.setattr(SupabaseAuthProvider, "refresh_session", refresh_session)
    unauth_client.cookies.set("ev_erp_refresh_token", "old-refresh-token")

    res = await unauth_client.post("/api/v1/auth/refresh")
    assert res.status_code == 403
    assert "服务已到期" in res.json()["detail"]
    assert "new-access-token" not in res.headers.get("set-cookie", "")


@pytest.mark.asyncio
async def test_supabase_profile_update_syncs_phone_and_metadata(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    auth_user_id = uuid.uuid4()
    admin = await db_session.get(User, DEFAULT_ADMIN_ID)
    assert admin is not None
    admin.auth_user_id = auth_user_id
    admin.phone = "13900001000"
    await db_session.flush()

    async def get_user_for_access_token(self, access_token: str) -> SupabaseAuthUser:
        payload = decode_access_token(access_token)
        assert payload["sub"] == str(DEFAULT_ADMIN_ID)
        assert payload["ver"] == 0
        return SupabaseAuthUser(id=auth_user_id, email="admin@example.com")

    calls: list[dict[str, object]] = []

    async def update_user(self, next_auth_user_id: uuid.UUID, **kwargs) -> SupabaseAuthUser:
        calls.append({"auth_user_id": next_auth_user_id, **kwargs})
        return SupabaseAuthUser(id=next_auth_user_id, phone=kwargs.get("phone"))

    monkeypatch.setattr(settings, "AUTH_PROVIDER", "supabase")
    monkeypatch.setattr(SupabaseAuthProvider, "get_user_for_access_token", get_user_for_access_token)
    monkeypatch.setattr(SupabaseAuthProvider, "update_user", update_user)

    res = await client.put(
        "/api/v1/auth/profile",
        json={"real_name": "陈经理", "phone": "13900001001"},
    )
    assert res.status_code == 200
    assert calls == [
        {
            "auth_user_id": auth_user_id,
            "phone": "13900001001",
            "metadata": {
                "local_user_id": str(DEFAULT_ADMIN_ID),
                "username": "admin",
                "phone": "13900001001",
                "real_name": "陈经理",
                "tenant_id": str(DEFAULT_ADMIN_ID),
                "role": "超级管理员",
                "auth_version": 0,
            },
        }
    ]


@pytest.mark.asyncio
async def test_supabase_admin_user_update_and_delete_use_plural_path(
    monkeypatch: pytest.MonkeyPatch,
):
    auth_user_id = uuid.uuid4()
    calls: list[dict[str, object]] = []

    async def request(self, method: str, path: str, **kwargs) -> dict[str, object]:
        calls.append({"method": method, "path": path, **kwargs})
        return {"id": str(auth_user_id), "email": "admin-user@example.com"}

    monkeypatch.setattr(settings, "SUPABASE_AUTH_URL", "http://supabase-auth/auth/v1")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "service-role-key")
    monkeypatch.setattr(SupabaseAuthProvider, "_request", request)

    provider = SupabaseAuthProvider()
    await provider.update_user_password(auth_user_id, "Next-password-2026")
    await provider.delete_user(auth_user_id)

    assert calls[0]["method"] == "PUT"
    assert calls[0]["path"] == f"/admin/users/{auth_user_id}"
    assert calls[1]["method"] == "DELETE"
    assert calls[1]["path"] == f"/admin/users/{auth_user_id}"


@pytest.mark.asyncio
async def test_public_register_route_is_not_available(unauth_client: AsyncClient):
    res = await unauth_client.post(
        "/api/v1/auth/register",
        json={
            "company_name": "闪行电动车",
            "username": "trial-admin@example.com",
            "phone": "13900000001",
            "password": "Trial-pass2024",
            "real_name": "刘店长",
        },
    )
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_login_cookie_can_access_me_and_logout_clears_session(unauth_client: AsyncClient):
    login_res = await unauth_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "admin123"},
    )
    assert login_res.status_code == 200
    token = login_res.cookies.get("ev_erp_access_token")
    assert token

    me_res = await unauth_client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["username"] == "admin"

    missing_csrf_res = await unauth_client.post("/api/v1/auth/logout")
    assert missing_csrf_res.status_code == 403

    spoofed_bearer_res = await unauth_client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": "Bearer anything"},
    )
    assert spoofed_bearer_res.status_code == 403

    csrf_token = unauth_client.cookies.get("ev_erp_csrf_token")
    assert csrf_token
    logout_res = await unauth_client.post(
        "/api/v1/auth/logout",
        headers={"X-CSRF-Token": csrf_token},
    )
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
        json={"current_password": "admin123", "new_password": "Admin-pass-2024"},
    )
    assert password_res.status_code == 204

    stale_token_me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {old_token}"},
    )
    assert stale_token_me_res.status_code == 401

    relogin_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "Admin-pass-2024"},
    )
    assert relogin_res.status_code == 200


@pytest.mark.asyncio
async def test_update_profile_avatar(client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    avatar_key = (
        "tenants/4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100/profile-avatars/avatar.webp"
    )
    monkeypatch.setattr(
        "app.modules.identity.application.auth_service.storage_service.generate_presigned_download_url",
        lambda key: f"https://files.example.com/{key}?signed=1",
    )

    profile_res = await client.put(
        "/api/v1/auth/profile",
        json={"avatar_url": avatar_key},
    )

    assert profile_res.status_code == 200
    assert profile_res.json()["avatar_url"] == f"https://files.example.com/{avatar_key}?signed=1"

    clear_res = await client.put(
        "/api/v1/auth/profile",
        json={"avatar_url": None},
    )

    assert clear_res.status_code == 200
    assert clear_res.json()["avatar_url"] is None


@pytest.mark.asyncio
async def test_admin_reset_password_invalidates_target_user_token(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "reset_target",
            "password": "Reset-target-2024",
            "real_name": "待重置用户",
            "role": "店长",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user = create_res.json()

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "reset_target", "password": "Reset-target-2024"},
    )
    assert login_res.status_code == 200
    target_token = login_res.cookies.get("ev_erp_access_token")
    assert target_token
    client.cookies.clear()

    reset_res = await client.put(
        f"/api/v1/users/{user['id']}/reset-password",
        json={"password": "Reset-target-9876"},
    )
    assert reset_res.status_code == 204

    stale_me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {target_token}"},
    )
    assert stale_me_res.status_code == 401

    relogin_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "reset_target", "password": "Reset-target-9876"},
    )
    assert relogin_res.status_code == 200
