import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

UserRole = Literal["超级管理员", "用户"]
UserStatus = Literal["启用", "停用"]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID | None = None
    username: str
    phone: str | None = None
    real_name: str
    role: UserRole
    status: UserStatus
    avatar_url: str | None = None
    last_login_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class UserListResponse(BaseModel):
    total: int
    items: list[UserOut]


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    phone: str | None = Field(None, max_length=30)
    password: str = Field(..., min_length=6, max_length=64)
    real_name: str = Field(..., min_length=1, max_length=50)
    role: UserRole = "用户"
    status: UserStatus = "启用"


class UserUpdate(BaseModel):
    phone: str | None = Field(None, max_length=30)
    real_name: str | None = Field(None, min_length=1, max_length=50)
    role: UserRole | None = None
    status: UserStatus | None = None


class UserResetPassword(BaseModel):
    password: str = Field(..., min_length=6, max_length=64)


class ProfileUpdate(BaseModel):
    phone: str | None = Field(None, max_length=30)
    real_name: str | None = Field(None, min_length=1, max_length=50)


class PasswordUpdate(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=64)
    new_password: str = Field(..., min_length=6, max_length=64)
