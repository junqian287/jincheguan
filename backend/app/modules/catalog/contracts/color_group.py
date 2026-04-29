import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ColorGroupUpsert(BaseModel):
    brand: str = Field(..., max_length=50)
    name: str = Field(..., max_length=50)
    colors: list[str] = Field(default_factory=list)


class ColorGroupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    brand: str
    name: str
    colors: list[str]
    created_at: datetime
    updated_at: datetime
