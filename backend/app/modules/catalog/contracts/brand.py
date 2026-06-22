import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


BrandStatus = Literal["启用", "停用"]
BrandStatusFilter = Literal["启用", "停用", "全部"]


class BrandCreate(BaseModel):
    name: str = Field(..., max_length=50)


class BrandUpdate(BaseModel):
    name: str | None = Field(None, max_length=50)
    status: BrandStatus | None = None


class BrandOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    status: BrandStatus
    created_at: datetime
    updated_at: datetime
