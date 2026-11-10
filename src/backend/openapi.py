"""Write the API's OpenAPI document as YAML: `uv run python -m src.backend.openapi openapi.yaml`.
The committed copy is pinned to the app by tests/test_openapi.py. It takes a path, not stdout,
because the app logs to stdout as it imports."""

import sys
from pathlib import Path

import yaml

from src.backend.app import app


def document() -> str:
    return yaml.safe_dump(app.openapi(), sort_keys=False, allow_unicode=True, width=100)


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(document())
