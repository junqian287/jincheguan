from app.modules.admin.api.company_settings import router as company_settings_router
from app.modules.admin.api.navigation import router as navigation_router
from app.modules.admin.api.users import router as users_router

__all__ = ["company_settings_router", "navigation_router", "users_router"]
