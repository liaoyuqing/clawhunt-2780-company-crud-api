"""End-to-end smoke check against a running server (real HTTP, real DB).

Usage: python scripts/smoke_http.py <base-url>
Covers the six endpoints with success and failure cases and exits non-zero on
the first mismatch, so the log doubles as machine-readable evidence.
"""

from __future__ import annotations

import sys
from typing import Any
from uuid import uuid4

import httpx

ALL_SCOPES = (
    "crm.company.read crm.company.write crm.company.delete crm.company.health_write"
)


def headers(*, caller: str = "user", scopes: str = ALL_SCOPES) -> dict[str, str]:
    return {
        "X-Actor-Id": "33333333-3333-4333-8333-333333333333",
        "X-Org-Id": "11111111-1111-4111-8111-111111111111",
        "X-Scopes": scopes,
        "X-Caller-Type": caller,
    }


def check(
    label: str,
    response: httpx.Response,
    status: int,
    code: str | None = None,
) -> dict[str, Any]:
    body: dict[str, Any]
    try:
        body = response.json()
    except ValueError:
        body = {}
    actual_code = body.get("code")
    if response.status_code != status or (code is not None and actual_code != code):
        print(
            f"FAIL {label}: expected {status}/{code}, got {response.status_code}/{actual_code}"
        )
        print(response.text)
        raise SystemExit(1)
    print(f"OK   {label}: HTTP {response.status_code} code={actual_code}")
    return body


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: python scripts/smoke_http.py <base-url>")
    base = sys.argv[1].rstrip("/")
    with httpx.Client(base_url=base, timeout=15.0) as client:
        created = check(
            "POST create",
            client.post(
                "/api/crm/companies",
                json={
                    "site_id": "44444444-4444-4444-8444-444444444444",
                    "name": "星海智造科技有限公司",
                    "short_name": "星海智造",
                    "uscc": "91310000MA1FL0XX7N",
                    "industry_code": "C35",
                    "staff_size": 120,
                },
                headers=headers(),
            ),
            201,
        )
        company_id = created["id"]

        check(
            "GET detail",
            client.get(f"/api/crm/companies/{company_id}", headers=headers()),
            200,
        )

        patched = check(
            "PATCH ok",
            client.patch(
                f"/api/crm/companies/{company_id}",
                json={"updated_at": created["updated_at"], "staff_size": 260},
                headers=headers(),
            ),
            200,
        )

        check(
            "PATCH stale updated_at",
            client.patch(
                f"/api/crm/companies/{company_id}",
                json={"updated_at": created["updated_at"], "name": "并发写入"},
                headers=headers(),
            ),
            409,
            "CRM_CONFLICT",
        )

        check(
            "PATCH lifecycle_status",
            client.patch(
                f"/api/crm/companies/{company_id}",
                json={"updated_at": patched["updated_at"], "lifecycle_status": "dormant"},
                headers=headers(),
            ),
            422,
            "CRM_VALIDATION_ERROR",
        )

        check(
            "PATCH health_score",
            client.patch(
                f"/api/crm/companies/{company_id}",
                json={"updated_at": patched["updated_at"], "health_score": 90},
                headers=headers(),
            ),
            422,
            "CRM_VALIDATION_ERROR",
        )

        check(
            "PUT health-score service caller",
            client.put(
                f"/api/crm/companies/{company_id}/health-score",
                json={"health_score": 88},
                headers=headers(caller="service"),
            ),
            200,
        )

        check(
            "PUT health-score user caller",
            client.put(
                f"/api/crm/companies/{company_id}/health-score",
                json={"health_score": 60},
                headers=headers(caller="user"),
            ),
            403,
            "IAM_FORBIDDEN",
        )

        check(
            "DELETE soft delete",
            client.delete(f"/api/crm/companies/{company_id}", headers=headers()),
            204,
        )

        check(
            "GET after delete",
            client.get(f"/api/crm/companies/{company_id}", headers=headers()),
            404,
            "CRM_COMPANY_NOT_FOUND",
        )

        check(
            "POST restore",
            client.post(f"/api/crm/companies/{company_id}/restore", headers=headers()),
            200,
        )

        check(
            "GET after restore",
            client.get(f"/api/crm/companies/{company_id}", headers=headers()),
            200,
        )

        check(
            "GET unknown id",
            client.get(f"/api/crm/companies/{uuid4()}", headers=headers()),
            404,
            "CRM_COMPANY_NOT_FOUND",
        )

        check(
            "POST missing site_id",
            client.post(
                "/api/crm/companies", json={"name": "缺站点企业"}, headers=headers()
            ),
            422,
            "CRM_VALIDATION_ERROR",
        )

        check(
            "GET without context",
            client.get(f"/api/crm/companies/{company_id}"),
            401,
            "IAM_CONTEXT_MISSING",
        )

    print("SMOKE RESULT: all checks passed")


if __name__ == "__main__":
    main()

