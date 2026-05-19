import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.shared.security.permissions import PermissionCode

UserRole = Literal["超级管理员", "店长", "销售", "财务", "仓管"]
UserStatus = Literal["启用", "停用"]
CompanyAccessStatus = Literal["试用", "正式", "停用"]


class CompanyAccessSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: CompanyAccessStatus
    trial_started_at: datetime | None = None
    trial_ends_at: datetime | None = None
    activated_at: datetime | None = None
    suspended_at: datetime | None = None
    note: str | None = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID | None = None
    company_id: uuid.UUID
    company_name: str | None = None
    username: str
    phone: str | None = None
    real_name: str
    role: UserRole
    is_company_admin: bool
    is_platform_admin: bool = False
    permissions: list[PermissionCode] = Field(default_factory=list)
    status: UserStatus
    company_access: CompanyAccessSummary | None = None
    avatar_url: str | None = None
    last_login_at: datetime | None = None
    trial_started_at: datetime | None = None
    trial_ends_at: datetime | None = None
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
    role: UserRole = "店长"
    permissions: list[PermissionCode] | None = None
    status: UserStatus = "启用"


class UserUpdate(BaseModel):
    phone: str | None = Field(None, max_length=30)
    real_name: str | None = Field(None, min_length=1, max_length=50)
    role: UserRole | None = None
    permissions: list[PermissionCode] | None = None
    status: UserStatus | None = None


class UserResetPassword(BaseModel):
    password: str = Field(..., min_length=6, max_length=64)


class ProfileUpdate(BaseModel):
    phone: str | None = Field(None, max_length=30)
    real_name: str | None = Field(None, min_length=1, max_length=50)
    company_name: str | None = Field(None, min_length=1, max_length=100)
    avatar_url: str | None = Field(None, max_length=500)


class PasswordUpdate(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=64)
    new_password: str = Field(..., min_length=6, max_length=64)
