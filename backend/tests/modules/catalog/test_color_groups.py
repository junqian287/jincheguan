import pytest
from httpx import AsyncClient

from tests.helpers import create_brand, create_vehicle_type


@pytest.mark.asyncio
async def test_color_group_requires_active_brand(client: AsyncClient):
    missing_brand_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "未建颜色品牌", "name": "颜色组", "colors": ["白色"]},
    )
    assert missing_brand_res.status_code == 400
    assert "品牌不存在" in missing_brand_res.json()["detail"]

    brand_res = await client.post("/api/v1/brands", json={"name": "停用颜色品牌"})
    assert brand_res.status_code == 201
    disabled_res = await client.put(
        f"/api/v1/brands/{brand_res.json()['id']}",
        json={"status": "停用"},
    )
    assert disabled_res.status_code == 200

    disabled_brand_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "停用颜色品牌", "name": "颜色组", "colors": ["白色"]},
    )
    assert disabled_brand_res.status_code == 400
    assert "品牌已停用" in disabled_brand_res.json()["detail"]


@pytest.mark.asyncio
async def test_color_group_crud_and_validation(client: AsyncClient):
    await create_brand(client, "金彭")
    await create_brand(client, "宗申")

    create_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "休闲车颜色组", "colors": ["白色", "冰川蓝"]},
    )
    assert create_res.status_code == 201
    group = create_res.json()
    assert group["brand"] == "金彭"
    assert group["name"] == "休闲车颜色组"
    assert group["colors"] == ["白色", "冰川蓝"]

    empty_colors_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "空颜色组", "colors": []},
    )
    assert empty_colors_res.status_code == 201
    assert empty_colors_res.json()["colors"] == []

    dual_tone_res = await client.post(
        "/api/v1/color-groups",
        json={
            "brand": "金彭",
            "name": "套色颜色组",
            "colors": ["冰沙绿/奶白", "普通款/豪华版"],
        },
    )
    assert dual_tone_res.status_code == 201
    assert dual_tone_res.json()["colors"] == ["冰沙绿/奶白", "普通款/豪华版"]

    full_width_slash_res = await client.post(
        "/api/v1/color-groups",
        json={
            "brand": "金彭",
            "name": "全角套色颜色组",
            "colors": ["冰沙绿／奶白", "冰沙绿 / 中国红"],
        },
    )
    assert full_width_slash_res.status_code == 201
    assert full_width_slash_res.json()["colors"] == ["冰沙绿/奶白", "冰沙绿/中国红"]

    duplicate_dual_tone_res = await client.post(
        "/api/v1/color-groups",
        json={
            "brand": "金彭",
            "name": "重复套色颜色组",
            "colors": ["冰沙绿/奶白", "冰沙绿／奶白"],
        },
    )
    assert duplicate_dual_tone_res.status_code == 400
    assert "颜色重复" in duplicate_dual_tone_res.json()["detail"]

    malformed_dual_tone_cases = ["冰沙绿/", "/奶白", "冰沙绿//奶白"]
    for index, color in enumerate(malformed_dual_tone_cases):
        malformed_res = await client.post(
            "/api/v1/color-groups",
            json={
                "brand": "金彭",
                "name": f"非法套色颜色组{index}",
                "colors": [color],
            },
        )
        assert malformed_res.status_code == 400
        assert "不是有效的颜色名称" in malformed_res.json()["detail"]

    duplicate_name_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "休闲车颜色组", "colors": ["灰色"]},
    )
    assert duplicate_name_res.status_code == 400
    assert "已存在" in duplicate_name_res.json()["detail"]

    same_name_other_brand_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "宗申", "name": "休闲车颜色组", "colors": ["灰色"]},
    )
    assert same_name_other_brand_res.status_code == 201

    empty_brand_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": " ", "name": "空品牌颜色组", "colors": ["灰色"]},
    )
    assert empty_brand_res.status_code == 400
    assert "请填写品牌" in empty_brand_res.json()["detail"]

    brand_filter_res = await client.get("/api/v1/color-groups", params={"brand": "金彭"})
    assert brand_filter_res.status_code == 200
    assert {item["brand"] for item in brand_filter_res.json()} == {"金彭"}

    duplicate_color_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "重复颜色组", "colors": ["白色", " 白色 "]},
    )
    assert duplicate_color_res.status_code == 400
    assert "颜色重复" in duplicate_color_res.json()["detail"]

    invalid_color_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "无效颜色组", "colors": ["普通款"]},
    )
    assert invalid_color_res.status_code == 400
    assert "不是有效的颜色名称" in invalid_color_res.json()["detail"]

    too_long_color_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "超长颜色组", "colors": [f"{'白' * 51}色"]},
    )
    assert too_long_color_res.status_code == 400
    assert "不能超过 50 个字符" in too_long_color_res.json()["detail"]

    update_res = await client.put(
        f"/api/v1/color-groups/{group['id']}",
        json={"brand": "金彭", "name": "休闲车颜色组", "colors": ["白色", "冰川蓝", "星空灰"]},
    )
    assert update_res.status_code == 200
    assert update_res.json()["colors"] == ["白色", "冰川蓝", "星空灰"]

    delete_res = await client.delete(f"/api/v1/color-groups/{group['id']}")
    assert delete_res.status_code == 204


@pytest.mark.asyncio
async def test_vehicle_colors_must_come_from_selected_group(client: AsyncClient):
    await create_brand(client, "金彭")
    await create_brand(client, "宗申")
    await create_vehicle_type(client, "三开")

    group_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "三开颜色组", "colors": ["白色", "冰川蓝"]},
    )
    assert group_res.status_code == 201
    group = group_res.json()

    other_brand_group_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "宗申", "name": "宗申三开颜色组", "colors": ["白色", "冰川蓝"]},
    )
    assert other_brand_group_res.status_code == 201
    other_brand_group = other_brand_group_res.json()

    missing_group_res = await client.post(
        "/api/v1/vehicles",
        json={
            "brand": "金彭",
            "model_name": "未选组车型",
            "vehicle_category": "三轮车",
            "vehicle_type": "三开",
            "battery_spec": "60V20Ah",
            "skus": [{"color": "白色"}],
        },
    )
    assert missing_group_res.status_code == 400
    assert "请选择颜色组" in missing_group_res.json()["detail"]

    invalid_color_res = await client.post(
        "/api/v1/vehicles",
        json={
            "brand": "金彭",
            "model_name": "越界颜色车型",
            "color_group_id": group["id"],
            "vehicle_category": "三轮车",
            "vehicle_type": "三开",
            "battery_spec": "60V20Ah",
            "skus": [{"color": "红色"}],
        },
    )
    assert invalid_color_res.status_code == 400
    assert "颜色不属于所选颜色组" in invalid_color_res.json()["detail"]

    wrong_brand_group_res = await client.post(
        "/api/v1/vehicles",
        json={
            "brand": "金彭",
            "model_name": "错品牌颜色组车型",
            "color_group_id": other_brand_group["id"],
            "vehicle_category": "三轮车",
            "vehicle_type": "三开",
            "battery_spec": "60V20Ah",
            "skus": [{"color": "白色"}],
        },
    )
    assert wrong_brand_group_res.status_code == 400
    assert "颜色组不属于当前品牌" in wrong_brand_group_res.json()["detail"]

    vehicle_res = await client.post(
        "/api/v1/vehicles",
        json={
            "brand": "金彭",
            "model_name": "颜色组车型",
            "color_group_id": group["id"],
            "vehicle_category": "三轮车",
            "vehicle_type": "三开",
            "battery_spec": "60V20Ah",
            "skus": [{"color": "白色"}],
        },
    )
    assert vehicle_res.status_code == 201
    vehicle = vehicle_res.json()
    assert vehicle["color_group_id"] == group["id"]
    assert [sku["color"] for sku in vehicle["skus"]] == ["白色"]

    update_group_res = await client.put(
        f"/api/v1/color-groups/{group['id']}",
        json={"brand": "金彭", "name": "三开颜色组", "colors": ["白色", "冰川蓝", "星空灰"]},
    )
    assert update_group_res.status_code == 200

    vehicle_after_res = await client.get(f"/api/v1/vehicles/{vehicle['id']}")
    assert vehicle_after_res.status_code == 200
    vehicle_after = vehicle_after_res.json()
    assert vehicle_after["color_group_id"] == group["id"]
    assert [sku["color"] for sku in vehicle_after["skus"]] == ["白色"]

    remove_color_res = await client.put(
        f"/api/v1/color-groups/{group['id']}",
        json={"brand": "金彭", "name": "三开颜色组", "colors": ["冰川蓝", "星空灰"]},
    )
    assert remove_color_res.status_code == 200

    vehicle_after_remove_res = await client.get(f"/api/v1/vehicles/{vehicle['id']}")
    assert vehicle_after_remove_res.status_code == 200
    assert [sku["color"] for sku in vehicle_after_remove_res.json()["skus"]] == ["白色"]

    delete_used_group_res = await client.delete(f"/api/v1/color-groups/{group['id']}")
    assert delete_used_group_res.status_code == 400
    assert "已被车型使用" in delete_used_group_res.json()["detail"]

    change_used_group_brand_res = await client.put(
        f"/api/v1/color-groups/{group['id']}",
        json={"brand": "宗申", "name": "三开颜色组", "colors": ["冰川蓝", "星空灰"]},
    )
    assert change_used_group_brand_res.status_code == 400
    assert "不能修改品牌" in change_used_group_brand_res.json()["detail"]


@pytest.mark.asyncio
async def test_vehicle_sku_accepts_normalized_dual_tone_color(client: AsyncClient):
    await create_brand(client, "金彭")
    await create_vehicle_type(client, "三开")

    group_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "套色车颜色组", "colors": ["冰沙绿/奶白"]},
    )
    assert group_res.status_code == 201
    group = group_res.json()

    vehicle_res = await client.post(
        "/api/v1/vehicles",
        json={
            "product_type": "整车",
            "brand": "金彭",
            "model_name": "套色测试车",
            "vehicle_category": "三轮车",
            "vehicle_type": "三开",
            "color_group_id": group["id"],
            "skus": [{"color": "冰沙绿／奶白"}],
        },
    )
    assert vehicle_res.status_code == 201
    assert vehicle_res.json()["skus"][0]["color"] == "冰沙绿/奶白"


@pytest.mark.asyncio
async def test_vehicle_color_group_change_revalidates_existing_skus(client: AsyncClient):
    await create_brand(client, "金彭")
    await create_vehicle_type(client, "三开")

    group_a_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "原颜色组", "colors": ["白色", "冰川蓝"]},
    )
    assert group_a_res.status_code == 201
    group_a = group_a_res.json()

    group_b_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "新颜色组", "colors": ["星空灰", "红色"]},
    )
    assert group_b_res.status_code == 201
    group_b = group_b_res.json()

    vehicle_res = await client.post(
        "/api/v1/vehicles",
        json={
            "brand": "金彭",
            "model_name": "换组车型",
            "color_group_id": group_a["id"],
            "vehicle_category": "三轮车",
            "vehicle_type": "三开",
            "battery_spec": "60V20Ah",
            "skus": [{"color": "白色"}],
        },
    )
    assert vehicle_res.status_code == 201
    vehicle = vehicle_res.json()

    invalid_group_only_res = await client.put(
        f"/api/v1/vehicles/{vehicle['id']}",
        json={"color_group_id": group_b["id"]},
    )
    assert invalid_group_only_res.status_code == 400
    assert "不属于新颜色组" in invalid_group_only_res.json()["detail"]

    invalid_with_skus_res = await client.put(
        f"/api/v1/vehicles/{vehicle['id']}",
        json={"color_group_id": group_b["id"], "skus": [{"color": "白色"}]},
    )
    assert invalid_with_skus_res.status_code == 400
    assert "颜色不属于所选颜色组" in invalid_with_skus_res.json()["detail"]

    valid_change_res = await client.put(
        f"/api/v1/vehicles/{vehicle['id']}",
        json={"color_group_id": group_b["id"], "skus": [{"color": "星空灰"}]},
    )
    assert valid_change_res.status_code == 200
    assert valid_change_res.json()["color_group_id"] == group_b["id"]
    assert [sku["color"] for sku in valid_change_res.json()["skus"]] == ["星空灰"]


@pytest.mark.asyncio
async def test_color_groups_are_isolated_by_company_scope(client: AsyncClient):
    await create_brand(client, "金彭")

    group_res = await client.post(
        "/api/v1/color-groups",
        json={"brand": "金彭", "name": "公司A颜色组", "colors": ["白色"]},
    )
    assert group_res.status_code == 201

    create_company_res = await client.post(
        "/api/v1/platform/companies",
        json={
            "username": "color_group_company",
            "company_name": "颜色组隔离公司",
            "real_name": "颜色组测试管理员",
            "password": "Color-group-2026",
            "access_status": "正式",
            "service_days": 365,
        },
    )
    assert create_company_res.status_code == 201
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"username": "color_group_company", "password": "Color-group-2026"},
    )
    assert login_res.status_code == 200
    login = login_res.json()

    assert "access_token" not in login
    client.headers.pop("Authorization", None)
    isolated_res = await client.get("/api/v1/color-groups")
    assert isolated_res.status_code == 200
    assert isolated_res.json() == []
