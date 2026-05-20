import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.domain.company_access import CompanyAccess
from app.modules.audit.domain.audit_log import AuditLog
from app.modules.identity.domain.user import User
from app.shared.security.security import create_access_token


@pytest.mark.asyncio
async def test_platform_admin_can_open_trial_company(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "平台开户测试公司",
            "username": "platform-owner@example.com",
            "phone": "13900009001",
            "password": "Platform-owner-2026",
            "real_name": "平台开户管理员",
            "access_status": "试用",
            "trial_days": 14,
        },
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["company_name"] == "平台开户测试公司"
    assert body["access"]["status"] == "试用"
    assert body["access"]["trial_ends_at"] is not None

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
    assert user["company_access"]["status"] == "试用"


@pytest.mark.asyncio
async def test_platform_company_defaults_login_account_to_company_name(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "默认账号电动车行",
            "phone": "13900009002",
            "password": "Default-owner-2026",
            "real_name": "默认账号管理员",
            "access_status": "试用",
            "trial_days": 14,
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
            "access_status": "试用",
            "trial_days": 7,
        },
    )
    assert res.status_code == 400
    assert "平台管理员" in res.json()["detail"]

    list_res = await client.get(
        "/api/v1/platform/companies",
        headers={"Authorization": f"Bearer {create_access_token(normal_admin['id'])}"},
    )
    assert list_res.status_code == 400
    assert "平台管理员" in list_res.json()["detail"]


@pytest.mark.asyncio
async def test_expired_trial_blocks_business_api_but_allows_me(
    client: AsyncClient,
    db_session: AsyncSession,
):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "过期试用公司",
            "username": "expired-owner@example.com",
            "password": "Expired-owner-2026",
            "real_name": "过期管理员",
            "access_status": "试用",
            "trial_days": 1,
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])

    result = await db_session.execute(
        select(CompanyAccess).where(CompanyAccess.owner_user_id == company_id)
    )
    access = result.scalar_one()
    access.trial_ends_at = datetime.now(timezone.utc) - timedelta(days=1)
    await db_session.flush()

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "expired-owner@example.com", "password": "Expired-owner-2026"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    me_res = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200

    business_res = await client.get("/api/v1/vehicles", headers={"Authorization": f"Bearer {token}"})
    assert business_res.status_code == 403
    assert "试用已结束" in business_res.json()["detail"]


@pytest.mark.asyncio
async def test_platform_can_convert_trial_to_active(client: AsyncClient, db_session: AsyncSession):
    create_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "company_name": "转正式公司",
            "username": "active-owner@example.com",
            "password": "Active-owner-2026",
            "real_name": "正式管理员",
            "access_status": "试用",
            "trial_days": 7,
        },
    )
    assert create_res.status_code == 201
    company_id = uuid.UUID(create_res.json()["id"])

    update_res = await client.put(
        f"/api/v1/platform/companies/{company_id}",
        json={"access_status": "正式", "note": "已线下付款"},
    )
    assert update_res.status_code == 200
    assert update_res.json()["access"]["status"] == "正式"
    assert update_res.json()["access"]["activated_at"] is not None

    result = await db_session.execute(select(User).where(User.id == company_id))
    user = result.scalar_one()
    assert user.trial_ends_at is not None

    audit_result = await db_session.execute(
        select(AuditLog).where(
            AuditLog.resource_type == "platform_company",
            AuditLog.action == "update",
            AuditLog.resource_id == company_id,
        )
    )
    audit_log = audit_result.scalar_one()
    assert audit_log.summary == "更新客户公司 转正式公司"
    assert audit_log.detail["changes"]["access_status"] == "正式"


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
    old_token = login_res.json()["access_token"]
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
