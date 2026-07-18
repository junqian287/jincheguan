import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.domain.company_access import CompanyAccess
from app.modules.admin.domain.company_settings import CompanySettings
from app.modules.audit.domain.audit_log import AuditLog
from app.modules.finance.domain.account import Account
from app.modules.identity.application.auth_providers import (
    AuthProviderError,
    SupabaseAuthProvider,
    SupabaseAuthUser,
)
from app.modules.identity.domain.user import User
from app.shared.config.settings import settings
from app.shared.security.security import create_access_token, decode_access_token
from app.shared.security.secret_crypto import decrypt_secret_value, is_encrypted_secret_value

DEFAULT_ADMIN_ID = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")


def default_assistant_key_state(*, configured: bool = False, preview: str | None = None):
    return {
        "configured": configured,
        "preview": preview,
        "provider": "dashscope",
        "base_url": settings.DASHSCOPE_BASE_URL,
        "model": settings.ASSISTANT_MAIN_AGENT_MODEL,
        "source": "company_settings" if configured else "none",
    }


def patch_dashscope_connectivity_client(
    monkeypatch: pytest.MonkeyPatch,
    *,
    status_code: int = 200,
    response_json: dict[str, object] | None = None,
) -> list[dict[str, object]]:
    captured: list[dict[str, object]] = []

    class FakeAsyncClient:
        def __init__(self, *, timeout: httpx.Timeout) -> None:
            self.timeout = timeout

        async def __aenter__(self) -> "FakeAsyncClient":
            return self

        async def __aexit__(self, *_: object) -> None:
            return None

        async def post(
            self,
            endpoint: str,
            *,
            json: dict[str, object],
            headers: dict[str, str],
        ) -> httpx.Response:
            captured.append({"endpoint": endpoint, "json": json, "headers": headers})
            return httpx.Response(
                status_code,
                json=response_json or {"id": "connectivity-test"},
                request=httpx.Request("POST", endpoint),
            )

    monkeypatch.setattr(
        "app.modules.admin.application.platform_service.httpx.AsyncClient",
        FakeAsyncClient,
    )
    return captured


def patch_public_assistant_hostname(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "app.modules.admin.application.platform_service.socket.getaddrinfo",
        lambda *_args, **_kwargs: [(None, None, None, None, ("93.184.216.34", 0))],
    )


async def enable_supabase_platform_admin_session(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> uuid.UUID:
    admin_auth_user_id = uuid.uuid4()
    admin = await db_session.get(User, DEFAULT_ADMIN_ID)
    assert admin is not None
    admin.auth_user_id = admin_auth_user_id
    await db_session.flush()

    async def get_user_for_access_token(
        self,
        access_token: str,
    ) -> SupabaseAuthUser:
        payload = decode_access_token(access_token)
        assert payload["sub"] == str(DEFAULT_ADMIN_ID)
        return SupabaseAuthUser(id=admin_auth_user_id, email="admin@example.com")

    monkeypatch.setattr(
        SupabaseAuthProvider,
        "get_user_for_access_token",
        get_user_for_access_token,
    )
    return admin_auth_user_id


@pytest.mark.asyncio
async def test_platform_admin_itself_is_not_listed_as_customer_company(client: AsyncClient):
    res = await client.get("/api/v1/platform/companies")

    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 0
    assert body["items"] == []


@pytest.mark.asyncio
async def test_platform_admin_can_open_paid_company_for_one_year(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "平台开户测试公司",
            "username": "platform-owner@example.com",
            "phone": "13900009001",
            "password": "Platform-owner-2026",
            "real_name": "平台开户管理员",
            "access_status": "正式",
            "service_days": 365,
            "note": "已付款一年",
        },
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["company_name"] == "平台开户测试公司"
    assert body["access"]["status"] == "正式"
    assert body["access"]["service_started_at"] is not None
    assert body["access"]["service_expires_at"] is not None
    assert "trial_ends_at" not in body["access"]
    assert body["access"]["note"] == "已付款一年"

    list_res = await client.get("/api/v1/platform/companies", params={"search": "平台开户测试"})
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "platform-owner@example.com", "password": "Platform-owner-2026"},
    )
    assert login_res.status_code == 200
    user = login_res.json()["user"]
    assert user["role"] == "超级管理员"
    assert user["company_access"]["status"] == "正式"
    assert user["company_access"]["service_expires_at"] is not None


@pytest.mark.asyncio
async def test_platform_rejects_trial_access_status(client: AsyncClient):
    res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "不再试用公司",
            "username": "no-trial-owner@example.com",
            "password": "No-trial-owner-2026",
            "real_name": "不再试用管理员",
            "access_status": "试用",
            "trial_days": 7,
        },
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_platform_company_defaults_login_account_to_company_name(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "默认账号电动车行",
            "phone": "13900009002",
            "password": "Default-owner-2026",
            "real_name": "默认账号管理员",
            "access_status": "正式",
            "service_days": 365,
        },
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["username"] == "默认账号电动车行"

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "默认账号电动车行", "password": "Default-owner-2026"},
    )
    assert login_res.status_code == 200
    assert login_res.json()["user"]["company_name"] == "默认账号电动车行"


@pytest.mark.asyncio
async def test_platform_admin_can_delete_empty_company(
    client: AsyncClient,
    db_session: AsyncSession,
):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "待删除空客户",
            "username": "delete-empty-owner",
            "password": "Delete-empty-2026",
            "real_name": "空客户管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])

    res = await client.delete(f"/api/v1/platform/companies/{company_id}")

    assert res.status_code == 204
    assert await db_session.get(User, company_id) is None
    assert await db_session.get(CompanyAccess, company_id) is None
    assert await db_session.get(CompanySettings, company_id) is None

    audit = (
        await db_session.execute(
            select(AuditLog).where(
                AuditLog.action == "delete",
                AuditLog.resource_type == "platform_company",
                AuditLog.resource_id == company_id,
            )
        )
    ).scalar_one()
    assert audit.owner_user_id == DEFAULT_ADMIN_ID
    assert audit.detail["company_id"] == str(company_id)


@pytest.mark.asyncio
async def test_platform_admin_cannot_delete_company_with_business_data(
    client: AsyncClient,
    db_session: AsyncSession,
):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "已有业务客户",
            "username": "delete-block-owner",
            "password": "Delete-block-2026",
            "real_name": "业务客户管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])
    db_session.add(
        Account(
            owner_user_id=company_id,
            account_no="ACCT-DELETE-BLOCK",
            name="现金账户",
            account_type="现金",
            balance=0,
            status="启用",
        )
    )
    await db_session.flush()

    res = await client.delete(f"/api/v1/platform/companies/{company_id}")

    assert res.status_code == 400
    assert "资金账户" in res.json()["detail"]
    assert await db_session.get(User, company_id) is not None


@pytest.mark.asyncio
async def test_non_platform_admin_cannot_open_company(client: AsyncClient):
    create_user_res = await client.post(
        "/api/v1/users",
        json={
            "username": "normal_super_admin",
            "password": "Normal-super-2026",
            "real_name": "普通超管",
            "role": "超级管理员",
            "status": "启用",
        },
    )
    assert create_user_res.status_code == 201
    normal_admin = create_user_res.json()

    res = await client.post(
        "/api/v1/platform/companies",
        headers={"Authorization": f"Bearer {create_access_token(normal_admin['id'])}"},
        json={
            "company_name": "无权开通公司",
            "username": "forbidden-owner@example.com",
            "password": "Forbidden-owner-2026",
            "real_name": "无权管理员",
            "access_status": "正式",
            "service_days": 365,
        },
    )
    assert res.status_code == 403
    assert "平台管理员" in res.json()["detail"]

    list_res = await client.get(
        "/api/v1/platform/companies",
        headers={"Authorization": f"Bearer {create_access_token(normal_admin['id'])}"},
    )
    assert list_res.status_code == 403
    assert "平台管理员" in list_res.json()["detail"]


@pytest.mark.asyncio
async def test_expired_paid_service_blocks_business_api_but_allows_me(
    client: AsyncClient,
    db_session: AsyncSession,
):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "过期服务公司",
            "username": "expired-service-owner@example.com",
            "password": "Expired-owner-2026",
            "real_name": "过期管理员",
            "access_status": "正式",
            "service_days": 365,
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])

    result = await db_session.execute(
        select(CompanyAccess).where(CompanyAccess.owner_user_id == company_id)
    )
    access = result.scalar_one()
    access.service_started_at = datetime.now(timezone.utc) - timedelta(days=366)
    access.service_expires_at = datetime.now(timezone.utc) - timedelta(days=1)
    await db_session.flush()

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "expired-service-owner@example.com", "password": "Expired-owner-2026"},
    )
    assert login_res.status_code == 200
    token = login_res.cookies.get("ev_erp_access_token")
    assert token
    client.cookies.clear()

    me_res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200

    business_res = await client.get("/api/v1/vehicles", headers={"Authorization": f"Bearer {token}"})
    assert business_res.status_code == 403
    assert "服务已到期" in business_res.json()["detail"]

    profile_res = await client.put(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"real_name": "过期后修改"},
    )
    assert profile_res.status_code == 403
    assert "服务已到期" in profile_res.json()["detail"]

    password_res = await client.put(
        "/api/v1/auth/password",
        headers={"Authorization": f"Bearer {token}"},
        json={"current_password": "Expired-owner-2026", "new_password": "Expired-owner-9876"},
    )
    assert password_res.status_code == 403
    assert "服务已到期" in password_res.json()["detail"]

    user = await db_session.get(User, company_id)
    assert user is not None
    assert user.real_name == "过期管理员"


@pytest.mark.asyncio
async def test_platform_can_extend_paid_service(client: AsyncClient, db_session: AsyncSession):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "续费正式公司",
            "username": "active-owner@example.com",
            "password": "Active-owner-2026",
            "real_name": "正式管理员",
            "access_status": "正式",
            "service_days": 365,
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])

    new_expiry = (datetime.now(timezone.utc) + timedelta(days=730)).isoformat()
    update_res = await client.put(
        f"/api/v1/platform/companies/{company_id}",
        json={"access_status": "正式", "service_expires_at": new_expiry, "note": "续费两年"},
    )
    assert update_res.status_code == 200
    assert update_res.json()["access"]["status"] == "正式"
    assert update_res.json()["access"]["activated_at"] is not None
    assert update_res.json()["access"]["service_expires_at"].startswith(new_expiry[:10])

    result = await db_session.execute(
        select(CompanyAccess).where(CompanyAccess.owner_user_id == company_id)
    )
    access = result.scalar_one()
    assert access.service_expires_at is not None

    audit_result = await db_session.execute(
        select(AuditLog).where(
            AuditLog.resource_type == "platform_company",
            AuditLog.action == "update",
            AuditLog.resource_id == company_id,
        )
    )
    audit_log = audit_result.scalar_one()
    assert audit_log.summary == "更新客户公司 续费正式公司"
    assert audit_log.detail["changes"]["access_status"] == "正式"
    assert audit_log.detail["changes"]["service_expires_at"].startswith(new_expiry[:10])


@pytest.mark.asyncio
async def test_platform_can_reset_company_admin_password(
    client: AsyncClient,
    db_session: AsyncSession,
):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "重置密码公司",
            "username": "reset-owner@example.com",
            "password": "Reset-owner-2026",
            "real_name": "重置管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "reset-owner@example.com", "password": "Reset-owner-2026"},
    )
    assert login_res.status_code == 200
    old_token = login_res.cookies.get("ev_erp_access_token")
    assert old_token
    client.cookies.clear()

    reset_res = await client.put(
        f"/api/v1/platform/companies/{company_id}/admin-password",
        json={"password": "Reset-owner-9876"},
    )
    assert reset_res.status_code == 204

    old_me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {old_token}"},
    )
    assert old_me_res.status_code == 401

    new_login_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "reset-owner@example.com", "password": "Reset-owner-9876"},
    )
    assert new_login_res.status_code == 200

    audit_result = await db_session.execute(
        select(AuditLog).where(
            AuditLog.resource_type == "platform_company",
            AuditLog.action == "reset_admin_password",
            AuditLog.resource_id == company_id,
        )
    )
    audit_log = audit_result.scalar_one()
    assert audit_log.summary == "重置客户公司管理员密码 重置密码公司"
    assert audit_log.detail["username"] == "reset-owner@example.com"


@pytest.mark.asyncio
async def test_platform_supabase_reset_company_admin_password_updates_auth_user(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "Supabase 重置密码公司",
            "username": "supabase-reset-owner@example.com",
            "password": "Supabase-reset-owner-2026",
            "real_name": "Supabase 重置管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])
    auth_user_id = uuid.uuid4()
    user = await db_session.get(User, company_id)
    assert user is not None
    user.auth_user_id = auth_user_id
    await db_session.flush()

    calls: list[tuple[uuid.UUID, str]] = []
    metadata_calls: list[dict[str, object]] = []

    async def update_user_password(
        self,
        next_auth_user_id: uuid.UUID,
        password: str,
    ) -> SupabaseAuthUser:
        calls.append((next_auth_user_id, password))
        return SupabaseAuthUser(id=next_auth_user_id, email="supabase-reset-owner@example.com")

    async def update_user(self, next_auth_user_id: uuid.UUID, **kwargs) -> SupabaseAuthUser:
        metadata_calls.append({"auth_user_id": next_auth_user_id, **kwargs})
        return SupabaseAuthUser(id=next_auth_user_id, email="supabase-reset-owner@example.com")

    monkeypatch.setattr(settings, "AUTH_PROVIDER", "supabase")
    await enable_supabase_platform_admin_session(db_session, monkeypatch)
    monkeypatch.setattr(SupabaseAuthProvider, "update_user_password", update_user_password)
    monkeypatch.setattr(SupabaseAuthProvider, "update_user", update_user)

    reset_res = await client.put(
        f"/api/v1/platform/companies/{company_id}/admin-password",
        json={"password": "Supabase-reset-owner-9876"},
    )

    assert reset_res.status_code == 204
    assert calls == [(auth_user_id, "Supabase-reset-owner-9876")]
    assert metadata_calls[0]["auth_user_id"] == auth_user_id
    assert metadata_calls[0]["metadata"]["auth_version"] == 1
    await db_session.refresh(user)
    assert user.password_hash is None
    assert user.auth_version == 1


@pytest.mark.asyncio
async def test_platform_supabase_reset_company_admin_password_creates_missing_auth_user(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "Supabase 未迁移公司",
            "username": "supabase-missing-owner@example.com",
            "phone": "13900009009",
            "password": "Supabase-missing-owner-2026",
            "real_name": "Supabase 未迁移管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])
    user = await db_session.get(User, company_id)
    assert user is not None
    assert user.auth_user_id is None

    created_auth_user_id = uuid.uuid4()
    calls: list[dict[str, object]] = []
    metadata_calls: list[dict[str, object]] = []

    async def create_user(self, **kwargs) -> SupabaseAuthUser:
        calls.append(kwargs)
        return SupabaseAuthUser(id=created_auth_user_id, email=str(kwargs["email"]))

    async def update_user(self, next_auth_user_id: uuid.UUID, **kwargs) -> SupabaseAuthUser:
        metadata_calls.append({"auth_user_id": next_auth_user_id, **kwargs})
        return SupabaseAuthUser(id=next_auth_user_id, email="supabase-missing-owner@example.com")

    monkeypatch.setattr(settings, "AUTH_PROVIDER", "supabase")
    await enable_supabase_platform_admin_session(db_session, monkeypatch)
    monkeypatch.setattr(SupabaseAuthProvider, "create_user", create_user)
    monkeypatch.setattr(SupabaseAuthProvider, "update_user", update_user)

    reset_res = await client.put(
        f"/api/v1/platform/companies/{company_id}/admin-password",
        json={"password": "Supabase-missing-owner-9876"},
    )

    assert reset_res.status_code == 204
    assert len(calls) == 1
    assert calls[0]["password"] == "Supabase-missing-owner-9876"
    assert calls[0]["phone"] == "13900009009"
    assert calls[0]["metadata"] == {
        "local_user_id": str(company_id),
        "username": "supabase-missing-owner@example.com",
        "phone": "13900009009",
        "real_name": "Supabase 未迁移管理员",
        "tenant_id": str(company_id),
        "role": "超级管理员",
        "auth_version": 0,
    }
    assert metadata_calls[0]["auth_user_id"] == created_auth_user_id
    assert metadata_calls[0]["metadata"]["auth_version"] == 1
    await db_session.refresh(user)
    assert user.auth_user_id == created_auth_user_id
    assert user.password_hash is None
    assert user.auth_version == 1


@pytest.mark.asyncio
async def test_platform_supabase_reset_company_admin_password_recreates_stale_auth_user(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "Supabase 失效 Auth 公司",
            "username": "supabase-stale-owner@example.com",
            "phone": "13900009010",
            "password": "Supabase-stale-owner-2026",
            "real_name": "Supabase 失效管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])
    stale_auth_user_id = uuid.uuid4()
    user = await db_session.get(User, company_id)
    assert user is not None
    user.auth_user_id = stale_auth_user_id
    user.password_hash = None
    await db_session.flush()

    replacement_auth_user_id = uuid.uuid4()
    update_calls: list[uuid.UUID] = []
    create_calls: list[dict[str, object]] = []
    metadata_calls: list[dict[str, object]] = []

    async def update_user_password(
        self,
        next_auth_user_id: uuid.UUID,
        password: str,
    ) -> SupabaseAuthUser:
        update_calls.append(next_auth_user_id)
        raise AuthProviderError("Supabase Auth rejected the request", status_code=404)

    async def create_user(self, **kwargs) -> SupabaseAuthUser:
        create_calls.append(kwargs)
        return SupabaseAuthUser(id=replacement_auth_user_id, email=str(kwargs["email"]))

    async def update_user(self, next_auth_user_id: uuid.UUID, **kwargs) -> SupabaseAuthUser:
        metadata_calls.append({"auth_user_id": next_auth_user_id, **kwargs})
        return SupabaseAuthUser(id=next_auth_user_id, email="supabase-stale-owner@example.com")

    monkeypatch.setattr(settings, "AUTH_PROVIDER", "supabase")
    await enable_supabase_platform_admin_session(db_session, monkeypatch)
    monkeypatch.setattr(SupabaseAuthProvider, "update_user_password", update_user_password)
    monkeypatch.setattr(SupabaseAuthProvider, "create_user", create_user)
    monkeypatch.setattr(SupabaseAuthProvider, "update_user", update_user)

    reset_res = await client.put(
        f"/api/v1/platform/companies/{company_id}/admin-password",
        json={"password": "Supabase-stale-owner-9876"},
    )

    assert reset_res.status_code == 204
    assert update_calls == [stale_auth_user_id]
    assert len(create_calls) == 1
    assert create_calls[0]["password"] == "Supabase-stale-owner-9876"
    assert create_calls[0]["phone"] == "13900009010"
    assert create_calls[0]["metadata"]["auth_version"] == 0
    assert metadata_calls[0]["auth_user_id"] == replacement_auth_user_id
    assert metadata_calls[0]["metadata"]["auth_version"] == 1
    await db_session.refresh(user)
    assert user.auth_user_id == replacement_auth_user_id
    assert user.password_hash is None
    assert user.auth_version == 1


@pytest.mark.asyncio
async def test_platform_admin_can_manage_company_assistant_key(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(settings, "DASHSCOPE_API_KEY", None)
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "Agent Key 公司",
            "username": "agent-key-owner@example.com",
            "password": "Agent-key-owner-2026",
            "real_name": "Key 管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])
    raw_key = "dummy-platform-company-key-1234"

    default_res = await client.get(f"/api/v1/platform/companies/{company_id}/assistant-key")
    assert default_res.status_code == 200
    assert default_res.json() == default_assistant_key_state()

    update_res = await client.put(
        f"/api/v1/platform/companies/{company_id}/assistant-key",
        json={"assistant_api_key": raw_key},
    )
    assert update_res.status_code == 200
    updated = update_res.json()
    assert updated == default_assistant_key_state(configured=True, preview="***1234")
    assert raw_key not in str(updated)

    item = await db_session.get(CompanySettings, company_id)
    assert item is not None
    assert item.assistant_api_key_cipher != raw_key
    assert is_encrypted_secret_value(item.assistant_api_key_cipher)
    assert decrypt_secret_value(item.assistant_api_key_cipher) == raw_key

    clear_res = await client.put(
        f"/api/v1/platform/companies/{company_id}/assistant-key",
        json={"clear_assistant_api_key": True},
    )
    assert clear_res.status_code == 200
    assert clear_res.json() == default_assistant_key_state()

    audit_result = await db_session.execute(
        select(AuditLog)
        .where(
            AuditLog.resource_type == "platform_company_assistant_key",
            AuditLog.action == "update_assistant_key",
            AuditLog.resource_id == company_id,
        )
        .order_by(AuditLog.created_at.desc())
    )
    audit_logs = audit_result.scalars().all()
    assert len(audit_logs) == 2
    assert raw_key not in str([log.detail for log in audit_logs])
    assert "***1234" not in str([log.detail for log in audit_logs])


@pytest.mark.asyncio
async def test_platform_admin_can_clear_saved_assistant_model_overrides(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    patch_public_assistant_hostname(monkeypatch)
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "模型覆盖公司",
            "username": "model-override-owner@example.com",
            "password": "Model-override-owner-2026",
            "real_name": "模型管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])

    update_res = await client.put(
        f"/api/v1/platform/companies/{company_id}/assistant-key",
        json={
            "assistant_provider": "custom_openai",
            "assistant_base_url": "https://llm.example.com/v1",
            "assistant_model": "tenant-custom-model",
        },
    )
    assert update_res.status_code == 200
    assert update_res.json()["base_url"] == "https://llm.example.com/v1"
    assert update_res.json()["model"] == "tenant-custom-model"

    reset_res = await client.put(
        f"/api/v1/platform/companies/{company_id}/assistant-key",
        json={
            "assistant_provider": "dashscope",
            "assistant_base_url": None,
            "assistant_model": None,
        },
    )
    assert reset_res.status_code == 200
    assert reset_res.json() == default_assistant_key_state()

    item = await db_session.get(CompanySettings, company_id)
    assert item is not None
    assert item.assistant_provider == "dashscope"
    assert item.assistant_base_url is None
    assert item.assistant_model is None


@pytest.mark.asyncio
async def test_platform_assistant_base_url_rejects_internal_hosts(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "内网 Base URL 公司",
            "username": "internal-base-url-owner@example.com",
            "password": "Internal-base-owner-2026",
            "real_name": "内网管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])

    update_res = await client.put(
        f"/api/v1/platform/companies/{company_id}/assistant-key",
        json={
            "assistant_provider": "custom_openai",
            "assistant_base_url": "http://127.0.0.1:11434/v1",
        },
    )

    assert update_res.status_code == 400
    assert "HTTPS 公网地址" in update_res.json()["detail"]


@pytest.mark.asyncio
async def test_platform_assistant_key_test_saved_key_rejects_base_url_override(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    patch_public_assistant_hostname(monkeypatch)
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "Saved Key 防 SSRF 公司",
            "username": "saved-key-ssrf-owner@example.com",
            "password": "Saved-key-ssrf-2026",
            "real_name": "Saved Key 管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])
    update_res = await client.put(
        f"/api/v1/platform/companies/{company_id}/assistant-key",
        json={
            "assistant_api_key": "dummy-saved-ssrf-key-1234",
            "assistant_provider": "custom_openai",
            "assistant_base_url": "https://llm.example.com/v1",
        },
    )
    assert update_res.status_code == 200

    test_res = await client.post(
        f"/api/v1/platform/companies/{company_id}/assistant-key/test",
        json={
            "use_saved_key": True,
            "assistant_base_url": "https://evil.example.com/v1",
        },
    )

    assert test_res.status_code == 400
    assert "不能临时改写 Base URL" in test_res.json()["detail"]


@pytest.mark.asyncio
async def test_platform_assistant_key_ignores_environment_fallback(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(settings, "DASHSCOPE_API_KEY", "dummy-env-should-not-be-used-1234")
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "未配置 Key 公司",
            "username": "no-key-owner@example.com",
            "password": "Env-key-owner-2026",
            "real_name": "未配置 Key 管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])

    res = await client.get(f"/api/v1/platform/companies/{company_id}/assistant-key")

    assert res.status_code == 200
    body = res.json()
    assert body == default_assistant_key_state()
    assert "dummy-env-should-not-be-used-1234" not in str(body)


@pytest.mark.asyncio
async def test_platform_admin_can_test_new_company_assistant_key_without_storing_it(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(settings, "ASSISTANT_MAIN_AGENT_BASE_URL", "https://api.deepseek.com")
    monkeypatch.setattr(settings, "ASSISTANT_MAIN_AGENT_MODEL", "deepseek-v4-flash")
    captured = patch_dashscope_connectivity_client(monkeypatch)
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "测试新 Key 公司",
            "username": "test-new-key-owner@example.com",
            "password": "Test-new-key-owner-2026",
            "real_name": "测试新 Key 管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])
    raw_key = "dummy-new-connectivity-key-1234"

    res = await client.post(
        f"/api/v1/platform/companies/{company_id}/assistant-key/test",
        json={"assistant_api_key": raw_key},
    )

    assert res.status_code == 200
    body = res.json()
    assert body == {"ok": True, "message": "连通性测试通过"}
    assert raw_key not in str(body)
    assert captured[0]["endpoint"] == "https://api.deepseek.com/chat/completions"
    assert captured[0]["headers"]["Authorization"] == f"Bearer {raw_key}"
    assert captured[0]["json"]["model"] == "deepseek-v4-flash"
    item = await db_session.get(CompanySettings, company_id)
    assert item is not None
    assert item.assistant_api_key_cipher is None


@pytest.mark.asyncio
async def test_platform_admin_can_configure_and_test_claude_company_assistant_key(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    captured = patch_dashscope_connectivity_client(monkeypatch)
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "Claude Key 公司",
            "username": "claude-key-owner@example.com",
            "password": "Claude-key-owner-2026",
            "real_name": "Claude 管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])
    raw_key = "dummy-claude-connectivity-key-1234"

    update_res = await client.put(
        f"/api/v1/platform/companies/{company_id}/assistant-key",
        json={
            "assistant_api_key": raw_key,
            "assistant_provider": "claude",
            "assistant_model": "claude-sonnet-4-6",
        },
    )
    assert update_res.status_code == 200
    assert update_res.json() == {
        "configured": True,
        "preview": "***1234",
        "provider": "claude",
        "base_url": "https://api.anthropic.com",
        "model": "claude-sonnet-4-6",
        "source": "company_settings",
    }
    item = await db_session.get(CompanySettings, company_id)
    assert item is not None
    assert item.assistant_provider == "claude"
    assert item.assistant_base_url is None
    assert item.assistant_model == "claude-sonnet-4-6"

    test_res = await client.post(
        f"/api/v1/platform/companies/{company_id}/assistant-key/test",
        json={"use_saved_key": True},
    )

    assert test_res.status_code == 200
    assert test_res.json() == {"ok": True, "message": "连通性测试通过"}
    assert captured[0]["endpoint"] == "https://api.anthropic.com/v1/messages"
    assert captured[0]["headers"]["x-api-key"] == raw_key
    assert captured[0]["headers"]["anthropic-version"] == "2023-06-01"
    assert "Authorization" not in captured[0]["headers"]
    assert captured[0]["json"]["model"] == "claude-sonnet-4-6"


@pytest.mark.asyncio
async def test_platform_admin_can_test_saved_company_assistant_key(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    captured = patch_dashscope_connectivity_client(monkeypatch)
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "测试已保存 Key 公司",
            "username": "test-saved-key-owner@example.com",
            "password": "Test-saved-key-owner-2026",
            "real_name": "测试已保存 Key 管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = create_res.json()["id"]
    raw_key = "dummy-saved-connectivity-key-1234"
    update_res = await client.put(
        f"/api/v1/platform/companies/{company_id}/assistant-key",
        json={"assistant_api_key": raw_key},
    )
    assert update_res.status_code == 200

    res = await client.post(
        f"/api/v1/platform/companies/{company_id}/assistant-key/test",
        json={"use_saved_key": True},
    )

    assert res.status_code == 200
    assert res.json() == {"ok": True, "message": "连通性测试通过"}
    assert captured[0]["headers"]["Authorization"] == f"Bearer {raw_key}"
    assert captured[0]["json"]["enable_thinking"] is False


@pytest.mark.asyncio
async def test_platform_admin_assistant_key_connectivity_handles_invalid_key(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    patch_dashscope_connectivity_client(monkeypatch, status_code=401)
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "测试无效 Key 公司",
            "username": "invalid-key-owner@example.com",
            "password": "Invalid-key-owner-2026",
            "real_name": "测试无效 Key 管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = create_res.json()["id"]
    raw_key = "dummy-invalid-connectivity-key-1234"

    res = await client.post(
        f"/api/v1/platform/companies/{company_id}/assistant-key/test",
        json={"assistant_api_key": raw_key},
    )

    assert res.status_code == 200
    body = res.json()
    assert body == {"ok": False, "message": "Key 无效或没有权限"}
    assert raw_key not in str(body)


@pytest.mark.asyncio
async def test_platform_admin_assistant_key_connectivity_reports_upstream_error_safely(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    raw_key = "dummy-invalid-connectivity-key-1234"
    patch_dashscope_connectivity_client(
        monkeypatch,
        status_code=401,
        response_json={
            "code": "InvalidApiKey",
            "message": f"Incorrect API key provided: {raw_key}",
            "request_id": "req-connectivity-test",
        },
    )
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "测试上游错误公司",
            "username": "invalid-key-detail-owner@example.com",
            "password": "Invalid-key-detail-owner-2026",
            "real_name": "测试上游错误管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = create_res.json()["id"]

    res = await client.post(
        f"/api/v1/platform/companies/{company_id}/assistant-key/test",
        json={"assistant_api_key": raw_key},
    )

    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is False
    assert "Key 无效或没有权限" in body["message"]
    assert "dashscope 返回 401" in body["message"]
    assert "InvalidApiKey" in body["message"]
    assert "req-connectivity-test" in body["message"]
    assert raw_key not in str(body)


@pytest.mark.asyncio
async def test_non_platform_admin_cannot_manage_company_assistant_key(
    client: AsyncClient,
):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "Key 权限公司",
            "username": "forbidden-key-owner@example.com",
            "password": "Forbidden-key-owner-2026",
            "real_name": "Key 权限管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = create_res.json()["id"]

    create_user_res = await client.post(
        "/api/v1/users",
        json={
            "username": "normal_key_admin",
            "password": "Normal-key-2026",
            "real_name": "普通 Key 管理员",
            "role": "超级管理员",
            "status": "启用",
        },
    )
    assert create_user_res.status_code == 201
    normal_admin = create_user_res.json()
    headers = {"Authorization": f"Bearer {create_access_token(normal_admin['id'])}"}

    res = await client.put(
        f"/api/v1/platform/companies/{company_id}/assistant-key",
        headers=headers,
        json={"assistant_api_key": "dummy-forbidden-key-1234"},
    )

    assert res.status_code == 403
    assert "平台管理员" in res.json()["detail"]

    test_res = await client.post(
        f"/api/v1/platform/companies/{company_id}/assistant-key/test",
        headers=headers,
        json={"assistant_api_key": "dummy-forbidden-key-1234"},
    )

    assert test_res.status_code == 403
    assert "平台管理员" in test_res.json()["detail"]


@pytest.mark.asyncio
async def test_platform_audit_logs_only_return_platform_resources(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "平台审计公司",
            "username": "platform-audit-owner@example.com",
            "password": "Platform-audit-owner-2026",
            "real_name": "平台审计管理员",
            "access_status": "正式",
        },
    )
    assert create_res.status_code == 201
    company_id = create_res.json()["id"]
    update_res = await client.put(
        f"/api/v1/platform/companies/{company_id}/assistant-key",
        json={"assistant_api_key": "dummy-platform-audit-key-1234"},
    )
    assert update_res.status_code == 200
    settings_res = await client.put(
        "/api/v1/company-settings",
        json={
            "default_stock_warning": 3,
            "finance_income_categories": ["门店收款"],
            "finance_expense_categories": ["进货付款"],
            "finance_payment_methods": ["微信"],
        },
    )
    assert settings_res.status_code == 200

    res = await client.get("/api/v1/platform/audit-logs")

    assert res.status_code == 200
    resource_types = {item["resource_type"] for item in res.json()["items"]}
    assert "platform_company" in resource_types
    assert "platform_company_assistant_key" in resource_types
    assert "company_settings" not in resource_types
