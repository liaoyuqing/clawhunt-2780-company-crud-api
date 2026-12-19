"""Fixtures: PostgreSQL 16 when a connection string is set, else in-memory SQLite.

PostgreSQL branch (TEST_DATABASE_URL, or DATABASE_URL when the former is unset):

* the database/schema behind the URL must already exist and be empty;
* tables are built by the real ``python -m alembic upgrade head`` command
  (never ``Base.metadata.create_all``);
* every test gets an empty ``companies`` table: an autouse fixture TRUNCATEs
  before and after each test, so the suite is repeatable.

Local fallback: when neither variable is set, each test gets its own in-memory
SQLite database created with ``create_all`` and dropped afterwards, exactly
as before.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base, get_db
from app.main import app

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SQLITE_MEMORY_URL = "sqlite+pysqlite:///:memory:"


def _configured_test_url() -> str | None:
    """TEST_DATABASE_URL wins; DATABASE_URL is accepted as the fallback name."""
    return os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL") or None


def _alembic_upgrade_head(url: str) -> str:
    """Build the schema on an empty database/schema with the migration command."""
    env = os.environ.copy()
    # Do not let pytest-cov try to attach its subprocess hook to Alembic: the
    # migration process is not part of the measured application coverage.
    for key in [name for name in env if name.startswith("COV_CORE_")]:
        env.pop(key, None)
    # alembic/env.py takes its URL from CRM_DATABASE_URL; aim it at the same
    # PostgreSQL 16 database that the test fixtures use.
    env["CRM_DATABASE_URL"] = url
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    output = ((completed.stdout or "") + (completed.stderr or "")).strip()
    if completed.returncode != 0:
        raise RuntimeError(
            f"alembic upgrade head failed with exit code {completed.returncode}:\n{output}"
        )
    return output


@pytest.fixture(scope="session")
def _pg_engine() -> Iterator[Engine | None]:
    """PostgreSQL 16 engine: migrate with Alembic once, reuse for the session."""
    url = _configured_test_url()
    if not url:
        yield None
        return
    backend = make_url(url).get_backend_name()
    if backend != "postgresql":
        pytest.fail(
            "TEST_DATABASE_URL / DATABASE_URL must be a PostgreSQL URL "
            f"(got backend {backend!r}); unset it for the in-memory SQLite fallback."
        )
    output = _alembic_upgrade_head(url)
    print("\n[pg fixture] alembic upgrade head -> exit 0\n" + output, flush=True)
    postgres_engine = create_engine(url, pool_pre_ping=True)
    with postgres_engine.begin() as connection:
        connection.execute(text("TRUNCATE TABLE companies"))
    yield postgres_engine
    with postgres_engine.begin() as connection:
        connection.execute(text("TRUNCATE TABLE companies"))
    postgres_engine.dispose()


@pytest.fixture(autouse=True)
def _isolate_postgres_rows(_pg_engine: Engine | None) -> Iterator[None]:
    """On PostgreSQL every test starts and ends with an empty companies table."""
    if _pg_engine is None:
        yield
        return
    with _pg_engine.begin() as connection:
        connection.execute(text("TRUNCATE TABLE companies"))
    try:
        yield
    finally:
        with _pg_engine.begin() as connection:
            connection.execute(text("TRUNCATE TABLE companies"))


@pytest.fixture()
def engine(_pg_engine: Engine | None) -> Iterator[Engine]:
    if _pg_engine is not None:
        yield _pg_engine
        return
    sqlite_engine = create_engine(
        SQLITE_MEMORY_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(sqlite_engine)
    yield sqlite_engine
    Base.metadata.drop_all(sqlite_engine)
    sqlite_engine.dispose()


@pytest.fixture()
def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture()
def db(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest_asyncio.fixture
async def client(
    session_factory: sessionmaker[Session],
) -> AsyncIterator[httpx.AsyncClient]:
    def override_get_db() -> Iterator[Session]:
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://crm.test"
    ) as async_client:
        yield async_client
    app.dependency_overrides.clear()
