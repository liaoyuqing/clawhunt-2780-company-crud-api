"""IAM stub dependency.

Until S2-IAM lands, the gateway is trusted to forward the authenticated
context. Replace get_auth_context with the real IAM dependency; every router
already depends on the scopes below.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Header

from app.core.errors import ApiError

SCOPE_READ = "crm.company.read"
SCOPE_WRITE = "crm.company.write"
SCOPE_DELETE = "crm.company.delete"
SCOPE_HEALTH_WRITE = "crm.company.health_write"

ALL_SCOPES = frozenset({SCOPE_READ, SCOPE_WRITE, SCOPE_DELETE, SCOPE_HEALTH_WRITE})


@dataclass(frozen=True)
class AuthContext:
    actor_id: UUID
    org_id: UUID
    scopes: frozenset[str]
    caller_type: str


def _parse_uuid(value: str | None, header: str) -> UUID:
    if not value:
        raise ApiError(
            401,
            "IAM_CONTEXT_MISSING",
            "缺少登录上下文",
            {"missing_header": header},
        )
    try:
        return UUID(value)
    except ValueError as exc:
        raise ApiError(
            401,
            "IAM_CONTEXT_INVALID",
            "登录上下文格式错误",
            {"header": header},
        ) from exc


def get_auth_context(
    x_actor_id: str | None = Header(default=None, alias="X-Actor-Id"),
    x_org_id: str | None = Header(default=None, alias="X-Org-Id"),
    x_scopes: str | None = Header(default=None, alias="X-Scopes"),
    x_caller_type: str = Header(default="user", alias="X-Caller-Type"),
) -> AuthContext:
    """Build the request context from gateway headers (IAM stub)."""

    actor_id = _parse_uuid(x_actor_id, "X-Actor-Id")
    org_id = _parse_uuid(x_org_id, "X-Org-Id")
    scopes = frozenset(
        part for part in (x_scopes or "").replace(",", " ").split() if part
    )
    if not scopes:
        raise ApiError(
            401, "IAM_CONTEXT_MISSING", "缺少登录上下文", {"missing_header": "X-Scopes"}
        )
    return AuthContext(
        actor_id=actor_id,
        org_id=org_id,
        scopes=scopes,
        caller_type=x_caller_type.lower(),
    )


def require_scope(scope: str, *, service_only: bool = False) -> Callable[..., AuthContext]:
    """Dependency factory enforcing one IAM scope."""

    def dependency(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if scope not in ctx.scopes:
            raise ApiError(
                403,
                "IAM_FORBIDDEN",
                "缺少接口权限",
                {"required_scope": scope},
            )
        if service_only and ctx.caller_type != "service":
            raise ApiError(
                403,
                "IAM_FORBIDDEN",
                "该接口只允许服务调用方",
                {"required_caller_type": "service"},
            )
        return ctx

    return dependency

