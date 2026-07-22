from app.modules.catalog.api.brands import router as brands_router
from app.modules.catalog.api.color_groups import router as color_groups_router
from app.modules.catalog.api.vehicles import router as vehicles_router
from app.modules.catalog.api.vehicle_types import router as vehicle_types_router

__all__ = ["brands_router", "color_groups_router", "vehicles_router", "vehicle_types_router"]
