"""Write docs/openapi.json and print the operation table used as evidence."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app

METHODS = ("get", "post", "put", "patch", "delete")


def main() -> None:
    spec = app.openapi()
    docs = Path("docs")
    docs.mkdir(exist_ok=True)
    (docs / "openapi.json").write_text(
        json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    operations = 0
    for path in sorted(spec["paths"]):
        for method in METHODS:
            operation = spec["paths"][path].get(method)
            if operation is None:
                continue
            operations += 1
            summary = operation.get("summary", "")
            print(f"{method.upper():6} {path:40} {summary}")
    print(f"paths={len(spec['paths'])} operations={operations}")


if __name__ == "__main__":
    main()
