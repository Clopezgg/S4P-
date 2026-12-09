import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.deps_correlation import get_correlation_id
from app.models.module_configuration import ModuleConfiguration
from app.schemas.module_configuration import (
    ModuleConfigurationResponse,
    ModuleConfigurationUpdate,
)
from app.services import audit_service
from app.services.permission_service import assert_company_access, require_permission
from app.services.root_security_service import assert_root_authorized

router = APIRouter(prefix="/system/modules", tags=["system"])
_KEY = re.compile(r"^[a-z][a-z0-9-]{1,63}$")


@router.get("", response_model=list[ModuleConfigurationResponse])
def list_modules(
    company_id: uuid.UUID = Query(alias="companyId"),
    db: Session = Depends(get_db),
    user=Depends(require_permission("core.company", "read")),
):
    assert_company_access(
        db,
        user_id=user.id,
        resource="core.company",
        action="read",
        company_id=company_id,
    )
    rows = db.scalars(
        select(ModuleConfiguration)
        .where(ModuleConfiguration.company_id == company_id)
        .order_by(ModuleConfiguration.display_order, ModuleConfiguration.module_key)
    ).all()
    return [ModuleConfigurationResponse.model_validate(row, from_attributes=True) for row in rows]


@router.put("/{module_key}", response_model=ModuleConfigurationResponse)
def set_module(
    module_key: str,
    payload: ModuleConfigurationUpdate,
    request: Request,
    company_id: uuid.UUID = Query(alias="companyId"),
    db: Session = Depends(get_db),
    user=Depends(require_permission("sys.module", "manage")),
    correlation_id: str = Depends(get_correlation_id),
):
    assert_root_authorized(db, request=request, user=user)
    assert_company_access(
        db,
        user_id=user.id,
        resource="sys.module",
        action="manage",
        company_id=company_id,
    )
    if not _KEY.fullmatch(module_key):
        raise HTTPException(422, "Clave de módulo inválida")
    row = db.scalar(
        select(ModuleConfiguration)
        .where(
            ModuleConfiguration.company_id == company_id,
            ModuleConfiguration.module_key == module_key,
        )
        .with_for_update()
    )
    before = None
    if row is None:
        row = ModuleConfiguration(
            company_id=company_id,
            module_key=module_key,
            **payload.model_dump(),
        )
        db.add(row)
    else:
        before = {
            "label": row.label,
            "isVisible": row.is_visible,
            "displayOrder": row.display_order,
        }
        row.label = payload.label
        row.is_visible = payload.is_visible
        row.display_order = payload.display_order
    db.flush()
    audit_service.record(
        db,
        actor_user_id=user.id,
        action="sys.module.configure",
        entity_type="sys.module",
        entity_id=row.id,
        company_id=company_id,
        before=before,
        after={
            "label": row.label,
            "isVisible": row.is_visible,
            "displayOrder": row.display_order,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(row)
    return ModuleConfigurationResponse.model_validate(row, from_attributes=True)
