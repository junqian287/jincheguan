from datetime import datetime, timezone
import uuid

import pytest
from sqlalchemy import select

from app.modules.admin.application.company_settings_service import ensure_company_settings
from app.modules.catalog.domain.brand import Brand
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.procurement.application import mobile_label_model_client
from app.modules.procurement.domain.stock_in import StockInOrder, VehicleUnit
from app.shared.security.secret_crypto import encrypt_secret_value


OWNER_USER_ID = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")


def _add_vehicle_with_sku(
    db_session,
    *,
    owner_user_id: uuid.UUID = OWNER_USER_ID,
    brand: str = "金彭",
    model_name: str = "红果PRO",
    color: str = "红色",
    vehicle_category: str = "两轮车",
) -> tuple[uuid.UUID, uuid.UUID]:
    vehicle_id = uuid.uuid4()
    sku_id = uuid.uuid4()
    db_session.add(
        Vehicle(
            id=vehicle_id,
            owner_user_id=owner_user_id,
            product_type="整车",
            brand=brand,
            model_name=model_name,
            model_name_normalized=" ".join(model_name.strip().split()).casefold(),
            vehicle_category=vehicle_category,
            status="在售",
            cost_price=3200,
        )
    )
    db_session.add(
        VehicleSKU(
            id=sku_id,
            vehicle_id=vehicle_id,
            color=color,
            stock=0,
        )
    )
    return vehicle_id, sku_id


def _add_brand(db_session, *, owner_user_id: uuid.UUID = OWNER_USER_ID, name: str = "金彭") -> None:
    db_session.add(
        Brand(
            owner_user_id=owner_user_id,
            name=name,
            name_normalized=name.casefold(),
            status="启用",
        )
    )


async def _configure_model_key(db_session, *, model: str | None = "qwen3-vl-plus") -> None:
    settings_item = await ensure_company_settings(db_session, owner_user_id=OWNER_USER_ID)
    settings_item.assistant_api_key_cipher = encrypt_secret_value("test-model-key")
    settings_item.assistant_provider = "dashscope"
    settings_item.assistant_model = model
    await db_session.flush()


def _fake_recognize(payload: dict):
    async def recognize(self, *, image_bytes: bytes, content_type: str):
        assert image_bytes == b"label-image"
        assert content_type == "image/jpeg"
        return mobile_label_model_client.MobileLabelModelResult(
            request_id="model-request-id",
            raw_text=payload.get("raw_text"),
            fields=payload.get("fields", {}),
            confidence=payload.get("confidence", {}),
            corrections=payload.get("corrections", []),
            warnings=payload.get("warnings", []),
        )

    return recognize


@pytest.mark.asyncio
async def test_mobile_label_recognition_matches_existing_sku(client, db_session, monkeypatch):
    vehicle_id, sku_id = _add_vehicle_with_sku(db_session)
    await _configure_model_key(db_session)
    await db_session.commit()

    monkeypatch.setattr(
        mobile_label_model_client.MobileLabelModelClient,
        "recognize",
        _fake_recognize(
            {
                "raw_text": "金彭 红果PRO 红色 L6J12345678901234",
                "fields": {
                    "brand": "金彭",
                    "model_name": "红果PRO",
                    "color": "红色",
                    "frame_number": "l6j-12345678901234",
                },
                "confidence": {
                    "brand": 0.95,
                    "model_name": 0.94,
                    "color": 0.93,
                    "frame_number": 0.98,
                },
            }
        ),
    )

    res = await client.post(
        "/api/v1/stock-in-orders/mobile-label/recognize",
        files={"file": ("label.jpg", b"label-image", "image/jpeg")},
    )

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "matched"
    assert body["provider"] == "dashscope"
    assert body["model"] == "qwen3-vl-plus"
    assert body["request_id"] == "model-request-id"
    assert body["fields"]["frame_number"] == "L6J12345678901234"
    assert body["matched_product"]["vehicle_id"] == str(vehicle_id)
    assert body["matched_product"]["sku_id"] == str(sku_id)
    assert body["matched_product"]["model_name"] == "红果PRO"
    assert body["matched_product"]["color"] == "红色"
    assert body["warnings"] == []


@pytest.mark.asyncio
async def test_mobile_label_recognition_ignores_provider_brand_for_matching(
    client,
    db_session,
    monkeypatch,
):
    vehicle_id, sku_id = _add_vehicle_with_sku(
        db_session, brand="金彭", model_name="同名车", color="红色"
    )
    await _configure_model_key(db_session)
    await db_session.commit()

    monkeypatch.setattr(
        mobile_label_model_client.MobileLabelModelClient,
        "recognize",
        _fake_recognize(
            {
                "raw_text": "雅迪 同名车 红色 L6J12345678901238",
                "fields": {
                    "brand": "雅迪",
                    "model_name": "同名车",
                    "color": "红色",
                    "frame_number": "L6J12345678901238",
                },
                "confidence": {
                    "brand": 0.96,
                    "model_name": 0.95,
                    "color": 0.93,
                    "frame_number": 0.98,
                },
            }
        ),
    )

    res = await client.post(
        "/api/v1/stock-in-orders/mobile-label/recognize",
        files={"file": ("label.jpg", b"label-image", "image/jpeg")},
    )

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "matched"
    assert body["fields"]["brand"] is None
    assert body["matched_product"]["vehicle_id"] == str(vehicle_id)
    assert body["matched_product"]["sku_id"] == str(sku_id)
    assert body["matched_product"]["brand"] == "金彭"


@pytest.mark.asyncio
async def test_mobile_label_recognition_repairs_model_name_split_into_brand(
    client,
    db_session,
    monkeypatch,
):
    model_name = "豆奇2MAXBW4086-IBK尊享版-TS"
    vehicle_id, sku_id = _add_vehicle_with_sku(
        db_session,
        brand="金彭",
        model_name=model_name,
        color="薰衣草紫/芳草白",
    )
    await _configure_model_key(db_session)
    await db_session.commit()

    monkeypatch.setattr(
        mobile_label_model_client.MobileLabelModelClient,
        "recognize",
        _fake_recognize(
            {
                "raw_text": "LBUCWDTB9T1016682\n豆奇2MAXBW4086-IBK尊享版-TS\n颜色 薰衣草紫/芳草白",
                "fields": {
                    "brand": "豆奇2",
                    "model_name": "MAXBW4086-IBK尊享版-TS",
                    "color": "薰衣草紫/芳草白",
                    "frame_number": "LBUCWDTB9T1016682",
                },
                "confidence": {
                    "brand": 0.7,
                    "model_name": 0.92,
                    "color": 0.94,
                    "frame_number": 0.98,
                },
            }
        ),
    )

    res = await client.post(
        "/api/v1/stock-in-orders/mobile-label/recognize",
        files={"file": ("label.jpg", b"label-image", "image/jpeg")},
    )

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "matched"
    assert body["fields"]["brand"] is None
    assert body["fields"]["model_name"] == model_name
    assert body["fields"]["color"] == "薰衣草紫/芳草白"
    assert body["fields"]["frame_number"] == "LBUCWDTB9T1016682"
    assert body["matched_product"]["vehicle_id"] == str(vehicle_id)
    assert body["matched_product"]["sku_id"] == str(sku_id)


@pytest.mark.asyncio
async def test_mobile_label_recognition_requires_confirmation_for_model_corrections(
    client,
    db_session,
    monkeypatch,
):
    _add_vehicle_with_sku(db_session, model_name="红果PLUS")
    await _configure_model_key(db_session)
    await db_session.commit()

    monkeypatch.setattr(
        mobile_label_model_client.MobileLabelModelClient,
        "recognize",
        _fake_recognize(
            {
                "raw_text": "金彭 红果PLVS 红色 L6J12345678901235",
                "fields": {
                    "brand": "金彭",
                    "model_name": "红果PLUS",
                    "color": "红色",
                    "frame_number": "L6J12345678901235",
                },
                "confidence": {
                    "brand": 0.91,
                    "model_name": 0.88,
                    "color": 0.93,
                    "frame_number": 0.98,
                },
                "corrections": ["图片中车型疑似为红果PLVS，结合可见文字纠正为红果PLUS"],
            }
        ),
    )

    res = await client.post(
        "/api/v1/stock-in-orders/mobile-label/recognize",
        files={"file": ("label.jpg", b"label-image", "image/jpeg")},
    )

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "needs_confirm"
    assert body["matched_product"]["model_name"] == "红果PLUS"
    assert body["corrections"] == ["图片中车型疑似为红果PLVS，结合可见文字纠正为红果PLUS"]
    assert "模型做了纠错，请人工确认" in body["warnings"]


@pytest.mark.asyncio
async def test_mobile_label_recognition_flags_existing_frame_number(
    client,
    db_session,
    monkeypatch,
):
    frame_number = "L6J12345678901236"
    vehicle_id, sku_id = _add_vehicle_with_sku(db_session, model_name="重复测试车")
    order_id = uuid.uuid4()
    db_session.add(
        StockInOrder(
            id=order_id,
            owner_user_id=OWNER_USER_ID,
            order_no="RK202606300001",
            status="已入库",
            inbound_at=datetime.now(timezone.utc),
            supplier_name="测试供应商",
            handler_name="测试经办人",
            warehouse_name="主仓库",
            total_vehicle_types=1,
            total_quantity=1,
            total_amount=3200,
            confirmed_at=datetime.now(timezone.utc),
        )
    )
    db_session.add(
        VehicleUnit(
            frame_number=frame_number,
            vehicle_id=vehicle_id,
            sku_id=sku_id,
            order_id=order_id,
            order_no="RK202606300001",
            vehicle_name="重复测试车",
            sku_color="红色",
            supplier_name="测试供应商",
            handler_name="测试经办人",
            warehouse_name="主仓库",
            inbound_at=datetime.now(timezone.utc),
            status="in_stock",
        )
    )
    await _configure_model_key(db_session)
    await db_session.commit()

    monkeypatch.setattr(
        mobile_label_model_client.MobileLabelModelClient,
        "recognize",
        _fake_recognize(
            {
                "raw_text": "金彭 重复测试车 红色 L6J12345678901236",
                "fields": {
                    "brand": "金彭",
                    "model_name": "重复测试车",
                    "color": "红色",
                    "frame_number": frame_number,
                },
                "confidence": {
                    "brand": 0.95,
                    "model_name": 0.94,
                    "color": 0.93,
                    "frame_number": 0.99,
                },
            }
        ),
    )

    res = await client.post(
        "/api/v1/stock-in-orders/mobile-label/recognize",
        files={"file": ("label.jpg", b"label-image", "image/jpeg")},
    )

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "duplicate_frame"
    assert body["fields"]["frame_number"] == frame_number
    assert body["matched_product"]["sku_id"] == str(sku_id)
    assert "车架号已存在，请勿重复入库" in body["warnings"]


@pytest.mark.asyncio
async def test_mobile_label_create_product_creates_vehicle_and_sku(client, db_session):
    _add_brand(db_session, name="临时品牌")
    await db_session.commit()

    res = await client.post(
        "/api/v1/stock-in-orders/mobile-label/create-product",
        json={
            "brand": "临时品牌",
            "model_name": "现场新车",
            "vehicle_category": "两轮车",
            "vehicle_type": None,
            "battery_spec": "60V",
            "motor_power": 800,
            "color": "蓝色",
            "cost_price": "3100.00",
        },
    )

    assert res.status_code == 200
    body = res.json()
    assert body["brand"] == "临时品牌"
    assert body["model_name"] == "现场新车"
    assert body["vehicle_category"] == "两轮车"
    assert body["color"] == "蓝色"
    assert body["default_unit_cost"] == "3100.00"
    vehicle = await db_session.scalar(
        select(Vehicle).where(Vehicle.id == uuid.UUID(body["vehicle_id"]))
    )
    assert vehicle is not None
    assert vehicle.motor_power == 800


@pytest.mark.asyncio
async def test_mobile_label_recognition_defaults_to_vision_model_when_model_not_set(
    client,
    db_session,
    monkeypatch,
):
    _add_vehicle_with_sku(db_session, model_name="默认视觉模型车")
    await _configure_model_key(db_session, model=None)
    await db_session.commit()

    monkeypatch.setattr(
        mobile_label_model_client.MobileLabelModelClient,
        "recognize",
        _fake_recognize(
            {
                "raw_text": "金彭 默认视觉模型车 红色 L6J12345678901237",
                "fields": {
                    "brand": "金彭",
                    "model_name": "默认视觉模型车",
                    "color": "红色",
                    "frame_number": "L6J12345678901237",
                },
                "confidence": {
                    "brand": 0.95,
                    "model_name": 0.94,
                    "color": 0.93,
                    "frame_number": 0.99,
                },
            }
        ),
    )

    res = await client.post(
        "/api/v1/stock-in-orders/mobile-label/recognize",
        files={"file": ("label.jpg", b"label-image", "image/jpeg")},
    )

    assert res.status_code == 200
    assert res.json()["model"] == "qwen3-vl-plus"
