"""Company CRUD endpoints. Parameter parsing only; logic lives in the service."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.crm.schemas.company import (
    CompanyCreate,
    CompanyRead,
    CompanyUpdate,
    HealthScoreUpdate,
)
from app.crm.services import company_service
from app.db.base import get_db
from app.iam.context import (
    SCOPE_DELETE,
    SCOPE_HEALTH_WRITE,
    SCOPE_READ,
    SCOPE_WRITE,
    AuthContext,
    require_scope,
)

router = APIRouter(prefix="/api/crm/companies", tags=["crm-companies"])

READ = Depends(require_scope(SCOPE_READ))
WRITE = Depends(require_scope(SCOPE_WRITE))
DELETE = Depends(require_scope(SCOPE_DELETE))
HEALTH = Depends(require_scope(SCOPE_HEALTH_WRITE, service_only=True))


@router.post(
    "",
    response_model=CompanyRead,
    status_code=status.HTTP_201_CREATED,
    summary="创建企业",
)
def create_company(
    payload: CompanyCreate,
    ctx: AuthContext = WRITE,
    session: Session = Depends(get_db),
) -> CompanyRead:
    company = company_service.create_company(session, ctx, payload)
    session.commit()
    return CompanyRead.model_validate(company)


@router.get(
    "/{company_id}",
    response_model=CompanyRead,
    summary="企业详情",
)
def get_company(
    company_id: UUID,
    ctx: AuthContext = READ,
    session: Session = Depends(get_db),
) -> CompanyRead:
    return CompanyRead.model_validate(
        company_service.get_company(session, ctx, company_id)
    )


@router.patch(
    "/{company_id}",
    response_model=CompanyRead,
    summary="局部更新企业（乐观锁）",
)
def update_company(
    company_id: UUID,
    payload: CompanyUpdate,
    ctx: AuthContext = WRITE,
    session: Session = Depends(get_db),
) -> CompanyRead:
    company = company_service.update_company(session, ctx, company_id, payload)
    session.commit()
    return CompanyRead.model_validate(company)


@router.delete(
    "/{company_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    response_model=None,
    summary="软删除企业",
)
def delete_company(
    company_id: UUID,
    ctx: AuthContext = DELETE,
    session: Session = Depends(get_db),
) -> Response:
    company = company_service.soft_delete_company(session, ctx, company_id)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{company_id}/restore",
    response_model=CompanyRead,
    summary="恢复 30 天内软删除的企业",
)
def restore_company(
    company_id: UUID,
    ctx: AuthContext = DELETE,
    session: Session = Depends(get_db),
) -> CompanyRead:
    company = company_service.restore_company(session, ctx, company_id)
    session.commit()
    return CompanyRead.model_validate(company)


@router.put(
    "/{company_id}/health-score",
    response_model=CompanyRead,
    summary="回写健康分（仅服务调用方）",
)
def write_health_score(
    company_id: UUID,
    payload: HealthScoreUpdate,
    ctx: AuthContext = HEALTH,
    session: Session = Depends(get_db),
) -> CompanyRead:
    company = company_service.write_health_score(session, ctx, company_id, payload)
    session.commit()
    return CompanyRead.model_validate(company)

