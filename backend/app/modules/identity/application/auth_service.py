import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.config.settings import settings
from app.shared.db.database import get_db
from app.shared.web.exceptions import BadRequestError, NotFoundError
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
from app.modules.identity.domain.user import User
from app.modules.identity.contracts.auth import LoginInput, LoginOut, RegisterInput
from app.modules.identity.contracts.user import PasswordUpdate, ProfileUpdate, UserOut
from app.modules.admin.application.company_settings_service import ensure_company_settings

bearer_scheme = HTTPBearer(auto_error=False)


class AuthService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def login(self, data: LoginInput) -> LoginOut:
        normalized = data.username.strip()
        result = await self.db.execute(
            select(User).where(or_(User.username == normalized, User.phone == normalized))
        )
        user = result.scalar_one_or_none()
        if user is None or not verify_password(data.password, user.password_hash):
            raise BadRequestError("账号或密码错误")
        if user.status != "启用":
            raise BadRequestError("该账号已停用")
        await self._ensure_company_scope(user)
        user.last_login_at = datetime.now(timezone.utc)
        await self.db.flush()
        await self.db.refresh(user)
        return LoginOut(
            access_token=create_access_token(str(user.id), auth_version=user.auth_version),
            user=UserOut.model_validate(user),
        )

    async def register(self, data: RegisterInput) -> LoginOut:
        normalized_username = data.username.strip()
        normalized_phone = self._normalize_optional_text(data.phone)
        normalized_company_name = data.company_name.strip()
        normalized_real_name = data.real_name.strip()
        if not normalized_username:
            raise BadRequestError("用户名不能为空")
        if not normalized_company_name:
            raise BadRequestError("公司名称不能为空")
        if not normalized_real_name:
            raise BadRequestError("联系人不能为空")
        assert_password_strength(
            data.password,
            username=normalized_username,
            phone=normalized_phone,
        )

        await self._ensure_available_identity(
            username=normalized_username,
            phone=normalized_phone,
        )

        now = datetime.now(timezone.utc)
        user_id = uuid.uuid4()
        user = User(
            id=user_id,
            tenant_id=user_id,
            company_name=normalized_company_name,
            username=normalized_username,
            phone=normalized_phone,
            password_hash=get_password_hash(data.password),
            real_name=normalized_real_name,
            role="超级管理员",
            permission_codes=normalize_permission_codes("超级管理员"),
            status="启用",
            last_login_at=now,
            trial_started_at=now,
            trial_ends_at=now + timedelta(days=7),
        )
        self.db.add(user)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            self._raise_identity_integrity_error(exc)

        await ensure_company_settings(self.db, owner_user_id=user.id)
        await self.db.refresh(user)
        return LoginOut(
            access_token=create_access_token(str(user.id), auth_version=user.auth_version),
            user=UserOut.model_validate(user),
        )

    async def get_me(self, user_id: uuid.UUID) -> UserOut:
        return UserOut.model_validate(await self._get_user_or_404(user_id))

    async def update_profile(self, user_id: uuid.UUID, data: ProfileUpdate) -> UserOut:
        user = await self._get_user_or_404(user_id)
        await self._ensure_company_scope(user)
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
        await self._ensure_unique_identity(user.id, user.username, user.phone)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            self._raise_identity_integrity_error(exc)
        await self.db.refresh(user)
        return UserOut.model_validate(user)

    async def update_password(self, user_id: uuid.UUID, data: PasswordUpdate) -> None:
        from app.shared.security.security import get_password_hash

        user = await self._get_user_or_404(user_id)
        if not verify_password(data.current_password, user.password_hash):
            raise BadRequestError("当前密码不正确")
        assert_password_strength(
            data.new_password,
            username=user.username,
            phone=user.phone,
        )
        if verify_password(data.new_password, user.password_hash):
            raise BadRequestError("新密码不能与当前密码相同")
        user.password_hash = get_password_hash(data.new_password)
        user.auth_version += 1
        await self.db.flush()

    async def logout(self, user_id: uuid.UUID) -> None:
        user = await self._get_user_or_404(user_id)
        user.auth_version += 1
        await self.db.flush()

    async def _get_user_or_404(self, user_id: uuid.UUID) -> User:
        result = await self.db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user is None:
            raise NotFoundError("用户")
        return user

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


def set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.AUTH_COOKIE_NAME,
        value=token,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
        domain=settings.AUTH_COOKIE_DOMAIN,
        path="/",
    )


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
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


async def require_super_admin(current_user: CurrentUserDep) -> User:
    if current_user.role != "超级管理员":
        raise BadRequestError("只有超级管理员可以执行该操作")
    return current_user


SuperAdminDep = Annotated[User, Depends(require_super_admin)]


def require_permission(permission: PermissionCode):
    async def dependency(current_user: CurrentUserDep) -> User:
        if not has_permission(current_user.permissions, permission):
            raise BadRequestError("当前账号没有权限执行该操作")
        return current_user

    return dependency


ManageUsersDep = Annotated[User, Depends(require_permission("users.manage"))]
ManageWarehousesDep = Annotated[User, Depends(require_permission("warehouses.manage"))]
ManageBusinessSettingsDep = Annotated[User, Depends(require_permission("business_settings.manage"))]
ViewAuditLogsDep = Annotated[User, Depends(require_permission("audit.view"))]
ManageInventoryDep = Annotated[User, Depends(require_permission("inventory.manage"))]
ManageCounterpartiesDep = Annotated[User, Depends(require_permission("counterparties.manage"))]
ManagePurchasesDep = Annotated[User, Depends(require_permission("purchase.manage"))]
ManageSalesDep = Annotated[User, Depends(require_permission("sales.manage"))]
ManageInspectionDep = Annotated[User, Depends(require_permission("inspection.manage"))]
ManageFinanceDep = Annotated[User, Depends(require_permission("finance.manage"))]
ManageAccountsDep = Annotated[User, Depends(require_permission("accounts.manage"))]
