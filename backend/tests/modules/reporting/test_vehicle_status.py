import uuid

import pytest
from httpx import AsyncClient

from app.modules.identity.domain.user import User
from app.modules.reporting.application.vehicle_status_service import VehicleStatusService
from app.shared.security.security import create_access_token
from tests.modules.sales.test_stock_out import (
    confirm_stock_in,
    create_account,
    create_vehicle_with_sku,
)


OWNER_ID = "4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100"


def _step(row: dict, key: str) -> dict:
    return next(item for item in row["steps"] if item["key"] == key)


async def _create_customer(
    client: AsyncClient,
    name: str,
    *,
    complete_plate_profile: bool,
) -> str:
    payload = {
        "subject_type": "个人",
        "name": name,
        "roles": ["客户"],
        "status": "启用",
    }
    if complete_plate_profile:
        payload.update(
            {
                "phone": "13900009999",
                "id_card_front_key": f"tenants/{OWNER_ID}/counterparty-attachments/{name}-front.jpg",
                "id_card_back_key": f"tenants/{OWNER_ID}/counterparty-attachments/{name}-back.jpg",
            }
        )
    res = await client.post("/api/v1/counterparties", json=payload)
    assert res.status_code == 201
    return res.json()["id"]


async def _create_inspection_parties(client: AsyncClient) -> tuple[str, str]:
    suffix = uuid.uuid4().hex[:8]
    site_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "企业",
            "name": f"状态页检测场-{suffix}",
            "roles": ["检测场"],
            "status": "启用",
        },
    )
    assert site_res.status_code == 201
    inspector_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": f"状态页检测人-{suffix}",
            "roles": ["检测人"],
            "phone": "13900009998",
            "status": "启用",
        },
    )
    assert inspector_res.status_code == 201
    return site_res.json()["id"], inspector_res.json()["id"]


async def _create_staff_headers(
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


@pytest.mark.asyncio
async def test_vehicle_status_maps_payment_profile_and_failed_inspection(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="状态页收款账户 A")
    sku_id = vehicle["skus"][0]["id"]
    partial_frame = "L6T00000000990001"
    failed_frame = "L6T00000000990002"
    await confirm_stock_in(client, sku_id, [partial_frame, failed_frame])
    await _create_customer(client, "状态页资料缺失客户", complete_plate_profile=False)
    await _create_customer(client, "状态页资料完整客户", complete_plate_profile=True)

    partial_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "状态页资料缺失客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [partial_frame],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": True}],
                }
            ],
        },
    )
    assert partial_res.status_code == 201

    failed_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T11:00:00Z",
            "customer_name": "状态页资料完整客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [failed_frame],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": True}],
                }
            ],
        },
    )
    assert failed_res.status_code == 201

    site_id, inspector_id = await _create_inspection_parties(client)
    task_res = await client.post(
        "/api/v1/inspection/tasks",
        json={
            "frame_numbers": [failed_frame],
            "inspection_site_id": site_id,
            "inspector_id": inspector_id,
            "scheduled_at": "2026-04-11T09:00:00Z",
        },
    )
    assert task_res.status_code == 200
    result_res = await client.post(
        f"/api/v1/inspection/tasks/{task_res.json()['id']}/results",
        json={
            "items": [
                {
                    "frame_number": failed_frame,
                    "result": "failed",
                    "result_remark": "灯光不合格",
                }
            ]
        },
    )
    assert result_res.status_code == 200

    status_res = await client.get("/api/v1/vehicle-status", params={"search": "状态页资料"})
    assert status_res.status_code == 200
    rows = {row["frame_number"]: row for row in status_res.json()["items"]}

    partial_row = rows[partial_frame]
    assert _step(partial_row, "payment")["tone"] == "muted"
    assert _step(partial_row, "profile")["tone"] == "muted"
    assert partial_row["current_step_key"] == "payment"
    assert partial_row["payment"]["status"] == "未结清"
    assert partial_row["profile"]["missing_fields"] == ["手机号", "身份证正面", "身份证反面"]

    failed_row = rows[failed_frame]
    assert _step(failed_row, "payment")["tone"] == "success"
    assert _step(failed_row, "profile")["tone"] == "success"
    assert _step(failed_row, "inspection_dispatch")["tone"] == "success"
    assert _step(failed_row, "inspection_return")["tone"] == "danger"
    assert failed_row["overall_tone"] == "danger"
    assert failed_row["payment"]["status"] == "已结清"
    assert failed_row["profile"]["missing_fields"] == []
    assert failed_row["inspection"]["latest_result"] == "failed"
    assert failed_row["inspection"]["latest_result_remark"] == "灯光不合格"
    assert failed_row["plate"]["needs_plate"] is True
    assert failed_row["completion"]["blocking_reasons"]

    revert_res = await client.post(
        f"/api/v1/inspection/vehicle-units/{failed_frame}/revert-inspection-result"
    )
    assert revert_res.status_code == 200

    reverted_status_res = await client.get("/api/v1/vehicle-status", params={"search": failed_frame})
    assert reverted_status_res.status_code == 200
    reverted_row = reverted_status_res.json()["items"][0]
    assert _step(reverted_row, "inspection_dispatch")["summary"] == "待送验"
    assert _step(reverted_row, "inspection_return")["tone"] == "muted"
    assert reverted_row["overall_tone"] != "danger"
    assert reverted_row["inspection"]["latest_result"] is None

    failed_task_history_res = await client.get(f"/api/v1/inspection/tasks/{task_res.json()['id']}")
    assert failed_task_history_res.status_code == 200
    failed_task_history_item = failed_task_history_res.json()["items"][0]
    assert failed_task_history_item["result"] == "failed"
    assert failed_task_history_item["result_remark"] == "灯光不合格"
    assert failed_task_history_item["result_reverted_at"] is not None

    payment_filter_res = await client.get(
        "/api/v1/vehicle-status",
        params={"search": "状态页资料", "step": "payment"},
    )
    assert payment_filter_res.status_code == 200
    assert [row["frame_number"] for row in payment_filter_res.json()["items"]] == [partial_frame]


@pytest.mark.asyncio
async def test_vehicle_status_redacts_sensitive_profile_without_counterparty_permission(
    client: AsyncClient,
):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="状态页脱敏账户")
    sku_id = vehicle["skus"][0]["id"]
    frame = "L6T00000000990401"
    customer_name = "状态页脱敏客户"
    await confirm_stock_in(client, sku_id, [frame])
    owner_id = await _create_customer(client, customer_name, complete_plate_profile=True)

    out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-12T12:00:00Z",
            "customer_name": customer_name,
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": False}],
                }
            ],
        },
    )
    assert out_res.status_code == 201

    sales_headers = await _create_staff_headers(
        client,
        username_prefix="vehicle_status_sales_only",
        role="销售",
        permissions=["sales.manage"],
    )
    status_res = await client.get(
        "/api/v1/vehicle-status",
        params={"search": frame},
        headers=sales_headers,
    )
    assert status_res.status_code == 200
    profile = status_res.json()["items"][0]["profile"]
    assert profile["owner_counterparty_id"] == owner_id
    assert profile["owner_name"] == customer_name
    assert profile["missing_fields"] == []
    assert profile["phone"] is None
    assert profile["id_card_front_key"] is None
    assert profile["id_card_front_url"] is None
    assert profile["id_card_back_key"] is None
    assert profile["id_card_back_url"] is None


@pytest.mark.asyncio
async def test_vehicle_status_uses_short_flow_for_self_plate_or_no_plate(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="状态页收款账户 无代办")
    sku_id = vehicle["skus"][0]["id"]
    frame = "L6T00000000990201"
    await confirm_stock_in(client, sku_id, [frame])

    out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-12T10:00:00Z",
            "customer_name": "状态页无代办客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame],
                    "vehicle_unit_inputs": [{"plate_handling_type": "self"}],
                }
            ],
        },
    )
    assert out_res.status_code == 201

    status_res = await client.get("/api/v1/vehicle-status", params={"search": frame})
    assert status_res.status_code == 200
    row = status_res.json()["items"][0]

    assert [step["key"] for step in row["steps"]] == ["payment", "completion"]
    assert row["profile"]["owner_counterparty_id"] is None
    assert row["inspection"]["needs_inspection"] is False
    assert row["plate"]["needs_plate"] is False
    assert _step(row, "payment")["tone"] == "muted"
    assert _step(row, "completion")["tone"] == "muted"
    assert row["overall_tone"] == "muted"
    assert row["current_step_key"] == "payment"


@pytest.mark.asyncio
async def test_vehicle_status_unfiltered_pagination_hydrates_only_current_page(
    client: AsyncClient,
    db_session,
    monkeypatch: pytest.MonkeyPatch,
):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="状态页分页账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = [
        "L6T00000000991001",
        "L6T00000000991002",
        "L6T00000000991003",
    ]
    await confirm_stock_in(client, sku_id, frame_numbers)

    for index, frame in enumerate(frame_numbers):
        out_res = await client.post(
            "/api/v1/stock-out-orders/confirm",
            json={
                "outbound_type": "零售",
                "outbound_at": f"2026-04-12T1{index}:00:00Z",
                "customer_name": f"状态页分页客户{index}",
                "account_id": account["id"],
                "handler_name": "陈学文",
                "items": [
                    {
                        "sku_id": sku_id,
                        "quantity": 1,
                        "unit_price": 4399,
                        "frame_numbers": [frame],
                        "vehicle_unit_inputs": [{"plate_handling_type": "self"}],
                    }
                ],
            },
        )
        assert out_res.status_code == 201

    current_user = await db_session.get(User, uuid.UUID(OWNER_ID))
    assert current_user is not None
    service = VehicleStatusService(db_session, current_user)
    loaded_order_counts: list[int] = []
    original_load_orders = service._load_orders

    async def spy_load_orders(order_ids):
        loaded_order_counts.append(len([order_id for order_id in order_ids if order_id is not None]))
        return await original_load_orders(order_ids)

    monkeypatch.setattr(service, "_load_orders", spy_load_orders)

    result = await service.list_vehicle_status(skip=1, limit=1)

    assert result.total >= 3
    assert len(result.items) == 1
    assert loaded_order_counts == [1]


@pytest.mark.asyncio
async def test_vehicle_status_bind_owner_counterparty_updates_profile(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="状态页车主绑定收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame = "L6T00000000990301"
    await confirm_stock_in(client, sku_id, [frame])

    out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-12T13:00:00Z",
            "customer_name": "状态页待绑定客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": False}],
                }
            ],
        },
    )
    assert out_res.status_code == 201

    before_res = await client.get("/api/v1/vehicle-status", params={"search": frame})
    assert before_res.status_code == 200
    before_row = before_res.json()["items"][0]
    assert _step(before_row, "profile")["tone"] == "muted"
    assert before_row["profile"]["owner_counterparty_id"] is None

    owner_id = await _create_customer(client, "状态页绑定后车主", complete_plate_profile=True)
    bind_res = await client.put(
        f"/api/v1/vehicle-status/vehicle-units/{frame}/owner-counterparty",
        json={"owner_counterparty_id": owner_id},
    )
    assert bind_res.status_code == 200
    assert bind_res.json()["owner_counterparty_id"] == owner_id

    after_res = await client.get("/api/v1/vehicle-status", params={"search": frame})
    assert after_res.status_code == 200
    after_row = after_res.json()["items"][0]
    assert after_row["profile"]["owner_counterparty_id"] == owner_id
    assert after_row["profile"]["owner_name"] == "状态页绑定后车主"
    assert after_row["profile"]["missing_fields"] == []
    assert _step(after_row, "profile")["tone"] == "success"


@pytest.mark.asyncio
async def test_vehicle_status_bind_owner_counterparty_requires_sales_permission(
    client: AsyncClient,
):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="状态页绑定权限账户")
    sku_id = vehicle["skus"][0]["id"]
    frame = "L6T00000000990501"
    await confirm_stock_in(client, sku_id, [frame])

    out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-12T14:00:00Z",
            "customer_name": "状态页绑定权限客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": False}],
                }
            ],
        },
    )
    assert out_res.status_code == 201

    owner_id = await _create_customer(client, "状态页绑定权限车主", complete_plate_profile=True)
    counterparty_headers = await _create_staff_headers(
        client,
        username_prefix="vehicle_status_counterparty_only",
        role="销售",
        permissions=["counterparties.manage"],
    )
    bind_res = await client.put(
        f"/api/v1/vehicle-status/vehicle-units/{frame}/owner-counterparty",
        json={"owner_counterparty_id": owner_id},
        headers=counterparty_headers,
    )
    assert bind_res.status_code == 403
    assert "没有权限" in bind_res.json()["detail"]

    status_res = await client.get("/api/v1/vehicle-status", params={"search": frame})
    assert status_res.status_code == 200
    assert status_res.json()["items"][0]["profile"]["owner_counterparty_id"] is None


@pytest.mark.asyncio
async def test_plate_selection_schedule_and_completion_status(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="状态页收款账户 B")
    sku_id = vehicle["skus"][0]["id"]
    frame = "L6T00000000990101"
    await confirm_stock_in(client, sku_id, [frame])
    await _create_customer(client, "状态页完成客户", complete_plate_profile=True)

    out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-12T10:00:00Z",
            "customer_name": "状态页完成客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame],
                    "vehicle_unit_inputs": [{"needs_plate": True, "needs_inspection": True}],
                }
            ],
        },
    )
    assert out_res.status_code == 201

    site_id, inspector_id = await _create_inspection_parties(client)
    task_res = await client.post(
        "/api/v1/inspection/tasks",
        json={
            "frame_numbers": [frame],
            "inspection_site_id": site_id,
            "inspector_id": inspector_id,
            "scheduled_at": "2026-04-13T09:00:00Z",
        },
    )
    assert task_res.status_code == 200
    passed_res = await client.post(
        f"/api/v1/inspection/tasks/{task_res.json()['id']}/results",
        json={"items": [{"frame_number": frame, "result": "passed"}]},
    )
    assert passed_res.status_code == 200

    schedule_res = await client.put(
        f"/api/v1/inspection/vehicle-units/{frame}/plate-selection-schedule",
        json={
            "scheduled_at": "2026-04-14T08:30:00Z",
            "inspection_site_id": site_id,
        },
    )
    assert schedule_res.status_code == 200
    assert schedule_res.json()["plate_selection_scheduled_at"].startswith("2026-04-14T08:30:00")
    assert schedule_res.json()["plate_selection_site_id"] == site_id

    plate_list_res = await client.get("/api/v1/inspection/plate-vehicles", params={"search": frame})
    assert plate_list_res.status_code == 200
    assert plate_list_res.json()["items"][0]["plate_selection_scheduled_at"].startswith("2026-04-14T08:30:00")
    assert plate_list_res.json()["items"][0]["plate_selection_site_id"] == site_id

    scheduled_status_res = await client.get("/api/v1/vehicle-status", params={"search": frame})
    assert scheduled_status_res.status_code == 200
    scheduled_row = scheduled_status_res.json()["items"][0]
    assert scheduled_row["plate_selection_scheduled_at"].startswith("2026-04-14T08:30:00")
    assert scheduled_row["plate_selection_site_id"] == site_id
    assert scheduled_row["plate"]["plate_selection_site_id"] == site_id
    assert _step(scheduled_row, "plate_selection")["summary"] == "已预约"
    assert _step(scheduled_row, "completion")["tone"] == "muted"
    assert scheduled_row["overall_tone"] == "muted"

    pick_res = await client.post(f"/api/v1/inspection/vehicle-units/{frame}/number-picked")
    assert pick_res.status_code == 200
    plate_res = await client.post(
        f"/api/v1/inspection/vehicle-units/{frame}/plate",
        json={"plate_number": "沪A99010"},
    )
    assert plate_res.status_code == 200
    ship_res = await client.post(f"/api/v1/inspection/vehicle-units/{frame}/ship-plate")
    assert ship_res.status_code == 200

    completed_status_res = await client.get("/api/v1/vehicle-status", params={"search": frame})
    assert completed_status_res.status_code == 200
    completed_row = completed_status_res.json()["items"][0]
    assert _step(completed_row, "plate_selection")["tone"] == "success"
    assert _step(completed_row, "completion")["tone"] == "success"
    assert completed_row["overall_tone"] == "success"
    assert completed_row["current_step_key"] is None
