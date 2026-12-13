"""PUT /health-score: service-only write path and range validation."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

import httpx
import pytest

from tests.helpers import auth, create_company


async def test_health_score_written_by_service_caller(
    client: httpx.AsyncClient,
) -> None:
    created = await create_company(client)
    response = await client.put(
        f"/api/crm/companies/{created['id']}/health-score",
        json={"health_score": 87},
        headers=auth(caller="service"),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["health_score"] == 87
    assert body["health_score_at"] is not None
    assert datetime.fromisoformat(body["health_score_at"]) >= datetime.fromisoformat(
        created["updated_at"]
    )
    assert body["updated_at"] == body["health_score_at"]


async def test_health_score_rejects_user_caller(client: httpx.AsyncClient) -> None:
    created = await create_company(client)
    response = await client.put(
        f"/api/crm/companies/{created['id']}/health-score",
        json={"health_score": 60},
        headers=auth(caller="user"),
    )
    assert response.status_code == 403
    payload = response.json()
    assert payload["code"] == "IAM_FORBIDDEN"
    assert payload["details"]["required_caller_type"] == "service"


@pytest.mark.parametrize("score", [-1, 101, 1000, "high"])
async def test_health_score_out_of_range_returns_422(
    client: httpx.AsyncClient, score: object
) -> None:
    created = await create_company(client)
    response = await client.put(
        f"/api/crm/companies/{created['id']}/health-score",
        json={"health_score": score},
        headers=auth(caller="service"),
    )
    assert response.status_code == 422
    assert response.json()["code"] == "CRM_VALIDATION_ERROR"


async def test_health_score_unknown_company_returns_404(
    client: httpx.AsyncClient,
) -> None:
    response = await client.put(
        f"/api/crm/companies/{uuid4()}/health-score",
        json={"health_score": 70},
        headers=auth(caller="service"),
    )
    assert response.status_code == 404
    assert response.json()["code"] == "CRM_COMPANY_NOT_FOUND"


async def test_health_score_without_scope_returns_403(
    client: httpx.AsyncClient,
) -> None:
    created = await create_company(client)
    response = await client.put(
        f"/api/crm/companies/{created['id']}/health-score",
        json={"health_score": 70},
        headers=auth(caller="service", scopes="crm.company.read"),
    )
    assert response.status_code == 403
    assert response.json()["details"]["required_scope"] == "crm.company.health_write"

