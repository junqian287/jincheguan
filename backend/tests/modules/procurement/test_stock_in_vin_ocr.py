from datetime import datetime, timezone
import uuid

import pytest

from app.modules.admin.application.company_settings_service import ensure_company_settings
from app.modules.procurement.application import vin_ocr_service
from app.modules.procurement.application.vin_ocr_service import (
    VinOcrAssistantProviderResult,
    VinOcrProviderResult,
)
from app.modules.catalog.domain.vehicle import Vehicle, VehicleSKU
from app.modules.procurement.domain.stock_in import StockInOrder, VehicleUnit
from app.shared.security.secret_crypto import encrypt_secret_value


def _add_vehicle_with_sku(db_session, *, owner_user_id: uuid.UUID, model_name: str) -> tuple[uuid.UUID, uuid.UUID]:
    vehicle_id = uuid.uuid4()
    sku_id = uuid.uuid4()
    db_session.add(
        Vehicle(
            id=vehicle_id,
            owner_user_id=owner_user_id,
            product_type="整车",
            brand="测试品牌",
            model_name=model_name,
            model_name_normalized=model_name.upper(),
            vehicle_category="三轮车",
            vehicle_type="三开",
            status="在售",
        )
    )
    db_session.add(
        VehicleSKU(
            id=sku_id,
            vehicle_id=vehicle_id,
            color="白色",
            stock=1,
        )
    )
    return vehicle_id, sku_id


def _fake_recognize(raw_vin: str | None, *, confidence: float | None = 96.0):
    def recognize(self, image_bytes: bytes) -> VinOcrProviderResult:
        assert image_bytes
        return VinOcrProviderResult(
            request_id="test-request-id",
            raw_vin=raw_vin,
            confidence=confidence,
            raw_data={},
        )

    return recognize


@pytest.mark.asyncio
async def test_stock_in_vin_ocr_normalizes_and_marks_usable(client, monkeypatch):
    monkeypatch.setattr(
        vin_ocr_service.AliyunVinOcrClient,
        "recognize",
        _fake_recognize(" l6j-00000000000001 "),
    )

    res = await client.post(
        "/api/v1/stock-in-orders/vin-ocr/recognize",
        files={"file": ("vin.jpg", b"image-bytes", "image/jpeg")},
    )

    assert res.status_code == 200
    body = res.json()
    assert body["raw_vin"] == " l6j-00000000000001 "
    assert body["normalized_vin"] == "L6J00000000000001"
    assert body["confidence"] == 96.0
    assert body["is_duplicate"] is False
    assert body["can_apply"] is True
    assert body["needs_review"] is False
    assert body["warnings"] == []


@pytest.mark.asyncio
async def test_stock_in_vin_ocr_flags_existing_frame_number(client, db_session, monkeypatch):
    frame_number = "L6J00000000000002"
    order_id = uuid.uuid4()
    owner_user_id = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")
    vehicle_id, sku_id = _add_vehicle_with_sku(
        db_session,
        owner_user_id=owner_user_id,
        model_name="VIN OCR 重复测试车型",
    )
    db_session.add(
        StockInOrder(
            id=order_id,
            owner_user_id=owner_user_id,
            order_no="RK202605200001",
            status="已入库",
            inbound_at=datetime.now(timezone.utc),
            supplier_name="测试供应商",
            handler_name="陈学文",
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
            order_no="RK202605200001",
            vehicle_name="测试车型",
            sku_color="白色",
            supplier_name="测试供应商",
            handler_name="陈学文",
            warehouse_name="主仓库",
            inbound_at=datetime.now(timezone.utc),
            status="in_stock",
        )
    )
    await db_session.commit()

    monkeypatch.setattr(
        vin_ocr_service.AliyunVinOcrClient,
        "recognize",
        _fake_recognize(frame_number),
    )

    res = await client.post(
        "/api/v1/stock-in-orders/vin-ocr/recognize",
        files={"file": ("vin.png", b"image-bytes", "image/png")},
    )

    assert res.status_code == 200
    body = res.json()
    assert body["normalized_vin"] == frame_number
    assert body["is_duplicate"] is True
    assert body["duplicate_order_no"] == "RK202605200001"
    assert body["can_apply"] is False
    assert body["needs_review"] is True
    assert "车架号已存在，请勿重复入库" in body["warnings"]


@pytest.mark.asyncio
async def test_stock_in_vin_ocr_does_not_reveal_other_tenant_frame_number(
    client,
    db_session,
    monkeypatch,
):
    frame_number = "L6J00000000000005"
    order_id = uuid.uuid4()
    other_owner_user_id = uuid.uuid4()
    vehicle_id, sku_id = _add_vehicle_with_sku(
        db_session,
        owner_user_id=other_owner_user_id,
        model_name="VIN OCR 其他租户车型",
    )
    db_session.add(
        StockInOrder(
            id=order_id,
            owner_user_id=other_owner_user_id,
            order_no="RK202605200099",
            status="已入库",
            inbound_at=datetime.now(timezone.utc),
            supplier_name="其他租户供应商",
            handler_name="其他租户经办人",
            warehouse_name="其他租户仓库",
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
            order_no="RK202605200099",
            vehicle_name="其他租户车型",
            sku_color="白色",
            supplier_name="其他租户供应商",
            handler_name="其他租户经办人",
            warehouse_name="其他租户仓库",
            inbound_at=datetime.now(timezone.utc),
            status="in_stock",
        )
    )
    await db_session.commit()

    monkeypatch.setattr(
        vin_ocr_service.AliyunVinOcrClient,
        "recognize",
        _fake_recognize(frame_number),
    )

    res = await client.post(
        "/api/v1/stock-in-orders/vin-ocr/recognize",
        files={"file": ("vin.png", b"image-bytes", "image/png")},
    )

    assert res.status_code == 200
    body = res.json()
    assert body["normalized_vin"] == frame_number
    assert body["is_duplicate"] is False
    assert body["duplicate_order_no"] is None
    assert body["can_apply"] is True
    assert body["warnings"] == []


@pytest.mark.asyncio
async def test_stock_in_vin_ocr_rejects_non_image(client, monkeypatch):
    monkeypatch.setattr(
        vin_ocr_service.AliyunVinOcrClient,
        "recognize",
        _fake_recognize("L6J00000000000003"),
    )

    res = await client.post(
        "/api/v1/stock-in-orders/vin-ocr/recognize",
        files={"file": ("vin.txt", b"not-image", "text/plain")},
    )

    assert res.status_code == 400
    assert res.json()["detail"] == "仅支持 JPG、PNG、WebP、BMP、GIF 或 TIFF 图片"


@pytest.mark.asyncio
async def test_stock_in_vin_ocr_flags_missing_result(client, monkeypatch):
    monkeypatch.setattr(vin_ocr_service.settings, "DASHSCOPE_API_KEY", None)
    monkeypatch.setattr(
        vin_ocr_service.AliyunVinOcrClient,
        "recognize",
        _fake_recognize(None),
    )

    res = await client.post(
        "/api/v1/stock-in-orders/vin-ocr/recognize",
        files={"file": ("vin.webp", b"image-bytes", "image/webp")},
    )

    assert res.status_code == 200
    body = res.json()
    assert body["normalized_vin"] is None
    assert body["can_apply"] is False
    assert body["needs_review"] is True
    assert body["warnings"] == ["未识别到车架号"]
    assert body["assistant_result"] is None


@pytest.mark.asyncio
async def test_stock_in_vin_ocr_uses_assistant_for_visual_review(client, db_session, monkeypatch):
    async def review(self, **kwargs) -> VinOcrAssistantProviderResult:
        assert kwargs["ocr_warnings"] == ["未识别到车架号"]
        return VinOcrAssistantProviderResult(
            request_id="assistant-request-id",
            raw_text='{"suggested_vin":"L6J00000000000004","confidence":91,"warnings":[]}',
            suggested_vin="L6J00000000000004",
            confidence=91.0,
            warnings=[],
        )

    owner_user_id = uuid.UUID("4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100")
    settings_item = await ensure_company_settings(db_session, owner_user_id=owner_user_id)
    settings_item.assistant_api_key_cipher = encrypt_secret_value("test-key")
    await db_session.flush()

    monkeypatch.setattr(vin_ocr_service.settings, "VIN_OCR_ASSIST_ENABLED", True)
    monkeypatch.setattr(vin_ocr_service.settings, "VIN_OCR_ASSIST_MODEL", "qwen3-vl-plus")
    monkeypatch.setattr(
        vin_ocr_service.AliyunVinOcrClient,
        "recognize",
        _fake_recognize(None),
    )
    monkeypatch.setattr(vin_ocr_service.DashScopeVinAssistantClient, "review", review)

    res = await client.post(
        "/api/v1/stock-in-orders/vin-ocr/recognize",
        files={"file": ("vin.jpg", b"image-bytes", "image/jpeg")},
    )

    assert res.status_code == 200
    body = res.json()
    assert body["normalized_vin"] is None
    assert body["can_apply"] is False
    assert body["assistant_result"]["model"] == "qwen3-vl-plus"
    assert body["assistant_result"]["request_id"] == "assistant-request-id"
    assert body["assistant_result"]["normalized_vin"] == "L6J00000000000004"
    assert body["assistant_result"]["confidence"] == 91.0
    assert body["assistant_result"]["can_apply"] is True
    assert body["assistant_result"]["needs_review"] is False
