import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.db.database import get_db
from app.modules.catalog.contracts.vehicle import (
    StockStatsOut,
    VehicleCreate,
    VehicleListResponse,
    VehicleOut,
    VehicleSkuStocktakeInput,
    VehicleUnitLookupOut,
    VehicleUnitTransferInput,
    VehicleUnitsOut,
    VehicleTypeOrderItem,
    VehicleTypeOrderUpdateItem,
    VehicleUpdate,
)
from app.modules.catalog.application.vehicle_service import (
    ProductTypeFilter,
    StatusFilter,
    StockFilter,
    VehicleService,
)
from app.modules.identity.application.auth_service import ManageInventoryDep, require_any_permission
from app.modules.identity.domain.user import User

router = APIRouter(prefix="/vehicles", tags=["vehicles"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManageInventoryDep) -> VehicleService:
    return VehicleService(db, current_user)


ServiceDep = Annotated[VehicleService, Depends(get_service)]
FrameLookupUserDep = Annotated[
    User,
    Depends(
        require_any_permission(
            "inventory.manage",
            "sales.manage",
            "purchase.manage",
            "purchase.submit",
            "purchase.approve",
            "inspection.manage",
        )
    ),
]


def get_frame_lookup_service(db: DbDep, current_user: FrameLookupUserDep) -> VehicleService:
    return VehicleService(db, current_user)


FrameLookupServiceDep = Annotated[VehicleService, Depends(get_frame_lookup_service)]


@router.get("", response_model=VehicleListResponse)
async def list_vehicles(
    service: ServiceDep,
    brand: str | None = Query(None, description="品牌，传 '全部' 或留空表示不过滤"),
    product_type: ProductTypeFilter = Query("整车", description="商品类型：整车/电池/配件"),
    status: StatusFilter = Query("全部"),
    vehicle_category: str | None = Query(None, description="车辆大类：两轮车/三轮车"),
    vehicle_type: str | None = Query(None),
    stock_status: StockFilter = Query("全部"),
    search: str | None = Query(None, description="按商品名称、规格或所属车型搜索"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> VehicleListResponse:
    return await service.list_vehicles(
        brand=brand,
        product_type=product_type,
        status=status,
        vehicle_category=vehicle_category,
        vehicle_type=vehicle_type,
        stock_status=stock_status,
        search=search,
        skip=skip,
        limit=limit,
    )


@router.get("/stats", response_model=StockStatsOut)
async def get_stock_stats(service: ServiceDep) -> StockStatsOut:
    return await service.get_stock_stats()


@router.get("/brands", response_model=list[str])
async def list_brands(
    service: ServiceDep,
    product_type: ProductTypeFilter = Query("整车", description="商品类型：整车/电池/配件"),
) -> list[str]:
    return await service.list_brands(product_type=product_type)


@router.get("/type-orders", response_model=list[VehicleTypeOrderItem])
async def list_vehicle_type_orders(service: ServiceDep) -> list[VehicleTypeOrderItem]:
    return await service.list_vehicle_type_orders()


@router.get("/units/by-frame", response_model=VehicleUnitLookupOut)
async def get_vehicle_unit_by_frame_number(
    service: FrameLookupServiceDep,
    frame_number: str = Query(..., min_length=1, description="车架号"),
) -> VehicleUnitLookupOut:
    return await service.get_vehicle_unit_by_frame_number(frame_number)


@router.get("/{vehicle_id}/units", response_model=VehicleUnitsOut)
async def get_vehicle_units(vehicle_id: uuid.UUID, service: ServiceDep) -> VehicleUnitsOut:
    return await service.get_vehicle_units(vehicle_id)


@router.post("/{vehicle_id}/units/transfer", response_model=VehicleUnitsOut)
async def transfer_vehicle_units(
    vehicle_id: uuid.UUID,
    data: VehicleUnitTransferInput,
    service: ServiceDep,
) -> VehicleUnitsOut:
    return await service.transfer_vehicle_units(vehicle_id, data)


@router.post("/{vehicle_id}/stocktake", response_model=VehicleUnitsOut)
async def stocktake_vehicle_sku(
    vehicle_id: uuid.UUID,
    data: VehicleSkuStocktakeInput,
    service: ServiceDep,
) -> VehicleUnitsOut:
    return await service.stocktake_vehicle_sku(vehicle_id, data)


@router.put("/type-orders", response_model=list[VehicleTypeOrderItem])
async def update_vehicle_type_orders(
    data: list[VehicleTypeOrderUpdateItem], service: ServiceDep
) -> list[VehicleTypeOrderItem]:
    try:
        return await service.update_vehicle_type_orders(data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{vehicle_id}", response_model=VehicleOut)
async def get_vehicle(vehicle_id: uuid.UUID, service: ServiceDep) -> VehicleOut:
    return await service.get_vehicle(vehicle_id)


@router.post("", response_model=VehicleOut, status_code=201)
async def create_vehicle(data: VehicleCreate, service: ServiceDep) -> VehicleOut:
    return await service.create_vehicle(data)


@router.put("/{vehicle_id}", response_model=VehicleOut)
async def update_vehicle(
    vehicle_id: uuid.UUID, data: VehicleUpdate, service: ServiceDep
) -> VehicleOut:
    return await service.update_vehicle(vehicle_id, data)


@router.delete("/{vehicle_id}", status_code=204)
async def delete_vehicle(vehicle_id: uuid.UUID, service: ServiceDep) -> None:
    await service.delete_vehicle(vehicle_id)
