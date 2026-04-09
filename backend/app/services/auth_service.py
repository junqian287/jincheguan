import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import BadRequestError, NotFoundError
from app.core.security import create_access_token, decode_access_token, verify_password
from app.models.user import User
from app.schemas.auth import LoginInput, LoginOut
from app.schemas.user import PasswordUpdate, ProfileUpdate, UserOut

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
        user.last_login_at = datetime.now(timezone.utc)
        await self.db.flush()
        await self.db.refresh(user)
        return LoginOut(
            access_token=create_access_token(str(user.id)),
            user=UserOut.model_validate(user),
        )

    async def get_me(self, user_id: uuid.UUID) -> UserOut:
        return UserOut.model_validate(await self._get_user_or_404(user_id))

    async def update_profile(self, user_id: uuid.UUID, data: ProfileUpdate) -> UserOut:
        user = await self._get_user_or_404(user_id)
        if data.real_name is not None:
            user.real_name = data.real_name.strip()
        if data.phone is not None:
            user.phone = self._normalize_optional_text(data.phone)
        await self._ensure_unique_identity(user.id, user.username, user.phone)
        await self.db.flush()
        await self.db.refresh(user)
        return UserOut.model_validate(user)

    async def update_password(self, user_id: uuid.UUID, data: PasswordUpdate) -> None:
        from app.core.security import get_password_hash

        user = await self._get_user_or_404(user_id)
        if not verify_password(data.current_password, user.password_hash):
            raise BadRequestError("当前密码不正确")
        user.password_hash = get_password_hash(data.new_password)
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
        stmt = select(User).where(User.id != user_id)
        result = await self.db.execute(stmt)
        for row in result.scalars().all():
            if row.username == username:
                raise BadRequestError("用户名已存在")
            if phone and row.phone == phone:
                raise BadRequestError("手机号已存在")

    @staticmethod
    def _normalize_optional_text(value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


DbDep = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbDep,
) -> User:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="请先登录")
    try:
        payload = decode_access_token(credentials.credentials)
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
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


async def require_super_admin(current_user: CurrentUserDep) -> User:
    if current_user.role != "超级管理员":
        raise BadRequestError("只有超级管理员可以执行该操作")
    return current_user


SuperAdminDep = Annotated[User, Depends(require_super_admin)]
