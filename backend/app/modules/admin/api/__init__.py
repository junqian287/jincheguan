from app.modules.admin.api.company_settings import router as company_settings_router
from app.modules.admin.api.navigation import router as navigation_router
from app.modules.admin.api.platform import router as platform_router
from app.modules.admin.api.platform_audit import router as platform_audit_router
from app.modules.admin.api.users import router as users_router

__all__ = [
    "company_settings_router",
    "navigation_router",
    "platform_router",
    "platform_audit_router",
    "users_router",
]
