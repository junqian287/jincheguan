import pytest
from httpx import AsyncClient
from app.shared.security.security import create_access_token


@pytest.mark.asyncio
async def test_create_counterparty_and_reject_duplicate_name(client: AsyncClient):
    payload = {
        "subject_type": "企业",
        "name": "华东经销商A",
        "roles": ["客户", "经销商"],
        "contact_name": "王五",
        "phone": "13800000000",
        "status": "启用",
    }
    create_res = await client.post("/api/v1/counterparties", json=payload)
    assert create_res.status_code == 201
    assert create_res.json()["roles"] == ["客户", "经销商"]

    duplicate_res = await client.post(
        "/api/v1/counterparties",
        json={**payload, "name": " 华东经销商A "},
    )
    assert duplicate_res.status_code == 400
    assert "名称重复" in duplicate_res.json()["detail"]


@pytest.mark.asyncio
async def test_create_counterparty_inspection_roles(client: AsyncClient):
    res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "企业",
            "name": "测试检测场",
            "roles": ["检测场"],
            "status": "启用",
        },
    )
    assert res.status_code == 201
    assert "检测场" in res.json()["roles"]

    res2 = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "测试代办",
            "roles": ["检测人"],
            "phone": "13900009999",
            "status": "启用",
        },
    )
    assert res2.status_code == 201
    assert "检测人" in res2.json()["roles"]


@pytest.mark.asyncio
async def test_create_individual_counterparty(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三",
            "roles": ["客户"],
            "phone": "13900000000",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["subject_type"] == "个人"
    assert body["name"] == "张三"
    assert body["contact_name"] is None


@pytest.mark.asyncio
async def test_update_counterparty_returns_refreshed_timestamps(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "企业",
            "name": "待更新供应商",
            "roles": ["供应商"],
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    update_res = await client.put(
        f"/api/v1/counterparties/{create_res.json()['id']}",
        json={"name": "已更新供应商", "roles": ["供应商", "客户"], "status": "停用"},
    )
    assert update_res.status_code == 200
    body = update_res.json()
    assert body["name"] == "已更新供应商"
    assert body["roles"] == ["供应商", "客户"]
    assert body["status"] == "停用"
    assert body["updated_at"]


@pytest.mark.asyncio
async def test_update_counterparty_accepts_partial_payload_and_masked_id_card(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "局部更新客户",
            "roles": ["客户"],
            "phone": "13900001234",
            "id_card_number": "11010119900101567X",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    masked_id_card = created["id_card_number"]
    assert masked_id_card.startswith("1101")
    assert "*" in masked_id_card

    phone_res = await client.put(
        f"/api/v1/counterparties/{created['id']}",
        json={"phone": "13900005678"},
    )
    assert phone_res.status_code == 200
    assert phone_res.json()["phone"] == "13900005678"
    assert phone_res.json()["id_card_number"] == masked_id_card

    masked_res = await client.put(
        f"/api/v1/counterparties/{created['id']}",
        json={"id_card_number": masked_id_card},
    )
    assert masked_res.status_code == 200
    assert masked_res.json()["id_card_number"] == masked_id_card


@pytest.mark.asyncio
async def test_counterparty_rejects_unsafe_id_card_url(client: AsyncClient):
    res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "不安全证件 URL 客户",
            "roles": ["客户"],
            "id_card_front_url": "javascript:alert(1)",
            "status": "启用",
        },
    )

    assert res.status_code == 400
    assert "身份证图片 URL 无效" in res.json()["detail"]


@pytest.mark.asyncio
async def test_stock_meta_uses_counterparties_master_data(client: AsyncClient):
    await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "供应商甲", "roles": ["供应商"], "status": "启用"},
    )
    await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "个人", "name": "客户乙", "roles": ["客户"], "status": "启用"},
    )
    await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "经销商丙", "roles": ["经销商"], "status": "启用"},
    )
    await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "双角色丁", "roles": ["客户", "经销商"], "status": "启用"},
    )

    stock_in_meta_res = await client.get("/api/v1/stock-in-orders/meta")
    assert stock_in_meta_res.status_code == 200
    assert "供应商甲" in stock_in_meta_res.json()["suppliers"]
    assert "客户乙" not in stock_in_meta_res.json()["suppliers"]

    stock_out_meta_res = await client.get("/api/v1/stock-out-orders/meta")
    assert stock_out_meta_res.status_code == 200
    customers = stock_out_meta_res.json()["customers"]
    assert "客户乙" in customers
    assert "经销商丙" in customers
    assert "供应商甲" not in customers

    retail_meta_res = await client.get("/api/v1/stock-out-orders/meta", params={"business_type": "零售"})
    assert retail_meta_res.status_code == 200
    retail_customers = retail_meta_res.json()["customers"]
    assert retail_customers == ["客户乙"]

    wholesale_meta_res = await client.get("/api/v1/stock-out-orders/meta", params={"business_type": "批发"})
    assert wholesale_meta_res.status_code == 200
    wholesale_customers = wholesale_meta_res.json()["customers"]
    assert "经销商丙" in wholesale_customers
    assert "双角色丁" in wholesale_customers
    assert "客户乙" not in wholesale_customers


@pytest.mark.asyncio
async def test_counterparty_data_is_shared_within_company(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "管理员供应商", "roles": ["供应商"], "status": "启用"},
    )
    assert create_res.status_code == 201

    user_res = await client.post(
        "/api/v1/users",
        json={
            "username": "isolated-user",
            "password": "Isolated-pass-2024",
            "real_name": "隔离测试用户",
            "role": "销售",
            "status": "启用",
        },
    )
    assert user_res.status_code == 201
    user_id = user_res.json()["id"]

    client.headers["Authorization"] = f"Bearer {create_access_token(user_id)}"
    list_res = await client.get("/api/v1/counterparties")
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1
    assert list_res.json()["items"][0]["name"] == "管理员供应商"


@pytest.mark.asyncio
async def test_list_counterparties_filters_by_role(client: AsyncClient):
    await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "筛选供应商", "roles": ["供应商"], "status": "启用"},
    )
    await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "筛选客户", "roles": ["客户"], "status": "启用"},
    )
    await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": "筛选经销商", "roles": ["经销商"], "status": "停用"},
    )

    supplier_res = await client.get("/api/v1/counterparties", params={"role": "供应商"})
    assert supplier_res.status_code == 200
    supplier_names = [item["name"] for item in supplier_res.json()["items"]]
    assert "筛选供应商" in supplier_names
    assert "筛选客户" not in supplier_names

    dealer_res = await client.get("/api/v1/counterparties", params={"role": "经销商"})
    assert dealer_res.status_code == 200
    dealer_names = [item["name"] for item in dealer_res.json()["items"]]
    assert dealer_names == ["筛选经销商"]
