"""GET /api/crm/companies/{id}: success and failure cases."""

from __future__ import annotations

from uuid import uuid4

import httpx

from tests.helpers import ORG_B, auth, create_company


async def test_get_returns_company(client: httpx.AsyncClient) -> None:
    created = await create_company(client)
    response = await client.get(
        f"/api/crm/companies/{created['id']}", headers=auth()
    )
    assert response.status_code == 200
    assert response.json()["id"] == created["id"]
    assert response.json()["name"] == created["name"]


async def test_get_unknown_id_returns_404(client: httpx.AsyncClient) -> None:
    company_id = uuid4()
    response = await client.get(f"/api/crm/companies/{company_id}", headers=auth())
    assert response.status_code == 404
    payload = response.json()
    assert payload["code"] == "CRM_COMPANY_NOT_FOUND"
    assert payload["details"]["company_id"] == str(company_id)


async def test_get_from_another_org_returns_404(client: httpx.AsyncClient) -> None:
    created = await create_company(client)
    response = await client.get(
        f"/api/crm/companies/{created['id']}", headers=auth(org=ORG_B)
    )
    assert response.status_code == 404
    assert response.json()["code"] == "CRM_COMPANY_NOT_FOUND"


async def test_get_after_soft_delete_returns_404(client: httpx.AsyncClient) -> None:
    created = await create_company(client)
    await client.delete(f"/api/crm/companies/{created['id']}", headers=auth())
    response = await client.get(f"/api/crm/companies/{created['id']}", headers=auth())
    assert response.status_code == 404


async def test_get_without_read_scope_returns_403(client: httpx.AsyncClient) -> None:
    created = await create_company(client)
    response = await client.get(
        f"/api/crm/companies/{created['id']}",
        headers=auth(scopes="crm.company.write"),
    )
    assert response.status_code == 403
    assert response.json()["details"]["required_scope"] == "crm.company.read"


async def test_get_with_malformed_uuid_returns_422(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/crm/companies/not-a-uuid", headers=auth())
    assert response.status_code == 422
    assert response.json()["code"] == "CRM_VALIDATION_ERROR"
