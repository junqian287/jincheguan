import uuid
import ipaddress
import socket
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.application.company_access_service import ensure_company_access
from app.modules.admin.application.company_settings_service import ensure_company_settings
from app.modules.admin.application.company_settings_service import mask_secret_preview
from app.modules.admin.contracts.platform import (
    PlatformAdminPasswordReset,
    PlatformCompanyAssistantKeyOut,
    PlatformCompanyAssistantKeyTest,
    PlatformCompanyAssistantKeyTestOut,
    PlatformCompanyAssistantKeyUpdate,
    PlatformCompanyCreate,
    PlatformCompanyListResponse,
    PlatformCompanyOut,
    PlatformCompanyUpdate,
)
from app.modules.admin.domain.company_access import CompanyAccess
from app.modules.admin.domain.company_settings import CompanySettings
from app.modules.admin.domain.navigation import NavigationItemOrder
from app.modules.assistant.domain.memory import (
    AssistantConversationMessage,
    AssistantMemory,
    AssistantTaskContext,
)
from app.modules.audit.application.audit_log_service import log_audit_event
from app.modules.audit.domain.audit_log import AuditLog
from app.modules.catalog.domain.color_group import ColorGroup
from app.modules.catalog.domain.vehicle import Vehicle, VehicleTypeOrder
from app.modules.finance.domain.account import Account
from app.modules.finance.domain.finance import FinancialRecord
from app.modules.identity.application.auth_providers import (
    AuthProviderError,
    SupabaseAuthProvider,
    build_supabase_auth_email,
    build_supabase_user_metadata,
)
from app.modules.identity.contracts.user import CompanyAccessSummary
from app.modules.identity.domain.user import User
from app.modules.inspection.domain.vehicle_inspection_task import VehicleInspectionTask
from app.modules.inventory.domain.warehouse import Warehouse
from app.modules.partners.domain.counterparty import Counterparty
from app.modules.procurement.domain.purchase_exchange import PurchaseExchangeOrder
from app.modules.procurement.domain.purchase_order import PurchaseOrder
from app.modules.procurement.domain.purchase_return import PurchaseReturnOrder
from app.modules.procurement.domain.stock_in import StockInOrder
from app.modules.sales.domain.sales_exchange import SalesExchangeOrder
from app.modules.sales.domain.sales_return import SalesReturnOrder
from app.modules.sales.domain.stock_out import StockOutOrder
from app.shared.config.settings import settings
from app.shared.db.rls import set_rls_context
from app.shared.llm import (
    AssistantModelConfig,
    anthropic_messages_endpoint,
    assistant_provider_chat_extra_body,
    assistant_provider_protocol,
    chat_completions_endpoint,
    default_assistant_provider_base_url,
    default_assistant_provider_model,
    normalize_assistant_provider,
)
from app.shared.idempotency.request_model import IdempotencyRequest
from app.shared.security.permissions import normalize_permission_codes
from app.shared.security.security import assert_password_strength, get_password_hash
from app.shared.security.secret_crypto import decrypt_secret_value, encrypt_secret_value
from app.shared.web.exceptions import BadRequestError, NotFoundError


class PlatformService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user

    async def list_companies(
        self,
        search: str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> PlatformCompanyListResponse:
        await set_rls_context(self.db, bypass=True)
        owner_filter = self._company_owner_filter()
        stmt = (
            select(User, CompanyAccess)
            .outerjoin(CompanyAccess, CompanyAccess.owner_user_id == User.id)
            .where(owner_filter)
            .order_by(User.created_at.desc())
        )
        count_stmt = select(func.count(User.id)).where(owner_filter)
        if search and search.strip():
            like = f"%{search.strip()}%"
            search_filter = or_(
                User.company_name.ilike(like),
                User.username.ilike(like),
                User.real_name.ilike(like),
                User.phone.ilike(like),
            )
            stmt = stmt.where(search_filter)
            count_stmt = count_stmt.where(search_filter)

        total = int((await self.db.execute(count_stmt)).scalar_one() or 0)
        rows = (await self.db.execute(stmt.offset(skip).limit(limit))).all()
        items: list[PlatformCompanyOut] = []
        for user, access in rows:
            if access is None:
                access = await ensure_company_access(self.db, owner_user_id=user.company_id)
            settings_item = await ensure_company_settings(self.db, owner_user_id=user.company_id)
            items.append(
                self._to_out(
                    user,
                    access,
                    assistant_settings=settings_item,
                )
            )
        return PlatformCompanyListResponse(total=total, items=items)

    async def create_company(self, data: PlatformCompanyCreate) -> PlatformCompanyOut:
        await set_rls_context(self.db, bypass=True)
        normalized_username = (data.username or data.company_name).strip()
        normalized_phone = self._normalize_optional_text(data.phone)
        normalized_company_name = data.company_name.strip()
        normalized_real_name = data.real_name.strip()
        if not normalized_company_name:
            raise BadRequestError("公司名称不能为空")
        if not normalized_real_name:
            raise BadRequestError("联系人不能为空")
        assert_password_strength(
            data.password,
            username=normalized_username,
            phone=normalized_phone,
        )
        await self._ensure_unique_identity(None, normalized_username, normalized_phone)

        now = datetime.now(timezone.utc)
        user_id = uuid.uuid4()
        supabase_user_id: uuid.UUID | None = None
        supabase_provider: SupabaseAuthProvider | None = None
        if settings.AUTH_PROVIDER == "supabase":
            supabase_provider = SupabaseAuthProvider()
            try:
                supabase_user = await supabase_provider.create_user(
                    email=build_supabase_auth_email(normalized_username),
                    password=data.password,
                    phone=normalized_phone,
                    metadata=build_supabase_user_metadata(
                        local_user_id=str(user_id),
                        username=normalized_username,
                        phone=normalized_phone,
                        real_name=normalized_real_name,
                        tenant_id=str(user_id),
                        role="超级管理员",
                        auth_version=0,
                    ),
                )
            except AuthProviderError as exc:
                raise BadRequestError("账号信息无法使用，请更换后重试") from exc
            supabase_user_id = supabase_user.id

        trial_started_at, trial_ends_at, activated_at, suspended_at = self._resolve_access_dates(
            status=data.access_status,
            now=now,
            trial_days=data.trial_days,
            trial_ends_at=data.trial_ends_at,
        )
        user = User(
            id=user_id,
            tenant_id=user_id,
            auth_user_id=supabase_user_id,
            company_name=normalized_company_name,
            username=normalized_username,
            phone=normalized_phone,
            password_hash=(
                None if settings.AUTH_PROVIDER == "supabase" else get_password_hash(data.password)
            ),
            real_name=normalized_real_name,
            role="超级管理员",
            permission_codes=normalize_permission_codes("超级管理员"),
            status="启用",
            trial_started_at=trial_started_at,
            trial_ends_at=trial_ends_at,
        )
        access = CompanyAccess(
            owner_user_id=user_id,
            status=data.access_status,
            trial_started_at=trial_started_at,
            trial_ends_at=trial_ends_at,
            activated_at=activated_at,
            suspended_at=suspended_at,
            note=self._normalize_optional_text(data.note),
        )
        try:
            self.db.add(user)
            await self.db.flush()
            self.db.add(access)
            await self.db.flush()
        except IntegrityError as exc:
            if supabase_provider is not None and supabase_user_id is not None:
                await self._try_delete_supabase_user(supabase_provider, supabase_user_id)
            self._raise_identity_integrity_error(exc)

        settings_item = await ensure_company_settings(self.db, owner_user_id=user.id)
        await self.db.refresh(user)
        await self.db.refresh(access)
        out = self._to_out(
            user,
            access,
            assistant_settings=settings_item,
        )
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create",
            resource_type="platform_company",
            resource_id=user.id,
            resource_name=user.company_name,
            summary=f"开通客户公司 {user.company_name}",
            detail={
                "request": data.model_dump(mode="json", exclude={"password"}),
                "result": out.model_dump(mode="json"),
            },
        )
        return out

    async def update_company(
        self,
        company_id: uuid.UUID,
        data: PlatformCompanyUpdate,
    ) -> PlatformCompanyOut:
        await set_rls_context(self.db, bypass=True)
        user = await self._get_company_admin_or_404(company_id)
        access = await ensure_company_access(self.db, owner_user_id=user.company_id)
        settings_item = await ensure_company_settings(self.db, owner_user_id=user.company_id)
        before = self._to_out(
            user,
            access,
            assistant_settings=settings_item,
        ).model_dump(mode="json")

        if data.company_name is not None:
            normalized_company_name = data.company_name.strip()
            if not normalized_company_name:
                raise BadRequestError("公司名称不能为空")
            await self._update_company_name_for_scope(
                company_id=user.company_id,
                company_name=normalized_company_name,
            )
            user.company_name = normalized_company_name

        now = datetime.now(timezone.utc)
        if data.access_status is not None:
            access.status = data.access_status
            if data.access_status == "试用":
                access.trial_started_at = access.trial_started_at or now
                if data.trial_ends_at is not None:
                    access.trial_ends_at = data.trial_ends_at
                elif access.trial_ends_at is None:
                    access.trial_ends_at = now + timedelta(days=7)
                access.activated_at = None
                access.suspended_at = None
            elif data.access_status == "正式":
                access.activated_at = access.activated_at or now
                access.suspended_at = None
            elif data.access_status == "停用":
                access.suspended_at = now
        elif data.trial_ends_at is not None:
            access.trial_ends_at = data.trial_ends_at

        if data.note is not None:
            access.note = self._normalize_optional_text(data.note)

        user.trial_started_at = access.trial_started_at
        user.trial_ends_at = access.trial_ends_at
        await self.db.flush()
        await self.db.refresh(user)
        await self.db.refresh(access)
        out = self._to_out(
            user,
            access,
            assistant_settings=settings_item,
        )
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update",
            resource_type="platform_company",
            resource_id=user.id,
            resource_name=user.company_name,
            summary=f"更新客户公司 {user.company_name}",
            detail={
                "changes": data.model_dump(mode="json", exclude_none=True),
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def delete_company(self, company_id: uuid.UUID) -> None:
        await set_rls_context(self.db, bypass=True)
        user = await self._get_company_admin_or_404(company_id)
        company_owner_id = user.company_id
        await self._ensure_company_deletable(company_owner_id)

        user_rows = (
            await self.db.execute(
                select(User).where(
                    or_(User.id == company_owner_id, User.tenant_id == company_owner_id)
                )
            )
        ).scalars().all()
        user_ids = [item.id for item in user_rows]
        auth_user_ids = [item.auth_user_id for item in user_rows if item.auth_user_id is not None]

        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="delete",
            resource_type="platform_company",
            resource_id=company_owner_id,
            resource_name=user.company_name,
            summary=f"删除客户公司 {user.company_name}",
            owner_user_id=self.current_user.scope_owner_user_id,
            detail={
                "company_id": str(company_owner_id),
                "admin_user_id": str(user.id),
                "company_name": user.company_name,
                "username": user.username,
                "user_count": len(user_rows),
            },
        )
        await self._delete_company_safe_rows(company_owner_id, user_ids)
        await self.db.execute(
            delete(User).where(or_(User.id == company_owner_id, User.tenant_id == company_owner_id))
        )
        await self.db.flush()

        if settings.AUTH_PROVIDER == "supabase" and auth_user_ids:
            provider = SupabaseAuthProvider()
            for auth_user_id in auth_user_ids:
                await self._try_delete_supabase_user(provider, auth_user_id)

    async def reset_admin_password(
        self,
        company_id: uuid.UUID,
        data: PlatformAdminPasswordReset,
    ) -> None:
        await set_rls_context(self.db, bypass=True)
        user = await self._get_company_admin_or_404(company_id)
        assert_password_strength(
            data.password,
            username=user.username,
            phone=user.phone,
        )
        if settings.AUTH_PROVIDER == "supabase":
            await self._reset_supabase_password(user, data.password)
        user.password_hash = (
            None if settings.AUTH_PROVIDER == "supabase" else get_password_hash(data.password)
        )
        user.auth_version += 1
        await self._sync_supabase_user_metadata(user)
        await self.db.flush()
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="reset_admin_password",
            resource_type="platform_company",
            resource_id=user.id,
            resource_name=user.company_name,
            summary=f"重置客户公司管理员密码 {user.company_name}",
            detail={
                "company_id": str(user.company_id),
                "admin_user_id": str(user.id),
                "username": user.username,
            },
        )

    async def get_company_assistant_key(
        self,
        company_id: uuid.UUID,
    ) -> PlatformCompanyAssistantKeyOut:
        await set_rls_context(self.db, bypass=True)
        user = await self._get_company_admin_or_404(company_id)
        item = await ensure_company_settings(self.db, owner_user_id=user.company_id)
        return self._to_assistant_key_out(item)

    async def update_company_assistant_key(
        self,
        company_id: uuid.UUID,
        data: PlatformCompanyAssistantKeyUpdate,
    ) -> PlatformCompanyAssistantKeyOut:
        await set_rls_context(self.db, bypass=True)
        user = await self._get_company_admin_or_404(company_id)
        item = await ensure_company_settings(self.db, owner_user_id=user.company_id)
        before = self._audit_assistant_key_state(
            self._to_assistant_key_out(item)
        )

        if data.clear_assistant_api_key:
            item.assistant_api_key_cipher = None
        elif data.assistant_api_key is not None:
            if len(data.assistant_api_key) < 8:
                raise BadRequestError("AI Agent Key 长度不能少于 8 个字符")
            item.assistant_api_key_cipher = encrypt_secret_value(data.assistant_api_key)
        fields_set = data.model_fields_set
        if "assistant_provider" in fields_set:
            item.assistant_provider = data.assistant_provider
        if "assistant_base_url" in fields_set:
            item.assistant_base_url = self._normalize_assistant_base_url(data.assistant_base_url)
        if "assistant_model" in fields_set:
            item.assistant_model = data.assistant_model

        await self.db.flush()
        await self.db.refresh(item)
        out = self._to_assistant_key_out(item)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update_assistant_key",
            resource_type="platform_company_assistant_key",
            resource_id=user.id,
            resource_name=user.company_name,
            summary=f"更新客户公司 Agent Key {user.company_name}",
            detail={
                "company_id": str(user.company_id),
                "before": before,
                "after": self._audit_assistant_key_state(out),
            },
        )
        return out

    async def test_company_assistant_key(
        self,
        company_id: uuid.UUID,
        data: PlatformCompanyAssistantKeyTest,
    ) -> PlatformCompanyAssistantKeyTestOut:
        await set_rls_context(self.db, bypass=True)
        user = await self._get_company_admin_or_404(company_id)
        item = await ensure_company_settings(self.db, owner_user_id=user.company_id)
        raw_key = data.assistant_api_key
        if raw_key is None and data.use_saved_key:
            raw_key = decrypt_secret_value(item.assistant_api_key_cipher)

        if raw_key is None:
            if data.use_saved_key:
                raise BadRequestError("当前客户公司还没有配置 Agent Key")
            raise BadRequestError("请先填写 Agent Key")
        if len(raw_key) < 8:
            raise BadRequestError("AI Agent Key 长度不能少于 8 个字符")
        if data.use_saved_key and data.assistant_base_url is not None:
            saved_base_url = (item.assistant_base_url or "").strip() or None
            requested_base_url = self._normalize_assistant_base_url(data.assistant_base_url)
            if requested_base_url != saved_base_url:
                raise BadRequestError("使用已保存 Key 测试时不能临时改写 Base URL")
        config = self._assistant_model_config_from_settings(
            item,
            api_key=raw_key,
            provider=data.assistant_provider,
            base_url=self._normalize_assistant_base_url(data.assistant_base_url),
            model=data.assistant_model,
        )
        if not config.model:
            raise BadRequestError("请先配置大模型名称")

        return await self._test_main_agent_chat_completion(config)

    async def _get_company_admin_or_404(self, company_id: uuid.UUID) -> User:
        result = await self.db.execute(
            select(User).where(
                User.id == company_id,
                self._company_owner_filter(),
            )
        )
        user = result.scalar_one_or_none()
        if user is None:
            raise NotFoundError("客户公司")
        return user

    async def _ensure_unique_identity(
        self,
        user_id: uuid.UUID | None,
        username: str,
        phone: str | None,
    ) -> None:
        conditions = [func.lower(User.username) == username.lower()]
        if phone:
            conditions.append(User.phone == phone)
        stmt = select(User).where(or_(*conditions))
        if user_id is not None:
            stmt = stmt.where(User.id != user_id)
        result = await self.db.execute(stmt)
        if any(True for _ in result.scalars().all()):
            raise BadRequestError("账号信息无法使用，请更换后重试")

    async def _ensure_company_deletable(self, company_id: uuid.UUID) -> None:
        checks = (
            ("员工账号", select(User.id).where(User.tenant_id == company_id, User.id != company_id)),
            (
                "非默认仓库",
                select(Warehouse.id).where(
                    Warehouse.owner_user_id == company_id,
                    Warehouse.is_default.is_(False),
                ),
            ),
            ("资金账户", select(Account.id).where(Account.owner_user_id == company_id)),
            ("商品资料", select(Vehicle.id).where(Vehicle.owner_user_id == company_id)),
            ("颜色组", select(ColorGroup.id).where(ColorGroup.owner_user_id == company_id)),
            ("往来对象", select(Counterparty.id).where(Counterparty.owner_user_id == company_id)),
            ("采购订单", select(PurchaseOrder.id).where(PurchaseOrder.owner_user_id == company_id)),
            ("入库单", select(StockInOrder.id).where(StockInOrder.owner_user_id == company_id)),
            (
                "采购退货单",
                select(PurchaseReturnOrder.id).where(PurchaseReturnOrder.owner_user_id == company_id),
            ),
            (
                "采购换货单",
                select(PurchaseExchangeOrder.id).where(
                    PurchaseExchangeOrder.owner_user_id == company_id
                ),
            ),
            ("销售出库单", select(StockOutOrder.id).where(StockOutOrder.owner_user_id == company_id)),
            (
                "销售退货单",
                select(SalesReturnOrder.id).where(SalesReturnOrder.owner_user_id == company_id),
            ),
            (
                "销售换货单",
                select(SalesExchangeOrder.id).where(SalesExchangeOrder.owner_user_id == company_id),
            ),
            ("财务记录", select(FinancialRecord.id).where(FinancialRecord.owner_user_id == company_id)),
            (
                "验车任务",
                select(VehicleInspectionTask.id).where(
                    VehicleInspectionTask.owner_user_id == company_id
                ),
            ),
            (
                "AI 记忆",
                select(AssistantMemory.id).where(AssistantMemory.owner_user_id == company_id),
            ),
            (
                "AI 任务上下文",
                select(AssistantTaskContext.id).where(
                    AssistantTaskContext.owner_user_id == company_id
                ),
            ),
            (
                "AI 对话记录",
                select(AssistantConversationMessage.id).where(
                    AssistantConversationMessage.owner_user_id == company_id
                ),
            ),
        )
        blockers: list[str] = []
        for label, stmt in checks:
            exists = (await self.db.execute(stmt.limit(1))).first() is not None
            if exists:
                blockers.append(label)
        if blockers:
            preview = "、".join(blockers[:3])
            suffix = "等业务数据" if len(blockers) > 3 else "业务数据"
            raise BadRequestError(f"该客户公司已有{preview}{suffix}，不能删除，请改为停用")

    async def _delete_company_safe_rows(
        self,
        company_id: uuid.UUID,
        user_ids: list[uuid.UUID],
    ) -> None:
        await self.db.execute(
            delete(AuditLog).where(
                or_(
                    AuditLog.owner_user_id == company_id,
                    AuditLog.actor_user_id.in_(user_ids),
                )
            )
        )
        for model in (
            IdempotencyRequest,
            NavigationItemOrder,
            VehicleTypeOrder,
            Warehouse,
            CompanySettings,
            CompanyAccess,
        ):
            await self.db.execute(delete(model).where(model.owner_user_id == company_id))

    async def _update_company_name_for_scope(
        self,
        *,
        company_id: uuid.UUID,
        company_name: str,
    ) -> None:
        result = await self.db.execute(
            select(User).where(or_(User.tenant_id == company_id, User.id == company_id))
        )
        for row in result.scalars().all():
            row.company_name = company_name

    @staticmethod
    def _company_owner_filter():
        owner_filter = or_(User.tenant_id == User.id, User.tenant_id.is_(None))
        platform_admin_ids = settings.platform_admin_user_id_set()
        if not platform_admin_ids:
            return owner_filter
        return and_(owner_filter, User.id.not_in(platform_admin_ids))

    @staticmethod
    def _resolve_access_dates(
        *,
        status: str,
        now: datetime,
        trial_days: int | None = None,
        trial_ends_at: datetime | None = None,
    ) -> tuple[datetime | None, datetime | None, datetime | None, datetime | None]:
        if status == "试用":
            return now, trial_ends_at or now + timedelta(days=trial_days or 7), None, None
        if status == "正式":
            return None, None, now, None
        if status == "停用":
            return None, None, None, now
        raise BadRequestError("不支持的开通状态")

    @staticmethod
    def _to_out(
        user: User,
        access: CompanyAccess,
        *,
        assistant_settings: CompanySettings | None = None,
    ) -> PlatformCompanyOut:
        return PlatformCompanyOut(
            id=user.company_id,
            company_name=user.company_name,
            admin_user_id=user.id,
            username=user.username,
            phone=user.phone,
            real_name=user.real_name,
            user_status=user.status,
            access=CompanyAccessSummary.model_validate(access),
            assistant_key=PlatformService._to_assistant_key_out(assistant_settings),
            created_at=user.created_at,
            last_login_at=user.last_login_at,
        )

    @staticmethod
    def _to_assistant_key_out(item: CompanySettings | None) -> PlatformCompanyAssistantKeyOut:
        saved_key = decrypt_secret_value(item.assistant_api_key_cipher if item is not None else None)
        provider = normalize_assistant_provider(item.assistant_provider if item is not None else None)
        base_url = (
            (item.assistant_base_url or "").strip()
            if item is not None
            else ""
        ) or default_assistant_provider_base_url(provider)
        model = (
            (item.assistant_model or "").strip()
            if item is not None
            else ""
        ) or default_assistant_provider_model(provider)
        source = "company_settings" if saved_key else "none"
        return PlatformCompanyAssistantKeyOut(
            configured=bool(saved_key),
            preview=mask_secret_preview(saved_key),
            provider=provider,
            base_url=base_url,
            model=model,
            source=source,
        )

    @staticmethod
    def _assistant_model_config_from_settings(
        item: CompanySettings,
        *,
        api_key: str | None,
        provider: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> AssistantModelConfig:
        effective_provider = normalize_assistant_provider(provider or item.assistant_provider)
        effective_base_url = (
            (base_url or "").strip()
            or (item.assistant_base_url or "").strip()
            or default_assistant_provider_base_url(effective_provider)
        )
        effective_model = (
            (model or "").strip()
            or (item.assistant_model or "").strip()
            or default_assistant_provider_model(effective_provider)
        )
        return AssistantModelConfig(
            api_key=api_key,
            provider=effective_provider,
            base_url=effective_base_url,
            model=effective_model,
            protocol=assistant_provider_protocol(effective_provider),
        )

    @staticmethod
    def _normalize_assistant_base_url(value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().rstrip("/")
        if not normalized:
            return None
        parsed = urlparse(normalized)
        if parsed.scheme != "https" or not parsed.hostname:
            raise BadRequestError("Assistant Base URL 必须使用 HTTPS 公网地址")
        host = parsed.hostname.strip().lower().rstrip(".")
        if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
            raise BadRequestError("Assistant Base URL 不能指向本机或内网地址")
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            PlatformService._ensure_public_assistant_hostname(host)
        else:
            if not PlatformService._is_public_ip(ip):
                raise BadRequestError("Assistant Base URL 不能指向本机或内网地址")
        return normalized

    @staticmethod
    def _ensure_public_assistant_hostname(host: str) -> None:
        try:
            infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        except socket.gaierror:
            return
        for info in infos:
            address = info[4][0]
            try:
                ip = ipaddress.ip_address(address)
            except ValueError:
                continue
            if not PlatformService._is_public_ip(ip):
                raise BadRequestError("Assistant Base URL 不能解析到本机或内网地址")

    @staticmethod
    def _is_public_ip(ip: ipaddress._BaseAddress) -> bool:
        return not (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        )

    @staticmethod
    def _audit_assistant_key_state(
        item: PlatformCompanyAssistantKeyOut,
    ) -> dict[str, object]:
        state = item.model_dump(mode="json")
        if state.get("preview"):
            state["preview"] = "***"
        return state

    @staticmethod
    async def _test_main_agent_chat_completion(
        config: AssistantModelConfig,
    ) -> PlatformCompanyAssistantKeyTestOut:
        timeout_seconds = max(
            1.0,
            min(float(settings.ASSISTANT_MAIN_AGENT_TIMEOUT_SECONDS or 10.0), 10.0),
        )
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(timeout_seconds)) as client:
                if config.protocol == "anthropic":
                    response = await client.post(
                        anthropic_messages_endpoint(config.base_url),
                        json={
                            "model": config.model,
                            "messages": [{"role": "user", "content": "请只回复 OK，用于连通性测试。"}],
                            "temperature": 0,
                            "max_tokens": 8,
                        },
                        headers={
                            "x-api-key": config.api_key or "",
                            "anthropic-version": "2023-06-01",
                            "Content-Type": "application/json",
                        },
                    )
                else:
                    payload: dict[str, object] = {
                        "model": config.model,
                        "messages": [
                            {
                                "role": "user",
                                "content": "请只回复 OK，用于连通性测试。",
                            }
                        ],
                        "temperature": 0,
                        "max_tokens": 8,
                    }
                    payload.update(assistant_provider_chat_extra_body(config.provider))
                    response = await client.post(
                        chat_completions_endpoint(config.base_url),
                        json=payload,
                        headers={
                            "Authorization": f"Bearer {config.api_key}",
                            "Content-Type": "application/json",
                        },
                    )
                response.raise_for_status()
        except httpx.TimeoutException:
            return PlatformCompanyAssistantKeyTestOut(
                ok=False,
                message="连通性测试超时，请稍后重试",
            )
        except httpx.HTTPStatusError as exc:
            message = PlatformService._format_assistant_key_test_http_error(
                response=exc.response,
                config=config,
            )
            return PlatformCompanyAssistantKeyTestOut(ok=False, message=message)
        except httpx.HTTPError:
            return PlatformCompanyAssistantKeyTestOut(
                ok=False,
                message="连通性测试失败，请检查网络或 Key",
            )
        return PlatformCompanyAssistantKeyTestOut(ok=True, message="连通性测试通过")

    @staticmethod
    def _format_assistant_key_test_http_error(
        *,
        response: httpx.Response,
        config: AssistantModelConfig,
    ) -> str:
        status_code = response.status_code
        if status_code in {401, 403}:
            base = "Key 无效或没有权限"
        else:
            base = f"连通性测试失败：服务返回 {status_code}"
        upstream_detail = PlatformService._extract_assistant_key_test_error_detail(
            response,
            api_key=config.api_key,
        )
        if not upstream_detail:
            return base
        return f"{base}（{config.provider} 返回 {status_code}：{upstream_detail}）"

    @staticmethod
    def _extract_assistant_key_test_error_detail(
        response: httpx.Response,
        *,
        api_key: str | None,
    ) -> str | None:
        detail: str | None = None
        try:
            payload = response.json()
        except ValueError:
            payload = None

        if isinstance(payload, dict):
            detail = PlatformService._extract_error_text_from_payload(payload)
        elif payload is None:
            text = response.text.strip()
            detail = text or None
        if not detail:
            return None
        return PlatformService._sanitize_assistant_key_test_error_detail(
            detail,
            api_key=api_key,
        )

    @staticmethod
    def _extract_error_text_from_payload(payload: dict[str, Any]) -> str | None:
        candidates: list[str] = []
        error = payload.get("error")
        if isinstance(error, dict):
            for key in ("code", "type", "message"):
                value = error.get(key)
                if value:
                    candidates.append(str(value))
        elif isinstance(error, str):
            candidates.append(error)

        for key in ("code", "message", "request_id"):
            value = payload.get(key)
            if value:
                candidates.append(str(value))

        seen: set[str] = set()
        cleaned: list[str] = []
        for candidate in candidates:
            normalized = candidate.strip()
            if not normalized or normalized in seen:
                continue
            cleaned.append(normalized)
            seen.add(normalized)
        if not cleaned:
            return None
        return " / ".join(cleaned)

    @staticmethod
    def _sanitize_assistant_key_test_error_detail(
        detail: str,
        *,
        api_key: str | None,
    ) -> str:
        sanitized = detail
        if api_key:
            sanitized = sanitized.replace(api_key, mask_secret_preview(api_key) or "***")
        sanitized = " ".join(sanitized.split())
        if len(sanitized) <= 240:
            return sanitized
        return sanitized[:237].rstrip() + "..."

    @staticmethod
    def _raise_identity_integrity_error(exc: IntegrityError) -> None:
        message = str(exc.orig).lower()
        if "username" in message or "phone" in message:
            raise BadRequestError("账号信息无法使用，请更换后重试") from exc
        raise

    @staticmethod
    def _normalize_optional_text(value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @staticmethod
    async def _try_delete_supabase_user(
        provider: SupabaseAuthProvider,
        auth_user_id: uuid.UUID,
    ) -> None:
        try:
            await provider.delete_user(auth_user_id)
        except AuthProviderError:
            return

    @staticmethod
    async def _reset_supabase_password(user: User, password: str) -> None:
        provider = SupabaseAuthProvider()
        if user.auth_user_id is None:
            try:
                supabase_user = await provider.create_user(
                    email=build_supabase_auth_email(user.username),
                    password=password,
                    phone=user.phone,
                    metadata=build_supabase_user_metadata(user),
                )
            except AuthProviderError as exc:
                raise BadRequestError("密码更新失败，请稍后重试") from exc
            user.auth_user_id = supabase_user.id
            return
        try:
            await provider.update_user_password(user.auth_user_id, password)
        except AuthProviderError as exc:
            if exc.status_code == 404:
                try:
                    supabase_user = await provider.create_user(
                        email=build_supabase_auth_email(user.username),
                        password=password,
                        phone=user.phone,
                        metadata=build_supabase_user_metadata(user),
                    )
                except AuthProviderError as create_exc:
                    raise BadRequestError("密码更新失败，请稍后重试") from create_exc
                user.auth_user_id = supabase_user.id
                return
            raise BadRequestError("密码更新失败，请稍后重试") from exc

    @staticmethod
    async def _sync_supabase_user_metadata(user: User) -> None:
        if settings.AUTH_PROVIDER != "supabase" or user.auth_user_id is None:
            return
        try:
            await SupabaseAuthProvider().update_user(
                user.auth_user_id,
                metadata=build_supabase_user_metadata(user),
            )
        except AuthProviderError as exc:
            raise BadRequestError("账号信息更新失败，请稍后重试") from exc
