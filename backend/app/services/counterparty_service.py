import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, NotFoundError
from app.models.counterparty import Counterparty
from app.models.user import User
from app.schemas.counterparty import (
    CounterpartyCreate,
    CounterpartyListResponse,
    CounterpartyOut,
    CounterpartyUpdate,
)


class CounterpartyService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user

    async def list_counterparties(
        self,
        role: str | None = None,
        status: str | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> CounterpartyListResponse:
        result = await self.db.execute(
            select(Counterparty)
            .where(Counterparty.owner_user_id == self.current_user.id)
            .order_by(Counterparty.created_at.desc())
        )
        rows = list(result.scalars().all())

        if role and role != "全部":
            rows = [row for row in rows if role in (row.roles or [])]
        if status and status != "全部":
            rows = [row for row in rows if row.status == status]
        if search and search.strip():
            keyword = search.strip().lower()
            rows = [
                row for row in rows
                if keyword in row.name.lower()
                or keyword in (row.contact_name or "").lower()
                or keyword in (row.phone or "").lower()
            ]

        total = len(rows)
        items = rows[skip: skip + limit]
        return CounterpartyListResponse(
            total=total,
            items=[CounterpartyOut.model_validate(item) for item in items],
        )

    async def get_counterparty(self, counterparty_id: uuid.UUID) -> CounterpartyOut:
        return CounterpartyOut.model_validate(await self._get_or_404(counterparty_id))

    async def create_counterparty(self, data: CounterpartyCreate) -> CounterpartyOut:
        payload = self._normalize_payload(data.model_dump())
        await self._ensure_name_unique(payload["name"])
        item = Counterparty(**payload)
        item.owner_user_id = self.current_user.id
        self.db.add(item)
        await self.db.flush()
        return CounterpartyOut.model_validate(item)

    async def update_counterparty(self, counterparty_id: uuid.UUID, data: CounterpartyUpdate) -> CounterpartyOut:
        item = await self._get_or_404(counterparty_id)
        payload = self._normalize_payload(data.model_dump(exclude_unset=True))
        next_name = payload.get("name")
        if next_name and next_name != item.name:
            await self._ensure_name_unique(next_name, exclude_id=item.id)
        for field, value in payload.items():
            setattr(item, field, value)
        await self.db.flush()
        return CounterpartyOut.model_validate(item)

    async def delete_counterparty(self, counterparty_id: uuid.UUID) -> None:
        item = await self._get_or_404(counterparty_id)
        await self.db.delete(item)
        await self.db.flush()

    async def _get_or_404(self, counterparty_id: uuid.UUID) -> Counterparty:
        result = await self.db.execute(
            select(Counterparty).where(
                Counterparty.id == counterparty_id,
                Counterparty.owner_user_id == self.current_user.id,
            )
        )
        item = result.scalar_one_or_none()
        if not item:
            raise NotFoundError("往来对象")
        return item

    async def _ensure_name_unique(self, name: str, exclude_id: uuid.UUID | None = None) -> None:
        result = await self.db.execute(
            select(Counterparty).where(Counterparty.owner_user_id == self.current_user.id)
        )
        for row in result.scalars().all():
            if exclude_id is not None and row.id == exclude_id:
                continue
            if row.name.casefold() == name.casefold():
                raise BadRequestError(f"往来单位名称重复：{name}")

    @staticmethod
    def _normalize_payload(payload: dict) -> dict:
        subject_type = payload.get("subject_type") or "企业"
        name = (payload.get("name") or "").strip()
        if not name:
            raise BadRequestError("对象名称不能为空")

        roles = payload.get("roles") or []
        normalized_roles: list[str] = []
        seen_roles: set[str] = set()
        for role in roles:
            normalized = role.strip()
            if not normalized or normalized in seen_roles:
                continue
            seen_roles.add(normalized)
            normalized_roles.append(normalized)
        if not normalized_roles:
            raise BadRequestError("请至少选择一个往来单位角色")

        contact_name = CounterpartyService._normalize_optional_text(payload.get("contact_name"))
        if subject_type == "个人" and contact_name == name:
            contact_name = None

        return {
            **payload,
            "subject_type": subject_type,
            "name": name,
            "roles": normalized_roles,
            "contact_name": contact_name,
            "phone": CounterpartyService._normalize_optional_text(payload.get("phone")),
            "address": CounterpartyService._normalize_optional_text(payload.get("address")),
            "remark": CounterpartyService._normalize_optional_text(payload.get("remark")),
        }

    @staticmethod
    def _normalize_optional_text(value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None
