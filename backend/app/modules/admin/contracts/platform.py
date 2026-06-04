import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.identity.contracts.user import CompanyAccessStatus, CompanyAccessSummary, UserStatus
from app.shared.llm import AssistantProvider


class PlatformCompanyCreate(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=100)
    username: str | None = Field(None, max_length=50)
    phone: str | None = Field(None, max_length=30)
    password: str = Field(..., min_length=6, max_length=64)
    real_name: str = Field(..., min_length=1, max_length=50)
    access_status: CompanyAccessStatus = "试用"
    trial_days: int | None = Field(7, ge=1, le=365)
    trial_ends_at: datetime | None = None
    note: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def validate_trial_fields(self) -> "PlatformCompanyCreate":
        normalized_company_name = self.company_name.strip()
        if not normalized_company_name:
            raise ValueError("公司名称不能为空")
        normalized_username = (self.username or "").strip() or normalized_company_name
        if len(normalized_username) > 50:
            raise ValueError("登录账号最多 50 个字符")
        self.username = normalized_username
        if self.access_status == "试用" and self.trial_days is None and self.trial_ends_at is None:
            raise ValueError("试用账号必须设置试用天数或试用截止时间")
        return self


class PlatformCompanyUpdate(BaseModel):
    company_name: str | None = Field(None, min_length=1, max_length=100)
    access_status: CompanyAccessStatus | None = None
    trial_ends_at: datetime | None = None
    note: str | None = Field(None, max_length=500)


class PlatformAdminPasswordReset(BaseModel):
    password: str = Field(..., min_length=6, max_length=64)


class PlatformCompanyAssistantKeyUpdate(BaseModel):
    assistant_api_key: str | None = Field(default=None, max_length=500)
    assistant_provider: AssistantProvider | None = None
    assistant_base_url: str | None = Field(default=None, max_length=300)
    assistant_model: str | None = Field(default=None, max_length=120)
    clear_assistant_api_key: bool = False

    @field_validator("assistant_api_key", "assistant_base_url", "assistant_model")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class PlatformCompanyAssistantKeyTest(BaseModel):
    assistant_api_key: str | None = Field(default=None, max_length=500)
    assistant_provider: AssistantProvider | None = None
    assistant_base_url: str | None = Field(default=None, max_length=300)
    assistant_model: str | None = Field(default=None, max_length=120)
    use_saved_key: bool = False

    @field_validator("assistant_api_key", "assistant_base_url", "assistant_model")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class PlatformCompanyAssistantKeyTestOut(BaseModel):
    ok: bool
    message: str


class PlatformCompanyAssistantKeyOut(BaseModel):
    configured: bool = False
    preview: str | None = None
    provider: AssistantProvider = "dashscope"
    base_url: str | None = None
    model: str | None = None
    source: Literal["company_settings", "none"] = "none"


class PlatformCompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_name: str | None = None
    admin_user_id: uuid.UUID
    username: str
    phone: str | None = None
    real_name: str
    user_status: UserStatus
    access: CompanyAccessSummary
    assistant_key: PlatformCompanyAssistantKeyOut = Field(
        default_factory=PlatformCompanyAssistantKeyOut
    )
    created_at: datetime
    last_login_at: datetime | None = None


class PlatformCompanyListResponse(BaseModel):
    total: int
    items: list[PlatformCompanyOut]
