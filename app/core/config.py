"""Runtime configuration read from environment variables only."""

from __future__ import annotations

import os


class Settings:
    """Small settings object; no secrets are stored in the repository."""

    def __init__(self) -> None:
        self.database_url: str = os.getenv(
            "CRM_DATABASE_URL", "sqlite+pysqlite:///./crm_companies.db"
        )
        self.api_title: str = os.getenv(
            "CRM_API_TITLE", "Membership Space CRM - Company API"
        )
        self.api_version: str = "1.0.0"


def get_settings() -> Settings:
    return Settings()

