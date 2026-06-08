from typing import Any, Literal

from pydantic import BaseModel, Field

from app.modules.assistant.contracts.stock_in_agent import AssistantStockInPrepareOut


AssistantDraftStatus = Literal[
    "waiting_for_vehicle_info",
    "waiting_for_supplier",
    "waiting_for_unit_cost",
    "waiting_for_confirmation",
    "draft_created",
    "cancelled",
    "unsupported",
]


class AssistantDraftFieldOut(BaseModel):
    key: str
    label: str
    field_type: Literal["text", "number", "select", "rows", "readonly"] = "text"
    required: bool = False
    options: list[str] = Field(default_factory=list)
    editable: bool = True


class AssistantDraftValidationErrorOut(BaseModel):
    field: str
    message: str
    row_index: int | None = None


class AssistantStockInDraftRowPatch(BaseModel):
    row_index: int
    model_name: str | None = Field(default=None, max_length=100)
    brand: str | None = Field(default=None, max_length=50)
    color: str | None = Field(default=None, max_length=50)
    frame_number: str | None = Field(default=None, max_length=30)
    vehicle_category: Literal["两轮车", "三轮车"] | None = None
    vehicle_type: Literal["休闲", "三开", "半棚", "全棚"] | None = None
    unit_cost: float | None = Field(default=None, ge=0)


class AssistantDraftUpdateIn(BaseModel):
    version: str
    supplier_name: str | None = Field(default=None, max_length=100)
    warehouse_name: str | None = Field(default=None, max_length=50)
    rows: list[AssistantStockInDraftRowPatch] = Field(default_factory=list, max_length=200)


class AssistantDraftVersionIn(BaseModel):
    version: str | None = None


class AssistantEditableDraftOut(BaseModel):
    draft_id: str
    action_id: str
    action_type: str
    company_id: str
    owner_user_id: str
    created_by_user_id: str | None = None
    status: AssistantDraftStatus
    version: str
    editable_fields: list[AssistantDraftFieldOut] = Field(default_factory=list)
    validation_errors: list[AssistantDraftValidationErrorOut] = Field(default_factory=list)
    display_summary: str
    submit_payload: dict[str, Any] = Field(default_factory=dict)
    stock_in: AssistantStockInPrepareOut | None = None
    unsupported_reason: str | None = None


class AssistantDraftActionOut(BaseModel):
    message: str
    draft: AssistantEditableDraftOut | None = None
    stock_in_auto: dict[str, Any] | None = None
