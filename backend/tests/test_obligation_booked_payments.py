from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select

from app.core.business_time import business_today
from app.models.accounting import AccountingDocument, JournalLine
from app.models.voucher_issuance import VoucherIssuance
from tests.helpers import (
    create_account,
    create_company,
    create_treasury_account,
    login_admin,
)


def test_posted_installment_has_one_receipt_and_reopens_on_ledger_reversal(client, db_session):
    login_admin(client)
    company = create_company(client)["id"]
    def account(code, kind):
        return create_account(client, company_id=company, name=code, code=code, account_type=kind)["id"]
    treasury = create_treasury_account(client, company_id=company, gl_account_id=account("101", "ASSET"), kind="CASH")
    capital, land = account("301", "EQUITY"), account("122", "ASSET")
    day = business_today()
    date = day.isoformat()
    funded = client.post("/api/treasury/remittances", json={
        "companyId": company, "treasuryAccountId": treasury["id"], "counterAccountId": capital,
        "sender": "QA", "currencyCode": "HNL", "originalAmount": "100.00", "remittanceDate": date,
    })
    assert funded.status_code == 201, funded.text
    plan = client.post("/api/obligation-plans", json={
        "title": "Cuota QA", "companyId": company, "recurrence": "ONCE", "scope": "BUSINESS",
        "amount": "70.00", "currencyCode": "HNL", "category": "LAND", "firstDueDate": date, "dueDay": day.day,
    }).json()
    url = "/api/obligation-plans/" + plan["id"]
    body = {"occurrenceDueDate": date, "paymentDate": date, "amount": "70.00", "reference": "QA-caja",
            "beneficiary": "Beneficiario QA", "treasuryAccountId": treasury["id"], "counterAccountId": land}
    wrong = dict(body, reference="QA-invalid", counterAccountId=treasury["glAccountId"])
    assert client.post(url + "/payments", json=wrong).status_code == 422
    bank = create_treasury_account(client, company_id=company, gl_account_id=account("102", "ASSET"))
    assert client.post(url + "/payments", json=dict(body, reference="QA-bank", treasuryAccountId=bank["id"])).status_code == 422
    result = client.post(url + "/payments", json=body)
    assert result.status_code == 201, result.text
    assert client.post(url + "/payments", json=body).json() == result.json()
    assert client.post(url + "/payments", json=dict(body, amount="69.00")).status_code == 409
    posted = result.json()
    assert posted["accountingStatus"] == "POSTED"
    assert db_session.scalar(select(func.count()).select_from(VoucherIssuance)) == 1
    document_id = UUID(posted["accountingDocumentId"])
    lines = db_session.execute(select(JournalLine.debit_amount, JournalLine.credit_amount).where(
        JournalLine.accounting_document_id == document_id)).all()
    assert sum(d for d, _ in lines) == sum(c for _, c in lines) == Decimal(70)
    receipt = client.get("/api/treasury/vouchers/" + posted["accountingDocumentId"])
    assert receipt.status_code == 200 and receipt.content.startswith(b"%PDF")
    overview = "/api/commitments/overview?companyId=" + company
    assert client.get(overview).json()["lines"] == []
    assert client.post(url + "/settlements", json=body).status_code == 409
    reversed_doc = client.post("/api/accounting/journal-entries/" + str(document_id) + "/reverse",
                               json={"reason": "Corrección de prueba"})
    assert reversed_doc.status_code == 200, reversed_doc.text
    assert client.get(url + "/settlements").json()[0]["accountingStatus"] == "REVERSED"
    assert Decimal(client.get(overview).json()["lines"][0]["remaining"]) == Decimal(70)
    replay = client.post(url + "/settlements/" + posted["id"] + "/reverse", json={"reason": "Corrección de prueba"})
    assert replay.status_code == 200 and replay.json()["reversedAt"]
    assert db_session.scalar(select(func.count()).select_from(AccountingDocument)) == 3
