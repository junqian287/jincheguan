from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.db.database import get_db
from app.modules.identity.contracts.auth import LoginInput, LoginOut, RegisterInput
from app.modules.identity.contracts.user import PasswordUpdate, ProfileUpdate, UserOut
from app.modules.identity.application.auth_service import (
    AuthService,
    CurrentUserDep,
    clear_auth_cookie,
    set_auth_cookie,
)

router = APIRouter(prefix="/auth", tags=["auth"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep) -> AuthService:
    return AuthService(db)


ServiceDep = Annotated[AuthService, Depends(get_service)]


@router.post("/login", response_model=LoginOut)
async def login(data: LoginInput, response: Response, service: ServiceDep) -> LoginOut:
    result = await service.login(data)
    set_auth_cookie(response, result.access_token)
    return result


@router.post("/register", response_model=LoginOut, status_code=status.HTTP_201_CREATED)
async def register(data: RegisterInput, response: Response, service: ServiceDep) -> LoginOut:
    result = await service.register(data)
    set_auth_cookie(response, result.access_token)
    return result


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
async def logout(response: Response, current_user: CurrentUserDep, service: ServiceDep) -> None:
    await service.logout(current_user.id)
    clear_auth_cookie(response)
    return None
