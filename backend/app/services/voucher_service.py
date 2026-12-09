"""Comprobante de pago S4P — documento empresarial (orden maestra correctiva §26-§53).

Generado con reportlab Platypus: soporta nombres largos, acentos, conceptos,
planes de pago, evidencia, branding privado y multipágina. Nunca se imprimen
UUID, blob keys ni URLs privadas. Logo y firma provienen de Evidence privado
y se congelan en VoucherIssuance en la primera emisión.
"""

import hashlib
import io
import uuid
from datetime import date
from decimal import Decimal
from html import escape
from types import SimpleNamespace

from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    KeepInFrame,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.business_time import business_today
from app.core.config import get_settings
from app.core.money import format_money
from app.domain.errors import VoucherNotOutflowError
from app.models.accounting import AccountingDocument, JournalLine
from app.models.ap import (
    SupplierInvoice,
    SupplierInvoiceCashForecastItem,
    SupplierPayment,
)
from app.models.chart_of_accounts import Account
from app.models.company import Company
from app.models.evidence import Evidence
from app.models.project import Project
from app.services import (
    evidence_service,
    treasury_direction_service,
    treasury_service,
    voucher_issuance_service,
    voucher_verification_service,
)

_NAVY = colors.HexColor("#0b274a")
_ACCENT = colors.HexColor("#1769d2")
_MUTED = colors.HexColor("#4f6176")
_LINE = colors.HexColor("#dce5ef")
_FAINT = colors.HexColor("#f2f6fb")
_INK = colors.HexColor("#1b2733")

_ACCOUNTING_DOCUMENT_EVIDENCE_TYPES = {"ACCOUNTING_DOCUMENT", "PAYMENT_DOCUMENT", "VOUCHER"}
_EMBEDDABLE_IMAGE_MIME = {"image/jpeg", "image/png", "image/webp"}
_STATUS_LABEL = {
    "posted": "Contabilizado",
    "draft": "Borrador",
    "reversed": "Reversado",
    "reversal": "Reverso",
}


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    body = ParagraphStyle(
        "nx-body", parent=base["BodyText"], fontName="Helvetica", fontSize=9,
        leading=12.5, textColor=_INK,
    )
    return {
        "brand": ParagraphStyle(
            "nx-brand", parent=body, fontName="Helvetica-Bold", fontSize=17,
            leading=19, textColor=_NAVY, spaceAfter=1,
        ),
        "docmark": ParagraphStyle(
            "nx-docmark", parent=body, fontName="Helvetica-Bold", fontSize=7.5,
            leading=10, textColor=_ACCENT, spaceAfter=1,
        ),
        "doctype": ParagraphStyle(
            "nx-doctype", parent=body, fontName="Helvetica-Bold", fontSize=12.5,
            leading=15, textColor=_NAVY,
        ),
        "title": ParagraphStyle(
            "nx-title", parent=base["Title"], fontName="Helvetica-Bold",
            fontSize=17, leading=19, textColor=_NAVY, spaceAfter=2,
        ),
        "section": ParagraphStyle(
            "nx-section", parent=body, fontName="Helvetica-Bold", fontSize=10.5,
            leading=13, textColor=_NAVY, spaceBefore=2, spaceAfter=2,
        ),
        "h2": ParagraphStyle(
            "nx-h2", parent=body, fontName="Helvetica-Bold", fontSize=10.5,
            leading=13, textColor=_NAVY, spaceBefore=10, spaceAfter=4,
        ),
        "label": ParagraphStyle(
            "nx-label", parent=body, fontName="Helvetica-Bold", fontSize=7.5,
            textColor=_MUTED, leading=10,
        ),
        "body": body,
        "value": ParagraphStyle(
            "nx-value", parent=body, fontName="Helvetica-Bold", fontSize=9.5, leading=12.5
        ),
        "identity": ParagraphStyle(
            "nx-identity", parent=body, fontSize=7.6, leading=10.4, textColor=_MUTED
        ),
        "small": ParagraphStyle(
            "nx-small", parent=body, fontSize=7.5, leading=10, textColor=_MUTED
        ),
        "amount": ParagraphStyle(
            "nx-amount", parent=body, fontName="Helvetica-Bold", fontSize=20,
            leading=22, textColor=_NAVY,
        ),
        "total": ParagraphStyle(
            "nx-total", parent=body, fontName="Helvetica-Bold", fontSize=13,
            leading=16, textColor=_NAVY,
        ),
    }


def _section(title: str, styles: dict[str, ParagraphStyle], *, top: float = 12) -> list:
    rule = Table([[""]], colWidths=[17 * cm], rowHeights=[2])
    rule.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, -1), 1.1, _ACCENT)]))
    return [Spacer(1, top), _plain_paragraph(title, styles["section"]), rule, Spacer(1, 4)]


def _page_furniture(document_number: str, verification_code: str):
    def _draw(canvas, doc):
        canvas.saveState()
        width, _ = letter
        y = 1.15 * cm
        canvas.setStrokeColor(_LINE)
        canvas.setLineWidth(0.6)
        canvas.line(2 * cm, y + 12, width - 2 * cm, y + 12)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(_MUTED)
        canvas.drawString(
            2 * cm,
            y,
            f"S4P  ·  Comprobante {document_number}  ·  Verificación {verification_code}",
        )
        canvas.drawRightString(width - 2 * cm, y, f"Página {doc.page}")
        canvas.restoreState()

    return _draw


def _account_label(account: Account | None) -> str:
    if account is None:
        return "Cuenta no encontrada"
    return f"{account.code} - {account.name}"


def _mask_reference(reference: str | None) -> str | None:
    if not reference:
        return None
    tail = reference[-4:]
    return f"{'*' * max(len(reference) - 4, 0)}{tail}"


def approval_verification_code(*, document_number: str, approved_by: str | None, issued_on: date) -> str:
    raw = f"{document_number}|{(approved_by or '').strip().upper()}|{issued_on.isoformat()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12].upper()


class _LinkedQrDrawing(Drawing):
    """Verification is available by camera scan or by clicking the QR in a PDF reader."""

    def __init__(self, url: str, size: float):
        self._verification_url = url
        widget = qr.QrCodeWidget(url)
        bounds = widget.getBounds()
        w = bounds[2] - bounds[0]
        h = bounds[3] - bounds[1]
        super().__init__(size, size, transform=[size / w, 0, 0, size / h, 0, 0])
        self.add(widget)

    def draw(self):
        super().draw()
        # Coordinates are relative to this Platypus flowable, not the page.
        # A borderless URI annotation does not alter the printed layout.
        self.canv.linkURL(
            self._verification_url, (0, 0, self.width, self.height),
            relative=1, thickness=0,
        )


def _qr_flowable(url: str, size: float = 2.6 * cm) -> Drawing:
    return _LinkedQrDrawing(url, size)


def _resolve_payment_schedule(
    db: Session, document: AccountingDocument
) -> tuple[SupplierInvoice, list[SupplierInvoiceCashForecastItem]] | None:
    invoice: SupplierInvoice | None = db.execute(
        select(SupplierInvoice).where(SupplierInvoice.accrual_document_id == document.id)
    ).scalar_one_or_none()
    if invoice is None:
        payment = db.execute(
            select(SupplierPayment).where(SupplierPayment.accounting_document_id == document.id)
        ).scalar_one_or_none()
        if payment is not None:
            invoice = db.get(SupplierInvoice, payment.supplier_invoice_id)
    if invoice is None:
        return None
    plan = list(
        db.execute(
            select(SupplierInvoiceCashForecastItem)
            .where(SupplierInvoiceCashForecastItem.supplier_invoice_id == invoice.id)
            .order_by(SupplierInvoiceCashForecastItem.sequence)
        ).scalars()
    )
    if not plan:
        return None
    return invoice, plan


def _resolve_contract_context(db: Session, document: AccountingDocument) -> dict | None:
    from app.models.contract_payment import (
        ContractPaymentAllocation,
        ContractPaymentInstallment,
        ContractPaymentSchedule,
    )
    from app.models.supplier import SupplierContract
    from app.services import contract_payment_service

    payment = db.execute(
        select(SupplierPayment).where(SupplierPayment.accounting_document_id == document.id)
    ).scalar_one_or_none()
    if payment is None:
        return None
    allocations = list(
        db.execute(
            select(ContractPaymentAllocation).where(
                ContractPaymentAllocation.supplier_payment_id == payment.id,
                ContractPaymentAllocation.reversed_at.is_(None),
            )
        ).scalars()
    )
    if not allocations:
        return None
    installment = db.get(ContractPaymentInstallment, allocations[0].installment_id)
    if installment is None:
        return None
    schedule = db.get(ContractPaymentSchedule, installment.schedule_id)
    contract = db.get(SupplierContract, schedule.supplier_contract_id) if schedule else None
    periods = []
    for alloc in allocations:
        inst = db.get(ContractPaymentInstallment, alloc.installment_id)
        if inst is not None:
            periods.append((inst.period_year, inst.period_month))
    cutoff_year, cutoff_month = max(periods)
    history = contract_payment_service.history_through(
        db, schedule_id=schedule.id, period_year=cutoff_year, period_month=cutoff_month
    )
    summary = contract_payment_service.contract_summary(db, schedule_id=schedule.id)
    from app.models.treasury import GeneralExpense

    current_key = (document.effective_date, payment.created_at, str(payment.id))
    rows = db.execute(
        select(ContractPaymentAllocation, ContractPaymentInstallment, SupplierPayment, GeneralExpense)
        .join(ContractPaymentInstallment, ContractPaymentInstallment.id == ContractPaymentAllocation.installment_id)
        .outerjoin(SupplierPayment, SupplierPayment.id == ContractPaymentAllocation.supplier_payment_id)
        .outerjoin(GeneralExpense, GeneralExpense.id == ContractPaymentAllocation.general_expense_id)
        .where(ContractPaymentInstallment.schedule_id == schedule.id,
               ContractPaymentAllocation.reversed_at.is_(None))
    ).all()
    payments = {}
    for allocation, item, supplier_payment, general_expense in rows:
        pay = supplier_payment or general_expense
        if pay is None:
            continue
        source_doc = db.get(AccountingDocument, pay.accounting_document_id)
        if source_doc is None or source_doc.company_id != document.company_id or source_doc.status != "POSTED":
            continue
        key = (source_doc.effective_date, pay.created_at, str(pay.id))
        if key > current_key:
            continue
        if key not in payments:
            details = treasury_service.recorded_payment_details(db, source_doc) or {}
            payments[key] = {
                "date": source_doc.effective_date.isoformat(),
                "method": supplier_payment.payment_method if supplier_payment is not None else details.get("paymentMethod"),
                "reference": supplier_payment.bank_transaction_reference if supplier_payment is not None else details.get("reference"),
                "periods": [],
                "kinds": [],
                "amount": Decimal("0.00"),
                "current": pay.id == payment.id,
            }
        record = payments[key]
        label = contract_payment_service.period_label(item.period_year, item.period_month)
        if label not in record["periods"]:
            record["periods"].append(label)
        if item.installment_kind not in record["kinds"]:
            record["kinds"].append(item.installment_kind)
        record["amount"] += _q_amount(allocation.amount_applied)
    actual_history = [payments[key] for key in sorted(payments)]
    cumulative = sum((row["amount"] for row in actual_history), Decimal("0.00"))
    current_applied = sum((row["amount"] for row in actual_history if row["current"]), Decimal("0.00"))
    if current_applied <= 0:
        return None
    summary = SimpleNamespace(contract_value=summary.contract_value,
                              paid_accumulated=cumulative,
                              contract_balance=summary.contract_value - cumulative)
    paid_before = cumulative - current_applied
    from app.models.supplier import SUPPLIER_CONTRACT_CATEGORY_LABELS_ES

    return {
        "payment": payment,
        "contract_number": contract.contract_number if contract else "—",
        "contract_category": (
            SUPPLIER_CONTRACT_CATEGORY_LABELS_ES.get(contract.contract_category, contract.contract_category)
            if contract else None
        ),
        "period_label": contract_payment_service.period_label(cutoff_year, cutoff_month),
        "cutoff": (cutoff_year, cutoff_month),
        "history": history,
        "summary": summary,
        "paid_before": paid_before if paid_before > 0 else Decimal("0.00"),
        "payment_amount": current_applied,
        "actual_payments": actual_history,
        "currency": schedule.currency_code if schedule else document.currency_code,
        "observations": payment.payment_observations,
        "bank_transaction_reference": payment.bank_transaction_reference,
        "installment_seq": installment.sequence,
        "installment_total": len(
            db.execute(
                select(ContractPaymentInstallment).where(
                    ContractPaymentInstallment.schedule_id == schedule.id
                )
            ).scalars().all()
        ),
    }


def _freeze_contract_context(context: dict | None) -> dict | None:
    if context is None:
        return None
    fields = ("contract_number", "contract_category", "period_label", "currency",
              "observations", "bank_transaction_reference", "installment_seq", "installment_total")
    result = {key: context.get(key) for key in fields}
    result.update(version=1, cutoff=list(context["cutoff"]),
                  paid_before=str(context["paid_before"]), payment_amount=str(context["payment_amount"]))
    result["history"] = [dict(period_year=row.period_year, period_month=row.period_month,
                              period_label=row.period_label, scheduled_amount=str(row.scheduled_amount),
                              paid=str(row.paid), remaining=str(row.remaining), status=row.status)
                         for row in context["history"]]
    if "actual_payments" in context:
        result["actual_payments"] = [{**row, "amount": str(row["amount"])} for row in context["actual_payments"]]
    result["summary"] = {key: str(getattr(context["summary"], key))
                         for key in ("contract_value", "paid_accumulated", "contract_balance")}
    return result


def _issued_contract_context(issuance) -> dict | None:
    snapshot = issuance.contract_context_snapshot
    if snapshot is not None:
        if snapshot.get("version") != 1:
            raise ValueError("Unsupported contractual voucher snapshot version")
        result = dict(snapshot)
        result["cutoff"] = tuple(snapshot["cutoff"])
        result["paid_before"] = Decimal(snapshot["paid_before"])
        result["payment_amount"] = Decimal(snapshot["payment_amount"])
        result["summary"] = SimpleNamespace(**{key: Decimal(value) for key, value in snapshot["summary"].items()})
        if "actual_payments" in result:
            result["actual_payments"] = [{**row, "amount": Decimal(row["amount"])} for row in result["actual_payments"]]
        result["history"] = [SimpleNamespace(**{**row, **{key: Decimal(row[key])
                              for key in ("scheduled_amount", "paid", "remaining")}})
                             for row in snapshot["history"]]
        return result
    if issuance.contract_number_snapshot is None:
        return None
    # Legacy receipts did not retain installment rows. Do not fabricate an
    # original history from today's schedule, especially after a reversal.
    return dict(contract_number=issuance.contract_number_snapshot,
                period_label=issuance.contract_period_snapshot or "—",
                currency=issuance.currency_code_snapshot, history=[], cutoff=(),
                installment_seq=None, installment_total=None,
                observations=issuance.payment_observations_snapshot,
                bank_transaction_reference=issuance.bank_transaction_reference_snapshot,
                paid_before=issuance.paid_before_snapshot,
                payment_amount=issuance.amount_snapshot,
                summary=SimpleNamespace(contract_value=issuance.contract_value_snapshot,
                                        paid_accumulated=issuance.paid_accumulated_snapshot,
                                        contract_balance=issuance.contract_balance_snapshot),
                legacy_history_missing=True)


def _plain_paragraph(value: str, style: ParagraphStyle) -> Paragraph:
    """ERP fields are text, never ReportLab XML or external image references."""
    return Paragraph(escape(str(value), quote=False).replace("\n", "<br/>"), style)


def _q_amount(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def _resolve_beneficiary_details(
    db: Session, document: AccountingDocument, contract_ctx: dict | None
) -> tuple[str | None, str | None]:
    from app.models.supplier import Supplier

    supplier_id = None
    if contract_ctx is not None:
        payment = contract_ctx.get("payment")
        invoice = db.get(SupplierInvoice, payment.supplier_invoice_id) if payment else None
        supplier_id = invoice.supplier_id if invoice else None
    if supplier_id is None:
        payment = db.execute(
            select(SupplierPayment).where(SupplierPayment.accounting_document_id == document.id)
        ).scalar_one_or_none()
        if payment is not None:
            invoice = db.get(SupplierInvoice, payment.supplier_invoice_id)
            supplier_id = invoice.supplier_id if invoice else None
    if supplier_id is None:
        return None, None
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        return None, None
    tax_id = getattr(supplier, "tax_id", None) or getattr(supplier, "fiscal_id", None)
    return format_supplier_address(supplier), tax_id


def format_supplier_address(supplier) -> str | None:
    structured = " · ".join(
        str(part).strip()
        for part in (
            getattr(supplier, "address_line_1", None),
            getattr(supplier, "address_line_2", None),
            getattr(supplier, "city", None),
            getattr(supplier, "state_department", None),
            getattr(supplier, "country", None),
        )
        if part and str(part).strip()
    )
    if structured:
        return structured
    legacy = getattr(supplier, "address", None)
    if legacy and str(legacy).strip():
        return str(legacy).strip()
    return None


def _load_payment_evidence(db: Session, document: AccountingDocument) -> Evidence | None:
    rows = evidence_service.list_evidence(
        db,
        company_id=document.company_id,
        entity_type="ACCOUNTING_DOCUMENT",
        entity_id=document.id,
    )
    rows = [row for row in rows if (row.entity_type or "").upper() in _ACCOUNTING_DOCUMENT_EVIDENCE_TYPES]
    if not rows:
        return None
    proofs = [r for r in rows if (r.category or "").upper() == "PAYMENT_PROOF"]
    candidates = proofs or rows
    images = [
        r for r in candidates
        if (evidence_service.render_mime_type(r) or "").lower() in _EMBEDDABLE_IMAGE_MIME
    ]
    return (images or candidates)[0]


def _branding_evidence(
    db: Session, evidence_id: uuid.UUID | None, *, company_id: uuid.UUID
) -> Evidence | None:
    """Defense-in-depth: branding histórico solo puede leerse de la misma company."""
    if evidence_id is None:
        return None
    evidence = evidence_service.get_evidence(db, evidence_id)
    if evidence is None or evidence.company_id != company_id:
        return None
    return evidence


def _evidence_image(evidence: Evidence, *, max_width: float, max_height: float) -> Image | None:
    if (evidence_service.render_mime_type(evidence) or "").lower() not in _EMBEDDABLE_IMAGE_MIME:
        return None
    try:
        raw = b"".join(evidence_service.download_render(evidence))
    except Exception:  # pragma: no cover - depende de storage real
        return None
    try:
        from PIL import Image as PILImage

        with PILImage.open(io.BytesIO(raw)) as probe:
            iw, ih = probe.size
        if iw <= 0 or ih <= 0:
            return None
        scale = min(max_width / iw, max_height / ih, 1.0)
        return Image(io.BytesIO(raw), width=iw * scale, height=ih * scale)
    except Exception:  # pragma: no cover
        return None


def _kv_table(rows: list[tuple[str, str]], styles: dict[str, ParagraphStyle]) -> Table:
    data = [
        [_plain_paragraph(label, styles["label"]), _plain_paragraph(value or "-", styles["value"])]
        for label, value in rows
    ]
    table = Table(data, colWidths=[5 * cm, 11.5 * cm])
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("LINEBELOW", (0, 0), (-1, -2), 0.25, _LINE),
            ]
        )
    )
    return table


def _direct_payment_receipt(document, issuance, details: dict, verify_url: str, styles: dict,
                            contract_context: dict | None = None) -> list:
    """Compact letter receipt based on S4P's December 2026 approved layout.

    Noncontractual payments deliberately omit invented contract totals and
    balances. The immutable issuance is authoritative for receipt fields.
    """
    navy = colors.HexColor("#17364a")
    green = colors.HexColor("#2b6654")
    pale = colors.HexColor("#f1f3f5")
    line = colors.HexColor("#b6c2ca")
    right = ParagraphStyle("s4p-right", parent=styles["value"], alignment=2)
    receipt_brand = ParagraphStyle(
        "s4p-receipt-brand", parent=styles["brand"], fontSize=28, leading=30, textColor=navy
    )
    receipt_title = ParagraphStyle(
        "s4p-receipt-title", parent=styles["doctype"], fontSize=14, leading=16, alignment=2
    )
    amount_style = ParagraphStyle("s4p-amount", parent=styles["amount"], alignment=2, textColor=navy)
    green_style = ParagraphStyle("s4p-paid", parent=styles["total"], alignment=2, textColor=green)
    balance_style = ParagraphStyle("s4p-balance", parent=styles["amount"], alignment=2, textColor=colors.HexColor("#9c2931"))
    white = ParagraphStyle("s4p-white", parent=styles["label"], textColor=colors.white)
    methods = {"CASH": "Efectivo", "TRANSFER": "Transferencia", "DEPOSIT": "Depósito",
               "CHECK": "Cheque", "CARD": "Tarjeta", "OTHER": "Otro"}
    operation = {"DIRECT": "Compra / pago directo", "PARTIAL": "Pago parcial", "FINAL": "Liquidación"}.get(details.get("operationType"), "Pago")
    method = methods.get(issuance.payment_method_snapshot, issuance.payment_method_snapshot)
    if contract_context:
        operation = "Abono del período · " + contract_context["period_label"]
    reference = issuance.bank_transaction_reference_snapshot or "—"
    paid_date = document.effective_date
    money = format_money(issuance.amount_snapshot, issuance.currency_code_snapshot)
    def para(value, style="body"):
        return _plain_paragraph(value, styles[style])
    def panel(rows, widths, shade=None):
        table = Table(rows, colWidths=[w * cm for w in widths])
        commands = [("BOX", (0, 0), (-1, -1), 0.7, line), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]
        if shade:
            commands.append(("BACKGROUND", (0, 0), (-1, -1), shade))
        table.setStyle(TableStyle(commands))
        return table
    top = Table([[[_plain_paragraph("S4P", receipt_brand), para("GESTIÓN EMPRESARIAL", "label")],
                  [_plain_paragraph("DOCUMENTO CONTRACTUAL" if contract_context else "DOCUMENTO FINANCIERO", styles["small"]),
                   _plain_paragraph("COMPROBANTE DE PAGOS", receipt_title),
                   _plain_paragraph(issuance.document_number, right),
                   _plain_paragraph(
                       "Preparado: " + issuance.issued_on.strftime("%d/%m/%Y")
                       + " · Corte: " + paid_date.strftime("%d/%m/%Y"), right
                   )]]],
                colWidths=[7 * cm, 9.5 * cm])
    top.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 4, navy),
                             ("LINEBELOW", (0, 0), (-1, 0), 1, navy),
                             ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 5),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    result = [top, Spacer(1, 5)]
    if document.status == "REVERSED" or issuance.status == "VOIDED":
        result.append(para("COMPROBANTE ANULADO / REVERSADO", "value"))
    result.extend([panel([[[para("BENEFICIARIO / CONTRATISTA" if contract_context else "BENEFICIARIO", "label"), para(issuance.beneficiary_name_snapshot, "value"),
                            para("Banco de destino: " + (issuance.bank_name_snapshot or "—"), "small")],
                           [para("ORDENANTE", "label"), para(issuance.payer_name_snapshot, "value"),
                            para(issuance.company_name_snapshot, "small"),
                            para(issuance.company_address_snapshot or "", "small"),
                            para("RTN " + issuance.company_fiscal_id_snapshot if issuance.company_fiscal_id_snapshot else "", "small"),
                            para("Cuenta origen: " + (issuance.bank_account_mask_snapshot or issuance.bank_name_snapshot or "—"), "small")]]],
                         [9.4, 7.1], pale), Spacer(1, 6)])
    if contract_context:
        result.append(para("Contrato: " + contract_context["contract_number"], "value"))
        if contract_context.get("contract_category"):
            result.append(para("Categoría del contrato: " + contract_context["contract_category"], "small"))
    result.append(panel([[[para(operation if contract_context else operation.upper() + " · " + paid_date.strftime("%m/%Y"), "section"),
                           para("Fecha de pago: " + paid_date.strftime("%d/%m/%Y")),
                           para(method + " · " + reference)],
                          _plain_paragraph(money, amount_style)]], [10, 6.5]))
    result.extend([Spacer(1, 4), para("RELACIÓN DE ABONOS CONTRACTUALES" if contract_context else "RELACIÓN DE PAGOS", "section")])
    amount_heading = (
        "IMPORTE (L)"
        if issuance.currency_code_snapshot == "HNL"
        else "IMPORTE (" + issuance.currency_code_snapshot + ")"
    )
    rows = [[_plain_paragraph(x, white) for x in ("N.º", "FECHA", "CONCEPTO / MEDIO", "REFERENCIA", amount_heading)]]
    distributions = {}
    highlighted = []
    if contract_context:
        for index, record in enumerate(contract_context["actual_payments"], 1):
            label = "Anticipo" if "ADVANCE" in record["kinds"] else "Abono"
            row_method = methods.get(record["method"], record["method"] or "Sin confirmar")
            if record["current"]:
                highlighted.append(index)
            label += " · " + row_method
            if record.get("periods"):
                label += " · " + ", ".join(record["periods"])
            if record["current"]:
                label += " · Pago actual"
            rows.append([para(f"{index:02d}"), para(date.fromisoformat(record["date"]).strftime("%d/%m/%y")),
                         para(label), para(record["reference"] or "—"),
                         _plain_paragraph(f"{record['amount']:,.2f}", right)])
            distributions[row_method] = distributions.get(row_method, Decimal("0.00")) + record["amount"]
    else:
        rows.append([para("01"), para(paid_date.strftime("%d/%m/%y")), para((document.description or operation) + " · " + method),
                     para(reference), _plain_paragraph(f"{issuance.amount_snapshot:,.2f}", right)])
        distributions[method] = issuance.amount_snapshot
        highlighted.append(1)
    table = Table(rows, colWidths=[w * cm for w in [1, 2.3, 6.3, 3.4, 3.5]], repeatRows=1)
    commands = [("BACKGROUND", (0, 0), (-1, 0), navy),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, pale]),
                ("GRID", (0, 0), (-1, -1), .35, line), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    commands.extend(("BACKGROUND", (0, index), (-1, index), colors.HexColor("#dfe9ee")) for index in highlighted)
    table.setStyle(TableStyle(commands))
    result.extend([table, Spacer(1, 5)])
    distribution = [para("DISTRIBUCIÓN DE PAGOS", "label")]
    distribution.extend(para(label + ": " + format_money(amount, issuance.currency_code_snapshot)) for label, amount in distributions.items())
    distribution.extend([para("CONTROL DOCUMENTAL", "label"), para("Código: " + issuance.verification_code, "small"),
                         _qr_flowable(verify_url, size=1.8 * cm)])
    if contract_context:
        totals = [para("Valor contractual: " + format_money(issuance.contract_value_snapshot, issuance.currency_code_snapshot)),
                  para("Pagado anteriormente: " + format_money(issuance.paid_before_snapshot, issuance.currency_code_snapshot)),
                  para("Abono de este comprobante: " + format_money(contract_context["payment_amount"], issuance.currency_code_snapshot)),
                  para("TOTAL ABONADO", "label"),
                  _plain_paragraph(format_money(issuance.paid_accumulated_snapshot, issuance.currency_code_snapshot), green_style),
                  para("SALDO CONTRACTUAL PENDIENTE", "label"),
                  _plain_paragraph(format_money(issuance.contract_balance_snapshot, issuance.currency_code_snapshot), balance_style)]
    else:
        totals = [para("TOTAL ABONADO EN ESTE COMPROBANTE", "label"), _plain_paragraph(money, green_style),
                  para("Sin saldo contractual asociado", "small")]
    result.extend([panel([[distribution, totals]], [8, 8.5]), Spacer(1, 5)])
    if issuance.payment_observations_snapshot:
        result.append(para("Observaciones: " + issuance.payment_observations_snapshot))
    result.extend([para("____________________________________", "small"), para(issuance.payer_name_snapshot + " · Ordenante", "small"),
                   Spacer(1, 7), para("ACUSE DE RECEPCIÓN DOCUMENTAL", "section"),
                   para(issuance.beneficiary_name_snapshot, "value"),
                   para("Acuso recibo del comprobante del pago de fecha " + paid_date.strftime("%d/%m/%Y") + "."),
                   Spacer(1, 8)])
    signature = Table([[para("____________________________"), para("____________________________")],
                       [para("Firma del contratista" if contract_context else "Firma del beneficiario", "small"), para("Fecha de recepción", "small")]], colWidths=[8.25 * cm, 8.25 * cm])
    result.append(signature)
    return result


def generate_voucher_pdf(
    db: Session,
    *,
    accounting_document_id: uuid.UUID,
    prepared_by: str,
    approved_by: str | None,
    beneficiary: str,
    payer: str,
    payment_method: str,
    bank_label: str | None = None,
    bank_reference: str | None = None,
    issued_on: date | None = None,
    transaction_reference: str | None = None,
) -> bytes:
    document = db.get(AccountingDocument, accounting_document_id)
    if document is None:
        raise ValueError(f"AccountingDocument {accounting_document_id} no existe")

    _direction = treasury_direction_service.classify(db, document)
    if not _direction.voucher_eligible:
        raise VoucherNotOutflowError(
            f"El documento {document.document_number} no es un egreso de tesorería "
            f"(dirección: {_direction.direction})."
        )

    company = db.get(Company, document.company_id)
    project = db.get(Project, document.project_id) if document.project_id else None
    settings = get_settings()
    styles = _styles()

    lines = list(db.query(JournalLine).filter(JournalLine.accounting_document_id == document.id))
    payment_details = treasury_service.recorded_payment_details(db, document)
    account_ids = {line.account_id for line in lines}
    accounts: dict[uuid.UUID, Account] = {}
    if account_ids:
        for account in db.query(Account).filter(Account.id.in_(account_ids)):
            accounts[account.id] = account

    issued_on = issued_on or business_today()
    total = sum((line.debit_amount for line in lines), Decimal("0"))
    currency = document.currency_code
    functional_currency = (company.functional_currency_code if company else None) or currency
    is_fx_conversion = Decimal(str(document.fx_rate)) != Decimal("1") and currency != functional_currency

    verification_code = approval_verification_code(
        document_number=document.document_number, approved_by=approved_by, issued_on=issued_on
    )
    company_name = company.name if company else "S4P"
    token = voucher_verification_service.get_or_create_token(
        db,
        accounting_document_id=document.id,
        document_number=document.document_number,
        company_name=company_name,
        beneficiary=beneficiary,
        approved_by=approved_by,
        issued_on=issued_on,
        amount=total,
        currency_code=currency,
        document_status=document.status,
        verification_code=verification_code,
    )
    verify_url = f"{settings.frontend_url.rstrip('/')}/verificar/comprobante/{token}"

    contract_ctx = _resolve_contract_context(db, document)
    _benef_addr, _benef_tax = _resolve_beneficiary_details(db, document, contract_ctx)
    issuance = voucher_issuance_service.get_or_create(
        db,
        accounting_document_id=document.id,
        company=company,
        project=project,
        document_number=document.document_number,
        issued_on=issued_on,
        beneficiary_name=beneficiary,
        beneficiary_address=_benef_addr,
        beneficiary_tax_id=_benef_tax,
        payer_name=payer,
        approver_name=approved_by,
        payment_method=payment_method,
        bank_name=bank_label,
        bank_account_mask=_mask_reference(bank_reference),
        bank_transaction_reference=(contract_ctx or {}).get("bank_transaction_reference") or transaction_reference,
        payment_observations=(contract_ctx or {}).get("observations") or (payment_details or {}).get("observations"),
        amount=_q_amount(total),
        currency_code=currency,
        contract_number=(contract_ctx or {}).get("contract_number"),
        contract_period=(contract_ctx or {}).get("period_label"),
        contract_value=contract_ctx["summary"].contract_value if contract_ctx else None,
        paid_before=contract_ctx["paid_before"] if contract_ctx else None,
        paid_accumulated=contract_ctx["summary"].paid_accumulated if contract_ctx else None,
        contract_balance=contract_ctx["summary"].contract_balance if contract_ctx else None,
        contract_context_snapshot=_freeze_contract_context(contract_ctx),
        verification_token=token,
        verification_code=verification_code,
    )
    contract_ctx = _issued_contract_context(issuance)
    issued_on = issuance.issued_on
    verification_code = issuance.verification_code
    total = issuance.amount_snapshot
    currency = issuance.currency_code_snapshot
    payment_method = issuance.payment_method_snapshot
    bank_label = issuance.bank_name_snapshot
    bank_reference = issuance.bank_account_mask_snapshot
    company_name = issuance.company_name_snapshot
    payer = issuance.payer_name_snapshot
    approved_by = issuance.approver_name_snapshot

    logo_evidence = _branding_evidence(
        db, issuance.company_logo_evidence_id_snapshot, company_id=issuance.company_id
    )
    signature_evidence = _branding_evidence(
        db, issuance.company_signature_evidence_id_snapshot, company_id=issuance.company_id
    )
    logo_image = _evidence_image(logo_evidence, max_width=3.8 * cm, max_height=2.0 * cm) if logo_evidence else None
    signature_image = _evidence_image(signature_evidence, max_width=3.8 * cm, max_height=1.5 * cm) if signature_evidence else None

    status_label = _STATUS_LABEL.get((document.status or "").lower(), document.status or "—")
    posted = document.posted_at.strftime("%d/%m/%Y") if document.posted_at else "Sin postear"
    story: list = []

    identity: list = []
    if logo_image is not None:
        identity.extend([logo_image, Spacer(1, 3)])
    identity.append(_plain_paragraph("S4P", styles["brand"]))
    trade = issuance.company_trade_name_snapshot or issuance.company_name_snapshot
    if trade and trade != "S4P":
        identity.append(_plain_paragraph(trade, styles["value"]))
    if issuance.company_legal_name_snapshot:
        identity.append(_plain_paragraph(issuance.company_legal_name_snapshot, styles["identity"]))
    id_bits = []
    if issuance.company_fiscal_id_snapshot:
        id_bits.append(f"RTN {issuance.company_fiscal_id_snapshot}")
    if issuance.company_address_snapshot:
        id_bits.append(issuance.company_address_snapshot)
    if id_bits:
        identity.append(_plain_paragraph(" · ".join(id_bits), styles["identity"]))
    contact = " · ".join(
        p for p in [issuance.company_phone_snapshot, issuance.company_email_snapshot, issuance.company_website_snapshot] if p
    )
    if contact:
        identity.append(_plain_paragraph(contact, styles["identity"]))

    meta_card = Table(
        [
            [_plain_paragraph("COMPROBANTE DE PAGO", styles["docmark"])],
            [_plain_paragraph(f"N.º {document.document_number}", styles["doctype"])],
            [_plain_paragraph(
                f"Emitido {issued_on.strftime('%d/%m/%Y')}\nContabilizado {posted}\nEstado {status_label}",
                styles["identity"],
            )],
        ],
        colWidths=[5.6 * cm],
    )
    meta_card.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.8, _LINE),
        ("BACKGROUND", (0, 0), (-1, -1), _FAINT),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    right_col = [meta_card, Spacer(1, 6), _qr_flowable(verify_url, size=2.4 * cm)]
    header = Table([[identity, right_col]], colWidths=[10.4 * cm, 6.1 * cm])
    header.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 1.6, _NAVY),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(header)
    story.append(_plain_paragraph("Escanea el QR para verificar la autenticidad de este comprobante.", styles["small"]))

    benef = [_plain_paragraph("PAGADO A / BENEFICIARIO", styles["label"]), _plain_paragraph(issuance.beneficiary_name_snapshot, styles["value"])]
    if issuance.beneficiary_tax_id_snapshot:
        benef.append(_plain_paragraph(f"ID / RTN {issuance.beneficiary_tax_id_snapshot}", styles["small"]))
    if issuance.beneficiary_address_snapshot:
        benef.append(_plain_paragraph(issuance.beneficiary_address_snapshot, styles["small"]))
    payer_flow = [_plain_paragraph("PAGADO POR", styles["label"]), _plain_paragraph(issuance.payer_name_snapshot, styles["value"])]
    if issuance.project_name_snapshot:
        payer_flow.append(_plain_paragraph(f"Proyecto: {issuance.project_name_snapshot}", styles["small"]))
    band = Table([[benef, payer_flow]], colWidths=[9.5 * cm, 7.0 * cm])
    band.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(band)

    story.extend(_section("Información del pago", styles))
    scope_label = project.name if project else ("Operación general" if document.scope in {"CENTRAL", "GENERAL"} else document.scope)
    info_rows: list[tuple[str, str]] = [
        ("Concepto", document.description or "—"),
        ("Ámbito", scope_label if project is None else f"Proyecto · {issuance.project_name_snapshot}"),
        ("Método de pago", payment_method),
    ]
    if bank_label:
        masked = _mask_reference(bank_reference)
        info_rows.append(("Banco / cuenta", f"{bank_label}{f' · {masked}' if masked else ''}"))
    if is_fx_conversion:
        info_rows.append(("Tipo de cambio", f"1 {currency} = {document.fx_rate} {functional_currency}"))
    if contract_ctx:
        info_rows.insert(0, ("Contrato", contract_ctx["contract_number"]))
        next_index = 1
        if contract_ctx.get("contract_category"):
            info_rows.insert(next_index, ("Categoría del contrato", contract_ctx["contract_category"]))
            next_index += 1
        info_rows.insert(next_index, ("Período contractual", contract_ctx["period_label"]))
        next_index += 1
        if contract_ctx["installment_seq"] is not None:
            info_rows.insert(next_index, ("Cuota", f"{contract_ctx['installment_seq']} de {contract_ctx['installment_total']}"))
        if contract_ctx.get("bank_transaction_reference"):
            info_rows.append(("Referencia bancaria", contract_ctx["bank_transaction_reference"]))
        if contract_ctx.get("observations"):
            info_rows.append(("Observaciones", contract_ctx["observations"]))
    story.append(_kv_table(info_rows, styles))
    story.append(Spacer(1, 10))
    total_box = Table(
        [[_plain_paragraph("TOTAL PAGADO", styles["label"]), _plain_paragraph(format_money(total, currency), styles["amount"])]],
        colWidths=[8 * cm, 8.5 * cm],
    )
    total_box.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("LINEABOVE", (0, 0), (-1, -1), 1.6, _NAVY),
        ("LINEBELOW", (0, 0), (-1, -1), 1.6, _NAVY),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(total_box)

    if contract_ctx:
        cc = contract_ctx
        ccur = cc["currency"]
        story.extend(_section("Pagos del contrato a la fecha", styles))
        if cc.get("legacy_history_missing"):
            story.append(_plain_paragraph("Detalle histórico de cuotas no registrado", styles["small"]))
        rows = [["Período", "Programado", "Pagado", "Saldo", "Estado"]]
        for s in cc["history"]:
            is_current = (s.period_year, s.period_month) == cc["cutoff"]
            rows.append([
                s.period_label,
                format_money(s.scheduled_amount, ccur),
                format_money(s.paid, ccur),
                format_money(s.remaining, ccur),
                "Pago actual" if is_current else s.status,
            ])
        hist_table = Table(rows, colWidths=[3.6 * cm, 3.3 * cm, 3.3 * cm, 3 * cm, 3.3 * cm])
        hist_table.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("TEXTCOLOR", (0, 0), (-1, 0), _MUTED),
            ("ALIGN", (1, 0), (3, -1), "RIGHT"),
            ("LINEBELOW", (0, 0), (-1, 0), 0.5, _LINE),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f7fb")]),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(hist_table)
        story.append(Spacer(1, 6))
        story.append(_kv_table([
            ("Valor contractual", format_money(cc["summary"].contract_value, ccur)),
            ("Pagado anteriormente", format_money(cc["paid_before"], ccur)),
            ("Pago actual", format_money(cc["payment_amount"], ccur)),
            ("Pagado acumulado", format_money(cc["summary"].paid_accumulated, ccur)),
            ("Saldo contractual", format_money(cc["summary"].contract_balance, ccur)),
        ], styles))

    schedule = None if contract_ctx else _resolve_payment_schedule(db, document)
    if schedule is not None:
        invoice, plan = schedule
        story.extend(_section("Pagos / vencimientos", styles))
        rows = [["Período", "Importe", "Estado"]]
        invoice_total = invoice.amount + invoice.tax_amount
        for item in plan:
            rows.append([item.due_date.strftime("%b %Y"), format_money(item.amount, invoice.currency_code), item.note or "Programada"])
        plan_table = Table(rows, colWidths=[5 * cm, 5 * cm, 6.5 * cm])
        plan_table.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("TEXTCOLOR", (0, 0), (-1, 0), _MUTED),
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ("LINEBELOW", (0, 0), (-1, 0), 0.5, _LINE),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f7fb")]),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(plan_table)
        story.append(Spacer(1, 4))
        story.append(_plain_paragraph(
            f"Total acordado {format_money(invoice_total, invoice.currency_code)} · "
            f"Pagado acumulado {format_money(invoice.amount_paid, invoice.currency_code)} · "
            f"Saldo pendiente {format_money(invoice_total - invoice.amount_paid, invoice.currency_code)}",
            styles["small"],
        ))

    accounting_flow: list = _section("Asiento contable", styles, top=0)
    acc_rows = [["Código / Cuenta", "Débito", "Crédito"]]
    total_debit = Decimal("0")
    total_credit = Decimal("0")
    for line in lines:
        total_debit += line.debit_amount
        total_credit += line.credit_amount
        acc_rows.append([
            _account_label(accounts.get(line.account_id)),
            format_money(line.debit_amount, currency) if line.debit_amount else "",
            format_money(line.credit_amount, currency) if line.credit_amount else "",
        ])
    acc_rows.append(["Totales", format_money(total_debit, currency), format_money(total_credit, currency)])
    acc_table = Table(acc_rows, colWidths=[9.5 * cm, 3.5 * cm, 3.5 * cm])
    acc_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("TEXTCOLOR", (0, 0), (-1, 0), _MUTED),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, _LINE),
        ("LINEABOVE", (0, -1), (-1, -1), 0.5, _LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    accounting_flow.append(acc_table)
    accounting_flow.append(_plain_paragraph(
        "Doble partida: TOTAL DÉBITO = TOTAL CRÉDITO. El comprobante no puede alterar el asiento contabilizado.",
        styles["small"],
    ))

    evidence = _load_payment_evidence(db, document)
    story.extend(_section("Evidencia de pago", styles))
    if evidence is None:
        story.append(_plain_paragraph("Sin evidencia adjunta (no requerida para este método de pago).", styles["body"]))
    else:
        digest = (evidence.content_hash or "").upper()
        short = f"{digest[:8]}...{digest[-4:]}" if digest else "no registrado"
        story.append(_plain_paragraph(
            f"Evidencia adjunta: {evidence.original_filename} - {round(evidence.size_bytes / 1024)} KB · SHA-256 {short}",
            styles["body"],
        ))
        thumb = _evidence_image(evidence, max_width=6 * cm, max_height=4.5 * cm)
        if thumb is not None:
            story.extend([Spacer(1, 4), thumb])

    story.append(Spacer(1, 14))
    sign_cells = []
    for label, name in [
        ("Preparado por", prepared_by),
        ("Aprobado por", approved_by or "Pendiente de aprobación"),
        ("Recibí conforme", beneficiary),
    ]:
        flows: list = []
        if label == "Aprobado por" and signature_image is not None:
            flows.extend([signature_image, Spacer(1, 2)])
        else:
            flows.append(_plain_paragraph("\n\n_____________________________", styles["small"]))
        flows.extend([_plain_paragraph(label, styles["label"]), _plain_paragraph(name, styles["value"])])
        sign_cells.append(flows)
    sign_table = Table([sign_cells], colWidths=[5.5 * cm, 5.5 * cm, 5.5 * cm])
    sign_table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
    story.append(sign_table)

    story.append(Spacer(1, 8))
    story.append(_plain_paragraph(
        f"Aprobación: {approved_by or 'PENDIENTE'} · emitido {issued_on.strftime('%d/%m/%Y')} · "
        f"código de verificación {verification_code}. Verificable en {verify_url}",
        styles["small"],
    ))
    if issuance.company_footer_snapshot:
        story.extend([Spacer(1, 4), _plain_paragraph(issuance.company_footer_snapshot, styles["small"])])

    receipt_story = story
    if contract_ctx and contract_ctx.get('actual_payments'):
        receipt_story = _direct_payment_receipt(document, issuance, payment_details or {}, verify_url, styles, contract_ctx)
    elif payment_details and not contract_ctx:
        receipt_story = _direct_payment_receipt(document, issuance, payment_details, verify_url, styles)
    story = list(accounting_flow)
    full_image = _evidence_image(evidence, max_width=17 * cm, max_height=20 * cm) if evidence is not None else None
    if full_image is not None:
        story.append(Spacer(1, 14))
        story.extend(_section("Evidencia de pago", styles))
        digest = (evidence.content_hash or "").upper()
        story.append(_kv_table([
            ("Comprobante", document.document_number),
            ("Beneficiario", beneficiary),
            ("Banco", bank_label or "—"),
            ("Fecha", issued_on.strftime("%d/%m/%Y")),
            ("Archivo", evidence.original_filename),
            ("SHA-256", digest or "no registrado"),
        ], styles))
        story.extend([Spacer(1, 8), full_image])

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=1.8 * cm,
        bottomMargin=2.1 * cm,
        title=f"Comprobante {document.document_number}",
        author="S4P",
        subject=(
            f"Comprobante de pago {document.document_number} · Pagos del contrato a la fecha"
            if contract_ctx
            else f"Comprobante de pago {document.document_number}"
        ),
    )
    doc.pageCompression = 0
    furniture = _page_furniture(document.document_number, verification_code)
    # Two official letter pages: contractual history and branding can otherwise
    # push signatures onto a third page. Fit each complete section without
    # clipping, dropping rows or separating the signatures from the receipt.
    frame_width = doc.width - 12  # ReportLab Frame's default inner padding.
    frame_height = doc.height - 12
    pages = [
        KeepInFrame(frame_width, frame_height, receipt_story, mode="shrink"),
        PageBreak(),
        KeepInFrame(frame_width, frame_height, story, mode="shrink"),
    ]
    doc.build(pages, onFirstPage=furniture, onLaterPages=furniture)
    return buffer.getvalue()
