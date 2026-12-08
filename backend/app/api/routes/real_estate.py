import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.deps_correlation import get_correlation_id
from app.domain.errors import NotFoundError
from app.models.project import Project
from app.models.real_estate import RealEstateProperty
from app.schemas.real_estate import (
    RealEstatePropertyCreate,
    RealEstatePropertyResponse,
    RealEstatePropertyUpdate,
)
from app.services import audit_service
from app.services.permission_service import assert_company_access, require_permission

router = APIRouter(prefix="/real-estate", tags=["real-estate"])


def _validate_project(
    db: Session, *, company_id: uuid.UUID, project_id: uuid.UUID | None
) -> None:
    if project_id is None:
        return
    project = db.get(Project, project_id)
    if project is None or project.company_id != company_id:
        raise NotFoundError("El proyecto vinculado no existe en la compañía")


@router.post("", response_model=RealEstatePropertyResponse, status_code=201)
def create_property(
    payload: RealEstatePropertyCreate,
    db: Session = Depends(get_db),
    user=Depends(require_permission("asset.fixed_asset", "create")),
    correlation_id: str = Depends(get_correlation_id),
):
    assert_company_access(
        db,
        user_id=user.id,
        resource="asset.fixed_asset",
        action="create",
        company_id=payload.company_id,
    )
    _validate_project(db, company_id=payload.company_id, project_id=payload.project_id)
    row = RealEstateProperty(**payload.model_dump())
    db.add(row)
    db.flush()
    audit_service.record(
        db,
        actor_user_id=user.id,
        action="asset.real_estate.create",
        entity_type="asset.real_estate",
        entity_id=row.id,
        company_id=row.company_id,
        project_id=row.project_id,
        before=None,
        after={
            "name": row.name,
            "type": row.property_type,
            "legalStatus": row.legal_status,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(row)
    return RealEstatePropertyResponse.model_validate(row, from_attributes=True)


@router.get("", response_model=list[RealEstatePropertyResponse])
def list_properties(
    company_id: uuid.UUID = Query(alias="companyId"),
    db: Session = Depends(get_db),
    user=Depends(require_permission("asset.fixed_asset", "read")),
):
    assert_company_access(
        db,
        user_id=user.id,
        resource="asset.fixed_asset",
        action="read",
        company_id=company_id,
    )
    rows = db.execute(
        select(RealEstateProperty)
        .where(RealEstateProperty.company_id == company_id)
        .order_by(RealEstateProperty.name)
    ).scalars()
    return [RealEstatePropertyResponse.model_validate(row, from_attributes=True) for row in rows]


@router.get("/{property_id}", response_model=RealEstatePropertyResponse)
def get_property(
    property_id: uuid.UUID,
    db: Session = Depends(get_db),
    user=Depends(require_permission("asset.fixed_asset", "read")),
):
    row = db.get(RealEstateProperty, property_id)
    if row is None:
        raise NotFoundError(f"RealEstateProperty {property_id} no existe")
    assert_company_access(
        db,
        user_id=user.id,
        resource="asset.fixed_asset",
        action="read",
        company_id=row.company_id,
    )
    return RealEstatePropertyResponse.model_validate(row, from_attributes=True)


@router.put("/{property_id}", response_model=RealEstatePropertyResponse)
def update_property(
    property_id: uuid.UUID,
    payload: RealEstatePropertyUpdate,
    db: Session = Depends(get_db),
    user=Depends(require_permission("asset.fixed_asset", "update")),
    correlation_id: str = Depends(get_correlation_id),
):
    row = db.get(RealEstateProperty, property_id)
    if row is None:
        raise NotFoundError(f"RealEstateProperty {property_id} no existe")
    assert_company_access(
        db,
        user_id=user.id,
        resource="asset.fixed_asset",
        action="update",
        company_id=row.company_id,
    )
    if payload.company_id is not None and payload.company_id != row.company_id:
        raise NotFoundError("No se puede mover el expediente a otra compañía")
    _validate_project(db, company_id=row.company_id, project_id=payload.project_id)
    before = {
        "name": row.name,
        "legalStatus": row.legal_status,
        "projectId": str(row.project_id) if row.project_id else None,
    }
    for field, value in payload.model_dump(exclude={"company_id"}).items():
        setattr(row, field, value)
    audit_service.record(
        db,
        actor_user_id=user.id,
        action="asset.real_estate.update",
        entity_type="asset.real_estate",
        entity_id=row.id,
        company_id=row.company_id,
        project_id=row.project_id,
        before=before,
        after={
            "name": row.name,
            "legalStatus": row.legal_status,
            "projectId": str(row.project_id) if row.project_id else None,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(row)
    return RealEstatePropertyResponse.model_validate(row, from_attributes=True)
