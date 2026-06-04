import pytest
from httpx import AsyncClient
from sqlalchemy import delete

from app.modules.admin.domain.navigation import NavigationItemOrder
from app.shared.security.security import create_access_token


@pytest.mark.asyncio
async def test_list_and_update_navigation_items(client: AsyncClient):
    list_res = await client.get("/api/v1/navigation-items")
    assert list_res.status_code == 200
    items = list_res.json()
    assert len(items) >= 3
    assert items[0]["key"] == "assistant"
    assert "assistant" in {item["key"] for item in items}
    assert "vehicle-status" in {item["key"] for item in items}
    assert "profit" in {item["key"] for item in items}

    reordered = list(reversed(items))
    update_res = await client.put(
        "/api/v1/navigation-items",
        json=[{"key": item["key"], "sort_order": index} for index, item in enumerate(reordered)],
    )
    assert update_res.status_code == 200

    verify_res = await client.get("/api/v1/navigation-items")
    assert verify_res.status_code == 200
    verify_items = verify_res.json()
    assert verify_items[0]["key"] == reordered[0]["key"]
    assert {item["key"] for item in verify_items} == {item["key"] for item in items}


@pytest.mark.asyncio
async def test_new_navigation_item_is_appended_to_existing_custom_order(client: AsyncClient, db_session):
    list_res = await client.get("/api/v1/navigation-items")
    assert list_res.status_code == 200
    items = list_res.json()
    reordered = list(reversed(items))
    update_res = await client.put(
        "/api/v1/navigation-items",
        json=[{"key": item["key"], "sort_order": index} for index, item in enumerate(reordered)],
    )
    assert update_res.status_code == 200

    await db_session.execute(
        delete(NavigationItemOrder).where(NavigationItemOrder.key == "vehicle-status")
    )
    await db_session.commit()

    verify_res = await client.get("/api/v1/navigation-items")
    assert verify_res.status_code == 200
    verify_items = verify_res.json()
    existing_keys = [item["key"] for item in reordered if item["key"] != "vehicle-status"]
    assert [item["key"] for item in verify_items[:-1]] == existing_keys
    assert verify_items[-1]["key"] == "vehicle-status"


@pytest.mark.asyncio
async def test_navigation_items_are_isolated_per_user(client: AsyncClient):
    items_res = await client.get("/api/v1/navigation-items")
    assert items_res.status_code == 200
    items = items_res.json()

    reordered = list(reversed(items))
    update_res = await client.put(
        "/api/v1/navigation-items",
        json=[{"key": item["key"], "sort_order": index} for index, item in enumerate(reordered)],
    )
    assert update_res.status_code == 200

    create_user_res = await client.post(
        "/api/v1/users",
        json={
            "username": "nav_user",
            "real_name": "导航测试用户",
            "password": "test123456",
            "role": "销售",
            "status": "启用",
        },
    )
    assert create_user_res.status_code == 201
    created_user = create_user_res.json()

    client.headers["Authorization"] = f"Bearer {create_access_token(created_user['id'])}"
    isolated_res = await client.get("/api/v1/navigation-items")
    assert isolated_res.status_code == 200
    isolated_items = isolated_res.json()

    assert isolated_items[0]["key"] == "assistant"
    assert isolated_items[0]["key"] != reordered[0]["key"]
