from app.modules.reporting.api.dashboard import router as dashboard_router
from app.modules.reporting.api.profit import router as profit_router
from app.modules.reporting.api.vehicle_status import router as vehicle_status_router

__all__ = ["dashboard_router", "profit_router", "vehicle_status_router"]
