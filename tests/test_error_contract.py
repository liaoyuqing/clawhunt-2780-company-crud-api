"""The public error envelope is always {code, message, details}."""

from __future__ import annotations

from uuid import uuid4

import httpx

from tests.helpers import ORG_B, auth, create_company


async def _assert_envelope(response: httpx.Response, code: str) -> None:
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert set(body) == {"code", "message", "details"}
    assert body["code"] == code
    assert isinstance(body["message"], str) and body["message"]
    assert isinstance(body["details"], list | dict)


async def test_404_envelope(client: httpx.AsyncClient) -> None:
    response = await client.get(f"/api/crm/companies/{uuid4()}", headers=auth())
    await _assert_envelope(response, "CRM_COMPANY_NOT_FOUND")


async def test_409_envelope(client: httpx.AsyncClient) -> None:
    created = await create_company(client)
    response = await client.patch(
        f"/api/crm/companies/{created['id']}",
        json={"updated_at": created["updated_at"], "name": "第一次改名"},
        headers=auth(),
    )
    assert response.status_code == 200
    stale = await client.patch(
        f"/api/crm/companies/{created['id']}",
        json={"updated_at": created["updated_at"], "name": "第二次改名"},
        headers=auth(),
    )
    await _assert_envelope(stale, "CRM_CONFLICT")


async def test_422_envelope(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/crm/companies", json={"name": "", "site_id": "bad"}, headers=auth()
    )
    await _assert_envelope(response, "CRM_VALIDATION_ERROR")


async def test_401_envelope(client: httpx.AsyncClient) -> None:
    response = await client.get(f"/api/crm/companies/{uuid4()}")
    await _assert_envelope(response, "IAM_CONTEXT_MISSING")


async def test_403_envelope(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/crm/companies",
        json={"site_id": str(uuid4()), "name": "无权限企业"},
        headers=auth(org=ORG_B, scopes="crm.company.read"),
    )
    await _assert_envelope(response, "IAM_FORBIDDEN")

