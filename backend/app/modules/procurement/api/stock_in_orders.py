import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Body, Depends, File, Form, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.web.date_range import to_business_day_end, to_business_day_start
from app.shared.web.idempotency import IdempotencyKeyDep
from app.shared.db.database import get_db
from app.modules.procurement.contracts.stock_in import (
    StockInMetaOut,
    StockInOrderDetailOut,
    StockInOrderListResponse,
    StockInProductOption,
    StockInOrderUpsert,
    StockInRejectIn,
    StockInStatsOut,
    StockInVehicleOption,
)
from app.modules.procurement.contracts.mobile_label_recognition import (
    MobileLabelCreateProductIn,
    MobileLabelProductMatch,
    MobileLabelRecognizeResult,
)
from app.modules.procurement.contracts.vin_ocr import StockInVinOcrResult
from app.modules.identity.application.auth_service import (
    AccessStockInDep,
    ApproveStockInDep,
    SubmitStockInDep,
)
from app.modules.procurement.application.mobile_label_recognition_service import (
    MobileLabelRecognitionService,
    parse_current_batch_frame_numbers,
)
from app.modules.procurement.application.stock_in_service import StockInService
from app.modules.procurement.application.vin_ocr_service import (
    StockInVinOcrService,
    read_vin_ocr_image_bytes,
)

router = APIRouter(prefix="/stock-in-orders", tags=["stock-in-orders"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: AccessStockInDep) -> StockInService:
    return StockInService(db, current_user)


def get_submit_service(db: DbDep, current_user: SubmitStockInDep) -> StockInService:
    return StockInService(db, current_user)


def get_approve_service(db: DbDep, current_user: ApproveStockInDep) -> StockInService:
    return StockInService(db, current_user)


def get_vin_ocr_service(db: DbDep, current_user: SubmitStockInDep) -> StockInVinOcrService:
    return StockInVinOcrService(db, current_user)


def get_mobile_label_recognition_service(
    db: DbDep, current_user: SubmitStockInDep
) -> MobileLabelRecognitionService:
    return MobileLabelRecognitionService(db, current_user)


ServiceDep = Annotated[StockInService, Depends(get_service)]
SubmitServiceDep = Annotated[StockInService, Depends(get_submit_service)]
ApproveServiceDep = Annotated[StockInService, Depends(get_approve_service)]
VinOcrServiceDep = Annotated[StockInVinOcrService, Depends(get_vin_ocr_service)]
MobileLabelRecognitionServiceDep = Annotated[
    MobileLabelRecognitionService,
    Depends(get_mobile_label_recognition_service),
]

@router.get("", response_model=StockInOrderListResponse)
async def list_stock_in_orders(
    service: ServiceDep,
    status: str | None = Query(None),
    supplier_name: str | None = Query(None),
    search: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> StockInOrderListResponse:
    return await service.list_orders(
        status=status,
        supplier_name=supplier_name,
        search=search,
        start_date=to_business_day_start(start_date),
        end_date=to_business_day_end(end_date),
        skip=skip,
        limit=limit,
    )


@router.get("/stats", response_model=StockInStatsOut)
async def get_stock_in_stats(service: ServiceDep) -> StockInStatsOut:
    return await service.get_stats()


@router.get("/meta", response_model=StockInMetaOut)
async def get_stock_in_meta(service: ServiceDep) -> StockInMetaOut:
    return await service.get_meta()


@router.get("/vehicle-options", response_model=list[StockInVehicleOption])
async def list_stock_in_vehicle_options(
    service: ServiceDep,
    search: str | None = Query(None),
    limit: int = Query(300, ge=1, le=500),
) -> list[StockInVehicleOption]:
    return await service.list_vehicle_options(search=search, limit=limit)


@router.get("/product-options", response_model=list[StockInProductOption])
async def list_stock_in_product_options(
    service: ServiceDep,
    vehicle_id: uuid.UUID = Query(...),
) -> list[StockInProductOption]:
    return await service.list_product_options(vehicle_id)


@router.post("/vin-ocr/recognize", response_model=StockInVinOcrResult)
async def recognize_stock_in_vin(
    service: VinOcrServiceDep,
    file: UploadFile = File(..., description="车架号照片"),
) -> StockInVinOcrResult:
    content_type = (file.content_type or "").strip().lower()
    image_bytes = await read_vin_ocr_image_bytes(
        filename=file.filename,
        content_type=content_type,
        read_chunk=file.read,
    )
    return await service.recognize(image_bytes, content_type=content_type)


@router.post("/mobile-label/recognize", response_model=MobileLabelRecognizeResult)
async def recognize_mobile_stock_in_label(
    service: MobileLabelRecognitionServiceDep,
    file: UploadFile = File(..., description="车辆标签照片"),
    current_batch_frame_numbers: str | None = Form(default=None),
) -> MobileLabelRecognizeResult:
    content_type = (file.content_type or "").strip().lower()
    image_bytes = await read_vin_ocr_image_bytes(
        filename=file.filename,
        content_type=content_type,
        read_chunk=file.read,
    )
    return await service.recognize(
        image_bytes=image_bytes,
        content_type=content_type,
        current_batch_frame_numbers=parse_current_batch_frame_numbers(
            current_batch_frame_numbers
        ),
    )


@router.post("/mobile-label/create-product", response_model=MobileLabelProductMatch)
async def create_mobile_stock_in_label_product(
    data: MobileLabelCreateProductIn,
    service: MobileLabelRecognitionServiceDep,
) -> MobileLabelProductMatch:
    return await service.create_product(data)


@router.post("", response_model=StockInOrderDetailOut, status_code=201)
async def create_stock_in_draft(
    data: StockInOrderUpsert, service: SubmitServiceDep
) -> StockInOrderDetailOut:
    return await service.create_draft(data)


@router.post("/confirm", response_model=StockInOrderDetailOut, status_code=201)
async def confirm_new_stock_in_order(
    data: StockInOrderUpsert,
    service: ApproveServiceDep,
    idempotency_key: IdempotencyKeyDep = None,
) -> StockInOrderDetailOut:
    return await service.confirm_new(data, idempotency_key=idempotency_key)


@router.get("/{order_id}", response_model=StockInOrderDetailOut)
async def get_stock_in_order(
    order_id: uuid.UUID, service: ServiceDep
) -> StockInOrderDetailOut:
    return await service.get_order(order_id)


@router.put("/{order_id}", response_model=StockInOrderDetailOut)
async def update_stock_in_draft(
    order_id: uuid.UUID, data: StockInOrderUpsert, service: SubmitServiceDep
) -> StockInOrderDetailOut:
    return await service.update_draft(order_id, data)


@router.post("/{order_id}/submit", response_model=StockInOrderDetailOut)
async def submit_stock_in_for_approval(
    order_id: uuid.UUID, service: SubmitServiceDep
) -> StockInOrderDetailOut:
    return await service.submit_for_approval(order_id)


@router.post("/{order_id}/approve", response_model=StockInOrderDetailOut)
async def approve_stock_in_order(
    order_id: uuid.UUID,
    data: StockInOrderUpsert,
    service: ApproveServiceDep,
    idempotency_key: IdempotencyKeyDep = None,
) -> StockInOrderDetailOut:
    return await service.approve_pending(order_id, data, idempotency_key=idempotency_key)


@router.post("/{order_id}/reject", response_model=StockInOrderDetailOut)
async def reject_stock_in_order(
    order_id: uuid.UUID, data: StockInRejectIn, service: ApproveServiceDep
) -> StockInOrderDetailOut:
    return await service.reject_pending(order_id, data.reason)


@router.post("/{order_id}/confirm", response_model=StockInOrderDetailOut)
async def confirm_existing_stock_in_order(
    order_id: uuid.UUID,
    service: ApproveServiceDep,
    idempotency_key: IdempotencyKeyDep = None,
    data: StockInOrderUpsert | None = Body(default=None),
) -> StockInOrderDetailOut:
    return await service.confirm_existing(order_id, data, idempotency_key=idempotency_key)


@router.post("/{order_id}/void", response_model=StockInOrderDetailOut)
async def void_stock_in_order(order_id: uuid.UUID, service: ApproveServiceDep) -> StockInOrderDetailOut:
    return await service.void_confirmed(order_id)


@router.delete("/{order_id}", status_code=204)
async def delete_stock_in_draft(order_id: uuid.UUID, service: SubmitServiceDep) -> None:
    await service.delete_draft(order_id)
