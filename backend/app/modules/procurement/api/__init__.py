from app.modules.procurement.api.documents import router as purchase_documents_router
from app.modules.procurement.api.purchase_exchange_orders import router as purchase_exchange_orders_router
from app.modules.procurement.api.purchase_orders import router as purchase_orders_router
from app.modules.procurement.api.purchase_return_orders import router as purchase_return_orders_router
from app.modules.procurement.api.stock_in_orders import router as stock_in_orders_router

__all__ = [
    "purchase_documents_router",
    "purchase_exchange_orders_router",
    "purchase_orders_router",
    "purchase_return_orders_router",
    "stock_in_orders_router",
]
