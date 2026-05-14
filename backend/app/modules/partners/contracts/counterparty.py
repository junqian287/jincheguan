import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CounterpartyRole = Literal["客户", "供应商", "经销商", "检测人", "检测场"]
CounterpartyStatus = Literal["启用", "停用"]
CounterpartySubjectType = Literal["个人", "企业"]


class CounterpartyBase(BaseModel):
    subject_type: CounterpartySubjectType = "企业"
    name: str = Field(..., max_length=100)
    roles: list[CounterpartyRole] = Field(default_factory=list)
    contact_name: str | None = Field(None, max_length=50)
    phone: str | None = Field(None, max_length=50)
    address: str | None = Field(None, max_length=255)
    # 请求体为明文（≤18 位）；ORM 可能存 Fernet 密文，故上限放宽。
    id_card_number: str | None = Field(None, max_length=500)
    id_card_front_key: str | None = Field(None, max_length=500)
    id_card_front_url: str | None = Field(None, max_length=1024)
    id_card_back_key: str | None = Field(None, max_length=500)
    id_card_back_url: str | None = Field(None, max_length=1024)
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
    # 请求体为明文（≤18 位）；ORM 可能存 Fernet 密文，故上限放宽。
    id_card_number: str | None = Field(None, max_length=500)
    id_card_front_key: str | None = Field(None, max_length=500)
    id_card_front_url: str | None = Field(None, max_length=1024)
    id_card_back_key: str | None = Field(None, max_length=500)
    id_card_back_url: str | None = Field(None, max_length=1024)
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
