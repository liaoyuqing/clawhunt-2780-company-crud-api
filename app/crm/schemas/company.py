"""Pydantic v2 schemas for the company object."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

USCC_PATTERN = r"^[0-9A-HJ-NPQRTUWXY]{18}$"

# Fields owned by other endpoints or by the platform; PATCH must never touch
# them. lifecycle_status belongs to the lifecycle endpoint and health_score to
# the health-score endpoint.
READONLY_PATCH_FIELDS = frozenset(
    {
        "id",
        "org_id",
        "site_id",
        "lifecycle_status",
        "health_score",
        "health_score_at",
        "created_at",
        "created_by",
        "deleted_at",
    }
)


class CompanyCreate(BaseModel):
    """Body accepted by POST /api/crm/companies."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    site_id: UUID
    name: str = Field(min_length=1, max_length=200)
    short_name: str | None = Field(default=None, max_length=100)
    uscc: str | None = Field(default=None, pattern=USCC_PATTERN)
    industry_code: str | None = Field(default=None, max_length=20)
    staff_size: int | None = Field(default=None, ge=0, le=100000)
    owner_user_id: UUID | None = None

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("name must not be blank")
        return value


class CompanyUpdate(BaseModel):
    """Body accepted by PATCH /api/crm/companies/{id}.

    updated_at is mandatory and carries the value read with GET; a mismatch
    means someone else wrote the row and the API answers 409 CRM_CONFLICT.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    updated_at: datetime
    name: str | None = Field(default=None, min_length=1, max_length=200)
    short_name: str | None = Field(default=None, max_length=100)
    uscc: str | None = Field(default=None, pattern=USCC_PATTERN)
    industry_code: str | None = Field(default=None, max_length=20)
    staff_size: int | None = Field(default=None, ge=0, le=100000)
    owner_user_id: UUID | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_readonly_fields(cls, data: object) -> object:
        if isinstance(data, dict):
            hits = sorted(READONLY_PATCH_FIELDS.intersection(data))
            if hits:
                raise ValueError(
                    "fields are read-only and cannot be patched: " + ", ".join(hits)
                )
        return data

    @field_validator("name", "uscc")
    @classmethod
    def not_null(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("field cannot be null")
        return value


class HealthScoreUpdate(BaseModel):
    """Body accepted by PUT /api/crm/companies/{id}/health-score."""

    model_config = ConfigDict(extra="forbid")

    health_score: int = Field(ge=0, le=100)


class CompanyRead(BaseModel):
    """Full company representation returned by every read endpoint."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    org_id: UUID
    site_id: UUID
    name: str
    short_name: str | None
    uscc: str | None
    industry_code: str | None
    staff_size: int | None
    owner_user_id: UUID | None
    lifecycle_status: str
    health_score: int | None
    health_score_at: datetime | None
    created_at: datetime
    created_by: UUID
    updated_at: datetime
    deleted_at: datetime | None

