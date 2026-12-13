"""Read/write logic for the company object.

Routers only parse parameters and commit; validation, uniqueness checks,
optimistic locking, soft delete and restore live here so that later tickets
(import, dedup review, change history) can hook into the same functions.
"""

from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.time import next_stamp, normalize_utc
from app.crm.schemas.company import CompanyCreate, CompanyUpdate, HealthScoreUpdate
from app.db.models import Company
from app.iam.context import AuthContext

RESTORE_WINDOW = timedelta(days=30)
_PATCHABLE = {"name", "short_name", "uscc", "industry_code", "staff_size", "owner_user_id"}


def _not_found(company_id: UUID) -> ApiError:
    return ApiError(
        404,
        "CRM_COMPANY_NOT_FOUND",
        "企业不存在、已删除或不属于当前组织",
        {"company_id": str(company_id)},
    )


def _duplicate_uscc(uscc: str) -> ApiError:
    return ApiError(
        409,
        "CRM_COMPANY_DUPLICATE",
        "同一组织下已存在相同统一社会信用代码的企业",
        {"uscc": uscc},
    )


def _active_company(session: Session, ctx: AuthContext, company_id: UUID) -> Company:
    stmt = select(Company).where(
        Company.id == company_id,
        Company.org_id == ctx.org_id,
        Company.deleted_at.is_(None),
    )
    company = session.scalar(stmt)
    if company is None:
        raise _not_found(company_id)
    return company


def _uscc_taken(
    session: Session, org_id: UUID, uscc: str, exclude_id: UUID | None = None
) -> bool:
    stmt = select(Company.id).where(
        Company.org_id == org_id,
        Company.uscc == uscc,
        Company.deleted_at.is_(None),
    )
    if exclude_id is not None:
        stmt = stmt.where(Company.id != exclude_id)
    return session.scalar(stmt) is not None


def create_company(session: Session, ctx: AuthContext, payload: CompanyCreate) -> Company:
    """Create a company; org_id always comes from the login context."""

    if payload.uscc and _uscc_taken(session, ctx.org_id, payload.uscc):
        raise _duplicate_uscc(payload.uscc)
    stamp = next_stamp(None)
    company = Company(
        org_id=ctx.org_id,
        site_id=payload.site_id,
        name=payload.name,
        short_name=payload.short_name,
        uscc=payload.uscc,
        industry_code=payload.industry_code,
        staff_size=payload.staff_size,
        owner_user_id=payload.owner_user_id,
        lifecycle_status="active",
        health_score=None,
        health_score_at=None,
        created_at=stamp,
        created_by=ctx.actor_id,
        updated_at=stamp,
        deleted_at=None,
    )
    session.add(company)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        if payload.uscc:
            raise _duplicate_uscc(payload.uscc) from exc
        raise
    return company


def get_company(session: Session, ctx: AuthContext, company_id: UUID) -> Company:
    return _active_company(session, ctx, company_id)


def update_company(
    session: Session, ctx: AuthContext, company_id: UUID, payload: CompanyUpdate
) -> Company:
    """Patch writable fields under optimistic locking."""

    company = _active_company(session, ctx, company_id)
    sent_stamp = normalize_utc(payload.updated_at)
    if sent_stamp != company.updated_at:
        raise ApiError(
            409,
            "CRM_CONFLICT",
            "企业记录已被其他请求修改，请重新读取后再试",
            {
                "company_id": str(company_id),
                "expected_updated_at": company.updated_at.isoformat(),
                "received_updated_at": sent_stamp.isoformat(),
            },
        )

    changes = payload.model_dump(exclude_unset=True, exclude={"updated_at"})
    if "uscc" in changes and changes["uscc"]:
        if _uscc_taken(session, ctx.org_id, changes["uscc"], exclude_id=company.id):
            raise _duplicate_uscc(changes["uscc"])
    for field, value in changes.items():
        if field in _PATCHABLE:
            setattr(company, field, value)
    company.updated_at = next_stamp(company.updated_at)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        if changes.get("uscc"):
            raise _duplicate_uscc(changes["uscc"]) from exc
        raise
    return company


def soft_delete_company(session: Session, ctx: AuthContext, company_id: UUID) -> Company:
    """Write deleted_at; the row stays in the table."""

    company = _active_company(session, ctx, company_id)
    stamp = next_stamp(company.updated_at)
    company.deleted_at = stamp
    company.updated_at = stamp
    session.flush()
    return company


def restore_company(session: Session, ctx: AuthContext, company_id: UUID) -> Company:
    """Restore a soft-deleted company inside the 30-day window."""

    stmt = select(Company).where(
        Company.id == company_id,
        Company.org_id == ctx.org_id,
    )
    company = session.scalar(stmt)
    if company is None:
        raise _not_found(company_id)
    if company.deleted_at is None:
        raise ApiError(
            409,
            "CRM_COMPANY_NOT_DELETED",
            "企业未被删除，无需恢复",
            {"company_id": str(company_id)},
        )
    now = next_stamp(company.updated_at)
    if now - company.deleted_at > RESTORE_WINDOW:
        raise ApiError(
            409,
            "CRM_RESTORE_EXPIRED",
            "软删除已超过 30 天，不能恢复",
            {
                "company_id": str(company_id),
                "deleted_at": company.deleted_at.isoformat(),
                "restore_window_days": 30,
            },
        )
    if company.uscc and _uscc_taken(
        session, ctx.org_id, company.uscc, exclude_id=company.id
    ):
        raise _duplicate_uscc(company.uscc)
    company.deleted_at = None
    company.updated_at = now
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        if company.uscc:
            raise _duplicate_uscc(company.uscc) from exc
        raise
    return company


def write_health_score(
    session: Session, ctx: AuthContext, company_id: UUID, payload: HealthScoreUpdate
) -> Company:
    """Write the score computed by the health-score job."""

    company = _active_company(session, ctx, company_id)
    stamp = next_stamp(company.updated_at)
    company.health_score = payload.health_score
    company.health_score_at = stamp
    company.updated_at = stamp
    session.flush()
    return company

