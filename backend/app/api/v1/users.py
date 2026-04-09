import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.user import UserCreate, UserListResponse, UserOut, UserResetPassword, UserUpdate
from app.services.auth_service import SuperAdminDep
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["users"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep) -> UserService:
    return UserService(db)


ServiceDep = Annotated[UserService, Depends(get_service)]


@router.get("", response_model=UserListResponse)
async def list_users(
    _: SuperAdminDep,
    service: ServiceDep,
    search: str | None = Query(None),
) -> UserListResponse:
    return await service.list_users(search=search)


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    data: UserCreate,
    _: SuperAdminDep,
    service: ServiceDep,
) -> UserOut:
    return await service.create_user(data)


@router.put("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: uuid.UUID,
    data: UserUpdate,
    _: SuperAdminDep,
    service: ServiceDep,
) -> UserOut:
    return await service.update_user(user_id, data)


@router.put("/{user_id}/reset-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(
    user_id: uuid.UUID,
    data: UserResetPassword,
    _: SuperAdminDep,
    service: ServiceDep,
) -> None:
    await service.reset_password(user_id, data)
