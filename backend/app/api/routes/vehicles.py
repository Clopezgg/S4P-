import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.deps_correlation import get_correlation_id
from app.models.equipment import Equipment
from app.models.vehicle import VehicleProfile
from app.schemas.vehicle import VehicleProfileCreate, VehicleProfileResponse
from app.services import audit_service
from app.services.permission_service import assert_company_access, require_permission

router = APIRouter(prefix="/vehicles", tags=["vehicles"])


@router.post("", response_model=VehicleProfileResponse, status_code=status.HTTP_201_CREATED)
def create_vehicle(payload: VehicleProfileCreate, db: Session = Depends(get_db), user=Depends(require_permission("equipment.equipment", "create")), correlation_id: str = Depends(get_correlation_id)):
    assert_company_access(db, user_id=user.id, resource="equipment.equipment", action="create", company_id=payload.company_id)
    equipment = db.get(Equipment, payload.equipment_id)
    if equipment is None or equipment.company_id != payload.company_id:
        raise HTTPException(status_code=422, detail="El equipo debe existir dentro de la misma compañía")
    if db.execute(select(VehicleProfile.id).where(VehicleProfile.equipment_id == payload.equipment_id)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="El equipo ya tiene un expediente vehicular")
    row = VehicleProfile(**payload.model_dump())
    db.add(row)
    db.flush()
    audit_service.record(db, actor_user_id=user.id, action="equipment.vehicle.create", entity_type="equipment.vehicle", entity_id=row.id, company_id=row.company_id, project_id=equipment.project_id, before=None, after={"equipmentId": str(row.equipment_id), "make": row.make, "model": row.model, "year": row.model_year}, correlation_id=correlation_id)
    db.commit()
    db.refresh(row)
    return VehicleProfileResponse.model_validate(row, from_attributes=True)


@router.get("", response_model=list[VehicleProfileResponse])
def list_vehicles(company_id: uuid.UUID = Query(alias="companyId"), db: Session = Depends(get_db), user=Depends(require_permission("equipment.equipment", "read"))):
    assert_company_access(db, user_id=user.id, resource="equipment.equipment", action="read", company_id=company_id)
    rows = db.execute(select(VehicleProfile).where(VehicleProfile.company_id == company_id).order_by(VehicleProfile.make, VehicleProfile.model)).scalars()
    return [VehicleProfileResponse.model_validate(row, from_attributes=True) for row in rows]
