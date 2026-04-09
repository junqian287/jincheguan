from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.auth import LoginInput, LoginOut
from app.schemas.user import PasswordUpdate, ProfileUpdate, UserOut
from app.services.auth_service import AuthService, CurrentUserDep

router = APIRouter(prefix="/auth", tags=["auth"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep) -> AuthService:
    return AuthService(db)


ServiceDep = Annotated[AuthService, Depends(get_service)]


@router.post("/login", response_model=LoginOut)
async def login(data: LoginInput, service: ServiceDep) -> LoginOut:
    return await service.login(data)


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
async def logout() -> None:
    return None
