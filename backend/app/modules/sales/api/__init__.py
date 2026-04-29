from app.modules.sales.api.documents import router as sales_documents_router
from app.modules.sales.api.sales_exchange_orders import router as sales_exchange_orders_router
from app.modules.sales.api.sales_return_orders import router as sales_return_orders_router
from app.modules.sales.api.stock_out_orders import router as stock_out_orders_router

__all__ = [
    "sales_documents_router",
    "sales_exchange_orders_router",
    "sales_return_orders_router",
    "stock_out_orders_router",
]
