from fastapi import APIRouter
from fastapi import Depends

from app.api.v1.accounts import router as accounts_router
from app.api.v1.audit_logs import router as audit_logs_router
from app.api.v1.auth import router as auth_router
from app.api.v1.company_settings import router as company_settings_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.financial_records import router as financial_records_router
from app.api.v1.navigation import router as navigation_router
from app.api.v1.purchase_orders import router as purchase_orders_router
from app.api.v1.purchase_exchange_orders import router as purchase_exchange_orders_router
from app.api.v1.purchase_return_orders import router as purchase_return_orders_router
from app.api.v1.sales_exchange_orders import router as sales_exchange_orders_router
from app.api.v1.sales_return_orders import router as sales_return_orders_router
from app.api.v1.counterparties import router as counterparties_router
from app.api.v1.stock_in_orders import router as stock_in_orders_router
from app.api.v1.stock_out_orders import router as stock_out_orders_router
from app.api.v1.upload import router as upload_router
from app.api.v1.users import router as users_router
from app.api.v1.vehicles import router as vehicles_router
from app.api.v1.warehouses import router as warehouses_router
from app.services.auth_service import get_current_user

api_router = APIRouter()
protected_router = APIRouter(dependencies=[Depends(get_current_user)])

api_router.include_router(auth_router)
protected_router.include_router(navigation_router)
protected_router.include_router(audit_logs_router)
protected_router.include_router(dashboard_router)
protected_router.include_router(accounts_router)
protected_router.include_router(company_settings_router)
protected_router.include_router(financial_records_router)
protected_router.include_router(counterparties_router)
protected_router.include_router(purchase_orders_router)
protected_router.include_router(purchase_exchange_orders_router)
protected_router.include_router(purchase_return_orders_router)
protected_router.include_router(sales_exchange_orders_router)
protected_router.include_router(sales_return_orders_router)
protected_router.include_router(users_router)
protected_router.include_router(vehicles_router)
protected_router.include_router(warehouses_router)
protected_router.include_router(stock_in_orders_router)
protected_router.include_router(stock_out_orders_router)
protected_router.include_router(upload_router)
api_router.include_router(protected_router)
