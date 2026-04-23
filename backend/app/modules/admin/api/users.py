import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.db.database import get_db
from app.modules.identity.contracts.user import (
    UserCreate,
    UserListResponse,
    UserOut,
    UserResetPassword,
    UserUpdate,
)
from app.modules.admin.application.user_service import UserService
from app.modules.identity.application.auth_service import ManageUsersDep

router = APIRouter(prefix="/users", tags=["users"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManageUsersDep) -> UserService:
    return UserService(db, current_user)


ServiceDep = Annotated[UserService, Depends(get_service)]


@router.get("", response_model=UserListResponse)
async def list_users(
    _: ManageUsersDep,
    service: ServiceDep,
    search: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> UserListResponse:
    return await service.list_users(search=search, skip=skip, limit=limit)


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    data: UserCreate,
    _: ManageUsersDep,
    service: ServiceDep,
) -> UserOut:
    return await service.create_user(data)


@router.put("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: uuid.UUID,
    data: UserUpdate,
    _: ManageUsersDep,
    service: ServiceDep,
) -> UserOut:
    return await service.update_user(user_id, data)


@router.put("/{user_id}/reset-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(
    user_id: uuid.UUID,
    data: UserResetPassword,
    _: ManageUsersDep,
    service: ServiceDep,
) -> None:
    await service.reset_password(user_id, data)
