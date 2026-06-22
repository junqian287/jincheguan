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
from app.shared.security.pii_crypto import decrypt_id_card_number, encrypt_id_card_number
from app.shared.storage.service import storage_service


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
            items=[self._serialize_counterparty(item) for item in items],
        )

    async def get_counterparty(self, counterparty_id: uuid.UUID) -> CounterpartyOut:
        return self._serialize_counterparty(await self._get_or_404(counterparty_id))

    async def create_counterparty(self, data: CounterpartyCreate) -> CounterpartyOut:
        payload = self._normalize_payload(data.model_dump())
        self._validate_id_card_assets(payload)
        self._persist_id_card_cipher(payload)
        await self._ensure_name_unique(payload["name"])
        item = Counterparty(**payload)
        item.owner_user_id = self.owner_user_id
        self.db.add(item)
        await self.db.flush()
        await self._replace_role_assignments(item, item.roles)
        await self.db.refresh(item)
        out = self._serialize_counterparty(item)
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
        before = self._serialize_counterparty(item).model_dump(mode="json")
        raw_payload = data.model_dump(exclude_unset=True)
        # 详情接口返回的身份证号已脱敏（含 ``*``）。如果前端把脱敏值原样回传，
        # 视为"未修改"，避免覆盖原始数据。
        if "id_card_number" in raw_payload:
            value = raw_payload.get("id_card_number")
            if isinstance(value, str) and "*" in value:
                raw_payload.pop("id_card_number", None)
        payload = self._normalize_payload(raw_payload, partial=True)
        self._validate_id_card_assets(payload)
        self._persist_id_card_cipher(payload)
        next_name = payload.get("name")
        if next_name and next_name != item.name:
            await self._ensure_name_unique(next_name, exclude_id=item.id)
        for field, value in payload.items():
            setattr(item, field, value)
        await self.db.flush()
        if "roles" in payload:
            await self._replace_role_assignments(item, item.roles)
        await self.db.refresh(item)
        out = self._serialize_counterparty(item)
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
        snapshot = self._serialize_counterparty(item).model_dump(mode="json")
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

    def _serialize_counterparty(self, item: Counterparty) -> CounterpartyOut:
        payload = CounterpartyOut.model_validate(item).model_dump()
        payload["id_card_number"] = self._mask_id_card_number(
            decrypt_id_card_number(item.id_card_number)
        )
        payload["id_card_front_url"] = storage_service.resolve_access_url(
            item.id_card_front_key or item.id_card_front_url,
            expected_owner_user_id=self.owner_user_id,
        )
        payload["id_card_back_url"] = storage_service.resolve_access_url(
            item.id_card_back_key or item.id_card_back_url,
            expected_owner_user_id=self.owner_user_id,
        )
        return CounterpartyOut.model_validate(payload)

    @staticmethod
    def _mask_id_card_number(value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if len(stripped) < 8:
            return stripped
        return f"{stripped[:4]}{'*' * (len(stripped) - 8)}{stripped[-4:]}"

    @staticmethod
    def _persist_id_card_cipher(payload: dict) -> None:
        if "id_card_number" not in payload:
            return
        payload["id_card_number"] = encrypt_id_card_number(payload.get("id_card_number"))

    def _validate_id_card_assets(self, payload: dict) -> None:
        for field in ("id_card_front_key", "id_card_back_key"):
            value = payload.get(field)
            if value is None:
                continue
            try:
                normalized = storage_service.normalize_object_reference(
                    value, expected_owner_user_id=self.owner_user_id
                )
            except BadRequestError as exc:
                raise BadRequestError("身份证图片不属于当前账户") from exc
            payload[field] = normalized
        for field in ("id_card_front_url", "id_card_back_url"):
            value = payload.get(field)
            if value is None:
                continue
            try:
                normalized = storage_service.normalize_object_reference(
                    value, expected_owner_user_id=self.owner_user_id
                )
                if normalized == value.strip():
                    normalized = storage_service.normalize_external_url(value)
            except BadRequestError as exc:
                raise BadRequestError("身份证图片 URL 无效") from exc
            payload[field] = normalized

    @staticmethod
    def _normalize_payload(payload: dict, *, partial: bool = False) -> dict:
        normalized_payload = {**payload}

        if "subject_type" in payload or not partial:
            normalized_payload["subject_type"] = payload.get("subject_type") or "企业"

        if "name" in payload or not partial:
            name = (payload.get("name") or "").strip()
            if not name:
                raise BadRequestError("对象名称不能为空")
            normalized_payload["name"] = name

        if "roles" in payload or not partial:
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
            normalized_payload["roles"] = normalized_roles

        optional_text_fields = (
            "contact_name",
            "phone",
            "address",
            "id_card_number",
            "id_card_front_key",
            "id_card_front_url",
            "id_card_back_key",
            "id_card_back_url",
            "remark",
        )
        for field in optional_text_fields:
            if field in payload or not partial:
                normalized_payload[field] = CounterpartyService._normalize_optional_text(
                    payload.get(field)
                )

        if (
            normalized_payload.get("subject_type") == "个人"
            and normalized_payload.get("contact_name")
            and normalized_payload.get("name")
            and normalized_payload["contact_name"] == normalized_payload["name"]
        ):
            normalized_payload["contact_name"] = None

        return normalized_payload

    @staticmethod
    def _normalize_optional_text(value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None
