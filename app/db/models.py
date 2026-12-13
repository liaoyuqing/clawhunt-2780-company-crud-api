"""ORM models for the CRM core objects."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Index, Integer, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.db.base import Base


class Company(Base):
    """A member company inside one org and one site.

    id / org_id / site_id / created_at / created_by / updated_at / deleted_at
    follow the platform-wide table convention. Money is not part of this
    object; the only numeric business field is staff_size.
    """

    __tablename__ = "companies"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    site_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    short_name: Mapped[str | None] = mapped_column(String(100))
    uscc: Mapped[str | None] = mapped_column(String(18))
    industry_code: Mapped[str | None] = mapped_column(String(20))
    staff_size: Mapped[int | None] = mapped_column(Integer)
    owner_user_id: Mapped[UUID | None] = mapped_column(Uuid)
    lifecycle_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default="active"
    )
    health_score: Mapped[int | None] = mapped_column(Integer)
    health_score_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    created_by: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)

    __table_args__ = (
        # A company is unique by USCC inside an org, but only while it is alive.
        # The partial index keeps soft-deleted rows out of the uniqueness scope.
        Index(
            "uq_companies_org_uscc_active",
            "org_id",
            "uscc",
            unique=True,
            sqlite_where=text("deleted_at IS NULL"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

