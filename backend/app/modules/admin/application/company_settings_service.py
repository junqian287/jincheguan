from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.domain.company_settings import CompanySettings
from app.modules.identity.domain.user import User
from app.modules.admin.contracts.company_settings import (
    CompanySettingsOut,
    CompanySettingsUpdate,
)
from app.modules.audit.application.audit_log_service import log_audit_event
from app.shared.security.secret_crypto import decrypt_secret_value
from app.shared.web.exceptions import BadRequestError
from app.shared.llm import (
    AssistantModelConfig,
    assistant_provider_protocol,
    default_assistant_provider_base_url,
    default_assistant_provider_model,
    normalize_assistant_provider,
)

DEFAULT_STOCK_WARNING = 10
DEFAULT_INCOME_CATEGORIES = ["零售收款", "批发收款", "其他收入"]
DEFAULT_EXPENSE_CATEGORIES = ["进货付款", "运费", "人工", "门店开销", "售后费用", "其他支出"]
DEFAULT_PAYMENT_METHODS = ["现金", "银行转账", "微信", "支付宝", "银行卡", "其他"]


async def ensure_company_settings(
    db: AsyncSession,
    *,
    owner_user_id,
) -> CompanySettings:
    result = await db.execute(
        select(CompanySettings).where(CompanySettings.owner_user_id == owner_user_id)
    )
    item = result.scalar_one_or_none()
    if item is not None:
        changed = False
        if not item.finance_income_categories:
            item.finance_income_categories = DEFAULT_INCOME_CATEGORIES.copy()
            changed = True
        if not item.finance_expense_categories:
            item.finance_expense_categories = DEFAULT_EXPENSE_CATEGORIES.copy()
            changed = True
        if not item.finance_payment_methods:
            item.finance_payment_methods = DEFAULT_PAYMENT_METHODS.copy()
            changed = True
        if changed:
            await db.flush()
        return item

    item = CompanySettings(
        owner_user_id=owner_user_id,
        default_stock_warning=DEFAULT_STOCK_WARNING,
        finance_income_categories=DEFAULT_INCOME_CATEGORIES.copy(),
        finance_expense_categories=DEFAULT_EXPENSE_CATEGORIES.copy(),
        finance_payment_methods=DEFAULT_PAYMENT_METHODS.copy(),
    )
    db.add(item)
    await db.flush()
    await db.refresh(item)
    return item


class CompanySettingsService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def get_settings(self) -> CompanySettingsOut:
        item = await ensure_company_settings(self.db, owner_user_id=self.owner_user_id)
        return _build_company_settings_out(item)

    async def update_settings(self, data: CompanySettingsUpdate) -> CompanySettingsOut:
        item = await ensure_company_settings(self.db, owner_user_id=self.owner_user_id)
        before = _build_company_settings_out(item).model_dump(mode="json")

        item.default_stock_warning = data.default_stock_warning
        item.finance_income_categories = self._normalize_unique_items(
            data.finance_income_categories,
            field_label="收入分类",
        )
        item.finance_expense_categories = self._normalize_unique_items(
            data.finance_expense_categories,
            field_label="支出分类",
        )
        item.finance_payment_methods = self._normalize_unique_items(
            data.finance_payment_methods,
            field_label="支付方式",
        )
        await self.db.flush()
        await self.db.refresh(item)
        out = _build_company_settings_out(item)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update",
            resource_type="company_settings",
            resource_name="经营参数",
            summary="更新经营参数设置",
            detail={
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def get_finance_options(self) -> tuple[list[str], list[str], list[str]]:
        item = await ensure_company_settings(self.db, owner_user_id=self.owner_user_id)
        return (
            list(item.finance_income_categories or DEFAULT_INCOME_CATEGORIES),
            list(item.finance_expense_categories or DEFAULT_EXPENSE_CATEGORIES),
            list(item.finance_payment_methods or DEFAULT_PAYMENT_METHODS),
        )

    async def get_default_stock_warning(self) -> int:
        item = await ensure_company_settings(self.db, owner_user_id=self.owner_user_id)
        return int(item.default_stock_warning or DEFAULT_STOCK_WARNING)

    async def get_effective_assistant_api_key(self) -> str | None:
        return await get_effective_assistant_api_key(self.db, owner_user_id=self.owner_user_id)

    async def get_effective_assistant_model_config(self) -> AssistantModelConfig:
        return await get_effective_assistant_model_config(self.db, owner_user_id=self.owner_user_id)

    @staticmethod
    def _normalize_unique_items(values: list[str], *, field_label: str) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in values:
            normalized = raw.strip()
            if not normalized:
                continue
            if len(normalized) > 50:
                raise BadRequestError(f"{field_label}单项长度不能超过 50 个字符")
            key = normalized.casefold()
            if key in seen:
                raise BadRequestError(f"{field_label}中存在重复项：{normalized}")
            seen.add(key)
            cleaned.append(normalized)
        if not cleaned:
            raise BadRequestError(f"{field_label}至少保留一项")
        return cleaned


async def get_effective_assistant_api_key(
    db: AsyncSession,
    *,
    owner_user_id,
) -> str | None:
    item = await ensure_company_settings(db, owner_user_id=owner_user_id)
    return decrypt_secret_value(item.assistant_api_key_cipher)


async def get_effective_assistant_model_config(
    db: AsyncSession,
    *,
    owner_user_id,
) -> AssistantModelConfig:
    item = await ensure_company_settings(db, owner_user_id=owner_user_id)
    provider = normalize_assistant_provider(item.assistant_provider)
    base_url = (item.assistant_base_url or "").strip() or default_assistant_provider_base_url(provider)
    model = (item.assistant_model or "").strip() or default_assistant_provider_model(provider)
    return AssistantModelConfig(
        api_key=decrypt_secret_value(item.assistant_api_key_cipher),
        provider=provider,
        base_url=base_url,
        model=model,
        protocol=assistant_provider_protocol(provider),
    )


def _build_company_settings_out(item: CompanySettings) -> CompanySettingsOut:
    return CompanySettingsOut.model_validate(item)


def mask_secret_preview(value: str | None) -> str | None:
    if not value:
        return None
    if len(value) <= 4:
        return "***"
    return f"***{value[-4:]}"
