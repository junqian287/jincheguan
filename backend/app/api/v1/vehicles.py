import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.vehicle import (
    StockAdjustRequest,
    StockStatsOut,
    VehicleCreate,
    VehicleListResponse,
    VehicleOut,
    VehicleTypeOrderItem,
    VehicleTypeOrderUpdateItem,
    VehicleUpdate,
)
from app.services.vehicle_service import StockFilter, StatusFilter, VehicleService

router = APIRouter(prefix="/vehicles", tags=["vehicles"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep) -> VehicleService:
    return VehicleService(db)


ServiceDep = Annotated[VehicleService, Depends(get_service)]


@router.get("", response_model=VehicleListResponse)
async def list_vehicles(
    service: ServiceDep,
    brand: str | None = Query(None, description="品牌，传 '全部' 或留空表示不过滤"),
    status: StatusFilter = Query("全部"),
    vehicle_category: str | None = Query(None, description="车辆大类：两轮车/三轮车"),
    vehicle_type: str | None = Query(None),
    stock_status: StockFilter = Query("全部"),
    search: str | None = Query(None, description="按车型名称搜索"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> VehicleListResponse:
    return await service.list_vehicles(
        brand=brand,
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


@router.post("/adjust-stock", response_model=VehicleOut)
async def adjust_stock(data: StockAdjustRequest, service: ServiceDep) -> VehicleOut:
    try:
        return await service.adjust_stock(data.sku_id, data.delta)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/brands", response_model=list[str])
async def list_brands(service: ServiceDep) -> list[str]:
    return await service.list_brands()


@router.get("/type-orders", response_model=list[VehicleTypeOrderItem])
async def list_vehicle_type_orders(service: ServiceDep) -> list[VehicleTypeOrderItem]:
    return await service.list_vehicle_type_orders()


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
