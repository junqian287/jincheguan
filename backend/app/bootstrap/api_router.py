from fastapi import APIRouter, Depends

from app.modules.admin.api import (
    company_settings_router,
    navigation_router,
    platform_audit_router,
    platform_router,
    users_router,
)
from app.modules.assistant.api import assistant_router
from app.modules.audit.api import audit_logs_router
from app.modules.catalog.api import (
    brands_router,
    color_groups_router,
    vehicle_types_router,
    vehicles_router,
)
from app.modules.files.api import upload_router
from app.modules.finance.api import accounts_router, financial_records_router
from app.modules.identity.api import auth_router
from app.modules.partners.api import counterparties_router
from app.modules.inventory.api import warehouses_router
from app.modules.procurement.api import (
    purchase_documents_router,
    purchase_exchange_orders_router,
    purchase_orders_router,
    purchase_return_orders_router,
    stock_in_orders_router,
)
from app.modules.reporting.api import dashboard_router, profit_router, vehicle_status_router
from app.modules.inspection.api import inspection_router
from app.modules.sales.api import (
    sales_documents_router,
    sales_exchange_orders_router,
    sales_return_orders_router,
    stock_out_orders_router,
)
from app.modules.identity.application.auth_service import get_current_active_user

api_router = APIRouter()
protected_router = APIRouter(dependencies=[Depends(get_current_active_user)])

api_router.include_router(auth_router)
protected_router.include_router(navigation_router)
protected_router.include_router(platform_router)
protected_router.include_router(platform_audit_router)
protected_router.include_router(audit_logs_router)
protected_router.include_router(dashboard_router)
protected_router.include_router(profit_router)
protected_router.include_router(vehicle_status_router)
protected_router.include_router(accounts_router)
protected_router.include_router(company_settings_router)
protected_router.include_router(assistant_router)
protected_router.include_router(financial_records_router)
protected_router.include_router(counterparties_router)
protected_router.include_router(purchase_documents_router)
protected_router.include_router(purchase_orders_router)
protected_router.include_router(purchase_exchange_orders_router)
protected_router.include_router(purchase_return_orders_router)
protected_router.include_router(sales_documents_router)
protected_router.include_router(sales_exchange_orders_router)
protected_router.include_router(sales_return_orders_router)
protected_router.include_router(users_router)
protected_router.include_router(brands_router)
protected_router.include_router(color_groups_router)
protected_router.include_router(vehicle_types_router)
protected_router.include_router(vehicles_router)
protected_router.include_router(warehouses_router)
protected_router.include_router(stock_in_orders_router)
protected_router.include_router(stock_out_orders_router)
protected_router.include_router(inspection_router)
protected_router.include_router(upload_router)
api_router.include_router(protected_router)
