"""Shared constants and helpers for the API tests (all data is fictional)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import httpx

ORG_A = UUID("11111111-1111-4111-8111-111111111111")
ORG_B = UUID("22222222-2222-4222-8222-222222222222")
ACTOR = UUID("33333333-3333-4333-8333-333333333333")
OTHER_ACTOR = UUID("55555555-5555-4555-8555-555555555555")
SITE = UUID("44444444-4444-4444-8444-444444444444")

USCC_A = "91310000MA1FL0XX7N"
USCC_B = "91310000MA1FL0YY8P"

ALL_SCOPES = (
    "crm.company.read crm.company.write crm.company.delete crm.company.health_write"
)


def auth(
    *,
    org: UUID = ORG_A,
    scopes: str = ALL_SCOPES,
    caller: str = "user",
    actor: UUID = ACTOR,
) -> dict[str, str]:
    return {
        "X-Actor-Id": str(actor),
        "X-Org-Id": str(org),
        "X-Scopes": scopes,
        "X-Caller-Type": caller,
    }


def company_payload(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "site_id": str(SITE),
        "name": "星海智造科技有限公司",
        "short_name": "星海智造",
        "uscc": USCC_A,
        "industry_code": "C35",
        "staff_size": 120,
        "owner_user_id": str(OTHER_ACTOR),
    }
    body.update(overrides)
    return body


async def create_company(
    client: httpx.AsyncClient,
    *,
    org: UUID = ORG_A,
    scopes: str = ALL_SCOPES,
    **overrides: Any,
) -> dict[str, Any]:
    response = await client.post(
        "/api/crm/companies",
        json=company_payload(**overrides),
        headers=auth(org=org, scopes=scopes),
    )
    assert response.status_code == 201, response.text
    return response.json()

