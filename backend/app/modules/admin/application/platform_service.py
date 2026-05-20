import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.application.company_access_service import ensure_company_access
from app.modules.admin.application.company_settings_service import ensure_company_settings
from app.modules.admin.contracts.platform import (
    PlatformAdminPasswordReset,
    PlatformCompanyCreate,
    PlatformCompanyListResponse,
    PlatformCompanyOut,
    PlatformCompanyUpdate,
)
from app.modules.admin.domain.company_access import CompanyAccess
from app.modules.audit.application.audit_log_service import log_audit_event
from app.modules.identity.application.auth_providers import (
    AuthProviderError,
    SupabaseAuthProvider,
    build_supabase_auth_email,
    build_supabase_user_metadata,
)
from app.modules.identity.contracts.user import CompanyAccessSummary
from app.modules.identity.domain.user import User
from app.shared.config.settings import settings
from app.shared.db.rls import set_rls_context
from app.shared.security.permissions import normalize_permission_codes
from app.shared.security.security import assert_password_strength, get_password_hash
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
            items.append(self._to_out(user, access))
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

        await ensure_company_settings(self.db, owner_user_id=user.id)
        await self.db.refresh(user)
        await self.db.refresh(access)
        out = self._to_out(user, access)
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
        before = self._to_out(user, access).model_dump(mode="json")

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
        out = self._to_out(user, access)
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
        return or_(User.tenant_id == User.id, User.tenant_id.is_(None))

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
    def _to_out(user: User, access: CompanyAccess) -> PlatformCompanyOut:
        return PlatformCompanyOut(
            id=user.company_id,
            company_name=user.company_name,
            admin_user_id=user.id,
            username=user.username,
            phone=user.phone,
            real_name=user.real_name,
            user_status=user.status,
            access=CompanyAccessSummary.model_validate(access),
            created_at=user.created_at,
            last_login_at=user.last_login_at,
        )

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
        if user.auth_user_id is None:
            raise BadRequestError("当前账号尚未完成 Supabase Auth 迁移")
        try:
            await SupabaseAuthProvider().update_user_password(user.auth_user_id, password)
        except AuthProviderError as exc:
            raise BadRequestError("密码更新失败，请稍后重试") from exc
