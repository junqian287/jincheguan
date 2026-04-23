import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CounterpartyRole = Literal["客户", "供应商", "经销商"]
CounterpartyStatus = Literal["启用", "停用"]
CounterpartySubjectType = Literal["个人", "企业"]


class CounterpartyBase(BaseModel):
    subject_type: CounterpartySubjectType = "企业"
    name: str = Field(..., max_length=100)
    roles: list[CounterpartyRole] = Field(default_factory=list)
    contact_name: str | None = Field(None, max_length=50)
    phone: str | None = Field(None, max_length=50)
    address: str | None = Field(None, max_length=255)
    remark: str | None = Field(None, max_length=500)
    status: CounterpartyStatus = "启用"


class CounterpartyCreate(CounterpartyBase):
    pass


class CounterpartyUpdate(BaseModel):
    subject_type: CounterpartySubjectType | None = None
    name: str | None = Field(None, max_length=100)
    roles: list[CounterpartyRole] | None = None
    contact_name: str | None = Field(None, max_length=50)
    phone: str | None = Field(None, max_length=50)
    address: str | None = Field(None, max_length=255)
    remark: str | None = Field(None, max_length=500)
    status: CounterpartyStatus | None = None


class CounterpartyOut(CounterpartyBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class CounterpartyListResponse(BaseModel):
    total: int
    items: list[CounterpartyOut]
