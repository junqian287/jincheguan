import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.application.auth_providers import SupabaseAuthProvider, SupabaseAuthUser
from app.modules.identity.domain.user import User
from app.shared.config.settings import settings
from app.shared.security.security import create_access_token, decode_access_token
from app.shared.security.permissions import get_permissions_for_role
from tests.helpers import with_color_group


DEFAULT_ADMIN_ID = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")


async def _enable_supabase_admin_session(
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
        assert payload["ver"] == 0
        return SupabaseAuthUser(id=admin_auth_user_id, email="admin@example.com")

    monkeypatch.setattr(SupabaseAuthProvider, "get_user_for_access_token", get_user_for_access_token)
    return admin_auth_user_id


@pytest.mark.asyncio
async def test_admin_can_create_update_and_reset_user(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "staff01",
            "password": "Staff01-pass-2024",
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
        json={"password": "Staff01-reset-2024"},
    )
    assert reset_res.status_code == 204


@pytest.mark.asyncio
async def test_supabase_create_user_keeps_employee_in_current_tenant(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    auth_user_id = uuid.uuid4()

    async def create_user(self, **kwargs) -> SupabaseAuthUser:
        assert kwargs["password"] == "Supabase-staff-2024"
        assert kwargs["metadata"]["tenant_id"] == "4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100"
        assert kwargs["metadata"]["role"] == "店长"
        assert kwargs["metadata"]["auth_version"] == 0
        return SupabaseAuthUser(id=auth_user_id, email=kwargs["email"])

    monkeypatch.setattr(settings, "AUTH_PROVIDER", "supabase")
    await _enable_supabase_admin_session(db_session, monkeypatch)
    monkeypatch.setattr(SupabaseAuthProvider, "create_user", create_user)

    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "supabase_staff",
            "password": "Supabase-staff-2024",
            "real_name": "Supabase 员工",
            "role": "店长",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["tenant_id"] == "4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100"

    result = await db_session.execute(select(User).where(User.username == "supabase_staff"))
    created_user = result.scalar_one()
    assert created_user.auth_user_id == auth_user_id
    assert created_user.password_hash is None


@pytest.mark.asyncio
async def test_supabase_reset_password_updates_auth_user(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    auth_user_id = uuid.uuid4()
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "supabase_reset_user",
            "password": "Supabase-reset-2024",
            "real_name": "Supabase 重置",
            "role": "店长",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user_id = create_res.json()["id"]
    result = await db_session.execute(select(User).where(User.id == uuid.UUID(user_id)))
    user = result.scalar_one()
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
        return SupabaseAuthUser(id=next_auth_user_id, email="reset@example.com")

    async def update_user(self, next_auth_user_id: uuid.UUID, **kwargs) -> SupabaseAuthUser:
        metadata_calls.append({"auth_user_id": next_auth_user_id, **kwargs})
        return SupabaseAuthUser(id=next_auth_user_id, email="reset@example.com")

    monkeypatch.setattr(settings, "AUTH_PROVIDER", "supabase")
    await _enable_supabase_admin_session(db_session, monkeypatch)
    monkeypatch.setattr(SupabaseAuthProvider, "update_user_password", update_user_password)
    monkeypatch.setattr(SupabaseAuthProvider, "update_user", update_user)

    reset_res = await client.put(
        f"/api/v1/users/{user_id}/reset-password",
        json={"password": "Supabase-reset-9876"},
    )
    assert reset_res.status_code == 204
    assert calls == [(auth_user_id, "Supabase-reset-9876")]
    assert metadata_calls[0]["auth_user_id"] == auth_user_id
    assert metadata_calls[0]["metadata"]["auth_version"] == 1


@pytest.mark.asyncio
async def test_supabase_update_user_syncs_phone_and_metadata(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "supabase_update_user",
            "password": "Supabase-update-2024",
            "real_name": "Supabase 更新",
            "role": "店长",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user_id = uuid.UUID(create_res.json()["id"])
    auth_user_id = uuid.uuid4()
    result = await db_session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one()
    user.auth_user_id = auth_user_id
    await db_session.flush()

    calls: list[dict[str, object]] = []

    async def update_user(self, next_auth_user_id: uuid.UUID, **kwargs) -> SupabaseAuthUser:
        calls.append({"auth_user_id": next_auth_user_id, **kwargs})
        return SupabaseAuthUser(id=next_auth_user_id, phone=kwargs.get("phone"))

    monkeypatch.setattr(settings, "AUTH_PROVIDER", "supabase")
    await _enable_supabase_admin_session(db_session, monkeypatch)
    monkeypatch.setattr(SupabaseAuthProvider, "update_user", update_user)

    update_res = await client.put(
        f"/api/v1/users/{user_id}",
        json={"real_name": "Supabase 更新A", "phone": "13900002001", "role": "销售"},
    )
    assert update_res.status_code == 200
    assert calls == [
        {
            "auth_user_id": auth_user_id,
            "phone": "13900002001",
            "metadata": {
                "local_user_id": str(user_id),
                "username": "supabase_update_user",
                "phone": "13900002001",
                "real_name": "Supabase 更新A",
                "tenant_id": str(DEFAULT_ADMIN_ID),
                "role": "销售",
                "auth_version": 0,
            },
        }
    ]


@pytest.mark.asyncio
async def test_create_user_can_override_role_permissions(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "custom_perm_user",
            "password": "Custom-perm-2024",
            "real_name": "自定义权限",
            "role": "销售",
            "permissions": ["finance.manage"],
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user = create_res.json()
    assert user["permissions"] == ["finance.manage"]

    headers = {"Authorization": f"Bearer {create_access_token(user['id'])}"}
    finance_res = await client.get("/api/v1/financial-records", headers=headers)
    assert finance_res.status_code == 200

    sales_res = await client.get("/api/v1/stock-out-orders", headers=headers)
    assert sales_res.status_code == 403
    assert "没有权限" in sales_res.json()["detail"]


@pytest.mark.asyncio
async def test_user_manager_cannot_grant_permissions_they_do_not_have(client: AsyncClient):
    manager_res = await client.post(
        "/api/v1/users",
        json={
            "username": "limited_user_manager",
            "password": "Limited-manager-2024",
            "real_name": "有限账号管理员",
            "role": "店长",
            "permissions": ["users.manage"],
            "status": "启用",
        },
    )
    assert manager_res.status_code == 201
    manager = manager_res.json()
    headers = {"Authorization": f"Bearer {create_access_token(manager['id'])}"}

    grant_res = await client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "username": "over_granted_finance",
            "password": "Over-granted-2024",
            "real_name": "越权财务",
            "role": "销售",
            "permissions": ["finance.manage"],
            "status": "启用",
        },
    )

    assert grant_res.status_code == 400
    assert "不能分配当前账号不具备的权限" in grant_res.json()["detail"]


@pytest.mark.asyncio
async def test_role_permissions_are_used_as_presets(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "preset_perm_user",
            "password": "Preset-perm-2024",
            "real_name": "预设权限",
            "role": "销售",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user = create_res.json()
    assert user["permissions"] == get_permissions_for_role("销售")

    update_res = await client.put(
        f"/api/v1/users/{user['id']}",
        json={"role": "财务"},
    )
    assert update_res.status_code == 200
    assert update_res.json()["permissions"] == get_permissions_for_role("财务")


@pytest.mark.asyncio
async def test_super_admin_always_has_all_permissions(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "fixed_super_admin",
            "password": "Fixed-super-2024",
            "real_name": "固定超管",
            "role": "超级管理员",
            "permissions": ["sales.manage"],
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    user = create_res.json()
    assert user["permissions"] == get_permissions_for_role("超级管理员")


@pytest.mark.asyncio
async def test_user_list_supports_search_and_pagination(client: AsyncClient):
    for suffix in ("a", "b", "c"):
        create_res = await client.post(
            "/api/v1/users",
            json={
                "username": f"pageuser_{suffix}",
                "password": "Pageuser-pass-2024",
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
            "password": "Shared-staff-2024",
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
            "password": "Dup-user-pass-2024",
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
            "password": "Dup-user-pass-2024",
            "real_name": "重复账号B",
            "phone": "13800002222",
            "role": "店长",
            "status": "启用",
        },
    )
    assert duplicate_username_res.status_code == 400
    # 不暴露具体冲突字段，避免账号枚举侧信道
    assert duplicate_username_res.json()["detail"] == "账号信息无法使用，请更换后重试"

    duplicate_phone_res = await client.post(
        "/api/v1/users",
        json={
            "username": "dup_user_phone",
            "password": "Dup-user-pass-2024",
            "real_name": "重复账号C",
            "phone": "13800001111",
            "role": "店长",
            "status": "启用",
        },
    )
    assert duplicate_phone_res.status_code == 400
    assert duplicate_phone_res.json()["detail"] == "账号信息无法使用，请更换后重试"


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


@pytest.mark.asyncio
async def test_current_user_cannot_remove_own_user_management_permission(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "second_admin",
            "password": "Second-admin-2024",
            "real_name": "第二管理员",
            "role": "超级管理员",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    me_res = await client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    current_user = me_res.json()

    remove_permission_res = await client.put(
        f"/api/v1/users/{current_user['id']}",
        json={"role": "店长", "permissions": ["sales.manage"]},
    )
    assert remove_permission_res.status_code == 400
    assert "账号管理权限" in remove_permission_res.json()["detail"]

    disable_self_res = await client.put(
        f"/api/v1/users/{current_user['id']}",
        json={"status": "停用"},
    )
    assert disable_self_res.status_code == 400
    assert "不能停用当前登录账号" in disable_self_res.json()["detail"]
