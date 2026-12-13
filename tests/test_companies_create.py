"""POST /api/crm/companies: success and failure cases."""

from __future__ import annotations

import httpx

from tests.helpers import ORG_A, ORG_B, USCC_A, auth, company_payload, create_company


async def test_create_returns_201_with_full_object(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/crm/companies", json=company_payload(), headers=auth()
    )
    assert response.status_code == 201
    body = response.json()
    assert body["org_id"] == str(ORG_A)
    assert body["site_id"] == company_payload()["site_id"]
    assert body["name"] == "星海智造科技有限公司"
    assert body["lifecycle_status"] == "active"
    assert body["health_score"] is None
    assert body["health_score_at"] is None
    assert body["deleted_at"] is None
    assert body["created_by"] == auth()["X-Actor-Id"]
    assert body["created_at"] == body["updated_at"]
    assert set(body) >= {"id", "org_id", "site_id", "created_at", "updated_at"}


async def test_create_without_site_id_returns_422(client: httpx.AsyncClient) -> None:
    body = company_payload()
    body.pop("site_id")
    response = await client.post("/api/crm/companies", json=body, headers=auth())
    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == "CRM_VALIDATION_ERROR"
    assert any("site_id" in item["loc"] for item in payload["details"])


async def test_create_with_org_id_in_body_returns_422(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/crm/companies",
        json=company_payload(org_id=str(ORG_B)),
        headers=auth(),
    )
    assert response.status_code == 422
    assert response.json()["code"] == "CRM_VALIDATION_ERROR"


async def test_create_duplicate_uscc_returns_409(client: httpx.AsyncClient) -> None:
    await create_company(client)
    response = await client.post(
        "/api/crm/companies",
        json=company_payload(name="另一家会员企业"),
        headers=auth(),
    )
    assert response.status_code == 409
    payload = response.json()
    assert payload["code"] == "CRM_COMPANY_DUPLICATE"
    assert payload["details"]["uscc"] == USCC_A


async def test_same_uscc_is_allowed_in_another_org(client: httpx.AsyncClient) -> None:
    await create_company(client, org=ORG_A)
    response = await client.post(
        "/api/crm/companies", json=company_payload(), headers=auth(org=ORG_B)
    )
    assert response.status_code == 201
    assert response.json()["org_id"] == str(ORG_B)


async def test_create_without_write_scope_returns_403(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/crm/companies",
        json=company_payload(),
        headers=auth(scopes="crm.company.read"),
    )
    assert response.status_code == 403
    payload = response.json()
    assert payload["code"] == "IAM_FORBIDDEN"
    assert payload["details"]["required_scope"] == "crm.company.write"


async def test_create_without_context_returns_401(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/crm/companies", json=company_payload())
    assert response.status_code == 401
    assert response.json()["code"] == "IAM_CONTEXT_MISSING"

