from tests.helpers import create_company, login_admin
from tests.test_project_financial_summary import _create_project


def test_real_estate_dossier_persists_legal_fields_and_project_link(client):
    login_admin(client)
    company = create_company(client, name="Patrimonio")
    project = _create_project(
        client, company_id=company["id"], name="Residencial", code="RES-01"
    )
    created = client.post(
        "/api/real-estate",
        json={
            "companyId": company["id"],
            "projectId": project["id"],
            "name": "Terreno verificado",
            "propertyType": "LAND",
            "ownerName": "Propietario",
            "sellerName": "Vendedor",
            "currencyCode": "HNL",
            "legalStatus": "IN_REVIEW",
            "inaDocumentReference": "INA-REF-01",
            "fullDomainStatus": "EN TRÁMITE",
            "deedReference": "ESC-01",
            "taxIdentifier": "CAT-01",
        },
    )
    assert created.status_code == 201, created.text
    dossier = created.json()
    assert dossier["projectId"] == project["id"]
    assert dossier["inaDocumentReference"] == "INA-REF-01"

    updated = client.put(
        f"/api/real-estate/{dossier['id']}",
        json={
            **{key: value for key, value in dossier.items() if key not in {"id", "companyId"}},
            "legalStatus": "REGISTERED",
            "fullDomainStatus": "OTORGADO",
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["legalStatus"] == "REGISTERED"
    assert updated.json()["fullDomainStatus"] == "OTORGADO"


def test_real_estate_rejects_cross_company_project(client):
    login_admin(client)
    owner_company = create_company(client, name="Propietaria")
    other_company = create_company(client, name="Otra")
    foreign_project = _create_project(
        client, company_id=other_company["id"], name="Ajeno", code="AJ-01"
    )
    response = client.post(
        "/api/real-estate",
        json={
            "companyId": owner_company["id"],
            "projectId": foreign_project["id"],
            "name": "No permitido",
            "ownerName": "Propietario",
            "currencyCode": "HNL",
        },
    )
    assert response.status_code == 404
