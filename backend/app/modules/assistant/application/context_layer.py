from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.modules.assistant.contracts.main_agent import AssistantPageContext
from app.modules.identity.domain.user import User


@dataclass(frozen=True)
class AssistantRuntimeContext:
    user_id: str
    owner_user_id: str
    company_id: str
    company_name: str | None
    role: str
    permissions: tuple[str, ...]
    page: AssistantPageContext

    def to_model_context(self) -> dict[str, Any]:
        return {
            "user": {
                "id": self.user_id,
                "company_id": self.company_id,
                "company_name": self.company_name,
                "role": self.role,
                "permissions": list(self.permissions),
            },
            "tenant_scope": {
                "owner_user_id": self.owner_user_id,
            },
            "page": self.page.model_dump(mode="json", exclude_none=True),
        }

    def to_audit_detail(self) -> dict[str, Any]:
        return self.to_model_context()


def build_runtime_context(
    *,
    current_user: User,
    page_context: AssistantPageContext | None,
) -> AssistantRuntimeContext:
    return AssistantRuntimeContext(
        user_id=str(current_user.id),
        owner_user_id=str(current_user.scope_owner_user_id),
        company_id=str(current_user.company_id),
        company_name=current_user.company_name,
        role=current_user.role,
        permissions=tuple(current_user.permissions),
        page=page_context or AssistantPageContext(),
    )
