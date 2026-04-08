from fastapi import APIRouter

from app.api.v1.stock_in_orders import router as stock_in_orders_router
from app.api.v1.upload import router as upload_router
from app.api.v1.vehicles import router as vehicles_router

api_router = APIRouter()
api_router.include_router(vehicles_router)
api_router.include_router(stock_in_orders_router)
api_router.include_router(upload_router)
