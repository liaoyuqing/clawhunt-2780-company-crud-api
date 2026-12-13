"""DELETE and POST /restore: soft delete, restore window, frozen-time test."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

import httpx
from freezegun import freeze_time
from sqlalchemy.orm import Session

from app.db.models import Company
from tests.helpers import USCC_A, auth, create_company


async def test_soft_delete_then_restore_round_trip(
    client: httpx.AsyncClient, db: Session
) -> None:
    created = await create_company(client)
    deleted = await client.delete(
        f"/api/crm/companies/{created['id']}", headers=auth()
    )
    assert deleted.status_code == 204
    assert deleted.content == b""

    db.expire_all()
    row = db.get(Company, UUID(created["id"]))
    assert row is not None
    assert row.deleted_at is not None
    assert row.updated_at == row.deleted_at

    hidden = await client.get(f"/api/crm/companies/{created['id']}", headers=auth())
    assert hidden.status_code == 404
    assert hidden.json()["code"] == "CRM_COMPANY_NOT_FOUND"

    restored = await client.post(
        f"/api/crm/companies/{created['id']}/restore", headers=auth()
    )
    assert restored.status_code == 200
    body = restored.json()
    assert body["deleted_at"] is None
    assert body["id"] == created["id"]

    visible = await client.get(f"/api/crm/companies/{created['id']}", headers=auth())
    assert visible.status_code == 200
    assert visible.json()["name"] == created["name"]


async def test_delete_twice_returns_404(client: httpx.AsyncClient) -> None:
    created = await create_company(client)
    first = await client.delete(f"/api/crm/companies/{created['id']}", headers=auth())
    assert first.status_code == 204
    second = await client.delete(
        f"/api/crm/companies/{created['id']}", headers=auth()
    )
    assert second.status_code == 404


async def test_delete_without_scope_returns_403(client: httpx.AsyncClient) -> None:
    created = await create_company(client)
    response = await client.delete(
        f"/api/crm/companies/{created['id']}",
        headers=auth(scopes="crm.company.read crm.company.write"),
    )
    assert response.status_code == 403
    assert response.json()["details"]["required_scope"] == "crm.company.delete"


async def test_restore_after_31_days_returns_409_and_keeps_deleted(
    client: httpx.AsyncClient, db: Session
) -> None:
    with freeze_time("2026-05-01 09:00:00"):
        created = await create_company(client)
    with freeze_time("2026-05-01 09:00:05"):
        deleted = await client.delete(
            f"/api/crm/companies/{created['id']}", headers=auth()
        )
        assert deleted.status_code == 204

    with freeze_time("2026-06-01 09:00:06"):
        response = await client.post(
            f"/api/crm/companies/{created['id']}/restore", headers=auth()
        )
    assert response.status_code == 409
    payload = response.json()
    assert payload["code"] == "CRM_RESTORE_EXPIRED"
    assert payload["details"]["restore_window_days"] == 30

    db.expire_all()
    row = db.get(Company, UUID(created["id"]))
    assert row is not None
    assert row.deleted_at == datetime(2026, 5, 1, 9, 0, 5)


async def test_restore_after_29_days_succeeds(client: httpx.AsyncClient) -> None:
    with freeze_time("2026-05-01 09:00:00"):
        created = await create_company(client)
        await client.delete(f"/api/crm/companies/{created['id']}", headers=auth())
    with freeze_time("2026-05-30 09:00:00"):
        response = await client.post(
            f"/api/crm/companies/{created['id']}/restore", headers=auth()
        )
    assert response.status_code == 200
    assert response.json()["deleted_at"] is None


async def test_restore_active_company_returns_409(client: httpx.AsyncClient) -> None:
    created = await create_company(client)
    response = await client.post(
        f"/api/crm/companies/{created['id']}/restore", headers=auth()
    )
    assert response.status_code == 409
    assert response.json()["code"] == "CRM_COMPANY_NOT_DELETED"


async def test_restore_unknown_id_returns_404(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"/api/crm/companies/{uuid4()}/restore", headers=auth()
    )
    assert response.status_code == 404
    assert response.json()["code"] == "CRM_COMPANY_NOT_FOUND"


async def test_restore_after_uscc_reused_returns_409(
    client: httpx.AsyncClient, db: Session
) -> None:
    created = await create_company(client, uscc=USCC_A)
    await client.delete(f"/api/crm/companies/{created['id']}", headers=auth())
    await create_company(client, name="复用同一信用代码的新企业", uscc=USCC_A)

    response = await client.post(
        f"/api/crm/companies/{created['id']}/restore", headers=auth()
    )
    assert response.status_code == 409
    assert response.json()["code"] == "CRM_COMPANY_DUPLICATE"

    db.expire_all()
    row = db.get(Company, UUID(created["id"]))
    assert row is not None
    assert row.deleted_at is not None
