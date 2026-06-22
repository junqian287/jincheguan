import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.config.settings import settings
from app.shared.web.exceptions import BadRequestError, NotFoundError
from app.shared.security.permissions import has_permission, normalize_permission_codes
from app.shared.security.security import assert_password_strength, get_password_hash
from app.modules.identity.domain.user import User
from app.modules.identity.contracts.user import (
    UserCreate,
    UserListResponse,
    UserOut,
    UserResetPassword,
    UserUpdate,
)
from app.modules.audit.application.audit_log_service import log_audit_event
from app.shared.db.query_utils import count_rows, paginate_scalars
from app.modules.identity.application.auth_providers import (
    AuthProviderError,
    SupabaseAuthProvider,
    build_supabase_auth_email,
    build_supabase_user_metadata,
)


class UserService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.company_id = current_user.company_id

    async def list_users(self, search: str | None = None, skip: int = 0, limit: int = 100) -> UserListResponse:
        await self._ensure_current_user_company_scope()
        stmt = select(User).where(User.tenant_id == self.company_id).order_by(User.created_at.desc())
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    User.username.ilike(like),
                    User.real_name.ilike(like),
                    User.phone.ilike(like),
                )
            )
        total = await count_rows(self.db, stmt)
        items = await paginate_scalars(self.db, stmt, skip=skip, limit=limit)
        return UserListResponse(total=total, items=[UserOut.model_validate(item) for item in items])

    async def create_user(self, data: UserCreate) -> UserOut:
        normalized_username = data.username.strip()
        normalized_phone = self._normalize_optional_text(data.phone)
        assert_password_strength(
            data.password,
            username=normalized_username,
            phone=normalized_phone,
        )
        await self._ensure_unique(None, normalized_username, normalized_phone)
        await self._ensure_current_user_company_scope()
        permission_codes = self._normalize_permissions(data.role, data.permissions)
        self._ensure_permission_assignment_allowed(data.role, permission_codes)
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
                        real_name=data.real_name.strip(),
                        tenant_id=str(self.company_id),
                        role=data.role,
                        auth_version=0,
                    ),
                )
            except AuthProviderError as exc:
                raise BadRequestError("账号信息无法使用，请更换后重试") from exc
            supabase_user_id = supabase_user.id

        user = User(
            id=user_id,
            tenant_id=self.company_id,
            auth_user_id=supabase_user_id,
            company_name=self.current_user.company_name or self.current_user.real_name.strip(),
            username=normalized_username,
            phone=normalized_phone,
            password_hash=(
                None if settings.AUTH_PROVIDER == "supabase" else get_password_hash(data.password)
            ),
            real_name=data.real_name.strip(),
            role=data.role,
            permission_codes=permission_codes,
            status=data.status,
        )
        self.db.add(user)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            if supabase_provider is not None and supabase_user_id is not None:
                await self._try_delete_supabase_user(supabase_provider, supabase_user_id)
            self._raise_identity_integrity_error(exc)
        await self.db.refresh(user)
        out = UserOut.model_validate(user)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create",
            resource_type="user",
            resource_id=user.id,
            resource_name=user.username,
            summary=f"创建用户 {user.username}",
            detail={"request": data.model_dump(mode="json", exclude={"password"}), "result": out.model_dump(mode="json")},
        )
        return out

    async def update_user(self, user_id: uuid.UUID, data: UserUpdate) -> UserOut:
        await self._ensure_current_user_company_scope()
        user = await self._get_user_or_404(user_id)
        before = UserOut.model_validate(user).model_dump(mode="json")
        next_role = data.role if data.role is not None else user.role
        next_status = data.status if data.status is not None else user.status
        next_permissions = self._resolve_next_permissions(user, next_role, data)
        old_phone = user.phone
        await self._ensure_company_admin_guard(user, next_role, next_status)
        self._ensure_self_management_guard(user, next_permissions, next_status)
        self._ensure_permission_assignment_allowed(next_role, next_permissions, target_user=user)
        if data.phone is not None:
            user.phone = self._normalize_optional_text(data.phone)
        if data.real_name is not None:
            user.real_name = data.real_name.strip()
        if data.role is not None:
            user.role = data.role
        user.permission_codes = next_permissions
        if data.status is not None:
            user.status = data.status
        await self._ensure_unique(user.id, user.username, user.phone)
        phone_changed = data.phone is not None and user.phone != old_phone
        metadata_changed = data.real_name is not None or data.role is not None or phone_changed
        if metadata_changed:
            await self._sync_supabase_user_identity(user, sync_phone=phone_changed)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            self._raise_identity_integrity_error(exc)
        await self.db.refresh(user)
        out = UserOut.model_validate(user)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update",
            resource_type="user",
            resource_id=user.id,
            resource_name=user.username,
            summary=f"更新用户 {user.username}",
            detail={
                "changes": data.model_dump(mode="json", exclude_none=True),
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def reset_password(self, user_id: uuid.UUID, data: UserResetPassword) -> None:
        await self._ensure_current_user_company_scope()
        user = await self._get_user_or_404(user_id)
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
        await self._sync_supabase_user_identity(user, sync_phone=False)
        await self.db.flush()
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="reset_password",
            resource_type="user",
            resource_id=user.id,
            resource_name=user.username,
            summary=f"重置用户密码 {user.username}",
            detail={"user_id": str(user.id), "username": user.username},
        )

    async def _get_user_or_404(self, user_id: uuid.UUID) -> User:
        result = await self.db.execute(
            select(User).where(User.id == user_id, User.tenant_id == self.company_id)
        )
        user = result.scalar_one_or_none()
        if user is None:
            raise NotFoundError("用户")
        return user

    async def _ensure_unique(self, user_id: uuid.UUID | None, username: str, phone: str | None) -> None:
        conditions = [func.lower(User.username) == username.lower()]
        if phone:
            conditions.append(User.phone == phone)
        stmt = select(User).where(or_(*conditions))
        if user_id is not None:
            stmt = stmt.where(User.id != user_id)
        result = await self.db.execute(stmt)
        if any(True for _ in result.scalars().all()):
            raise BadRequestError("账号信息无法使用，请更换后重试")

    async def _ensure_current_user_company_scope(self) -> None:
        if self.current_user.tenant_id is None:
            self.current_user.tenant_id = self.current_user.id
            await self.db.flush()
        if self.current_user.permission_codes is None:
            self.current_user.permission_codes = self._normalize_permissions(self.current_user.role, None)
            await self.db.flush()
        self.company_id = self.current_user.company_id

    async def _ensure_company_admin_guard(self, user: User, next_role: str, next_status: str) -> None:
        is_active_admin = user.role == "超级管理员" and user.status == "启用"
        remains_active_admin = next_role == "超级管理员" and next_status == "启用"
        if not is_active_admin or remains_active_admin:
            return

        result = await self.db.execute(
            select(func.count(User.id)).where(
                User.tenant_id == self.company_id,
                User.role == "超级管理员",
                User.status == "启用",
                User.id != user.id,
            )
        )
        remaining_admins = int(result.scalar_one() or 0)
        if remaining_admins == 0:
            raise BadRequestError("公司至少需要保留一个启用的超级管理员")

    def _resolve_next_permissions(
        self,
        user: User,
        next_role: str,
        data: UserUpdate,
    ) -> list[str]:
        if data.permissions is not None:
            return self._normalize_permissions(next_role, data.permissions)
        if data.role is not None:
            return self._normalize_permissions(next_role, None)
        return self._normalize_permissions(next_role, user.permission_codes)

    def _ensure_self_management_guard(
        self,
        user: User,
        next_permissions: list[str],
        next_status: str,
    ) -> None:
        if user.id != self.current_user.id:
            return
        if next_status != "启用":
            raise BadRequestError("不能停用当前登录账号")
        if not has_permission(next_permissions, "users.manage"):
            raise BadRequestError("不能移除当前登录账号的账号管理权限")

    def _ensure_permission_assignment_allowed(
        self,
        role: str,
        permission_codes: list[str],
        *,
        target_user: User | None = None,
    ) -> None:
        if self.current_user.is_platform_admin:
            return
        current_permissions = set(self.current_user.permissions)
        if role == "超级管理员" and self.current_user.role != "超级管理员":
            raise BadRequestError("不能分配高于当前账号的角色")
        extra_permissions = sorted(set(permission_codes) - current_permissions)
        if extra_permissions:
            raise BadRequestError("不能分配当前账号不具备的权限")
        if target_user is not None and target_user.id == self.current_user.id:
            return

    @staticmethod
    def _normalize_permissions(role: str, permissions: list[str] | None) -> list[str]:
        try:
            return normalize_permission_codes(role, permissions)
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc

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

    async def _reset_supabase_password(self, user: User, password: str) -> None:
        provider = SupabaseAuthProvider()
        if user.auth_user_id is not None:
            try:
                await provider.update_user_password(user.auth_user_id, password)
            except AuthProviderError as exc:
                raise BadRequestError("密码重置失败，请稍后重试") from exc
            return

        try:
            supabase_user = await provider.create_user(
                email=build_supabase_auth_email(user.username),
                password=password,
                phone=user.phone,
                metadata=build_supabase_user_metadata(user),
            )
        except AuthProviderError as exc:
            raise BadRequestError("密码重置失败，请稍后重试") from exc
        user.auth_user_id = supabase_user.id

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

    @staticmethod
    async def _try_delete_supabase_user(
        provider: SupabaseAuthProvider,
        auth_user_id: uuid.UUID,
    ) -> None:
        try:
            await provider.delete_user(auth_user_id)
        except AuthProviderError:
            return
