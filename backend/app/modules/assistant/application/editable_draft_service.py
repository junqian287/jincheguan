from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assistant.application.stock_in_agent_service import AssistantStockInAgentService
from app.modules.assistant.contracts.draft import (
    AssistantDraftActionOut,
    AssistantDraftUpdateIn,
    AssistantDraftVersionIn,
    AssistantEditableDraftOut,
)
from app.modules.audit.application.audit_log_service import log_audit_event
from app.modules.identity.domain.user import User
from app.shared.web.exceptions import BadRequestError


class AssistantEditableDraftService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.stock_in_agent = AssistantStockInAgentService(db, current_user)

    async def get_draft(self, draft_id: str) -> AssistantEditableDraftOut:
        draft = await self.stock_in_agent.get_editable_stock_in_draft(draft_id)
        if draft.action_type != "stock_in_auto":
            raise BadRequestError("暂不支持编辑这类 AI 草稿")
        return draft

    async def update_draft(
        self,
        draft_id: str,
        payload: AssistantDraftUpdateIn,
    ) -> AssistantEditableDraftOut:
        before = await self.stock_in_agent.get_editable_stock_in_draft(draft_id)
        draft = await self.stock_in_agent.update_editable_stock_in_draft(draft_id, payload)
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="assistant.draft_update",
            resource_type="assistant_draft",
            resource_no=draft_id,
            resource_name=draft.action_type,
            summary="更新 AI 入库草稿",
            detail={
                "action_type": draft.action_type,
                "draft_id": draft_id,
                "company_id": str(self.current_user.company_id),
                "before": before.submit_payload,
                "after": draft.submit_payload,
                "validation_errors": [item.model_dump(mode="json") for item in draft.validation_errors],
            },
        )
        return draft

    async def validate_draft(self, draft_id: str) -> AssistantEditableDraftOut:
        return await self.stock_in_agent.validate_editable_stock_in_draft(draft_id)

    async def confirm_draft(
        self,
        draft_id: str,
        payload: AssistantDraftVersionIn,
    ) -> AssistantDraftActionOut:
        before = await self.stock_in_agent.get_editable_stock_in_draft(draft_id)
        stock_in_auto, _stock_in = await self.stock_in_agent.confirm_editable_stock_in_draft(
            draft_id,
            version=payload.version,
        )
        draft = None
        try:
            draft = await self.stock_in_agent.get_editable_stock_in_draft(draft_id)
        except Exception:
            draft = None
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="assistant.draft_confirm",
            resource_type="assistant_draft",
            resource_no=draft_id,
            resource_name=before.action_type,
            summary="确认 AI 入库草稿",
            detail={
                "action_type": before.action_type,
                "draft_id": draft_id,
                "company_id": str(self.current_user.company_id),
                "ai_extracted_values": before.stock_in.model_dump(mode="json") if before.stock_in else None,
                "final_values": before.submit_payload,
                "result": stock_in_auto.model_dump(mode="json"),
            },
        )
        return AssistantDraftActionOut(
            message=stock_in_auto.message,
            draft=draft,
            stock_in_auto=stock_in_auto.model_dump(mode="json"),
        )

    async def cancel_draft(
        self,
        draft_id: str,
        payload: AssistantDraftVersionIn,
    ) -> AssistantEditableDraftOut:
        before = await self.stock_in_agent.get_editable_stock_in_draft(draft_id)
        draft = await self.stock_in_agent.cancel_editable_stock_in_draft(
            draft_id,
            version=payload.version,
        )
        await log_audit_event(
            self.db,
            current_user=self.current_user,
            action="assistant.draft_cancel",
            resource_type="assistant_draft",
            resource_no=draft_id,
            resource_name=before.action_type,
            summary="取消 AI 入库草稿",
            detail={
                "action_type": before.action_type,
                "draft_id": draft_id,
                "company_id": str(self.current_user.company_id),
                "before": before.submit_payload,
            },
        )
        return draft
