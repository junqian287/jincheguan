import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.modules.procurement.domain.stock_in import VehicleUnit
from tests.modules.sales.test_stock_out import (
    confirm_stock_in,
    create_account,
    create_vehicle_with_sku,
)


@pytest.mark.asyncio
async def test_inspection_task_flow(client: AsyncClient, db_session):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client)
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["L6T00000000008801"]
    await confirm_stock_in(client, sku_id, frame_numbers)

    await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "验车客户",
            "roles": ["客户"],
            "phone": "13900003333",
            "status": "启用",
        },
    )

    out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-04T10:00:00Z",
            "customer_name": "验车客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": frame_numbers,
                    "vehicle_unit_inputs": [{"needs_plate": False, "needs_inspection": True}],
                }
            ],
        },
    )
    assert out_res.status_code == 201

    site_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "企业",
            "name": "城东检测场",
            "roles": ["检测场"],
            "status": "启用",
        },
    )
    assert site_res.status_code == 201
    insp_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "代办王",
            "roles": ["检测人"],
            "phone": "13900004444",
            "status": "启用",
        },
    )
    assert insp_res.status_code == 201

    task_res = await client.post(
        "/api/v1/inspection/tasks",
        json={
            "frame_numbers": frame_numbers,
            "inspection_site_id": site_res.json()["id"],
            "inspector_id": insp_res.json()["id"],
            "scheduled_at": "2026-04-05T09:00:00Z",
        },
    )
    assert task_res.status_code == 200
    task_id = task_res.json()["id"]

    unit = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_numbers[0]))
    ).scalar_one()
    assert unit.inspection_status == "scheduled"
    assert unit.current_inspection_task_id == uuid.UUID(task_id)

    results_res = await client.post(
        f"/api/v1/inspection/tasks/{task_id}/results",
        json={
            "items": [
                {
                    "frame_number": frame_numbers[0],
                    "result": "failed",
                    "result_remark": "灯光不合格",
                }
            ]
        },
    )
    assert results_res.status_code == 200
    assert results_res.json()["status"] == "completed"

    unit2 = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number == frame_numbers[0]))
    ).scalar_one()
    assert unit2.inspection_status == "pending"
    assert unit2.current_inspection_task_id is None


@pytest.mark.asyncio
async def test_sales_stock_out_inspection_to_plate_full_flow(client: AsyncClient, db_session):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="验车链路收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = [
        "L6T00000000008811",
        "L6T00000000008812",
        "L6T00000000008813",
    ]
    inspection_frames = frame_numbers[:2]
    await confirm_stock_in(client, sku_id, frame_numbers)

    customer_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "验车链路客户",
            "roles": ["客户"],
            "phone": "13900008811",
            "address": "上海市浦东新区",
            "id_card_number": "110101199001018811",
            "id_card_front_key": "tenants/4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100/counterparty-attachments/inspection-front.jpg",
            "id_card_front_url": None,
            "id_card_back_key": "tenants/4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100/counterparty-attachments/inspection-back.jpg",
            "id_card_back_url": None,
            "status": "启用",
        },
    )
    assert customer_res.status_code == 201

    out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-06T10:00:00Z",
            "customer_name": "验车链路客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": len(frame_numbers),
                    "unit_price": 4399,
                    "frame_numbers": frame_numbers,
                    "vehicle_unit_inputs": [
                        {"needs_plate": True, "needs_inspection": True},
                        {"needs_plate": True, "needs_inspection": True},
                        {"needs_plate": False, "needs_inspection": False},
                    ],
                }
            ],
        },
    )
    assert out_res.status_code == 201

    pending_res = await client.get(
        "/api/v1/inspection/pending-vehicles",
        params={"search": "验车链路客户"},
    )
    assert pending_res.status_code == 200
    pending_body = pending_res.json()
    assert pending_body["total"] == 2
    assert {row["frame_number"] for row in pending_body["items"]} == set(inspection_frames)

    plate_before_res = await client.get(
        "/api/v1/inspection/plate-vehicles",
        params={"search": "验车链路客户"},
    )
    assert plate_before_res.status_code == 200
    assert plate_before_res.json()["total"] == 0

    site_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "企业",
            "name": "验车链路检测场",
            "roles": ["检测场"],
            "status": "启用",
        },
    )
    assert site_res.status_code == 201
    inspector_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "验车链路检测人",
            "roles": ["检测人"],
            "phone": "13900008812",
            "status": "启用",
        },
    )
    assert inspector_res.status_code == 201

    task_res = await client.post(
        "/api/v1/inspection/tasks",
        json={
            "frame_numbers": inspection_frames,
            "inspection_site_id": site_res.json()["id"],
            "inspector_id": inspector_res.json()["id"],
            "scheduled_at": "2026-04-07T09:30:00Z",
            "remark": "链路测试批次",
        },
    )
    assert task_res.status_code == 200
    task_body = task_res.json()
    assert task_body["status"] == "scheduled"
    assert {item["frame_number"] for item in task_body["items"]} == set(inspection_frames)

    pending_after_task_res = await client.get(
        "/api/v1/inspection/pending-vehicles",
        params={"search": "验车链路客户"},
    )
    assert pending_after_task_res.status_code == 200
    assert pending_after_task_res.json()["total"] == 0

    result_res = await client.post(
        f"/api/v1/inspection/tasks/{task_body['id']}/results",
        json={
            "items": [
                {
                    "frame_number": inspection_frames[0],
                    "result": "passed",
                    "result_remark": "一次通过",
                },
                {
                    "frame_number": inspection_frames[1],
                    "result": "failed",
                    "result_remark": "外观补件后复检",
                },
            ]
        },
    )
    assert result_res.status_code == 200
    assert result_res.json()["status"] == "completed"

    units = (
        await db_session.execute(select(VehicleUnit).where(VehicleUnit.frame_number.in_(frame_numbers)))
    ).scalars().all()
    unit_by_frame = {unit.frame_number: unit for unit in units}
    assert unit_by_frame[inspection_frames[0]].inspection_status == "passed"
    assert unit_by_frame[inspection_frames[0]].current_inspection_task_id is None
    assert unit_by_frame[inspection_frames[1]].inspection_status == "pending"
    assert unit_by_frame[inspection_frames[1]].current_inspection_task_id is None
    assert unit_by_frame[frame_numbers[2]].inspection_status == "na"

    plate_after_res = await client.get(
        "/api/v1/inspection/plate-vehicles",
        params={"search": "验车链路客户"},
    )
    assert plate_after_res.status_code == 200
    plate_after_body = plate_after_res.json()
    assert plate_after_body["total"] == 1
    assert plate_after_body["items"][0]["frame_number"] == inspection_frames[0]

    failed_pick_res = await client.post(
        f"/api/v1/inspection/vehicle-units/{inspection_frames[1]}/number-picked"
    )
    assert failed_pick_res.status_code == 400
    assert "先完成验车" in failed_pick_res.json()["detail"]

    pick_res = await client.post(
        f"/api/v1/inspection/vehicle-units/{inspection_frames[0]}/number-picked"
    )
    assert pick_res.status_code == 200
    assert pick_res.json()["plate_status"] == "numbered"

    plate_res = await client.post(
        f"/api/v1/inspection/vehicle-units/{inspection_frames[0]}/plate",
        json={"plate_number": "沪A08811"},
    )
    assert plate_res.status_code == 200
    assert plate_res.json()["plate_status"] == "plated"
    assert plate_res.json()["plate_number"] == "沪A08811"

    ship_res = await client.post(
        f"/api/v1/inspection/vehicle-units/{inspection_frames[0]}/ship-plate"
    )
    assert ship_res.status_code == 200
    assert ship_res.json()["plate_status"] == "shipped"

    retry_task_res = await client.post(
        "/api/v1/inspection/tasks",
        json={
            "frame_numbers": [inspection_frames[1]],
            "inspection_site_id": site_res.json()["id"],
            "inspector_id": inspector_res.json()["id"],
            "scheduled_at": "2026-04-08T09:30:00Z",
            "remark": "失败后复检",
        },
    )
    assert retry_task_res.status_code == 200

    retry_result_res = await client.post(
        f"/api/v1/inspection/tasks/{retry_task_res.json()['id']}/results",
        json={
            "items": [
                {
                    "frame_number": inspection_frames[1],
                    "result": "passed",
                    "result_remark": "复检通过",
                }
            ]
        },
    )
    assert retry_result_res.status_code == 200
    assert retry_result_res.json()["status"] == "completed"

    final_plate_res = await client.get(
        "/api/v1/inspection/plate-vehicles",
        params={"search": "验车链路客户"},
    )
    assert final_plate_res.status_code == 200
    final_plate_body = final_plate_res.json()
    assert final_plate_body["total"] == 1
    assert final_plate_body["items"][0]["frame_number"] == inspection_frames[1]


@pytest.mark.asyncio
async def test_bulk_inspection_task_flow(client: AsyncClient):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="验车批量收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = [f"L6T0000000000{8900 + i:04d}" for i in range(1, 121)]
    await confirm_stock_in(client, sku_id, frame_numbers)

    customer_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "验车批量客户",
            "roles": ["客户"],
            "phone": "13900008900",
            "address": "上海市浦东新区",
            "id_card_number": "110101199001018900",
            "id_card_front_key": "tenants/4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100/counterparty-attachments/bulk-front.jpg",
            "id_card_front_url": None,
            "id_card_back_key": "tenants/4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100/counterparty-attachments/bulk-back.jpg",
            "id_card_back_url": None,
            "status": "启用",
        },
    )
    assert customer_res.status_code == 201

    out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-09T10:00:00Z",
            "customer_name": "验车批量客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": len(frame_numbers),
                    "unit_price": 4399,
                    "frame_numbers": frame_numbers,
                    "vehicle_unit_inputs": [
                        {"needs_plate": True, "needs_inspection": True}
                        for _ in frame_numbers
                    ],
                }
            ],
        },
    )
    assert out_res.status_code == 201

    pending_res = await client.get(
        "/api/v1/inspection/pending-vehicles",
        params={"search": "验车批量客户", "limit": 200},
    )
    assert pending_res.status_code == 200
    assert pending_res.json()["total"] == len(frame_numbers)

    site_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "企业",
            "name": "验车批量检测场",
            "roles": ["检测场"],
            "status": "启用",
        },
    )
    assert site_res.status_code == 201
    inspector_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "验车批量检测人",
            "roles": ["检测人"],
            "phone": "13900008901",
            "status": "启用",
        },
    )
    assert inspector_res.status_code == 201

    task_res = await client.post(
        "/api/v1/inspection/tasks",
        json={
            "frame_numbers": frame_numbers,
            "inspection_site_id": site_res.json()["id"],
            "inspector_id": inspector_res.json()["id"],
        },
    )
    assert task_res.status_code == 200
    assert len(task_res.json()["items"]) == len(frame_numbers)

    result_res = await client.post(
        f"/api/v1/inspection/tasks/{task_res.json()['id']}/results",
        json={
            "items": [
                {"frame_number": frame_number, "result": "passed"}
                for frame_number in frame_numbers
            ]
        },
    )
    assert result_res.status_code == 200
    assert result_res.json()["status"] == "completed"

    plate_res = await client.get(
        "/api/v1/inspection/plate-vehicles",
        params={"search": "验车批量客户", "limit": 200},
    )
    assert plate_res.status_code == 200
    assert plate_res.json()["total"] == len(frame_numbers)
