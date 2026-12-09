import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.intelligence import IntelligenceBrief
from app.services import intelligence_service
from app.services.permission_service import assert_company_access, require_permission

router = APIRouter(prefix="/intelligence", tags=["intelligence"])


@router.get("/financial-brief", response_model=IntelligenceBrief)
def financial_brief(company_id: uuid.UUID = Query(alias="companyId"), db: Session = Depends(get_db), user=Depends(require_permission("intelligence.insight", "read"))):
    assert_company_access(db, user_id=user.id, resource="intelligence.insight", action="read", company_id=company_id)
    return intelligence_service.financial_brief(db, user_id=user.id, company_id=company_id)
