import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_admin_can_create_update_and_reset_user(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/users",
        json={
            "username": "staff01",
            "password": "123456",
            "real_name": "普通用户",
            "role": "用户",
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
