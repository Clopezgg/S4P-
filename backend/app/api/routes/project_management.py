import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.deps_correlation import get_correlation_id
from app.domain.errors import NotAuthorizedError
from app.models.cost_center import CostCenter
from app.models.crm import Customer
from app.models.project import Project
from app.models.company import Company
from app.models.supplier import SupplierContract
from app.repositories import project_repository
from app.schemas.project_control import (
    ProjectFinancialSummaryResponse,
    ProjectLifecycleResponse,
    ProjectResponse,
    ProjectSpendingResponse,
    ProjectStatusTransitionRequest,
    ProjectUpdateRequest,
    WorkAgreementRequest,
)
from app.services import (
    audit_service,
    project_financial_service,
    project_lifecycle_service,
)
from app.services.permission_service import (
    accessible_project_ids,
    assert_company_access,
    assert_project_access,
    require_permission,
    user_has_permission,
)
from app.services.project_close_blockers import check_close_blockers

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("/{project_id}/spending", response_model=ProjectSpendingResponse)
def project_spending(project_id: uuid.UUID, db: Session = Depends(get_db),
                     offset: int = Query(default=0, ge=0), limit: int = Query(default=25, ge=1, le=100),
                     date_from: date | None = Query(default=None, alias="dateFrom"),
                     date_to: date | None = Query(default=None, alias="dateTo"),
                     work_project_id: uuid.UUID | None = Query(default=None, alias="workProjectId"),
                     expense_status: str | None = Query(default=None, alias="status", pattern="^(POSTED|REVERSED)$"),
                     search: str | None = Query(default=None, max_length=100),
                     user=Depends(require_permission("project", "read"))) -> ProjectSpendingResponse:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="La fecha inicial no puede ser posterior a la final")
    project = _get_project_or_404(db, project_id)
    assert_project_access(db, user_id=user.id, resource="project", action="read", project_id=project.id)
    include_remittances = True
    try:
        assert_company_access(db, user_id=user.id, resource="treasury.remittance", action="read", company_id=project.company_id)
    except NotAuthorizedError:
        include_remittances = False
    result = project_financial_service.get_spending(
        db, project_id=project_id,
        allowed_project_ids=accessible_project_ids(db, user_id=user.id, resource="project", action="read"),
        include_remittances=include_remittances,
        offset=offset, limit=limit,
        date_from=date_from, date_to=date_to,
        work_project_id=work_project_id, expense_status=expense_status, search=search,
    )
    return ProjectSpendingResponse(**result)


@router.patch("/{project_id}/work-agreement")
def set_work_agreement(project_id: uuid.UUID, payload: WorkAgreementRequest,
                       db: Session = Depends(get_db),
                       user=Depends(require_permission("project", "update")),
                       correlation_id: str = Depends(get_correlation_id)):
    assert_project_access(db, user_id=user.id, resource="project", action="update", project_id=project_id)
    project = project_repository.get_by_id_for_update(db, project_id)
    if project is None or project.parent_project_id is None:
        raise HTTPException(422, "Selecciona un trabajo individual de la obra.")
    if project.status in ("CANCELLED", "ARCHIVED", "CLOSED"):
        raise HTTPException(409, "El trabajo no admite cambios de acuerdo en su estado actual.")
    if db.scalar(select(Project.id).where(Project.parent_project_id == project.id).limit(1)):
        raise HTTPException(422, "Configura los trabajos individuales, no un consolidado.")
    if db.scalar(select(SupplierContract.id).where(
        SupplierContract.company_id == project.company_id,
        SupplierContract.project_id == project.id,
        SupplierContract.status.in_(("ACTIVE", "COMPLETED")),
    ).limit(1)):
        raise HTTPException(409, "El importe acordado proviene del contrato vigente.")
    if len(payload.reason.strip()) < 10:
        raise HTTPException(422, "Indica el motivo y la fuente del importe acordado.")
    company = db.get(Company, project.company_id)
    details = {"agreedAmount": str(payload.agreed_amount), "currencyCode": project.currency_code or company.functional_currency_code,
               "reason": payload.reason.strip()}
    audit_service.record(db, actor_user_id=user.id, action="project.work_agreement.set", entity_type="project",
                         entity_id=project.id, project_id=project.id, company_id=project.company_id,
                         before=project_financial_service.work_agreement(db, project), after=details,
                         correlation_id=correlation_id)
    db.commit()
    return details


def _get_project_or_404(db: Session, project_id: uuid.UUID) -> Project:
    project = project_repository.get_by_id(db, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proyecto no encontrado")
    return project


def _validate_project_references(db: Session, *, project: Project, values: dict) -> None:
    customer_id = values.get("customer_id")
    if customer_id is not None:
        customer = db.get(Customer, customer_id)
        if customer is None or customer.company_id != project.company_id:
            raise HTTPException(status_code=422, detail="El cliente no pertenece a la compañía del proyecto")

    cost_center_id = values.get("cost_center_id")
    if cost_center_id is not None:
        cost_center = db.get(CostCenter, cost_center_id)
        if cost_center is None or cost_center.company_id != project.company_id:
            raise HTTPException(status_code=422, detail="El centro de costo no pertenece a la compañía del proyecto")

    planned_start = values.get("planned_start", project.planned_start)
    planned_end = values.get("planned_end", project.planned_end)
    if planned_start and planned_end and planned_end < planned_start:
        raise HTTPException(
            status_code=422,
            detail="La fecha final prevista no puede ser anterior a la fecha de inicio",
        )


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: uuid.UUID,
    payload: ProjectUpdateRequest,
    db: Session = Depends(get_db),
    user=Depends(require_permission("project", "update")),
    correlation_id: str = Depends(get_correlation_id),
) -> ProjectResponse:
    """Edit project master data with the semantic project:update permission."""
    project = _get_project_or_404(db, project_id)
    assert_company_access(
        db, user_id=user.id, resource="project", action="update", company_id=project.company_id
    )
    values = payload.model_dump(exclude_unset=True)
    if values.get("parent_project_id"):
        assert_project_access(db, user_id=user.id, resource="project", action="read", project_id=values["parent_project_id"])
    _validate_project_references(db, project=project, values=values)

    before = {
        "parentProjectId": str(project.parent_project_id) if project.parent_project_id else None,
        "name": project.name,
        "code": project.code,
        "customerId": str(project.customer_id) if project.customer_id else None,
        "manager": project.manager,
        "plannedStart": str(project.planned_start) if project.planned_start else None,
        "plannedEnd": str(project.planned_end) if project.planned_end else None,
    }
    project_repository.update_project(db, project=project, values=values)
    audit_service.record(
        db,
        actor_user_id=user.id,
        action="project.update",
        entity_type="project",
        entity_id=project.id,
        company_id=project.company_id,
        project_id=project.id,
        before=before,
        after={
            "parentProjectId": str(project.parent_project_id) if project.parent_project_id else None,
            "name": project.name,
            "code": project.code,
            "customerId": str(project.customer_id) if project.customer_id else None,
            "manager": project.manager,
            "plannedStart": str(project.planned_start) if project.planned_start else None,
            "plannedEnd": str(project.planned_end) if project.planned_end else None,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(project)
    return ProjectResponse.model_validate(project, from_attributes=True)


@router.get("/{project_id}/lifecycle", response_model=ProjectLifecycleResponse)
def project_lifecycle(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    user=Depends(require_permission("project", "read")),
) -> ProjectLifecycleResponse:
    """Vista autoritativa del ciclo de vida: estado actual + transiciones
    permitidas (con etiqueta ES y si son sensibles). El frontend NO debe tener
    su propio grafo de transiciones — consume esto."""
    project = _get_project_or_404(db, project_id)
    assert_company_access(
        db, user_id=user.id, resource="project", action="read", company_id=project.company_id
    )
    return ProjectLifecycleResponse.model_validate(
        project_lifecycle_service.lifecycle_view(project)
    )


@router.post("/{project_id}/status", response_model=ProjectResponse)
def transition_project_status(
    project_id: uuid.UUID,
    payload: ProjectStatusTransitionRequest,
    db: Session = Depends(get_db),
    user=Depends(require_permission("project", "update")),
    correlation_id: str = Depends(get_correlation_id),
) -> ProjectResponse:
    # Authorization can use an unlocked read. The mutation itself must claim
    # the row before evaluating the lifecycle graph, so concurrent requests
    # cannot both validate the same prior state and last-write-win.
    project = _get_project_or_404(db, project_id)
    assert_company_access(
        db, user_id=user.id, resource="project", action="update", company_id=project.company_id
    )
    project = project_repository.get_by_id_for_update(db, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proyecto no encontrado")
    has_lifecycle = user_has_permission(
        db, user_id=user.id, resource="project.lifecycle", action="manage"
    )
    # The normal transition is authorized by project:update. Sensitive lifecycle
    # authority has its own resource and must honor its company/project scopes too.
    if has_lifecycle and project_lifecycle_service.is_sensitive(project.status, payload.status):
        assert_project_access(
            db,
            user_id=user.id,
            resource="project.lifecycle",
            action="manage",
            project_id=project.id,
        )
    if payload.status in ("COMPLETED", "CLOSED"):
        blockers = check_close_blockers(
            db, project_id=project.id, target_status=payload.status
        )
        if blockers.is_blocked:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No se puede cerrar el proyecto: " + "; ".join(blockers.blockers),
            )
    try:
        result = project_lifecycle_service.apply_transition(
            project=project,
            target=payload.status,
            reason=payload.reason,
            has_lifecycle_permission=has_lifecycle,
        )
    except project_lifecycle_service.ProjectTransitionError as exc:
        # Error de negocio entendible (§7/§24): 409 para el conflicto de estado,
        # 422 para motivo/permiso faltante.
        detail = str(exc)
        code = 422 if ("motivo" in detail or "permiso" in detail) else 409
        raise HTTPException(status_code=code, detail=detail) from exc

    if not result.changed:
        # Idempotente: ya estaba en ese estado, sin mutación ni audit duplicado.
        return ProjectResponse.model_validate(project, from_attributes=True)

    db.flush()
    audit_service.record(
        db,
        actor_user_id=user.id,
        action=(
            "project.lifecycle.sensitive"
            if result.was_sensitive
            else "project.status.transition"
        ),
        entity_type="project",
        entity_id=project.id,
        company_id=project.company_id,
        project_id=project.id,
        before={"status": result.before_status},
        after={"status": result.after_status, "reason": payload.reason},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(project)
    return ProjectResponse.model_validate(project, from_attributes=True)


@router.get("/{project_id}/financial-summary", response_model=ProjectFinancialSummaryResponse)
def project_financial_summary(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    user=Depends(require_permission("project", "read")),
) -> ProjectFinancialSummaryResponse:
    project = _get_project_or_404(db, project_id)
    assert_company_access(
        db, user_id=user.id, resource="project", action="read", company_id=project.company_id
    )
    summary = project_financial_service.get_summary(db, project_id=project_id)
    return ProjectFinancialSummaryResponse(**summary.__dict__)
