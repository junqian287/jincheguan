from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.application.auth_service import ManagePurchasesDep
from app.modules.procurement.application.document_service import PurchaseDocumentService
from app.modules.procurement.contracts.documents import PurchaseDocumentListResponse
from app.shared.db.database import get_db
from app.shared.web.date_range import to_business_day_end, to_business_day_start

router = APIRouter(prefix="/purchase-documents", tags=["purchase-documents"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManagePurchasesDep) -> PurchaseDocumentService:
    return PurchaseDocumentService(db, current_user)


ServiceDep = Annotated[PurchaseDocumentService, Depends(get_service)]


@router.get("", response_model=PurchaseDocumentListResponse)
async def list_purchase_documents(
    service: ServiceDep,
    kind: str | None = Query(None),
    status: str | None = Query(None),
    counterparty_name: str | None = Query(None),
    search: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> PurchaseDocumentListResponse:
    return await service.list_documents(
        kind=kind,
        status=status,
        counterparty_name=counterparty_name,
        search=search,
        start_date=to_business_day_start(start_date),
        end_date=to_business_day_end(end_date),
        skip=skip,
        limit=limit,
    )
