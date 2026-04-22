import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

WarehouseStatus = Literal["启用", "停用"]


class WarehouseUpsert(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    contact_name: str | None = Field(None, max_length=50)
    contact_phone: str | None = Field(None, max_length=30)
    address: str | None = Field(None, max_length=200)
    status: WarehouseStatus = "启用"
    is_default: bool = False
    remark: str | None = Field(None, max_length=500)


class WarehouseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    contact_name: str | None = None
    contact_phone: str | None = None
    address: str | None = None
    status: WarehouseStatus
    is_default: bool
    remark: str | None = None
    created_at: datetime
    updated_at: datetime


class WarehouseListResponse(BaseModel):
    total: int
    items: list[WarehouseOut]
