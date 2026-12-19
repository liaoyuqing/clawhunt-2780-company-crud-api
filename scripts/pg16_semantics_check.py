"""PostgreSQL 16 evidence: migrated schema, partial unique index, DB-level probes.

Usage: point CRM_DATABASE_URL (or TEST_DATABASE_URL) at a PostgreSQL 16
database/schema that already has the Alembic migration applied, then run

    python scripts/pg16_semantics_check.py

Add ``--rows-only`` to print just the server/schema identity and the current
rows (used after the HTTP smoke run as DB-side confirmation).

The probes run inside one transaction that is always rolled back, so the
script leaves no rows behind. The connection string and credentials are never
printed.
"""

from __future__ import annotations

import argparse
import os
import uuid
from datetime import datetime

import psycopg
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

REQUIRED_COLUMNS = (
    "id",
    "org_id",
    "site_id",
    "created_at",
    "created_by",
    "updated_at",
    "deleted_at",
)

INSERT_SQL = """
INSERT INTO companies
    (id, org_id, site_id, name, uscc, created_at, created_by, updated_at, deleted_at)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
"""


def _database_url() -> str:
    url = os.getenv("CRM_DATABASE_URL") or os.getenv("TEST_DATABASE_URL")
    if not url:
        raise SystemExit(
            "set CRM_DATABASE_URL (or TEST_DATABASE_URL) to the PostgreSQL 16 test database"
        )
    if make_url(url).get_backend_name() != "postgresql":
        raise SystemExit("pg16_semantics_check needs a PostgreSQL URL")
    return url


def _schema_report(url: str) -> None:
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            version = conn.execute(text("select version()")).scalar_one()
            print("select version() ->", version)
            schema = conn.execute(text("select current_schema()")).scalar_one()
            print("current_schema() ->", schema)
            tables = [
                row[0]
                for row in conn.execute(
                    text(
                        "select tablename from pg_tables "
                        "where schemaname = current_schema() order by 1"
                    )
                )
            ]
            print("tables ->", tables)
            applied = [
                row[0]
                for row in conn.execute(
                    text("select version_num from alembic_version order by 1")
                )
            ]
            print("alembic_version ->", applied)
            columns = [
                row[0]
                for row in conn.execute(
                    text(
                        "select column_name from information_schema.columns "
                        "where table_schema = current_schema() and table_name = 'companies' "
                        "order by ordinal_position"
                    )
                )
            ]
            print("companies_columns ->", columns)
            missing = [name for name in REQUIRED_COLUMNS if name not in columns]
            print("required_columns_missing ->", missing)
            index_rows = conn.execute(
                text(
                    "select indexname, indexdef from pg_indexes "
                    "where schemaname = current_schema() and tablename = 'companies' "
                    "order by indexname"
                )
            ).all()
            for index_name, index_def in index_rows:
                print("index ->", index_def)
            definitions = dict(index_rows)
            partial = definitions.get("uq_companies_org_uscc_active", "")
            ok = (
                "CREATE UNIQUE INDEX" in partial
                and "(org_id, uscc)" in partial
                and "WHERE (deleted_at IS NULL)" in partial
            )
            print("partial_unique_index_deleted_at_is_null ->", ok)
            rows = conn.execute(
                text(
                    "select uscc, name, short_name, staff_size, health_score, "
                    "lifecycle_status, deleted_at, updated_at "
                    "from companies order by created_at, id"
                )
            ).all()
            print("companies_row_count ->", len(rows))
            for row in rows:
                print("row ->", dict(row._mapping))
    finally:
        engine.dispose()


def _rows_only_report(url: str) -> None:
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            version = conn.execute(text("select version()")).scalar_one()
            print("select version() ->", version)
            schema = conn.execute(text("select current_schema()")).scalar_one()
            print("current_schema() ->", schema)
            applied = [
                row[0]
                for row in conn.execute(
                    text("select version_num from alembic_version order by 1")
                )
            ]
            print("alembic_version ->", applied)
            rows = conn.execute(
                text(
                    "select uscc, name, short_name, staff_size, health_score, "
                    "lifecycle_status, deleted_at, updated_at "
                    "from companies order by created_at, id"
                )
            ).all()
            print("companies_row_count ->", len(rows))
            for row in rows:
                print("row ->", dict(row._mapping))
    finally:
        engine.dispose()


def _constraint_probes(url: str) -> None:
    parsed = make_url(url)
    conninfo = parsed.set(drivername="postgresql").render_as_string(hide_password=False)
    probe_uscc = ("PG16" + uuid.uuid4().hex.upper())[:18]
    org_a, org_b = uuid.uuid4(), uuid.uuid4()
    site, actor = uuid.uuid4(), uuid.uuid4()
    stamp = datetime(2026, 1, 1)

    def params(*, org_id: uuid.UUID = org_a, deleted_at: datetime | None = None):
        return (
            uuid.uuid4(),
            org_id,
            site,
            "PG16 约束探针企业",
            probe_uscc,
            stamp,
            actor,
            stamp,
            deleted_at,
        )

    with psycopg.connect(conninfo) as raw:
        with raw.cursor() as cur:
            cur.execute(INSERT_SQL, params())
        print("probe_1_first_active_row_inserted -> OK")

        duplicate: Exception | None = None
        try:
            with raw.transaction():
                with raw.cursor() as cur:
                    cur.execute(INSERT_SQL, params())
        except psycopg.errors.UniqueViolation as exc:
            duplicate = exc
        if duplicate is None:
            raise SystemExit("probe_2 FAILED: a duplicate active row was accepted")
        print(
            "probe_2_second_active_same_org_uscc -> rejected "
            f"sqlstate={duplicate.sqlstate} constraint={duplicate.diag.constraint_name}"
        )

        with raw.cursor() as cur:
            cur.execute(INSERT_SQL, params(deleted_at=stamp))
        print("probe_3_soft_deleted_same_uscc_inserted -> OK")

        with raw.cursor() as cur:
            cur.execute(INSERT_SQL, params(deleted_at=stamp))
        print("probe_4_second_soft_deleted_same_uscc_inserted -> OK")

        with raw.cursor() as cur:
            cur.execute(INSERT_SQL, params(org_id=org_b))
        print("probe_5_active_same_uscc_other_org_inserted -> OK")

        raw.rollback()
        with raw.cursor() as cur:
            cur.execute(
                "SELECT count(*) FROM companies WHERE uscc = %s", (probe_uscc,)
            )
            residual = cur.fetchone()[0]
        raw.rollback()
        print("probe_residual_rows_after_rollback ->", residual)
        if residual != 0:
            raise SystemExit("probe cleanup FAILED: rows were committed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rows-only",
        action="store_true",
        help="print server/schema identity and current rows, without probes",
    )
    args = parser.parse_args()
    url = _database_url()
    if args.rows_only:
        _rows_only_report(url)
        return
    _schema_report(url)
    _constraint_probes(url)
    print("RESULT: PG16 SEMANTICS OK")


if __name__ == "__main__":
    main()
