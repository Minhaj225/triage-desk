"""Write the FastAPI OpenAPI document to docs/openapi.json."""

import json
from pathlib import Path

from app.main import app

DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"


def main() -> None:
    output = DOCS_DIR / "openapi.json"
    output.write_text(json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {output}")


if __name__ == "__main__":
    main()
