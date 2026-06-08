from typing import Annotated
import json

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assistant.application.knowledge_service import AssistantKnowledgeService
from app.modules.assistant.application.editable_draft_service import AssistantEditableDraftService
from app.modules.assistant.application.stock_in_agent_service import (
    AssistantStockInAgentService,
    UploadedAssistantImage,
)
from app.modules.assistant.application.main_agent_service import (
    _extract_stock_in_context_override,
)
from app.modules.assistant.application.graph import AssistantLangGraphService
from app.modules.assistant.application.replay_service import AssistantReplayService
from app.modules.assistant.contracts.main_agent import (
    AssistantMainMessageOut,
    AssistantPageContext,
    AssistantReplayListResponse,
)
from app.modules.assistant.contracts.draft import (
    AssistantDraftActionOut,
    AssistantDraftUpdateIn,
    AssistantDraftVersionIn,
    AssistantEditableDraftOut,
)
from app.modules.assistant.contracts.knowledge import (
    AssistantKnowledgeArticleOut,
    AssistantKnowledgeListResponse,
    AssistantKnowledgeUpsert,
)
from app.modules.assistant.contracts.stock_in_agent import AssistantStockInPrepareOut
from app.modules.identity.application.auth_service import (
    CurrentActiveUserDep,
    ManageBusinessSettingsDep,
    ManagePurchasesDep,
    ViewAuditLogsDep,
)
from app.modules.procurement.application.vin_ocr_service import read_vin_ocr_image_bytes
from app.shared.db.database import get_db
from app.shared.web.exceptions import BadRequestError

router = APIRouter(prefix="/assistant", tags=["assistant"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManagePurchasesDep) -> AssistantStockInAgentService:
    return AssistantStockInAgentService(db, current_user)


def get_main_service(db: DbDep, current_user: CurrentActiveUserDep) -> AssistantLangGraphService:
    return AssistantLangGraphService(db, current_user)


def get_replay_service(db: DbDep, current_user: ViewAuditLogsDep) -> AssistantReplayService:
    return AssistantReplayService(db, current_user)


def get_knowledge_service(db: DbDep, current_user: CurrentActiveUserDep) -> AssistantKnowledgeService:
    return AssistantKnowledgeService(db, current_user)


def get_knowledge_manage_service(db: DbDep, current_user: ManageBusinessSettingsDep) -> AssistantKnowledgeService:
    return AssistantKnowledgeService(db, current_user)


def get_editable_draft_service(db: DbDep, current_user: ManagePurchasesDep) -> AssistantEditableDraftService:
    return AssistantEditableDraftService(db, current_user)


ServiceDep = Annotated[AssistantStockInAgentService, Depends(get_service)]
MainServiceDep = Annotated[AssistantLangGraphService, Depends(get_main_service)]
ReplayServiceDep = Annotated[AssistantReplayService, Depends(get_replay_service)]
KnowledgeServiceDep = Annotated[AssistantKnowledgeService, Depends(get_knowledge_service)]
KnowledgeManageServiceDep = Annotated[AssistantKnowledgeService, Depends(get_knowledge_manage_service)]
EditableDraftServiceDep = Annotated[AssistantEditableDraftService, Depends(get_editable_draft_service)]


async def _read_uploaded_images(files: list[UploadFile]) -> list[UploadedAssistantImage]:
    images: list[UploadedAssistantImage] = []
    for file in files:
        content_type = (file.content_type or "").strip().lower()
        image_bytes = await read_vin_ocr_image_bytes(
            filename=file.filename,
            content_type=content_type,
            read_chunk=file.read,
        )
        images.append(
            UploadedAssistantImage(
                file_name=file.filename or "车辆标签图片",
                content_type=content_type,
                image_bytes=image_bytes,
            )
        )
    return images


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
    service: MainServiceDep,
    files: list[UploadFile] | None = File(None, description="用户上传图片"),
    message: str | None = Form(None),
    supplier_name: str | None = Form(None),
    warehouse_name: str | None = Form(None),
    conversation_id: str | None = Form(None),
    context: str | None = Form(None),
) -> AssistantMainMessageOut:
    images = await _read_uploaded_images(files or [])
    return await service.dispatch_message(
        message=message,
        images=images,
        supplier_name=supplier_name,
        warehouse_name=warehouse_name,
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


@router.get("/drafts/{draft_id}", response_model=AssistantEditableDraftOut)
async def get_assistant_draft(
    draft_id: str,
    service: EditableDraftServiceDep,
) -> AssistantEditableDraftOut:
    return await service.get_draft(draft_id)


@router.patch("/drafts/{draft_id}", response_model=AssistantEditableDraftOut)
async def update_assistant_draft(
    draft_id: str,
    payload: AssistantDraftUpdateIn,
    service: EditableDraftServiceDep,
) -> AssistantEditableDraftOut:
    return await service.update_draft(draft_id, payload)


@router.post("/drafts/{draft_id}/validate", response_model=AssistantEditableDraftOut)
async def validate_assistant_draft(
    draft_id: str,
    service: EditableDraftServiceDep,
) -> AssistantEditableDraftOut:
    return await service.validate_draft(draft_id)


@router.post("/drafts/{draft_id}/confirm", response_model=AssistantDraftActionOut)
async def confirm_assistant_draft(
    draft_id: str,
    payload: AssistantDraftVersionIn,
    service: EditableDraftServiceDep,
) -> AssistantDraftActionOut:
    return await service.confirm_draft(draft_id, payload)


@router.post("/drafts/{draft_id}/cancel", response_model=AssistantEditableDraftOut)
async def cancel_assistant_draft(
    draft_id: str,
    payload: AssistantDraftVersionIn,
    service: EditableDraftServiceDep,
) -> AssistantEditableDraftOut:
    return await service.cancel_draft(draft_id, payload)


@router.get("/knowledge", response_model=AssistantKnowledgeListResponse)
async def list_assistant_knowledge(
    service: KnowledgeServiceDep,
) -> AssistantKnowledgeListResponse:
    articles = await service.list_articles()
    return AssistantKnowledgeListResponse(
        items=[
            AssistantKnowledgeArticleOut(
                key=item.key,
                title=item.title,
                content=item.content,
                tags=list(item.tags),
                source=item.source,
            )
            for item in articles
        ]
    )


@router.post("/knowledge", response_model=AssistantKnowledgeArticleOut)
async def upsert_assistant_knowledge(
    payload: AssistantKnowledgeUpsert,
    service: KnowledgeManageServiceDep,
) -> AssistantKnowledgeArticleOut:
    item = await service.upsert_custom_article(
        key=payload.key or payload.title,
        title=payload.title,
        content=payload.content,
        tags=payload.tags,
    )
    return AssistantKnowledgeArticleOut(
        key=item.key,
        title=item.title,
        content=item.content,
        tags=list(item.tags),
        source=item.source,
    )


@router.delete("/knowledge/{key}", status_code=204)
async def delete_assistant_knowledge(
    key: str,
    service: KnowledgeManageServiceDep,
) -> Response:
    await service.delete_custom_article(key=key)
    return Response(status_code=204)


@router.post("/stock-in/prepare", response_model=AssistantStockInPrepareOut)
async def prepare_stock_in_from_images(
    service: ServiceDep,
    files: list[UploadFile] = File(..., description="车辆标签图片"),
    message: str | None = Form(None),
    supplier_name: str | None = Form(None),
    warehouse_name: str | None = Form(None),
) -> AssistantStockInPrepareOut:
    images = await _read_uploaded_images(files)
    context_override = _extract_stock_in_context_override((message or "").strip())
    return await service.prepare_stock_in(
        images=images,
        supplier_name=supplier_name or context_override.supplier_name,
        warehouse_name=warehouse_name or context_override.warehouse_name,
    )
