import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.web.exceptions import BadRequestError, NotFoundError
from app.shared.security.security import get_password_hash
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
        await self._ensure_unique(None, data.username.strip(), self._normalize_optional_text(data.phone))
        await self._ensure_current_user_company_scope()
        user = User(
            tenant_id=self.company_id,
            company_name=self.current_user.company_name or self.current_user.real_name.strip(),
            username=data.username.strip(),
            phone=self._normalize_optional_text(data.phone),
            password_hash=get_password_hash(data.password),
            real_name=data.real_name.strip(),
            role=data.role,
            status=data.status,
        )
        self.db.add(user)
        try:
            await self.db.flush()
        except IntegrityError as exc:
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
        await self._ensure_company_admin_guard(user, next_role, next_status)
        if data.phone is not None:
            user.phone = self._normalize_optional_text(data.phone)
        if data.real_name is not None:
            user.real_name = data.real_name.strip()
        if data.role is not None:
            user.role = data.role
        if data.status is not None:
            user.status = data.status
        await self._ensure_unique(user.id, user.username, user.phone)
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
        user.password_hash = get_password_hash(data.password)
        user.auth_version += 1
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
        for row in result.scalars().all():
            if row.username.casefold() == username.casefold():
                raise BadRequestError("用户名已存在")
            if phone and row.phone == phone:
                raise BadRequestError("手机号已存在")

    async def _ensure_current_user_company_scope(self) -> None:
        if self.current_user.tenant_id is None:
            self.current_user.tenant_id = self.current_user.id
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

    @staticmethod
    def _raise_identity_integrity_error(exc: IntegrityError) -> None:
        message = str(exc.orig).lower()
        if "username" in message:
            raise BadRequestError("用户名已存在") from exc
        if "phone" in message:
            raise BadRequestError("手机号已存在") from exc
        raise

    @staticmethod
    def _normalize_optional_text(value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None
