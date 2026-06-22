from datetime import datetime, timedelta, timezone
import uuid

import pytest
from httpx import AsyncClient

from app.modules.identity.domain.user import User
from app.modules.reporting.application.dashboard_service import DashboardService
from app.shared.security.security import create_access_token
from tests.helpers import with_color_group


def iso_z(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


async def create_vehicle(
    client: AsyncClient,
    *,
    brand: str,
    model_name: str,
    cost_price: int,
    sale_price: int,
    stock_warning: int,
    image_url: str | None = None,
):
    payload = {
        "brand": brand,
        "model_name": model_name,
        "vehicle_category": "两轮车",
        "vehicle_type": None,
        "battery_spec": "72V20Ah",
        "cost_price": cost_price,
        "sale_price": sale_price,
        "wholesale_price": sale_price - 300,
        "stock_warning": stock_warning,
        "image_url": image_url,
        "status": "在售",
        "skus": [{"color": "白色"}],
    }
    res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert res.status_code == 201
    return res.json()


async def create_counterparty(client: AsyncClient, *, name: str, roles: list[str]):
    res = await client.post(
        "/api/v1/counterparties",
        json={"subject_type": "企业", "name": name, "roles": roles, "status": "启用"},
    )
    assert res.status_code == 201
    return res.json()


async def create_staff_headers(
    client: AsyncClient,
    *,
    username_prefix: str,
    role: str,
    permissions: list[str],
) -> dict[str, str]:
    res = await client.post(
        "/api/v1/users",
        json={
            "username": f"{username_prefix}_{uuid.uuid4().hex[:8]}",
            "password": "Staff-secure-2024",
            "real_name": f"{role}员工",
            "role": role,
            "permissions": permissions,
            "status": "启用",
        },
    )
    assert res.status_code == 201
    return {"Authorization": f"Bearer {create_access_token(res.json()['id'])}"}


async def confirm_stock_in(
    client: AsyncClient,
    *,
    occurred_at: str,
    supplier_name: str,
    sku_id: str,
    quantity: int,
    unit_cost: int,
    frame_numbers: list[str],
):
    res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "inbound_at": occurred_at,
            "supplier_name": supplier_name,
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": quantity,
                    "unit_cost": unit_cost,
                    "frame_numbers": frame_numbers,
                }
            ],
        },
    )
    assert res.status_code == 201
    return res.json()


@pytest.mark.asyncio
async def test_dashboard_todo_items_do_not_use_per_type_count_rows(
    client: AsyncClient,
    db_session,
    monkeypatch: pytest.MonkeyPatch,
):
    now = datetime.now(timezone.utc)
    happened_at = iso_z(now - timedelta(hours=1))
    await create_counterparty(client, name="看板聚合供应商", roles=["供应商"])
    vehicle = await create_vehicle(
        client,
        brand="小刀",
        model_name="看板聚合款",
        cost_price=2600,
        sale_price=3600,
        stock_warning=2,
    )
    purchase_order_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "ordered_at": happened_at,
            "supplier_name": "看板聚合供应商",
            "items": [
                {
                    "sku_id": vehicle["skus"][0]["id"],
                    "quantity": 1,
                    "unit_cost": 2600,
                }
            ],
        },
    )
    assert purchase_order_res.status_code == 201

    current_user = await db_session.get(User, uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100"))
    assert current_user is not None
    service = DashboardService(db_session, current_user)

    async def fail_count_rows(*args, **kwargs):
        raise AssertionError("_build_todo_items should use aggregate counts instead of per-type _count_rows")

    monkeypatch.setattr(service, "_count_rows", fail_count_rows)

    pending_count, items = await service._build_todo_items(missing_vehicle_profile_count=1)

    assert pending_count >= 1
    todo_counts = {item.key: item.count for item in items}
    assert todo_counts["purchase_order_draft"] >= 1
    assert todo_counts["vehicle_profile_missing"] == 1


@pytest.mark.asyncio
async def test_dashboard_recent_documents_uses_single_union_query(
    db_session,
    monkeypatch: pytest.MonkeyPatch,
):
    current_user = await db_session.get(User, uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100"))
    assert current_user is not None
    service = DashboardService(db_session, current_user)
    original_execute = db_session.execute
    execute_count = 0

    async def spy_execute(*args, **kwargs):
        nonlocal execute_count
        execute_count += 1
        return await original_execute(*args, **kwargs)

    monkeypatch.setattr(db_session, "execute", spy_execute)

    await service._get_recent_documents()

    assert execute_count == 1


@pytest.mark.asyncio
async def test_dashboard_requires_finance_permission(client: AsyncClient):
    sales_headers = await create_staff_headers(
        client,
        username_prefix="dashboard_sales_only",
        role="销售",
        permissions=["sales.manage"],
    )
    finance_headers = await create_staff_headers(
        client,
        username_prefix="dashboard_finance",
        role="财务",
        permissions=["finance.manage"],
    )

    forbidden_res = await client.get("/api/v1/dashboard", headers=sales_headers)
    assert forbidden_res.status_code == 403
    assert "没有权限" in forbidden_res.json()["detail"]

    allowed_res = await client.get("/api/v1/dashboard", headers=finance_headers)
    assert allowed_res.status_code == 200


@pytest.mark.asyncio
async def test_dashboard_overview_returns_real_metrics(client: AsyncClient):
    now = datetime.now(timezone.utc)
    happened_at = iso_z(now - timedelta(hours=2))

    await create_counterparty(client, name="看板供应商", roles=["供应商"])
    await create_counterparty(client, name="看板客户", roles=["客户"])

    low_stock_vehicle = await create_vehicle(
        client,
        brand="雅迪",
        model_name="低库存测试款",
        cost_price=3000,
        sale_price=4200,
        stock_warning=2,
        image_url=None,
    )
    full_vehicle = await create_vehicle(
        client,
        brand="爱玛",
        model_name="正常库存测试款",
        cost_price=5000,
        sale_price=6800,
        stock_warning=3,
        image_url="https://example.com/dashboard-cover.jpg",
    )

    await confirm_stock_in(
        client,
        occurred_at=happened_at,
        supplier_name="看板供应商",
        sku_id=low_stock_vehicle["skus"][0]["id"],
        quantity=2,
        unit_cost=3000,
        frame_numbers=["L6K00000000000001", "L6K00000000000002"],
    )
    await confirm_stock_in(
        client,
        occurred_at=happened_at,
        supplier_name="看板供应商",
        sku_id=full_vehicle["skus"][0]["id"],
        quantity=5,
        unit_cost=5000,
        frame_numbers=[
            "L6K00000000000011",
            "L6K00000000000012",
            "L6K00000000000013",
            "L6K00000000000014",
            "L6K00000000000015",
        ],
    )

    purchase_order_res = await client.post(
        "/api/v1/purchase-orders",
        json={
            "ordered_at": happened_at,
            "supplier_name": "看板供应商",
            "items": [
                {
                    "sku_id": low_stock_vehicle["skus"][0]["id"],
                    "quantity": 1,
                    "unit_cost": 3000,
                }
            ],
        },
    )
    assert purchase_order_res.status_code == 201
    assert purchase_order_res.json()["status"] == "草稿"

    stock_out_draft_res = await client.post(
        "/api/v1/stock-out-orders",
        json={
            "outbound_type": "零售",
            "outbound_at": happened_at,
            "customer_name": "看板客户",
            "items": [
                {
                    "sku_id": low_stock_vehicle["skus"][0]["id"],
                    "quantity": 1,
                    "unit_price": 4200,
                    "frame_numbers": ["L6K00000000000001"],
                }
            ],
        },
    )
    assert stock_out_draft_res.status_code == 201
    assert stock_out_draft_res.json()["status"] == "草稿"

    finance_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "门店开销",
            "amount": 1200,
            "occurred_at": happened_at,
            "counterparty_name": "房东",
            "handler_name": "陈学文",
            "status": "未结清",
            "related_order_type": "无",
            "remark": "看板测试支出",
        },
    )
    assert finance_res.status_code == 201

    overview_res = await client.get("/api/v1/dashboard")
    assert overview_res.status_code == 200
    body = overview_res.json()

    assert body["kpis"]["total_stock"] == 7
    assert float(body["kpis"]["inventory_value"]) == 31000
    assert body["kpis"]["pending_documents"] == 2
    assert float(body["kpis"]["unsettled_amount"]) == 1200
    assert body["kpis"]["unsettled_record_count"] == 1
    assert body["kpis"]["missing_vehicle_profile_count"] == 1

    todo_counts = {item["key"]: item["count"] for item in body["todo_items"]}
    assert todo_counts["purchase_order_draft"] == 1
    assert todo_counts["sales_stock_out_draft"] == 1
    assert todo_counts["financial_unsettled"] == 1
    assert todo_counts["vehicle_profile_missing"] == 1

    assert any(item["vehicle_name"] == "低库存测试款" for item in body["risk_items"])
    low_stock_item = next(item for item in body["risk_items"] if item["vehicle_name"] == "低库存测试款")
    assert low_stock_item["current_stock"] == 2
    assert low_stock_item["status_label"] == "仅剩 2 台"

    assert len(body["monthly_trend"]) == 6
    assert len(body["weekly_trend"]) == 7
    assert float(body["hero"]["month_expense"]) == 1200
    assert float(body["hero"]["month_net"]) == -1200
    assert any(item["document_type"] == "经营收支" for item in body["recent_documents"])
