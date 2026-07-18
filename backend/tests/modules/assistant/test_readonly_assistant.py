from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import get_args

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assistant.contracts.main_agent import AssistantIntent
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.inspection.domain.vehicle_inspection_task import (
    VehicleInspectionTask,
    VehicleInspectionTaskItem,
)
from app.modules.partners.domain.counterparty import Counterparty
from app.modules.procurement.domain.stock_in import StockInOrder, VehicleUnit
from app.modules.sales.domain.stock_out import StockOutOrder


OWNER_USER_ID = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")


def test_assistant_intents_are_read_only():
    write_intents = {
        "stock_in",
        "stock_in_draft",
        "stock_in_confirm",
        "stock_out_draft",
        "stock_out_confirm",
        "purchase_order_draft",
        "purchase_order_confirm",
        "sales_return_draft",
        "sales_return_confirm",
        "financial_record_create",
        "financial_record_update",
        "product_create",
        "product_update",
        "warehouse_create",
        "counterparty_create",
        "admin_user_create",
        "business_settings_update",
        "knowledge_create",
        "knowledge_delete",
    }

    assert not write_intents.intersection(set(get_args(AssistantIntent)))


@pytest.mark.asyncio
async def test_assistant_rejects_write_request_without_creating_stock_in_order(
    client: AsyncClient,
    db_session: AsyncSession,
):
    before_count = await _stock_in_order_count(db_session)

    response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": "帮我入库一辆金彭红果PRO，红色，成本3000"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "capability_help"
    assert "只支持查询" in body["message"]
    assert await _stock_in_order_count(db_session) == before_count


@pytest.mark.asyncio
async def test_assistant_legacy_write_routes_are_not_exposed(client: AsyncClient):
    stock_in_response = await client.post(
        "/api/v1/assistant/stock-in/prepare",
        data={"message": "识别这张标签并入库"},
    )
    knowledge_response = await client.get("/api/v1/assistant/knowledge")
    draft_response = await client.post("/api/v1/assistant/drafts/test-draft/confirm", json={})

    assert stock_in_response.status_code in {404, 405}
    assert knowledge_response.status_code in {404, 405}
    assert draft_response.status_code in {404, 405}


@pytest.mark.asyncio
async def test_assistant_inventory_query_remains_available(
    client: AsyncClient,
    db_session: AsyncSession,
):
    vehicle = Vehicle(
        owner_user_id=OWNER_USER_ID,
        product_type="整车",
        brand="金彭",
        model_name="红果PRO",
        model_name_normalized="红果PRO",
        vehicle_category="三轮车",
        vehicle_type="三开",
        battery_spec="60V45Ah",
        status="在售",
    )
    db_session.add(vehicle)
    await db_session.flush()
    db_session.add(VehicleSKU(vehicle_id=vehicle.id, color="红色", stock=3))
    await db_session.flush()

    response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": "红果PRO红色还有几台？"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "inventory_query"
    assert "红果PRO" in body["message"]
    assert "3" in body["message"]
    assert "辆" in body["message"]


@pytest.mark.asyncio
async def test_assistant_inventory_query_understands_colloquial_model_name(
    client: AsyncClient,
    db_session: AsyncSession,
):
    vehicle = Vehicle(
        owner_user_id=OWNER_USER_ID,
        product_type="整车",
        brand="金彭",
        model_name="红果PRO",
        model_name_normalized="红果PRO",
        vehicle_category="三轮车",
        vehicle_type="三开",
        battery_spec="60V45Ah",
        status="在售",
    )
    db_session.add(vehicle)
    await db_session.flush()
    db_session.add(VehicleSKU(vehicle_id=vehicle.id, color="红色", stock=3))
    await db_session.flush()

    response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": "库里有多少辆红果？"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "inventory_query"
    assert "红果PRO" in body["message"]
    assert "3" in body["message"]
    assert "辆" in body["message"]


@pytest.mark.asyncio
async def test_assistant_inventory_query_understands_store_availability_question(
    client: AsyncClient,
    db_session: AsyncSession,
):
    vehicle = Vehicle(
        owner_user_id=OWNER_USER_ID,
        product_type="整车",
        brand="金彭",
        model_name="红果PRO",
        model_name_normalized="红果PRO",
        vehicle_category="三轮车",
        vehicle_type="三开",
        battery_spec="60V45Ah",
        status="在售",
    )
    db_session.add(vehicle)
    await db_session.flush()
    db_session.add(VehicleSKU(vehicle_id=vehicle.id, color="红色", stock=3))
    await db_session.flush()

    response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": "店里有红果吗？"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "inventory_query"
    assert "红果PRO" in body["message"]
    assert "3" in body["message"]
    assert "辆" in body["message"]


@pytest.mark.asyncio
async def test_assistant_inventory_query_uses_catalog_subject_for_availability_phrasing(
    client: AsyncClient,
    db_session: AsyncSession,
):
    vehicle = Vehicle(
        owner_user_id=OWNER_USER_ID,
        product_type="整车",
        brand="金彭",
        model_name="红果PRO",
        model_name_normalized="红果PRO",
        vehicle_category="三轮车",
        vehicle_type="三开",
        battery_spec="60V45Ah",
        status="在售",
    )
    db_session.add(vehicle)
    await db_session.flush()
    db_session.add(VehicleSKU(vehicle_id=vehicle.id, color="红色", stock=3))
    await db_session.flush()

    response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": "帮我看看红果有没有货"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "inventory_query"
    assert "红果PRO" in body["message"]
    assert "3" in body["message"]
    assert "辆" in body["message"]


@pytest.mark.asyncio
async def test_assistant_inventory_query_asks_to_confirm_ambiguous_model_name(
    client: AsyncClient,
    db_session: AsyncSession,
):
    pro = Vehicle(
        owner_user_id=OWNER_USER_ID,
        product_type="整车",
        brand="金彭",
        model_name="红果PRO",
        model_name_normalized="红果PRO",
        vehicle_category="三轮车",
        vehicle_type="三开",
        battery_spec="60V45Ah",
        status="在售",
    )
    plus = Vehicle(
        owner_user_id=OWNER_USER_ID,
        product_type="整车",
        brand="金彭",
        model_name="红果PLUS",
        model_name_normalized="红果PLUS",
        vehicle_category="三轮车",
        vehicle_type="三开",
        battery_spec="60V52Ah",
        status="在售",
    )
    db_session.add_all([pro, plus])
    await db_session.flush()
    db_session.add_all(
        [
            VehicleSKU(vehicle_id=pro.id, color="红色", stock=3),
            VehicleSKU(vehicle_id=plus.id, color="红色", stock=2),
        ]
    )
    await db_session.flush()

    response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": "库里有多少辆红果？"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "inventory_query"
    assert "红果PRO" in body["message"]
    assert "红果PLUS" in body["message"]
    assert "请确认" in body["message"]


@pytest.mark.asyncio
async def test_assistant_inventory_query_does_not_continue_after_ambiguous_candidate_selection(
    client: AsyncClient,
    db_session: AsyncSession,
):
    pro = Vehicle(
        owner_user_id=OWNER_USER_ID,
        product_type="整车",
        brand="金彭",
        model_name="红果PRO",
        model_name_normalized="红果PRO",
        vehicle_category="三轮车",
        vehicle_type="三开",
        battery_spec="60V45Ah",
        status="在售",
    )
    plus = Vehicle(
        owner_user_id=OWNER_USER_ID,
        product_type="整车",
        brand="金彭",
        model_name="红果PLUS",
        model_name_normalized="红果PLUS",
        vehicle_category="三轮车",
        vehicle_type="三开",
        battery_spec="60V52Ah",
        status="在售",
    )
    db_session.add_all([pro, plus])
    await db_session.flush()
    db_session.add_all(
        [
            VehicleSKU(vehicle_id=pro.id, color="红色", stock=3),
            VehicleSKU(vehicle_id=plus.id, color="红色", stock=2),
        ]
    )
    await db_session.flush()

    conversation_id = "asst_test_candidate_selection"
    first_response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": "红果有几辆", "conversation_id": conversation_id},
    )
    assert first_response.status_code == 200
    assert "请确认" in first_response.json()["message"]

    second_response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": "第一个", "conversation_id": conversation_id},
    )

    assert second_response.status_code == 200
    body = second_response.json()
    assert body["intent"] == "unknown"
    assert "只支持只读查询" in body["message"]
    assert "红果PRO" not in body["message"]
    assert "红果PLUS" not in body["message"]


@pytest.mark.asyncio
async def test_assistant_inventory_query_lists_all_available_vehicle_models(
    client: AsyncClient,
    db_session: AsyncSession,
):
    await _create_vehicle_with_available_unit(
        db_session,
        model_name="红果PRO",
        color="红色",
        stock=4,
        frame_number="JCG2026070200003A",
    )
    await _create_vehicle_with_available_unit(
        db_session,
        model_name="开拓者2-110-405D5标准版",
        color="星河灰",
        stock=1,
        frame_number="LKT12345678900003",
    )

    response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": "现在库里都有什么车型？"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "inventory_query"
    assert "当前在库整车共 5 辆" in body["message"]
    assert "红果PRO" in body["message"]
    assert "开拓者2-110-405D5标准版" in body["message"]


@pytest.mark.asyncio
async def test_assistant_inventory_query_returns_frame_numbers_for_named_model(
    client: AsyncClient,
    db_session: AsyncSession,
):
    frame_number = "LKT12345678900001"
    await _create_vehicle_with_available_unit(
        db_session,
        model_name="开拓者2-110-405D5标准版",
        color="星河灰",
        stock=1,
        frame_number=frame_number,
    )

    response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": "把开拓者的车架号给我"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "inventory_query"
    assert frame_number in body["message"]
    assert "星河灰" in body["message"]


@pytest.mark.asyncio
async def test_assistant_inventory_query_does_not_reuse_previous_model_context_for_frame_numbers(
    client: AsyncClient,
    db_session: AsyncSession,
):
    red_frame_number = "JCG2026070200004A"
    target_frame_number = "LKT12345678900002"
    await _create_vehicle_with_available_unit(
        db_session,
        model_name="红果PRO",
        color="红色",
        stock=4,
        frame_number=red_frame_number,
    )
    await _create_vehicle_with_available_unit(
        db_session,
        model_name="开拓者2-110-405D5标准版",
        color="星河灰",
        stock=1,
        frame_number=target_frame_number,
    )

    conversation_id = "asst_test_frame_number_context"
    first_response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": "红果PRO红色还有几台？", "conversation_id": conversation_id},
    )
    assert first_response.status_code == 200
    assert "红果PRO 当前库存 4 辆" in first_response.json()["message"]

    second_response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": "把开拓者的车架号都给我", "conversation_id": conversation_id},
    )

    assert second_response.status_code == 200
    body = second_response.json()
    assert body["intent"] == "inventory_query"
    assert target_frame_number in body["message"]
    assert "星河灰" in body["message"]
    assert red_frame_number not in body["message"]
    assert "红果PRO" not in body["message"]


@pytest.mark.asyncio
async def test_assistant_vehicle_status_query_uses_frame_number_for_current_step(
    client: AsyncClient,
    db_session: AsyncSession,
):
    frame_number = "L6TSTATUS000001"
    await _create_outbound_vehicle_waiting_for_inspection_return(
        db_session,
        frame_number=frame_number,
    )

    response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": f"{frame_number} 现在到什么步骤了？"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "vehicle_status_query"
    assert frame_number in body["message"]
    assert "当前步骤：等待验回。" in body["message"]
    assert "出库单：AI-STATUS-OUT-000001。" in body["message"]
    assert "库存" not in body["message"]


@pytest.mark.asyncio
async def test_assistant_frame_number_inventory_question_still_uses_inventory_tool(
    client: AsyncClient,
    db_session: AsyncSession,
):
    frame_number = "L6TSTATUS000002"
    await _create_outbound_vehicle_waiting_for_inspection_return(
        db_session,
        frame_number=frame_number,
    )

    response = await client.post(
        "/api/v1/assistant/messages",
        data={"message": f"{frame_number} 还在库存里吗？"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "inventory_query"
    assert "已经出库" in body["message"]
    assert frame_number in body["message"]


async def _create_vehicle_with_available_unit(
    db_session: AsyncSession,
    *,
    model_name: str,
    color: str,
    stock: int,
    frame_number: str,
) -> None:
    vehicle = Vehicle(
        owner_user_id=OWNER_USER_ID,
        product_type="整车",
        brand="金彭",
        model_name=model_name,
        model_name_normalized=model_name,
        vehicle_category="三轮车",
        vehicle_type="三开",
        battery_spec="60V45Ah",
        status="在售",
    )
    db_session.add(vehicle)
    await db_session.flush()
    sku = VehicleSKU(vehicle_id=vehicle.id, color=color, stock=stock)
    db_session.add(sku)
    await db_session.flush()
    db_session.add(
        VehicleUnit(
            frame_number=frame_number,
            vehicle_id=vehicle.id,
            sku_id=sku.id,
            order_id=None,
            order_no="TEST-FRAME",
            source_order_type="stock_in",
            source_order_id=None,
            source_order_no="TEST-FRAME",
            vehicle_name=vehicle.model_name,
            sku_color=sku.color,
            supplier_name="测试供应商",
            handler_name="测试员",
            warehouse_name="主仓库",
            inbound_at=datetime.now(timezone.utc),
            status="in_stock",
        )
    )
    await db_session.flush()


async def _create_outbound_vehicle_waiting_for_inspection_return(
    db_session: AsyncSession,
    *,
    frame_number: str,
    model_name: str = "开拓者2-110-405D5标准版",
    color: str = "星河灰",
) -> None:
    suffix = frame_number[-6:]
    vehicle = Vehicle(
        owner_user_id=OWNER_USER_ID,
        product_type="整车",
        brand="金彭",
        model_name=model_name,
        model_name_normalized=model_name,
        vehicle_category="三轮车",
        vehicle_type="三开",
        battery_spec="60V45Ah",
        status="在售",
    )
    db_session.add(vehicle)
    await db_session.flush()

    sku = VehicleSKU(vehicle_id=vehicle.id, color=color, stock=0)
    customer = Counterparty(
        owner_user_id=OWNER_USER_ID,
        subject_type="个人",
        name=f"AI状态查询客户-{suffix}",
        roles=["客户"],
        phone="13900001111",
        id_card_front_key=f"tenants/{OWNER_USER_ID}/counterparty-attachments/ai-status-front-{suffix}.jpg",
        id_card_back_key=f"tenants/{OWNER_USER_ID}/counterparty-attachments/ai-status-back-{suffix}.jpg",
        status="启用",
    )
    site = Counterparty(
        owner_user_id=OWNER_USER_ID,
        subject_type="企业",
        name=f"AI状态查询检测场-{suffix}",
        roles=["检测场"],
        status="启用",
    )
    inspector = Counterparty(
        owner_user_id=OWNER_USER_ID,
        subject_type="个人",
        name=f"AI状态查询检测人-{suffix}",
        roles=["检测人"],
        phone="13900002222",
        status="启用",
    )
    db_session.add_all([sku, customer, site, inspector])
    await db_session.flush()

    order = StockOutOrder(
        owner_user_id=OWNER_USER_ID,
        order_no=f"AI-STATUS-OUT-{suffix}",
        status="已出库",
        outbound_type="零售",
        customer_name=customer.name,
        total_vehicle_types=1,
        total_quantity=1,
        total_amount=4399,
        received_amount=4399,
    )
    db_session.add(order)
    await db_session.flush()

    task = VehicleInspectionTask(
        owner_user_id=OWNER_USER_ID,
        task_no=f"AI-INSPECT-{suffix}",
        inspection_site_id=site.id,
        inspector_id=inspector.id,
        status="scheduled",
    )
    db_session.add(task)
    await db_session.flush()

    unit = VehicleUnit(
        frame_number=frame_number,
        vehicle_id=vehicle.id,
        sku_id=sku.id,
        order_id=None,
        order_no=f"AI-STATUS-IN-{suffix}",
        source_order_type="stock_in",
        source_order_id=None,
        source_order_no=f"AI-STATUS-IN-{suffix}",
        vehicle_name=vehicle.model_name,
        sku_color=sku.color,
        supplier_name="测试供应商",
        handler_name="测试员",
        warehouse_name="主仓库",
        inbound_at=datetime.now(timezone.utc),
        status="out_stock",
        outbound_order_id=order.id,
        outbound_order_no=order.order_no,
        outbound_type="零售",
        customer_name=customer.name,
        outbound_at=datetime.now(timezone.utc),
        owner_counterparty_id=customer.id,
        needs_plate=False,
        needs_inspection=True,
        inspection_status="scheduled",
        plate_status="na",
        current_inspection_task_id=task.id,
    )
    db_session.add(unit)
    await db_session.flush()

    db_session.add(
        VehicleInspectionTaskItem(
            task_id=task.id,
            frame_number=frame_number,
            result="pending",
        )
    )
    await db_session.flush()


async def _stock_in_order_count(db_session: AsyncSession) -> int:
    result = await db_session.execute(select(func.count()).select_from(StockInOrder))
    return int(result.scalar_one())
