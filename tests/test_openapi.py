"""openapi.yaml is the app's OpenAPI document as committed; regenerate it when the API changes."""

from pathlib import Path

import yaml

from src.backend.app import app
from src.backend.openapi import document

ROOT = Path(__file__).resolve().parents[1]


def test_openapi_yaml_matches_the_app():
    committed = yaml.safe_load((ROOT / "openapi.yaml").read_text())
    assert committed == app.openapi(), (
        "openapi.yaml is stale: uv run python -m src.backend.openapi openapi.yaml"
    )


def test_document_is_the_app_spec():
    spec = yaml.safe_load(document())
    assert spec["info"]["title"] == "Crossed Out, Not Lost"
    assert {"/health", "/api/metrics", "/api/detect", "/api/upload"} <= set(spec["paths"])
    assert spec["servers"][0]["url"].startswith("https://climate-data-rescue-")
    assert "APIKeyHeader" in spec["components"]["securitySchemes"]
