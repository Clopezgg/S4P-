import re
import uuid
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db
from app.api.deps_correlation import get_correlation_id
from app.core.business_time import business_today
from app.domain.errors import (
    InvalidFinancialReferenceError,
    NotAuthorizedError,
    VoucherNotOutflowError,
)
from app.models.accounting import AccountingDocument, JournalLine
from app.models.audit import AuditLog
from app.models.chart_of_accounts import Account
from app.models.company import Company
from app.models.crm import Customer
from app.models.document import Document
from app.models.evidence import Evidence
from app.models.supplier import Supplier
from app.models.treasury import (
    BankStatementLine,
    FundRestriction,
    GeneralExpense,
    Remittance,
    TreasuryAccount,
)
from app.models.voucher_issuance import VoucherIssuance
from app.models.workforce import Worker
from app.schemas.treasury import (
    BankStatementCreateRequest,
    BankStatementLineCreateRequest,
    BankStatementLineResponse,
    BeneficiaryOption,
    CashClosingApproveRequest,
    CashClosingCreateRequest,
    CashClosingResponse,
    FundRestrictionCreateRequest,
    FundRestrictionResponse,
    GeneralExpenseCreateRequest,
    GeneralExpenseResponse,
    HistoricalBeneficiaryBatchRequest,
    HistoricalPaymentDetailsRequest,
    ReconciliationMatchRequest,
    RemittanceConfirmRequest,
    RemittanceCreateRequest,
    RemittanceEditRequest,
    RemittanceOverviewResponse,
    RemittanceResponse,
    RemittanceStatusTotal,
    TreasuryAccountCreateRequest,
    TreasuryAccountResponse,
    TreasuryDirectionResponse,
    TreasuryTransferCreateRequest,
    TreasuryTransferResponse,
    UndatedRemittanceReceipt,
    VoucherCandidateResponse,
)
from app.services import (
    audit_service,
    idempotency_service,
    posting_service,
    treasury_direction_service,
    treasury_service,
    voucher_service,
)
from app.services.permission_service import (
    accessible_project_ids,
    assert_company_access,
    assert_project_access,
    require_permission,
    user_has_permission,
)

router = APIRouter(prefix="/treasury", tags=["treasury"])


def _resolve_treasury_account(db: Session, account_id: uuid.UUID) -> TreasuryAccount:
    account = treasury_service.get_treasury_account(db, treasury_account_id=account_id)
    if account is None:
        raise InvalidFinancialReferenceError(f"TreasuryAccount {account_id} no existe")
    return account


def _resolve_statement(db: Session, statement_id: uuid.UUID):
    statement = treasury_service.get_bank_statement(db, bank_statement_id=statement_id)
    if statement is None:
        raise InvalidFinancialReferenceError(f"BankStatement {statement_id} no existe")
    return statement


def _resolve_statement_line(db: Session, line_id: uuid.UUID) -> BankStatementLine:
    line = treasury_service.get_bank_statement_line(db, bank_statement_line_id=line_id)
    if line is None:
        raise InvalidFinancialReferenceError(f"BankStatementLine {line_id} no existe")
    return line


def _account_to_response(db: Session, account: TreasuryAccount) -> TreasuryAccountResponse:
    balance = treasury_service.treasury_account_balance(db, account)
    return TreasuryAccountResponse(
        id=account.id,
        company_id=account.company_id,
        name=account.name,
        kind=account.kind,
        institution=account.institution,
        account_reference=account.account_reference,
        currency_code=account.currency_code,
        gl_account_id=account.gl_account_id,
        status=account.status,
        balance=balance,
    )


@router.post("/accounts", response_model=TreasuryAccountResponse, status_code=201)
def create_account(
    payload: TreasuryAccountCreateRequest,
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.account", "create")),
    correlation_id: str = Depends(get_correlation_id),
) -> TreasuryAccountResponse:
    assert_company_access(
        db, user_id=user.id, resource="treasury.account", action="create", company_id=payload.company_id
    )
    account = treasury_service.create_treasury_account(
        db,
        company_id=payload.company_id,
        name=payload.name,
        kind=payload.kind,
        institution=payload.institution,
        account_reference=payload.account_reference,
        currency_code=payload.currency_code,
        gl_account_id=payload.gl_account_id,
        commit=False,
    )
    audit_service.record(
        db,
        actor_user_id=user.id,
        action="treasury.account.create",
        entity_type="treasury.account",
        entity_id=account.id,
        company_id=account.company_id,
        before=None,
        after={
            "name": account.name,
            "kind": account.kind,
            "currencyCode": account.currency_code,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    return _account_to_response(db, account)


@router.get("/accounts", response_model=list[TreasuryAccountResponse])
def list_accounts(
    company_id: uuid.UUID = Query(alias="companyId"),
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.account", "read")),
) -> list[TreasuryAccountResponse]:
    assert_company_access(
        db, user_id=user.id, resource="treasury.account", action="read", company_id=company_id
    )
    accounts = (
        db.query(TreasuryAccount).filter(TreasuryAccount.company_id == company_id).all()
    )
    return [_account_to_response(db, account) for account in accounts]


@router.get("/remittances", response_model=list[RemittanceResponse])
def list_remittances(
    company_id: uuid.UUID = Query(alias="companyId"),
    attributed_project_id: uuid.UUID | None = Query(default=None, alias="attributedProjectId"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.remittance", "read")),
) -> list[RemittanceResponse]:
    assert_company_access(
        db, user_id=user.id, resource="treasury.remittance", action="read", company_id=company_id
    )
    query = db.query(Remittance).filter(Remittance.company_id == company_id)
    allowed = accessible_project_ids(db, user_id=user.id, resource="project", action="read")
    if allowed is not None:
        query = query.filter(or_(Remittance.attributed_project_id.is_(None), Remittance.attributed_project_id.in_(allowed)))
    if attributed_project_id:
        assert_project_access(db, user_id=user.id, resource="project", action="read", project_id=attributed_project_id)
        query = query.filter(Remittance.attributed_project_id == attributed_project_id)
    rows = (
        query
        .order_by(Remittance.remittance_date.desc(), Remittance.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    statuses = {doc_id: (state, effective_date) for doc_id, state, effective_date in db.execute(select(
        AccountingDocument.id, AccountingDocument.status, AccountingDocument.effective_date
    ).where(
        AccountingDocument.company_id == company_id,
        AccountingDocument.id.in_([row.accounting_document_id for row in rows]),
    )).all()}
    return [RemittanceResponse.model_validate(row, from_attributes=True).model_copy(
        update={"accounting_status": statuses.get(row.accounting_document_id, (None, None))[0],
                "accounting_effective_date": statuses.get(row.accounting_document_id, (None, None))[1]
                if statuses.get(row.accounting_document_id, (None, None))[0] == "POSTED" else None}
    ) for row in rows]


@router.get("/remittances/overview", response_model=RemittanceOverviewResponse)
def remittance_overview(
    company_id: uuid.UUID = Query(alias="companyId"),
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.remittance", "read")),
) -> RemittanceOverviewResponse:
    """All-history documentary totals, not income recognition or bank balance."""
    assert_company_access(
        db, user_id=user.id, resource="treasury.remittance", action="read", company_id=company_id
    )
    query = select(
        Remittance.currency_code, AccountingDocument.status, func.count(Remittance.id),
        func.sum(Remittance.original_amount),
    ).join(
        AccountingDocument, AccountingDocument.id == Remittance.accounting_document_id
    ).where(
        Remittance.company_id == company_id, AccountingDocument.company_id == company_id
    )
    allowed = accessible_project_ids(db, user_id=user.id, resource="project", action="read")
    if allowed is not None:
        query = query.where(or_(
            Remittance.attributed_project_id.is_(None), Remittance.attributed_project_id.in_(allowed)
        ))
    totals = [
        RemittanceStatusTotal(currency_code=currency, accounting_status=state, count=count, amount=amount)
        for currency, state, count, amount in db.execute(query.group_by(
            Remittance.currency_code, AccountingDocument.status
        )).all()
    ]
    undated = []
    if user_has_permission(db, user_id=user.id, resource="document.document", action="read"):
        try:
            assert_company_access(
                db, user_id=user.id, resource="document.document", action="read", company_id=company_id
            )
        except NotAuthorizedError:
            pass
        else:
            records = db.execute(select(Document, AuditLog).join(
                AuditLog, AuditLog.entity_id == Document.id
            ).where(
                Document.company_id == company_id, Document.project_id.is_(None),
                Document.status == "ACTIVE", AuditLog.company_id == company_id,
                AuditLog.entity_type == "document", AuditLog.action == "IMPORT_HISTORICAL",
            ).order_by(AuditLog.created_at.desc(), AuditLog.id.desc())).all()
            seen = set()
            for document, event in records:
                details = event.after or {}
                if document.id in seen or details.get("dateConfirmed") is not False:
                    continue
                try:
                    amount = Decimal(str(details["amountHNL"]))
                except (KeyError, InvalidOperation):
                    continue
                if not amount.is_finite() or amount <= 0:
                    continue
                seen.add(document.id)
                undated.append(UndatedRemittanceReceipt(
                    document_id=document.id, title=document.title, amount=amount
                ))
    return RemittanceOverviewResponse(totals=totals, undated_receipts=undated)


@router.patch("/remittances/{remittance_id}", response_model=RemittanceResponse)
def edit_remittance(
    remittance_id: uuid.UUID,
    payload: RemittanceEditRequest,
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.remittance", "create")),
    correlation_id: str = Depends(get_correlation_id),
) -> RemittanceResponse:
    row = db.scalar(select(Remittance).where(Remittance.id == remittance_id).with_for_update())
    if row is None:
        raise HTTPException(status_code=404, detail="Remesa no encontrada")
    assert_company_access(db, user_id=user.id, resource="treasury.remittance",
                          action="create", company_id=row.company_id)
    if row.attributed_project_id:
        assert_project_access(db, user_id=user.id, resource="project", action="read",
                              project_id=row.attributed_project_id)
    doc = db.scalar(select(AccountingDocument).where(
        AccountingDocument.id == row.accounting_document_id,
        AccountingDocument.company_id == row.company_id,
    ).with_for_update())
    if doc is None or doc.status not in ("DRAFT", "POSTED"):
        raise HTTPException(status_code=409, detail="El documento no admite edición")
    before = RemittanceResponse.model_validate(row, from_attributes=True).model_dump(mode="json")
    if not payload.sender.strip() or not payload.reason.strip():
        raise HTTPException(status_code=422, detail="Remitente y motivo requeridos")
    if payload.reference and db.scalar(select(Remittance.id).where(
        Remittance.company_id == row.company_id, Remittance.id != row.id,
        Remittance.reference == payload.reference,
    )):
        raise HTTPException(status_code=409, detail="Referencia ya registrada")
    if doc.status == "POSTED":
        if (payload.original_amount is not None or payload.remittance_date is not None
                or payload.treasury_account_id is not None):
            raise HTTPException(status_code=409, detail="Corrige importe, fecha o cuenta mediante reverso y nuevo registro")
        if payload.sender != row.sender:
            raise HTTPException(status_code=409, detail="El remitente contabilizado requiere corrección mediante reverso")
    else:
        if db.scalar(select(JournalLine.id).where(JournalLine.accounting_document_id == doc.id).limit(1)):
            raise HTTPException(status_code=409, detail="El borrador tiene líneas contables; requiere corrección contable")
        if payload.treasury_account_id is not None:
            account = db.get(TreasuryAccount, payload.treasury_account_id)
            if (account is None or account.company_id != row.company_id
                    or account.status != "ACTIVE" or account.currency_code != row.currency_code
                    or account.gl_account_id == row.counter_account_id):
                raise HTTPException(status_code=422, detail="Cuenta receptora incompatible")
            row.treasury_account_id = account.id
        if payload.original_amount is not None:
            row.original_amount = payload.original_amount
            row.base_amount = (row.original_amount * row.fx_rate).quantize(Decimal("0.01"))
        if payload.remittance_date is not None:
            row.remittance_date = payload.remittance_date
            doc.effective_date = payload.remittance_date
        row.sender = payload.sender.strip()
        doc.description = f"Remesa pendiente de conciliación: {row.sender}"
    row.provider = payload.provider
    row.channel = payload.channel
    row.reference = payload.reference
    row.notes = payload.notes
    db.flush()
    response = RemittanceResponse.model_validate(row, from_attributes=True).model_copy(
        update={"accounting_status": doc.status}
    )
    audit_service.record(db, actor_user_id=user.id, action="treasury.remittance.edit",
                         entity_type="treasury.remittance", entity_id=row.id,
                         company_id=row.company_id, project_id=row.attributed_project_id,
                         before=before, after={**response.model_dump(mode="json"), "reason": payload.reason},
                         correlation_id=correlation_id)
    db.commit()
    return response


@router.post("/remittances/{remittance_id}/confirm", response_model=RemittanceResponse)
def confirm_remittance(
    remittance_id: uuid.UUID,
    payload: RemittanceConfirmRequest,
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.remittance", "create")),
    correlation_id: str = Depends(get_correlation_id),
) -> RemittanceResponse:
    row = db.scalar(select(Remittance).where(Remittance.id == remittance_id).with_for_update())
    if row is None:
        raise HTTPException(status_code=404, detail="Remesa no encontrada")
    assert_company_access(db, user_id=user.id, resource="treasury.remittance",
                          action="create", company_id=row.company_id)
    if row.attributed_project_id:
        assert_project_access(db, user_id=user.id, resource="project", action="read",
                              project_id=row.attributed_project_id)
    doc = db.scalar(select(AccountingDocument).where(
        AccountingDocument.id == row.accounting_document_id,
        AccountingDocument.company_id == row.company_id,
    ).with_for_update())
    if doc is None or doc.status != "DRAFT":
        raise HTTPException(status_code=409, detail="La remesa ya no está pendiente de confirmar")
    if payload.collection_date > business_today() or not payload.collection_reference.strip():
        raise HTTPException(status_code=422, detail="Indica fecha real de cobro y constancia de recepción")
    account = db.get(TreasuryAccount, row.treasury_account_id)
    counter = db.get(Account, row.counter_account_id)
    if (account is None or account.company_id != row.company_id or account.status != "ACTIVE"
            or account.currency_code != row.currency_code or counter is None or not counter.is_postable
            or counter.account_type not in {"LIABILITY", "EQUITY", "REVENUE"}
            or counter.id == account.gl_account_id or row.original_amount <= 0 or row.fx_rate != 1
            or row.base_amount != row.original_amount or doc.currency_code != row.currency_code):
        raise HTTPException(status_code=422, detail="Revisa la cuenta receptora y clasificación de la remesa")
    posted = posting_service.post_existing_remittance_draft(
        db, document_id=doc.id, company_id=row.company_id, remittance_id=row.id,
        effective_date=payload.collection_date,
        lines=[
            posting_service.JournalLineInput(account_id=account.gl_account_id,
                                            debit_amount=row.original_amount, description="Cobro de remesa confirmado"),
            posting_service.JournalLineInput(account_id=row.counter_account_id,
                                            credit_amount=row.original_amount, description="Cobro de remesa confirmado"),
        ],
    )
    audit_service.record(
        db, actor_user_id=user.id, action="treasury.remittance.confirm", entity_type="treasury.remittance",
        entity_id=row.id, company_id=row.company_id, project_id=row.attributed_project_id,
        before={"status": "DRAFT"}, after={"status": "POSTED", "amount": str(row.original_amount),
            "collectionDate": payload.collection_date.isoformat(), "collectionReference": payload.collection_reference.strip()},
        correlation_id=correlation_id,
    )
    db.commit()
    return RemittanceResponse.model_validate(row, from_attributes=True).model_copy(
        update={"accounting_status": posted.status, "accounting_effective_date": posted.effective_date}
    )


@router.post("/remittances", response_model=RemittanceResponse, status_code=201)
def create_remittance(
    payload: RemittanceCreateRequest,
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.remittance", "create")),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    correlation_id: str = Depends(get_correlation_id),
) -> RemittanceResponse:
    assert_company_access(
        db, user_id=user.id, resource="treasury.remittance", action="create", company_id=payload.company_id
    )
    if payload.attributed_project_id:
        assert_project_access(db, user_id=user.id, resource="project", action="read", project_id=payload.attributed_project_id)
    # Preserve fingerprints of pre-attribution requests already stored in DB.
    request_payload = payload.model_dump(mode="json", exclude={"attributed_project_id"} if payload.attributed_project_id is None else set())

    outcome = None
    if idempotency_key:
        outcome = idempotency_service.begin(
            db, key=idempotency_key, command="treasury.remittance.create", payload=request_payload
        )
        if outcome.is_replay:
            return RemittanceResponse.model_validate(outcome.record.result)

    try:
        remittance = treasury_service.register_remittance(
            db,
            company_id=payload.company_id,
            treasury_account_id=payload.treasury_account_id,
            counter_account_id=payload.counter_account_id,
            origin_type=payload.origin_type,
            sender=payload.sender,
            provider=payload.provider,
            channel=payload.channel,
            currency_code=payload.currency_code,
            original_amount=payload.original_amount,
            fx_rate=payload.fx_rate,
            reference=payload.reference,
            remittance_date=payload.remittance_date,
            notes=payload.notes,
            attributed_project_id=payload.attributed_project_id,
            commit=False,
        )
        audit_service.record(
            db,
            actor_user_id=user.id,
            action="treasury.remittance.create",
            entity_type="treasury.remittance",
            entity_id=remittance.id,
            company_id=remittance.company_id,
            project_id=remittance.attributed_project_id,
            before=None,
            after={
                "baseAmount": str(remittance.base_amount),
                "sender": remittance.sender,
                "originType": payload.origin_type,
                "attributedProjectId": str(remittance.attributed_project_id) if remittance.attributed_project_id else None,
            },
            correlation_id=correlation_id,
        )
        response = RemittanceResponse.model_validate(remittance, from_attributes=True).model_copy(
            update={"accounting_status": "POSTED"}
        )
        if outcome is not None:
            idempotency_service.complete(
                db,
                outcome.record,
                result=response.model_dump(mode="json"),
                entity_type="Remittance",
                entity_id=remittance.id,
            )
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise


@router.post("/general-expenses", response_model=GeneralExpenseResponse, status_code=201)
def create_general_expense(
    payload: GeneralExpenseCreateRequest,
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.general_expense", "create")),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    correlation_id: str = Depends(get_correlation_id),
) -> GeneralExpenseResponse:
    assert_company_access(
        db,
        user_id=user.id,
        resource="treasury.general_expense",
        action="create",
        company_id=payload.company_id,
    )
    if payload.project_id is not None:
        assert_project_access(db, user_id=user.id, resource='project', action='read', project_id=payload.project_id)
    outcome = None
    try:
        if idempotency_key:
            outcome = idempotency_service.begin(
                db,
                key=idempotency_key,
                command="treasury.general_expense.create",
                payload=payload.model_dump(mode="json", exclude={"payment_details"} if payload.payment_details is None else set()),
            )
            if outcome.is_replay:
                return GeneralExpenseResponse.model_validate(outcome.record.result)
        payment = None
        if payload.payment_details is not None:
            details = payload.payment_details
            payment = details.model_dump(mode='json', by_alias=True)
            if details.beneficiary_type in ('SUPPLIER', 'WORKER', 'CUSTOMER'):
                if details.beneficiary_id is None:
                    raise HTTPException(422, 'Selecciona el beneficiario registrado.')
                payment['beneficiaryName'] = _resolve_beneficiary_name(db, company_id=payload.company_id, beneficiary_type=details.beneficiary_type, beneficiary_id=details.beneficiary_id)
            elif details.beneficiary_id is not None:
                raise HTTPException(422, 'El beneficiario ocasional no admite un identificador de catálogo.')
            if not payment['beneficiaryName'].strip():
                raise HTTPException(422, 'Indica a quién se pagó.')
        expense = treasury_service.register_general_expense(
            db,
            company_id=payload.company_id,
            treasury_account_id=payload.treasury_account_id,
            expense_account_id=payload.expense_account_id,
            scope=payload.scope,
            project_id=payload.project_id,
            category=payload.category,
            amount=payload.amount,
            currency_code=payload.currency_code,
            expense_date=payload.expense_date,
            description=payload.description,
            acknowledge_contractual_conflict=payload.acknowledge_contractual_conflict,
            contractual_conflict_reason=payload.contractual_conflict_reason,
            payment_details=payment,
            commit=False,
        )
        audit_service.record(
            db,
            actor_user_id=user.id,
            action="treasury.general_expense.create",
            entity_type="treasury.general_expense",
            entity_id=expense.id,
            company_id=expense.company_id,
            before=None,
            after={
                "amount": str(expense.amount),
                "category": expense.category,
                "paymentDetails": payment,
                "scope": payload.scope,
                "projectId": str(payload.project_id) if payload.project_id else None,
                "contractualConflictOverrideReason": (
                    payload.contractual_conflict_reason
                    if payload.acknowledge_contractual_conflict
                    else None
                ),
            },
            correlation_id=correlation_id,
        )
        response = GeneralExpenseResponse.model_validate(expense, from_attributes=True)
        if outcome is not None:
            idempotency_service.complete(
                db,
                outcome.record,
                result=response.model_dump(mode="json"),
                entity_type="GeneralExpense",
                entity_id=expense.id,
            )
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise


@router.patch("/general-expenses/beneficiaries")
def identify_historical_beneficiaries(payload: HistoricalBeneficiaryBatchRequest,
                                      db: Session = Depends(get_db),
                                      user=Depends(require_permission("treasury.general_expense", "create")),
                                      correlation_id: str = Depends(get_correlation_id)):
    assert_project_access(db, user_id=user.id, resource="project", action="read", project_id=payload.project_id)
    if len(set(payload.document_ids)) != len(payload.document_ids) or not payload.beneficiary_name.strip() or len(payload.reason.strip()) < 10:
        raise HTTPException(422, "Revisa la selección, el beneficiario y el motivo.")
    docs = list(db.scalars(select(AccountingDocument).where(
        AccountingDocument.id.in_(payload.document_ids),
        AccountingDocument.project_id == payload.project_id,
        AccountingDocument.status == "POSTED",
    ).order_by(AccountingDocument.id).with_for_update()))
    if len(docs) != len(payload.document_ids):
        raise HTTPException(409, "Algún movimiento no pertenece al trabajo o no está vigente.")
    for doc in docs:
        assert_company_access(db, user_id=user.id, resource="treasury.general_expense", action="create", company_id=doc.company_id)
        expense = db.scalar(select(GeneralExpense.id).where(GeneralExpense.accounting_document_id == doc.id, GeneralExpense.company_id == doc.company_id))
        if expense is None or treasury_service.recorded_payment_details(db, doc) or db.scalar(select(VoucherIssuance.id).where(VoucherIssuance.accounting_document_id == doc.id)):
            raise HTTPException(409, "Todos los movimientos seleccionados deben ser gastos históricos sin beneficiario ni comprobante emitido.")
        audit_service.record(db, actor_user_id=user.id, action="treasury.payment_details.complete",
            entity_type="accounting_document", entity_id=doc.id, company_id=doc.company_id,
            project_id=doc.project_id, before=None, after={"reason":payload.reason.strip(), "paymentDetails":{
                "beneficiaryType":"PERSON", "beneficiaryName":payload.beneficiary_name.strip(),
                "activity":payload.activity, "paymentMethod":None, "operationType":None,
            }}, correlation_id=correlation_id)
    db.commit()
    return {"updatedCount":len(docs)}


@router.patch("/general-expenses/documents/{document_id}/payment-details")
def complete_historical_payment_details(
    document_id: uuid.UUID,
    payload: HistoricalPaymentDetailsRequest,
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.general_expense", "create")),
    correlation_id: str = Depends(get_correlation_id),
):
    """Complete facts missing from a legacy payment; no new accounting entry."""
    document = db.scalar(select(AccountingDocument).where(
        AccountingDocument.id == document_id
    ).with_for_update())
    if document is None:
        raise HTTPException(404, "Documento no encontrado.")
    assert_company_access(db, user_id=user.id, resource="treasury.general_expense",
                          action="create", company_id=document.company_id)
    if document.project_id is not None:
        assert_project_access(db, user_id=user.id, resource="project", action="read",
                              project_id=document.project_id)
    expense = db.scalar(select(GeneralExpense).where(
        GeneralExpense.accounting_document_id == document.id,
        GeneralExpense.company_id == document.company_id,
    ))
    if expense is None or document.status != "POSTED":
        raise HTTPException(409, "Solo se pueden completar gastos generales contabilizados.")
    previous = treasury_service.recorded_payment_details(db, document)
    if previous and previous.get("paymentMethod"):
        raise HTTPException(409, "Este pago ya tiene datos completos.")
    if db.scalar(select(VoucherIssuance.id).where(
        VoucherIssuance.accounting_document_id == document.id
    )):
        raise HTTPException(409, "Ya existe un comprobante emitido; se requiere una corrección documental autorizada.")
    details = payload.model_dump(mode="json", by_alias=True, exclude={"reason"})
    if payload.beneficiary_type in ("SUPPLIER", "WORKER", "CUSTOMER"):
        if payload.beneficiary_id is None:
            raise HTTPException(422, "Selecciona el beneficiario registrado.")
        details["beneficiaryName"] = _resolve_beneficiary_name(
            db, company_id=document.company_id, beneficiary_type=payload.beneficiary_type,
            beneficiary_id=payload.beneficiary_id,
        )
    elif payload.beneficiary_id is not None:
        raise HTTPException(422, "Identificador de beneficiario no válido.")
    details["beneficiaryName"] = details["beneficiaryName"].strip()
    if not details["beneficiaryName"] or len(payload.reason.strip()) < 10:
        raise HTTPException(422, "Indica beneficiario y motivo de la actualización.")
    account = db.scalar(select(TreasuryAccount).where(
        TreasuryAccount.id == expense.treasury_account_id
    ).with_for_update())
    if account is None or account.company_id != document.company_id:
        raise HTTPException(409, "La cuenta pagadora original no está disponible.")
    if details.get("paymentMethod"):
        treasury_service.validate_payment_method(db, account, details, exclude_document_id=document.id)
    elif not previous and not details.get("beneficiaryName"):
        raise HTTPException(422, "Identifica el beneficiario.")
    if previous and previous.get("beneficiaryName") != details.get("beneficiaryName"):
        raise HTTPException(409, "El beneficiario ya identificado no puede cambiar en esta operación.")
    audit_service.record(
        db, actor_user_id=user.id, action="treasury.payment_details.complete",
        entity_type="accounting_document", entity_id=document.id,
        company_id=document.company_id, project_id=document.project_id,
        before={"paymentDetails": previous} if previous else None,
        after={"paymentDetails": details, "reason": payload.reason.strip()},
        correlation_id=correlation_id,
    )
    db.commit()
    return {"accountingDocumentId": str(document.id), "paymentDetails": details}


@router.post("/transfers", response_model=TreasuryTransferResponse, status_code=201)
def create_transfer(
    payload: TreasuryTransferCreateRequest,
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.transfer", "create")),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    correlation_id: str = Depends(get_correlation_id),
) -> TreasuryTransferResponse:
    assert_company_access(
        db, user_id=user.id, resource="treasury.transfer", action="create", company_id=payload.company_id
    )
    request_payload = payload.model_dump(mode="json")

    outcome = None
    if idempotency_key:
        outcome = idempotency_service.begin(
            db, key=idempotency_key, command="treasury.transfer.create", payload=request_payload
        )
        if outcome.is_replay:
            return TreasuryTransferResponse.model_validate(outcome.record.result)

    try:
        transfer = treasury_service.register_transfer(
            db,
            company_id=payload.company_id,
            source_treasury_account_id=payload.source_treasury_account_id,
            destination_treasury_account_id=payload.destination_treasury_account_id,
            amount=payload.amount,
            currency_code=payload.currency_code,
            transfer_date=payload.transfer_date,
            notes=payload.notes,
            commit=False,
        )
        audit_service.record(
            db,
            actor_user_id=user.id,
            action="treasury.transfer.create",
            entity_type="treasury.transfer",
            entity_id=transfer.id,
            company_id=transfer.company_id,
            before=None,
            after={
                "amount": str(transfer.amount),
                "sourceTreasuryAccountId": str(transfer.source_treasury_account_id),
                "destinationTreasuryAccountId": str(transfer.destination_treasury_account_id),
            },
            correlation_id=correlation_id,
        )
        response = TreasuryTransferResponse.model_validate(transfer, from_attributes=True)
        if outcome is not None:
            idempotency_service.complete(
                db,
                outcome.record,
                result=response.model_dump(mode="json"),
                entity_type="TreasuryTransfer",
                entity_id=transfer.id,
            )
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise


@router.post("/cash-closings", response_model=CashClosingResponse, status_code=201)
def create_cash_closing(
    payload: CashClosingCreateRequest,
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.cash_closing", "create")),
    correlation_id: str = Depends(get_correlation_id),
) -> CashClosingResponse:
    account = _resolve_treasury_account(db, payload.treasury_account_id)
    assert_company_access(
        db,
        user_id=user.id,
        resource="treasury.cash_closing",
        action="create",
        company_id=account.company_id,
    )
    closing = treasury_service.create_cash_closing(
        db,
        treasury_account_id=payload.treasury_account_id,
        closing_date=payload.closing_date,
        opening_amount=payload.opening_amount,
        expected_amount=payload.expected_amount,
        counted_amount=payload.counted_amount,
        responsible_user_id=user.id,
        commit=False,
    )
    audit_service.record(
        db,
        actor_user_id=user.id,
        action="treasury.cash_closing.create",
        entity_type="treasury.cash_closing",
        entity_id=closing.id,
        company_id=account.company_id,
        before=None,
        after={
            "closingDate": str(closing.closing_date),
            "openingAmount": str(closing.opening_amount),
            "expectedAmount": str(closing.expected_amount),
            "countedAmount": str(closing.counted_amount),
            "differenceAmount": str(closing.difference_amount),
            "status": closing.status,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    return CashClosingResponse.model_validate(closing, from_attributes=True)


@router.post("/cash-closings/{cash_closing_id}/approve", response_model=CashClosingResponse)
def approve_cash_closing(
    cash_closing_id: uuid.UUID,
    payload: CashClosingApproveRequest,
    company_id: uuid.UUID = Query(alias="companyId"),
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.cash_closing", "approve")),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    correlation_id: str = Depends(get_correlation_id),
) -> CashClosingResponse:
    existing_closing = treasury_service.get_cash_closing(
        db, cash_closing_id=cash_closing_id
    )
    if existing_closing is None:
        raise InvalidFinancialReferenceError(f"CashClosing {cash_closing_id} no existe")
    account = _resolve_treasury_account(db, existing_closing.treasury_account_id)
    if account.company_id != company_id:
        raise InvalidFinancialReferenceError(
            "companyId no coincide con la compañía propietaria del cierre"
        )
    assert_company_access(
        db, user_id=user.id, resource="treasury.cash_closing", action="approve", company_id=company_id
    )
    before_status = existing_closing.status
    outcome = None
    request_payload = {
        "cashClosingId": str(cash_closing_id),
        "companyId": str(company_id),
        **payload.model_dump(mode="json"),
    }
    try:
        if idempotency_key:
            outcome = idempotency_service.begin(
                db,
                key=idempotency_key,
                command="treasury.cash_closing.approve",
                payload=request_payload,
            )
            if outcome.is_replay:
                return CashClosingResponse.model_validate(outcome.record.result)
        closing = treasury_service.approve_cash_closing(
            db,
            cash_closing_id=cash_closing_id,
            approved_by_user_id=user.id,
            difference_account_id=payload.difference_account_id,
            company_id=company_id,
            commit=False,
        )
        audit_service.record(
            db,
            actor_user_id=user.id,
            action="treasury.cash_closing.approve",
            entity_type="treasury.cash_closing",
            entity_id=closing.id,
            company_id=company_id,
            before={"status": before_status},
            after={"status": closing.status},
            correlation_id=correlation_id,
        )
        response = CashClosingResponse.model_validate(closing, from_attributes=True)
        if outcome is not None:
            idempotency_service.complete(
                db,
                outcome.record,
                result=response.model_dump(mode="json"),
                entity_type="CashClosing",
                entity_id=closing.id,
            )
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise


@router.post("/bank-statements", status_code=201)
def create_bank_statement(
    payload: BankStatementCreateRequest,
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.bank_reconciliation", "create")),
    correlation_id: str = Depends(get_correlation_id),
) -> dict:
    account = _resolve_treasury_account(db, payload.treasury_account_id)
    assert_company_access(
        db,
        user_id=user.id,
        resource="treasury.bank_reconciliation",
        action="create",
        company_id=account.company_id,
    )
    statement = treasury_service.create_bank_statement(
        db,
        treasury_account_id=payload.treasury_account_id,
        statement_date=payload.statement_date,
        opening_balance=payload.opening_balance,
        closing_balance=payload.closing_balance,
        reference=payload.reference,
        commit=False,
    )
    audit_service.record(
        db,
        actor_user_id=user.id,
        action="treasury.bank_statement.create",
        entity_type="treasury.bank_statement",
        entity_id=statement.id,
        company_id=account.company_id,
        before=None,
        after={
            "statementDate": str(statement.statement_date),
            "openingBalance": str(statement.opening_balance),
            "closingBalance": str(statement.closing_balance),
            "reference": statement.reference,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    return {"id": str(statement.id)}


@router.post(
    "/bank-statements/{bank_statement_id}/lines",
    response_model=BankStatementLineResponse,
    status_code=201,
)
def add_bank_statement_line(
    bank_statement_id: uuid.UUID,
    payload: BankStatementLineCreateRequest,
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.bank_reconciliation", "create")),
    correlation_id: str = Depends(get_correlation_id),
) -> BankStatementLineResponse:
    statement = _resolve_statement(db, bank_statement_id)
    company_id = treasury_service.company_id_for_bank_statement(db, statement)
    assert_company_access(
        db,
        user_id=user.id,
        resource="treasury.bank_reconciliation",
        action="create",
        company_id=company_id,
    )
    line = treasury_service.add_bank_statement_line(
        db,
        bank_statement_id=bank_statement_id,
        line_date=payload.line_date,
        description=payload.description,
        amount=payload.amount,
        commit=False,
    )
    audit_service.record(
        db,
        actor_user_id=user.id,
        action="treasury.bank_statement_line.create",
        entity_type="treasury.bank_statement_line",
        entity_id=line.id,
        company_id=company_id,
        before=None,
        after={
            "lineDate": str(line.line_date),
            "description": line.description,
            "amount": str(line.amount),
            "status": line.status,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    return BankStatementLineResponse.model_validate(line, from_attributes=True)


@router.post("/bank-statement-lines/{line_id}/match", response_model=BankStatementLineResponse)
def match_line(
    line_id: uuid.UUID,
    payload: ReconciliationMatchRequest,
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.bank_reconciliation", "match")),
    correlation_id: str = Depends(get_correlation_id),
) -> BankStatementLineResponse:
    line = _resolve_statement_line(db, line_id)
    company_id = treasury_service.company_id_for_bank_statement_line(db, line)
    assert_company_access(
        db,
        user_id=user.id,
        resource="treasury.bank_reconciliation",
        action="match",
        company_id=company_id,
    )
    before_status = line.status
    try:
        match = treasury_service.match_reconciliation_line(
            db,
            bank_statement_line_id=line_id,
            accounting_document_id=payload.accounting_document_id,
            matched_amount=payload.matched_amount,
            matched_by_user_id=user.id,
            commit=False,
        )
        line = _resolve_statement_line(db, line_id)
        audit_service.record(
            db,
            actor_user_id=user.id,
            action="treasury.bank_reconciliation.match",
            entity_type="treasury.bank_statement_line",
            entity_id=line.id,
            company_id=company_id,
            before={"status": before_status},
            after={
                "status": line.status,
                "matchedAmount": str(payload.matched_amount),
                "accountingDocumentId": str(match.accounting_document_id),
                "reconciliationMatchId": str(match.id),
            },
            correlation_id=correlation_id,
        )
        db.commit()
        return BankStatementLineResponse.model_validate(line, from_attributes=True)
    except Exception:
        db.rollback()
        raise


@router.post("/bank-statement-lines/{line_id}/exclude", response_model=BankStatementLineResponse)
def exclude_line(
    line_id: uuid.UUID,
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.bank_reconciliation", "match")),
    correlation_id: str = Depends(get_correlation_id),
) -> BankStatementLineResponse:
    line = _resolve_statement_line(db, line_id)
    company_id = treasury_service.company_id_for_bank_statement_line(db, line)
    assert_company_access(
        db,
        user_id=user.id,
        resource="treasury.bank_reconciliation",
        action="match",
        company_id=company_id,
    )
    before_status = line.status
    try:
        line = treasury_service.exclude_reconciliation_line(
            db, bank_statement_line_id=line_id, commit=False
        )
        audit_service.record(
            db,
            actor_user_id=user.id,
            action="treasury.bank_reconciliation.exclude",
            entity_type="treasury.bank_statement_line",
            entity_id=line.id,
            company_id=company_id,
            before={"status": before_status},
            after={"status": line.status},
            correlation_id=correlation_id,
        )
        db.commit()
        return BankStatementLineResponse.model_validate(line, from_attributes=True)
    except Exception:
        db.rollback()
        raise


@router.post("/fund-restrictions", response_model=FundRestrictionResponse, status_code=201)
def create_fund_restriction(
    payload: FundRestrictionCreateRequest,
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.fund_restriction", "create")),
    correlation_id: str = Depends(get_correlation_id),
) -> FundRestrictionResponse:
    account = _resolve_treasury_account(db, payload.treasury_account_id)
    assert_company_access(
        db,
        user_id=user.id,
        resource="treasury.fund_restriction",
        action="create",
        company_id=account.company_id,
    )
    try:
        restriction = treasury_service.create_fund_restriction(
            db,
            treasury_account_id=payload.treasury_account_id,
            restricted_for_project_id=payload.restricted_for_project_id,
            amount=payload.amount,
            description=payload.description,
            owner_type=payload.owner_type,
            owner_name=payload.owner_name,
            commit=False,
        )
        audit_service.record(
            db,
            actor_user_id=user.id,
            action="treasury.fund_restriction.create",
            entity_type="treasury.fund_restriction",
            entity_id=restriction.id,
            company_id=account.company_id,
            project_id=restriction.restricted_for_project_id,
            before=None,
            after={
                "amount": str(restriction.amount),
                "ownerType": restriction.owner_type,
                "ownerName": restriction.owner_name,
            },
            correlation_id=correlation_id,
        )
        db.commit()
        return FundRestrictionResponse.model_validate(restriction, from_attributes=True)
    except Exception:
        db.rollback()
        raise


@router.get("/fund-restrictions", response_model=list[FundRestrictionResponse])
def list_fund_restrictions(
    treasury_account_id: uuid.UUID = Query(alias="treasuryAccountId"),
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.fund_restriction", "read")),
) -> list[FundRestrictionResponse]:
    account = _resolve_treasury_account(db, treasury_account_id)
    assert_company_access(
        db,
        user_id=user.id,
        resource="treasury.fund_restriction",
        action="read",
        company_id=account.company_id,
    )
    restrictions = (
        db.query(FundRestriction)
        .filter(FundRestriction.treasury_account_id == treasury_account_id)
        .all()
    )
    allowed = accessible_project_ids(
        db, user_id=user.id, resource="treasury.fund_restriction", action="read"
    )
    if allowed is not None:
        allowed_set = set(allowed)
        restrictions = [
            row for row in restrictions
            if row.restricted_for_project_id is None
            or row.restricted_for_project_id in allowed_set
        ]
    return [FundRestrictionResponse.model_validate(r, from_attributes=True) for r in restrictions]


def _resolve_beneficiary_name(
    db: Session,
    *,
    company_id: uuid.UUID,
    beneficiary_type: str,
    beneficiary_id: uuid.UUID,
) -> str:
    """Traduce (tipo, id) a un nombre, validando pertenencia a la compañía.
    Reutiliza las entidades existentes -- no hay tabla `beneficiary`."""
    normalized = beneficiary_type.upper()
    if normalized == "SUPPLIER":
        row = db.get(Supplier, beneficiary_id)
        name = row.trade_name or row.legal_name if row else None
    elif normalized == "WORKER":
        row = db.get(Worker, beneficiary_id)
        name = row.full_name if row else None
    elif normalized == "CUSTOMER":
        row = db.get(Customer, beneficiary_id)
        name = row.trade_name or row.legal_name if row else None
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"beneficiaryType inválido: {beneficiary_type}",
        )
    if row is None or row.company_id != company_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El beneficiario no existe o no pertenece a esta compañía",
        )
    return name


@router.get("/beneficiaries", response_model=list[BeneficiaryOption])
def list_beneficiaries(
    company_id: uuid.UUID = Query(alias="companyId"),
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.voucher", "read")),
) -> list[BeneficiaryOption]:
    assert_company_access(
        db, user_id=user.id, resource="treasury.voucher", action="read", company_id=company_id
    )
    options: list[BeneficiaryOption] = []
    for supplier in db.query(Supplier).filter(Supplier.company_id == company_id):
        options.append(
            BeneficiaryOption(
                beneficiary_type="SUPPLIER",
                id=supplier.id,
                name=supplier.trade_name or supplier.legal_name,
                reference=supplier.tax_id,
            )
        )
    for worker in db.query(Worker).filter(Worker.company_id == company_id):
        options.append(
            BeneficiaryOption(
                beneficiary_type="WORKER",
                id=worker.id,
                name=worker.full_name,
                reference=worker.role_title,
            )
        )
    for customer in db.query(Customer).filter(Customer.company_id == company_id):
        options.append(
            BeneficiaryOption(
                beneficiary_type="CUSTOMER",
                id=customer.id,
                name=customer.trade_name or customer.legal_name,
                reference=customer.tax_id,
            )
        )
    options.sort(key=lambda option: option.name.lower())
    return options


@router.get("/voucher-candidates", response_model=list[VoucherCandidateResponse])
def list_voucher_candidates(
    company_id: uuid.UUID = Query(alias="companyId"),
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.voucher", "read")),
) -> list[VoucherCandidateResponse]:
    """Documentos elegibles para Payment Voucher: SOLO los OUTFLOW de
    tesorería. El filtro es server-side (§17) — una remesa o un cobro nunca
    llega al cliente para ocultarse."""
    assert_company_access(
        db, user_id=user.id, resource="treasury.voucher", action="read", company_id=company_id
    )
    outflow_ids = treasury_direction_service.outflow_document_ids(db, company_id=company_id)
    if not outflow_ids:
        return []
    documents = (
        db.query(AccountingDocument)
        .filter(
            AccountingDocument.company_id == company_id,
            AccountingDocument.id.in_(outflow_ids),
        )
        .order_by(AccountingDocument.posted_at.desc(), AccountingDocument.created_at.desc())
        .all()
    )
    out: list[VoucherCandidateResponse] = []
    for document in documents:
        direction = treasury_direction_service.classify(db, document)
        out.append(
            VoucherCandidateResponse(
                id=document.id,
                document_number=document.document_number,
                company_id=document.company_id,
                scope=document.scope,
                project_id=document.project_id,
                currency_code=document.currency_code,
                status=document.status,
                description=document.description,
                treasury_direction=direction.direction,
                treasury_net=direction.treasury_net,
            )
        )
    return out


@router.get(
    "/documents/{accounting_document_id}/treasury-direction",
    response_model=TreasuryDirectionResponse,
)
def get_treasury_direction(
    accounting_document_id: uuid.UUID,
    db: Session = Depends(get_db),
    user=Depends(require_permission("treasury.voucher", "read")),
) -> TreasuryDirectionResponse:
    document = db.get(AccountingDocument, accounting_document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Documento no encontrado")
    assert_company_access(
        db, user_id=user.id, resource="treasury.voucher", action="read", company_id=document.company_id
    )
    d = treasury_direction_service.classify(db, document)
    return TreasuryDirectionResponse(
        accounting_document_id=document.id,
        direction=d.direction,
        treasury_debits=d.treasury_debits,
        treasury_credits=d.treasury_credits,
        treasury_net=d.treasury_net,
        treasury_account_count=d.treasury_account_count,
        voucher_eligible=d.voucher_eligible,
    )


# Métodos de pago que exigen comprobante de respaldo (orden maestra Phase 2).
_METHODS_REQUIRING_EVIDENCE = {
    "TRANSFER", "TRANSFERENCIA", "WIRE",
    "DEPOSIT", "DEPOSITO", "DEPÓSITO",
    "CHECK", "CHEQUE",
}
_ACCOUNTING_DOCUMENT_EVIDENCE_TYPES = {"ACCOUNTING_DOCUMENT", "PAYMENT_DOCUMENT", "VOUCHER"}


@router.get("/vouchers/{accounting_document_id}")
def download_voucher(
    accounting_document_id: uuid.UUID,
    beneficiary: str | None = Query(default=None),
    beneficiary_type: str | None = Query(default=None, alias="beneficiaryType"),
    beneficiary_id: uuid.UUID | None = Query(default=None, alias="beneficiaryId"),
    payer: str | None = Query(default=None),
    payment_method: str | None = Query(default=None, alias="paymentMethod"),
    approved_by: str | None = Query(default=None, alias="approvedBy"),
    treasury_account_id: uuid.UUID | None = Query(default=None, alias="treasuryAccountId"),
    db: Session = Depends(get_db),
    user_id: uuid.UUID = Depends(get_current_user_id),
    user=Depends(require_permission("treasury.voucher", "read")),
) -> Response:
    document = db.scalar(select(AccountingDocument).where(AccountingDocument.id == accounting_document_id).with_for_update())
    if document is None:
        raise InvalidFinancialReferenceError(
            f"AccountingDocument {accounting_document_id} no existe"
        )
    assert_company_access(
        db,
        user_id=user.id,
        resource="treasury.voucher",
        action="read",
        company_id=document.company_id,
    )
    company = db.get(Company, document.company_id)

    # Defense-in-depth (§15/§16/§26): un Payment Voucher documenta
    # EXCLUSIVAMENTE un OUTFLOW de tesorería. Aunque el candidato ya se
    # filtra server-side, el endpoint de descarga vuelve a comprobarlo —
    # fail-closed — para que una remesa, un cobro, un aporte de capital o
    # una transferencia interna nunca genere un comprobante de egreso.
    direction = treasury_direction_service.classify(db, document)
    if not direction.voucher_eligible:
        raise VoucherNotOutflowError(
            "Este documento no es un egreso de tesorería "
            f"(dirección: {direction.direction}); no puede emitir un "
            "comprobante de pago. Los ingresos (remesas, cobros, aportes) y "
            "las transferencias internas no generan Payment Voucher."
        )

    # Beneficiario: preferimos el registro real (Supplier/Worker/Customer);
    # el texto libre `beneficiary` solo se usa como fallback.
    issued = db.scalar(select(VoucherIssuance).where(VoucherIssuance.accounting_document_id == document.id))
    if document.project_id is not None:
        assert_project_access(db, user_id=user.id, resource="project", action="read", project_id=document.project_id)
    expense = db.scalar(select(GeneralExpense).where(
        GeneralExpense.accounting_document_id == document.id,
        GeneralExpense.company_id == document.company_id,
    ))
    payment = treasury_service.recorded_payment_details(db, document)
    if payment:
        beneficiary = payment['beneficiaryName']
        payment_method = payment.get('paymentMethod')
        if not payment_method and not issued:
            raise HTTPException(422, 'Completa el método real de pago antes de emitir el comprobante.')
        beneficiary_type = None
        beneficiary_id = None
        if expense is not None:
            treasury_account_id = expense.treasury_account_id
    if issued and beneficiary_type and beneficiary_id:
        _resolve_beneficiary_name(db, company_id=document.company_id, beneficiary_type=beneficiary_type, beneficiary_id=beneficiary_id)
    if issued:
        payment_method = issued.payment_method_snapshot
        resolved_beneficiary = issued.beneficiary_name_snapshot
    elif beneficiary_type and beneficiary_id:
        resolved_beneficiary = _resolve_beneficiary_name(
            db,
            company_id=document.company_id,
            beneficiary_type=beneficiary_type,
            beneficiary_id=beneficiary_id,
        )
    elif beneficiary and beneficiary.strip():
        resolved_beneficiary = beneficiary.strip()
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Indica un beneficiario (registro o texto).",
        )

    # Pagador: dato fijo de la compañía (orden maestra Phase 2). Solo se usa el
    # `payer` del cliente como fallback cuando la compañía todavía no lo fijó.
    resolved_payer = (
        (company.voucher_payer_name if company else None)
        or (payer.strip() if payer else None)
        or (company.name if company else "")
    )
    resolved_approver = approved_by or (company.voucher_approver_name if company else None)

    bank_label: str | None = None
    bank_reference: str | None = None
    if treasury_account_id is not None:
        account = db.get(TreasuryAccount, treasury_account_id)
        if account is None or account.company_id != document.company_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="La cuenta de tesorería no existe o no pertenece a esta compañía",
            )
        bank_label = account.institution or account.name
        bank_reference = account.account_reference

    # Evidencia obligatoria para transferencia / depósito / cheque
    # (orden maestra Phase 2). Debe existir al menos una Evidence adjunta al
    # documento contable de este comprobante.
    if not payment_method or not payment_method.strip():
        raise HTTPException(422, "Indica el método de pago.")
    if not issued and (payment_method.strip().upper() in _METHODS_REQUIRING_EVIDENCE or (payment and payment_method == 'CARD')):
        has_evidence = (
            db.query(Evidence.id)
            .filter(
                Evidence.company_id == document.company_id,
                Evidence.entity_id == document.id,
                func.upper(Evidence.entity_type).in_(_ACCOUNTING_DOCUMENT_EVIDENCE_TYPES),
            )
            .first()
            is not None
        )
        if not has_evidence:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "Este método de pago exige adjuntar evidencia (comprobante de "
                    "transferencia, depósito o cheque) al documento antes de emitir "
                    "el comprobante."
                ),
            )
    try:
        pdf_bytes = voucher_service.generate_voucher_pdf(
            db,
            accounting_document_id=accounting_document_id,
            prepared_by=user.full_name,
            approved_by=resolved_approver,
            beneficiary=resolved_beneficiary,
            payer=resolved_payer,
            payment_method=payment_method,
            bank_label=bank_label,
            bank_reference=bank_reference,
            transaction_reference=payment.get('reference') if payment else None,
        )
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    # Persistir el token de verificación creado/actualizado para el QR.
    db.commit()
    safe_number = re.sub(r"[^A-Za-z0-9_-]+", "-", document.document_number).strip("-")
    filename = f"S4P-Comprobante-{safe_number or document.id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
