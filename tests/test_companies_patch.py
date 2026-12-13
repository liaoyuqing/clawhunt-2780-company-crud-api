"""PATCH /api/crm/companies/{id}: optimistic lock and read-only fields."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

import httpx
import pytest
from sqlalchemy.orm import Session

from app.db.models import Company
from tests.helpers import ORG_B, USCC_A, USCC_B, auth, create_company


async def test_patch_updates_writable_fields(client: httpx.AsyncClient) -> None:
    created = await create_company(client)
    response = await client.patch(
        f"/api/crm/companies/{created['id']}",
        json={
            "updated_at": created["updated_at"],
            "name": "星海智造集团股份有限公司",
            "short_name": None,
            "staff_size": 300,
        },
        headers=auth(),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "星海智造集团股份有限公司"
    assert body["short_name"] is None
    assert body["staff_size"] == 300
    assert body["lifecycle_status"] == "active"
    assert body["updated_at"] != created["updated_at"]
    assert body["created_at"] == created["created_at"]


async def test_patch_with_only_updated_at_is_noop(client: httpx.AsyncClient) -> None:
    created = await create_company(client)
    response = await client.patch(
        f"/api/crm/companies/{created['id']}",
        json={"updated_at": created["updated_at"]},
        headers=auth(),
    )
    assert response.status_code == 200
    assert response.json()["name"] == created["name"]


async def test_patch_with_stale_updated_at_returns_409_and_keeps_row(
    client: httpx.AsyncClient, db: Session
) -> None:
    created = await create_company(client)
    first = await client.patch(
        f"/api/crm/companies/{created['id']}",
        json={"updated_at": created["updated_at"], "name": "第一版名称"},
        headers=auth(),
    )
    assert first.status_code == 200
    first_body = first.json()

    stale = await client.patch(
        f"/api/crm/companies/{created['id']}",
        json={"updated_at": created["updated_at"], "name": "过期写入"},
        headers=auth(),
    )
    assert stale.status_code == 409
    conflict = stale.json()
    assert conflict["code"] == "CRM_CONFLICT"
    assert conflict["details"]["company_id"] == created["id"]
    assert conflict["details"]["expected_updated_at"] == first_body["updated_at"]
    assert conflict["details"]["received_updated_at"] == created["updated_at"]

    db.expire_all()
    row = db.get(Company, UUID(created["id"]))
    assert row is not None
    assert row.name == "第一版名称"
    assert row.updated_at == datetime.fromisoformat(first_body["updated_at"])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("lifecycle_status", "dormant"),
        ("health_score", 88),
        ("health_score_at", "2026-05-01T09:00:00"),
    ],
)
async def test_patch_readonly_fields_return_422(
    client: httpx.AsyncClient, db: Session, field: str, value: object
) -> None:
    created = await create_company(client)
    response = await client.patch(
        f"/api/crm/companies/{created['id']}",
        json={"updated_at": created["updated_at"], field: value},
        headers=auth(),
    )
    assert response.status_code == 422
    payload = response.json()
    assert payload["code"] == "CRM_VALIDATION_ERROR"
    assert any("read-only" in item["msg"] for item in payload["details"])

    db.expire_all()
    row = db.get(Company, UUID(created["id"]))
    assert row is not None
    assert row.name == created["name"]
    assert row.lifecycle_status == "active"
    assert row.health_score is None


async def test_patch_null_name_returns_422(client: httpx.AsyncClient) -> None:
    created = await create_company(client)
    response = await client.patch(
        f"/api/crm/companies/{created['id']}",
        json={"updated_at": created["updated_at"], "name": None},
        headers=auth(),
    )
    assert response.status_code == 422
    assert any(
        "name" in item["loc"] for item in response.json()["details"]
    )


async def test_patch_other_org_returns_404(client: httpx.AsyncClient) -> None:
    created = await create_company(client)
    response = await client.patch(
        f"/api/crm/companies/{created['id']}",
        json={"updated_at": created["updated_at"], "name": "越权写入"},
        headers=auth(org=ORG_B),
    )
    assert response.status_code == 404
    assert response.json()["code"] == "CRM_COMPANY_NOT_FOUND"


async def test_patch_to_duplicate_uscc_returns_409(client: httpx.AsyncClient) -> None:
    first = await create_company(client)
    second = await create_company(
        client, name="第二家会员企业", uscc=USCC_B
    )
    response = await client.patch(
        f"/api/crm/companies/{second['id']}",
        json={"updated_at": second["updated_at"], "uscc": USCC_A},
        headers=auth(),
    )
    assert response.status_code == 409
    assert response.json()["code"] == "CRM_COMPANY_DUPLICATE"
    assert first["uscc"] == USCC_A


async def test_patch_without_write_scope_returns_403(client: httpx.AsyncClient) -> None:
    created = await create_company(client)
    response = await client.patch(
        f"/api/crm/companies/{created['id']}",
        json={"updated_at": created["updated_at"], "name": "无权限"},
        headers=auth(scopes="crm.company.read"),
    )
    assert response.status_code == 403

