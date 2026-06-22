from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.config.settings import settings
from app.shared.db.database import get_db
from app.shared.security.rate_limit import (
    enforce_login_rate_limit,
    record_login_failure,
    reset_login_rate_limit,
)
from app.shared.web.exceptions import BadRequestError
from app.modules.identity.contracts.auth import LoginInput, LoginOut
from app.modules.identity.contracts.user import PasswordUpdate, ProfileUpdate, UserOut
from app.modules.identity.application.auth_service import (
    AuthService,
    CurrentUserDep,
    clear_auth_cookie,
    set_auth_cookie,
    set_supabase_session_cookies,
)

router = APIRouter(prefix="/auth", tags=["auth"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep) -> AuthService:
    return AuthService(db)


ServiceDep = Annotated[AuthService, Depends(get_service)]


def _client_ip(request: Request) -> str | None:
    real_ip = request.headers.get("x-real-ip") if settings.TRUST_PROXY_HEADERS else None
    if real_ip and real_ip.strip():
        return real_ip.strip()
    forwarded = request.headers.get("x-forwarded-for") if settings.TRUST_PROXY_HEADERS else None
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


@router.post("/login", response_model=LoginOut)
async def login(
    data: LoginInput,
    request: Request,
    response: Response,
    service: ServiceDep,
) -> LoginOut:
    client_ip = _client_ip(request)
    await enforce_login_rate_limit(identifier=data.username, client_ip=client_ip)
    try:
        issued = await service.login_session(data)
    except BadRequestError:
        await record_login_failure(identifier=data.username, client_ip=client_ip)
        raise
    await reset_login_rate_limit(identifier=data.username)
    if issued.session is not None:
        set_supabase_session_cookies(response, issued.session)
    else:
        set_auth_cookie(response, issued.access_token)
    return issued.response


@router.post("/refresh", response_model=LoginOut)
async def refresh_session(
    request: Request,
    response: Response,
    service: ServiceDep,
) -> LoginOut:
    refresh_token = request.cookies.get(settings.AUTH_REFRESH_COOKIE_NAME)
    if not refresh_token:
        raise BadRequestError("登录状态已失效，请重新登录")
    issued = await service.refresh_supabase_session(refresh_token)
    if issued.session is None:
        raise BadRequestError("登录状态已失效，请重新登录")
    set_supabase_session_cookies(response, issued.session)
    return issued.response


@router.get("/me", response_model=UserOut)
async def get_me(current_user: CurrentUserDep, service: ServiceDep) -> UserOut:
    return await service.get_me(current_user.id)


@router.put("/profile", response_model=UserOut)
async def update_profile(
    data: ProfileUpdate,
    current_user: CurrentUserDep,
    service: ServiceDep,
) -> UserOut:
    return await service.update_profile(current_user.id, data)


@router.put("/password", status_code=status.HTTP_204_NO_CONTENT)
async def update_password(
    data: PasswordUpdate,
    current_user: CurrentUserDep,
    service: ServiceDep,
) -> None:
    await service.update_password(current_user.id, data)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    current_user: CurrentUserDep,
    service: ServiceDep,
) -> None:
    await service.sign_out_supabase_session(request.cookies.get(settings.AUTH_COOKIE_NAME))
    await service.logout(current_user.id)
    clear_auth_cookie(response)
    return None
