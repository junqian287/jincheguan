import pytest
from httpx import AsyncClient

from tests.helpers import with_color_group

from app.shared.security.security import create_access_token


@pytest.mark.asyncio
async def test_company_settings_defaults_and_update(client: AsyncClient):
    default_res = await client.get("/api/v1/company-settings")
    assert default_res.status_code == 200
    default_body = default_res.json()
    assert default_body["default_stock_warning"] == 10
    assert "零售收款" in default_body["finance_income_categories"]
    assert "进货付款" in default_body["finance_expense_categories"]
    assert "微信" in default_body["finance_payment_methods"]

    update_res = await client.put(
        "/api/v1/company-settings",
        json={
            "default_stock_warning": 3,
            "finance_income_categories": ["门店收款", "批发收款"],
            "finance_expense_categories": ["进货付款", "门店租金"],
            "finance_payment_methods": ["现金", "对公转账"],
        },
    )
    assert update_res.status_code == 200
    updated = update_res.json()
    assert updated["default_stock_warning"] == 3
    assert updated["finance_income_categories"] == ["门店收款", "批发收款"]
    assert updated["finance_expense_categories"] == ["进货付款", "门店租金"]
    assert updated["finance_payment_methods"] == ["现金", "对公转账"]


@pytest.mark.asyncio
async def test_company_settings_rejects_assistant_api_key_fields(client: AsyncClient):
    res = await client.put(
        "/api/v1/company-settings",
        json={
            "default_stock_warning": 3,
            "finance_income_categories": ["门店收款", "批发收款"],
            "finance_expense_categories": ["进货付款", "门店租金"],
            "finance_payment_methods": ["现金", "对公转账"],
            "assistant_api_key": "dummy-admin-configured-key-1234",
        },
    )

    assert res.status_code == 422
    assert "assistant_api_key" in str(res.json())


@pytest.mark.asyncio
async def test_company_settings_require_business_settings_permission(client: AsyncClient):
    create_user_res = await client.post(
        "/api/v1/users",
        json={
            "username": "store_manager_for_settings",
            "password": "Manager-pass-2024",
            "real_name": "店长账号",
            "role": "店长",
            "status": "启用",
        },
    )
    assert create_user_res.status_code == 201
    manager = create_user_res.json()
    manager_headers = {"Authorization": f"Bearer {create_access_token(manager['id'])}"}

    res = await client.get("/api/v1/company-settings", headers=manager_headers)
    assert res.status_code == 403
    assert "没有权限" in res.json()["detail"]


@pytest.mark.asyncio
async def test_financial_meta_and_vehicle_creation_follow_company_settings(client: AsyncClient):
    update_res = await client.put(
        "/api/v1/company-settings",
        json={
            "default_stock_warning": 2,
            "finance_income_categories": ["门店收款"],
            "finance_expense_categories": ["门店租金"],
            "finance_payment_methods": ["对公转账"],
        },
    )
    assert update_res.status_code == 200

    payload = {
        "brand": "雅迪",
        "model_name": "参数联动车型",
        "vehicle_category": "两轮车",
        "battery_spec": "72V20Ah",
        "sale_price": 3899,
        "status": "在售",
        "skus": [{"color": "月光白"}],
    }
    vehicle_res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert vehicle_res.status_code == 201
    assert vehicle_res.json()["stock_warning"] == 2

    meta_res = await client.get("/api/v1/financial-records/meta")
    assert meta_res.status_code == 200
    meta = meta_res.json()
    assert meta["income_categories"] == ["门店收款"]
    assert meta["expense_categories"] == ["门店租金"]
    assert meta["payment_methods"] == ["对公转账"]

    invalid_finance_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 2000,
            "status": "已结清",
            "payment_method": "现金",
        },
    )
    assert invalid_finance_res.status_code == 400
    assert "不合法" in invalid_finance_res.json()["detail"]
