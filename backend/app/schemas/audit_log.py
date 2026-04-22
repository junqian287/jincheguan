import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_user_id: uuid.UUID
    actor_user_id: uuid.UUID
    actor_name: str
    action: str
    resource_type: str
    resource_id: uuid.UUID | None
    resource_no: str | None
    resource_name: str | None
    summary: str | None
    detail: dict | None
    created_at: datetime


class AuditLogListResponse(BaseModel):
    total: int
    items: list[AuditLogOut]
