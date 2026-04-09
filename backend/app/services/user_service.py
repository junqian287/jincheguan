import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.core.security import get_password_hash
from app.models.user import User
from app.schemas.user import UserCreate, UserListResponse, UserOut, UserResetPassword, UserUpdate


class UserService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_users(self, search: str | None = None) -> UserListResponse:
        stmt = select(User).order_by(User.created_at.desc())
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    User.username.ilike(like),
                    User.real_name.ilike(like),
                    User.phone.ilike(like),
                )
            )
        result = await self.db.execute(stmt)
        items = list(result.scalars().all())
        return UserListResponse(total=len(items), items=[UserOut.model_validate(item) for item in items])

    async def create_user(self, data: UserCreate) -> UserOut:
        await self._ensure_unique(None, data.username.strip(), self._normalize_optional_text(data.phone))
        user = User(
            username=data.username.strip(),
            phone=self._normalize_optional_text(data.phone),
            password_hash=get_password_hash(data.password),
            real_name=data.real_name.strip(),
            role=data.role,
            status=data.status,
        )
        self.db.add(user)
        await self.db.flush()
        await self.db.refresh(user)
        return UserOut.model_validate(user)

    async def update_user(self, user_id: uuid.UUID, data: UserUpdate) -> UserOut:
        user = await self._get_user_or_404(user_id)
        if data.phone is not None:
            user.phone = self._normalize_optional_text(data.phone)
        if data.real_name is not None:
            user.real_name = data.real_name.strip()
        if data.role is not None:
            user.role = data.role
        if data.status is not None:
            user.status = data.status
        await self._ensure_unique(user.id, user.username, user.phone)
        await self.db.flush()
        await self.db.refresh(user)
        return UserOut.model_validate(user)

    async def reset_password(self, user_id: uuid.UUID, data: UserResetPassword) -> None:
        user = await self._get_user_or_404(user_id)
        user.password_hash = get_password_hash(data.password)
        await self.db.flush()

    async def _get_user_or_404(self, user_id: uuid.UUID) -> User:
        result = await self.db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user is None:
            raise NotFoundError("用户")
        return user

    async def _ensure_unique(self, user_id: uuid.UUID | None, username: str, phone: str | None) -> None:
        stmt = select(User)
        if user_id is not None:
            stmt = stmt.where(User.id != user_id)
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
