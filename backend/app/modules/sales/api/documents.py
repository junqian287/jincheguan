from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.application.auth_service import ManageSalesDep
from app.modules.sales.application.document_service import SalesDocumentService
from app.modules.sales.contracts.documents import SalesDocumentListResponse
from app.shared.db.database import get_db
from app.shared.web.date_range import to_business_day_end, to_business_day_start

router = APIRouter(prefix="/sales-documents", tags=["sales-documents"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


def get_service(db: DbDep, current_user: ManageSalesDep) -> SalesDocumentService:
    return SalesDocumentService(db, current_user)


ServiceDep = Annotated[SalesDocumentService, Depends(get_service)]


@router.get("", response_model=SalesDocumentListResponse)
async def list_sales_documents(
    service: ServiceDep,
    business_type: str = Query("零售", pattern="^(零售|批发)$"),
    kind: str | None = Query(None),
    status: str | None = Query(None),
    counterparty_name: str | None = Query(None),
    search: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
) -> SalesDocumentListResponse:
    return await service.list_documents(
        business_type=business_type,
        kind=kind,
        status=status,
        counterparty_name=counterparty_name,
        search=search,
        start_date=to_business_day_start(start_date),
        end_date=to_business_day_end(end_date),
        skip=skip,
        limit=limit,
    )
