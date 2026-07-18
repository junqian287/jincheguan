import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Annotated
import logging

from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.config.settings import settings
from app.shared.db.database import get_db
from app.shared.db.rls import set_rls_context, set_rls_context_for_user
from app.shared.web.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.shared.security.permissions import (
    PermissionCode,
    has_permission,
    normalize_permission_codes,
)
from app.shared.security.security import (
    assert_password_strength,
    create_access_token,
    decode_access_token,
    get_password_hash,
    verify_password,
)
from app.shared.storage.service import storage_service
from app.modules.identity.domain.user import User
from app.modules.identity.contracts.auth import LoginInput, LoginOut
from app.modules.identity.contracts.user import (
    CompanyAccessSummary,
    PasswordUpdate,
    ProfileUpdate,
    UserOut,
)
from app.modules.admin.application.company_access_service import (
    company_access_denial_reason,
    ensure_company_access_for_user,
    is_company_access_allowed,
)
from app.modules.identity.application.auth_providers import (
    AuthProviderError,
    LocalAuthProvider,
    SupabaseAuthProvider,
    SupabaseAuthSession,
    SupabaseAuthUser,
    build_supabase_auth_email,
    build_supabase_user_metadata,
)

bearer_scheme = HTTPBearer(auto_error=False)
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IssuedLoginSession:
    response: LoginOut
    access_token: str
    session: SupabaseAuthSession | None


class AuthService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def login(self, data: LoginInput) -> LoginOut:
        issued = await self.login_session(data)
        return issued.response

    async def login_session(self, data: LoginInput) -> IssuedLoginSession:
        normalized = data.username.strip()
        if settings.AUTH_PROVIDER == "supabase":
            session, user = await self._login_with_supabase(normalized, data.password)
        else:
            user = await self._login_with_local(normalized, data.password)
            session = None
        if user.status != "启用":
            raise BadRequestError("该账号已停用")
        await self._ensure_company_scope(user)
        await set_rls_context_for_user(self.db, user)
        user.last_login_at = datetime.now(timezone.utc)
        await self.db.flush()
        await self.db.refresh(user)
        access_token = (
            session.access_token
            if session is not None
            else create_access_token(str(user.id), auth_version=user.auth_version)
        )
        result = LoginOut(user=await self._build_user_out(user))
        return IssuedLoginSession(response=result, access_token=access_token, session=session)

    async def get_me(self, user_id: uuid.UUID) -> UserOut:
        return await self._build_user_out(await self._get_user_or_404(user_id))

    async def update_profile(self, user_id: uuid.UUID, data: ProfileUpdate) -> UserOut:
        user = await self._get_user_or_404(user_id)
        await self._ensure_company_scope(user)
        await self._ensure_auth_mutation_allowed(user)
        old_phone = user.phone
        if data.real_name is not None:
            user.real_name = data.real_name.strip()
        if data.phone is not None:
            user.phone = self._normalize_optional_text(data.phone)
        if data.company_name is not None:
            if not user.is_company_admin:
                raise BadRequestError("只有超级管理员可以修改公司名称")
            await self._update_company_name_for_scope(
                company_id=user.company_id,
                company_name=data.company_name.strip(),
            )
        if "avatar_url" in data.model_fields_set:
            user.avatar_url = storage_service.normalize_object_reference(
                data.avatar_url,
                expected_owner_user_id=user.scope_owner_user_id,
            )
        await self._ensure_unique_identity(user.id, user.username, user.phone)
        phone_changed = data.phone is not None and user.phone != old_phone
        metadata_changed = data.real_name is not None or phone_changed
        if metadata_changed:
            await self._sync_supabase_user_identity(user, sync_phone=phone_changed)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            self._raise_identity_integrity_error(exc)
        await self.db.refresh(user)
        return await self._build_user_out(user)

    async def update_password(self, user_id: uuid.UUID, data: PasswordUpdate) -> None:
        user = await self._get_user_or_404(user_id)
        await self._ensure_company_scope(user)
        await self._ensure_auth_mutation_allowed(user)
        assert_password_strength(
            data.new_password,
            username=user.username,
            phone=user.phone,
        )
        if user.password_hash and verify_password(data.new_password, user.password_hash):
            raise BadRequestError("新密码不能与当前密码相同")
        if settings.AUTH_PROVIDER == "supabase":
            await self._update_supabase_password_with_current_password(user, data)
        elif not user.password_hash or not verify_password(data.current_password, user.password_hash):
            raise BadRequestError("当前密码不正确")
        user.password_hash = (
            None if settings.AUTH_PROVIDER == "supabase" else get_password_hash(data.new_password)
        )
        user.auth_version += 1
        await self._sync_supabase_user_identity(user, sync_phone=False)
        await self.db.flush()

    async def logout(self, user_id: uuid.UUID) -> None:
        user = await self._get_user_or_404(user_id)
        user.auth_version += 1
        if settings.AUTH_PROVIDER == "supabase":
            try:
                await self._sync_supabase_user_identity(user, sync_phone=False)
            except BadRequestError:
                logger.warning("supabase_auth_version_sync_failed_on_logout", exc_info=True)
        await self.db.flush()

    async def refresh_supabase_session(self, refresh_token: str) -> IssuedLoginSession:
        if settings.AUTH_PROVIDER != "supabase":
            raise BadRequestError("当前认证模式不支持刷新会话")
        try:
            session = await SupabaseAuthProvider().refresh_session(refresh_token)
        except AuthProviderError as exc:
            raise BadRequestError("登录状态已失效，请重新登录") from exc
        await set_rls_context(self.db, auth_user_id=session.user.id)
        user = await self._get_user_by_auth_user_id(session.user.id)
        if user is None:
            raise BadRequestError("登录用户不存在")
        if user.status != "启用":
            raise BadRequestError("该账号已停用")
        self._ensure_supabase_auth_version_matches(session.user, user)
        await set_rls_context_for_user(self.db, user)
        await self._ensure_auth_mutation_allowed(user)
        result = LoginOut(
            user=await self._build_user_out(user),
        )
        return IssuedLoginSession(
            response=result,
            access_token=session.access_token,
            session=session,
        )

    async def sign_out_supabase_session(self, access_token: str | None) -> None:
        if settings.AUTH_PROVIDER != "supabase" or not access_token:
            return
        try:
            await SupabaseAuthProvider().sign_out(access_token)
        except AuthProviderError:
            return

    async def _get_user_or_404(self, user_id: uuid.UUID) -> User:
        result = await self.db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user is None:
            raise NotFoundError("用户")
        return user

    async def _find_user_by_identifier(self, identifier: str) -> User | None:
        normalized = identifier.strip()
        result = await self.db.execute(
            select(User).where(or_(User.username == normalized, User.phone == normalized))
        )
        return result.scalar_one_or_none()

    async def _get_user_by_auth_user_id(self, auth_user_id: uuid.UUID) -> User | None:
        result = await self.db.execute(select(User).where(User.auth_user_id == auth_user_id))
        return result.scalar_one_or_none()

    async def _login_with_local(self, identifier: str, password: str) -> User:
        await set_rls_context(self.db, bypass=True)
        user = await LocalAuthProvider(self.db).authenticate(identifier, password)
        if user is None:
            raise BadRequestError("账号或密码错误")
        return user

    async def _login_with_supabase(self, identifier: str, password: str) -> tuple[SupabaseAuthSession, User]:
        provider = SupabaseAuthProvider()
        try:
            session = await provider.sign_in_with_password(identifier, password)
        except AuthProviderError as exc:
            raise BadRequestError("账号或密码错误") from exc

        await set_rls_context(self.db, auth_user_id=session.user.id)
        user = await self._get_user_by_auth_user_id(session.user.id)
        if user is None:
            raise BadRequestError("账号或密码错误")
        await set_rls_context_for_user(self.db, user)
        await self._sync_supabase_auth_version_after_password_login(provider, session.user, user)
        return session, user

    async def _sync_supabase_auth_version_after_password_login(
        self,
        provider: SupabaseAuthProvider,
        supabase_user: SupabaseAuthUser,
        user: User,
    ) -> None:
        try:
            self._ensure_supabase_auth_version_matches(supabase_user, user)
        except BadRequestError:
            await provider.update_user(
                user.auth_user_id or supabase_user.id,
                metadata=build_supabase_user_metadata(user),
            )

    async def _bind_supabase_user(self, user: User, supabase_user: SupabaseAuthUser) -> None:
        if user.auth_user_id is not None and user.auth_user_id != supabase_user.id:
            raise BadRequestError("账号或密码错误")
        existing = await self._get_user_by_auth_user_id(supabase_user.id)
        if existing is not None and existing.id != user.id:
            raise BadRequestError("账号或密码错误")
        user.auth_user_id = supabase_user.id
        user.password_hash = None

    async def _try_create_supabase_user(
        self,
        provider: SupabaseAuthProvider,
        user: User,
        password: str,
    ) -> None:
        if user.auth_user_id is not None:
            return
        try:
            supabase_user = await provider.create_user(
                email=build_supabase_auth_email(user.username),
                password=password,
                phone=user.phone,
                metadata=build_supabase_user_metadata(user),
            )
        except AuthProviderError:
            return
        await self._bind_supabase_user(user, supabase_user)

    async def _update_supabase_password_with_current_password(
        self,
        user: User,
        data: PasswordUpdate,
    ) -> None:
        provider = SupabaseAuthProvider()
        if user.auth_user_id is None:
            raise BadRequestError("当前账号尚未完成 Supabase Auth 迁移")

        try:
            session = await provider.sign_in_with_password(user.username, data.current_password)
            if session.user.id != user.auth_user_id:
                raise AuthProviderError("Supabase Auth user mismatch")
        except AuthProviderError as exc:
            raise BadRequestError("当前密码不正确") from exc
        try:
            await provider.update_user_password(user.auth_user_id, data.new_password)
        except AuthProviderError as exc:
            raise BadRequestError("密码更新失败，请稍后重试") from exc

    @staticmethod
    def _ensure_supabase_auth_version_matches(supabase_user: SupabaseAuthUser, user: User) -> None:
        metadata = supabase_user.metadata if isinstance(supabase_user.metadata, dict) else {}
        raw_version = metadata.get("auth_version", 0)
        try:
            provider_version = int(raw_version)
        except (TypeError, ValueError) as exc:
            raise BadRequestError("登录状态已失效，请重新登录") from exc
        if provider_version != int(user.auth_version or 0):
            raise BadRequestError("登录状态已失效，请重新登录")

    async def _sync_supabase_user_identity(self, user: User, *, sync_phone: bool) -> None:
        if settings.AUTH_PROVIDER != "supabase" or user.auth_user_id is None:
            return
        if sync_phone and not user.phone:
            raise BadRequestError("Supabase Auth 模式下不能清空已绑定账号手机号")
        try:
            await SupabaseAuthProvider().update_user(
                user.auth_user_id,
                phone=user.phone if sync_phone else None,
                metadata=build_supabase_user_metadata(user),
            )
        except AuthProviderError as exc:
            raise BadRequestError("账号信息更新失败，请稍后重试") from exc

    async def _ensure_unique_identity(
        self,
        user_id: uuid.UUID,
        username: str,
        phone: str | None,
    ) -> None:
        conditions = [func.lower(User.username) == username.lower()]
        if phone:
            conditions.append(User.phone == phone)
        stmt = select(User).where(User.id != user_id, or_(*conditions))
        result = await self.db.execute(stmt)
        if any(True for _ in result.scalars().all()):
            # 不区分用户名/手机号冲突，避免账号枚举侧信道。
            raise BadRequestError("账号信息无法使用，请更换后重试")

    async def _ensure_available_identity(self, username: str, phone: str | None) -> None:
        conditions = [func.lower(User.username) == username.lower()]
        if phone:
            conditions.append(User.phone == phone)
        result = await self.db.execute(select(User).where(or_(*conditions)))
        if any(True for _ in result.scalars().all()):
            raise BadRequestError("账号信息无法使用，请更换后重试")

    async def _ensure_company_scope(self, user: User) -> None:
        if user.tenant_id is None:
            user.tenant_id = user.id
            await self.db.flush()
        if user.permission_codes is None:
            user.permission_codes = normalize_permission_codes(user.role)
            await self.db.flush()

    async def _ensure_auth_mutation_allowed(self, user: User) -> None:
        if user.is_platform_admin:
            return
        access = await ensure_company_access_for_user(self.db, user)
        if not is_company_access_allowed(access):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=company_access_denial_reason(access),
            )

    async def _build_user_out(self, user: User) -> UserOut:
        access = await ensure_company_access_for_user(self.db, user)
        avatar_url = storage_service.resolve_access_url(
            user.avatar_url,
            expected_owner_user_id=user.scope_owner_user_id,
        )
        return UserOut.model_validate(user).model_copy(
            update={
                "company_access": CompanyAccessSummary.model_validate(access),
                "avatar_url": avatar_url,
            },
        )

    async def _update_company_name_for_scope(self, *, company_id: uuid.UUID, company_name: str) -> None:
        normalized = company_name.strip()
        if not normalized:
            raise BadRequestError("公司名称不能为空")
        result = await self.db.execute(select(User).where(User.tenant_id == company_id))
        users = list(result.scalars().all())
        for row in users:
            row.company_name = normalized

    @staticmethod
    def _raise_identity_integrity_error(exc: IntegrityError) -> None:
        message = str(exc.orig).lower()
        if "username" in message or "phone" in message:
            # 不区分用户名/手机号，避免账号枚举侧信道。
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


def set_auth_cookie(response: Response, token: str, *, max_age: int | None = None) -> None:
    response.set_cookie(
        key=settings.AUTH_COOKIE_NAME,
        value=token,
        max_age=max_age or settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
        domain=settings.AUTH_COOKIE_DOMAIN,
        path="/",
    )


def set_refresh_cookie(response: Response, token: str | None) -> None:
    if not token:
        return
    response.set_cookie(
        key=settings.AUTH_REFRESH_COOKIE_NAME,
        value=token,
        max_age=settings.SUPABASE_REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
        domain=settings.AUTH_COOKIE_DOMAIN,
        path="/",
    )


def set_supabase_session_cookies(response: Response, session: SupabaseAuthSession) -> None:
    set_auth_cookie(response, session.access_token, max_age=session.expires_in)
    set_refresh_cookie(response, session.refresh_token)


def clear_auth_cookie(response: Response) -> None:
    response.set_cookie(
        key=settings.AUTH_COOKIE_NAME,
        value="",
        max_age=0,
        expires=0,
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
        domain=settings.AUTH_COOKIE_DOMAIN,
        path="/",
    )
    response.set_cookie(
        key=settings.AUTH_REFRESH_COOKIE_NAME,
        value="",
        max_age=0,
        expires=0,
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
        domain=settings.AUTH_COOKIE_DOMAIN,
        path="/",
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value="",
        max_age=0,
        expires=0,
        httponly=False,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
        domain=settings.AUTH_COOKIE_DOMAIN,
        path="/",
    )


DbDep = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    request: Request,
    db: DbDep,
) -> User:
    token = request.cookies.get(settings.AUTH_COOKIE_NAME)
    if not token and credentials is not None:
        token = credentials.credentials
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="请先登录")
    if settings.AUTH_PROVIDER == "supabase":
        return await _get_current_user_from_supabase_token(token, db)
    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")
        if not user_id:
            raise ValueError
        parsed_user_id = uuid.UUID(str(user_id))
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="登录状态无效，请重新登录"
        ) from exc

    await set_rls_context(db, bypass=True)
    result = await db.execute(select(User).where(User.id == parsed_user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录用户不存在")
    if user.status != "启用":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="该账号已停用")
    token_version = payload.get("ver", 0)
    try:
        normalized_token_version = int(token_version)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="登录状态无效，请重新登录"
        ) from exc
    if normalized_token_version != user.auth_version:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录状态已失效，请重新登录")
    await set_rls_context_for_user(db, user)
    return user


async def _get_current_user_from_supabase_token(token: str, db: AsyncSession) -> User:
    try:
        supabase_user = await SupabaseAuthProvider().get_user_for_access_token(token)
    except AuthProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录状态无效，请重新登录",
        ) from exc

    await set_rls_context(db, auth_user_id=supabase_user.id)
    result = await db.execute(select(User).where(User.auth_user_id == supabase_user.id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录用户不存在")
    if user.status != "启用":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="该账号已停用")
    try:
        AuthService._ensure_supabase_auth_version_matches(supabase_user, user)
    except BadRequestError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录状态已失效，请重新登录",
        ) from exc
    await set_rls_context_for_user(db, user)
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


async def get_current_active_user(current_user: CurrentUserDep, db: DbDep) -> User:
    if current_user.is_platform_admin:
        return current_user
    access = await ensure_company_access_for_user(db, current_user)
    if not is_company_access_allowed(access):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=company_access_denial_reason(access),
        )
    return current_user


CurrentActiveUserDep = Annotated[User, Depends(get_current_active_user)]


async def require_super_admin(current_user: CurrentUserDep) -> User:
    if current_user.role != "超级管理员":
        raise ForbiddenError("只有超级管理员可以执行该操作")
    return current_user


SuperAdminDep = Annotated[User, Depends(require_super_admin)]


async def require_platform_admin(current_user: CurrentUserDep) -> User:
    if not current_user.is_platform_admin:
        raise ForbiddenError("只有平台管理员可以执行该操作")
    return current_user


PlatformAdminDep = Annotated[User, Depends(require_platform_admin)]


def require_permission(permission: PermissionCode):
    async def dependency(current_user: CurrentUserDep) -> User:
        if not has_permission(current_user.permissions, permission):
            raise ForbiddenError()
        return current_user

    return dependency


def require_permissions(*permissions: PermissionCode):
    async def dependency(current_user: CurrentUserDep) -> User:
        missing_permissions = [
            permission
            for permission in permissions
            if not has_permission(current_user.permissions, permission)
        ]
        if missing_permissions:
            raise ForbiddenError()
        return current_user

    return dependency


def require_any_permission(*permissions: PermissionCode):
    async def dependency(current_user: CurrentUserDep) -> User:
        if not any(has_permission(current_user.permissions, permission) for permission in permissions):
            raise ForbiddenError()
        return current_user

    return dependency


ManageUsersDep = Annotated[User, Depends(require_permission("users.manage"))]
ManageWarehousesDep = Annotated[User, Depends(require_permission("warehouses.manage"))]
ManageBusinessSettingsDep = Annotated[User, Depends(require_permission("business_settings.manage"))]
ViewAuditLogsDep = Annotated[User, Depends(require_permission("audit.view"))]
ManageInventoryDep = Annotated[User, Depends(require_permission("inventory.manage"))]
ManageCounterpartiesDep = Annotated[User, Depends(require_permission("counterparties.manage"))]
ManagePurchasesDep = Annotated[User, Depends(require_permission("purchase.manage"))]
AccessStockInDep = Annotated[
    User,
    Depends(require_any_permission("purchase.manage", "purchase.submit", "purchase.approve")),
]
SubmitStockInDep = Annotated[
    User,
    Depends(require_any_permission("purchase.manage", "purchase.submit")),
]
ApproveStockInDep = Annotated[
    User,
    Depends(require_any_permission("purchase.manage", "purchase.approve")),
]
ManageSalesDep = Annotated[User, Depends(require_permission("sales.manage"))]
ManageInspectionDep = Annotated[User, Depends(require_permission("inspection.manage"))]
ManageFinanceDep = Annotated[User, Depends(require_permission("finance.manage"))]
ViewProfitDep = Annotated[User, Depends(require_permission("profit.view"))]
ManageAccountsDep = Annotated[User, Depends(require_permission("accounts.manage"))]
ManageSalesAndCounterpartiesDep = Annotated[
    User,
    Depends(require_permissions("sales.manage", "counterparties.manage")),
]
