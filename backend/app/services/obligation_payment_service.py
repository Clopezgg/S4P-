"""Post one company installment, its bank/cash movement and its immutable receipt."""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.errors import InvalidFinancialReferenceError
from app.models.company import Company
from app.models.evidence import Evidence
from app.models.obligation import ObligationPlan, ObligationSettlement
from app.models.treasury import TreasuryAccount
from app.services import posting_service, treasury_advanced_service, voucher_service
from app.services.financial_validation_service import assert_account_belongs_to_company
from app.services.posting_service import JournalLineInput


def post_payment(db: Session, *, plan: ObligationPlan, actor, occurrence: date, payment_date: date,
                 amount: Decimal, reference: str, beneficiary: str, treasury_id: uuid.UUID,
                 counter_id: uuid.UUID, proof_id: uuid.UUID | None, fx_rate: Decimal | None) -> ObligationSettlement:
    if plan.scope != "BUSINESS":
        raise InvalidFinancialReferenceError("La tesorería de la compañía solo paga compromisos empresariales.")
    company = db.get(Company, plan.company_id)
    foreign = plan.currency_code != company.functional_currency_code
    if not company.functional_currency_code or (foreign and fx_rate is None) or (not foreign and fx_rate not in (None, 1)):
        raise InvalidFinancialReferenceError("Verifica la moneda funcional y la tasa de cambio del pago.")
    treasury = db.scalar(select(TreasuryAccount).where(
        TreasuryAccount.id == treasury_id, TreasuryAccount.company_id == plan.company_id,
        TreasuryAccount.currency_code == plan.currency_code, TreasuryAccount.status == "ACTIVE",
        TreasuryAccount.kind.in_(("BANK", "CASH")),
    ).with_for_update())
    if treasury is None:
        raise InvalidFinancialReferenceError("Elige una caja o banco activo de esta empresa en la moneda de la cuota.")
    counter = assert_account_belongs_to_company(db, account_id=counter_id, company_id=plan.company_id,
                                               field_name="Contrapartida")
    if counter.account_type not in ("EXPENSE", "ASSET", "LIABILITY") or db.scalar(
        select(TreasuryAccount.id).where(TreasuryAccount.gl_account_id == counter_id)
    ):
        raise InvalidFinancialReferenceError("Elige una cuenta de gasto, activo o pasivo ajena a caja y bancos.")
    if plan.category == "LAND" and counter.account_type == "EXPENSE":
        raise InvalidFinancialReferenceError("Una cuota de terreno requiere una cuenta de activo o pasivo.")

    proof = None
    if proof_id:
        proof = db.scalar(select(Evidence).where(
            Evidence.id == proof_id, Evidence.company_id == plan.company_id, Evidence.uploaded_by == actor.id,
            Evidence.category == "PAYMENT_PROOF", Evidence.entity_type.is_(None), Evidence.entity_id.is_(None),
        ).with_for_update())
        if proof is None:
            raise InvalidFinancialReferenceError("El soporte debe estar disponible y haber sido cargado por ti.")
    if treasury.kind == "BANK" and proof is None:
        raise InvalidFinancialReferenceError("Adjunta el comprobante bancario antes de contabilizar.")
    treasury_advanced_service.assert_outflow_available(db, treasury_account_id=treasury.id, amount=amount)
    receipt_id = uuid.uuid4()
    description = f"{plan.title} · cuota {occurrence.isoformat()} · {reference}"
    document = posting_service.post_manual(
        db, company_id=plan.company_id, document_type_code="OBL", scope="GENERAL", project_id=None,
        currency_code=plan.currency_code, fx_rate=fx_rate or Decimal(1), description=description,
        effective_date=payment_date, source_type="obligation_settlement", source_id=receipt_id,
        lines=[JournalLineInput(account_id=counter.id, debit_amount=amount, description=description),
               JournalLineInput(account_id=treasury.gl_account_id, credit_amount=amount, description=description)],
        commit=False,
    )
    row = ObligationSettlement(
        id=receipt_id, plan_id=plan.id, occurrence_due_date=occurrence, payment_date=payment_date, amount=amount,
        reference=reference, created_by_user_id=actor.id, accounting_document_id=document.id,
    )
    db.add(row)
    if proof:
        proof.entity_type, proof.entity_id = "ACCOUNTING_DOCUMENT", document.id
    db.flush()
    voucher_service.generate_voucher_pdf(
        db, accounting_document_id=document.id, prepared_by=actor.full_name, approved_by=None,
        beneficiary=beneficiary, payer=company.voucher_payer_name or company.name,
        payment_method="TRANSFER" if treasury.kind == "BANK" else "CASH", bank_label=treasury.institution or treasury.name,
        bank_reference=treasury.account_reference, transaction_reference=reference,
    )
    return row
