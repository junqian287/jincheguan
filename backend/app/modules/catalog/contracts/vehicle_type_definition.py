import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class VehicleTypeCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=20)


class VehicleTypeUpdate(BaseModel):
    name: str = Field(..., min_length=1, max_length=20)


class VehicleTypeOrderUpdateItem(BaseModel):
    id: uuid.UUID
    sort_order: int = Field(..., ge=0)


class VehicleTypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    sort_order: int
    created_at: datetime
    updated_at: datetime
