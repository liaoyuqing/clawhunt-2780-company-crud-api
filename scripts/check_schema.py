"""Print the migrated SQLite schema and check the platform column convention."""

from __future__ import annotations

import sys

from sqlalchemy import create_engine, inspect

REQUIRED = (
    "id",
    "org_id",
    "site_id",
    "created_at",
    "created_by",
    "updated_at",
    "deleted_at",
)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: python scripts/check_schema.py <sqlite-file>")
    engine = create_engine(f"sqlite+pysqlite:///{sys.argv[1]}")
    inspector = inspect(engine)
    tables = sorted(inspector.get_table_names())
    columns = [column["name"] for column in inspector.get_columns("companies")]
    indexes = sorted(index["name"] for index in inspector.get_indexes("companies"))
    missing = [name for name in REQUIRED if name not in columns]
    print(f"tables={tables}")
    print(f"companies_columns={columns}")
    print(f"companies_indexes={indexes}")
    print(f"required_columns_missing={missing}")


if __name__ == "__main__":
    main()

