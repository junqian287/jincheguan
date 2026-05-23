import uuid
import json
from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.modules.assistant.domain.memory import AssistantConversationMessage, AssistantMemory, AssistantTaskContext
from app.modules.assistant.application import stock_in_agent_service
from app.modules.assistant.application.main_agent_service import DashScopeMainAgentClient, MainAgentDecision
from app.modules.audit.domain.audit_log import AuditLog
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.procurement.domain.purchase_order import PurchaseOrder
from app.modules.sales.domain.stock_out import StockOutMovement, StockOutOrder
from app.modules.assistant.application.stock_in_agent_service import (
    DashScopeVehicleLabelClient,
    UploadedAssistantImage,
    VehicleLabelExtraction,
    _build_label_extraction_from_ocr_data,
)
from app.modules.identity.domain.user import User
from app.modules.partners.domain.counterparty import Counterparty
from app.shared.security.security import create_access_token
from tests.helpers import with_color_group
from tests.modules.sales.test_stock_out import (
    confirm_stock_in,
    create_account,
    create_vehicle_with_sku,
    self_plate_inputs,
)


async def _create_vehicle(client: AsyncClient):
    payload = {
        "brand": "金彭",
        "model_name": "金戈150-409D5",
        "vehicle_category": "三轮车",
        "vehicle_type": "三开",
        "battery_spec": "60V20Ah",
        "cost_price": 2600,
        "sale_price": 3200,
        "status": "在售",
        "skus": [{"color": "银白"}],
    }
    res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert res.status_code == 201
    return res.json()


async def _create_second_vehicle(client: AsyncClient):
    payload = {
        "brand": "金彭",
        "model_name": "劲客100",
        "vehicle_category": "两轮车",
        "vehicle_type": None,
        "battery_spec": "60V20Ah",
        "cost_price": 1800,
        "sale_price": 2600,
        "status": "在售",
        "skus": [{"color": "红色"}],
    }
    res = await client.post("/api/v1/vehicles", json=await with_color_group(client, payload))
    assert res.status_code == 201
    return res.json()


async def _create_staff_headers(
    client: AsyncClient,
    *,
    username: str,
    role: str,
    permissions: list[str] | None = None,
) -> dict[str, str]:
    payload = {
        "username": username,
        "password": "Staff-pass-2024",
        "real_name": f"{role}员工",
        "role": role,
        "status": "启用",
    }
    if permissions is not None:
        payload["permissions"] = permissions
    res = await client.post("/api/v1/users", json=payload)
    assert res.status_code == 201
    user = res.json()
    return {"Authorization": f"Bearer {create_access_token(user['id'])}"}


@pytest.mark.asyncio
async def test_assistant_prepares_stock_in_rows_from_vehicle_label_images(client):
    await _create_vehicle(client)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778301",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"supplier_name": "测试供应商", "warehouse_name": "主仓库"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["matched_count"] == 1
    assert body["issue_count"] == 0
    assert body["can_create_draft"] is True
    assert body["can_confirm"] is True
    assert body["rows"][0]["status"] == "matched"
    assert body["rows"][0]["frame_number"] == "LBUDWDTE2T1778301"
    assert body["rows"][0]["system_model_name"] == "金戈150-409D5"
    assert body["rows"][0]["system_color"] == "银白"
    assert body["draft_payload"]["items"][0]["quantity"] == 1
    assert body["draft_payload"]["items"][0]["frame_numbers"] == ["LBUDWDTE2T1778301"]


@pytest.mark.asyncio
async def test_assistant_reports_missing_vehicle_with_create_prefill(client):
    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778302",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=94,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["matched_count"] == 0
    assert body["issue_count"] == 1
    assert body["can_create_draft"] is False
    assert body["rows"][0]["status"] == "vehicle_not_found"
    assert body["rows"][0]["create_vehicle_prefill"]["model_name"] == "金戈150-409D5"
    assert body["rows"][0]["create_vehicle_prefill"]["color"] == "银白"


@pytest.mark.asyncio
async def test_main_agent_dispatches_stock_in_to_stock_in_agent_with_trace(client):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778301",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "帮我入库这几辆车"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "stock_in"
    assert body["stock_in"]["matched_count"] == 1
    assert body["stock_in"]["rows"][0]["frame_number"] == "LBUDWDTE2T1778301"
    assert [step["agent"] for step in body["agent_trace"]] == [
        "main_agent",
        "main_agent",
        "stock_in_agent",
    ]


@pytest.mark.asyncio
async def test_main_agent_answers_inventory_query_without_handing_to_stock_in(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778322", "LBUDWDTE2T1778323"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我看一下金戈现在有多少辆车？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_query"
    assert body["stock_in"] is None
    assert body["stock_in_auto"] is None
    assert "金戈150-409D5 当前库存 2 辆" in body["message"]
    assert "银白 2 辆" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_image_inventory_lookup_by_frame_number(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778340"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778340",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "你帮我看一下库存里面有没有这辆车？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_query"
    assert body["stock_in"] is None
    assert body["stock_in_auto"] is None
    assert body["message"].startswith("找到了，在库存里。\n车型：")
    assert "车架号：LBUDWDTE2T1778340" in body["message"]
    assert "仓库：主仓库" in body["message"]
    assert "label.jpg" not in body["message"]
    assert "你没这" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_image_inventory_lookup_falls_back_to_same_model(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778341"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778399",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "帮我看看库存里有没有这台车"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_query"
    assert "没找到这台车的库存记录" in body["message"]
    assert "车架号：LBUDWDTE2T1778399" in body["message"]
    assert "同款库存：有，合计 1 辆" in body["message"]
    assert "金戈150-409D5：1 辆" in body["message"]
    assert "label.jpg" not in body["message"]
    assert "你没这" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_text_inventory_reference_asks_for_identifier(client):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "你帮我看一下库存里面有没有这辆车？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_query"
    assert "还没识别到要查的车型、颜色或车架号" in body["message"]
    assert "你没这" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_all_inventory_summary_question(client):
    first = await _create_vehicle(client)
    second = await _create_second_vehicle(client)
    first_stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": first["skus"][0]["id"],
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778330", "LBUDWDTE2T1778331"],
                }
            ],
        },
    )
    assert first_stock_in_res.status_code == 201
    second_stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": second["skus"][0]["id"],
                    "quantity": 1,
                    "unit_cost": 1800,
                    "frame_numbers": ["LBUDWDTE2T1778332"],
                }
            ],
        },
    )
    assert second_stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我查一下现在库存里面有多少辆车，都是什么车？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_query"
    assert "当前在库整车共 3 辆" in body["message"]
    assert "金戈150-409D5：2 辆" in body["message"]
    assert "劲客100：1 辆" in body["message"]
    assert "没找到" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_product_info_question(client):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金戈150-409D5 售价多少，有哪些颜色？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "product_query"
    assert "金彭 金戈150-409D5" in body["message"]
    assert "零售价 3200.00 元" in body["message"]
    assert "银白" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_creates_vehicle_product_from_message(client, db_session):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我新增车型，品牌金彭，车型金戈150-409D5，三轮车，三开，颜色银白，售价3200，进价2600",
            },
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "product_create"
    assert "已创建整车商品 金彭 金戈150-409D5" in body["message"]

    vehicle = (
        await db_session.execute(
            select(Vehicle).where(
                Vehicle.brand == "金彭",
                Vehicle.model_name == "金戈150-409D5",
            )
        )
    ).scalar_one()
    assert vehicle.product_type == "整车"
    assert vehicle.vehicle_category == "三轮车"
    assert vehicle.vehicle_type == "三开"
    assert float(vehicle.sale_price) == 3200
    assert float(vehicle.cost_price) == 2600
    assert [sku.color for sku in vehicle.skus] == ["银白"]


@pytest.mark.asyncio
async def test_main_agent_product_create_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我新增车型金戈150-409D5"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "product_create"
    assert "还不能创建商品资料" in body["message"]
    assert "品牌" in body["message"]
    assert "车辆大类" in body["message"]
    assert "颜色" in body["message"]
    vehicles = (await db_session.execute(select(Vehicle))).scalars().all()
    assert vehicles == []


@pytest.mark.asyncio
async def test_main_agent_resumes_product_create_after_missing_fields(client, db_session):
    conversation_id = "assistant-product-create-resume"

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我新增车型金戈150-409D5", "conversation_id": conversation_id},
        )
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "品牌金彭，三轮车，三开，颜色银白", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()

    assert first_res.status_code == 200
    assert "还不能创建商品资料" in first_res.json()["message"]
    assert second_res.status_code == 200
    body = second_res.json()
    assert body["intent"] == "product_create"
    assert "已创建整车商品 金彭 金戈150-409D5" in body["message"]

    vehicle = (
        await db_session.execute(
            select(Vehicle).where(
                Vehicle.brand == "金彭",
                Vehicle.model_name == "金戈150-409D5",
            )
        )
    ).scalar_one()
    assert vehicle.vehicle_category == "三轮车"
    assert vehicle.vehicle_type == "三开"
    assert [sku.color for sku in vehicle.skus] == ["银白"]
    context = (
        await db_session.execute(
            select(AssistantTaskContext).where(AssistantTaskContext.conversation_id == conversation_id)
        )
    ).scalar_one_or_none()
    assert context is None


@pytest.mark.asyncio
async def test_main_agent_write_tool_is_idempotent_within_conversation(client, db_session):
    conversation_id = "assistant-product-create-idempotent"

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        for _ in range(2):
            res = await client.post(
                "/api/v1/assistant/messages",
                data={
                    "message": "帮我新增车型，品牌金彭，车型幂等测试150，三轮车，三开，颜色银白",
                    "conversation_id": conversation_id,
                },
            )
            assert res.status_code == 200
            assert "已创建整车商品 金彭 幂等测试150" in res.json()["message"]
    finally:
        monkeypatch.undo()

    vehicles = (
        await db_session.execute(
            select(Vehicle).where(
                Vehicle.brand == "金彭",
                Vehicle.model_name == "幂等测试150",
            )
        )
    ).scalars().all()
    assert len(vehicles) == 1


@pytest.mark.asyncio
async def test_main_agent_answers_warehouse_question(client):
    create_res = await client.post(
        "/api/v1/warehouses",
        json={
            "name": "北区仓",
            "contact_name": "李四",
            "contact_phone": "13800009999",
            "address": "北区仓库街8号",
            "status": "启用",
            "is_default": False,
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "有哪些仓库？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "warehouse_query"
    assert "主仓库" in body["message"]
    assert "北区仓" in body["message"]
    assert "13800009999" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_returns_capability_help(client):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "你能做什么？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "capability_help"
    assert "库存查询" in body["message"]
    assert "经营总览" in body["message"]
    assert "拍照入库" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_greeting_returns_natural_reply_when_model_unavailable(client):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    async def reply_general(self, *, message, conversation_history=None):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "你好"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "general_chat"
    assert "你好" in body["message"]
    assert "我现在可以帮你做这些事" not in body["message"]


@pytest.mark.asyncio
async def test_main_agent_corrects_wrong_capability_decision_for_greeting(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="capability_help",
            summary="模型误判为能力说明",
            model="test-model",
        )

    async def reply_general(self, *, message, conversation_history=None):
        return "你好，我在。"

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "你好"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "general_chat"
    assert body["message"] == "你好，我在。"


@pytest.mark.asyncio
async def test_main_agent_rejects_off_topic_when_model_unavailable(client):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    async def reply_general(self, *, message, conversation_history=None):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(DashScopeMainAgentClient, "reply_general", reply_general)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "蛋炒饭怎么做？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "unknown"
    assert "金车管助理" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_system_knowledge_question(client):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个系统入库流程怎么用？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "knowledge_query"
    assert "上传车辆标签图片" in body["message"]
    assert "仓库默认用主仓库" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_uses_custom_tenant_knowledge(client):
    create_res = await client.post(
        "/api/v1/assistant/knowledge",
        json={
            "key": "门店SOP",
            "title": "门店 SOP",
            "content": "门店自定义规则：金彭到货后必须先拍铭牌，再核对随车电池。",
            "tags": ["SOP", "金彭", "到货"],
        },
    )
    assert create_res.status_code == 200

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "金彭到货 SOP 是什么？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "knowledge_query"
    assert "金彭到货后必须先拍铭牌" in body["message"]


@pytest.mark.asyncio
async def test_assistant_knowledge_write_requires_business_settings_permission(client):
    warehouse_headers = await _create_staff_headers(
        client,
        username="assistant_knowledge_denied_user",
        role="仓管",
    )

    res = await client.post(
        "/api/v1/assistant/knowledge",
        headers=warehouse_headers,
        json={
            "title": "无权限知识",
            "content": "这条不应该保存。",
            "tags": ["SOP"],
        },
    )

    assert res.status_code == 400
    assert "没有权限" in res.json()["detail"]


@pytest.mark.asyncio
async def test_assistant_knowledge_can_delete_custom_article(client):
    create_res = await client.post(
        "/api/v1/assistant/knowledge",
        json={
            "key": "delete-test",
            "title": "待删除知识",
            "content": "这条知识会被删除。",
            "tags": ["delete"],
        },
    )
    assert create_res.status_code == 200

    delete_res = await client.delete("/api/v1/assistant/knowledge/delete-test")
    assert delete_res.status_code == 204

    list_res = await client.get("/api/v1/assistant/knowledge")
    assert list_res.status_code == 200
    keys = {item["key"] for item in list_res.json()["items"]}
    assert "delete-test" not in keys


@pytest.mark.asyncio
async def test_main_agent_blocks_high_risk_direct_action(client):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我直接审批付款"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "risk_boundary"
    assert "高风险操作" in body["message"]
    assert "不会直接执行" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_business_overview(client):
    vehicle = await _create_vehicle(client)
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": vehicle["skus"][0]["id"],
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778333"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我看一下经营总览"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "business_overview"
    assert "当前经营概况" in body["message"]
    assert "整车库存：1 辆" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_month_profit_question_with_finance_tool(client):
    occurred_at = datetime.now(timezone.utc).replace(day=1, hour=9, minute=0, second=0, microsecond=0)
    income_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 5200,
            "occurred_at": occurred_at.isoformat().replace("+00:00", "Z"),
            "counterparty_name": "客户甲",
            "status": "已结清",
            "related_order_type": "无",
        },
    )
    assert income_res.status_code == 201
    expense_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "门店开销",
            "amount": 1200,
            "occurred_at": occurred_at.isoformat().replace("+00:00", "Z"),
            "counterparty_name": "房东",
            "status": "已结清",
            "related_order_type": "无",
        },
    )
    assert expense_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月赚了多少钱？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "finance_query"
    assert "本月净收入：4000.00 元" in body["message"]
    assert "本月收入：5200.00 元" in body["message"]
    assert "本月支出：1200.00 元" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_finance_detail_question(client):
    occurred_at = datetime.now(timezone.utc).replace(day=1, hour=9, minute=0, second=0, microsecond=0)
    income_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "批发收款",
            "amount": 6800,
            "occurred_at": occurred_at.isoformat().replace("+00:00", "Z"),
            "counterparty_name": "明细客户",
            "status": "已结清",
            "related_order_type": "无",
        },
    )
    assert income_res.status_code == 201
    expense_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "支出",
            "category": "运费",
            "amount": 300,
            "occurred_at": occurred_at.isoformat().replace("+00:00", "Z"),
            "counterparty_name": "物流商",
            "status": "未结清",
            "related_order_type": "无",
        },
    )
    assert expense_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月收支流水有哪些？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "finance_detail_query"
    assert "本月经营收支共" in body["message"]
    assert "批发收款" in body["message"]
    assert "运费" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_finance_detail_typo_question(client):
    occurred_at = datetime.now(timezone.utc).replace(day=1, hour=9, minute=0, second=0, microsecond=0)
    income_res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 900,
            "occurred_at": occurred_at.isoformat().replace("+00:00", "Z"),
            "counterparty_name": "错字客户",
            "status": "已结清",
            "related_order_type": "无",
        },
    )
    assert income_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "查一下本月留水"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "finance_detail_query"
    assert "零售收款" in body["message"]
    assert "错字客户" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_purchase_detail_question(client):
    vehicle = await _create_vehicle(client)
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "明细供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": vehicle["skus"][0]["id"],
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778360", "LBUDWDTE2T1778361"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月入库明细有哪些？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_detail_query"
    assert "本月采购相关明细" in body["message"]
    assert "入库单共" in body["message"]
    assert "明细供应商" in body["message"]
    assert "2 辆" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_sales_detail_question(client):
    vehicle = await _create_vehicle(client)
    account = await create_account(client, name="AI 销售明细收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_numbers = ["LBUDWDTE2T1778370", "LBUDWDTE2T1778371"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": frame_numbers,
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "批发",
            "customer_name": "明细客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 3200,
                    "frame_numbers": [frame_numbers[0]],
                    "vehicle_unit_inputs": self_plate_inputs([frame_numbers[0]]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月销售明细有哪些？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "sales_detail_query"
    assert "本月销售出库共" in body["message"]
    assert "明细客户" in body["message"]
    assert "3200.00 元" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_inventory_risk_question(client):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "现在缺货车型有哪些？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "inventory_risk_query"
    assert "缺货车型" in body["message"]
    assert "金戈150-409D5" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_overrides_wrong_model_decision_for_profit_question(client):
    async def classify(self, *, message, has_images):
        return MainAgentDecision(
            intent="capability_help",
            summary="模型误判为能力说明",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月我们赚了多少钱？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "finance_query"
    assert "本月净收入" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_receivable_payable_question(client):
    res = await client.post(
        "/api/v1/financial-records",
        json={
            "entry_type": "收入",
            "category": "零售收款",
            "amount": 800,
            "occurred_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "counterparty_name": "张三客户",
            "status": "未结清",
            "related_order_type": "无",
        },
    )
    assert res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        answer_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "张三客户欠我多少钱？"},
        )
    finally:
        monkeypatch.undo()

    assert answer_res.status_code == 200
    body = answer_res.json()
    assert body["intent"] == "receivable_payable_query"
    assert "应收未结清合计 800.00 元" in body["message"]
    assert "张三客户" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_counterparty_question(client):
    create_res = await client.post(
        "/api/v1/counterparties",
        json={
            "subject_type": "个人",
            "name": "张三客户",
            "roles": ["客户"],
            "contact_name": "张三",
            "phone": "13900001111",
            "status": "启用",
        },
    )
    assert create_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "查一下客户张三客户的电话"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "counterparty_query"
    assert "张三客户" in body["message"]
    assert "13900001111" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_creates_counterparty_from_message(client, db_session):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我新增客户张三，电话13900001111，地址是人民路1号"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "counterparty_create"
    assert "已创建客户 张三" in body["message"]

    counterparty = (
        await db_session.execute(select(Counterparty).where(Counterparty.name == "张三"))
    ).scalar_one()
    assert counterparty.subject_type == "个人"
    assert counterparty.roles == ["客户"]
    assert counterparty.phone == "13900001111"
    assert counterparty.address == "人民路1号"


@pytest.mark.asyncio
async def test_main_agent_counterparty_create_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我新增客户"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "counterparty_create"
    assert "还不能创建往来对象" in body["message"]
    assert "名称" in body["message"]
    counterparties = (await db_session.execute(select(Counterparty))).scalars().all()
    assert counterparties == []


@pytest.mark.asyncio
async def test_main_agent_answers_document_status_question(client):
    vehicle = await _create_vehicle(client)
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "单据供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": vehicle["skus"][0]["id"],
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778340"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201
    order_no = stock_in_res.json()["order_no"]

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"查一下入库单 {order_no} 状态"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "document_status_query"
    assert order_no in body["message"]
    assert "入库单" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_todo_question(client):
    vehicle = await _create_vehicle(client)
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders",
        json={
            "supplier_name": "草稿供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": vehicle["skus"][0]["id"],
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778341"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "现在有哪些待处理事项？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "todo_query"
    assert "入库单待确认" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_answers_vehicle_status_question(client):
    vehicle = await create_vehicle_with_sku(client)
    account = await create_account(client, name="AI 车辆状态收款账户")
    sku_id = vehicle["skus"][0]["id"]
    frame_number = "L6T00000000991001"
    await confirm_stock_in(client, sku_id, [frame_number])
    stock_out_res = await client.post(
        "/api/v1/stock-out-orders/confirm",
        json={
            "outbound_type": "零售",
            "outbound_at": "2026-04-10T10:00:00Z",
            "customer_name": "AI 状态客户",
            "account_id": account["id"],
            "handler_name": "陈学文",
            "received_amount": 1000,
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_price": 4399,
                    "frame_numbers": [frame_number],
                    "vehicle_unit_inputs": self_plate_inputs([frame_number]),
                }
            ],
        },
    )
    assert stock_out_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": f"查一下车架号 {frame_number} 的状态"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "vehicle_status_query"
    assert frame_number in body["message"]
    assert "AI 状态客户" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_creates_purchase_order_draft(client, db_session):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我生成采购草稿，供应商是测试供应商，金戈150-409D5 银白 2 辆，进价2600",
            },
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_order_draft"
    assert "已创建采购下单草稿" in body["message"]
    assert "确认下单还需要你到采购下单页面操作" in body["message"]

    order = (
        await db_session.execute(
            select(PurchaseOrder).where(
                PurchaseOrder.supplier_name == "测试供应商",
                PurchaseOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.total_quantity == 2
    assert float(order.total_amount) == 5200


@pytest.mark.asyncio
async def test_main_agent_purchase_order_draft_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我生成采购草稿"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "purchase_order_draft"
    assert "还不能创建采购草稿" in body["message"]
    assert "供应商" in body["message"]
    assert "采购明细" in body["message"]
    count = (await db_session.execute(select(PurchaseOrder))).scalars().all()
    assert not count


@pytest.mark.asyncio
async def test_main_agent_creates_stock_out_draft_without_confirming(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    stock_in_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 2,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778350", "LBUDWDTE2T1778351"],
                }
            ],
        },
    )
    assert stock_in_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "帮我生成销售出库草稿，客户是张三，金戈150-409D5 银白 1 辆，售价3200",
            },
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "stock_out_draft"
    assert "已创建销售出库草稿" in body["message"]
    assert "确认出库还需要你到出库页面操作" in body["message"]

    order = (
        await db_session.execute(
            select(StockOutOrder).where(
                StockOutOrder.customer_name == "张三",
                StockOutOrder.status == "草稿",
            )
        )
    ).scalar_one()
    assert order.total_quantity == 1
    assert float(order.total_amount) == 3200

    sku = await db_session.get(VehicleSKU, uuid.UUID(sku_id))
    assert sku is not None
    assert sku.stock == 2
    movements = (await db_session.execute(select(StockOutMovement))).scalars().all()
    assert movements == []


@pytest.mark.asyncio
async def test_main_agent_stock_out_draft_asks_for_missing_fields(client, db_session):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我生成销售出库草稿"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "stock_out_draft"
    assert "还不能创建销售出库草稿" in body["message"]
    assert "客户" in body["message"]
    assert "出库明细" in body["message"]
    orders = (await db_session.execute(select(StockOutOrder))).scalars().all()
    assert not orders


@pytest.mark.asyncio
async def test_assistant_entry_uses_tool_level_permissions(client):
    finance_headers = await _create_staff_headers(client, username="assistant_finance_user", role="财务")

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            headers=finance_headers,
            data={"message": "这个月赚了多少钱？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "finance_query"
    assert "本月净收入" in body["message"]


@pytest.mark.asyncio
async def test_assistant_tool_gateway_denies_missing_tool_permission(client):
    warehouse_headers = await _create_staff_headers(client, username="assistant_warehouse_user", role="仓管")

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            headers=warehouse_headers,
            data={"message": "这个月赚了多少钱？"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "finance_query"
    assert "没有权限" in body["message"]
    assert "finance.manage" in body["message"]


@pytest.mark.asyncio
async def test_assistant_counterparty_create_respects_tool_permission(client, db_session):
    warehouse_headers = await _create_staff_headers(
        client,
        username="assistant_counterparty_denied_user",
        role="仓管",
    )

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            headers=warehouse_headers,
            data={"message": "新增客户张三，电话13900001111"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "counterparty_create"
    assert "没有权限" in body["message"]
    assert "counterparties.manage" in body["message"]
    counterparties = (await db_session.execute(select(Counterparty))).scalars().all()
    assert counterparties == []


@pytest.mark.asyncio
async def test_assistant_audits_context_plan_and_tool_call(client, db_session):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "这个月赚了多少钱？",
                "context": json.dumps(
                    {
                        "current_path": "/finance?status=unpaid",
                        "page_title": "财务",
                        "resource_type": "financial_record",
                        "filters": {"status": "unpaid"},
                    },
                    ensure_ascii=False,
                ),
            },
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    result = await db_session.execute(
        select(AuditLog).where(AuditLog.resource_type.in_(["assistant_run", "assistant_tool"]))
    )
    logs = list(result.scalars().all())
    assert {item.resource_type for item in logs} >= {"assistant_run", "assistant_tool"}
    run_log = next(
        item
        for item in logs
        if item.resource_type == "assistant_run"
        and item.detail["context"]["page"]["current_path"] == "/finance?status=unpaid"
    )
    tool_log = next(
        item
        for item in logs
        if item.resource_type == "assistant_tool"
        and item.detail["context"]["page"]["current_path"] == "/finance?status=unpaid"
    )
    assert run_log.detail["decision"]["tool_name"] == "financial_summary_lookup"
    assert run_log.detail["decision"]["prompt_versions"]["main_agent"].startswith("main-agent-")
    assert run_log.detail["context"]["page"]["current_path"] == "/finance?status=unpaid"
    assert tool_log.detail["tool_name"] == "financial_summary_lookup"
    assert tool_log.detail["status"] == "completed"


@pytest.mark.asyncio
async def test_assistant_replay_lists_runs_and_tool_calls(client):
    conversation_id = "assistant-replay-test"

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "这个月赚了多少钱？", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()
    assert res.status_code == 200

    replay_res = await client.get(
        "/api/v1/assistant/runs",
        params={"conversation_id": conversation_id},
    )
    assert replay_res.status_code == 200
    body = replay_res.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["conversation_id"] == conversation_id
    assert item["message"] == "这个月赚了多少钱？"
    assert item["intent"] == "finance_query"
    assert item["tool_name"] == "financial_summary_lookup"
    assert item["tool_calls"][0]["tool_name"] == "financial_summary_lookup"
    assert item["tool_calls"][0]["status"] == "completed"


@pytest.mark.asyncio
async def test_main_agent_persists_and_passes_conversation_history(client, db_session):
    conversation_id = "assistant-history-test"

    async def unavailable_classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", unavailable_classify)
    try:
        first_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "你能做什么？", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()
    assert first_res.status_code == 200

    captured: dict[str, list] = {}

    async def classify_with_history(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
    ):
        captured["history"] = conversation_history or []
        return MainAgentDecision(
            intent="capability_help",
            summary="模型使用会话历史判断为能力说明",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify_with_history)
    try:
        second_res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "继续说", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()

    assert second_res.status_code == 200
    assert any(item.role == "user" and item.content == "你能做什么？" for item in captured["history"])
    assert any(item.role == "assistant" and "我现在可以帮你做这些事" in item.content for item in captured["history"])

    rows = (
        await db_session.execute(
            select(AssistantConversationMessage).where(
                AssistantConversationMessage.conversation_id == conversation_id,
            )
        )
    ).scalars().all()
    assert len(rows) == 4


@pytest.mark.asyncio
async def test_main_agent_conversation_history_is_tenant_isolated(client, db_session):
    conversation_id = "shared-conversation-id"
    other_owner_id = uuid.UUID("22222222-2222-4222-8222-222222222222")
    db_session.add(
        User(
            id=other_owner_id,
            username="assistant-other-owner",
            password_hash="test",
            real_name="其他租户",
            role="超级管理员",
            status="启用",
        )
    )
    await db_session.flush()
    db_session.add(
        AssistantConversationMessage(
            owner_user_id=other_owner_id,
            conversation_id=conversation_id,
            role="user",
            content="其他租户的敏感问题",
            message_metadata={},
            created_by_user_id=other_owner_id,
        )
    )
    await db_session.flush()

    captured: dict[str, list] = {}

    async def classify_with_history(
        self,
        *,
        message,
        has_images,
        runtime_context=None,
        conversation_history=None,
    ):
        captured["history"] = conversation_history or []
        return MainAgentDecision(
            intent="capability_help",
            summary="模型使用当前租户历史",
            model="test-model",
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify_with_history)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "继续", "conversation_id": conversation_id},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    assert all("其他租户" not in item.content for item in captured["history"])
    assert captured["history"] == []


@pytest.mark.asyncio
async def test_stock_in_agent_defaults_supplier_from_latest_confirmed_stock_in(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    prior_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778300"],
                }
            ],
        },
    )
    assert prior_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778301",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "帮我入库这几辆车"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["stock_in"]["draft_payload"]["supplier_name"] == "历史供应商"
    assert body["stock_in"]["draft_payload"]["warehouse_name"] == "主仓库"
    assert body["stock_in"]["can_confirm"] is True
    assert body["stock_in_auto"]["status"] == "waiting_for_unit_cost"
    assert "请补充本次入库进价" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_auto_confirms_stock_in_when_cost_is_provided(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    prior_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778300"],
                }
            ],
        },
    )
    assert prior_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778308",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "入库，进价2600"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["stock_in_auto"]["status"] == "completed"
    assert body["stock_in_auto"]["order_no"].startswith("RK")
    assert body["stock_in_auto"]["records"] == [
        {
            "model_name": "金戈150-409D5",
            "color": "银白",
            "frame_number": "LBUDWDTE2T1778308",
            "unit_cost": "2600",
        }
    ]
    assert "入库成功，已入库 1 辆" in body["message"]

    memory_rows = (
        await db_session.execute(
            select(AssistantMemory).where(
                AssistantMemory.memory_type.in_({"supplier_by_sku", "last_unit_cost_by_sku"}),
                AssistantMemory.memory_key == sku_id,
            )
        )
    ).scalars().all()
    memory_by_type = {row.memory_type: row for row in memory_rows}
    assert memory_by_type["supplier_by_sku"].value["supplier_name"] == "历史供应商"
    assert memory_by_type["last_unit_cost_by_sku"].value["unit_cost"] == "2600"


@pytest.mark.asyncio
async def test_main_agent_creates_missing_vehicle_then_auto_confirms(client, db_session):
    conversation_id = "test-stock-in-context"

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778309",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        ask_res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "入库", "conversation_id": conversation_id},
        )
        assert ask_res.status_code == 200
        ask_body = ask_res.json()
        assert ask_body["stock_in_auto"]["status"] == "waiting_for_vehicle_info"
        assert "系统里还没有这些车型" in ask_body["message"]
        saved_context = (
            await db_session.execute(
                select(AssistantTaskContext).where(
                    AssistantTaskContext.conversation_id == conversation_id,
                    AssistantTaskContext.status == "waiting_for_vehicle_info",
                )
            )
        ).scalar_one()
        assert saved_context.payload["prepared"]["rows"][0]["model_name"] == "金戈150-409D5"

        confirm_res = await client.post(
            "/api/v1/assistant/messages",
            data={
                "message": "品牌金彭，三轮车，三开，供应商是测试供应商，进价2600",
                "conversation_id": conversation_id,
            },
        )
    finally:
        monkeypatch.undo()

    assert confirm_res.status_code == 200
    confirm_body = confirm_res.json()
    assert confirm_body["stock_in_auto"]["status"] == "completed"
    assert confirm_body["stock_in_auto"]["records"][0]["model_name"] == "金戈150-409D5"
    assert confirm_body["stock_in_auto"]["records"][0]["frame_number"] == "LBUDWDTE2T1778309"


@pytest.mark.asyncio
async def test_main_agent_adds_missing_vehicle_color_then_auto_confirms(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    prior_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778320"],
                }
            ],
        },
    )
    assert prior_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778321",
            model_name="金戈150-409D5",
            color="红色",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "入库，进价2700"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["stock_in_auto"]["status"] == "completed"
    assert body["stock_in_auto"]["records"] == [
        {
            "model_name": "金戈150-409D5",
            "color": "红色",
            "frame_number": "LBUDWDTE2T1778321",
            "unit_cost": "2700",
        }
    ]
    assert body["stock_in"]["draft_payload"]["supplier_name"] == "历史供应商"

    vehicle_res = await client.get(f"/api/v1/vehicles/{vehicle['id']}")
    assert vehicle_res.status_code == 200
    vehicle_body = vehicle_res.json()
    stock_by_color = {sku["color"]: sku["stock"] for sku in vehicle_body["skus"]}
    assert stock_by_color["银白"] == 1
    assert stock_by_color["红色"] == 1


@pytest.mark.asyncio
async def test_main_agent_auto_stock_in_keeps_failed_image_marked(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    prior_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778311"],
                }
            ],
        },
    )
    assert prior_res.status_code == 201

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    async def extract(self, image):
        if image.file_name == "bad.jpg":
            raise RuntimeError("boom")
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778312",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files=[
                ("files", ("ok.jpg", b"image-bytes", "image/jpeg")),
                ("files", ("bad.jpg", b"image-bytes", "image/jpeg")),
            ],
            data={"message": "入库，进价2600"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["stock_in_auto"]["status"] == "completed"
    assert len(body["stock_in_auto"]["records"]) == 1
    assert body["stock_in_auto"]["issues"][0]["file_name"] == "bad.jpg"
    assert "未入库 1 项" in body["message"]


@pytest.mark.asyncio
async def test_main_agent_applies_supplier_and_warehouse_from_message(client):
    await _create_vehicle(client)

    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778303",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "帮我入库这几辆车，供应商是手工供应商，仓库是二仓"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["stock_in"]["draft_payload"]["supplier_name"] == "手工供应商"
    assert body["stock_in"]["draft_payload"]["warehouse_name"] == "二仓"


@pytest.mark.asyncio
async def test_prepare_endpoint_applies_supplier_and_warehouse_from_message(client):
    await _create_vehicle(client)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778304",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"message": "供应商是消息供应商，仓库是二仓"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["draft_payload"]["supplier_name"] == "消息供应商"
    assert body["draft_payload"]["warehouse_name"] == "二仓"


@pytest.mark.asyncio
async def test_stock_in_agent_supplier_memory_is_tenant_isolated(client, db_session):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    other_owner_id = uuid.UUID("11111111-1111-4111-8111-111111111111")
    current_owner_id = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")
    db_session.add(
        User(
            id=other_owner_id,
            username="other-owner",
            password_hash="test",
            real_name="其他租户",
            role="超级管理员",
            status="启用",
        )
    )
    await db_session.flush()
    db_session.add(
        AssistantMemory(
            owner_user_id=other_owner_id,
            memory_type="supplier_by_sku",
            memory_key=sku_id,
            value={"supplier_name": "其他租户供应商"},
            source="test",
        )
    )
    await db_session.flush()

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778313",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        isolated_res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
        )
        db_session.add(
            AssistantMemory(
                owner_user_id=current_owner_id,
                memory_type="supplier_by_sku",
                memory_key=sku_id,
                value={"supplier_name": "当前租户供应商"},
                source="test",
            )
        )
        await db_session.flush()
        own_res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
        )
    finally:
        monkeypatch.undo()

    assert isolated_res.status_code == 200
    assert isolated_res.json()["draft_payload"]["supplier_name"] is None
    assert own_res.status_code == 200
    assert own_res.json()["draft_payload"]["supplier_name"] == "当前租户供应商"


@pytest.mark.asyncio
async def test_stock_in_agent_allows_low_confidence_row_to_be_confirmed_after_review(client):
    await _create_vehicle(client)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778305",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=60,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"supplier_name": "测试供应商"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["rows"][0]["status"] == "needs_review"
    assert body["issue_count"] == 0
    assert body["can_confirm"] is True
    assert body["draft_payload"]["items"][0]["frame_numbers"] == ["LBUDWDTE2T1778305"]


@pytest.mark.asyncio
async def test_stock_in_agent_marks_tricycle_15_digit_frame_invalid_but_keeps_match(client):
    await _create_vehicle(client)

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T17783",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
            data={"supplier_name": "测试供应商"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    row = res.json()["rows"][0]
    assert row["status"] == "invalid_frame"
    assert row["sku_id"] is not None
    assert row["system_model_name"] == "金戈150-409D5"
    assert "三轮车必须为 17 位" in "；".join(row["warnings"])


@pytest.mark.asyncio
async def test_stock_in_agent_defaults_supplier_even_when_frame_needs_edit(client):
    vehicle = await _create_vehicle(client)
    sku_id = vehicle["skus"][0]["id"]
    prior_res = await client.post(
        "/api/v1/stock-in-orders/confirm",
        json={
            "supplier_name": "历史供应商",
            "warehouse_name": "主仓库",
            "items": [
                {
                    "sku_id": sku_id,
                    "quantity": 1,
                    "unit_cost": 2600,
                    "frame_numbers": ["LBUDWDTE2T1778310"],
                }
            ],
        },
    )
    assert prior_res.status_code == 201

    async def extract(self, image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T17783",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files={"files": ("label.jpg", b"image-bytes", "image/jpeg")},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["rows"][0]["status"] == "invalid_frame"
    assert body["rows"][0]["sku_id"] == sku_id
    assert body["draft_payload"]["supplier_name"] == "历史供应商"
    assert body["draft_payload"]["warehouse_name"] == "主仓库"


@pytest.mark.asyncio
async def test_stock_in_agent_keeps_failed_image_rows_when_one_image_raises(client):
    await _create_vehicle(client)

    async def extract(self, image):
        if image.file_name == "bad.jpg":
            raise RuntimeError("boom")
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778306",
            model_name="金戈150-409D5",
            color="银白",
            label_date="2026-05-16",
            confidence=96,
            warnings=[],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(stock_in_agent_service.DashScopeVehicleLabelClient, "extract", extract)
    try:
        res = await client.post(
            "/api/v1/assistant/stock-in/prepare",
            files=[
                ("files", ("ok.jpg", b"image-bytes", "image/jpeg")),
                ("files", ("bad.jpg", b"image-bytes", "image/jpeg")),
            ],
            data={"supplier_name": "测试供应商"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert [row["file_name"] for row in body["rows"]] == ["ok.jpg", "bad.jpg"]
    assert body["rows"][0]["status"] == "matched"
    assert body["rows"][1]["status"] == "extraction_failed"


@pytest.mark.asyncio
async def test_visual_assist_merges_partial_result_with_aliyun_ocr(monkeypatch):
    def fake_aliyun_extract(image):
        return VehicleLabelExtraction(
            raw_frame_number="LBUDWDTE2T1778307",
            model_name=None,
            color="银白",
            label_date="2026-05-16",
            confidence=92,
            warnings=["OCR 原始警告"],
        )

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": '{"model_name":"金戈150-409D5","warnings":["模型补全车型"]}'
                        }
                    }
                ]
            }

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return None

        async def post(self, *args, **kwargs):
            return FakeResponse()

    monkeypatch.setattr(stock_in_agent_service, "_extract_label_with_aliyun_ocr", fake_aliyun_extract)
    monkeypatch.setattr(stock_in_agent_service.httpx, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr(stock_in_agent_service.settings, "VIN_OCR_ASSIST_ENABLED", True)
    monkeypatch.setattr(stock_in_agent_service.settings, "DASHSCOPE_API_KEY", "test-key")
    monkeypatch.setattr(stock_in_agent_service.settings, "VIN_OCR_ASSIST_MODEL", "qwen3-vl-plus")

    extraction = await DashScopeVehicleLabelClient().extract(
        UploadedAssistantImage(
            file_name="label.jpg",
            content_type="image/jpeg",
            image_bytes=b"image-bytes",
        )
    )

    assert extraction.raw_frame_number == "LBUDWDTE2T1778307"
    assert extraction.model_name == "金戈150-409D5"
    assert extraction.color == "银白"
    assert extraction.label_date == "2026-05-16"
    assert extraction.warnings == ["OCR 原始警告", "模型补全车型"]


@pytest.mark.asyncio
async def test_main_agent_asks_for_images_before_handing_off_stock_in(client):
    async def classify(self, *, message, has_images):
        raise RuntimeError("model unavailable")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(DashScopeMainAgentClient, "classify", classify)
    try:
        res = await client.post(
            "/api/v1/assistant/messages",
            data={"message": "帮我入库"},
        )
    finally:
        monkeypatch.undo()

    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "stock_in"
    assert body["stock_in"]["rows"] == []
    assert body["stock_in_auto"]["status"] == "waiting_for_vehicle_info"
    assert "上传车辆标签图片" in body["message"]
    assert body["agent_trace"][-1]["status"] == "completed"


def test_assistant_parses_vehicle_label_from_aliyun_all_text_result():
    extraction = _build_label_extraction_from_ocr_data(
        {
            "Content": "LBUDWDTE2T1778301 金戈150-409D5 颜色银白 产线223403 日期： 2026-05-16 ",
            "SubImages": [
                {
                    "BlockInfo": {
                        "BlockDetails": [
                            {"BlockContent": "LBUDWDTE2T1778301", "BlockConfidence": 96},
                            {"BlockContent": "金戈150-409D5", "BlockConfidence": 99},
                            {"BlockContent": "颜色银白", "BlockConfidence": 95},
                            {"BlockContent": "日期：", "BlockConfidence": 97},
                            {"BlockContent": "2026-05-16", "BlockConfidence": 99},
                        ]
                    }
                }
            ],
        }
    )

    assert extraction.raw_frame_number == "LBUDWDTE2T1778301"
    assert extraction.model_name == "金戈150-409D5"
    assert extraction.color == "银白"
    assert extraction.label_date == "2026-05-16"
    assert extraction.confidence == 96


def test_assistant_parses_vehicle_label_from_aliyun_sdk_model_result():
    class FakeSdkModel:
        def to_map(self):
            return {
                "Content": "LBUDWDTE2T1778301 金戈150-409D5 回 颜色银白 产线223403 日期： 2026-05-16 ",
                "SubImages": [
                    {
                        "BlockInfo": {
                            "BlockDetails": [
                                {"BlockContent": "LBUDWDTE2T1778301", "BlockConfidence": 96},
                                {"BlockContent": "金戈150-409D5", "BlockConfidence": 99},
                                {"BlockContent": "颜色银白", "BlockConfidence": 95},
                            ]
                        }
                    }
                ],
            }

    extraction = stock_in_agent_service._build_label_extraction_from_ocr_data(
        stock_in_agent_service._parse_ocr_response_data(FakeSdkModel())
    )

    assert extraction.raw_frame_number == "LBUDWDTE2T1778301"
    assert extraction.model_name == "金戈150-409D5"
    assert extraction.color == "银白"
