import uuid

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.web.exceptions import BadRequestError, NotFoundError
from app.modules.partners.domain.counterparty import Counterparty, CounterpartyRoleAssignment
from app.modules.identity.domain.user import User
from app.modules.partners.contracts.counterparty import (
    CounterpartyCreate,
    CounterpartyListResponse,
    CounterpartyOut,
    CounterpartyUpdate,
)
from app.modules.audit.application.audit_log_service import log_audit_event
from app.shared.db.query_utils import count_rows, paginate_scalars


class CounterpartyService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.owner_user_id = current_user.scope_owner_user_id

    async def list_counterparties(
        self,
        role: str | None = None,
        status: str | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> CounterpartyListResponse:
        if role and role != "全部":
            base_stmt = (
                select(Counterparty)
                .select_from(CounterpartyRoleAssignment)
                .join(Counterparty, CounterpartyRoleAssignment.counterparty_id == Counterparty.id)
                .where(
                    Counterparty.owner_user_id == self.owner_user_id,
                    CounterpartyRoleAssignment.owner_user_id == self.owner_user_id,
                    CounterpartyRoleAssignment.role == role,
                )
                .order_by(Counterparty.created_at.desc())
            )
        else:
            base_stmt = (
                select(Counterparty)
                .where(Counterparty.owner_user_id == self.owner_user_id)
                .order_by(Counterparty.created_at.desc())
            )
        if status and status != "全部":
            base_stmt = base_stmt.where(Counterparty.status == status)
        if search and search.strip():
            keyword = search.strip().lower()
            like = f"%{keyword}%"
            base_stmt = base_stmt.where(
                or_(
                    Counterparty.name.ilike(like),
                    Counterparty.contact_name.ilike(like),
                    Counterparty.phone.ilike(like),
                )
            )

        total = await count_rows(self.db, base_stmt)
        items = await paginate_scalars(self.db, base_stmt, skip=skip, limit=limit)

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
        item.owner_user_id = self.owner_user_id
        self.db.add(item)
        await self.db.flush()
        await self._replace_role_assignments(item, item.roles)
        await self.db.refresh(item)
        out = CounterpartyOut.model_validate(item)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="create",
            resource_type="counterparty",
            resource_id=item.id,
            resource_name=item.name,
            summary=f"创建往来对象 {item.name}",
            detail={"request": data.model_dump(mode="json"), "result": out.model_dump(mode="json")},
        )
        return out

    async def update_counterparty(self, counterparty_id: uuid.UUID, data: CounterpartyUpdate) -> CounterpartyOut:
        item = await self._get_or_404(counterparty_id)
        before = CounterpartyOut.model_validate(item).model_dump(mode="json")
        payload = self._normalize_payload(data.model_dump(exclude_unset=True))
        next_name = payload.get("name")
        if next_name and next_name != item.name:
            await self._ensure_name_unique(next_name, exclude_id=item.id)
        for field, value in payload.items():
            setattr(item, field, value)
        await self.db.flush()
        if "roles" in payload:
            await self._replace_role_assignments(item, item.roles)
        await self.db.refresh(item)
        out = CounterpartyOut.model_validate(item)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="update",
            resource_type="counterparty",
            resource_id=item.id,
            resource_name=item.name,
            summary=f"更新往来对象 {item.name}",
            detail={
                "changes": data.model_dump(mode="json", exclude_none=True),
                "before": before,
                "after": out.model_dump(mode="json"),
            },
        )
        return out

    async def delete_counterparty(self, counterparty_id: uuid.UUID) -> None:
        item = await self._get_or_404(counterparty_id)
        snapshot = CounterpartyOut.model_validate(item).model_dump(mode="json")
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="delete",
            resource_type="counterparty",
            resource_id=item.id,
            resource_name=item.name,
            summary=f"删除往来对象 {item.name}",
            detail={"before": snapshot},
        )
        await self.db.delete(item)
        await self.db.flush()

    async def _get_or_404(self, counterparty_id: uuid.UUID) -> Counterparty:
        result = await self.db.execute(
            select(Counterparty).where(
                Counterparty.id == counterparty_id,
                Counterparty.owner_user_id == self.owner_user_id,
            )
        )
        item = result.scalar_one_or_none()
        if not item:
            raise NotFoundError("往来对象")
        return item

    async def _ensure_name_unique(self, name: str, exclude_id: uuid.UUID | None = None) -> None:
        result = await self.db.execute(
            select(Counterparty).where(Counterparty.owner_user_id == self.owner_user_id)
        )
        for row in result.scalars().all():
            if exclude_id is not None and row.id == exclude_id:
                continue
            if row.name.casefold() == name.casefold():
                raise BadRequestError(f"往来单位名称重复：{name}")

    async def _replace_role_assignments(self, item: Counterparty, roles: list[str]) -> None:
        await self.db.execute(
            delete(CounterpartyRoleAssignment).where(
                CounterpartyRoleAssignment.counterparty_id == item.id
            )
        )
        for role in roles:
            self.db.add(
                CounterpartyRoleAssignment(
                    counterparty_id=item.id,
                    owner_user_id=item.owner_user_id,
                    role=role,
                )
            )
        await self.db.flush()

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
