"""Write the API's OpenAPI document to packages/contracts/openapi.json.

The document is generated from the FastAPI application, so it cannot drift from the
code. CI regenerates it and fails if the committed copy differs.

Usage (from the repository root):  make contracts
"""

import json
import sys
from pathlib import Path

from pulse.config import Settings
from pulse.main import create_app

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = REPOSITORY_ROOT / "packages" / "contracts" / "openapi.json"


def main() -> None:
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUTPUT
    # The schema does not depend on connection settings; these values are never used.
    settings = Settings.model_validate(
        {
            "database_url": "postgresql://unused@localhost/unused",
            "redis_url": "redis://localhost/0",
            "log_level": "WARNING",
        }
    )
    schema = create_app(settings).openapi()
    output.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {output.relative_to(REPOSITORY_ROOT)}")


if __name__ == "__main__":
    main()
