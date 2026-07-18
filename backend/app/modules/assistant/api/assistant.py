from typing import Annotated
import json

from fastapi import APIRouter, Depends, Form
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assistant.application.query_service import AssistantQueryService
from app.modules.assistant.application.replay_service import AssistantReplayService
from app.modules.assistant.contracts.main_agent import (
    AssistantMainMessageOut,
    AssistantPageContext,
    AssistantReplayListResponse,
)
from app.modules.identity.application.auth_service import CurrentActiveUserDep, ViewAuditLogsDep
from app.shared.db.database import get_db
from app.shared.web.exceptions import BadRequestError

router = APIRouter(prefix="/assistant", tags=["assistant"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_query_service(db: DbDep, current_user: CurrentActiveUserDep) -> AssistantQueryService:
    return AssistantQueryService(db, current_user)


def get_replay_service(db: DbDep, current_user: ViewAuditLogsDep) -> AssistantReplayService:
    return AssistantReplayService(db, current_user)


QueryServiceDep = Annotated[AssistantQueryService, Depends(get_query_service)]
ReplayServiceDep = Annotated[AssistantReplayService, Depends(get_replay_service)]


def _parse_page_context(raw_context: str | None) -> AssistantPageContext | None:
    if not raw_context or not raw_context.strip():
        return None
    try:
        parsed = json.loads(raw_context)
    except json.JSONDecodeError as exc:
        raise BadRequestError("AI 上下文格式不正确") from exc
    try:
        return AssistantPageContext.model_validate(parsed)
    except ValidationError as exc:
        raise BadRequestError("AI 上下文内容不合法") from exc


@router.post("/messages", response_model=AssistantMainMessageOut)
async def dispatch_assistant_message(
    service: QueryServiceDep,
    message: str | None = Form(None),
    conversation_id: str | None = Form(None),
    context: str | None = Form(None),
) -> AssistantMainMessageOut:
    return await service.dispatch_message(
        message=message,
        conversation_id=conversation_id,
        page_context=_parse_page_context(context),
    )


@router.get("/runs", response_model=AssistantReplayListResponse)
async def list_assistant_runs(
    service: ReplayServiceDep,
    conversation_id: str | None = None,
    skip: int = 0,
    limit: int = 50,
) -> AssistantReplayListResponse:
    return await service.list_runs(
        conversation_id=conversation_id,
        skip=max(skip, 0),
        limit=min(max(limit, 1), 100),
    )
